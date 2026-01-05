from __future__ import annotations, print_function, unicode_literals

import os
import re
from typing import Optional

def fix_utf8_mojibake(text):
    """
    Fix UTF-8 text that was incorrectly decoded as Latin-1 (like Hindi/Devanagari text).
    Pattern: "à¤­à¤¾à¤°à¤¤" should be "भारत"
    This happens when UTF-8 bytes are interpreted as Latin-1 characters.
    """
    if not text:
        return text
    
    try:
        # Check if text contains patterns that suggest UTF-8 mojibake
        # Pattern: sequences like "à¤" which are UTF-8 bytes interpreted as Latin-1
        # Common patterns: à¤, à¥, à¦, etc. (UTF-8 byte sequences for Devanagari)
        has_mojibake_pattern = False
        
        # Check for common UTF-8 mojibake patterns
        mojibake_patterns = [
            'à¤',  # Common UTF-8 byte sequence for Devanagari
            'à¥',  # Another common pattern
            'à¦',  # Another pattern
            'à§',  # Another pattern
        ]
        
        for pattern in mojibake_patterns:
            if pattern in text:
                has_mojibake_pattern = True
                break
        
        if has_mojibake_pattern:
            # Try to fix: re-encode as Latin-1 to get original bytes, then decode as UTF-8
            try:
                # Encode as Latin-1 to get the original bytes
                bytes_data = text.encode('latin-1')
                # Decode as UTF-8 to get the correct text
                fixed_text = bytes_data.decode('utf-8')
                
                # Verify the fix produced valid text (check for common valid characters)
                # If the fixed text has significantly more valid Unicode characters, use it
                if len(fixed_text) > 0:
                    # Check if fixed text contains valid Devanagari or other Unicode ranges
                    has_valid_unicode = any(
                        '\u0900' <= char <= '\u097F' or  # Devanagari
                        '\u0980' <= char <= '\u09FF' or  # Bengali
                        '\u0A00' <= char <= '\u0A7F' or  # Gurmukhi
                        char.isprintable()
                        for char in fixed_text[:100]  # Check first 100 chars
                    )
                    
                    if has_valid_unicode:
                        return fixed_text
            except (UnicodeEncodeError, UnicodeDecodeError):
                # If that fails, return original text
                pass
            except Exception:
                # Any other error, return original text
                pass
    except Exception:
        pass
    
    return text

def cleanup_nested_parentheses(text):
    """
    Clean up nested parentheses in redaction markers.
    Converts patterns like ((((name)))) or (((name))) or ((name)) to (name)
    Aggressively removes all nested parentheses.
    Very aggressive cleanup to ensure all nested parentheses are removed.
    Processes line by line to ensure every occurrence is fixed.
    """
    if not text:
        return text
    
    # Process line by line to ensure every line is cleaned
    lines = text.split('\n')
    cleaned_lines = []
    
    # Pattern: Match 2 or more opening parentheses, field name, 2 or more closing parentheses
    # This pattern will match: ((name)), (((name))), ((((name)))), etc.
    nested_pattern = r'\(+([a-z]+)\)+'
    
    def replace_nested(match):
        field_name = match.group(1)
        return f"({field_name})"
    
    for line in lines:
        cleaned_line = line
        
        # Aggressive cleanup: keep applying until no more changes
        max_iterations = 100  # Very high to handle any depth
        iteration = 0
        
        while iteration < max_iterations:
            original_line = cleaned_line
            
            # Apply the replacement globally - this will catch all nested patterns
            cleaned_line = re.sub(nested_pattern, replace_nested, cleaned_line)
            
            # Also handle cases with spaces: (( (name) )) -> (name)
            nested_with_spaces_pattern = r'\(+\s*\(([a-z]+)\)\s*\)+'
            cleaned_line = re.sub(nested_with_spaces_pattern, r'(\1)', cleaned_line)
            
            # Check if we made any changes
            if cleaned_line == original_line:
                break
            
            iteration += 1
        
        # Final aggressive passes: ensure we haven't missed anything
        # Apply multiple passes to catch any remaining nested patterns
        for _ in range(50):
            cleaned_line = re.sub(nested_pattern, replace_nested, cleaned_line)
            cleaned_line = re.sub(nested_pattern, r'(\1)', cleaned_line)
        
        # One final check: if there are still nested parentheses, keep cleaning
        original_line = cleaned_line
        while re.search(nested_pattern, cleaned_line):
            cleaned_line = re.sub(nested_pattern, r'(\1)', cleaned_line)
            # Safety check to prevent infinite loop
            if cleaned_line == original_line:
                break
            original_line = cleaned_line
        
        cleaned_lines.append(cleaned_line)
    
    # Join lines back together
    cleaned_text = '\n'.join(cleaned_lines)
    
    # Final pass on the entire text to catch any cross-line issues
    # Multiple aggressive passes to ensure all nested parentheses are removed
    for _ in range(100):
        cleaned_text = re.sub(nested_pattern, r'(\1)', cleaned_text)
    
    # One more final check - keep cleaning until no more nested parentheses exist
    max_final_iterations = 50
    for _ in range(max_final_iterations):
        original_cleaned = cleaned_text
        cleaned_text = re.sub(nested_pattern, r'(\1)', cleaned_text)
        if cleaned_text == original_cleaned:
            break
    
    return cleaned_text

