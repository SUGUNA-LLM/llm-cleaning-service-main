# Complete File List - LLM Cleaning Service

## 📁 Project Structure

```
llm-cleaning-service/
│
├── 📄 Core Application Files
│   ├── app_fastapi.py           # Main FastAPI application (API endpoints, S3 processing)
│   ├── file_parser.py           # File parsing for multiple formats (PDF, TXT)
│   ├── pii_redactor.py          # PII detection and redaction engine
│   ├── requirements.txt         # Python dependencies
│   └── .env                     # Environment variables (AWS credentials)
│
├── 📁 Frontend Files
│   └── templates/
│       ├── index.html           # Main upload page (UI - optional)
│       └── result.html          # Results display page (UI - optional)
│
├── 📁 Data Files
│   └── names_db/                # Name database directory
│       ├── india_names.csv          # Indian names database
│       ├── all_indian_names.csv     # Additional names database
│       └── Names.txt                # Names text file
│
├── 📁 Generated Directories (Auto-created)
│   ├── output/                  # Local CSV output directory
│   │   └── taxData_reports.csv # Master CSV file (processed records)
│   └── __pycache__/            # Python cache files
│
├── 📁 Startup Scripts
│   ├── run.bat                 # Windows startup script
│   └── run.sh                  # Linux/Mac startup script
│
├── 📁 Testing & Documentation
│   ├── test_redact.py          # Unit tests for PII redaction
│   ├── README.md               # Project documentation
│   └── FILES_LIST.md           # This file
│
└── 📄 Legacy Files
    └── old flask app.py        # Legacy Flask application (archived)
```

---

## 📄 File Descriptions

### Core Application Files

#### **app_fastapi.py** (Main FastAPI Application)
- **Purpose**: Main FastAPI application with S3 processing pipeline
- **Framework**: FastAPI (async, modern Python web framework)
- **Port**: 5000 (configurable)
- **Key Functions**:
  - `process_s3_files()` - Core S3 processing pipeline with book detection
  - `sha256_of_file()` - File hash calculation for duplicate detection
  - `load_existing_hashes()` - Load CSV hashes to prevent duplicates
  - `download_csv_if_exists()` - Download existing master CSV from S3
  - `upload_csv()` - Upload master CSV to S3
  - `move_s3_object()` - Move files between S3 prefixes
  - `append_to_csv()` - Thread-safe CSV appending
  - `chunk_text_for_csv()` - Split text into 30k character chunks
  - `extract_structured_data()` - Extract notice type, assessment year, section
  - `progress_bar()` - Display processing progress
- **API Routes**:
  - `GET /api/cleaning/health` - Health check
  - `POST /api/cleaning/process` - Process PDFs/TXTs from S3
  - `GET /api/cleaning/status` - Get processing status
- **Features**:
  - Auto-detects books vs tax documents based on S3 folder path
  - Skips PII redaction for books (`/books/` in path)
  - Applies PII redaction for tax documents
  - 30k character chunking for CSV safety
  - Duplicate detection using SHA256 hashing
  - Automatic file organization (processed/duplicates/failed)
  - Background async processing
  - CORS middleware enabled
- **Global State**:
  - `processing_status` - Tracks current processing state, statistics, and errors
- **Configuration** (via environment variables):
  - `DEFAULT_RAW_BUCKET` - Input S3 bucket
  - `DEFAULT_RAW_PREFIX` - Input S3 prefix (raw/)
  - `DEFAULT_PROCESSED_PREFIX` - Processed files prefix
  - `DEFAULT_DUPLICATES_PREFIX` - Duplicates prefix
  - `DEFAULT_FAILED_PREFIX` - Failed files prefix
  - `DEFAULT_OUTPUT_BUCKET` - Output S3 bucket
  - `DEFAULT_CSV_PREFIX` - CSV output prefix
  - `DEFAULT_MASTER_CSV` - Master CSV filename

#### **file_parser.py** (File Parser)
- **Purpose**: Parse different file formats and extract text
- **Supported Formats**:
  - PDF (PyPDF2 or pdfplumber)
  - TXT (multiple encodings)
  - DOCX (python-docx)
  - CSV (csv module)
  - XLSX (openpyxl)
  - DOC (textract)
