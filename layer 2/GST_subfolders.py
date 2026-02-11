#!/usr/bin/env python3
"""
segregate_gst_subfolders_improved.py

Improved deterministic sub-classifier for files already placed in a GST root folder.
Creates subfolders inside the GST root:
  NOTICES, REPLIES, FORMS_INVOICES, ACKNOWLEDGEMENTS, OTHERS, _REVIEW

Usage:
  python segregate_gst_subfolders_improved.py --gst_root r"D:\gem\output_GST"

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
DEFAULT_GST_ROOT = os.path.join(os.getcwd(), r"D:\gem\hd 3")
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
POPPLER_PATH = None  # e.g., r"C:\poppler-22.04.0\Library\bin" on Windows
OCR_DPI = 300
PDF2IMAGE_TIMEOUT = 180
MOVE_MODE = "move"  # "copy" or "move"
LOG_CSV = "gst_subseg_log_improved.csv"

# Threshold tuning (adjust if you want)
REPLY_THRESHOLD = 6
NOTICE_THRESHOLD = 6
FORM_THRESHOLD = 4
ACK_THRESHOLD = 5

# ---------- Regex tokens ----------
# structural
RE_GSTIN = re.compile(r'\b[0-9]{2}[A-Z0-9]{13}\b', flags=re.IGNORECASE)
RE_ARN = re.compile(r'\bARN[:\s\-]*[A-Z0-9\-]+\b', flags=re.IGNORECASE)
RE_NOTICE_NO = re.compile(r'\b(?:notice|order|ref|ref no|reference)\s*(?:no\.?|number|:)?\s*[A-Z0-9\/\-\.\_]+\b', flags=re.IGNORECASE)
RE_AMOUNT = re.compile(r'\b(?:rs|inr|₹)\s*[0-9\.,]+\b', flags=re.IGNORECASE)

# notice patterns (strong)
NOTICE_PATTERNS = [
    r'\bASMT-?\s*\d+\b', r'\bDRC-?\s*\d+\b', r'\bREG-?\s*\d+\b',
    r'\bSHOW[\s-]?CAUSE\b', r'\bDEMAND\s+NOTICE\b', r'\bAUDIT\s+NOTICE\b',
    r'\bTAX\s+AUDIT\b', r'\bPROVISIONAL\s+ATTACHMENT\b', r'\bATTACHMENT\s+OF\s+PROPERTY\b',
    r'\bREcovery\s+of\s+tax\b', r'\bADJUDICATION\b', r'\bINSPECTION\b', r'\bSUMMONS\b'
]
# reply patterns (strong)
REPLY_PATTERNS = [
    r'\bin\s+response\s+to\b', r'\bin\s+reply\s+to\b', r'\bwith\s+reference\s+to\b',
    r'\breply\b', r'\bfinal\s+reply\b', r'\brepresentation\b', r'\bwe\s+submit\b',
    r'\bpara-?wise\b', r'\bpoint-?wise\b', r'\battached\s+herewith\b', r'\benclosed\b'
]
# forms / invoices (but we will ensure NOT to misclassify notices)
FORM_PATTERNS = [
    r'\bGSTR-?1\b', r'\bGSTR-?3B\b', r'\bGSTR-?9\b', r'\bGSTR-?9C\b',
    r'\binvoice\b', r'\binv[-_ ]?\d+\b', r'\be-?way\b', r'\be?way\b',
    r'\bRETURN\s+OF\s+OUTWARD\b', r'\bPMT-?07\b', r'\bCMP-?02\b'
]
# acknowledgement patterns
ACK_PATTERNS = [r'\backnowledg(e|e)ment\b', r'\backs?\b', r'\back[:\s]*\d+\b', r'\back\s*no\b']

# compile
NOTICE_REGEX = [re.compile(p, flags=re.IGNORECASE) for p in NOTICE_PATTERNS]
REPLY_REGEX = [re.compile(p, flags=re.IGNORECASE) for p in REPLY_PATTERNS]
FORM_REGEX = [re.compile(p, flags=re.IGNORECASE) for p in FORM_PATTERNS]
ACK_REGEX = [re.compile(p, flags=re.IGNORECASE) for p in ACK_PATTERNS]

# special DRC forms that often have DRC-06 (reply) vs DRC-01 (notice)
RE_DRC01A = re.compile(r'\bDRC[-\s]*0?1A\b', flags=re.IGNORECASE)
RE_DRC06 = re.compile(r'\bDRC[-\s]*0?6\b', flags=re.IGNORECASE)
RE_DRC01 = re.compile(r'\bDRC[-\s]*0?1\b', flags=re.IGNORECASE)
# FIX 1: Add specific regex for GST ASMT-10 Notice
RE_ASMT10 = re.compile(r'\bASMT[-\s]*10\b', flags=re.IGNORECASE)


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
    subfolders = ["NOTICES", "REPLIES", "FORMS_INVOICES", "ACKNOWLEDGEMENTS", "OTHERS", "_REVIEW"]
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
    header = ["timestamp","filename","assigned_folder","reason","notice_score","reply_score","form_score","ack_score","matched_tokens","gstin","arn"]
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
    matches list, gstin, arn.
    """
    t = text or ""
    fname = (filename or "").lower()
    scores = {"notice_score":0, "reply_score":0, "form_score":0, "ack_score":0}
    matches = []

    # structural anchors
    gstin_m = RE_GSTIN.search(t)
    arn_m = RE_ARN.search(t)
    notice_no_m = RE_NOTICE_NO.search(t)
    amount_m = RE_AMOUNT.search(t)

    if gstin_m:
        matches.append(("GSTIN", gstin_m.group(0)))
        # small bump to all categories (document is GST-related)
        scores["notice_score"] += 1
        scores["reply_score"] += 1
        scores["form_score"] += 1
        scores["ack_score"] += 1

    if arn_m:
        matches.append(("ARN", arn_m.group(0)))
        scores["ack_score"] += 4
        scores["reply_score"] += 2

    if notice_no_m:
        matches.append(("NOTICE_NO", notice_no_m.group(0)))
        scores["notice_score"] += 3

    if amount_m:
        matches.append(("AMOUNT", amount_m.group(0)))
        scores["notice_score"] += 1

    # filename high-confidence signals (override-ish)
    if re.search(r'\b(final\s+reply|reply|representation)\b', fname):
        scores["reply_score"] += 8
        matches.append(("FILENAME_REPLY", fname))
    if re.search(r'\b(ack|acknowledg(e|ement)|arn)\b', fname):
        scores["ack_score"] += 6
        matches.append(("FILENAME_ACK", fname))
    if re.search(r'\b(inv|invoice|tax\s+invoice|bill)\b', fname):
        scores["form_score"] += 6
        matches.append(("FILENAME_INV", fname))
    # FIX 2: Added '|notice' to the regex for notice filename matching
    if re.search(r'\b(drc|asmt|showcause|show[-\s]?cause|demand|notice)\b', fname):
        scores["notice_score"] += 4
        matches.append(("FILENAME_NOTICE", fname))

    # direct regex scanning
    notice_hits = find_all(NOTICE_REGEX, t)
    reply_hits = find_all(REPLY_REGEX, t)
    form_hits = find_all(FORM_REGEX, t)
    ack_hits = find_all(ACK_REGEX, t)

    for p, hit, pos in notice_hits:
        scores["notice_score"] += 4
        matches.append(("NOTICE", hit))

    for p, hit, pos in reply_hits:
        # If exact 'reply' as standalone, strong weight; 'in reply to' even stronger
        token = hit.lower()
        if "in reply" in token or "in response" in token:
            scores["reply_score"] += 6
        else:
            scores["reply_score"] += 4
        matches.append(("REPLY", hit))

    for p, hit, pos in form_hits:
        # invoices and numeric invoice patterns weigh slightly higher
        if re.search(r'inv[-_ ]?\d+|invoice|tax invoice', hit, flags=re.IGNORECASE):
            scores["form_score"] += 5
        else:
            scores["form_score"] += 3
        matches.append(("FORM", hit))

    for p, hit, pos in ack_hits:
        scores["ack_score"] += 5
        matches.append(("ACK", hit))

    # Special handling: DRC-06 / DRC-01A often correspond to replies (DRC-06 is 'Reply to Show Cause')
    drc06_m = RE_DRC06.search(t)
    drc01a_m = RE_DRC01A.search(t)
    drc01_m = RE_DRC01.search(t)
    
    # FIX 3: Stronger classification for known Notice forms like ASMT-10
    asmt10_m = RE_ASMT10.search(t)
    if asmt10_m:
        matches.append(("ASMT10_FORM", asmt10_m.group(0)))
        scores["notice_score"] += 8  # Strong boost for specific notice form
        # Check for the official description to make it even stronger
        if re.search(r'notice\s+for\s+intimating\s+discrepancies', t, flags=re.IGNORECASE):
            scores["notice_score"] += 4
            matches.append(("NOTICE_DISCREPANCY", "notice for intimating discrepancies"))
        # Minor penalty to reply score if an explicit notice form is found, to prevent misclassification
        scores["reply_score"] = max(0, scores["reply_score"] - 2)

    if drc06_m:
        matches.append(("DRC06", drc06_m.group(0)))
        # If "reply" near DRC-06 -> strong reply
        if proximity_check(t, drc06_m.group(0), "reply", window=200) or re.search(r"reply to the show cause|reply to show cause", t, flags=re.IGNORECASE):
            scores["reply_score"] += 8
            matches.append(("DRC06_REPLY_NEAR", "reply"))
        else:
            # DRC-06 is *often* a reply form: give preference to reply
            scores["reply_score"] += 6

    if drc01a_m:
        matches.append(("DRC01A", drc01a_m.group(0)))
        # DRC-01A sometimes has Part B for reply -> check for Part B or 'reply' nearby
        if proximity_check(t, drc01a_m.group(0), "part b", window=160) or proximity_check(t, drc01a_m.group(0), "reply", window=160):
            scores["reply_score"] += 7
            matches.append(("DRC01A_REPLY_NEAR", "part b/reply"))
        else:
            scores["notice_score"] += 3

    if drc01_m and not (drc06_m or drc01a_m):
        matches.append(("DRC01", drc01_m.group(0)))
        scores["notice_score"] += 4

    # Heuristics boosting / penalties
    # If both notice words (show cause/demand) and reply words co-exist, prefer REPLY if 'reply' explicit appears
    if scores["notice_score"] >= NOTICE_THRESHOLD and scores["reply_score"] >= REPLY_THRESHOLD:
        # prefer reply only if explicit 'reply' / 'final reply' tokens exist or filename indicates reply
        if re.search(r'\b(final\s+reply|reply to|in reply|we submit|representation)\b', t, flags=re.IGNORECASE) or "FILENAME_REPLY" in [m[0] for m in matches]:
            scores["reply_score"] += 4  # break tie in favour of reply
            matches.append(("TIEBREAK", "prefer_reply_due_to_explicit_reply_token"))

    # "attached/enclosed" supports reply (submission of documents)
    if re.search(r'\b(attached herewith|attached|enclosed|annexure|annexed|please find attached)\b', t, flags=re.IGNORECASE):
        scores["reply_score"] += 3
        matches.append(("ATTACHED", "attached/enclosed"))

    # If 'acknowledgement' + ARN present -> strong ACK
    if arn_m and re.search(r'\backnowledg(e|e)ment\b', t, flags=re.IGNORECASE):
        scores["ack_score"] += 4
        matches.append(("ARN_PLUS_ACKWORD", arn_m.group(0)))

    # If 'intimation' with no demand/penalty words -> lean ACK
    if re.search(r'\bintimation\b', t, flags=re.IGNORECASE) and not re.search(r'\bdemand|penalty|show cause|assessment|adjudicat', t, flags=re.IGNORECASE):
        scores["ack_score"] += 2
        matches.append(("INTIMATION", "intimation"))

    return {
        "scores": scores,
        "matches": matches,
        "gstin": gstin_m.group(0) if gstin_m else "",
        "arn": arn_m.group(0) if arn_m else ""
    }