def clean_encoding_artifacts(text):
    """
    Clean unwanted encoding artifacts like â€", â€", â€", etc.
    These are typically mojibake from incorrect encoding/decoding of special characters.
    Also fixes UTF-8 text incorrectly decoded as Latin-1 (like Hindi/Devanagari).
    """
    if not text:
        return text
    
    # First, try to fix UTF-8 mojibake (Hindi/Devanagari text incorrectly decoded)
    text = fix_utf8_mojibake(text)
    
    # Clean up nested parentheses in redaction markers
    text = cleanup_nested_parentheses(text)
    
    # Common encoding artifacts and their replacements
    # Remove unwanted quote symbols from encoding issues, but keep legitimate quotes
    replacements = {
        'â€"': '-',  # Em dash incorrectly decoded
        'â€"': '-',  # En dash incorrectly decoded
        'â€"': '',  # Left double quotation mark incorrectly decoded - remove unwanted
        'â€"': '',  # Right double quotation mark incorrectly decoded - remove unwanted
        'â€\x99': '',  # Right single quotation mark incorrectly decoded - remove unwanted
        'â€\x98': '',  # Left single quotation mark incorrectly decoded - remove unwanted
        'â€"': '...',  # Ellipsis incorrectly decoded
        'â€"': '€',  # Euro sign incorrectly decoded
        'â€™': '',  # Right single quotation mark - remove unwanted encoding artifact
        'â€œ': '',  # Left double quotation mark - remove unwanted encoding artifact
        'â€\x9d': '',  # Right double quotation mark - remove unwanted encoding artifact
    }
    
    # Apply replacements
    cleaned_text = text
    for artifact, replacement in replacements.items():
        cleaned_text = cleaned_text.replace(artifact, replacement)
    
    # Fix common UTF-8 mojibake patterns - remove unwanted quote artifacts
    cleaned_text = re.sub(r'â€"', '-', cleaned_text)  # Em dash
    cleaned_text = re.sub(r'â€"', '-', cleaned_text)  # En dash
    cleaned_text = re.sub(r'â€"', '', cleaned_text)  # Left quote artifact - remove
    cleaned_text = re.sub(r'â€"', '', cleaned_text)  # Right quote artifact - remove
    cleaned_text = re.sub(r'â€™', '', cleaned_text)  # Apostrophe artifact - remove unwanted
    cleaned_text = re.sub(r'â€œ', '', cleaned_text)  # Left double quote artifact - remove unwanted
    cleaned_text = re.sub(r'â€\x9d', '', cleaned_text)  # Right double quote artifact - remove unwanted
    cleaned_text = re.sub(r'â€"', '...', cleaned_text)  # Ellipsis
    
    # Remove multiple consecutive unwanted quotes (triple quotes, etc.)
    # Remove triple or more single quotes (''', ''''', etc.)
    cleaned_text = re.sub(r"'''+", '', cleaned_text)  # Remove triple or more single quotes
    # Remove triple or more double quotes (""", """", etc.)
    cleaned_text = re.sub(r'"""+', '', cleaned_text)  # Remove triple or more double quotes
    # Remove double single quotes (''), but keep single quotes that might be legitimate
    cleaned_text = re.sub(r"''", '', cleaned_text)  # Remove double single quotes
    # Remove double double quotes (""), but keep single double quotes that might be legitimate
    cleaned_text = re.sub(r'""', '', cleaned_text)  # Remove double double quotes
    
    # Remove unwanted symbols and special characters
    unwanted_symbols = ['€', '?', '*', '^', '~', '`', '|', '\\', '/', '<', '>', 'â']
    for symbol in unwanted_symbols:
        cleaned_text = cleaned_text.replace(symbol, '')
    
    # Remove multiple consecutive punctuation marks
    cleaned_text = re.sub(r'\.{3,}', '...', cleaned_text)  # Multiple dots -> ...
    cleaned_text = re.sub(r',{2,}', ',', cleaned_text)  # Multiple commas -> single
    cleaned_text = re.sub(r'\?{2,}', '?', cleaned_text)  # Multiple ? -> single
    cleaned_text = re.sub(r'\*{2,}', '*', cleaned_text)  # Multiple * -> single
    cleaned_text = re.sub(r"'{2,}", "'", cleaned_text)  # Multiple ' -> single
    cleaned_text = re.sub(r'"{2,}', '"', cleaned_text)  # Multiple " -> single
    
    # Remove standalone punctuation (except in redaction markers)
    cleaned_text = re.sub(r'\s+[.,;:!?]\s+', ' ', cleaned_text)
    cleaned_text = re.sub(r'^\s*[.,;:!?]+\s*', '', cleaned_text, flags=re.MULTILINE)
    
    # Remove any remaining non-printable control characters (except newlines and tabs)
    cleaned_text = ''.join(char for char in cleaned_text if char.isprintable() or char in '\n\r\t')
    
    # Clean up excessive whitespace
    cleaned_text = re.sub(r'[ \t]+', ' ', cleaned_text)  # Multiple spaces -> single space
    cleaned_text = re.sub(r'\n{3,}', '\n\n', cleaned_text)  # Multiple newlines -> double
    
    # Remove lines with only symbols or punctuation (keep lines with text or redaction markers)
    lines = cleaned_text.split('\n')
    cleaned_lines = []
    for line in lines:
        stripped = line.strip()
        # Keep line if it has alphanumeric characters or redaction markers
        if stripped and (re.search(r'[A-Za-z0-9]', stripped) or re.search(r'\([a-z]+\)', stripped)):
            cleaned_lines.append(line)
        elif not stripped:  # Keep empty lines
            cleaned_lines.append('')
    cleaned_text = '\n'.join(cleaned_lines)
    
    # Final cleanup of nested parentheses after all other cleaning
    cleaned_text = cleanup_nested_parentheses(cleaned_text)
    
    return cleaned_text

