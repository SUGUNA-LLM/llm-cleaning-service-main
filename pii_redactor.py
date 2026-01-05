from __future__ import annotations
import re
from typing import List, Dict, Set


class PIIRedactor:
    """
    FINAL SAFE PII REDACTOR
    - Never removes full sentences
    - Never treats 'to', 'st', 'of' as address
    - Redacts values only
    """

    def __init__(self):
        self.redaction_log: List[Dict] = []
        self._seen: Set[str] = set()

        self.markers = {
            "email": "(email)",
            "pan": "(pan)",
            "aadhaar": "(aadhaar)",
            "phone": "(phone)",
            "account": "(account)",
            "ifsc": "(ifsc)",
            "date": "(date)",
            "name": "(name)",
            "address": "(address)",
        }

        # -------------------------
        # Core patterns (SAFE)
        # -------------------------
        self.rx_email = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
        self.rx_pan = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)
        self.rx_phone = re.compile(r"\b(?:\+91[- ]?)?[6-9]\d{9}\b")
        self.rx_aadhaar = re.compile(r"\b(?:\d{4}\s?){3}\b")
        self.rx_ifsc = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", re.I)
        self.rx_date = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")

        # 9–18 digit account numbers (excluding years)
        self.rx_account = re.compile(r"\b\d{9,18}\b")

        # Names with titles
        self.rx_name_title = re.compile(
            r"\b(?:Mr|Mrs|Ms|Dr|Shri|Smt|Sri)\.?\s+[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,}){0,2}\b",
            re.I,
        )

        # Initial-based names: V. Kumar
        self.rx_name_initial = re.compile(
            r"\b[A-Z]\.\s*[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})?\b"
        )

        # ALL CAPS names (controlled)
        self.rx_caps_name = re.compile(r"\b[A-Z]{3,}(?:\s+[A-Z]{3,}){0,3}\b")

        # SAFE address tokens (NO sentence capture)
        self.rx_address_tokens = re.compile(
            r"\b("
            r"Door\s*No\.?|D\.?\s*No\.?|House\s*No\.?|Flat|Unit|Apartment|Apt\.?|"
            r"Building|Bldg\.?|Block|Floor|FLOOR|"
            r"Road|Street|Lane|Avenue|Nagar|Colony|"
            r"District|Dist\.?|PIN|Pincode"
            r")\b"
            r"[^\n,]{0,40}",
            re.I,
        )

    # -------------------------------------------------
    # Helpers
    # -------------------------------------------------

    def _log(self, typ: str, value: str, pos: int):
        key = f"{typ}:{value.lower()}"
        if key not in self._seen:
            self._seen.add(key)
            self.redaction_log.append(
                {"type": typ, "value": value, "position": pos}
            )

    def _sub(self, pattern, text, key):
        def repl(m):
            val = m.group(0)
            self._log(key, val, m.start())
            return self.markers[key]
        return pattern.sub(repl, text)

    # -------------------------------------------------
    # Master redaction
    # -------------------------------------------------

    def redact(self, text: str):
        self.redaction_log = []
        self._seen = set()

        if not text:
            return text, []

        # Atomic redactions (order matters)
        text = self._sub(self.rx_email, text, "email")
        text = self._sub(self.rx_pan, text, "pan")
        text = self._sub(self.rx_phone, text, "phone")
        text = self._sub(self.rx_aadhaar, text, "aadhaar")
        text = self._sub(self.rx_ifsc, text, "ifsc")
        text = self._sub(self.rx_date, text, "date")

        # Account numbers (skip years)
        def repl_account(m):
            num = m.group(0)
            try:
                year = int(num[:4])
                if 1900 <= year <= 2100:
                    return num
            except Exception:
                pass
            self._log("account", num, m.start())
            return "(account)"

        text = self.rx_account.sub(repl_account, text)

        # Names
        text = self._sub(self.rx_name_title, text, "name")
        text = self._sub(self.rx_name_initial, text, "name")

        # ALL CAPS names — skip acronyms
        def repl_caps(m):
            v = m.group(0)
            if v in {"PAN", "DIN", "GST", "TDS", "CBDT", "ITBA", "INDIA"}:
                return v
            self._log("name", v, m.start())
            return "(name)"

        text = self.rx_caps_name.sub(repl_caps, text)

        # Address tokens ONLY (no sentence deletion)
        def repl_addr(m):
            v = m.group(0)
            self._log("address", v, m.start())
            return "(address)"

        text = self.rx_address_tokens.sub(repl_addr, text)

        return text, self.redaction_log

    # Backward compatibility
    def redact_pii(self, text: str):
        return self.redact(text)
