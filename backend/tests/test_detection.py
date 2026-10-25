from app.services import entities, normalize, risk
from app.services.rules_engine import RuleSpec, evaluate, rule_score, validate_pattern


def test_deobfuscate_spaced_and_leet():
    n = normalize.normalize("G U A R A N T E E D  pr0fit in 7 days")
    d = normalize.deobfuscate(n)
    assert "guaranteed" in d
    assert "profit" in d
    assert "7 days" in d  # plain numbers untouched


def test_simhash_near_duplicate():
    a = "Join our VIP trading group and earn guaranteed 5% daily profit, limited slots, contact now"
    b = "Join our VIP trading group and earn guaranteed 5% daily profit, limited slots, contact us now"
    c = "The municipal water supply will be interrupted on Monday for maintenance work in ward 12"
    ha, hb, hc = (normalize.simhash(normalize.normalize(x)) for x in (a, b, c))
    assert normalize.hamming(ha, hb) <= 10
    assert normalize.hamming(ha, hc) > 10


def test_entity_extraction():
    text = ("Contact +91 98765 43210 or pay to rahul.k@okaxis. Visit www.quick-profit.xyz/join "
            "or t.me/fastmoneyvip. Mail hr@abc-jobs.com. Fee Rs. 2,500. Earn 3% daily. "
            "Sunrise Wealth Investments Pvt Ltd is SEBI registered.")
    ents = entities.extract(text)
    types = {(e["type"], e["normalized"]) for e in ents}
    assert ("phone", "+919876543210") in types
    assert ("upi", "rahul.k@okaxis") in types
    assert ("domain", "quick-profit.xyz") in types
    assert ("handle", "telegram:fastmoneyvip") in types
    assert ("email", "hr@abc-jobs.com") in types
    assert ("amount", "2500") in types
    assert any(t == "company" and "sunrise wealth" in v for t, v in types)
    assert not any(t == "upi" and "abc-jobs" in v for t, v in types)  # email is not a UPI id


def test_monthly_return_claims():
    assert entities.monthly_return_claims("earn 2% daily") == [60.0]
    assert entities.monthly_return_claims("12% per annum FD")[0] == 1.0
    assert entities.monthly_return_claims("double your money in 30 days")[0] == 100.0


def test_rules_and_noisy_or():
    rules = [
        RuleSpec(1, "guaranteed", "keyword", {"terms": ["guaranteed returns"]}, "investment", 0.45),
        RuleSpec(2, "monthly", "numeric", {"metric": "monthly_return_pct", "op": ">", "value": 10}, "investment", 0.5),
        RuleSpec(3, "fee", "regex", {"regex": r"registration\s+fee"}, "job", 0.5),
        RuleSpec(4, "scoped", "keyword", {"terms": ["guaranteed returns"]}, "investment", 0.9, scope=[99]),
    ]
    raw = "Guaranteed returns of 3% daily!"
    text = normalize.normalize(raw)
    m = evaluate(rules, text, raw, entities.extract(raw), source_id=1)
    assert {x.rule_id for x in m} == {1, 2}
    assert abs(rule_score(m) - (1 - 0.55 * 0.5)) < 1e-9


def test_validate_pattern_rejects_bad_regex():
    import pytest

    from app.services.rules_engine import RuleError

    with pytest.raises(RuleError):
        validate_pattern("regex", {"regex": "("})


def test_risk_combine_without_ml_and_bands():
    r = risk.combine(rule=0.9, ml=None, similarity=0.0, entity=0.0)
    assert r.level in {"High", "Critical"}
    low = risk.combine(rule=0.0, ml=None, similarity=0.0, entity=0.0)
    assert low.score == 0 and low.level == "Low"
    ent = risk.combine(rule=0.0, ml=None, similarity=0.0, entity=1.0)
    assert ent.level == "High"  # confirmed-case entity alone is High
