from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserCreateIn(RegisterIn):
    role: str = Field(pattern="^(reporter|investigator|admin|ml_admin|superadmin)$")


class AnalyzeIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(pattern="^(keyword|phrase_list|regex|entity|numeric)$")
    pattern: dict
    category: str = Field(min_length=1, max_length=40)
    weight: float = Field(ge=0, le=1)
    scope: list[int] = []
    explanation: str = ""
    active: bool = True


class RuleTestIn(BaseModel):
    rule: RuleIn | None = None
    rule_id: int | None = None
    text: str | None = None
    recent_items: int = Field(default=0, ge=0, le=1000)


class SettingsIn(BaseModel):
    risk_weights: dict[str, float] | None = None
    risk_bands: dict[str, float] | None = None
    thresholds: dict[str, float] | None = None


class SourceIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    type: str
    identifier: str = Field(min_length=1, max_length=500)
    poll_interval_sec: int = Field(default=300, ge=60)
    authorization_note: str = Field(min_length=3, description="How the team is authorized to collect this source")
    config: dict = {}


class SourcePatch(BaseModel):
    name: str | None = None
    poll_interval_sec: int | None = Field(default=None, ge=60)
    status: str | None = Field(default=None, pattern="^(active|paused)$")
    authorization_note: str | None = None


class LabelIn(BaseModel):
    label: str = Field(pattern="^(scam|not_scam|unsure)$")


class CaseIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    item_ids: list[int] = []
    priority: str = Field(default="Medium", pattern="^(Low|Medium|High|Critical)$")
    summary: str = ""


class CasePatch(BaseModel):
    status: str | None = Field(default=None, pattern="^(Open|Investigating|Escalated|Closed - Confirmed|Closed - Not Scam)$")
    priority: str | None = Field(default=None, pattern="^(Low|Medium|High|Critical)$")
    assignee_id: int | None = None
    note: str | None = None
    summary: str | None = None


class CaseItemsIn(BaseModel):
    item_ids: list[int]
    reason: str = "linked by investigator"


class WatchIn(BaseModel):
    case_id: int | None = None
    type: str = Field(pattern="^(phone|upi|domain|email|handle|company|keyword|url)$")
    value: str = Field(min_length=2, max_length=500)
    ends_at: datetime | None = None


class AlertRuleIn(BaseModel):
    name: str
    condition: dict
    channels: list[str] = ["in_app"]
    recipients: list[str] = []
    cooldown_minutes: int = Field(default=30, ge=0)
    active: bool = True


class AlertPatch(BaseModel):
    status: str = Field(pattern="^(New|Acknowledged|Resolved)$")


class ReportStatusIn(BaseModel):
    status: str = Field(pattern="^(Submitted|Under Review|Linked to Case|Verified|Unverified|Resolved)$")
    scam_type: str | None = None


class LocalAlertIn(BaseModel):
    category: str
    title: str
    description: str
    location: str = "Belagavi"
    verified: bool = False
