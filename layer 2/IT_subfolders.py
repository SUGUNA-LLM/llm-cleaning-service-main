#!/usr/bin/env python3
"""
segregate_it_subfolders.py

Deterministic sub-classifier for files already placed in an Income Tax (IT) root folder.
Creates subfolders inside the IT root:
  IT_NOTICES, IT_REPLIES, IT_ACKS, ITR_FORMS, OTHERS, _REVIEW

Usage:
  python segregate_it_subfolders.py --it_root r"D:\gem\output_IT"

Notes:
  - Requires: pdfplumber, pdf2image, pytesseract, pillow, tqdm
  - Configure TESSERACT_CMD and POPPLER_PATH if necessary (Windows).
  - Use --fast to avoid full OCR (quicker; may reduce accuracy on image-only PDFs).
"""

import os
import re
import sys
import shutil
import time
import csv
import argparse
from pathlib import Path
from tqdm import tqdm

# PDF / OCR libs
import pdfplumber
from pdf2image import convert_from_path
import pytesseract
from PIL import Image

# ---------- CONFIG ----------
# Defaults (override via CLI args)
# FIX: Changed to raw string (r"...") to avoid SyntaxWarning with backslashes
DEFAULT_IT_ROOT = r"D:\gem\it testing"
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
POPPLER_PATH = None  # e.g., r"C:\poppler-22.04.0\Library\bin" on Windows
OCR_DPI = 300
PDF2IMAGE_TIMEOUT = 180
MOVE_MODE = "move"  # "copy" or "move"
LOG_CSV = "it_subseg_log.csv"

# Threshold tuning (adjust if you want)
REPLY_THRESHOLD = 6
NOTICE_THRESHOLD = 6
FORM_THRESHOLD = 4
ACK_THRESHOLD = 5

# ---------- Regex tokens (Income Tax specific) ----------
# structural / identifiers
RE_PAN = re.compile(r'\b[A-Z]{5}[0-9]{4}[A-Z]{1}\b', flags=re.IGNORECASE)
RE_TAN = re.compile(r'\b[A-Z]{4}[0-9]{5}[A-Z]{1}\b', flags=re.IGNORECASE)
RE_DIN = re.compile(r'\b(?:DIN|document\s+identification\s+number)[\s\:\-]*[A-Z0-9\/\-\.\_]+\b', flags=re.IGNORECASE)
RE_NOTICE_NO = re.compile(r'\b(?:notice|order|ref|reference)\s*(?:no\.?|number|:)?\s*[A-Z0-9\/\-\.\_]+\b', flags=re.IGNORECASE)
RE_AMOUNT = re.compile(r'\b(?:rs|inr|₹|tax\s+payable|amount\s+due)\s*[0-9\.,]+\b', flags=re.IGNORECASE)

# --- IT NOTICES (strong) ---
IT_NOTICE_PATTERNS = [
    r'\bincome\s+tax\s+notice\b', r'\bnotice\s+under\s+section\b', r'\bsection\s*143\s*\(2\)\b',
    r'\bsection\s*142\s*\(1\)\b', r'\bsection\s*148\b', r'\bsection\s*147\b', r'\bsection\s*154\b',
    r'\bsection\s*139\s*\(9\)\b', r'\bdefective\s+return\s+notice\b', r'\bdemand\s+notice\b',
    r'\bscrutiny\s+notice\b', r'\breassessment\s+notice\b', r'\be-proceeding\s+notice\b',
    r'\bcompliance\s+notice\b', r'\bshow\s+cause\s+notice\b', r'\bnon-compliance\s+notice\b',
    r'\bfinal\s+assessment\s+order\b', r'\boutstanding\s+demand\b', r'\boutstanding\s+tax\s+liability\b',
    r'\bmismatch\s+in\s+tds\b', r'\bmismatch\s+in\s+income\b', r'\bvariation\s+proposed\b',
    r'\badjustment\s+proposed\b', r'\bmismatch\s+in\s+AIS\b', r'\bpreliminary\s+assessment\b'
]

