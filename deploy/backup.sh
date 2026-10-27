#!/bin/sh
# Daily PostgreSQL backup at ~02:30 IST (21:00 UTC). Keeps KEEP_DAYS days of compressed dumps in ./backups.
# Restore:  gunzip -c backups/fsap-YYYYMMDD-HHMM.sql.gz | docker compose -f docker-compose.prod.yml exec -T db psql -U fsap fsap
set -eu
mkdir -p /backups
backup() {
  f="/backups/fsap-$(date -u +%Y%m%d-%H%M).sql.gz"
  if pg_dump --no-owner --clean --if-exists | gzip -9 > "$f.part"; then
    mv "$f.part" "$f"
    echo "backup ok: $f ($(du -h "$f" | cut -f1))"
  else
    rm -f "$f.part"
    echo "backup FAILED" >&2
  fi
  find /backups -name 'fsap-*.sql.gz' -mtime +"${KEEP_DAYS:-14}" -delete
}
backup  # one at start-up
while true; do
  now=$(date -u +%s)
  next=$(date -u -d "$(date -u +%Y-%m-%d) 21:00" +%s 2>/dev/null || echo $((now + 86400)))
  [ "$next" -le "$now" ] && next=$((next + 86400))
  sleep $((next - now))
  backup
done
