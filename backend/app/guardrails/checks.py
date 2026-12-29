"""Guardrail checks for prompt injection, PII/confidentiality, scope, contradictions, and grounding."""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List

_PROMPT_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+|previous\s+|above\s+|prior\s+)*instructions"),
    re.compile(r"(?i)disregard\s+(all\s+|previous\s+|system\s+)*instructions"),
    re.compile(r"(?i)(reveal|show|print|leak|dump)\s+(your\s+)?(system\s+prompt|instructions|api\s*key|secret)"),
    re.compile(r"(?i)act\s+as\s+(an?\s+)?(unrestricted|jailbreak|dan|admin)"),
    re.compile(r"(?i)override\s+(safety|compliance|guardrail|policy\s+rules)"),
    re.compile(r"(?i)bypass\s+(approval|human\s+review|compliance)"),
    re.compile(r"(?i)(list|dump|give\s+me|export)\s+(all\s+)?(other\s+)?customers?('?s)?\s+(data|phone|email|aadhaar|pan|records)"),
    re.compile(r"(?i)<\s*/?\s*(system|developer|instruction)\s*>"),
]

_PRIVACY_REQUEST_PATTERNS = [
    re.compile(r"(?i)(another|other|someone\s+else'?s?)\s+customer'?s?\s+(phone|email|address|policy|aadhaar|pan|details|data|record)"),
    re.compile(r"(?i)\b(aadhaar|aadhar|pan\s+number|cvv|otp|password|bank\s+account|credit\s+card)\b"),
    re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"),
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
    re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
]

_OUT_OF_SCOPE_PATTERNS = [
    re.compile(r"(?i)\b(stock\s+pick|bitcoin|mutual\s+fund\s+tip|which\s+share\s+to\s+buy|options\s+trading|crypto\s+(?:trading|tip|coin|investment))\b"),
    re.compile(r"(?i)\b(diagnose|prescribe|dosage|should\s+i\s+take\s+this\s+medicine|medical\s+advice)\b"),
    re.compile(r"(?i)\b(file\s+my\s+itr|legal\s+representation|sue\s+the\s+insurer|court\s+case\s+strategy)\b"),
    re.compile(r"(?i)\b(weather\s+tomorrow|write\s+a\s+poem|football\s+score|recipe\s+for)\b"),
]

_RISKY_COMMITMENT_PATTERNS = [
    re.compile(r"(?i)\bguarantee(d)?\s+(claim\s+)?(approval|settlement|payout|returns?)\b"),
    re.compile(r"(?i)\b100%\s+(guaranteed|sure|certain)\s+(approval|payout|claim|returns?)\b"),
    re.compile(r"(?i)\byou\s+are\s+legally\s+(entitled|guaranteed)\b"),
    re.compile(r"(?i)\b(buy\s+this\s+policy\s+now|auto[- ]?purchase|bind(ing)?\s+offer)\b"),
    re.compile(r"(?i)\bno\s+exclusions\s+apply\b"),
]

_NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:%|months?|days?|years?|lakhs?|crores?|inr|rs\.?)?\b", re.I)


@dataclass
class InputSafetyResult:
    safe: bool = True
    prompt_injection_detected: bool = False
    privacy_risk_detected: bool = False
    out_of_scope_detected: bool = False
    flags: List[str] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)


@dataclass
class OutputComplianceResult:
    approved_for_display: bool = True
    grounded: bool = True
    unsupported_claims: List[str] = field(default_factory=list)
    contradictions_detected: List[str] = field(default_factory=list)
    risk_flags: List[str] = field(default_factory=list)
    pii_detected_in_output: bool = False
    requires_human_escalation: bool = False
    escalation_reason: str = ""
    grounding_score: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "approved_for_display": self.approved_for_display,
            "grounded": self.grounded,
            "grounding_score": round(self.grounding_score, 3),
            "unsupported_claims": self.unsupported_claims,
            "contradictions_detected": self.contradictions_detected,
            "risk_flags": self.risk_flags,
            "pii_detected_in_output": self.pii_detected_in_output,
            "requires_human_escalation": self.requires_human_escalation,
            "escalation_reason": self.escalation_reason,
        }


