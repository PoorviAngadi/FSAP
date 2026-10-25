"""Risk scoring (SRS 10.6).

Each signal s_k in [0, 1] is scaled by a configurable reliability factor w_k and the signals
are combined with a noisy-OR:

    Risk = 100 × (1 − Π_k (1 − w_k · s_k))

so independent evidence adds up (rules + ML + a known scam phone number scores higher than
any one alone) while no single weak signal can reach Critical. A missing ML model simply
drops its term, so analysis continues with rules, similarity and entity history (Section 19).
"""

from dataclasses import dataclass

DEFAULT_WEIGHTS = {"rule": 0.9, "ml": 0.9, "similarity": 0.8, "entity": 0.8}
DEFAULT_BANDS = {"medium": 40, "high": 65, "critical": 85}  # Low < medium
DEFAULT_THRESHOLDS = {"review": 40, "alert": 65, "case_suggest": 85}


@dataclass
class RiskResult:
    score: float
    level: str
    components: dict


def level_for(score: float, bands: dict | None = None) -> str:
    b = bands or DEFAULT_BANDS
    if score >= b["critical"]:
        return "Critical"
    if score >= b["high"]:
        return "High"
    if score >= b["medium"]:
        return "Medium"
    return "Low"


def combine(rule: float, ml: float | None, similarity: float, entity: float,
            weights: dict | None = None, bands: dict | None = None) -> RiskResult:
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    signals = {"rule": rule, "ml": ml, "similarity": similarity, "entity": entity}
    remaining = 1.0
    for k, s in signals.items():
        if s is None:
            continue
        remaining *= 1.0 - max(0.0, min(1.0, w[k])) * max(0.0, min(1.0, s))
    score = round(100 * (1.0 - remaining), 1)
    return RiskResult(score, level_for(score, bands),
                      {k: (round(v, 3) if v is not None else None) for k, v in signals.items()})
