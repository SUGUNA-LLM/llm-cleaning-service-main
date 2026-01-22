# LLM Cleaning Service 🧹📄

A production-ready **PII redaction and document cleaning service** that processes PDF documents from Amazon S3, redacts sensitive information, generates cleaned CSV output, and **persists job execution status in PostgreSQL (AWS RDS)**.

---

## 🔍 What This Service Does

- Reads PDF documents from an S3 `raw/` folder
- Redacts PII (PAN, names, emails, phone numbers, addresses, etc.)
- Detects duplicate files using SHA256 hashing
- Writes cleaned text into a master CSV file
- Moves files into appropriate S3 folders:
  - `processed/`
  - `duplicates/`
  - `failed/`
- **Tracks every cleaning run in PostgreSQL**, including:
  - Job status (RUNNING / SUCCESS / FAILED)
  - File counts (raw, processed, duplicate, failed)
  - Start & finish timestamps
  - Error messages (if any)

---

## 🏗 Architecture Overview


---

## ⚙️ Tech Stack

- Python 3.14
- FastAPI
- AWS S3
- PostgreSQL (AWS RDS)
- psycopg2
- boto3
- python-dotenv
- Background processing using threads

---

## 📁 Folder Structure


---

## 🔐 Environment Configuration (.env)

Create a `.env` file in the project root:

```env
# ======================
# AWS CONFIG
# ======================
AWS_ACCESS_KEY_ID=your_key
AWS_SECRET_ACCESS_KEY=your_secret
AWS_DEFAULT_REGION=ap-south-1

# ======================
# DEFAULT S3 CONFIG
# ======================
DEFAULT_RAW_BUCKET=llm-project-dev
DEFAULT_RAW_PREFIX=raw/

DEFAULT_OUTPUT_BUCKET=llm-project-dev
DEFAULT_CSV_PREFIX=csv/

DEFAULT_PROCESSED_PREFIX=processed/
DEFAULT_DUPLICATES_PREFIX=duplicates/
DEFAULT_FAILED_PREFIX=failed/

DEFAULT_MASTER_CSV=taxData_reports.csv

# ======================
# DATABASE CONFIG
# ======================
DATABASE_URL=postgresql://username:password@host:5432/postgres


🗄 Database Table Used

Table name: cleaning_service_status

Tracks each cleaning job:

job_id (UUID)

status (RUNNING / SUCCESS / FAILED)

raw_count

raw_remaining

processed_count

duplicate_count

failed_count

started_at

finished_at

error_message

📦 Install Dependencies
pip install -r requirements.txt


Or manually:

pip install fastapi uvicorn boto3 psycopg2-binary python-dotenv

✅ Test Database Connection (Recommended)

Before running the service:

python test_db.py


Expected output:

Connecting to DB...
DB URL: postgresql://...
Connected successfully!

▶️ Run the Service
python -m uvicorn app_fastapi:app --host 0.0.0.0 --port 5000


Service will start at:

http://localhost:5000

🌐 API Endpoints
Health Check
GET /health
GET /api/cleaning/health


Response:

{ "status": "healthy" }

Trigger Cleaning Process (Async)
POST /api/cleaning/process


Minimal request:

curl -X POST http://localhost:5000/api/cleaning/process \
  -H "Content-Type: application/json" \
  -d '{}'


Response:

{ "status": "started" }


➡️ Processing runs in the background

Check In-Memory Service Status
GET /api/cleaning/status


Response:

{
  "is_processing": false,
  "job_id": "uuid",
  "last_run": "2026-01-08T06:58:00Z",
  "stats": {
    "processed": 4,
    "duplicates": 2,
    "failed": 1,
    "total": 7
  }
}

🧪 How to Test End-to-End

Upload PDF files into:

s3://llm-project-dev/raw/


Start the service

Call:

POST /api/cleaning/process


Verify:

Files moved to correct S3 folders

CSV updated in csv/

PostgreSQL table updated:

SELECT * FROM cleaning_service_status
ORDER BY started_at DESC;

🎯 Current Status

✅ S3 integration
✅ PII redaction
✅ Duplicate detection
✅ CSV generation
✅ PostgreSQL job tracking
✅ Production-ready pipeline