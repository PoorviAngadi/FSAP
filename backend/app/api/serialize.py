"""Model -> JSON helpers. PII masking for non-case views (SRS NFR-PRIV-04)."""

import re

from app.services.pipeline import AnalysisResult

DISCLAIMER = ("This is an automated risk assessment, not legal proof that any person, account or company "
              "is fraudulent. Verify independently and report fraud at cybercrime.gov.in or 1930.")

SAFETY = {
    "Critical": ["Do not pay or share any OTP, PIN or bank details.", "Stop contact and block the account.",
                 "If you have paid, call 1930 immediately and report at cybercrime.gov.in."],
    "High": ["Do not pay any fee or deposit.", "Verify the company or adviser on official registers (SEBI, RBI).",
             "Report the account on the platform and to cybercrime.gov.in."],
    "Medium": ["Be cautious; verify the offer through official channels before acting.",
               "Never share OTP, PIN or passwords."],
    "Low": ["No strong scam indicators found, but stay alert to requests for money or personal data."],
}


def mask(value: str | None) -> str | None:
    if not value:
        return value
    def _phone(m):
        digits = re.sub(r"\D", "", m.group(0))
        return digits[:2] + "*" * (len(digits) - 4) + digits[-2:]

    value = re.sub(r"\+?\d[\d\s-]{8,}\d", _phone, value)
    return re.sub(r"@([a-zA-Z0-9_]{2})[a-zA-Z0-9_]+", r"@\1***", value)


def analysis(r: AnalysisResult) -> dict:
    return {
        "risk_score": r.risk_score,
        "risk_level": r.risk_level,
        "category": r.category,
        "explanation": r.explanation,
        "indicators": r.rule_matches,
        "ml": r.ml,
        "signals": r.components,
        "entities": [{"type": e["type"], "value": e["value"]} for e in r.entities],
        "similar_count": len(r.similar),
        "insufficient_information": r.insufficient_information,
        "safety_actions": SAFETY[r.risk_level],
        "disclaimer": DISCLAIMER,
    }


def item(i, full: bool = True) -> dict:
    d = {
        "id": i.id, "origin": i.origin, "platform": i.platform, "source_id": i.source_id, "report_id": i.report_id,
        "url": i.url, "author_handle": i.author_handle if full else mask(i.author_handle),
        "text": i.text if full else mask(i.text), "ocr_text": i.ocr_text if full else "",
        "posted_at": i.posted_at, "collected_at": i.collected_at, "risk_score": i.risk_score,
        "risk_level": i.risk_level, "category": i.category, "explanation": i.explanation,
        "review_status": i.review_status, "label": i.label, "suggested_case_id": i.suggested_case_id,
        "duplicate_of_id": i.duplicate_of_id,
    }
    return d


def case(c) -> dict:
    return {k: getattr(c, k) for k in ("id", "code", "title", "status", "priority", "category", "assignee_id",
                                        "summary", "notes", "created_at", "closed_at")}


def source(s) -> dict:
    cfg = {k: v for k, v in (s.config or {}).items() if k not in {"token", "seen"}}
    return {k: getattr(s, k) for k in ("id", "name", "type", "identifier", "poll_interval_sec", "status",
                                        "authorization_note", "last_fetch_at", "last_error", "items_collected")} | {"config": cfg}


def rule(r) -> dict:
    return {k: getattr(r, k) for k in ("id", "name", "type", "pattern", "category", "weight", "scope",
                                        "explanation", "active", "version", "updated_at")}


def evidence(e) -> dict:
    return {k: getattr(e, k) for k in ("id", "case_id", "item_id", "type", "filename", "sha256", "captured_by",
                                        "captured_at", "version", "parent_id")} | {"content": e.content}


def alert(a) -> dict:
    return {k: getattr(a, k) for k in ("id", "alert_rule_id", "item_id", "case_id", "source_id", "severity",
                                        "message", "status", "sent_channels", "created_at")}
