"""Entity extraction (SRS FR-ENT-01/02).

Returns dicts: {"type", "value", "normalized", "start", "end"}.
Types: phone, url, domain, email, upi, handle, company, amount, percent.
"""

import re
from urllib.parse import urlparse

import phonenumbers

_URL = re.compile(
    r"(?:(?:https?://)|(?:www\.))[^\s<>\"')\]]+"
    r"|\b(?:[a-z0-9-]+\.)+(?:com|in|net|org|xyz|top|online|site|club|info|biz|live|shop|app|io|co|me|vip|link|cc|pro)\b(?:/[^\s<>\"')\]]*)?",
    re.IGNORECASE,
)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
# UPI VPA: name@handle with no dot after the handle (e.g. rahul.k@okaxis, 98765@ybl)
_UPI = re.compile(r"\b[\w.\-]{2,256}@[a-z][a-z0-9]{1,30}\b(?!\.[a-z0-9])", re.IGNORECASE)
_TG_HANDLE = re.compile(r"(?<![\w@])@([a-z][a-z0-9_]{4,31})\b", re.IGNORECASE)
_TG_LINK = re.compile(r"\b(?:https?://)?(?:t\.me|telegram\.me)/([a-z0-9_+]{3,64})", re.IGNORECASE)
_AMOUNT = re.compile(
    r"(?:₹|rs\.?|inr)\s?(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakh|lakhs|lac|crore|cr)?"
    r"|(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakh|lakhs|lac|crore|cr)?\s*(?:rupees|rs\b|inr)",
    re.IGNORECASE,
)
_PERCENT = re.compile(r"(\d{1,4}(?:\.\d+)?)\s?%")
_COMPANY = re.compile(
    r"\b((?:[A-Z][A-Za-z0-9&]+\s){0,4}[A-Z][A-Za-z0-9&]+)\s+"
    r"(Pvt\.?\s?Ltd\.?|Private Limited|Limited|Ltd\.?|LLP|Inc\.?|Technologies|Solutions|Investments?|"
    r"Capital|Finance|Financial Services|Trading|Ventures|Enterprises|Consultancy|Global)\b"
)
_MULT = {"k": 1e3, "thousand": 1e3, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "crore": 1e7, "cr": 1e7}


def _norm_url(raw: str) -> tuple[str, str]:
    url = raw.rstrip(".,;:!?")
    full = url if re.match(r"https?://", url, re.I) else "http://" + url
    host = (urlparse(full).hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    return url, host


def extract(text: str, default_region: str = "IN") -> list[dict]:
    text = text or ""
    found: list[dict] = []
    taken: list[tuple[int, int]] = []

    def add(t, value, norm, s, e):
        found.append({"type": t, "value": value, "normalized": norm, "start": s, "end": e})
        taken.append((s, e))

    def overlaps(s, e):
        return any(s < te and e > ts for ts, te in taken)

    for m in _EMAIL.finditer(text):
        add("email", m.group(0), m.group(0).lower(), m.start(), m.end())
    for m in _URL.finditer(text):
        if overlaps(m.start(), m.end()):
            continue
        url, host = _norm_url(m.group(0))
        if not host or "." not in host:
            continue
        add("url", url, url.lower(), m.start(), m.start() + len(url))
        add("domain", host, host, m.start(), m.start() + len(url))
    for m in _TG_LINK.finditer(text):
        add("handle", "@" + m.group(1), "telegram:" + m.group(1).lower(), m.start(), m.end())
    for m in _UPI.finditer(text):
        if overlaps(m.start(), m.end()):
            continue
        add("upi", m.group(0), m.group(0).lower(), m.start(), m.end())
    for m in _TG_HANDLE.finditer(text):
        if overlaps(m.start(), m.end()):
            continue
        add("handle", "@" + m.group(1), "telegram:" + m.group(1).lower(), m.start(), m.end())

    for pm in phonenumbers.PhoneNumberMatcher(text, default_region):
        if overlaps(pm.start, pm.end):
            continue
        e164 = phonenumbers.format_number(pm.number, phonenumbers.PhoneNumberFormat.E164)
        add("phone", pm.raw_string, e164, pm.start, pm.end)

    for m in _AMOUNT.finditer(text):
        num = m.group(1) or m.group(3)
        unit = (m.group(2) or m.group(4) or "").lower()
        try:
            value = float(num.replace(",", "")) * _MULT.get(unit, 1)
        except ValueError:
            continue
        add("amount", m.group(0).strip(), f"{value:.0f}", m.start(), m.end())
    for m in _PERCENT.finditer(text):
        add("percent", m.group(0), m.group(1), m.start(), m.end())
    for m in _COMPANY.finditer(text):
        name = f"{m.group(1)} {m.group(2)}".strip()
        add("company", name, re.sub(r"[^a-z0-9]+", " ", name.lower()).strip(), m.start(), m.end())

    # de-duplicate on (type, normalized)
    seen, unique = set(), []
    for ent in found:
        key = (ent["type"], ent["normalized"])
        if key not in seen:
            seen.add(key)
            unique.append(ent)
    return unique


# ---------------------------------------------------------------- return claims (numeric rules)
_RETURN = re.compile(
    r"(\d{1,4}(?:\.\d+)?)\s?%\s*(?:returns?|profit|interest|roi|gain)?\s*"
    r"(?:(?:per|a|every|in)\s*|/\s*)?(day|daily|week|weekly|month|monthly|year|yearly|annum|annually)",
    re.IGNORECASE,
)
_DOUBLE = re.compile(
    r"(double|triple|2x|3x)\s+(?:your\s+)?(?:money|investment|amount)?\s*in\s+(\d{1,3})\s*(day|days|week|weeks|month|months)", re.I)
_TO_MONTH = {"day": 30, "daily": 30, "week": 4.33, "weekly": 4.33, "month": 1, "monthly": 1,
             "year": 1 / 12, "yearly": 1 / 12, "annum": 1 / 12, "annually": 1 / 12}


def monthly_return_claims(text: str) -> list[float]:
    """Claimed returns converted to % per month. '2% daily' -> 60.0"""
    out = []
    for m in _RETURN.finditer(text or ""):
        out.append(float(m.group(1)) * _TO_MONTH[m.group(2).lower()])
    for m in _DOUBLE.finditer(text or ""):
        factor = {"double": 100, "2x": 100, "triple": 200, "3x": 200}[m.group(1).lower()]
        n = int(m.group(2))
        unit = m.group(3).lower().rstrip("s")
        months = n / 30 if unit == "day" else n / 4.33 if unit == "week" else n
        if months > 0:
            out.append(factor / months)
    return out
