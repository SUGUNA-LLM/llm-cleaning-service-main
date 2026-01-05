import os
import re
import csv
import hashlib
import tempfile
import boto3
from datetime import datetime, timezone
from botocore.exceptions import ClientError

from file_parser import FileParser
from pii_redactor import PIIRedactor

# ===================== CONFIG =====================
RAW_BUCKET = "llm-project-dev"
RAW_PREFIX = "raw/"
PROCESSED_PREFIX = "processed/"
DUPLICATES_PREFIX = "duplicates/"
FAILED_PREFIX = "failed/"

OUTPUT_BUCKET = "llm-project-dev"
CSV_PREFIX = "csv/"
MASTER_CSV = "taxData_reports.csv"

LOCAL_OUTPUT_DIR = "output"
os.makedirs(LOCAL_OUTPUT_DIR, exist_ok=True)
LOCAL_CSV_PATH = os.path.join(LOCAL_OUTPUT_DIR, MASTER_CSV)

# ===================== AWS =====================
s3 = boto3.client("s3")

# ===================== HELPERS =====================
def log(msg):
    print(msg)

def progress_bar(current, total, width=30):
    filled = int(width * current / total)
    bar = "█" * filled + "░" * (width - filled)
    percent = int((current / total) * 100)
    return f"[{bar}] {percent}%"

def sha256_of_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()

def load_existing_hashes():
    hashes = set()
    if os.path.exists(LOCAL_CSV_PATH):
        with open(LOCAL_CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if "file_hash" in row:
                    hashes.add(row["file_hash"])
    return hashes

def download_csv_if_exists():
    try:
        s3.download_file(
            OUTPUT_BUCKET,
            f"{CSV_PREFIX}{MASTER_CSV}",
            LOCAL_CSV_PATH
        )
        log("✓ Existing CSV loaded from S3")
    except ClientError:
        log("ℹ No existing CSV found, creating new")

def upload_csv():
    s3.upload_file(
        LOCAL_CSV_PATH,
        OUTPUT_BUCKET,
        f"{CSV_PREFIX}{MASTER_CSV}",
        ExtraArgs={"ContentType": "text/csv"}
    )
    log("✓ CSV uploaded to output bucket")

def move_s3_object(src_key, dest_prefix):
    filename = src_key.split("/")[-1]
    dest_key = f"{dest_prefix}{filename}"
    s3.copy_object(
        Bucket=RAW_BUCKET,
        CopySource={"Bucket": RAW_BUCKET, "Key": src_key},
        Key=dest_key
    )
    s3.delete_object(Bucket=RAW_BUCKET, Key=src_key)

# ===================== CORE =====================
def append_to_csv(row):
    file_exists = os.path.exists(LOCAL_CSV_PATH)
    with open(LOCAL_CSV_PATH, "a", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        if not file_exists:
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

# ===================== MAIN WORKER =====================
def run():
    log("═" * 60)
    log("STARTING S3 INGESTION JOB")
    log(f"Bucket: {RAW_BUCKET}/{RAW_PREFIX}")
    log("═" * 60)

    download_csv_if_exists()
    existing_hashes = load_existing_hashes()

    response = s3.list_objects_v2(Bucket=RAW_BUCKET, Prefix=RAW_PREFIX)
    objects = [o for o in response.get("Contents", []) if o["Key"].lower().endswith(".pdf")]

    total = len(objects)
    log(f"Total PDFs found: {total}")
    log("")

    processed = duplicates = failed = 0

    for idx, obj in enumerate(objects, start=1):
        key = obj["Key"]
        filename = key.split("/")[-1]

        log(progress_bar(idx - 1, total) + f"  [{idx}/{total}] {filename}")

        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                s3.download_fileobj(RAW_BUCKET, key, tmp)
                local_pdf = tmp.name

            file_hash = sha256_of_file(local_pdf)

            if file_hash in existing_hashes:
                log("  ⚠ DUPLICATE detected → skipping")
                move_s3_object(key, DUPLICATES_PREFIX)
                duplicates += 1
                continue

            parser = FileParser()
            content = parser.parse_file(local_pdf)

            redactor = PIIRedactor()
            redacted, _ = redactor.redact_pii(content)

            notice, ay, section = extract_structured_data(redacted)

            append_to_csv([
                notice,
                ay,
                section,
                redacted[:30000],
                filename,
                file_hash,
                datetime.now(timezone.utc).isoformat()
            ])

            existing_hashes.add(file_hash)
            move_s3_object(key, PROCESSED_PREFIX)
            processed += 1

            log("  ✓ PROCESSED")

        except Exception as e:
            log(f"  ✖ FAILED: {str(e)}")
            move_s3_object(key, FAILED_PREFIX)
            failed += 1

    upload_csv()

    log("")
    log("═" * 60)
    log("JOB COMPLETE")
    log(f"Processed : {processed}")
    log(f"Duplicates: {duplicates}")
    log(f"Failed    : {failed}")
    log("═" * 60)

# ===================== ENTRY =====================
if __name__ == "__main__":
    run()
