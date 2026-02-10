"""
LLM Cleaning Service - FastAPI Web Service
Updated: Added Book Detection (Skip PII) + 30k CSV Logic
"""

import os
import re
import csv
import sys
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
    "current_state": "idle",
    "last_run": None,
    "stats": None,
    "error": None
}

# ===================== CONFIG =====================
DEFAULT_RAW_BUCKET = os.getenv("DEFAULT_RAW_BUCKET", "llm-project-dev")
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
        s3_client.download_file(output_bucket, f"{csv_prefix}{master_csv}", get_local_csv_path(master_csv))
        log("✓ Existing CSV loaded from S3")
    except ClientError:
        log("ℹ No existing CSV found, creating new")

def upload_csv(s3_client, output_bucket, csv_prefix, master_csv):
    s3_client.upload_file(get_local_csv_path(master_csv), output_bucket, f"{csv_prefix}{master_csv}", ExtraArgs={"ContentType": "text/csv"})
    log("✓ CSV uploaded to output bucket")

def move_s3_object(s3_client, raw_bucket, src_key, dest_prefix):
    filename = src_key.split("/")[-1]
    dest_key = f"{dest_prefix}{filename}"
    s3_client.copy_object(Bucket=raw_bucket, CopySource={"Bucket": raw_bucket, "Key": src_key}, Key=dest_key)
    s3_client.delete_object(Bucket=raw_bucket, Key=src_key)

def append_to_csv(master_csv, row):
    path = get_local_csv_path(master_csv)
    exists = os.path.exists(path)
    try:
        csv.field_size_limit(sys.maxsize)
    except Exception: pass
    with open(path, "a", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        if not exists:
            writer.writerow(["notice_type", "assessment_year", "section", "remaining", "original_filename", "file_hash", "processed_at"])
        writer.writerow(row)

def chunk_text_for_csv(text, max_chars=30000):
    if not text: return [""]
    return [text[i : i + max_chars] for i in range(0, len(text), max_chars)]

def extract_structured_data(text):
    ay = ""
    sec = ""
    ay_match = re.search(r"\b20\d{2}[-/]\d{2}\b", text)
    sec_match = re.search(r"(?:section|u/s)\s*(\d+)", text, re.I)
    if ay_match: ay = ay_match.group(0)
    if sec_match: sec = sec_match.group(1)
    return "Notice", ay, sec

# ===================== CORE PROCESS =====================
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
    """
    Core S3 processing pipeline:
    - Downloads PDFs from raw/
    - Detects Book vs Tax Document using folder path
    - Applies PII redaction ONLY for tax documents
    - Splits text into 30k CSV-safe rows
    - Uploads final CSV to S3 (only if created)
    """

    global processing_status
    processing_status["is_processing"] = True
    processing_status["current_state"] = "running"

    try:
        s3_client = boto3.client("s3")

        log("═" * 60)
        log("STARTING S3 JOB (Auto-detecting Books vs Tax Docs)")
        log("═" * 60)

        # Load existing CSV (if any) to avoid duplicates
        download_csv_if_exists(s3_client, output_bucket, csv_prefix, master_csv)
        existing_hashes = load_existing_hashes(master_csv)

        # List all PDFs under raw/
        response = s3_client.list_objects_v2(Bucket=raw_bucket, Prefix=raw_prefix)
        objects = [
            o for o in response.get("Contents", [])
            if o["Key"].lower().endswith((".pdf", ".txt"))
        ]

        processed = duplicates = failed = 0
        total = len(objects)

        for idx, obj in enumerate(objects, start=1):
            key = obj["Key"]
            filename = key.split("/")[-1]
            log(progress_bar(idx - 1, total) + f"  [{idx}/{total}] {filename}")

            try:
                # Download PDF to temp file
                with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                    s3_client.download_fileobj(raw_bucket, key, tmp)
                    local_pdf = tmp.name

                # Hash for duplicate detection
                file_hash = sha256_of_file(local_pdf)
                if file_hash in existing_hashes:
                    log("  ⚠ DUPLICATE detected → skipping")
                    move_s3_object(s3_client, raw_bucket, key, duplicates_prefix)
                    duplicates += 1
                    os.unlink(local_pdf)
                    continue

                # Parse PDF content
                parser = FileParser()
                raw_content = parser.parse_file(local_pdf)

                # Decide Book vs Tax Doc based on S3 folder
                key_lower = key.lower()
                is_book = "/books/" in key_lower

                if is_book:
                    log("  📖 BOOK detected → PII redaction skipped")
                    final_text = raw_content
                    notice, ay, section = "Book", "N/A", "N/A"
                else:
                    log("  ⚖ TAX document detected → Applying PII redaction")
                    redactor = PIIRedactor()
                    final_text, _ = redactor.redact_pii(raw_content)
                    notice, ay, section = extract_structured_data(final_text)

                # Split text into CSV-safe chunks (30k chars)
                text_segments = chunk_text_for_csv(final_text, max_chars=30000)

                for part_idx, segment in enumerate(text_segments):
                    row_filename = (
                        f"{filename}::part_{part_idx}"
                        if len(text_segments) > 1
                        else filename
                    )

                    append_to_csv(
                        master_csv,
                        [
                            notice,
                            ay,
                            section,
                            segment,
                            row_filename,
                            file_hash,
                            datetime.now(timezone.utc).isoformat(),
                        ],
                    )

                existing_hashes.add(file_hash)
                move_s3_object(s3_client, raw_bucket, key, processed_prefix)
                processed += 1
                os.unlink(local_pdf)

            except Exception as e:
                log(f"  ✖ FAILED: {str(e)}")
                move_s3_object(s3_client, raw_bucket, key, failed_prefix)
                failed += 1

        # ✅ SAFE CSV UPLOAD (FIX)
        csv_path = get_local_csv_path(master_csv)
        if os.path.exists(csv_path):
            upload_csv(s3_client, output_bucket, csv_prefix, master_csv)
        else:
            log("ℹ No CSV generated — skipping upload")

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
        raise

    else:
        processing_status["current_state"] = "completed"

    finally:
        processing_status["is_processing"] = False

# ===================== API ENDPOINTS (UNCHANGED) =====================
class ProcessRequest(BaseModel):
    input_bucket: Optional[str] = None
    input_prefix: Optional[str] = None
    output_bucket: Optional[str] = None
    output_prefix: Optional[str] = None
    master_csv: Optional[str] = None
    processed_prefix: Optional[str] = None
    duplicates_prefix: Optional[str] = None
    failed_prefix: Optional[str] = None

@app.get("/api/cleaning/health")
def health(): return {"status": "healthy"}

@app.post("/api/cleaning/process")
def process(req: ProcessRequest):
    if processing_status["is_processing"]: return {"error": "Processing already in progress"}
    processing_status["current_state"] = "starting_s3_job"
    thread = threading.Thread(target=process_s3_files, args=(
        req.input_bucket or DEFAULT_RAW_BUCKET,
        req.input_prefix or DEFAULT_RAW_PREFIX,
        req.processed_prefix or DEFAULT_PROCESSED_PREFIX,
        req.duplicates_prefix or DEFAULT_DUPLICATES_PREFIX,
        req.failed_prefix or DEFAULT_FAILED_PREFIX,
        req.output_bucket or DEFAULT_OUTPUT_BUCKET,
        req.output_prefix or DEFAULT_CSV_PREFIX,
        req.master_csv or DEFAULT_MASTER_CSV,
    ))
    thread.daemon = True
    thread.start()
    return {"status": "started"}

@app.get("/api/cleaning/status")
def status(): return processing_status