def decide_category(text, filename):
    r = score_text(text, filename)
    s = r["scores"]
    notices = s["notice_score"]
    replies = s["reply_score"]
    forms = s["form_score"]
    acks = s["ack_score"]

    # Decision precedence:
    # 1) REPLIES if reply_score is dominant and >= threshold
    if (replies >= max(notices, forms, acks)) and (replies >= REPLY_THRESHOLD):
        return "REPLIES", f"reply_wins (reply={replies}, notice={notices}, form={forms}, ack={acks})", r

    # 2) ACK if ack_score dominates and >= threshold (and not clearly a reply)
    if (acks >= max(replies, notices, forms)) and (acks >= ACK_THRESHOLD):
        # Prevent ack being chosen when filename explicitly contains 'reply' or text has 'final reply' nearby
        if not re.search(r'\b(final\s+reply|reply to|in reply)\b', text, flags=re.IGNORECASE):
            return "ACKNOWLEDGEMENTS", f"ack_wins (ack={acks})", r

    # 3) FORMS/INVOICES if forms dominate (and not strong notice)
    if (forms >= max(notices, replies, acks)) and (forms >= FORM_THRESHOLD) and (notices < NOTICE_THRESHOLD):
        return "FORMS_INVOICES", f"form_wins (form={forms}, notice={notices})", r

    # 4) NOTICES if notice_score dominates and >= threshold
    if (notices >= max(replies, forms, acks)) and (notices >= NOTICE_THRESHOLD):
        return "NOTICES", f"notice_wins (notice={notices}, reply={replies})", r

    # 5) Ambiguous but header+amount -> _REVIEW
    if (r["gstin"] or r["arn"]) and re.search(r'\b(demand|penalty|interest|tax payable|amount due|show cause)\b', text, flags=re.IGNORECASE):
        return "_REVIEW", "header+amount_ambiguous", r

    # 6) If 'reply' explicit in text or filename but scores slightly low: prefer REPLIES
    if re.search(r'\b(final\s+reply|reply to|in reply|we submit|representation)\b', text, flags=re.IGNORECASE) or re.search(r'\breply\b', (filename or ""), flags=re.IGNORECASE):
        return "REPLIES", "reply_explicit_but_low_scores", r

    # 7) default OTHERS
    return "OTHERS", "no_strong_match", r

