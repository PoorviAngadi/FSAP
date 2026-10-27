# Deploying to the cloud

Result: `https://your-domain` with automatic HTTPS, PostgreSQL, Redis, background workers, daily backups,
Telegram webhook. About 45 minutes the first time.

## 1. What you need

| Item | Notes |
| --- | --- |
| A Linux server (Ubuntu 22.04/24.04), 2 vCPU, 4 GB RAM, 40 GB disk | Any cloud: AWS Lightsail/EC2, Azure, GCP, DigitalOcean, or a college server with a public IP. Student credits (GitHub Student Pack, Azure for Students) usually cover it |
| A domain or subdomain | e.g. `scamcheck.yourcollege.edu.in`, or a cheap `.in` domain |
| Ports 80 and 443 open | In the cloud firewall / security group |

## 2. Point the domain at the server

At your DNS provider add an **A record**: `scamcheck` → `<server public IP>`. Wait until `ping scamcheck.your-domain` shows that IP.

## 3. Install Docker on the server

```bash
ssh ubuntu@<server-ip>
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && newgrp docker
```

## 4. Get the code and configure

```bash
git clone https://github.com/<you>/fsap.git && cd fsap
cp .env.prod.example .env.prod
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # run 3x: SECRET_KEY, POSTGRES_PASSWORD, TELEGRAM_WEBHOOK_SECRET
nano .env.prod                                                    # fill every CHANGE_ME, DOMAIN, PUBLIC_BASE_URL
```

`POSTGRES_PASSWORD` must also appear inside `DATABASE_URL`.

## 5. Start

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
docker compose -f docker-compose.prod.yml ps        # all "running"/"healthy"; migrate "exited (0)"
curl https://YOUR-DOMAIN/health/ready
```

The app **refuses to start** in production if the secret key, admin password or database are unsafe;
`docker compose ... logs api` says which setting to fix.

## 6. First login

Open `https://YOUR-DOMAIN` → Staff login with `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD`.
`REQUIRE_STAFF_MFA=true` sends every staff member to **My security** to set up 2FA first.
Then change the admin password and create named accounts for each investigator under **Users**.

## 7. Telegram webhook

```bash
docker compose -f docker-compose.prod.yml exec api python -m app.bots.run telegram-webhook https://YOUR-DOMAIN
```

## 8. Operations

| Task | Command |
| --- | --- |
| Logs | `docker compose -f docker-compose.prod.yml logs -f api worker` |
| Update to new code | `git pull && docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build` (migrations run automatically) |
| Backups | Daily at ~02:30 IST into `./backups/`, kept 14 days. Copy them off the server regularly |
| Restore a backup | `gunzip -c backups/fsap-YYYYMMDD-HHMM.sql.gz \| docker compose -f docker-compose.prod.yml exec -T db psql -U fsap fsap` |
| Metrics | `/metrics` is blocked at the proxy; scrape `api:8000/metrics` from inside the Docker network (set `METRICS_TOKEN`) |
| Health | `/health` (process up), `/health/ready` (database + Redis) |

## 9. Hardening checklist

- [ ] SSH: key login only, `PasswordAuthentication no`, `sudo ufw allow 22,80,443/tcp && sudo ufw enable`
- [ ] `REQUIRE_STAFF_MFA=true`, `API_DOCS=false`
- [ ] Backups copied off the server (e.g. weekly to college storage)
- [ ] `sudo unattended-upgrades` for OS security patches
- [ ] Review the audit log weekly (Staff console → Audit)

## Database migrations (developers)

Schema changes go through Alembic:

```bash
cd backend
# edit app/models/core.py, then:
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

CI fails if the models and migrations disagree (`alembic check`).
