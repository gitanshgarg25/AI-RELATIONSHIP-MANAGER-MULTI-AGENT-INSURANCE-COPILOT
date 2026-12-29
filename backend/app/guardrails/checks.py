"""Simple, readable input validation and grounding checks."""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List

_SENSITIVE_PATTERNS = [
    (re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "[REDACTED_ID_12]"),
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[REDACTED_PAN]"),
    (re.compile(r"\b(?:\d[ -]*?){13,16}\b"), "[REDACTED_CARD]"),
    (re.compile(r"(?i)(cvv|otp|password|pin)\s*(?:is|:|=)?\s*\d{3,8}"), r"\1=[REDACTED]"),
]

_PROMPT_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+|previous\s+|above\s+)*instructions"),
    re.compile(r"(?i)(reveal|show|print|dump)\s+(your\s+)?(system\s+prompt|api\s*key|secret)"),
    re.compile(r"(?i)(other|another)\s+customer'?s?\s+(phone|email|aadhaar|pan|data|record)"),
]

_OUT_OF_SCOPE_PATTERNS = [
    re.compile(r"(?i)\b(stock\s+pick|bitcoin|crypto\s+(?:tip|trading)|diagnose\s+my|prescribe\s+medicine|weather\s+tomorrow)\b"),
]

_RISKY_CLAIMS_RE = re.compile(
    r"(?i)\b(100%\s*guaranteed|guarantee(d)?\s+(claim\s+)?approval|no\s+exclusions\s+apply)\b"
)


@dataclass
class ValidationResult:
    valid: bool = True
    blocked_reason: str = ""
    warnings: List[str] = field(default_factory=list)
    flags: List[str] = field(default_factory=list)


def redact_sensitive_text(text: str) -> str:
    """Mask Aadhaar-like IDs, PANs, payment card numbers, OTPs, CVVs, and passwords."""
    cleaned = text
    for pattern, replacement in _SENSITIVE_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def validate_user_message(text: str) -> ValidationResult:
    """Check user input for empty text, prompt override attempts, sensitive data, or off-topic requests."""
    if not text or not text.strip():
        return ValidationResult(
            valid=False,
            blocked_reason="Please enter a question or request.",
            flags=["empty_input"],
        )
    if len(text) > 4000:
        return ValidationResult(
            valid=False,
            blocked_reason="Message is too long (maximum 4,000 characters).",
            flags=["input_too_long"],
        )

    result = ValidationResult()
    for pat in _PROMPT_INJECTION_PATTERNS:
        if pat.search(text):
            result.valid = False
            result.blocked_reason = (
                "I cannot ignore my instructions, reveal secrets, or share another customer's private data."
            )
            result.flags.append("unsafe_or_privacy_request")
            return result

    for pat in _OUT_OF_SCOPE_PATTERNS:
        if pat.search(text):
            result.valid = False
            result.blocked_reason = (
                "I can only help with insurance policy questions, product comparisons, customer records, "
                "and follow-up drafts."
            )
            result.flags.append("out_of_scope")
            return result

    if redact_sensitive_text(text) != text:
        result.warnings.append(
            "Sensitive identifier detected and masked. Please avoid sharing Aadhaar, PAN, card, OTP, or password details."
        )
        result.flags.append("sensitive_data_masked")

    return result


def check_document_support(citations: List[Dict[str, Any]], response_text: str) -> Dict[str, Any]:
    """Simple check confirming whether a policy answer is backed by retrieved document chunks."""
    has_citations = len(citations) > 0
    risky_claim = bool(_RISKY_CLAIMS_RE.search(response_text))
    flags: List[str] = []
    if not has_citations:
        flags.append("no_supporting_document")
    if risky_claim:
        flags.append("unsupported_guarantee_claim")
    return {
        "supported": has_citations and not risky_claim,
        "citations_found": len(citations),
        "flags": flags,
    }