- **Key Functions**:
  - `parse_file()` - Main parser entry point
  - `_parse_pdf()` - PDF text extraction
  - `_parse_txt()` - Text file parsing
  - `_parse_docx()` - DOCX parsing
  - `_parse_csv()` - CSV parsing with data extraction
  - `_parse_xlsx()` - XLSX parsing
  - `fix_utf8_mojibake()` - Fix encoding issues
  - `cleanup_nested_parentheses()` - Remove nested parentheses
  - `clean_encoding_artifacts()` - Clean encoding artifacts

#### **pii_redactor.py** (PII Redactor)
- **Purpose**: Core PII detection and redaction engine
- **Redaction Pipeline** (20 steps):
  1. Remove Headers/Footers
  2. Remove Signature Text
  3. Remove To Address
  4. Remove Officer Details
  5. Remove Organizations
  6. Remove Locations
  7. Redact Emails
  8. Redact PAN Numbers
  9. Redact Phone Numbers
  10. Redact Aadhaar Numbers
  11. Redact Pincodes
  12. Redact IFSC Codes
  13. Redact Bank Accounts
  14. Redact Card Numbers
  15. Redact Dates
  16. Redact Assessment Numbers
  17. Redact Addresses
  18. Redact Uppercase Names
  19. Redact Names (from database)
  20. Line-by-Line Cleanup
- **Key Features**:
  - Duplicate prevention
  - Log deduplication
  - Smart pattern matching
  - Comprehensive logging
- **Key Functions**:
  - `redact_pii()` - Main redaction method
  - `_remove_locations()` - Remove location names
  - `_redact_address()` - Redact addresses
  - `_redact_names()` - Redact names from database
  - `_redact_line_by_line()` - Final cleanup pass

#### **requirements.txt** (Dependencies)
```
FastAPI==0.104.1
uvicorn==0.24.0
pydantic==2.5.0
boto3==1.29.7
botocore==1.32.7
python-dotenv==1.0.0
PyPDF2==3.0.1
pdfplumber==0.10.3
python-docx==1.1.0
openpyxl==3.1.2
textract==1.6.5
```

---

### Frontend Files (Optional)

#### **templates/index.html** (Main Upload Page)
- **Purpose**: Web UI for file upload (optional, can use API directly)
- **Features**:
  - Drag & drop file upload
  - Progress tracking
  - Results display

#### **templates/result.html** (Results Page)
- **Purpose**: Display processing results
- **Features**:
  - Processing statistics
  - CSV preview
  - Download links

---

### Data Files

#### **india_names.csv**
- **Purpose**: Database of Indian names for PII detection
- **Usage**: Loaded by `PIIRedactor` for name matching
- **Format**: CSV format with names

#### **all_indian_names.csv**
- **Purpose**: Additional names database
- **Usage**: Supplementary name source

#### **Names.txt**
- **Purpose**: Additional names text file
- **Usage**: Optional supplementary names

---

### Generated Files

#### **output/taxData_reports.csv** (Master CSV)
- **Purpose**: Stores all processed records
- **Structure**:
  ```csv
  notice_type,assessment_year,section,remaining,original_filename,file_hash,processed_at
  ```
- **Content**:
  - `notice_type`: "Notice" or "Book"
  - `assessment_year`: Extracted assessment year
  - `section`: Extracted tax section
  - `remaining`: Cleaned/redacted text (max 30k chars per row)
  - `original_filename`: Source PDF/TXT filename with part number
  - `file_hash`: SHA256 hash for duplicate detection
  - `processed_at`: ISO format processing timestamp
- **Created**: On first file processing
- **Updated**: Appended with each processed file
- **Uploaded to S3**: After processing completes

---

### Startup Scripts

#### **run.bat** (Windows)
```batch
@echo off
pip install -r requirements.txt
python -m uvicorn app_fastapi:app --host 0.0.0.0 --port 5000
pause
```

#### **run.sh** (Linux/Mac)
```bash
#!/bin/bash
pip install -r requirements.txt
python -m uvicorn app_fastapi:app --host 0.0.0.0 --port 5000
```

---

### Testing & Documentation Files

