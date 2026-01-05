"""
LLM Cleaning Service - Flask Web Service
Provides PII redaction service via REST API
"""
import os
import re
import csv
import hashlib
import tempfile
import boto3
import threading
from datetime import datetime, timezone
from flask import Flask, jsonify, request
from flask_cors import CORS
from botocore.exceptions import ClientError

from file_parser import FileParser
from pii_redactor import PIIRedactor

app = Flask(__name__)
CORS(app)

# Global state for processing status
processing_status = {
    "is_processing": False,
    "last_run": None,
    "stats": None
}

# Default configuration (can be overridden via API)
DEFAULT_RAW_BUCKET = "llm-project-dev"
DEFAULT_RAW_PREFIX = "raw/"
DEFAULT_PROCESSED_PREFIX = "processed/"
DEFAULT_DUPLICATES_PREFIX = "duplicates/"
DEFAULT_FAILED_PREFIX = "failed/"
DEFAULT_OUTPUT_BUCKET = "llm-project-dev"
DEFAULT_CSV_PREFIX = "csv/"
DEFAULT_MASTER_CSV = "taxData_reports.csv"

LOCAL_OUTPUT_DIR = "output"
os.makedirs(LOCAL_OUTPUT_DIR, exist_ok=True)


# ===================== HELPER FUNCTIONS =====================
def log(msg):
    """Log message (can be extended to use proper logging)"""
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
    local_csv_path = get_local_csv_path(master_csv)
    try:
        s3_client.download_file(
            output_bucket,
            f"{csv_prefix}{master_csv}",
            local_csv_path
        )
        log("✓ Existing CSV loaded from S3")
    except ClientError:
        log("ℹ No existing CSV found, creating new")

def upload_csv(s3_client, output_bucket, csv_prefix, master_csv):
    local_csv_path = get_local_csv_path(master_csv)
    s3_client.upload_file(
        local_csv_path,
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
    local_csv_path = get_local_csv_path(master_csv)
    file_exists = os.path.exists(local_csv_path)
    with open(local_csv_path, "a", encoding="utf-8-sig", newline="") as f:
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


# ===================== PROCESSING FUNCTION =====================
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
    """Process PDF files from S3 bucket"""
    global processing_status
    
    processing_status["is_processing"] = True
    
    try:
        s3_client = boto3.client("s3")
        
        log("═" * 60)
        log("STARTING S3 INGESTION JOB")
        log(f"Input Bucket: {raw_bucket}/{raw_prefix}")
        log(f"Output Bucket: {output_bucket}/{csv_prefix}")
        log("═" * 60)

        download_csv_if_exists(s3_client, output_bucket, csv_prefix, master_csv)
        existing_hashes = load_existing_hashes(master_csv)

        response = s3_client.list_objects_v2(Bucket=raw_bucket, Prefix=raw_prefix)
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
                    s3_client.download_fileobj(raw_bucket, key, tmp)
                    local_pdf = tmp.name

                file_hash = sha256_of_file(local_pdf)

                if file_hash in existing_hashes:
                    log("  ⚠ DUPLICATE detected → skipping")
                    move_s3_object(s3_client, raw_bucket, key, duplicates_prefix)
                    duplicates += 1
                    # Clean up temp file
                    try:
                        os.unlink(local_pdf)
                    except:
                        pass
                    continue

                parser = FileParser()
                content = parser.parse_file(local_pdf)

                redactor = PIIRedactor()
                redacted, _ = redactor.redact_pii(content)

                notice, ay, section = extract_structured_data(redacted)

                append_to_csv(master_csv, [
                    notice,
                    ay,
                    section,
                    redacted[:30000],
                    filename,
                    file_hash,
                    datetime.now(timezone.utc).isoformat()
                ])

                existing_hashes.add(file_hash)
                move_s3_object(s3_client, raw_bucket, key, processed_prefix)
                processed += 1

                log("  ✓ PROCESSED")
                
                # Clean up temp file
                try:
                    os.unlink(local_pdf)
                except:
                    pass

            except Exception as e:
                log(f"  ✖ FAILED: {str(e)}")
                move_s3_object(s3_client, raw_bucket, key, failed_prefix)
                failed += 1
                # Clean up temp file
                try:
                    os.unlink(local_pdf)
                except:
                    pass

        upload_csv(s3_client, output_bucket, csv_prefix, master_csv)

        log("")
        log("═" * 60)
        log("JOB COMPLETE")
        log(f"Processed : {processed}")
        log(f"Duplicates: {duplicates}")
        log(f"Failed    : {failed}")
        log("═" * 60)
        
        stats = {
            "processed": processed,
            "duplicates": duplicates,
            "failed": failed,
            "total": total
        }
        
        processing_status["stats"] = stats
        processing_status["last_run"] = datetime.now(timezone.utc).isoformat()
        
        return stats
        
    except Exception as e:
        log(f"❌ Processing failed: {str(e)}")
        processing_status["stats"] = {"error": str(e)}
        raise
    finally:
        processing_status["is_processing"] = False


# ===================== API ENDPOINTS =====================
@app.route('/health', methods=['GET'])
@app.route('/api/cleaning/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "service": "llm-cleaning-service"
    }), 200