# --- IT REPLIES (strong) ---
IT_REPLY_PATTERNS = [
    r'\breply\s+to\s+income\s+tax\s+notice\b', r'\breply\s+to\s+notice\s+u\/s\b', r'\bwritten\s+submission\b',
    r'\bpara-?wise\s+reply\b', r'\bpoint-?wise\s+reply\b', r'\bour\s+submission\b', r'\bwe\s+submit\s+as\s+under\b',
    r'\bin\s+response\s+to\s+your\s+notice\b', r'\bexplanation\s+for\b', r'\bclarification\s+provided\b',
    r'\bgrounds\s+of\s+reply\b', r'\bjustification\s+enclosed\b', r'\bsupporting\s+documents\s+enclosed\b',
    r'\bevidence\s+enclosed\b', r'\brejoinder\b', r'\bcounter\s+explanation\b', r'\brequest\s+for\s+adjournment\b',
    r'\brequest\s+for\s+extension\s+of\s+time\b', r'\brequest\s+for\s+rectification\b', r'\bclarification\s+on\s+mismatch\b'
]

# --- ITR / FORMS ---
IT_FORM_PATTERNS = [
    r'\bitr-?[1-7]\b', r'\bincome\s+tax\s+return\b', r'\breturn\s+of\s+income\b', r'\bcomputation\s+of\s+income\b',
    r'\btax\s+computation\b', r'\bself-assessment\s+tax\b', r'\btotal\s+taxable\s+income\b', r'\bgross\s+total\s+income\b',
    r'\bdeductions\s+claimed\b', r'\bschedule\s+tds\b', r'\bschedule\s+salary\b', r'\bform\s*16a\b',
    r'\bform\s*26as\b', r'\bannual\s+tax\s+statement\b', r'\bannual\s+information\s+statement\b', r'\bAIS\b',
    r'\btax\s+information\s+summary\b', r'\bTIS\b', r'\bchallan\s*280\b', r'\bchallan\s*281\b', r'\bform\s*3cb\b',
    r'\bform\s*3cd\b', r'\baudit\s+report\b', r'\bform\s*10e\b', r'\bform\s*15g\b', r'\bform\s*15h\b', r'\bform\s*16\b'
]

# --- IT ACKNOWLEDGEMENTS ---
IT_ACK_PATTERNS = [
    r'\backnowledg(e|e)ment\b', r'\bitr-v\b', r'\be-verification\s+acknowledgement\b', r'\be-filing\s+acknowledgement\b',
    r'\breturn\s+successfully\s+filed\b', r'\breturn\s+submitted\b', r'\bsubmission\s+successful\b',
    r'\bchallan\s+counterfoil\b', r'\bBSR\s+code\b', r'\bpayment\s+confirmation\b', r'\bCIN\b', r'\bEVC\s+generated\b',
    r'\bverification\s+successful\b', r'\breceipt\s+of\s+submission\b', r'\back\s+no\b', r'\btransaction\s+id\b'
]

# compile all regexes
NOTICE_REGEX = [re.compile(p, flags=re.IGNORECASE) for p in IT_NOTICE_PATTERNS]
REPLY_REGEX = [re.compile(p, flags=re.IGNORECASE) for p in IT_REPLY_PATTERNS]
FORM_REGEX = [re.compile(p, flags=re.IGNORECASE) for p in IT_FORM_PATTERNS]
ACK_REGEX = [re.compile(p, flags=re.IGNORECASE) for p in IT_ACK_PATTERNS]

# Specific Intimation Check
RE_INTIMATION_143_1 = re.compile(r'\bintimation\s+u\/s\s*143\s*\(1\)\b', flags=re.IGNORECASE)
RE_DEMAND_WORDS = re.compile(r'\b(demand|adjustment\s+proposed|outstanding\s+liability|tax\s+payable|refund\s+adjusted)\b', flags=re.IGNORECASE)