#### **test_redact.py**
- Unit tests for PII redaction functionality
- Tests various redaction scenarios

#### **README.md**
- Project overview and documentation
- API endpoint descriptions
- Setup and usage instructions

#### **FILES_LIST.md** (This File)
- Complete file listing and descriptions

---

## 🔄 File Dependencies

```
app_fastapi.py
  ├── file_parser.py (imports FileParser)
  ├── pii_redactor.py (imports PIIRedactor)
  └── AWS S3 (boto3 client)

pii_redactor.py
  └── names_db/
      ├── india_names.csv
      ├── all_indian_names.csv
      └── Names.txt

file_parser.py
  └── (No internal dependencies)

test_redact.py
  └── pii_redactor.py
```

---

## 📊 Processing Pipeline

```
1. User Requests: POST /api/cleaning/process
   ↓
2. Download S3 Files: raw/ prefix
   ↓
3. For Each File:
   - Download to temp
   - Calculate SHA256 hash
   - Check for duplicates (skip if found)
   - Parse file (PDF/TXT)
   - Detect book vs tax document
   - If TAX: Apply PII redaction
   - If BOOK: Skip redaction
   - Extract metadata (year, section)
   ↓
4. Text Processing:
   - Split into 30k chunks
   - Append to Master CSV
   ↓
5. File Organization:
   - Move to processed/ (success)
   - Move to duplicates/ (duplicate)
   - Move to failed/ (error)
   ↓
6. Upload Results:
   - Master CSV to S3 csv/ prefix
   ↓
7. Return Status: GET /api/cleaning/status
```

---

## 🚀 Quick Start

1. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure AWS**:
   - Set environment variables or AWS credentials
   - Create `.env` file with AWS credentials

3. **Run Server**:
   ```bash
   python -m uvicorn app_fastapi:app --host 0.0.0.0 --port 5000
   ```

4. **Process Files** (via API):
   ```bash
   curl -X POST http://localhost:5000/api/cleaning/process \
     -H "Content-Type: application/json" \
     -d '{"input_bucket": "your-bucket", "input_prefix": "raw/"}'
   ```

5. **Check Status**:
   ```bash
   curl http://localhost:5000/api/cleaning/status
   ```

---

## 📝 Key Features

- ✅ FastAPI async framework
- ✅ S3 integration (boto3)
- ✅ Book detection (skip PII for books)
- ✅ 30k character CSV chunking
- ✅ Duplicate detection (SHA256)
- ✅ Comprehensive PII redaction
- ✅ Automatic file organization
- ✅ Background processing
- ✅ Progress tracking
- ✅ CORS enabled

---

## 🔐 AWS Configuration

Required IAM permissions:
- `s3:GetObject` - Read from input bucket
- `s3:PutObject` - Write to output bucket
- `s3:ListBucket` - List objects
- `s3:DeleteObject` - Delete (move files)
- `s3:CopyObject` - Copy (move files)

