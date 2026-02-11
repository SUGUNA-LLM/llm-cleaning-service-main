import os
import shutil
import logging
from datetime import datetime
import json
import re

# Document Handlers (Ensure these libraries are installed)
import pdfplumber
from PIL import Image
import pytesseract
from docx import Document as DocxDocument
import pandas as pd 
# from pdf2image import convert_from_path # Keep commented unless you install Poppler

# --- Configuration ---
# ⚠️ 1. UPDATE THIS PATH TO YOUR TESSERACT INSTALLATION ⚠️
TESSERACT_PATH = r'C:\Program Files\Tesseract-OCR\tesseract.exe' 
pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH

INPUT_DIR = 'input_docs'
OUTPUT_DIR_PREFIX = 'output_'
LOG_FILE = 'segregation_log_v6.txt'
CACHE_FILE = 'document_cache.json'
DEBUG_MODE = True 

# --- Logging Setup ---
logging.basicConfig(filename=LOG_FILE, level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# --- Deterministic Priority Definitions (V6 - Final & Surgically Tuned) ---
# Logic: ROC > TDS > IT > ITR > GST
# This hierarchy ensures specific source documents (TDS/IT) win over the compiled return (ITR).

# List of highly reliable ROC forms for filename matching
ROC_FILENAME_FORMS = ['MGT-7', 'MGT-7A', 'AOC-4', 'AOC-4XBRL', 'ADT-1', 'DIR-12', 'INC-20A', 'DPT-3']
# List of highly reliable ITR forms for filename matching
ITR_FILENAME_FORMS = ['ITR-V', 'ITR-1', 'ITR-2', 'ITR-3', 'ITR-4', 'ITR-5', 'ITR-6', 'ITR-7', 'COMPUTATION']

PRIORITY_RULES = [
    # PRIORITY 1: ROC (MCA) - Statutory Filings (Highest)
    ('ROC', 
     ['MGT-7', 'MGT-7A', 'MGT-9', 'AOC-4', 'AOC-4 XBRL', 'AOC-4 CFS', 'ADT-1', 'ADT-2', 'ADT-3',
      'DIR-3 KYC', 'DIR-12', 'INC-20A', 'INC-22', 'PAS-3', 'PAS-6', 'DPT-3', 'MBP-1', 'MSME-1',
      'CHG-1', 'CHG-4', 'CHG-9', 'MCA SRN', 'Certificate of Incorporation', 'CIN Number', 
      'Authorised Capital', 'Paid-up Capital', 'Shareholding Pattern', 'List of Directors', 
      'List of Shareholders', 'Board Resolution', 'Charge Creation', 'Charge Modification', 
      'Charge Satisfaction'],
     ['BSHEET_ROC', 'PLOSS_ROC', 'FIN_STATEMENT_ROC']), 

    # 🟢 PRIORITY 2: TDS - Certificates/Statements/TRACES (TDS Challan Fix Implemented)
    ('TDS', 
     ['TAN', 'TRACES', 'Form 24Q', 'Form 26AS', 'Form 26Q', 'Form 27Q', 'Form 27EQ', 'Form 27A',
      'TDS Statement', 'TCS Statement', 'Justification Report', 'Deductor', 'Deductee', 
      'TDS CPC', 'Book Identification Number', 'BIN', 'OLTAS', 'Short Deduction', 
      'Short Payment', 'Conso File', 'FUV File', 'RPU', 'Quarterly TDS Return', 
      'Form 16', 'Form 16A',
      # ⚠️ FIX: Highly specific Challan keywords
      'CHALLAN NO 281', 'BSR CODE', 'TAXPAYER\'S COUNTERFOIL', 'MAJOR HEAD 0021'],
     ['TDS_CHALLAN', 'TDS_STATEMENT']), 
     
    # PRIORITY 3: IT - Income Tax Notices/Scrutiny 
    ('IT', 
     ['Income Tax Department', 'CPC Bengaluru', 'ITBA', 'Notice u/s 133(6)', 'Notice u/s 142(1)',
      'Notice u/s 143(1)', 'Notice u/s 143(2)', 'Limited Scrutiny', 'Complete Scrutiny',
      'Reassessment Proceedings', 'Section 147', 'Section 148', 'Section 148A', 'Section 131',
      'Section 133C', 'Section 156', 'Outstanding Demand', 'Demand Notice', 'Refund Intimation',
      'Scrutiny Assessment', 'Order u/s 154', 'Order u/s 250', 'CIT(A)', 'Jurisdiction AO',
      'Faceless Assessment', 'Faceless Appeal', 'E-Proceedings', 'Digital Intimation Number',
      'CPC Communication Reference Number', 'SFT Transaction', 'High Value Transaction'],
     ['IT_NOTICE', 'ORDER_154', 'BANK_STATEMENT']), 

    # 🔴 PRIORITY 4: ITR - Return Forms, Acknowledgements, Computation (Generic Terms Removed)
    ('ITR', 
     ['ITR-V', 'ITR Acknowledgement', 'Verified Return', 'e-Verification', 'ITR-1', 'ITR-2',
      'ITR-3', 'ITR-4', 'ITR-5', 'ITR-6', 'ITR-7', 
      'Computation of Income', 'Tax Computation', 'Statement of Income', 
      'Schedule HP', 'Schedule BP', 'Schedule CG', 'Schedule OS', 'Schedule SI', 
      'Schedule FA', 'Schedule AL', 'Tax Audit Report', 'Form 3CD', 'Form 3CB', 'Form 3CA',
      'Profit and Loss Account (ITR version)', 'Balance Sheet (ITR version)', 'Audit Report UDIN',
      'ACKNOWLEDGEMENT NUMBER'], # Removed ASSESSMENT YEAR
     ['ITR_COMPUTATION']),

    # PRIORITY 5: GST - GSTR Forms/Registrations/E-Way Bill (Lowest)
    ('GST', 
     ['GSTR-1', 'GSTR-3B', 'GSTR-2A', 'GSTR-2B', 'GSTR-9', 'GSTR-9C', 'GSTR-6', 'GSTR-7',
      'GSTR-8', 'GSTR-10', 'GSTR-11', 'GSTIN', 'ARN', 'ASMT-10', 'ASMT-13', 'ASMT-14',
      'DRC-01', 'DRC-02', 'DRC-03', 'DRC-05', 'DRC-06', 'DRC-07', 'DRC-08', 'DRC-09',
      'DRC-11', 'DRC-15', 'DRC-16', 'DRC-18', 'DRC-22', 'DRC-24', 'REG-03', 'REG-10', 
      'REG-16', 'REG-17', 'REG-23', 'CMP-05', 'CMP-02', 'PMT-07', 'E-way Bill', 
      'Outward Supplies', 'Inward Supplies', 'Electronic Credit Ledger', 
      'Electronic Cash Ledger', 'HSN Summary', 'GST Audit', 'GST Scrutiny'],
     ['GST_STATEMENT']),
]

# --- Helper Functions (Text Extraction, Caching) ---
# (These remain the same as V4/V5)

def load_cache():
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_cache(cache_data):
    with open(CACHE_FILE, 'w') as f:
        json.dump(cache_data, f, indent=4)

def extract_text_from_file(filepath):
    filename = os.path.basename(filepath)
    file_extension = filename.split('.')[-1].lower()
    full_text = ""
    
    if DEBUG_MODE: print(f"\n--- Processing: {filename} ---")
    
    try:
        if file_extension == 'pdf':
            with pdfplumber.open(filepath) as pdf:
                for page in pdf.pages:
                    full_text += page.extract_text() or ""
            
            if len(full_text.strip()) < 50 and len(full_text.strip()) > 0:
                 pass
            elif len(full_text.strip()) < 50: 
                if DEBUG_MODE: print("  -> Low text content from PDF extraction. Attempting full OCR fallback.")
                
                # Basic OCR for image-only PDFs
                try:
                    from pdf2image import convert_from_path
                    images = convert_from_path(filepath)
                    for image in images:
                        full_text += pytesseract.image_to_string(image)
                except Exception as e:
                    if DEBUG_MODE: print(f"  -> Basic OCR/PDF2Image failed: {e}. Relying on sparse text.")
                        
            if DEBUG_MODE: print(f"  -> Extracted Text Length (Post-OCR): {len(full_text.strip())}")

        elif file_extension in ['png', 'jpg', 'jpeg', 'tif', 'tiff']:
            full_text = pytesseract.image_to_string(Image.open(filepath))
        
        elif file_extension == 'docx':
            doc = DocxDocument(filepath)
            for paragraph in doc.paragraphs:
                full_text += paragraph.text + "\n"
            
            if any(term.upper() in full_text.upper() for term in ['Balance Sheet', 'Profit & Loss', 'Schedule III']):
                full_text = "BSHEET_ROC " + full_text

        elif file_extension in ['xlsx', 'xls']:
            df_dict = pd.read_excel(filepath, sheet_name=None)
            excel_content_text = ""
            for sheet_name, df in df_dict.items():
                excel_content_text += df.to_string(header=True, index=False) + "\n"
            
            if any(term in excel_content_text for term in ['Assets', 'Liabilities', 'Share Capital', 'MGT-7']):
                 return "BSHEET_ROC " + excel_content_text
            if any(term in excel_content_text for term in ['Account No.', 'Statement of Transactions', 'Schedule BP']):
                 return "BANK_STATEMENT " + excel_content_text
            if any(term in excel_content_text for term in ['Deductee Name', 'TDS Deposited']):
                 return "TDS_STATEMENT " + excel_content_text
                 
            return excel_content_text 

        else:
            if DEBUG_MODE: print(f"  -> Skipping unsupported file type: {file_extension}")
            return None 

    except Exception as e:
        logging.error(f"Failed to process {filename}: {e}")
        if DEBUG_MODE: print(f"  -> ERROR: Failed to process file - {e}")
        return None

    # Use a highly aggressive replacement to ensure multi-word terms are matched
    cleaned_text = re.sub(r'\s+', ' ', full_text.strip()).upper()
    cleaned_text = cleaned_text.replace('\'', '').replace('"', '') # Remove punctuation that might break match
    return cleaned_text

# --- The Deterministic Decision Engine (Strict Priority) ---

def classify_document(filepath, text_content):
    filename = os.path.basename(filepath).upper()

    # 1. CRITICAL FILENAME CHECK (Highest Priority for ROC/ITR Forms)
    if any(form_name.upper() in filename for form_name in ROC_FILENAME_FORMS):
        reason = f"CRITICAL MATCH: Filename Contains ROC Form '{filename}'"
        if DEBUG_MODE: print(f"  -> {reason}. Classified as **ROC**.")
        return 'ROC', reason

    if any(form_name.upper() in filename for form_name in ITR_FILENAME_FORMS):
        reason = f"CRITICAL MATCH: Filename Contains ITR Form '{filename}'"
        if DEBUG_MODE: print(f"  -> {reason}. Classified as **ITR**.")
        return 'ITR', reason

    if not text_content:
        return 'OTHERS', "Text extraction failed and filename was inconclusive."
        
    # 2. CONTENT-BASED CLASSIFICATION (Following V6 Priority)
    for category, unique_terms, content_markers in PRIORITY_RULES:
        
        # Check 1: Content Markers 
        if any(marker.upper() in text_content for marker in content_markers):
            reason = f"MATCH: Highest Priority Content Marker '{category}'"
            if DEBUG_MODE: print(f"  -> {reason}. Classified as **{category}**.")
            return category, reason
            
        # Check 2: Unique Strong Terms
        if any(term.upper() in text_content for term in unique_terms):
            reason = f"MATCH: Strong Unique Term '{category}'"
            if DEBUG_MODE: print(f"  -> {reason}. Classified as **{category}**.")
            return category, reason

    # 3. Default Fallback
    reason = "FALLBACK: No deterministic unique rules matched in content."
    if DEBUG_MODE: print(f"  -> {reason}. Classified as **OTHERS**.")
    return 'OTHERS', reason

# --- Main Execution Function ---

def run_segregator(debug_mode=True):
    
    global DEBUG_MODE
    DEBUG_MODE = debug_mode
    
    if not os.path.exists(INPUT_DIR):
        print(f"Error: Input directory '{INPUT_DIR}' not found. Please create it and place your documents inside.")
        return
        
    # Create Output Directories
    categories = [rule[0] for rule in PRIORITY_RULES] + ['OTHERS']
    for cat in categories:
        os.makedirs(OUTPUT_DIR_PREFIX + cat, exist_ok=True)
    
    # Load Cache
    doc_cache = load_cache()
    logging.info("Segregation started (V6 - Final Hierarchy, TDS Challan Fix).")
    print("Starting document segregation (V6 - Final Hierarchy, TDS Challan Fix)...")

    processed_count = 0
    
    for filename in os.listdir(INPUT_DIR):
        filepath = os.path.join(INPUT_DIR, filename)
        if os.path.isfile(filepath):
            processed_count += 1
            
            # --- Get Text Content (Check Cache first) ---
            if filename in doc_cache:
                text_content = doc_cache[filename]['text']
                if DEBUG_MODE: print(f"  -> Cache HIT for {filename}.")
            else:
                text_content = extract_text_from_file(filepath)
                if text_content:
                    doc_cache[filename] = {'text': text_content, 'timestamp': datetime.now().isoformat()}
            
            # --- Deterministic Classification ---
            category, reason = classify_document(filepath, text_content)

            # --- Move File and Log Result ---
            output_folder = OUTPUT_DIR_PREFIX + category
            destination_path = os.path.join(output_folder, filename)
            
            try:
                shutil.copy(filepath, destination_path) 
                log_msg = f"File: {filename} -> {category}. Reason: {reason}"
                logging.info(log_msg)
                if DEBUG_MODE: print(f"  -> MOVED to: {output_folder}. Logged.")
                
            except Exception as e:
                error_msg = f"Failed to move {filename} to {category}: {e}"
                logging.error(error_msg)
                if DEBUG_MODE: print(f"  -> ERROR: Failed to move file - {e}")
                
    # Save updated cache and finish
    save_cache(doc_cache)
    logging.info(f"Segregation finished. {processed_count} files processed.")
    print("\nSegregation complete!")
    print(f"Processed {processed_count} files. Check '{LOG_FILE}' for details.")
    print(f"Output files are in folders starting with '{OUTPUT_DIR_PREFIX}'.")

# --- Execute Main Function ---
if __name__ == "__main__":
    run_segregator(debug_mode=True)