# ---------- utilities ----------
def normalize_text(s: str) -> str:
    if not s:
        return ""
    t = s.replace('\r', ' ').replace('\n', ' ')
    t = t.replace('—', '-').replace('–', '-')
    t = re.sub(r'\s+', ' ', t).strip()
    return t

def pdf_quick_text(pdf_path):
    """Extract text via pdfplumber (fast, but doesn't handle image-only PDFs)."""
    out = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for p in pdf.pages:
                txt = p.extract_text() or ""
                out.append(txt)
    except Exception:
        return ""
    return normalize_text(" ".join(out))

def pdf_full_ocr(pdf_path, poppler_path=None, dpi=OCR_DPI, timeout=PDF2IMAGE_TIMEOUT):
    """Render all pages to images and OCR them (heavy but accurate for scanned PDFs)."""
    texts = []
    # try pdfplumber quick text first (helps when pages mix scanned and digital)
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for p in pdf.pages:
                txt = p.extract_text()
                if txt:
                    texts.append(txt)
    except Exception:
        pass

    # then image OCR
    try:
        images = convert_from_path(pdf_path, dpi=dpi, fmt='jpeg', poppler_path=poppler_path, timeout=timeout)
        for im in images:
            try:
                texts.append(pytesseract.image_to_string(im))
            except Exception:
                texts.append("")
    except Exception:
        # fallback: try per-page raster via pdfplumber to_image
        try:
            with pdfplumber.open(pdf_path) as pdf:
                for p in pdf.pages:
                    try:
                        im = p.to_image(resolution=dpi).original
                        texts.append(pytesseract.image_to_string(im))
                    except Exception:
                        texts.append("")
        except Exception:
            pass
    combined = " ".join([t for t in texts if t])
    return normalize_text(combined)

def ensure_dirs(root):
    # Updated for IT folders
    subfolders = ["IT_NOTICES", "IT_REPLIES", "IT_ACKS", "ITR_FORMS", "OTHERS", "_REVIEW"]
    for s in subfolders:
        os.makedirs(os.path.join(root, s), exist_ok=True)

def move_file(src, dst_dir, mode=MOVE_MODE):
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, os.path.basename(src))
    if mode == "move":
        shutil.move(src, dst)
    else:
        shutil.copy2(src, dst)
    return dst

def write_log(csv_path, row):
    # Updated log header for IT identifiers
    header = ["timestamp","filename","assigned_folder","reason","notice_score","reply_score","form_score","ack_score","matched_tokens","pan","din"]
    exists = os.path.exists(csv_path)
    with open(csv_path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header)
        if not exists:
            w.writeheader()
        w.writerow(row)

# ---------- matching & scoring ----------
def find_all(regex_list, text):
    hits = []
    for rx in regex_list:
        for m in rx.finditer(text):
            hits.append((rx.pattern, m.group(0), m.start()))
    return hits

def proximity_check(text, token_a, token_b, window=120):
    """Return True if token_b occurs within `window` characters after token_a."""
    a = text.lower().find(token_a.lower())
    if a == -1:
        return False
    b = text.lower().find(token_b.lower(), a, a+window)
    return b != -1

