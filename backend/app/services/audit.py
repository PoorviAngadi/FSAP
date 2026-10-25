from sqlalchemy.orm import Session

from app.models import AuditLog


def audit(db: Session, user, action: str, obj_type: str, obj_id, before=None, after=None, ip: str | None = None):
    """Append-only audit record (SRS FR-USR-03, NFR-AUD-01). Caller commits."""
    db.add(AuditLog(user_id=getattr(user, "id", None), action=action, object_type=obj_type,
                    object_id=str(obj_id), before=before, after=after, ip=ip))


def snapshot(obj, fields: list[str]) -> dict:
    out = {}
    for f in fields:
        v = getattr(obj, f, None)
        out[f] = v.isoformat() if hasattr(v, "isoformat") else v
    return out
