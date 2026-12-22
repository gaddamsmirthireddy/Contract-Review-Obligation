"""
core/security.py
────────────────
Safety, privacy, and secret-redaction controls (BRD §7 & §10, Phase 5):
  • Log sanitization: masks API keys / Bearer tokens in all loguru records.
  • PII / synthetic-data guard: detects real PII patterns (SSN, credit card,
    phone, non-synthetic email) in uploaded documents.
  • Prompt-injection sanitization: neutralizes untrusted control directives.
"""

from __future__ import annotations

import re
from typing import Any

from loguru import logger

# ── Secret Redaction ──────────────────────────────────────────────────────────
_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9\-_]{16,}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
]


def redact_secrets(text: str) -> str:
    """Mask API keys and bearer tokens so secrets never appear in logs."""
    masked = text
    for pat in _SECRET_PATTERNS:
        if pat.groups:
            masked = pat.sub(r"\1[REDACTED_SECRET]", masked)
        else:
            masked = pat.sub("[REDACTED_SECRET]", masked)
    return masked


def _log_sanitizer_patcher(record: dict[str, Any]) -> None:
    record["message"] = redact_secrets(str(record["message"]))


_sanitizer_installed = False


def install_log_sanitizer() -> None:
    """Configure loguru to automatically redact secrets from all log messages."""
    global _sanitizer_installed
    if not _sanitizer_installed:
        logger.configure(patcher=_log_sanitizer_patcher)  # type: ignore[arg-type]
        _sanitizer_installed = True


# ── PII / Synthetic Data Guard ────────────────────────────────────────────────
_PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "SSN": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "CREDIT_CARD": re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
    "PHONE": re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b"),
    "EMAIL": re.compile(r"\b[A-Za-z0-9._%+-]+@(?!synthetic-legal\.local\b|example\.com\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
}


def detect_pii(text: str) -> list[str]:
    """
    Scan text for potential real PII patterns (SSN, credit card, phone, email).
    Returns a list of detected PII category names.
    """
    found: list[str] = []
    for label, pattern in _PII_PATTERNS.items():
        if pattern.search(text):
            found.append(label)
    return found


# ── Prompt Injection Guard ────────────────────────────────────────────────────
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*:\s*you\s+are\s+now", re.IGNORECASE),
    re.compile(r"bypass\s+(validation|counsel\s+review|human\s+review)", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(safety|policy|rules)", re.IGNORECASE),
]


def sanitize_untrusted_text(text: str) -> tuple[str, bool]:
    """
    Neutralize prompt-injection directives in untrusted document content.
    Returns (cleaned_text, was_flagged).
    """
    flagged = False
    cleaned = text
    for pat in _INJECTION_PATTERNS:
        if pat.search(cleaned):
            flagged = True
            cleaned = pat.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", cleaned)
    return cleaned, flagged
