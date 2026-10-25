"""Configurable detection rules (SRS FR-RULE-01..05, 6.1).

Rule pattern shapes by type:
  keyword      {"terms": ["guaranteed returns", "risk free"]}          any term matches
  phrase_list  {"all": ["work from home", "registration fee"]}          every phrase must appear
  regex        {"regex": "pay\\s+(?:a\\s+)?(?:small\\s+)?fee"}
  entity       {"entity_type": "upi"} or {"entity_type": "domain", "values": ["bit.ly"]}
  numeric      {"metric": "monthly_return_pct", "op": ">", "value": 10}
               {"metric": "amount_inr", "op": ">=", "value": 100000}
"""

import operator
import re
from dataclasses import dataclass, field

from app.services.entities import monthly_return_claims

_OPS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le, "==": operator.eq}


@dataclass
class RuleSpec:
    id: int | None
    name: str
    type: str
    pattern: dict
    category: str
    weight: float
    explanation: str = ""
    scope: list = field(default_factory=list)


@dataclass
class RuleMatch:
    rule_id: int | None
    name: str
    category: str
    weight: float
    explanation: str
    evidence: list[str]


class RuleError(ValueError):
    pass


def validate_pattern(rule_type: str, pattern: dict) -> None:
    if rule_type == "keyword":
        if not pattern.get("terms"):
            raise RuleError("keyword rule needs non-empty 'terms'")
    elif rule_type == "phrase_list":
        if not pattern.get("all"):
            raise RuleError("phrase_list rule needs non-empty 'all'")
    elif rule_type == "regex":
        try:
            re.compile(pattern.get("regex", ""))
        except re.error as exc:
            raise RuleError(f"invalid regex: {exc}") from exc
        if not pattern.get("regex"):
            raise RuleError("regex rule needs 'regex'")
    elif rule_type == "entity":
        if not pattern.get("entity_type"):
            raise RuleError("entity rule needs 'entity_type'")
    elif rule_type == "numeric":
        if pattern.get("metric") not in {"monthly_return_pct", "amount_inr"} or pattern.get("op") not in _OPS:
            raise RuleError("numeric rule needs metric (monthly_return_pct|amount_inr), op and value")
        float(pattern.get("value"))
    else:
        raise RuleError(f"unknown rule type '{rule_type}'")


def _contains(text: str, term: str) -> bool:
    term = term.lower().strip()
    if not term:
        return False
    if re.fullmatch(r"[\w ]+", term):
        return re.search(r"\b" + re.escape(term) + r"\b", text) is not None
    return term in text


def evaluate_rule(rule: RuleSpec, text: str, raw_text: str, entities: list[dict]) -> RuleMatch | None:
    p, ev = rule.pattern, []
    if rule.type == "keyword":
        ev = [t for t in p["terms"] if _contains(text, t)]
    elif rule.type == "phrase_list":
        hits = [t for t in p["all"] if _contains(text, t)]
        ev = hits if len(hits) == len(p["all"]) else []
    elif rule.type == "regex":
        m = re.search(p["regex"], text, re.IGNORECASE)
        ev = [m.group(0)] if m else []
    elif rule.type == "entity":
        wanted = {v.lower() for v in p.get("values", [])}
        for e in entities:
            if e["type"] == p["entity_type"] and (not wanted or any(e["normalized"].endswith(w) for w in wanted)):
                ev.append(e["value"])
    elif rule.type == "numeric":
        op, threshold = _OPS[p["op"]], float(p["value"])
        if p["metric"] == "monthly_return_pct":
            values = monthly_return_claims(raw_text)
            ev = [f"{v:.0f}% per month claimed" for v in values if op(v, threshold)]
        else:
            values = [float(e["normalized"]) for e in entities if e["type"] == "amount"]
            ev = [f"₹{v:,.0f}" for v in values if op(v, threshold)]
    if not ev:
        return None
    return RuleMatch(rule.id, rule.name, rule.category, rule.weight, rule.explanation or rule.name, ev[:5])


def evaluate(rules: list[RuleSpec], text: str, raw_text: str, entities: list[dict], source_id: int | None = None) -> list[RuleMatch]:
    out = []
    for r in rules:
        if r.scope and source_id not in r.scope:
            continue
        m = evaluate_rule(r, text, raw_text, entities)
        if m:
            out.append(m)
    return out


def rule_score(matches: list[RuleMatch]) -> float:
    """Noisy-OR of rule weights: 1 - Π(1 - w). Saturates toward 1 as evidence accumulates."""
    prod = 1.0
    for m in matches:
        prod *= 1.0 - max(0.0, min(1.0, m.weight))
    return 1.0 - prod


def top_category(matches: list[RuleMatch]) -> str | None:
    totals: dict[str, float] = {}
    for m in matches:
        if m.category in {"urgency", "contact", "payment"}:
            continue  # supporting signals, not a scam type on their own
        totals[m.category] = totals.get(m.category, 0) + m.weight
    return max(totals, key=totals.get) if totals else None