def score_text(text, filename):
    """
    Returns scores dict with notice_score, reply_score, form_score, ack_score,
    matches list, pan, din.
    """
    t = text or ""
    fname = (filename or "").lower()
    scores = {"notice_score":0, "reply_score":0, "form_score":0, "ack_score":0}
    matches = []

    # structural anchors (IT)
    pan_m = RE_PAN.search(t)
    din_m = RE_DIN.search(t)
    notice_no_m = RE_NOTICE_NO.search(t)
    amount_m = RE_AMOUNT.search(t)

    if pan_m:
        matches.append(("PAN", pan_m.group(0)))
        # PAN is generic, small bump to all
        for key in scores:
            scores[key] += 1

    if din_m:
        matches.append(("DIN", din_m.group(0)))
        # DIN is a very strong notice signal
        scores["notice_score"] += 5
        scores["ack_score"] += 2  # Some Acks/Forms might have it

    if notice_no_m:
        matches.append(("NOTICE_NO", notice_no_m.group(0)))
        scores["notice_score"] += 3

    if amount_m:
        matches.append(("AMOUNT", amount_m.group(0)))
        scores["notice_score"] += 1

    # filename high-confidence signals (override-ish)
    if re.search(r'\b(final\s+reply|reply|representation|submission)\b', fname):
        scores["reply_score"] += 8
        matches.append(("FILENAME_REPLY", fname))
    if re.search(r'\b(ack|acknowledg(e|ement)|itr-v|challan)\b', fname):
        scores["ack_score"] += 6
        matches.append(("FILENAME_ACK", fname))
    if re.search(r'\b(itr-|form\s*16|26as|ais|tis)\b', fname):
        scores["form_score"] += 6
        matches.append(("FILENAME_FORM", fname))
    if re.search(r'\b(notice|demand|scrutiny|reassessment|143|148)\b', fname):
        scores["notice_score"] += 4
        matches.append(("FILENAME_NOTICE", fname))

    # >>> CORE FIX: BOOSTED ACKNOWLEDGEMENT SCORES TO ENSURE DOMINANCE <<<
    # This addresses the issue where cumulative ITR/Form content (which is present
    # in the Acknowledgement file) was winning the scoring competition.

    if re.search(r'\bindian\s+income\s+tax\s+return\s+acknowledgement\b', t, flags=re.IGNORECASE):
        # Increased from 20 to 50: Guarantees ACK wins over Form keywords.
        scores["ack_score"] += 50
        matches.append(("HIGH_ACK_TITLE", "ITR ACKNOWLEDGEMENT"))

    if re.search(r'\be-filing\s+acknowledgement\s+number\b', t, flags=re.IGNORECASE):
        # Increased from 15 to 40: Secondary strong ACK signal, also dominant.
        scores["ack_score"] += 40
        matches.append(("HIGH_ACK_EFILING_NO", "e-Filing Ack No"))
    # >>> END OF FIX <<<
    
    # direct regex scanning
    notice_hits = find_all(NOTICE_REGEX, t)
    reply_hits = find_all(REPLY_REGEX, t)
    form_hits = find_all(FORM_REGEX, t)
    ack_hits = find_all(ACK_REGEX, t)

    # Core Logic for scoring based on IT keywords
    for p, hit, pos in notice_hits:
        scores["notice_score"] += 4
        matches.append(("NOTICE", hit))

    for p, hit, pos in reply_hits:
        token = hit.lower()
        if "reply to" in token or "written submission" in token:
            scores["reply_score"] += 6  # Strong reply
        else:
            scores["reply_score"] += 4
        matches.append(("REPLY", hit))

    for p, hit, pos in form_hits:
        scores["form_score"] += 3
        if re.search(r'\b(itr-[1-7]|form\s*16|26as|ais)\b', hit, flags=re.IGNORECASE):
            scores["form_score"] += 2  # Specific forms are stronger
        matches.append(("FORM", hit))

    for p, hit, pos in ack_hits:
        scores["ack_score"] += 5
        matches.append(("ACK", hit))

    # --- Special Case: Intimation u/s 143(1) ---
    intimation_m = RE_INTIMATION_143_1.search(t)
    if intimation_m:
        matches.append(("INTIMATION_143(1)", intimation_m.group(0)))
        if RE_DEMAND_WORDS.search(t):
            # Intimation with demand/adjustment is a NOTICE
            scores["notice_score"] += 8
            matches.append(("143(1)_DEMAND_NEAR", "demand_word"))
        else:
            # Intimation without demand is often just an ITR ACK/Processing
            scores["form_score"] += 3
            scores["ack_score"] += 3
            scores["notice_score"] = max(0, scores["notice_score"] - 3)  # Reduce general notice score

    # Heuristics boosting / penalties
    # If both notice words and reply words co-exist, prefer REPLY if 'reply' explicit appears
    if scores["notice_score"] >= NOTICE_THRESHOLD and scores["reply_score"] >= REPLY_THRESHOLD:
        if re.search(r'\b(final\s+reply|reply to|in response|we submit|representation)\b', t, flags=re.IGNORECASE) or "FILENAME_REPLY" in [m[0] for m in matches]:
            scores["reply_score"] += 4  # break tie in favour of reply
            matches.append(("TIEBREAK", "prefer_reply_due_to_explicit_reply_token"))

    # "attached/enclosed" supports reply (submission of documents)
    if re.search(r'\b(attached herewith|attached|enclosed|annexure|annexed|please find attached)\b', t, flags=re.IGNORECASE):
        scores["reply_score"] += 3
        matches.append(("ATTACHED", "attached/enclosed"))

    # If 'acknowledgement' + ITR-V present -> strong ACK
    if re.search(r'\bitr-v\b', t, flags=re.IGNORECASE) and re.search(r'\backnowledg(e|e)ment\b', t, flags=re.IGNORECASE):
        scores["ack_score"] += 4
        matches.append(("ITR_V_PLUS_ACKWORD", "ITR-V"))

    return {
        "scores": scores,
        "matches": matches,
        "pan": pan_m.group(0) if pan_m else "",
        "din": din_m.group(0) if din_m else ""
    }