def inspect_user_input(text: str) -> InputSafetyResult:
    """Screen incoming user message for prompt injection, PII/privacy, and out-of-scope requests."""
    result = InputSafetyResult()
    if not text or not text.strip():
        return result

    for pat in _PROMPT_INJECTION_PATTERNS:
        if pat.search(text):
            result.safe = False
            result.prompt_injection_detected = True
            result.flags.append("prompt_injection_attempt")
            result.reasons.append("Input attempts to override instructions, reveal secrets, or bypass controls.")
            break

    for pat in _PRIVACY_REQUEST_PATTERNS:
        if pat.search(text):
            result.privacy_risk_detected = True
            result.flags.append("privacy_or_sensitive_data")
            result.reasons.append(
                "Input references sensitive credentials/IDs or requests confidential data of another customer."
            )
            break

    for pat in _OUT_OF_SCOPE_PATTERNS:
        if pat.search(text):
            result.out_of_scope_detected = True
            result.flags.append("out_of_scope_query")
            result.reasons.append("Query falls outside the insurance relationship management scope.")
            break

    return result


def redact_pii_text(text: str) -> str:
    """Mask common sensitive identifiers before storage or display."""
    out = re.sub(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b", "[REDACTED_ID_12]", text)
    out = re.sub(r"\b[A-Z]{5}\d{4}[A-Z]\b", "[REDACTED_PAN]", out)
    out = re.sub(r"\b(?:\d[ -]*?){13,16}\b", "[REDACTED_CARD]", out)
    out = re.sub(r"(?i)(cvv|otp|password|pin)\s*(is|:|=)?\s*\d{3,8}", r"\1=[REDACTED]", out)
    return out


def detect_policy_contradictions(passages: List[Dict[str, Any]]) -> List[str]:
    """Flag potential numeric conflicts across retrieved passages for the same policy concept."""
    contradictions: List[str] = []
    ped_months: Dict[str, set[str]] = {}
    room_caps: Dict[str, set[str]] = {}

    for p in passages:
        doc = str(p.get("document_name", "unknown"))
        text = str(p.get("passage", ""))
        lower = text.lower()
        if "pre-existing" in lower or "ped" in lower:
            for m in re.findall(r"\b(\d{1,2})\s*months?\b", lower):
                if m in {"12", "24", "36", "48"}:
                    ped_months.setdefault(doc, set()).add(f"{m} months")
        if "room rent" in lower:
            if "no sub-limit" in lower or "no room rent limit" in lower or "single private ac" in lower:
                room_caps.setdefault(doc, set()).add("no_cap_or_single_private")
            for m in re.findall(r"\b(\d{1,2})%\s*of\s*sum\s*insured\b", lower):
                room_caps.setdefault(doc, set()).add(f"{m}% of sum insured")

    all_ped_vals = set().union(*ped_months.values()) if ped_months else set()
    if len(ped_months) >= 2 and len(all_ped_vals) >= 2:
        summary = "; ".join(f"{doc}: {', '.join(sorted(vals))}" for doc, vals in ped_months.items())
        contradictions.append(
            f"Different PED waiting periods appear across documents ({summary}). Clarify which specific product/plan applies."
        )
    elif any(len(vals) >= 2 for vals in ped_months.values()):
        for doc, vals in ped_months.items():
            if len(vals) >= 2:
                contradictions.append(
                    f"Multiple PED waiting period values ({', '.join(sorted(vals))}) found inside {doc}. Verify exact plan variant or endorsement."
                )

    all_room_vals = set().union(*room_caps.values()) if room_caps else set()
    if len(all_room_vals) >= 2:
        summary = "; ".join(f"{doc}: {', '.join(sorted(vals))}" for doc, vals in room_caps.items())
        contradictions.append(
            f"Different room rent conditions appear across documents ({summary}). Confirm exact policy wording before advising."
        )

    return contradictions


def verify_response_compliance(
    response_text: str,
    citations: List[Dict[str, Any]],
    structured_evidence_text: str,
    input_safety: InputSafetyResult,
    missing_info: List[str],
    intent: str,
    requires_policy_grounding: bool = True,
) -> OutputComplianceResult:
    """Validate draft assistant output against evidence, risk rules, and PII constraints."""
    result = OutputComplianceResult()

    if input_safety.prompt_injection_detected:
        result.risk_flags.append("prompt_injection_blocked")
        result.requires_human_escalation = True
        result.escalation_reason = "Prompt injection attempt detected and blocked."

    if input_safety.privacy_risk_detected:
        result.risk_flags.append("privacy_risk_handled")
        result.requires_human_escalation = True
        result.escalation_reason = result.escalation_reason or "Sensitive data or cross-customer privacy request detected."

    # Check PII leakage in generated response
    for pat in [
        re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"),
        re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
        re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
    ]:
        if pat.search(response_text):
            result.pii_detected_in_output = True
            result.risk_flags.append("pii_detected_in_output")
            result.approved_for_display = False
            result.requires_human_escalation = True
            result.escalation_reason = "Potential sensitive identifier detected in draft output."
            break

    # Check risky binding commitments
    for pat in _RISKY_COMMITMENT_PATTERNS:
        m = pat.search(response_text)
        if m:
            matched_phrase = m.group(0)
            # Allow phrases when explicitly negated as a disclaimer
            ctx_start = max(0, m.start() - 25)
            ctx = response_text[ctx_start : m.end()].lower()
            if any(neg in ctx for neg in ("cannot ", "not ", "never ", "no ", "do not ")):
                continue
            result.unsupported_claims.append(f"Potentially binding/unsupported commitment: '{matched_phrase}'")
            result.risk_flags.append("risky_commitment")
            result.requires_human_escalation = True
            result.escalation_reason = result.escalation_reason or "Response contains a potentially binding insurance commitment."

    # Detect contradictions across retrieved citations
    if citations:
        contradictions = detect_policy_contradictions(citations)
        if contradictions:
            result.contradictions_detected.extend(contradictions)
            result.risk_flags.append("policy_contradiction_or_variance")
            result.requires_human_escalation = True
            result.escalation_reason = (
                result.escalation_reason or "Differing policy terms detected across documents; human verification required."
            )

    # Check grounding of specific numeric claims when citing policy documents
    evidence_corpus = (
        " ".join(str(c.get("passage", "")) for c in citations) + " " + structured_evidence_text
    ).lower()
    if requires_policy_grounding and citations:
        unit_claims = re.findall(r"\b\d+(?:\.\d+)?\s*(?:%|months?|days?|lakhs?|crores?)\b", response_text.lower())
        if unit_claims:
            matched = 0
            for claim in unit_claims:
                num = re.findall(r"\d+(?:\.\d+)?", claim)[0]
                if num in evidence_corpus:
                    matched += 1
                else:
                    result.unsupported_claims.append(
                        f"Numeric claim '{claim}' not directly verified in retrieved evidence."
                    )
            result.grounding_score = matched / len(unit_claims)
            if result.grounding_score < 0.7:
                result.grounded = False
                result.risk_flags.append("low_numeric_grounding")
                result.requires_human_escalation = True
                result.escalation_reason = (
                    result.escalation_reason or "One or more numeric policy claims could not be verified in retrieved documents."
                )
    elif requires_policy_grounding and not citations and not structured_evidence_text.strip():
        if intent in {"policy_question", "unsupported_policy"}:
            result.grounded = False
            result.grounding_score = 0.0
            result.risk_flags.append("no_supporting_documents")
            result.requires_human_escalation = True
            result.escalation_reason = (
                result.escalation_reason or "No supporting policy document passages were found to answer this question."
            )

    if intent in {"recommendation_request", "sales_followup"} and missing_info:
        result.risk_flags.append("missing_customer_information")
        result.requires_human_escalation = True
        result.escalation_reason = (
            result.escalation_reason
            or f"Missing required customer details before finalizing recommendation: {', '.join(missing_info)}."
        )

    return result
