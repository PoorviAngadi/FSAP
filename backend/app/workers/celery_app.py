from celery import Celery

from app.core.config import get_settings

_s = get_settings()
celery = Celery("fsap", broker=_s.redis_url, backend=_s.redis_url, include=["app.workers.tasks"])
celery.conf.update(
    task_acks_late=True,  # a crashed worker does not lose the job (NFR-REL-02)
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    timezone="Asia/Kolkata",
    beat_schedule={
        "poll-sources": {"task": "app.workers.tasks.poll_sources", "schedule": 60.0},
        "expire-watchlists": {"task": "app.workers.tasks.expire_watchlists", "schedule": 3600.0},
        "purge-bot-checks": {"task": "app.workers.tasks.purge_bot_checks", "schedule": 3600.0},
    },
)
app = celery  # `celery -A app.workers.celery_app` finds this
