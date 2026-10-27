"""Text normalization (SRS FR-COL-04, 10.1).

Two views of every text:
- normalized: NFKC, lowercase, zero-width chars removed, whitespace collapsed.
  Used for hashing, display-safe search and the ML model.
- deobfuscated: normalized + joined spaced letters ("g u a r a n t e e d")
  + leetspeak repaired inside words ("pr0fit"). Used for rule matching.
"""

import hashlib
import re
import unicodedata

_ZERO_WIDTH = re.compile(r"[​-‏⁠﻿]")
_WS = re.compile(r"\s+")
# 4+ single letters separated by single spaces/dots/dashes: "g u a r a n t e e d"
_SPACED = re.compile(r"\b(?:[a-z][\s.\-_*]){3,}[a-z]\b")
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
_TOKEN = re.compile(r"[a-z0-9@$]+")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = _ZERO_WIDTH.sub("", text)
    return _WS.sub(" ", text).strip().lower()


def _fix_leet(match: re.Match) -> str:
    tok = match.group(0)
    has_alpha = any(c.isalpha() for c in tok)
    has_leet = any(c in "013457@$" for c in tok)
    # Only repair mixed tokens like "pr0fit"; leave pure numbers ("30") and emails alone.
    if has_alpha and has_leet and not tok.isdigit() and sum(c.isalpha() for c in tok) >= 2:
        return tok.translate(_LEET)
    return tok


def deobfuscate(normalized: str) -> str:
    out = _SPACED.sub(lambda m: re.sub(r"[\s.\-_*]", "", m.group(0)), normalized)
    out = _TOKEN.sub(_fix_leet, out)
    return out


def content_hash(normalized: str) -> str:
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- simhash (near-duplicates)
def _shingles(text: str) -> list[str]:
    """Unigrams + bigrams: robust to small edits in short ads, distinct for unrelated text."""
    words = re.findall(r"\w+", text)
    return words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]


def simhash(text: str) -> int:
    """64-bit SimHash, returned as a signed int so it fits a BIGINT column."""
    vec = [0] * 64
    for sh in _shingles(text):
        h = int.from_bytes(hashlib.md5(sh.encode(), usedforsecurity=False).digest()[:8], "big")
        for i in range(64):
            vec[i] += 1 if (h >> i) & 1 else -1
    value = sum(1 << i for i in range(64) if vec[i] > 0)
    return value - (1 << 64) if value >= (1 << 63) else value


def hamming(a: int, b: int) -> int:
    return bin((a ^ b) & ((1 << 64) - 1)).count("1")
