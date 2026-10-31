import io

SCAM = ("Earn guaranteed returns of 4% daily in our VIP trading group! Risk free, limited slots, act now. "
        "Pay registration fee Rs 999 to rahul.k@okaxis and WhatsApp +91 98765 43210. Join t.me/fastmoneyvip")
LEGIT = "Reminder: the college library will remain closed on Saturday for stock verification."


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_analyze_scam_vs_legit(client):
    s = client.post("/api/v1/analyze", json={"text": SCAM}).json()
    assert s["risk_level"] in {"High", "Critical"}
    assert s["category"] == "investment"
    assert any("guaranteed" in e.lower() for e in s["explanation"])
    assert "disclaimer" in s and s["safety_actions"]
    legit = client.post("/api/v1/analyze", json={"text": LEGIT}).json()
    assert legit["risk_level"] == "Low"


def test_analyze_insufficient(client):
    r = client.post("/api/v1/analyze", json={"text": "hello"}).json()
    assert r["insufficient_information"] is True


def test_report_flow_case_evidence_watchlist(client, admin_headers):
    png = io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 100)
    r = client.post("/api/v1/reports", data={"message": SCAM, "platform": "telegram", "consent": "true",
                                             "location": "Belagavi"},
                    files=[("files", ("shot.png", png, "image/png"))])
    assert r.status_code == 201, r.text
    body = r.json()
    ref = body["reference_code"]
    assert body["result"]["risk_level"] in {"High", "Critical"}
    assert client.get(f"/api/v1/reports/{ref}").json()["status"] == "Submitted"

    # review queue + alert created
    q = client.get("/api/v1/items?review_status=pending", headers=admin_headers).json()
    item_id = q[0]["id"]
    alerts = client.get("/api/v1/alerts", headers=admin_headers).json()
    assert any(a["item_id"] == item_id for a in alerts)

    # detail shows entities and the rule detections
    d = client.get(f"/api/v1/items/{item_id}", headers=admin_headers).json()
    assert {"phone", "upi"} <= {e["type"] for e in d["entities"]}
    assert any(x["signal"] == "rule" for x in d["detections"])

    # case with evidence snapshot
    c = client.post("/api/v1/cases", json={"title": "VIP trading group", "item_ids": [item_id]},
                    headers=admin_headers).json()
    detail = client.get(f"/api/v1/cases/{c['id']}", headers=admin_headers).json()
    assert len(detail["evidence"]) == 2  # text snapshot + screenshot
    for ev in detail["evidence"]:
        v = client.get(f"/api/v1/evidence/{ev['id']}/verify", headers=admin_headers).json()
        assert v["intact"] is True
    assert client.get(f"/api/v1/reports/{ref}").json()["status"] == "Linked to Case"

    # watch the case entities, then a new post reusing the phone number is auto-linked + flagged
    w = client.post(f"/api/v1/cases/{c['id']}/watch-entities", headers=admin_headers).json()
    assert w["added"] >= 2
    r2 = client.post("/api/v1/reports", data={"message": "New offer, call 9876543210 today", "consent": "true"})
    assert r2.status_code == 201
    detail = client.get(f"/api/v1/cases/{c['id']}", headers=admin_headers).json()
    assert len(detail["items"]) == 2
    assert "seen in" in " ".join(r2.json()["result"]["explanation"])

    # confirming the case raises entity reputation for future scoring
    client.patch(f"/api/v1/cases/{c['id']}", json={"status": "Closed - Confirmed", "note": "verified"},
                 headers=admin_headers)
    again = client.post("/api/v1/analyze", json={"text": "Contact rahul.k@okaxis for details"}).json()
    assert again["risk_level"] in {"High", "Critical"}

    # audit trail exists
    log = client.get("/api/v1/audit", headers=admin_headers).json()
    assert {"create_case", "update_case", "watch_case_entities"} <= {a["action"] for a in log}


def test_report_validation(client):
    r = client.post("/api/v1/reports", data={"consent": "true"})
    assert r.status_code == 422
    r = client.post("/api/v1/reports", data={"message": "x", "consent": "true"},
                    files=[("files", ("a.exe", io.BytesIO(b"MZ"), "application/octet-stream"))])
    assert r.status_code == 415