Credentials sources:
- Environment variables (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`)
- AWS credentials file (`~/.aws/credentials`)
- IAM role (if on EC2)
  11. Redact Pincodes
  12. Redact IFSC Codes
  13. Redact Bank Accounts
  14. Redact Card Numbers
  15. Redact Dates
  16. Redact Assessment Numbers
  17. Redact Addresses
  18. Redact Uppercase Names
  19. Redact Names (from database)
  20. Line-by-Line Cleanup
- **Key Features**:
  - Duplicate prevention (checks if already redacted)
  - Log deduplication
  - Smart pattern matching
  - Comprehensive logging
- **Key Functions**:
  - `redact()` - Main redaction method
  - `redact_pii()` - Compatibility wrapper
  - `_remove_locations()` - Remove location names
  - `_redact_address()` - Redact addresses
  - `_redact_names()` - Redact names from database
  - `_redact_line_by_line()` - Final cleanup pass
  - `_log()` - Logging with deduplication

#### **requirements.txt** (Dependencies)
```
Flask==3.0.0
flask-cors==4.0.0
Werkzeug==3.0.1
PyPDF2==3.0.1
pdfplumber==0.10.3
python-docx==1.1.0
openpyxl==3.1.2
reportlab==4.0.7
textract==1.6.5
```

---

### Frontend Files

#### **templates/index.html** (Main Upload Page)
- **Purpose**: Main user interface for file upload
- **Features**:
  - Drag & drop file upload
  - Click to browse
  - Multiple file support (up to 500 files)
  - File validation
  - Progress bar
  - Auto-download CSV after processing
  - Redirect to results page
- **Supported Formats**: PDF, TXT, DOCX, DOC, CSV, XLSX

#### **templates/result.html** (Results Page)
- **Purpose**: Display processing results
- **Features**:
  - Redaction statistics
  - Redacted content preview
  - Download links for CSV
  - Error handling

---

### Data Files

#### **india_names.csv** (55,692 names)
- **Purpose**: Database of Indian names for PII detection
- **Usage**: Loaded by `PIIRedactor._load_indian_names()`
- **Format**: One name per line

#### **all_indian_names.csv** (Additional names)
- **Purpose**: Additional names database
- **Usage**: Loaded by `PIIRedactor._load_indian_names()`

#### **Names.txt** (Names text file)
- **Purpose**: Additional names source
- **Usage**: May be used for name loading

---

### Generated Files

#### **uploads/taxData_reports.csv** (Master CSV)
- **Purpose**: Stores all processed records
- **Structure**:
  ```csv
  notice_type,assessment_year,section,remaining,original_filename,processed_at
  ```
- **Created**: Automatically on first file upload
- **Updated**: Appended with each processed file
- **Thread-Safe**: Uses locks for concurrent writes

---

### Startup Scripts

#### **run.bat** (Windows)
```batch
@echo off
echo Installing dependencies...
pip install -r requirements.txt

echo.
echo Starting PII Redaction Tool...
echo Open your browser and navigate to: http://localhost:5000
echo.

python app.py

pause
```

#### **run.sh** (Linux/Mac)
```bash
#!/bin/bash

echo "Installing dependencies..."
pip install -r requirements.txt

echo ""
echo "Starting PII Redaction Tool..."
echo "Open your browser and navigate to: http://localhost:5000"
echo ""

python app.py
```

---

### Documentation Files

#### **README.md**
- Project overview
- Installation instructions
- Usage guide
- API endpoints
- Project structure

#### **WORKFLOW.md**
- Complete workflow documentation
- Detailed component descriptions
- Data flow diagrams
- Step-by-step process explanation

#### **VISUAL_WORKFLOW.txt**
- ASCII art visual workflow diagram
- Component relationships
- Data flow visualization

#### **FILES_LIST.md** (This File)
- Complete file listing
- File descriptions
- Purpose and usage

---

## 🔄 File Dependencies

```
app.py
  ├── file_parser.py (imports FileParser)
  ├── pii_redactor.py (imports PIIRedactor)
  └── templates/
      ├── index.html
      └── result.html

pii_redactor.py
  └── Data files:
      └── names_db/
          ├── india_names.csv
          ├── all_indian_names.csv
          └── Names.txt (optional)

file_parser.py
  └── (No internal dependencies)
```

---

## 📊 File Sizes & Statistics

- **app.py**: ~900 lines
- **file_parser.py**: ~535 lines
- **pii_redactor.py**: ~644 lines
- **index.html**: ~567 lines
- **india_names.csv**: 55,692 names
- **Total Project**: ~3,000+ lines of code

---

## 🚀 Quick Start

1. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Run Application**:
   - Windows: `run.bat`
   - Linux/Mac: `./run.sh`
   - Manual: `python app.py`

3. **Access Application**:
   - Open browser: `http://localhost:5000`

4. **Upload Files**:
   - Drag & drop or click to browse
   - Supports: PDF, TXT, DOCX, DOC, CSV, XLSX
   - Max: 500 files per upload

5. **Download Results**:
   - Master CSV auto-downloads after processing
   - Or download from results page

---

## 📝 Notes

- All uploaded files are stored in `uploads/` directory
- Master CSV is stored at `uploads/taxData_reports.csv`
- The system prevents duplicate filenames
- Thread-safe CSV writing for bulk uploads
- Maximum file size: 50MB per file
- Maximum files per upload: 500



