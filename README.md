# LLM Cleaning Service

PII redaction and document cleaning service. Processes documents from S3, redacts PII, and generates cleaned CSV output.

## Description

This service processes PDF documents from S3 buckets, redacts PII (names, PAN numbers, emails, addresses, etc.), and generates cleaned CSV output files stored back to S3.

## Run

```bash
pip install -r requirements.txt
python app_service.py
```

Service runs on `http://localhost:5000`

## AWS Configuration

The service uses AWS credentials from:

- Environment variables (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`)
- AWS credentials file (`~/.aws/credentials`)
- IAM role (if running on EC2)

Ensure your AWS credentials have permissions to:

- Read from the input S3 bucket/prefix
- Write to the output S3 bucket/prefix
- List objects in the input bucket

## API Endpoints

**Note:** All endpoints are available under both `/api/cleaning/*` (service-specific prefix) and legacy paths for backward compatibility.

### Health Check

```bash
curl http://localhost:5000/health
# or
curl http://localhost:5000/api/cleaning/health
```

Expected response:

```json
{ "status": "healthy", "service": "llm-cleaning-service" }
```

### Get Service Info

```bash
curl http://localhost:5000/api/info
# or
curl http://localhost:5000/api/cleaning/info
```

Expected response:

```json
{
  "service": "LLM Cleaning Service",
  "status": "running",
  "description": "PII redaction and document cleaning service"
}
```

### Process PDFs from S3

Triggers processing of PDF files from an S3 bucket. Processing runs asynchronously in the background.

```bash
curl -X POST http://localhost:5000/api/process \
  -H "Content-Type: application/json" \
  -d '{
    "input_bucket": "llm-project-dev",
    "input_prefix": "raw/",
    "output_bucket": "llm-project-dev",
    "output_prefix": "csv/",
    "master_csv": "taxData_reports.csv"
  }'
# or
curl -X POST http://localhost:5000/api/cleaning/process \
  -H "Content-Type: application/json" \
  -d '{
    "input_bucket": "llm-project-dev",
    "input_prefix": "raw/",
    "output_bucket": "llm-project-dev",
    "output_prefix": "csv/",
    "master_csv": "taxData_reports.csv"
  }'
```

**Request Body Parameters** (all optional, defaults shown):

- `input_bucket` (string): S3 bucket name for input PDFs (default: `"llm-project-dev"`)
- `input_prefix` (string): S3 prefix/folder for input PDFs (default: `"raw/"`)
- `output_bucket` (string): S3 bucket name for output CSV (default: `"llm-project-dev"`)
- `output_prefix` (string): S3 prefix/folder for output CSV (default: `"csv/"`)
- `master_csv` (string): Name of the output CSV file (default: `"taxData_reports.csv"`)
- `processed_prefix` (string): Prefix for processed files (default: `"processed/"`)
- `duplicates_prefix` (string): Prefix for duplicate files (default: `"duplicates/"`)
- `failed_prefix` (string): Prefix for failed files (default: `"failed/"`)

**Response (202 Accepted)**:

```json
{
  "status": "started",
  "message": "Processing started in background",
  "input_bucket": "llm-project-dev",
  "input_prefix": "raw/",
  "output_bucket": "llm-project-dev",
  "output_prefix": "csv/"
}
```

**Error Response (409 Conflict)** - If processing is already in progress:

```json
{
  "error": "Processing is already in progress"
}
```

**Minimal Request** (uses all defaults):

```bash
curl -X POST http://localhost:5000/api/process \
  -H "Content-Type: application/json" \
  -d '{}'
```

### Get Processing Status

Check the status of the current or last processing job.

```bash
curl http://localhost:5000/api/status
# or
curl http://localhost:5000/api/cleaning/status
```

**Response**:

```json
{
  "is_processing": false,
  "last_run": "2024-01-01T12:00:00Z",
  "stats": {
    "processed": 10,
    "duplicates": 2,
    "failed": 1,
    "total": 13
  }
}
```

**Response when processing is in progress**:

```json
{
  "is_processing": true,
  "last_run": null,
  "stats": null
}
```

## Features

- Process PDF documents from S3
- Redact PII: names, PAN, emails, bank accounts, addresses, phone numbers
- Generate cleaned CSV output
- S3 integration for input/output
- Duplicate detection using file hashes
- Automatic file organization (processed/duplicates/failed)
- Asynchronous processing

## Output CSV Format

The generated CSV contains the following columns:

- `notice_type`: Type of notice (e.g., "Notice")
- `assessment_year`: Assessment year extracted from document
- `section`: Section reference extracted from document
- `remaining`: Cleaned text content (PII redacted)
- `original_filename`: Original PDF filename
- `file_hash`: SHA256 hash of the file (for duplicate detection)
- `processed_at`: ISO timestamp of processing

## Endpoint Summary

All endpoints are available under both `/api/cleaning/*` (service-specific prefix) and legacy paths.

- `GET /health` or `GET /api/cleaning/health` - Health check
- `GET /api/info` or `GET /api/cleaning/info` - Get service information
- `POST /api/process` or `POST /api/cleaning/process` - Process PDFs from S3
- `GET /api/status` or `GET /api/cleaning/status` - Get processing status