def test_rule_crud_versioning_and_test(client, admin_headers):
    rule = {"name": "Crypto doubling", "type": "keyword", "pattern": {"terms": ["usdt doubling"]},
            "category": "investment", "weight": 0.5, "explanation": "Promises to double USDT"}
    bad = client.post("/api/v1/rules", json=rule | {"type": "regex", "pattern": {"regex": "("}}, headers=admin_headers)
    assert bad.status_code == 422
    r = client.post("/api/v1/rules", json=rule, headers=admin_headers).json()
    t = client.post("/api/v1/rules/test", json={"rule_id": r["id"], "text": "Best USDT doubling plan"},
                    headers=admin_headers).json()
    assert t["sample"]["matched"] is True
    u = client.put(f"/api/v1/rules/{r['id']}", json=rule | {"weight": 0.6}, headers=admin_headers).json()
    assert u["version"] == 2


def test_rbac(client, admin_headers):
    client.post("/api/v1/auth/register", json={"name": "Citizen", "email": "citizen@example.com", "password": "Belagavi2026x"})
    tok = client.post("/api/v1/auth/login", data={"username": "citizen@example.com", "password": "Belagavi2026x"}).json()
    h = {"Authorization": f"Bearer {tok['access_token']}"}
    assert client.get("/api/v1/items", headers=h).status_code == 403
    assert client.get("/api/v1/items").status_code == 401
    assert client.post("/api/v1/rules", json={}, headers=h).status_code in {403, 422}


def test_source_not_enabled_is_reported(client, admin_headers):
    r = client.post("/api/v1/sources", json={"name": "IG #easymoney", "type": "instagram_hashtag",
                                             "identifier": "easymoney", "authorization_note": "Tier B demo"},
                    headers=admin_headers).json()
    assert r["validation"]["ok"] is False and r["status"] == "failed"


def test_public_search_masks(client):
    r = client.get("/api/v1/search", params={"q": "9876543210"}).json()
    assert r["matches"], r
    assert all("98765" not in m["value"] for m in r["matches"])


def test_evidence_list_watch_toggle_and_trends(client, admin_headers):
    r = client.post("/api/v1/reports", data={"message": SCAM + " vault test", "consent": "true"}).json()
    items = client.get("/api/v1/items?q=vault test", headers=admin_headers).json()
    c = client.post("/api/v1/cases", json={"title": "Vault case", "item_ids": [items[0]["id"]]}, headers=admin_headers).json()
    ev = client.get(f"/api/v1/evidence?case_id={c['id']}", headers=admin_headers).json()
    assert ev and ev[0]["case_code"] == c["code"]
    w = client.post("/api/v1/watchlists", json={"type": "keyword", "value": "vipgroup", "case_id": c["id"]},
                    headers=admin_headers).json()
    assert client.patch(f"/api/v1/watchlists/{w['id']}", json={"active": False}, headers=admin_headers).json()["active"] is False
    s = client.get("/api/v1/stats", headers=admin_headers).json()
    assert len(s["daily"]) == 30 and sum(d["High"] + d["Critical"] for d in s["daily"]) >= 1
    assert r["reference_code"]


def test_ml_train_from_labels(client, admin_headers, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "rate_limit_enabled", False)
    st = client.get("/api/v1/ml/status", headers=admin_headers).json()
    assert st["requirements"]["min_total"] == 20
    assert client.post("/api/v1/ml/train", json={}, headers=admin_headers).status_code == 422  # not enough labels yet
    scams = ["Earn guaranteed {n}% daily returns, risk free, join VIP group now",
             "Part time job earn {n}00 per day liking videos, registration fee 499"]
    legit = ["College notice {n}: library closed Saturday for stock verification",
             "Team meeting moved to {n} pm in conference room B"]
    for n in range(1, 8):
        for t in scams + legit:
            client.post("/api/v1/reports", data={"message": t.format(n=n), "consent": "true"})
    for it in client.get("/api/v1/items?limit=200", headers=admin_headers).json():
        label = "not_scam" if it["risk_level"] == "Low" else "scam"
        client.post(f"/api/v1/items/{it['id']}/label", json={"label": label}, headers=admin_headers)
    meta = client.post("/api/v1/ml/train", json={"version": "test-1"}, headers=admin_headers)
    assert meta.status_code == 200, meta.text
    assert meta.json()["metrics"]["confusion_matrix"]["labels"]
    res = client.post("/api/v1/analyze", json={"text": "Earn guaranteed 9% daily returns, risk free"}).json()
    assert res["ml"] and res["ml"]["model_version"] == "test-1"
    from app.ml.classifier import ARTIFACTS, get_classifier
    import shutil
    shutil.rmtree(ARTIFACTS, ignore_errors=True)
    get_classifier.cache_clear()
