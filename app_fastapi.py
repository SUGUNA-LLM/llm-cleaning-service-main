"""
LLM Cleaning Service - FastAPI Web Service
Migrated from Flask WITHOUT changing logic
"""

import os
import re
import csv
import hashlib
import tempfile
import boto3
import threading
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from botocore.exceptions import ClientError, NoCredentialsError, EndpointConnectionError

from file_parser import FileParser
from pii_redactor import PIIRedactor

from dotenv import load_dotenv
load_dotenv()

# ===================== APP SETUP =====================
app = FastAPI(title="LLM Cleaning Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===================== GLOBAL STATE =====================
processing_status = {
    "server_connected": False,
    "is_processing": False,
    "current_state": "idle",  # idle | starting_s3_job | running | completed | failed
    "last_run": None,
    "stats": None,
    "error": None
}

# ===================== CONFIG =====================
DEFAULT_RAW_BUCKET = os.getenv("DEFAULT_RAW_BUCKET", "llm-project-devkk")
DEFAULT_RAW_PREFIX = os.getenv("DEFAULT_RAW_PREFIX", "raw/")

DEFAULT_PROCESSED_PREFIX = os.getenv("DEFAULT_PROCESSED_PREFIX", "processed/")
DEFAULT_DUPLICATES_PREFIX = os.getenv("DEFAULT_DUPLICATES_PREFIX", "duplicates/")
DEFAULT_FAILED_PREFIX = os.getenv("DEFAULT_FAILED_PREFIX", "failed/")

DEFAULT_OUTPUT_BUCKET = os.getenv("DEFAULT_OUTPUT_BUCKET", "llm-project-dev")
DEFAULT_CSV_PREFIX = os.getenv("DEFAULT_CSV_PREFIX", "csv/")
DEFAULT_MASTER_CSV = os.getenv("DEFAULT_MASTER_CSV", "taxData_reports.csv")

LOCAL_OUTPUT_DIR = "output"
os.makedirs(LOCAL_OUTPUT_DIR, exist_ok=True)

# ===================== HELPERS (UNCHANGED) =====================
def log(msg):
    print(msg)

def progress_bar(current, total, width=30):
    filled = int(width * current / total) if total > 0 else 0
    bar = "█" * filled + "░" * (width - filled)
    percent = int((current / total) * 100) if total > 0 else 0
    return f"[{bar}] {percent}%"

def sha256_of_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()

def get_local_csv_path(master_csv):
    return os.path.join(LOCAL_OUTPUT_DIR, master_csv)

def load_existing_hashes(master_csv):
    hashes = set()
    local_csv_path = get_local_csv_path(master_csv)
    if os.path.exists(local_csv_path):
        with open(local_csv_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if "file_hash" in row:
                    hashes.add(row["file_hash"])
    return hashes

def download_csv_if_exists(s3_client, output_bucket, csv_prefix, master_csv):
    try:
        s3_client.download_file(
            output_bucket,
            f"{csv_prefix}{master_csv}",
            get_local_csv_path(master_csv)
        )
        log("✓ Existing CSV loaded from S3")
    except ClientError:
        log("ℹ No existing CSV found, creating new")

def upload_csv(s3_client, output_bucket, csv_prefix, master_csv):
    s3_client.upload_file(
        get_local_csv_path(master_csv),
        output_bucket,
        f"{csv_prefix}{master_csv}",
        ExtraArgs={"ContentType": "text/csv"}
    )
    log("✓ CSV uploaded to output bucket")

def move_s3_object(s3_client, raw_bucket, src_key, dest_prefix):
    filename = src_key.split("/")[-1]
    dest_key = f"{dest_prefix}{filename}"
    s3_client.copy_object(
        Bucket=raw_bucket,
        CopySource={"Bucket": raw_bucket, "Key": src_key},
        Key=dest_key
    )
    s3_client.delete_object(Bucket=raw_bucket, Key=src_key)

def append_to_csv(master_csv, row):
    path = get_local_csv_path(master_csv)
    exists = os.path.exists(path)
    with open(path, "a", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        if not exists:
            writer.writerow([
                "notice_type",
                "assessment_year",
                "section",
                "remaining",
                "original_filename",
                "file_hash",
                "processed_at"
            ])
        writer.writerow(row)

def extract_structured_data(text):
    ay = ""
    sec = ""
    ay_match = re.search(r"\b20\d{2}[-/]\d{2}\b", text)
    sec_match = re.search(r"(?:section|u/s)\s*(\d+)", text, re.I)
    if ay_match:
        ay = ay_match.group(0)
    if sec_match:
        sec = sec_match.group(1)
    return "Notice", ay, sec

# ===================== CORE PROCESS (UNCHANGED) =====================
def process_s3_files(
    raw_bucket,
    raw_prefix,
    processed_prefix,
    duplicates_prefix,
    failed_prefix,
    output_bucket,
    csv_prefix,
    master_csv
):
    global processing_status
    processing_status["is_processing"] = True
    processing_status["current_state"] = "running"

    try:
        s3_client = boto3.client("s3")

        log("═" * 60)
        log("STARTING S3 JOB")
        log(f"Input Bucket: {raw_bucket}/{raw_prefix}")
        log(f"Output Bucket: {output_bucket}/{csv_prefix}")
        log("═" * 60)
        download_csv_if_exists(s3_client, output_bucket, csv_prefix, master_csv)
        existing_hashes = load_existing_hashes(master_csv)

        response = s3_client.list_objects_v2(Bucket=raw_bucket, Prefix=raw_prefix)
        objects = [o for o in response.get("Contents", []) if o["Key"].lower().endswith(".pdf")]

        processed = duplicates = failed = 0
        total = len(objects)

        log(f"Total PDFs found: {total}")

        for idx, obj in enumerate(objects, start=1):
            key = obj["Key"]
            filename = key.split("/")[-1]
            log(progress_bar(idx - 1, total) + f"  [{idx}/{total}] {filename}")

            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                    s3_client.download_fileobj(raw_bucket, key, tmp)
                    local_pdf = tmp.name

                file_hash = sha256_of_file(local_pdf)

                if file_hash in existing_hashes:
                    log("  ⚠ DUPLICATE detected → skipping")
                    move_s3_object(s3_client, raw_bucket, key, duplicates_prefix)
                    duplicates += 1
                    os.unlink(local_pdf)
                    continue

                parser = FileParser()
                content = parser.parse_file(local_pdf)

                redactor = PIIRedactor()
                redacted, _ = redactor.redact_pii(content)

                notice, ay, section = extract_structured_data(redacted)

                append_to_csv(master_csv, [
                    notice, ay, section,
                    redacted[:30000],
                    filename,
                    file_hash,
                    datetime.now(timezone.utc).isoformat()
                ])

                existing_hashes.add(file_hash)
                move_s3_object(s3_client, raw_bucket, key, processed_prefix)
                processed += 1
                log("  ✓ PROCESSED")
                os.unlink(local_pdf)

            except Exception as e:
                log(f"  ✖ FAILED: {str(e)}")
                move_s3_object(s3_client, raw_bucket, key, failed_prefix)
                failed += 1

        upload_csv(s3_client, output_bucket, csv_prefix, master_csv)

        processing_status["stats"] = {
            "processed": processed,
            "duplicates": duplicates,
            "failed": failed,
            "total": total
        }
        processing_status["last_run"] = datetime.now(timezone.utc).isoformat()

    except Exception as e:
        processing_status["current_state"] = "failed"
        processing_status["error"] = str(e)
        log(f"S3 JOB FAILED: {str(e)}")
        raise
    else:
        # finished without uncaught exception
        processing_status["current_state"] = "completed"
        processing_status["error"] = None
    finally:
        processing_status["is_processing"] = False

# ===================== REQUEST MODEL =====================
class ProcessRequest(BaseModel):
    input_bucket: Optional[str] = None
    input_prefix: Optional[str] = None
    output_bucket: Optional[str] = None
    output_prefix: Optional[str] = None
    master_csv: Optional[str] = None
    processed_prefix: Optional[str] = None
    duplicates_prefix: Optional[str] = None
    failed_prefix: Optional[str] = None

# ===================== API ENDPOINTS =====================
@app.get("/health")
@app.get("/api/cleaning/health")
def health():
    return {"status": "healthy", "service": "llm-cleaning-service"}

@app.get("/api/info")
@app.get("/api/cleaning/info")
def info():
    return {
        "service": "LLM Cleaning Service",
        "status": "running",
        "description": "PII redaction and document cleaning service"
    }

@app.post("/api/process")
@app.post("/api/cleaning/process")
def process(req: ProcessRequest):
    if processing_status["is_processing"]:
        return {"error": "Processing already in progress"}

    # Preflight validation: check AWS credentials (STS) and input bucket (HeadBucket)
    input_bucket = req.input_bucket or DEFAULT_RAW_BUCKET

    # Validate AWS credentials
    try:
        sts = boto3.client("sts")
        sts.get_caller_identity()
    except (NoCredentialsError, ClientError, EndpointConnectionError) as e:
        err = "AWS credentials invalid or missing: " + str(e)
        processing_status["current_state"] = "failed"
        processing_status["error"] = err
        return JSONResponse(status_code=404, content={"error": err})
    except Exception as e:
        err = "AWS credentials validation failed: " + str(e)
        processing_status["current_state"] = "failed"
        processing_status["error"] = err
        return JSONResponse(status_code=404, content={"error": err})

    # Validate input S3 bucket accessibility
    try:
        s3 = boto3.client("s3")
        s3.head_bucket(Bucket=input_bucket)
    except ClientError as e:
        code = None
        try:
            code = int(e.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0))
        except Exception:
            code = None

        if code == 403:
            err = f"S3 bucket '{input_bucket}' exists but access is denied"
        elif code == 404:
            err = f"S3 bucket '{input_bucket}' does not exist"
        else:
            err = f"Unable to access S3 bucket '{input_bucket}': {str(e)}"

        processing_status["current_state"] = "failed"
        processing_status["error"] = err
        return JSONResponse(status_code=404, content={"error": err})
    except Exception as e:
        err = f"S3 bucket validation failed: {str(e)}"
        processing_status["current_state"] = "failed"
        processing_status["error"] = err
        return JSONResponse(status_code=404, content={"error": err})

    # All preflight checks passed — start the background job
    processing_status["current_state"] = "starting_s3_job"
    processing_status["error"] = None
    thread = threading.Thread(
        target=process_s3_files,
        args=(
            input_bucket,
            req.input_prefix or DEFAULT_RAW_PREFIX,
            req.processed_prefix or DEFAULT_PROCESSED_PREFIX,
            req.duplicates_prefix or DEFAULT_DUPLICATES_PREFIX,
            req.failed_prefix or DEFAULT_FAILED_PREFIX,
            req.output_bucket or DEFAULT_OUTPUT_BUCKET,
            req.output_prefix or DEFAULT_CSV_PREFIX,
            req.master_csv or DEFAULT_MASTER_CSV,
        )
    )
    thread.daemon = True
    thread.start()

    return {"status": "started"}

@app.get("/api/status")
@app.get("/api/cleaning/status")
def status():
    # AWS connectivity and S3 bucket validation
    aws_connected = False
    aws_error = None
    bucket_name = DEFAULT_RAW_BUCKET
    s3_status = {
        "bucket_name": bucket_name,
        "bucket_exists": False,
        "bucket_accessible": False,
    }

    # 1) Check AWS credentials by calling STS GetCallerIdentity (non-destructive)
    try:
        sts = boto3.client("sts")
        sts.get_caller_identity()
        aws_connected = True
    except (NoCredentialsError, ClientError, EndpointConnectionError) as e:
        aws_error = str(e)
        aws_connected = False
    except Exception as e:
        aws_error = str(e)
        aws_connected = False

    # 2) If AWS creds are valid, do lightweight HeadBucket to validate configured input bucket
    if aws_connected:
        try:
            s3 = boto3.client("s3")
            # HeadBucket is lightweight and non-destructive
            s3.head_bucket(Bucket=bucket_name)
            s3_status["bucket_exists"] = True
            s3_status["bucket_accessible"] = True
        except ClientError as e:
            code = None
            try:
                code = int(e.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0))
            except Exception:
                code = None

            # 403 means bucket exists but access denied; 404 means not found
            if code == 403:
                s3_status["bucket_exists"] = True
                s3_status["bucket_accessible"] = False
            elif code == 404:
                s3_status["bucket_exists"] = False
                s3_status["bucket_accessible"] = False
            else:
                s3_status["bucket_exists"] = False
                s3_status["bucket_accessible"] = False
            aws_error = str(e)
        except Exception as e:
            s3_status["bucket_exists"] = False
            s3_status["bucket_accessible"] = False
            aws_error = str(e)

    # Preserve existing fields exactly as before
    resp = {
        "aws_connected": bool(aws_connected),
        "s3_status": s3_status,
        "is_processing": processing_status.get("is_processing", False),
        "last_run": processing_status.get("last_run", None),
        "stats": processing_status.get("stats", None),
        "error": processing_status.get("error", None) if aws_connected and s3_status["bucket_accessible"] else (aws_error or "Unable to access S3 bucket or invalid AWS credentials")
    }

    # If processing reported an error (e.g., background job failed), prefer that and return 404
    proc_err = processing_status.get("error")
    if proc_err:
        resp["error"] = proc_err
        processing_status["current_state"] = "failed"
        processing_status["error"] = resp["error"]
        return JSONResponse(status_code=404, content=resp)

    # If AWS not connected or bucket missing/inaccessible, return 404 with error details
    if not aws_connected or not s3_status["bucket_exists"] or not s3_status["bucket_accessible"]:
        # mark overall state as failed when AWS unreachable or bucket bad
        processing_status["current_state"] = "failed"
        processing_status["error"] = resp["error"]
        return JSONResponse(status_code=404, content=resp)

    return resp
