"""Platform-independent bot logic.

Private chats (Telegram, WhatsApp, Instagram DM):
    user sends/forwards a message or screenshot -> risk + reasons + "Report this" button
    "/status FSAP-XXXX" -> report status; "report" -> report the last checked message
Groups and channels (Telegram):
    every post is analysed; only suspicious posts are stored (privacy by design);
    posts at/above BOT_GUARD_MIN_LEVEL get a warning reply in the group (guard mode);
    "/check" as a reply to a message checks that message; admins toggle with "/guard on|off".

Adapters (telegram.py, meta.py) translate platform payloads into Incoming / Button events
and send Outgoing messages. Nothing here talks to a platform directly.
"""

import logging
import re
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import ratelimit
from app.core.config import get_settings
from app.models import BotCheck, Item, Report, Source
from app.models.core import utcnow
from app.services import ocr, pipeline
from app.services.alerts import LEVEL_RANK
from app.services.intake import CollectedPost, UploadedFile, create_report_item, ingest_post, new_reference

log = logging.getLogger(__name__)

CHECK_TTL = timedelta(hours=24)
MAX_IMAGES = 3
ICON = {"Low": "🟢", "Medium": "🟡", "High": "🟠", "Critical": "🔴"}
SAFETY = {
    "Critical": ["Do not pay or share any OTP, PIN or bank details.", "Block the sender.",
                 "Already paid? Call 1930 now and report at cybercrime.gov.in."],
    "High": ["Do not pay any fee or deposit.", "Verify the company or adviser on official websites (SEBI, RBI).",
             "Report the account on the platform."],
    "Medium": ["Be careful. Verify through official channels before acting.", "Never share OTP or PIN."],
    "Low": ["No strong scam signs found. Stay alert to any request for money or personal details."],
}
WELCOME = (
    "👋 ScamCheck Belagavi\n\n"
    "Forward me any suspicious message, job offer or investment pitch — or send a screenshot — "
    "and I'll tell you how risky it looks and why.\n\n"
    "• I only keep your message if you tap \"Report\".\n"
    "• Check a report: /status FSAP-XXXXXXXX\n\n"
    "Results are automated, not legal proof. Lost money? Call 1930 or visit cybercrime.gov.in"
)
GROUP_INTRO = (
    "Hi! I'm ScamCheck. I'll reply with a warning when a message here looks like a financial or job scam.\n"
    "I only store messages that look suspicious. Reply /check to any message to check it.\n"
    "Group admins: /guard off to stop warnings, /guard on to resume."
)
_STATUS = re.compile(r"^/?status(?:@\w+)?\s+(fsap-[a-z0-9]{8})\b", re.I)
_CMD = re.compile(r"^/(\w+)(?:@\w+)?\s*(.*)$", re.S)


@dataclass
class MediaRef:
    ref: str  # platform file id, media id or URL
    mime: str = "image/jpeg"


@dataclass
class Incoming:
    platform: str
    chat_id: str
    chat_type: str  # private | group | channel
    message_id: str
    text: str = ""
    media: list[MediaRef] = field(default_factory=list)
    user_id: str | None = None
    user_name: str | None = None
    chat_title: str | None = None
    chat_username: str | None = None
    reply_to_text: str | None = None
    reply_to_message_id: str | None = None


@dataclass
class Button:
    title: str
    payload: str


@dataclass
class Outgoing:
    chat_id: str
    text: str
    buttons: list[Button] = field(default_factory=list)
    reply_to: str | None = None


