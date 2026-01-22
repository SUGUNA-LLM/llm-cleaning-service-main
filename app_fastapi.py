"""
LLM Cleaning Service - FastAPI Web Service
+ PostgreSQL job status persistence
"""

import os
from dotenv import load_dotenv
from fastapi import Body

# 🔴 MUST BE FIRST
load_dotenv(dotenv_path=".env", override=True)

import re
import csv
import hashlib
import tempfile
import boto3
import threading
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from botocore.exceptions import ClientError, NoCredentialsError, EndpointConnectionError

from file_parser import FileParser
from pii_redactor import PIIRedactor
from db_status import (
    create_cleaning_job,
    update_counts,
    mark_success,
    mark_failed,
    fetch_cleaning_jobs,
)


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
    "error": None,
    "job_id": None,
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


# ===================== HELPERS =====================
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
    path = get_local_csv_path(master_csv)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("file_hash"):
                    hashes.add(row["file_hash"])
    return hashes


def append_to_csv(master_csv, row):
    path = get_local_csv_path(master_csv)
    exists = os.path.exists(path)
    with open(path, "a", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        if not exists:
            writer.writerow(
                [
                    "notice_type",
                    "assessment_year",
                    "section",
                    "remaining",
                    "original_filename",
                    "file_hash",
                    "processed_at",
                ]
            )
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


# ===================== CORE PROCESS =====================
def log(msg):
    print(msg, flush=True)


def process_s3_files(
    raw_bucket=DEFAULT_RAW_BUCKET,
    raw_prefix=DEFAULT_RAW_PREFIX,
    processed_prefix=DEFAULT_PROCESSED_PREFIX,
    duplicates_prefix=DEFAULT_DUPLICATES_PREFIX,
    failed_prefix=DEFAULT_FAILED_PREFIX,
    output_bucket=DEFAULT_OUTPUT_BUCKET,
    csv_prefix=DEFAULT_CSV_PREFIX,
    master_csv=DEFAULT_MASTER_CSV,
):

    global processing_status

    processing_status["is_processing"] = True
    job_id = create_cleaning_job()
    log(f"🚀 Cleaning job started | job_id={job_id}")

    processing_status["job_id"] = job_id

    processed = duplicates = failed = 0

    try:
        s3 = boto3.client("s3")

        response = s3.list_objects_v2(
            # Bucket=DEFAULT_RAW_BUCKET,
            # Prefix=DEFAULT_RAW_PREFIX
            Bucket=raw_bucket,
            Prefix=raw_prefix,
        )

        objects = [
            o for o in response.get("Contents", []) if o["Key"].lower().endswith(".pdf")
        ]

        total = len(objects)
        # existing_hashes = load_existing_hashes(DEFAULT_MASTER_CSV)
        existing_hashes = load_existing_hashes(master_csv)

        log(f"📄 Total PDFs found in raw/: {total}")

        for obj in objects:
            key = obj["Key"]
            log(f"➡️ Processing file: {os.path.basename(key)}")

            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                    # s3.download_fileobj(DEFAULT_RAW_BUCKET, key, tmp)
                    s3.download_fileobj(raw_bucket, key, tmp)

                    local_pdf = tmp.name

                file_hash = sha256_of_file(local_pdf)

                if file_hash in existing_hashes:
                    duplicates += 1

                    dest = duplicates_prefix

                    log(f"⚠️ DUPLICATE detected: {os.path.basename(key)}")

                else:
                    content = FileParser().parse_file(local_pdf)
                    redacted, _ = PIIRedactor().redact_pii(content)
                    notice, ay, section = extract_structured_data(redacted)

                    append_to_csv(
                        master_csv,
                        [
                            notice,
                            ay,
                            section,
                            redacted[:30000],
                            os.path.basename(key),
                            file_hash,
                            datetime.now(timezone.utc).isoformat(),
                        ],
                    )

                    processed += 1
                    log(f"✅ PROCESSED successfully: {os.path.basename(key)}")

                    existing_hashes.add(file_hash)

                    dest = processed_prefix

                s3.copy_object(
                    Bucket=raw_bucket,
                    CopySource={"Bucket": raw_bucket, "Key": key},
                    Key=f"{dest}{os.path.basename(key)}",
                )

                # s3.delete_object(Bucket=DEFAULT_RAW_BUCKET, Key=key)
                s3.delete_object(Bucket=raw_bucket, Key=key)

                os.unlink(local_pdf)

            # except Exception:
            # failed += 1
            except Exception as e:
                failed += 1
                log(f"❌ FAILED processing: {os.path.basename(key)} | error={e}")

            update_counts(
                job_id,
                raw_count=total,
                raw_remaining=total - (processed + duplicates + failed),
                processed_count=processed,
                duplicate_count=duplicates,
                failed_count=failed,
            )
        log(f"🏁 Cleaning job completed | job_id={job_id}")

        mark_success(job_id)

        processing_status["stats"] = {
            "processed": processed,
            "duplicates": duplicates,
            "failed": failed,
            "total": total,
        }
        processing_status["last_run"] = datetime.now(timezone.utc).isoformat()

    except Exception as e:
        processing_status["current_state"] = "failed"
        processing_status["error"] = str(e)
        log(f"🔥 JOB FAILED | job_id={job_id} | error={e}")
        mark_failed(job_id, str(e))
        raise
    else:
        processing_status["current_state"] = "completed"
        processing_status["error"] = None

    finally:
        processing_status["is_processing"] = False


# ===================== API =====================
class ProcessRequest(BaseModel):
    input_bucket: Optional[str] = None
    input_prefix: Optional[str] = None
    output_bucket: Optional[str] = None
    output_prefix: Optional[str] = None
    master_csv: Optional[str] = None
    processed_prefix: Optional[str] = None
    duplicates_prefix: Optional[str] = None
    failed_prefix: Optional[str] = None


@app.post("/api/cleaning/process")


# def process(req: ProcessRequest = Body(default={})):
def process(req: ProcessRequest = Body(default_factory=ProcessRequest)):

    # def process(req: ProcessRequest):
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
        ),
    )
    thread.daemon = True
    thread.start()

    return {"status": "started"}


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
                code = int(
                    e.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
                )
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
        "error": (
            processing_status.get("error", None)
            if aws_connected and s3_status["bucket_accessible"]
            else (aws_error or "Unable to access S3 bucket or invalid AWS credentials")
        ),
    }

    # If processing reported an error (e.g., background job failed), prefer that and return 404
    proc_err = processing_status.get("error")
    if proc_err:
        resp["error"] = proc_err
        processing_status["current_state"] = "failed"
        processing_status["error"] = resp["error"]
        return JSONResponse(status_code=404, content=resp)

    # If AWS not connected or bucket missing/inaccessible, return 404 with error details
    if (
        not aws_connected
        or not s3_status["bucket_exists"]
        or not s3_status["bucket_accessible"]
    ):
        # mark overall state as failed when AWS unreachable or bucket bad
        processing_status["current_state"] = "failed"
        processing_status["error"] = resp["error"]
        return JSONResponse(status_code=404, content=resp)

    return resp


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/api/cleaning/logs")
def get_cleaning_logs(limit: int = 50):
    """
    Returns recent cleaning service job logs from PostgreSQL
    """
    return {
        "service": "llm-cleaning-service",
        "count": limit,
        "jobs": fetch_cleaning_jobs(limit),
    }