@app.route('/api/info', methods=['GET'])
@app.route('/api/cleaning/info', methods=['GET'])
def info():
    """Service info endpoint"""
    return jsonify({
        "service": "LLM Cleaning Service",
        "status": "running",
        "description": "PII redaction and document cleaning service"
    }), 200

@app.route('/api/process', methods=['POST'])
@app.route('/api/cleaning/process', methods=['POST'])
def process():
    """
    Process PDF files from S3 bucket
    
    Request body (JSON):
    {
        "input_bucket": "bucket-name",          # Optional, defaults to "llm-project-dev"
        "input_prefix": "raw/",                 # Optional, defaults to "raw/"
        "output_bucket": "bucket-name",         # Optional, defaults to "llm-project-dev"
        "output_prefix": "csv/",                # Optional, defaults to "csv/"
        "master_csv": "taxData_reports.csv",    # Optional, defaults to "taxData_reports.csv"
        "processed_prefix": "processed/",       # Optional, defaults to "processed/"
        "duplicates_prefix": "duplicates/",     # Optional, defaults to "duplicates/"
        "failed_prefix": "failed/"              # Optional, defaults to "failed/"
    }
    """
    global processing_status
    
    if processing_status["is_processing"]:
        return jsonify({
            "error": "Processing is already in progress"
        }), 409
    
    data = request.get_json() or {}
    
    # Use provided values or defaults
    raw_bucket = data.get("input_bucket", DEFAULT_RAW_BUCKET)
    raw_prefix = data.get("input_prefix", DEFAULT_RAW_PREFIX)
    processed_prefix = data.get("processed_prefix", DEFAULT_PROCESSED_PREFIX)
    duplicates_prefix = data.get("duplicates_prefix", DEFAULT_DUPLICATES_PREFIX)
    failed_prefix = data.get("failed_prefix", DEFAULT_FAILED_PREFIX)
    output_bucket = data.get("output_bucket", DEFAULT_OUTPUT_BUCKET)
    csv_prefix = data.get("output_prefix", DEFAULT_CSV_PREFIX)
    master_csv = data.get("master_csv", DEFAULT_MASTER_CSV)
    
    # Validate required fields
    if not raw_bucket:
        return jsonify({"error": "input_bucket is required"}), 400
    
    # Run processing in background thread
    def run_processing():
        try:
            process_s3_files(
                raw_bucket,
                raw_prefix,
                processed_prefix,
                duplicates_prefix,
                failed_prefix,
                output_bucket,
                csv_prefix,
                master_csv
            )
        except Exception as e:
            log(f"Error in background processing: {e}")
    
    thread = threading.Thread(target=run_processing)
    thread.daemon = True
    thread.start()
    
    return jsonify({
        "status": "started",
        "message": "Processing started in background",
        "input_bucket": raw_bucket,
        "input_prefix": raw_prefix,
        "output_bucket": output_bucket,
        "output_prefix": csv_prefix
    }), 202

@app.route('/api/status', methods=['GET'])
@app.route('/api/cleaning/status', methods=['GET'])
def status():
    """Get processing status"""
    return jsonify({
        "is_processing": processing_status["is_processing"],
        "last_run": processing_status["last_run"],
        "stats": processing_status["stats"]
    }), 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