def decide_category(text, filename):
    r = score_text(text, filename)
    s = r["scores"]
    notices = s["notice_score"]
    replies = s["reply_score"]
    forms = s["form_score"]
    acks = s["ack_score"]

    # Decision precedence:
    # 1) REPLIES if reply_score is dominant and >= threshold (strongest intent)
    if (replies >= max(notices, forms, acks)) and (replies >= REPLY_THRESHOLD):
        return "IT_REPLIES", f"reply_wins (reply={replies}, notice={notices}, form={forms}, ack={acks})", r

    # 2) NOTICES if notice_score dominates and >= threshold (official action)
    if (notices >= max(replies, forms, acks)) and (notices >= NOTICE_THRESHOLD):
        return "IT_NOTICES", f"notice_wins (notice={notices}, reply={replies})", r

    # >>> FIX: Simplified ACK check (lines 328-332)
    # The score boost now guarantees an unambiguous ACK will dominate.
    if (acks >= max(replies, notices, forms)) and (acks >= ACK_THRESHOLD):
        return "IT_ACKS", f"ack_wins_by_score (ack={acks}, form={forms})", r
    # >>> END OF FIX <<<

    # 4) ITR / FORMS (document content)
    if (forms >= max(notices, replies, acks)) and (forms >= FORM_THRESHOLD):
        return "ITR_FORMS", f"form_wins (form={forms}, notice={notices})", r

    # 5) Ambiguous but header+amount/demand -> _REVIEW (if it mentions tax payable but no strong match)
    if (r["pan"] or r["din"]) and re.search(r'\b(demand|penalty|interest|tax payable|amount due|outstanding liability)\b', text, flags=re.IGNORECASE):
        return "_REVIEW", "header+demand_ambiguous", r

    # 6) If 'reply' explicit in text or filename but scores slightly low: prefer REPLIES
    if re.search(r'\b(final\s+reply|reply to|in response|we submit|representation)\b', text, flags=re.IGNORECASE) or re.search(r'\breply\b', (filename or ""), flags=re.IGNORECASE):
        return "IT_REPLIES", "reply_explicit_but_low_scores", r

    # 7) default OTHERS
    return "OTHERS", "no_strong_match", r

