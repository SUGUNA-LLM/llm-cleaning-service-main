# LLM Cleaning Service

PII redaction and document cleaning service with book detection. Processes documents from S3, intelligently detects books vs tax documents, redacts PII from tax documents, and generates cleaned CSV output.

## Description

This FastAPI service processes PDF and TXT documents from S3 buckets. It automatically detects whether a document is a book (no PII redaction) or a tax document (applies PII redaction for names, PAN numbers, emails, addresses, phone numbers, etc.), and generates cleaned CSV output files stored back to S3. Text is split into 30k character chunks for safe CSV storage.

## Run

```bash
pip install -r requirements.txt
python app_fastapi.py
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

### Health Check

```bash
curl http://localhost:5000/api/cleaning/health
```

Expected response:

```json
{ "status": "healthy" }
```

### Process PDFs from S3

Triggers processing of PDF/TXT files from an S3 bucket with automatic book vs tax document detection. Processing runs asynchronously in the background.

```bash
curl -X POST http://localhost:5000/api/cleaning/process \
  -H "Content-Type: application/json" \
  -d '{
    "input_bucket": "llm-project-dev",
    "input_prefix": "raw/",
    "output_bucket": "llm-project-dev",
    "output_prefix": "csv/",
    "master_csv": "taxData_reports.csv",
    "processed_prefix": "processed/",
    "duplicates_prefix": "duplicates/",
    "failed_prefix": "failed/"
  }'
```

**Request Body Parameters** (all optional, defaults shown):

- `input_bucket` (string): S3 bucket name for input PDFs/TXTs (default: `"llm-project-dev"`)
- `input_prefix` (string): S3 prefix/folder for input files (default: `"raw/"`)
- `output_bucket` (string): S3 bucket name for output CSV (default: `"llm-project-dev"`)
- `output_prefix` (string): S3 prefix/folder for output CSV (default: `"csv/"`)
- `master_csv` (string): Name of the output CSV file (default: `"taxData_reports.csv"`)
- `processed_prefix` (string): Prefix for successfully processed files (default: `"processed/"`)
- `duplicates_prefix` (string): Prefix for duplicate files (default: `"duplicates/"`)
- `failed_prefix` (string): Prefix for failed files (default: `"failed/"`)

**Response**:

```json
{ "status": "started" }
```

**Error Response** - If processing is already in progress:

```json
{ "error": "Processing already in progress" }
```

### Get Processing Status

Check the status of the current or last processing job.

```bash
curl http://localhost:5000/api/cleaning/status
```

**Response when idle**:

```json
{
  "server_connected": false,
  "is_processing": false,
  "current_state": "idle",
  "last_run": "2024-01-01T12:00:00.000Z",
  "stats": {
    "processed": 45,
    "duplicates": 3,
    "failed": 2,
    "total": 50
  },
  "error": null
}
```

**Response when processing**:

```json
{
  "server_connected": false,
  "is_processing": true,
  "current_state": "running",
  "last_run": null,
  "stats": null,
  "error": null
}
```

## Features

- **FastAPI Service**: Modern async Python framework
- **Book Detection**: Automatically detects books (no PII redaction) vs tax documents (applies PII redaction) based on S3 folder path
- **PII Redaction**: Removes names, PAN, emails, bank accounts, addresses, phone numbers from tax documents
- **Intelligent Processing**: Skips PII redaction for book files (detected by `/books/` in S3 path)
- **30k CSV Chunking**: Splits large documents into 30k character chunks for safe CSV storage
- **S3 Integration**: Direct S3 input/output with automatic file organization
- **Duplicate Detection**: Uses SHA256 file hashing to prevent duplicate processing
- **Error Handling**: Automatic categorization into processed/duplicates/failed folders
- **Asynchronous Processing**: Background job processing with status tracking
- **Progress Reporting**: Real-time progress bar and processing statistics

## Output CSV Format

The generated CSV contains the following columns:

- `notice_type`: Type of document ("Notice" for tax docs, "Book" for books)
- `assessment_year`: Assessment year extracted from document (or "N/A" for books)
- `section`: Section reference extracted from document (or "N/A" for books)
- `remaining`: Cleaned/redacted text content (30k char chunks)
- `original_filename`: Original PDF/TXT filename with part number if split
- `file_hash`: SHA256 hash of the file (for duplicate detection)
- `processed_at`: ISO timestamp of processing

## Processing Logic

1. **File Detection**: Each PDF/TXT is downloaded from S3 `raw/` prefix
2. **Book Detection**: If S3 path contains `/books/`, file is marked as book (skip PII redaction)
3. **Content Parsing**: PDF/TXT text is extracted
4. **PII Redaction** (Tax docs only): Names, PAN, emails, addresses, phone numbers are redacted
5. **Data Extraction**: Assessment year and section are extracted from tax documents
6. **CSV Chunking**: Text is split into 30k character chunks
7. **CSV Append**: Each chunk is appended as a row to the master CSV
8. **File Organization**: Original files are moved to:
   - `processed/` - Successfully processed
   - `duplicates/` - Duplicate file (same hash found)
   - `failed/` - Processing errors
9. **S3 Upload**: Final CSV is uploaded to S3 `csv/` prefix

## Endpoint Summary

- `GET /api/cleaning/health` - Health check
- `POST /api/cleaning/process` - Process PDFs/TXTs from S3
- `GET /api/cleaning/status` - Get processing status
