"""Starter configuration: rules (SRS 6.1 / FR-IND-01), thresholds, alert rule, awareness, resources."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import AlertRule, AppSetting, AwarenessContent, Rule, TrustedResource, User
from app.services.risk import DEFAULT_BANDS, DEFAULT_THRESHOLDS, DEFAULT_WEIGHTS

K = "keyword"
STARTER_RULES: list[dict] = [
    # ---- investment
    dict(name="Guaranteed returns", type=K, category="investment", weight=0.45,
         pattern={"terms": ["guaranteed return", "guaranteed returns", "guaranteed profit", "assured return",
                            "assured returns", "fixed returns", "fixed profit", "100% guaranteed", "guarantee profit"]},
         explanation="Promises guaranteed or fixed returns"),
    dict(name="Risk-free investment", type=K, category="investment", weight=0.35,
         pattern={"terms": ["risk free", "risk-free", "no risk", "zero risk", "without any risk", "0 risk"]},
         explanation="Claims the investment has no risk"),
    dict(name="Double your money", type="regex", category="investment", weight=0.5,
         pattern={"regex": r"(double|triple|2x|3x|10x)\s+(your\s+)?(money|investment|amount|capital)"},
         explanation="Promises to multiply money"),
    dict(name="Unrealistic monthly return", type="numeric", category="investment", weight=0.5,
         pattern={"metric": "monthly_return_pct", "op": ">", "value": 10},
         explanation="Claimed return above 10% per month"),
    dict(name="Daily profit claims", type=K, category="investment", weight=0.3,
         pattern={"terms": ["daily profit", "daily income", "earn daily", "profit every day", "daily payout", "daily returns"]},
         explanation="Promises daily profit or payout"),
    dict(name="Trading tips for payment", type=K, category="investment", weight=0.25,
         pattern={"terms": ["sure shot", "sureshot", "jackpot call", "intraday tips", "vip group", "premium signals",
                            "100% accuracy", "insider tips", "operator call"]},
         explanation="Paid trading tips or 'sure shot' calls"),
    dict(name="Crypto investment pitch", type=K, category="investment", weight=0.2,
         pattern={"terms": ["usdt", "crypto mining", "bitcoin investment", "forex trading", "binary trading", "crypto trading"]},
         explanation="Crypto/forex investment pitch"),
    dict(name="Ponzi / referral scheme", type=K, category="investment", weight=0.35,
         pattern={"terms": ["refer and earn", "joining bonus", "level income", "matrix plan", "chain system",
                            "binary plan", "referral income", "recruit members"]},
         explanation="Income based on recruiting others"),
    # ---- job / task
    dict(name="Work from home high pay", type="phrase_list", category="job", weight=0.3,
         pattern={"all": ["work from home", "per day"]},
         explanation="Work-from-home job promising daily pay"),
    dict(name="Task-based earning", type=K, category="job", weight=0.45,
         pattern={"terms": ["like videos", "like youtube videos", "liking videos", "liking youtube videos", "like and subscribe task",
                            "rate hotels", "google reviews", "review task",
                            "simple task", "prepaid task", "task based", "subscribe channels", "rating task"]},
         explanation="Paid for liking, rating or reviewing (task scam)"),
    dict(name="Job with fee", type="regex", category="job", weight=0.5,
         pattern={"regex": r"(registration|joining|training|kit|onboarding|interview|id card)\s+(fee|charge|amount|deposit)"},
         explanation="Job or offer requires paying a fee"),
    dict(name="Guaranteed job", type=K, category="job", weight=0.4,
         pattern={"terms": ["guaranteed job", "100% job", "job guarantee", "confirmed job", "direct joining",
                            "no interview", "without interview", "100% placement"]},
         explanation="Guarantees a job or skips the interview"),
    dict(name="Part-time easy income", type=K, category="job", weight=0.25,
         pattern={"terms": ["part time job", "part-time job", "earn from mobile", "earn from home", "easy money",
                            "housewives", "students can earn", "no experience needed"]},
         explanation="Easy part-time income pitch"),
    # ---- advance fee / loans
    dict(name="Advance payment request", type=K, category="advance_fee", weight=0.4,
         pattern={"terms": ["advance payment", "pay first", "processing fee", "file charge", "unlock fee",
                            "release fee", "tax before withdrawal", "pay to withdraw", "activation fee"]},
         explanation="Asks for money before giving the benefit"),
    dict(name="Instant loan without checks", type=K, category="loan", weight=0.35,
         pattern={"terms": ["instant loan", "no cibil", "without cibil", "no documents", "loan without documents",
                            "low cibil", "bad cibil", "pre-approved loan", "loan in 5 minutes"]},
         explanation="Instant loan without credit checks"),
    # ---- urgency / pressure
    dict(name="Urgency pressure", type=K, category="urgency", weight=0.2,
         pattern={"terms": ["limited slots", "limited seats", "only today", "offer ends", "hurry", "last chance",
                            "act now", "urgent", "immediately", "within 24 hours", "few seats left"]},
         explanation="Pressure to act immediately"),
    dict(name="Secrecy request", type=K, category="urgency", weight=0.25,
         pattern={"terms": ["don't tell anyone", "do not tell anyone", "keep it secret", "confidential offer"]},
         explanation="Asks the victim to keep it secret"),
    # ---- sensitive information / phishing
    dict(name="OTP / PIN request", type="regex", category="phishing", weight=0.6,
         pattern={"regex": r"(share|send|tell|give|enter)\s+(the\s+|your\s+|me\s+)?(otp|pin|cvv|password|upi pin|mpin)"},
         explanation="Asks for OTP, PIN, CVV or password"),
    dict(name="KYC / account block threat", type=K, category="phishing", weight=0.4,
         pattern={"terms": ["kyc update", "kyc expired", "account will be blocked", "account blocked",
                            "account suspended", "pan card update", "sim will be blocked", "electricity will be disconnected"]},
         explanation="Threatens account block to push action"),
    dict(name="Prize / lottery", type=K, category="giveaway", weight=0.4,
         pattern={"terms": ["you have won", "lottery", "lucky draw", "claim your prize", "kbc", "gift voucher won", "cash prize"]},
         explanation="Unexpected prize or lottery"),
    # ---- impersonation
    dict(name="Regulator / authority impersonation", type=K, category="impersonation", weight=0.25,
         pattern={"terms": ["sebi registered", "rbi approved", "government approved", "rbi registered",
                            "ministry of", "cbi", "customs department", "cyber police", "digital arrest"]},
         explanation="Claims regulator or government backing"),
    # ---- payment channel
    dict(name="Payment to UPI ID", type="entity", category="payment", weight=0.15,
         pattern={"entity_type": "upi"}, explanation="Asks for payment to a UPI ID"),
    dict(name="Crypto wallet / gift card payment", type=K, category="payment", weight=0.3,
         pattern={"terms": ["wallet address", "trc20", "erc20", "gift card", "amazon voucher", "google play card"]},
         explanation="Payment by crypto wallet or gift card"),
    dict(name="Large amount claim", type="numeric", category="payment", weight=0.1,
         pattern={"metric": "amount_inr", "op": ">=", "value": 50000},
         explanation="Mentions a large rupee amount"),
    # ---- contact pattern
    dict(name="Move to messaging app", type=K, category="contact", weight=0.15,
         pattern={"terms": ["contact on whatsapp", "whatsapp me", "dm me", "message on telegram", "join telegram",
                            "join our telegram", "click the link", "inbox me"]},
         explanation="Pushes contact to WhatsApp/Telegram"),
    dict(name="Shortened or suspicious link", type="entity", category="contact", weight=0.25,
         pattern={"entity_type": "domain", "values": ["bit.ly", "tinyurl.com", "cutt.ly", "rb.gy", "t.ly", "shorturl.at",
                                                      "is.gd", "wa.link", ".xyz", ".top", ".club", ".vip", ".online"]},
         explanation="Shortened link or high-risk domain"),
]

AWARENESS = [
    dict(category="investment", title="Fake investment and trading groups",
         body="Groups on Telegram and Instagram promise fixed daily or monthly profits from stock tips, crypto, or forex. "
              "Early small payouts build trust before larger deposits are taken.",
         warning_signs=["Guaranteed or fixed returns", "Returns above bank rates by a wide margin",
                        "Pressure to deposit more to 'unlock' withdrawals", "Unregistered advisers"],
         safety_tips=["Check adviser registration on the SEBI website", "Never pay to withdraw your own money",
                      "Report to 1930 or cybercrime.gov.in"]),
    dict(category="job", title="Task-based and fake job offers",
         body="Messages offer money for liking videos, rating hotels or writing reviews. After small payments, victims are asked "
              "to buy 'prepaid tasks' and lose larger sums.",
         warning_signs=["Payment for likes or reviews", "Registration or training fee", "No interview",
                        "Recruiter only reachable on WhatsApp/Telegram"],
         safety_tips=["Genuine employers do not charge fees", "Verify the company on its official website",
                      "Never share OTP or bank details"]),
]

RESOURCES = [
    dict(organization="National Cyber Crime Reporting Portal", category="Cybercrime reporting",
         description="Report online financial fraud and cybercrime.", link="https://cybercrime.gov.in"),
    dict(organization="Cyber fraud helpline 1930", category="Financial fraud reporting",
         description="Call 1930 quickly after a financial fraud to help block the transaction.", link="tel:1930"),
    dict(organization="SEBI – Registered intermediaries", category="Investment verification",
         description="Check whether an investment adviser or broker is SEBI-registered.", link="https://www.sebi.gov.in"),
    dict(organization="RBI Sachet", category="Investor awareness",
         description="Check entities and report unauthorised deposit-taking schemes.", link="https://sachet.rbi.org.in"),
    dict(organization="Sanchar Saathi – Chakshu", category="Consumer protection",
         description="Report suspected fraud calls, SMS and WhatsApp messages.", link="https://sancharsaathi.gov.in"),
]


def seed(db: Session) -> None:
    s = get_settings()
    if not db.scalar(select(User).where(User.email == s.bootstrap_admin_email)):
        db.add(User(name="Super Admin", email=s.bootstrap_admin_email,
                    password_hash=hash_password(s.bootstrap_admin_password), role="superadmin"))
    if not db.scalar(select(Rule).limit(1)):
        db.add_all(Rule(**r) for r in STARTER_RULES)
    for key, value in {"risk_weights": DEFAULT_WEIGHTS, "risk_bands": DEFAULT_BANDS,
                       "thresholds": DEFAULT_THRESHOLDS}.items():
        if not db.get(AppSetting, key):
            db.add(AppSetting(key=key, value=value))
    if not db.scalar(select(AlertRule).limit(1)):
        db.add(AlertRule(name="High and Critical items", condition={"min_level": "High"},
                         channels=["in_app", "email", "telegram"], recipients=[s.bootstrap_admin_email]))
        db.add(AlertRule(name="Watchlist hits", condition={"watchlist_hit": True}, channels=["in_app", "email"],
                         recipients=[s.bootstrap_admin_email], cooldown_minutes=0))
        db.add(AlertRule(name="Source failures", condition={"source_failure": True}, channels=["in_app"],
                         cooldown_minutes=60))
    if not db.scalar(select(AwarenessContent).limit(1)):
        db.add_all(AwarenessContent(**a) for a in AWARENESS)
    if not db.scalar(select(TrustedResource).limit(1)):
        db.add_all(TrustedResource(**r) for r in RESOURCES)
    db.commit()