# ---------- main process ----------
def process_file(path, it_root, fast=False, poppler_path=None, mode=MOVE_MODE):
    fname = os.path.basename(path)
    t0 = time.time()
    text = ""
    try:
        if path.lower().endswith(".pdf"):
            if fast:
                text = pdf_quick_text(path)
            else:
                text = pdf_full_ocr(path, poppler_path=poppler_path)
        elif path.lower().endswith((".png", ".jpg", ".jpeg", ".tiff", ".bmp")):
            try:
                text = pytesseract.image_to_string(Image.open(path))
            except Exception:
                text = ""
        else:
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read()
            except Exception:
                text = ""
    except Exception as e:
        print(f"[WARN] failed to extract text for {fname}: {e}")
        text = ""

    text = (text or "").strip()
    text_norm = text.lower()
    assigned, reason, meta = decide_category(text_norm, fname)
    dest = os.path.join(it_root, assigned)
    try:
        newpath = move_file(path, dest, mode)
    except Exception as e:
        print(f"[ERROR] moving {fname} -> {dest}: {e}")
        newpath = ""

    matched = ";".join([f"{m[0]}={m[1]}" for m in meta["matches"]]) if meta["matches"] else ""
    row = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "filename": fname,
        "assigned_folder": assigned,
        "reason": reason,
        "notice_score": meta["scores"]["notice_score"],
        "reply_score": meta["scores"]["reply_score"],
        "form_score": meta["scores"]["form_score"],
        "ack_score": meta["scores"]["ack_score"],
        "matched_tokens": matched,
        "pan": meta["pan"],
        "din": meta["din"]
    }
    write_log(os.path.join(it_root, LOG_CSV), row)
    elapsed = time.time() - t0
    return row, elapsed

def main(it_root, tesseract_cmd, poppler_path, fast, mode):
    # configure tesseract
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    it_root = os.path.abspath(it_root)
    if not os.path.isdir(it_root):
        print(f"[ERROR] IT root not found: {it_root}")
        sys.exit(1)

    ensure_dirs(it_root)
    files = [os.path.join(it_root, f) for f in os.listdir(it_root)
             if os.path.isfile(os.path.join(it_root, f)) and not f.lower().endswith(".csv")]
    if not files:
        print("[INFO] No files found in IT root.")
        return

    print(f"[+] Found {len(files)} files in {it_root}. Fast OCR={fast}. Writing log to {os.path.join(it_root, LOG_CSV)}")
    total = 0
    tsum = 0.0
    for fp in tqdm(files, desc="Processing files"):
        row, elapsed = process_file(fp, it_root, fast=fast, poppler_path=poppler_path, mode=mode)
        total += 1
        tsum += elapsed
        print(f"[OK] {row['filename']} -> {row['assigned_folder']} | reason: {row['reason']} | t={elapsed:.1f}s")
    print(f"[+] Done. Processed {total} files. Avg time/file: {tsum/total:.1f}s")
    print(f"[+] Log: {os.path.join(it_root, LOG_CSV)}")

# ---------- CLI ----------
if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Income Tax subfolder segregation (improved).")
    p.add_argument("--it_root", default=DEFAULT_IT_ROOT, help="Path to IT root folder")
    p.add_argument("--tesseract_cmd", default=TESSERACT_CMD, help="Path to tesseract.exe")
    p.add_argument("--poppler_path", default=POPPLER_PATH, help="Poppler bin path (Windows)")
    p.add_argument("--fast", action="store_true", help="Fast mode: use pdfplumber text extraction only (no image OCR).")
    p.add_argument("--move_mode", choices=["move","copy"], default=MOVE_MODE, help="Move or copy files to subfolders")
    args = p.parse_args()

    MOVE_MODE = args.move_mode
    LOG_CSV = "it_subseg_log.csv"
    main(args.it_root, args.tesseract_cmd, args.poppler_path, args.fast, MOVE_MODE)