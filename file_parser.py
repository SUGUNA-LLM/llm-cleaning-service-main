from __future__ import annotations

import os
import re
import tempfile
from typing import Optional

# -------------------- Encoding Fix Helpers (Keep your original logic) --------------------

def fix_utf8_mojibake(text: str) -> str:
    if not text:
        return text
    try:
        return text.encode("latin-1").decode("utf-8")
    except Exception:
        return text

def cleanup_nested_parentheses(text: str) -> str:
    if not text:
        return text
    return re.sub(r"\(+([a-z]+)\)+", r"(\1)", text, flags=re.I)

def clean_encoding_artifacts(text: str) -> str:
    if not text:
        return text

    text = fix_utf8_mojibake(text)
    text = cleanup_nested_parentheses(text)

    replacements = {
        "â€™": "'",
        "â€œ": '"',
        "â€": '"',
        "â€“": "-",
        "â€”": "-",
    }

    for k, v in replacements.items():
        text = text.replace(k, v)

    # Normalize excessive whitespace but preserve newlines
    text = re.sub(r"  +", " ", text) 
    
    return text

# -------------------- File Parser --------------------

class FileParser:
    def parse_file(self, filepath: str) -> Optional[str]:
        if not os.path.exists(filepath):
            raise FileNotFoundError(filepath)

        ext = os.path.splitext(filepath)[1].lower()

        if ext == ".pdf":
            return self._parse_pdf(filepath)
        if ext == ".txt":
            return self._parse_txt(filepath)

        raise ValueError(f"Unsupported file format: {ext}")

    def _parse_pdf(self, filepath: str) -> str:
        """
        Parses PDF with OCR Fallback.
        1. Try digital extraction (pdfplumber/PyPDF2).
        2. If empty, perform OCR.
        """
        final_text = ""

        # 1️⃣ Try Digital Extraction (Fast)
        try:
            import pdfplumber
            text_blocks = []
            with pdfplumber.open(filepath) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_blocks.append(page_text)
            final_text = "\n".join(text_blocks)
        except Exception:
            pass

        # 2️⃣ PyPDF2 fallback if pdfplumber failed
        if not final_text.strip():
            try:
                import PyPDF2
                text_blocks = []
                with open(filepath, "rb") as f:
                    reader = PyPDF2.PdfReader(f)
                    for page in reader.pages:
                        page_text = page.extract_text()
                        if page_text:
                            text_blocks.append(page_text)
                final_text = "\n".join(text_blocks)
            except Exception:
                pass

        # 3️⃣ OCR Fallback (If text is still empty, it's a scan)
        if not final_text.strip() or len(final_text.strip()) < 20:
            print(f"--- Scanned PDF detected for {os.path.basename(filepath)}. Starting OCR ---")
            final_text = self._perform_ocr(filepath)

        if final_text.strip():
            cleaned = clean_encoding_artifacts(final_text)
            return cleaned

        raise ValueError("No text could be extracted (Digital or OCR)")

    def _perform_ocr(self, filepath: str) -> str:
        """
        Converts PDF pages to images and runs Tesseract OCR.
        Requires: pip install pytesseract pdf2image
        Also requires system: tesseract-ocr and poppler
        """
        try:
            import pytesseract
            from pdf2image import convert_from_path
            
            ocr_blocks = []
            # Convert PDF to images (300 DPI is standard for text accuracy)
            images = convert_from_path(filepath, dpi=300)
            
            for i, image in enumerate(images):
                # Run OCR on each page
                page_text = pytesseract.image_to_string(image)
                if page_text:
                    ocr_blocks.append(page_text)
            
            return "\n".join(ocr_blocks)
        except ImportError:
            return "[Error: OCR libraries 'pytesseract' or 'pdf2image' not installed]"
        except Exception as e:
            return f"[OCR Failed: {str(e)}]"

    def _parse_txt(self, filepath: str) -> str:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            return clean_encoding_artifacts(f.read())