# ---------- main process ----------
def process_file(path, gst_root, fast=False, poppler_path=None, mode=MOVE_MODE):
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
    dest = os.path.join(gst_root, assigned)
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
        "gstin": meta["gstin"],
        "arn": meta["arn"]
    }
    write_log(os.path.join(gst_root, LOG_CSV), row)
    elapsed = time.time() - t0
    return row, elapsed

def main(gst_root, tesseract_cmd, poppler_path, fast, mode):
    # configure tesseract
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    gst_root = os.path.abspath(gst_root)
    if not os.path.isdir(gst_root):
        print(f"[ERROR] GST root not found: {gst_root}")
        sys.exit(1)

    ensure_dirs(gst_root)
    files = [os.path.join(gst_root, f) for f in os.listdir(gst_root)
             if os.path.isfile(os.path.join(gst_root, f)) and not f.lower().endswith(".csv")]
    if not files:
        print("[INFO] No files found in GST root.")
        return

    print(f"[+] Found {len(files)} files in {gst_root}. Fast OCR={fast}. Writing log to {os.path.join(gst_root, LOG_CSV)}")
    total = 0
    tsum = 0.0
    for fp in tqdm(files, desc="Processing files"):
        row, elapsed = process_file(fp, gst_root, fast=fast, poppler_path=poppler_path, mode=mode)
        total += 1
        tsum += elapsed
        print(f"[OK] {row['filename']} -> {row['assigned_folder']} | reason: {row['reason']} | t={elapsed:.1f}s")
    print(f"[+] Done. Processed {total} files. Avg time/file: {tsum/total:.1f}s")
    print(f"[+] Log: {os.path.join(gst_root, LOG_CSV)}")

# ---------- CLI ----------
if __name__ == "__main__":
    p = argparse.ArgumentParser(description="GST subfolder segregation (improved).")
    p.add_argument("--gst_root", default=DEFAULT_GST_ROOT, help="Path to GST root folder")
    p.add_argument("--tesseract_cmd", default=TESSERACT_CMD, help="Path to tesseract.exe")
    p.add_argument("--poppler_path", default=POPPLER_PATH, help="Poppler bin path (Windows)")
    p.add_argument("--fast", action="store_true", help="Fast mode: use pdfplumber text extraction only (no image OCR).")
    p.add_argument("--move_mode", choices=["move","copy"], default=MOVE_MODE, help="Move or copy files to subfolders")
    args = p.parse_args()

    MOVE_MODE = args.move_mode
    LOG_CSV = "gst_subseg_log_improved.csv"
    main(args.gst_root, args.tesseract_cmd, args.poppler_path, args.fast, MOVE_MODE)
