# Complete File List - PII Redaction Tool

## 📁 Project Structure

```
Cleaning_Script/
│
├── 📄 Core Application Files
│   ├── app.py                    # Main Flask application (API endpoints, routing)
│   ├── file_parser.py           # File parsing for multiple formats
│   ├── pii_redactor.py          # PII detection and redaction engine
│   └── requirements.txt         # Python dependencies
│
├── 📁 Frontend Files
│   └── templates/
│       ├── index.html           # Main upload page (drag & drop interface)
│       └── result.html          # Results display page
│
├── 📁 Data Files
│   ├── india_names.csv          # Indian names database (55,692 names)
│   ├── all_indian_names.csv     # Additional names database
│   └── Names.txt               # Names text file
│
├── 📁 Generated Directories (Auto-created)
│   ├── uploads/                 # Uploaded files storage
│   │   └── taxData_reports.csv # Master CSV file (all processed records)
│   ├── output/                 # Processed files storage (legacy)
│   └── __pycache__/            # Python cache files
│
├── 📁 Startup Scripts
│   ├── run.bat                 # Windows startup script
│   └── run.sh                  # Linux/Mac startup script
│
└── 📁 Documentation
    ├── README.md               # Project documentation
    ├── WORKFLOW.md             # Complete workflow documentation
    ├── VISUAL_WORKFLOW.txt     # Visual workflow diagram
    └── FILES_LIST.md           # This file
```

---

## 📄 File Descriptions

### Core Application Files

#### **app.py** (Main Flask Application)
- **Purpose**: Main Flask application with API endpoints
- **Key Functions**:
  - `upload_file()` - Handles file upload endpoint
  - `process_single_file()` - Processes single file upload
  - `process_bulk_files()` - Processes multiple files (up to 500)
  - `extract_structured_data()` - Extracts notice_type, assessment_year, section
  - `append_to_master_csv()` - Thread-safe CSV writing
  - `generate_output_files()` - Creates output files
  - `download_file()` - File download endpoint
  - `download_master_csv()` - Master CSV download
  - `clear_csv()` - Clear CSV data
- **Routes**:
  - `GET /` - Main page
  - `POST /upload` - Upload and process files
  - `GET /result` - Results page
  - `GET /download/<filename>` - Download file
  - `GET /download-master-csv` - Download master CSV
  - `GET /download-all/<base_name>/<timestamp>` - Download all files
  - `POST /clear_csv` - Clear CSV

#### **file_parser.py** (File Parser)
- **Purpose**: Parse different file formats and extract text
- **Supported Formats**:
  - PDF (PyPDF2 or pdfplumber)
  - DOCX (python-docx)
  - DOC (textract or antiword)
  - CSV (csv module with structured data extraction)
  - XLSX (openpyxl)
  - TXT (multiple encodings)
- **Key Functions**:
  - `parse_file()` - Main parser entry point
  - `_parse_pdf()` - PDF parsing
  - `_parse_docx()` - DOCX parsing
  - `_parse_csv()` - CSV parsing with structured data extraction
  - `_parse_xlsx()` - XLSX parsing
  - `fix_utf8_mojibake()` - Fix UTF-8 encoding issues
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