class FileParser:
    """Class to parse different file formats and extract text content"""
    
    def __init__(self):
        pass
    
    def parse_file(self, filepath: str) -> Optional[str]:
        """
        Parse file based on extension and return text content
        """
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"File not found: {filepath}")
        
        extension = os.path.splitext(filepath)[1].lower()
        
        try:
            if extension == '.pdf':
                return self._parse_pdf(filepath)
            elif extension == '.txt':
                return self._parse_txt(filepath)
            elif extension == '.docx':
                return self._parse_docx(filepath)
            elif extension == '.doc':
                return self._parse_doc(filepath)
            elif extension == '.csv':
                return self._parse_csv(filepath)
            elif extension == '.xlsx':
                return self._parse_xlsx(filepath)
            else:
                raise ValueError(f"Unsupported file format: {extension}")
        except ImportError as e:
            raise ImportError(f"Required library not installed: {str(e)}")
        except Exception as e:
            raise Exception(f"Error parsing file {filepath}: {str(e)}")
    
    def _parse_pdf(self, filepath: str) -> str:
        """Parse PDF file"""
        try:
            import PyPDF2
            
            text = ""
            with open(filepath, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                if len(pdf_reader.pages) == 0:
                    raise ValueError("PDF file appears to be empty or corrupted")
                for page in pdf_reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            if not text.strip():
                raise ValueError("Could not extract text from PDF. The file might be image-based or corrupted.")
            # Clean encoding artifacts before returning
            return clean_encoding_artifacts(text)
        except ImportError:
            try:
                import pdfplumber
                text = ""
                with pdfplumber.open(filepath) as pdf:
                    if len(pdf.pages) == 0:
                        raise ValueError("PDF file appears to be empty or corrupted")
                    for page in pdf.pages:
                        page_text = page.extract_text()
                        if page_text:
                            text += page_text + "\n"
                if not text.strip():
                    raise ValueError("Could not extract text from PDF. The file might be image-based or corrupted.")
                # Clean encoding artifacts before returning
                return clean_encoding_artifacts(text)
            except ImportError:
                raise ImportError("Please install PyPDF2 or pdfplumber: pip install PyPDF2 pdfplumber")
        except Exception as e:
            raise Exception(f"Error reading PDF file: {str(e)}")
    
    def _parse_txt(self, filepath: str) -> str:
        """Parse TXT file"""
        encodings = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1']
        
        for encoding in encodings:
            try:
                with open(filepath, 'r', encoding=encoding) as file:
                    text = file.read()
                    # Clean encoding artifacts before returning
                    return clean_encoding_artifacts(text)
            except UnicodeDecodeError:
                continue
        
        # If all encodings fail, try with error handling
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as file:
            text = file.read()
            # Clean encoding artifacts before returning
            return clean_encoding_artifacts(text)
    
    def _parse_docx(self, filepath: str) -> str:
        """Parse DOCX file"""
        try:
            from docx import Document
            
            doc = Document(filepath)
            text = ""
            for paragraph in doc.paragraphs:
                if paragraph.text:
                    text += paragraph.text + "\n"
            
            # Also extract text from tables
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if cell.text:
                            text += cell.text + " "
                    text += "\n"
            
            if not text.strip():
                raise ValueError("DOCX file appears to be empty")
            # Clean encoding artifacts before returning
            return clean_encoding_artifacts(text)
        except ImportError:
            raise ImportError("Please install python-docx: pip install python-docx")
        except Exception as e:
            raise Exception(f"Error reading DOCX file: {str(e)}")
    
    def _parse_doc(self, filepath: str) -> str:
        """Parse DOC file (older Word format)"""
        try:
            # Try to convert DOC to DOCX first, or use textract
            import textract
            text = textract.process(filepath).decode('utf-8')
            if not text.strip():
                raise ValueError("DOC file appears to be empty")
            # Clean encoding artifacts before returning
            return clean_encoding_artifacts(text)
        except ImportError:
            try:
                # Alternative: use antiword or catdoc if available
                import subprocess
                result = subprocess.run(['antiword', filepath], capture_output=True, text=True, timeout=30)
                if result.returncode == 0:
                    if not result.stdout.strip():
                        raise ValueError("DOC file appears to be empty")
                    # Clean encoding artifacts before returning
                    return clean_encoding_artifacts(result.stdout)
                else:
                    raise Exception("Could not parse DOC file. Please install textract or antiword.")
            except FileNotFoundError:
                raise ImportError("Please install textract or antiword: pip install textract (or install antiword system package)")
            except Exception as e:
                if "textract" in str(e):
                    raise ImportError("Please install textract: pip install textract")
                raise Exception(f"Error reading DOC file: {str(e)}")
    
    def _parse_csv(self, filepath: str) -> str:
        """Parse CSV file - split into notice_type, assessment_year, section, and remaining columns"""
        try:
            import csv
            
            text = ""
            # Try multiple encodings to handle different file formats
            encodings = ['utf-8-sig', 'utf-8', 'latin-1', 'cp1252', 'iso-8859-1']
            file_content = None
            used_encoding = None
            
            for encoding in encodings:
                try:
                    with open(filepath, 'r', encoding=encoding, errors='ignore') as file:
                        file_content = file.read()
                        used_encoding = encoding
                        break
                except UnicodeDecodeError:
                    continue
            
            if file_content is None:
                # Fallback: read with utf-8 and ignore errors
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as file:
                    file_content = file.read()
                    used_encoding = 'utf-8'
            
            # Fix UTF-8 mojibake if present
            file_content = fix_utf8_mojibake(file_content)
            
            # Parse CSV from the content
            from io import StringIO
            csv_file = StringIO(file_content)
            csv_reader = csv.DictReader(csv_file)
            
            # Get all column names
            fieldnames = csv_reader.fieldnames
            if not fieldnames:
                # Fallback to regular reader if no headers
                csv_file.seek(0)
                csv_reader_plain = csv.reader(csv_file)
                for row in csv_reader_plain:
                    # Clean nested parentheses from each cell value - multiple passes
                    cleaned_row = []
                    for cell in row:
                        cell_value = str(cell)
                        for _ in range(10):
                            cell_value = cleanup_nested_parentheses(cell_value)
                        cleaned_row.append(cell_value)
                    text += ", ".join(cleaned_row) + "\n"
                # Clean encoding artifacts and nested parentheses before returning
                text = clean_encoding_artifacts(text) if text else "No data found in CSV file"
                # Additional cleanup passes for nested parentheses - process line by line
                for _ in range(50):
                    text = cleanup_nested_parentheses(text)
                return text
            
            # Normalize column names (case-insensitive, strip whitespace)
            normalized_fields = {col.lower().strip(): col for col in fieldnames}
            
            # Identify the 4 categories
            notice_type_col = None
            assessment_year_col = None
            section_col = None
            remaining_cols = []
            
            for norm_key, orig_key in normalized_fields.items():
                if 'notice_type' in norm_key or ('notice' in norm_key and 'type' in norm_key):
                    notice_type_col = orig_key
                elif 'assessment_year' in norm_key or ('assessment' in norm_key and 'year' in norm_key):
                    assessment_year_col = orig_key
                elif 'section' in norm_key:
                    section_col = orig_key
                else:
                    remaining_cols.append(orig_key)
            
            # Build text output with structured format
            for row in csv_reader:
                row_parts = []
                
                # Add notice_type if exists
                if notice_type_col and notice_type_col in row:
                    cell_value = row[notice_type_col]
                    # Clean nested parentheses from cell value - multiple passes
                    for _ in range(10):
                        cell_value = cleanup_nested_parentheses(cell_value)
                    row_parts.append(f"Notice Type: {cell_value}")
                
                # Add assessment_year if exists
                if assessment_year_col and assessment_year_col in row:
                    cell_value = row[assessment_year_col]
                    # Clean nested parentheses from cell value - multiple passes
                    for _ in range(10):
                        cell_value = cleanup_nested_parentheses(cell_value)
                    row_parts.append(f"Assessment Year: {cell_value}")
                
                # Add section if exists
                if section_col and section_col in row:
                    cell_value = row[section_col]
                    # Clean nested parentheses from cell value - multiple passes
                    for _ in range(10):
                        cell_value = cleanup_nested_parentheses(cell_value)
                    row_parts.append(f"Section: {cell_value}")
                
                # Add remaining columns
                if remaining_cols:
                    remaining_data = []
                    for col in remaining_cols:
                        if col in row and row[col]:
                            cell_value = row[col]
                            # Clean nested parentheses from cell value - multiple passes
                            for _ in range(10):
                                cell_value = cleanup_nested_parentheses(cell_value)
                            remaining_data.append(f"{col}: {cell_value}")
                    if remaining_data:
                        row_parts.append(f"Remaining: {', '.join(remaining_data)}")
                
                if row_parts:
                    text += " | ".join(row_parts) + "\n"
            
            # Clean encoding artifacts and nested parentheses before returning
            text = clean_encoding_artifacts(text) if text else "No data found in CSV file"
            # Additional cleanup passes for nested parentheses - process line by line
            for _ in range(50):
                text = cleanup_nested_parentheses(text)
            return text
        except Exception as e:
            # Fallback: read as plain text with multiple encodings
            try:
                encodings = ['utf-8-sig', 'utf-8', 'latin-1', 'cp1252', 'iso-8859-1']
                for encoding in encodings:
                    try:
                        with open(filepath, 'r', encoding=encoding, errors='ignore') as file:
                            text = file.read()
                            # Fix UTF-8 mojibake and clean encoding artifacts before returning
                            text = fix_utf8_mojibake(text)
                            return clean_encoding_artifacts(text)
                    except UnicodeDecodeError:
                        continue
                # Final fallback
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as file:
                    text = file.read()
                    text = fix_utf8_mojibake(text)
                    return clean_encoding_artifacts(text)
            except Exception:
                raise Exception(f"Error reading CSV file: {str(e)}")
    
    def _parse_xlsx(self, filepath: str) -> str:
        """Parse XLSX file"""
        try:
            import openpyxl
            
            text = ""
            workbook = openpyxl.load_workbook(filepath, data_only=True)
            if len(workbook.sheetnames) == 0:
                raise ValueError("XLSX file appears to be empty")
            
            for sheet_name in workbook.sheetnames:
                sheet = workbook[sheet_name]
                text += f"Sheet: {sheet_name}\n"
                for row in sheet.iter_rows(values_only=True):
                    row_text = " | ".join(str(cell) if cell is not None else "" for cell in row)
                    if row_text.strip():  # Only add non-empty rows
                        text += row_text + "\n"
                text += "\n"
            
            if not text.strip():
                raise ValueError("XLSX file appears to be empty")
            # Clean encoding artifacts before returning
            return clean_encoding_artifacts(text)
        except ImportError:
            raise ImportError("Please install openpyxl: pip install openpyxl")
        except Exception as e:
            raise Exception(f"Error reading XLSX file: {str(e)}")