class BotService:
    def __init__(self, db: Session, adapter):
        self.db = db
        self.adapter = adapter
        self.platform = adapter.platform
        self.settings = get_settings()
        self.alert_ids: list[int] = []

    # ------------------------------------------------------------------ helpers
    def _images(self, inc: Incoming) -> list[UploadedFile]:
        files = []
        for m in inc.media[:MAX_IMAGES]:
            try:
                f = self.adapter.download(m.ref)
            except Exception as exc:  # noqa: BLE001 - a failed download must not break the reply
                log.warning("media download failed: %s", exc)
                f = None
            if f:
                files.append(f)
        return files

    @staticmethod
    def _summary(r: pipeline.AnalysisResult) -> str:
        lines = [f"{ICON[r.risk_level]} Risk: {r.risk_level} ({r.risk_score:.0f}/100)"]
        if r.category:
            lines.append(f"Looks like: {r.category.replace('_', ' ')} scam")
        if r.insufficient_information:
            lines += ["", "Not enough to judge. Send the full message, the link or phone number, or a screenshot."]
        elif r.explanation:
            lines += ["", "Why:"] + [f"• {x}" for x in r.explanation[:5]]
        else:
            lines += ["", "No known scam signs found."]
        lines += ["", "What to do:"] + [f"• {x}" for x in SAFETY[r.risk_level]]
        lines += ["", "Automated check, not legal proof. Lost money? Call 1930 or visit cybercrime.gov.in"]
        return "\n".join(lines)

    def finish(self) -> None:
        self.db.commit()
        pipeline.schedule_alerts(self.alert_ids)
        self.alert_ids = []

    # ------------------------------------------------------------------ entry points
    def handle_message(self, inc: Incoming) -> list[Outgoing]:
        if inc.chat_type == "private":
            out = self._private(inc)
        else:
            out = self._group(inc)
        self.finish()
        return out

    def handle_button(self, chat_id: str, payload: str) -> list[Outgoing]:
        out = []
        if payload.startswith("report:") and payload[7:].isdigit():
            out = self._report(chat_id, int(payload[7:]))
        self.finish()
        return out

    def added_to_chat(self, chat_id: str, chat_type: str, title: str | None, added_by: str | None) -> list[Outgoing]:
        src = self._group_source(chat_id, title, added_by)
        if src.status == "paused":
            src.status = "active"
        self.finish()
        return [Outgoing(chat_id, GROUP_INTRO)] if chat_type == "group" else []

    def removed_from_chat(self, chat_id: str) -> None:
        src = self._find_source(chat_id)
        if src:
            src.status = "paused"
            src.last_error = "Bot was removed from the chat"
        self.finish()

    def set_guard(self, chat_id: str, on: bool) -> list[Outgoing]:
        src = self._group_source(chat_id, None, None)
        src.config = {**(src.config or {}), "guard": on}
        self.finish()
        return [Outgoing(chat_id, "Scam warnings are ON for this group." if on else
                         "Scam warnings are OFF. I'll still flag suspicious posts to investigators.")]

    # ------------------------------------------------------------------ private chats
    def _private(self, inc: Incoming) -> list[Outgoing]:
        text = (inc.text or "").strip()
        low = text.lower()
        reply = lambda t, b=None: [Outgoing(inc.chat_id, t, b or [])]  # noqa: E731

        if low in {"/start", "start", "hi", "hello", "help", "/help", "menu"} or low.startswith("/start"):
            return reply(WELCOME)
        if m := _STATUS.match(text):
            return reply(self._status(m.group(1).upper()))
        if low.startswith("/status") or low == "status":
            return reply("Send it like this: /status FSAP-1A2B3C4D")
        if low in {"report", "/report"}:
            last = self.db.scalar(select(BotCheck).where(BotCheck.platform == self.platform, BotCheck.chat_id == inc.chat_id)
                                  .order_by(BotCheck.id.desc()).limit(1))
            return self._report(inc.chat_id, last.id) if last else reply("Send me the suspicious message first.")
        if not ratelimit.check(f"bot:{self.platform}:{inc.chat_id}", self.settings.bot_checks_per_hour, 3600):
            return reply("You've sent a lot of checks this hour. Please try again a little later.")
        if not text and not inc.media:
            return reply("Send me the message text, a link, a phone number or a screenshot to check.")

        files = self._images(inc)
        ocr_text = "\n".join(t for t in (ocr.image_text(f.data) for f in files) if t)
        full = "\n".join(x for x in (text, ocr_text) if x)
        if not full:
            return reply("I couldn't read any text in that image. Please paste the message text instead.")
        r = pipeline.analyze_text(self.db, full)
        check = BotCheck(platform=self.platform, chat_id=inc.chat_id, text=text, ocr_text=ocr_text,
                         media_refs=[{"ref": m.ref, "mime": m.mime} for m in inc.media[:MAX_IMAGES]],
                         risk_score=r.risk_score, risk_level=r.risk_level)
        self.db.add(check)
        self.db.flush()
        label = "🚩 Report this scam" if LEVEL_RANK[r.risk_level] >= 1 else "Report anyway"
        return reply(self._summary(r), [Button(label, f"report:{check.id}")])

    def _status(self, code: str) -> str:
        rep = self.db.scalar(select(Report).where(Report.reference_code == code))
        if not rep:
            return f"No report found with code {code}."
        item = self.db.scalar(select(Item).where(Item.report_id == rep.id))
        lvl = f" · risk {item.risk_level}" if item else ""
        return f"Report {code}\nStatus: {rep.status}{lvl}\nSubmitted: {rep.submitted_at:%d %b %Y}"

    def _report(self, chat_id: str, check_id: int) -> list[Outgoing]:
        check = self.db.get(BotCheck, check_id)
        now = utcnow()
        created = check.created_at if check else None
        if created is not None and created.tzinfo is None:
            created = created.replace(tzinfo=now.tzinfo)
        if not check or check.chat_id != chat_id or check.platform != self.platform:
            return [Outgoing(chat_id, "That check was not found. Send the message again.")]
        if check.report_id:
            rep = self.db.get(Report, check.report_id)
            return [Outgoing(chat_id, f"Already reported. Your code: {rep.reference_code}")]
        if now - created > CHECK_TTL:
            return [Outgoing(chat_id, "That check has expired. Please send the message again.")]

        files = self._images(Incoming(self.platform, chat_id, "private", "", media=[MediaRef(**m) for m in check.media_refs]))
        report = Report(reference_code=new_reference(), platform=self.platform,
                        description=f"Submitted via {self.platform} bot")
        self.db.add(report)
        self.db.flush()
        item = create_report_item(self.db, report, check.text or check.ocr_text, [], [], files)
        if not item.ocr_text and check.ocr_text:
            item.ocr_text = check.ocr_text
        result = pipeline.process_item(self.db, item)
        self.alert_ids += result.alert_ids
        check.report_id = report.id
        dup = " It matches an earlier report — thank you." if item.duplicate_of_id else ""
        return [Outgoing(chat_id, f"✅ Reported. Your reference code: {report.reference_code}\n"
                                  f"Check it any time: /status {report.reference_code}{dup}\n\n"
                                  "Investigators review flagged reports. Thank you for warning others.")]

    # ------------------------------------------------------------------ groups / channels
    def _find_source(self, chat_id: str) -> Source | None:
        return self.db.scalar(select(Source).where(Source.type == f"{self.platform}_bot", Source.identifier == str(chat_id)))

    def _group_source(self, chat_id: str, title: str | None, added_by: str | None) -> Source:
        src = self._find_source(chat_id)
        if not src:
            src = Source(name=title or f"{self.platform} chat {chat_id}", type=f"{self.platform}_bot", identifier=str(chat_id),
                         poll_interval_sec=3600, config={"push": True, "guard": True},
                         authorization_note=f"Bot added to the chat by {added_by or 'a chat admin'} on {utcnow():%d %b %Y}")
            self.db.add(src)
            self.db.flush()
        elif title and src.name.startswith(f"{self.platform} chat"):
            src.name = title
        return src

    def _group(self, inc: Incoming) -> list[Outgoing]:
        cmd = _CMD.match((inc.text or "").strip())
        if cmd and cmd.group(1).lower() == "check":
            target = inc.reply_to_text or cmd.group(2)
            if not target:
                return [Outgoing(inc.chat_id, "Reply /check to the message you want me to check.", reply_to=inc.message_id)]
            r = pipeline.analyze_text(self.db, target)
            return [Outgoing(inc.chat_id, self._summary(r), reply_to=inc.reply_to_message_id or inc.message_id)]
        if cmd and cmd.group(1).lower() in {"start", "help"}:
            return [Outgoing(inc.chat_id, GROUP_INTRO)]

        src = self._group_source(inc.chat_id, inc.chat_title, None)
        if src.status == "paused":
            return []
        files = self._images(inc)
        ocr_text = "\n".join(t for t in (ocr.image_text(f.data) for f in files) if t)
        full = "\n".join(x for x in (inc.text, ocr_text) if x)
        if not full:
            return []
        pre = pipeline.analyze_text(self.db, full, source_id=src.id)
        src.last_fetch_at = utcnow()
        if pre.risk_score < self.settings.bot_store_min_score:
            return []  # not suspicious: not stored (privacy by design)

        url = f"https://t.me/{inc.chat_username}/{inc.message_id}" if inc.chat_username and self.platform == "telegram" else None
        item, alert_ids = ingest_post(self.db, src, CollectedPost(
            external_id=f"{inc.chat_id}:{inc.message_id}", text=inc.text or "", url=url,
            author_handle=f"@{inc.user_name}" if inc.user_name else None, posted_at=utcnow(), media=files or None))
        self.alert_ids += alert_ids
        if not item:
            return []
        guard_on = (src.config or {}).get("guard", True)
        min_rank = LEVEL_RANK.get(self.settings.bot_guard_min_level, 2)
        if inc.chat_type == "group" and guard_on and LEVEL_RANK[item.risk_level] >= min_rank:
            reasons = "\n".join(f"• {x}" for x in (item.explanation or [])[:3])
            return [Outgoing(inc.chat_id,
                             f"⚠️ Possible scam — {item.risk_level} risk ({item.risk_score:.0f}/100)\n{reasons}\n\n"
                             "Do not pay any fee or share OTP/bank details. Verify on official websites.",
                             reply_to=inc.message_id)]
        return []


def purge_expired_checks(db: Session) -> int:
    """Delete unreported private checks older than 24 h (privacy)."""
    cutoff = utcnow() - CHECK_TTL
    rows = db.scalars(select(BotCheck).where(BotCheck.report_id.is_(None), BotCheck.created_at < cutoff)).all()
    for r in rows:
        db.delete(r)
    db.commit()
    return len(rows)
