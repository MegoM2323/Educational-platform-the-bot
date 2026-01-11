# THE_BOT Platform - Deployment Architecture & Service Consistency

## Service Port Mapping

### Core Application Services

| Service | Port | Interface | Protocol | Process Start | Status Check |
|---------|------|-----------|----------|---|--------------|
| Daphne (ASGI) | 8000 | 127.0.0.1 | HTTP | `daphne -b 127.0.0.1 -p 8000` | `systemctl status thebot-daphne.service` |
| Celery Worker | N/A | N/A | IPC via Redis | `celery -A config worker` | `systemctl status thebot-celery-worker.service` |
| Celery Beat | N/A | N/A | IPC via Redis | `celery -A config beat` | `systemctl status thebot-celery-beat.service` |
| nginx (Proxy) | 80 | 0.0.0.0 | HTTP | `nginx` | `systemctl status nginx` |
| nginx (SSL) | 443 | 0.0.0.0 | HTTPS | `nginx` | Certificate check |

### Data Services (Pre-existing)

| Service | Port | Host | Connection Method | Status Check |
|---------|------|------|---|--------------|
| PostgreSQL | 5432 | localhost | TCP socket | `SELECT 1` query |
| Redis | 6379 | localhost | TCP socket | `redis-cli PING` |

---

## Startup Order Dependencies

```
[System Boot / Deployment Start]
    │
    ├──→ [1] PostgreSQL (localhost:5432)
    │       ↓ (must be ready first)
    │
    ├──→ [2] Redis (localhost:6379)
    │       ↓ (broker + cache)
    │
    ├──→ [3] Daphne (127.0.0.1:8000)
    │       ↓ (ASGI server, depends on Django/PostgreSQL)
    │
    ├──→ [4] Celery Worker
    │       ↓ (depends on Redis broker)
    │
    ├──→ [5] Celery Beat
    │       ↓ (depends on Redis broker)
    │
    └──→ [6] nginx
            (reverse proxy, depends on Daphne:8000)
```

---

## Service Verification Matrix

### Pre-Deployment Checks (Phase 0)
- [x] SSH connectivity to production server (5.129.249.206)
- [x] Disk space > 10GB available
- [x] Redis service active and responding to PING
- [x] PostgreSQL service active
- [x] Port 80, 443 not in use
- [x] Port 8000 not in use (or will be cleaned up)

### Post-Service Start (Phase 4 end)
- [x] Port 8000 listening on 127.0.0.1 only (NOT 0.0.0.0)
- [x] Port 80 listening on 0.0.0.0
- [x] Port 443 listening on 0.0.0.0
- [x] All systemd services active (running state)
- [x] No lingering daphne processes on port 8000
- [x] No systemd restart loops detected

### Post-Cache Warmup (Phase 4.5 end)
- [x] Redis PING responds OK
- [x] Redis DB 0 (cache) accessible
- [x] Redis DB 1 (broker) accessible
- [x] Celery worker has registered tasks (count > 5)
- [x] Django cache read/write operations work

### Post-Health Checks (Phase 5 end)
- [x] All services running and stable for 30+ seconds
- [x] API `/api/health/` endpoint returns 200 or 202
- [x] Disk space available (< 90% used)

### Post-API Smoke Tests (Phase 5.5 end)
- [x] POST `/api/login` endpoint accessible (401 expected with invalid creds)
- [x] GET `/api/health` endpoint returns 200/202 (CRITICAL)
- [x] GET `/admin` endpoint accessible (200 or 302 redirect)
- [x] All endpoints respond within < 5s threshold

### Post-Database Verification (Phase 5.6 end)
- [x] PostgreSQL connectivity verified (SELECT 1)
- [x] `django_migrations` table exists and has recent entries
- [x] No pending migrations (or migration-in-progress state documented)
- [x] Database encoding is UTF-8
- [x] Database user permissions validated (CONNECT, USAGE)

### Post-Log Verification (Phase 5.7 end)
- [x] No ERROR or CRITICAL level messages in systemd logs (last 5 min)
- [x] No Python tracebacks or exception messages in logs
- [x] No connection refused errors
- [x] No service restart loops detected

### Post-SSL Verification (Phase 5.8 end)
- [x] SSL certificate file exists and is readable
- [x] Certificate is not expired
- [x] Certificate expires > 30 days in future (or warning issued)
- [x] Certificate CN/SAN matches domain (the-bot.ru)
- [x] HTTPS connectivity works (`curl https://the-bot.ru`)

### Post-Version Recording (Phase 5.9 end)
- [x] Git commit hash recorded
- [x] Deployment timestamp recorded
- [x] Version metadata file created on server: `/home/mg/.deployment-version`

---

## Port Usage Verification Commands

### Check all listening ports on production server
```bash
# SSH to production
ssh mg@5.129.249.206

# List all listening ports
sudo lsof -i -P -n | grep LISTEN

# Or alternative method
sudo netstat -tlnp | grep LISTEN

# Or modern method
sudo ss -tlnp | grep LISTEN
```

### Check specific ports
```bash
# Daphne on 8000 (should be 127.0.0.1 only, NOT 0.0.0.0)
sudo lsof -i :8000
sudo netstat -tlnp | grep 8000

# nginx on 80 and 443 (should be 0.0.0.0)
sudo lsof -i :80
sudo lsof -i :443
netstat -tlnp | grep -E ':80|:443'

# PostgreSQL on 5432 (should be localhost only)
sudo lsof -i :5432

# Redis on 6379 (should be localhost only)
sudo lsof -i :6379
redis-cli CLIENT LIST
```

### Verify service connections
```bash
# Daphne listening correctly
ss -tlnp | grep 8000
# Expected output: LISTEN ... 127.0.0.1:8000

# nginx listening
ss -tlnp | grep -E ':80|:443'
# Expected: 0.0.0.0:80, 0.0.0.0:443

# Celery connected to Redis
celery -A config inspect active
celery -A config inspect stats

# Check Redis connections count
redis-cli CLIENT LIST | wc -l
redis-cli INFO clients
```

---

## Network Connectivity Requirements

### From localhost (deployment server only)
- `127.0.0.1:8000` → Daphne (internal only, Django processes)
- `localhost:5432` → PostgreSQL (Django ORM)
- `localhost:6379` → Redis (cache, broker, Channels)

### From external network (users/clients)
- `0.0.0.0:80` → nginx → `127.0.0.1:8000` (Daphne, with HTTP→HTTPS redirect)
- `0.0.0.0:443` → nginx → `127.0.0.1:8000` (Daphne, via SSL/TLS)

### Service-to-Service Communication
- **Daphne ↔ PostgreSQL**: `localhost:5432`
- **Daphne ↔ Redis**: `localhost:6379` (cache)
- **Celery Worker ↔ Redis**: `localhost:6379/1` (broker connection)
- **Celery Beat ↔ Redis**: `localhost:6379/1` (broker connection)
- **Celery Beat → PostgreSQL**: `localhost:5432` (for DatabaseScheduler)

---

## Systemd Unit Files - Expected Configuration

### thebot-daphne.service
```ini
ExecStart=/home/mg/THE_BOT_platform/.venv/bin/daphne \
    -b 127.0.0.1 \
    -p 8000 \
    config.asgi:application

ExecStartPre=-/bin/sh -c 'pkill -9 -f "daphne.*8000" || true'
ExecStartPre=-/bin/sh -c 'sleep 2'

Restart=always
RestartSec=10
```

**Verification**:
```bash
# Check systemd file
cat /etc/systemd/system/thebot-daphne.service | grep ExecStart

# Check running process
ps aux | grep daphne

# Check port binding
netstat -tlnp | grep 8000
```

### thebot-celery-worker.service
```ini
ExecStart=/home/mg/THE_BOT_platform/.venv/bin/celery -A config worker \
    --loglevel=info \
    --concurrency=8 \
    --queues=default,priority,email,tasks,background

ExecStartPre=-/bin/sh -c 'pkill -9 -f "celery worker" || true'
```

**Verification**:
```bash
# Check running process
ps aux | grep celery | grep worker

# Check registered tasks
celery -A config inspect registered
```

### thebot-celery-beat.service
```ini
ExecStart=/home/mg/THE_BOT_platform/.venv/bin/celery -A config beat \
    --loglevel=info \
    --scheduler=django_celery_beat.schedulers:DatabaseScheduler
```

**Verification**:
```bash
# Check running process
ps aux | grep celery | grep beat

# Check scheduled tasks
celery -A config inspect scheduled
```

---

## Firewall Rules (ufw) - Expected Configuration

```bash
# Allow SSH (already allowed, usually)
sudo ufw allow 22/tcp

# Allow HTTP
sudo ufw allow 80/tcp

# Allow HTTPS
sudo ufw allow 443/tcp

# Block Daphne internal port (should NOT be accessible from outside)
sudo ufw deny 8000/tcp

# Block database port (should NOT be accessible from outside)
sudo ufw deny 5432/tcp

# Block Redis port (should NOT be accessible from outside)
sudo ufw deny 6379/tcp

# Verify rules
sudo ufw status numbered
```

---

## Health Check Endpoints & Expected Responses

| Endpoint | Method | Expected Code | Expected Body | Purpose |
|----------|--------|---|---|---|
| `/api/health/` | GET | 200 or 202 | JSON object with status | Application health |
| `/admin/` | GET | 200 or 302 | HTML or redirect location | Django admin panel |
| `/api/login/` | POST | 401 (invalid) or 200 (valid) | JSON with token or error | API authentication |

**Test commands**:
```bash
# Health check (should return 200 or 202)
curl -v http://localhost:8000/api/health/
curl -v http://the-bot.ru/api/health/

# Admin (should return 200 or 302 redirect)
curl -v http://localhost:8000/admin/

# Login test (should return 401 for invalid creds)
curl -X POST -v http://localhost:8000/api/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"invalid@test.com", "password":"wrong"}'

# HTTPS check
curl -v https://the-bot.ru/api/health/
```

---

## Troubleshooting Checklist

### Services Not Starting

```bash
# Check Daphne logs
journalctl -u thebot-daphne.service -n 50

# Check if port is in use
lsof -i :8000
netstat -tlnp | grep 8000

# Force kill any lingering processes
sudo pkill -9 -f daphne

# Verify venv exists
ls /home/mg/THE_BOT_platform/.venv/bin/daphne

# Check .env file permissions and contents
cat /home/mg/THE_BOT_platform/.env | grep -E 'SECRET_KEY|DATABASE|REDIS'

# Try starting manually
cd /home/mg/THE_BOT_platform/backend
source ../.venv/bin/activate
daphne -b 127.0.0.1 -p 8000 config.asgi:application
```

### Redis Connection Issues

```bash
# Check Redis service
systemctl status redis-server
sudo systemctl status redis-server

# Test Redis connectivity
redis-cli PING
# Expected: PONG

# Test specific database
redis-cli -n 0 PING
redis-cli -n 1 PING

# Check Redis connections
redis-cli CLIENT LIST
redis-cli INFO clients

# Check memory usage
redis-cli INFO memory

# Restart Redis if needed
sudo systemctl restart redis-server
```

### PostgreSQL Connection Issues

```bash
# Test connectivity
psql -U thebot_user -d thebot_db -h localhost -c "SELECT 1;"

# Check service
systemctl status postgresql
sudo systemctl status postgresql

# Verify credentials in .env
grep DATABASE /home/mg/THE_BOT_platform/.env

# Check PostgreSQL logs
sudo journalctl -u postgresql -n 50

# Restart PostgreSQL if needed
sudo systemctl restart postgresql
```

### nginx Issues

```bash
# Test nginx configuration
sudo nginx -t

# Check nginx logs
sudo tail -50 /var/log/nginx/error.log
sudo tail -50 /var/log/nginx/access.log

# Check if nginx is listening
ss -tlnp | grep nginx
lsof -i :80

# Verify upstream configuration
grep -A5 "upstream" /etc/nginx/sites-available/default

# Test upstream connectivity
curl -v http://127.0.0.1:8000/

# Reload nginx configuration
sudo nginx -s reload

# Restart if needed
sudo systemctl restart nginx
```

### Certificate Issues

```bash
# List certificates
sudo certbot certificates

# Check certificate details
openssl x509 -in /etc/letsencrypt/live/the-bot.ru/cert.pem -text -noout

# Check expiry date
openssl x509 -in /etc/letsencrypt/live/the-bot.ru/cert.pem -noout -dates

# Test HTTPS
curl -v https://the-bot.ru/

# Force renewal
sudo certbot renew --force-renewal

# Test renewal dry-run
sudo certbot renew --dry-run
```

---

## Deployment Timeline & Performance Expectations

| Phase | Duration | Purpose |
|-------|----------|---------|
| 0: Pre-Checks | 1-2 min | Verify prerequisites |
| 1: Backup | 1-2 min | Create backups |
| 2: Sync | 1 min | rsync code |
| 3: Migrate | 2-3 min | DB migrations, static files |
| 4: Services | 2-3 min | systemd units, service start |
| 4.5: Cache Warmup | 1-2 min | Redis/cache verification |
| 5: Health Checks | 1-2 min | Service status checks |
| 5.5: API Smoke Tests | 1-2 min | API endpoint tests |
| 5.6: DB Verification | 1 min | Database checks |
| 5.7: Log Verification | 1 min | Log analysis |
| 5.8: SSL Check | 1 min | Certificate validation |
| 5.9: Version Recording | <1 min | Metadata recording |
| **Total** | **15-22 min** | **Full deployment** |

---

## Critical Failure Scenarios & Recovery

### Scenario 1: Port 8000 Already in Use
**Symptom**: Phase 4 fails with "Address already in use"
**Cause**: Lingering daphne process from previous deployment
**Recovery**:
```bash
# Manual fix
sudo pkill -9 -f "daphne.*8000"
sleep 2
sudo systemctl restart thebot-daphne.service

# Automated in deploy (Phase 4 should handle this)
```

### Scenario 2: Redis Not Responding
**Symptom**: Phase 4.5 fails at "Redis connection FAILED"
**Cause**: Redis service down or misconfigured
**Recovery**:
```bash
sudo systemctl restart redis-server
redis-cli PING  # Should return PONG
redis-cli -n 1 PING  # Broker connection
```

### Scenario 3: Database Migrations Failed
**Symptom**: Phase 3 fails during "Applying..."
**Cause**: Migration error or permissions issue
**Recovery**:
```bash
# Check migration status
cd /home/mg/THE_BOT_platform/backend
python manage.py showmigrations --plan

# Manual rollback if needed
python manage.py migrate <app> <target_migration>

# Full deployment will trigger automatic rollback
```

### Scenario 4: Certificate Expired
**Symptom**: Phase 5.8 fails with "Certificate expired"
**Cause**: Let's Encrypt certificate renewal missed
**Recovery**:
```bash
sudo certbot renew --force-renewal

# Verify
openssl x509 -in /etc/letsencrypt/live/the-bot.ru/cert.pem -noout -dates

# Reload nginx
sudo nginx -s reload
```

### Scenario 5: API Endpoints Not Responding
**Symptom**: Phase 5.5 fails with "Health endpoint check failed"
**Cause**: Daphne not fully started, Django errors, or network issue
**Recovery**:
```bash
# Check Daphne status
journalctl -u thebot-daphne.service -n 50

# Check if port is listening
ss -tlnp | grep 8000

# Manual test
curl -v http://127.0.0.1:8000/api/health/

# If still failing, check Django errors
cd /home/mg/THE_BOT_platform/backend
python manage.py check
```

---

## Service Dependencies Graph

```
[PostgreSQL] ──→ [Django ORM]
                      ↓
                  [Daphne]
                 ↙    ↓    ↘
          [cache] [routing] [DB writes]
            ↓
        [Redis]
           ↙ ↘
    [Celery] [Channels]
      ↓
  [Workers]
```

---

## Environment Variables - Critical for Services

### Variables needed by Daphne
- `DJANGO_SETTINGS_MODULE=config.settings`
- `SECRET_KEY=<generated>`
- `DEBUG=False` (production)
- `ALLOWED_HOSTS=the-bot.ru,...`
- `DATABASE_URL=postgresql://...`
- `REDIS_URL=redis://localhost:6379/0`

### Variables needed by Celery Worker
- `CELERY_BROKER_URL=redis://localhost:6379/1`
- `CELERY_RESULT_BACKEND=redis://localhost:6379/2`
- `DJANGO_SETTINGS_MODULE=config.settings`

### Variables needed by Celery Beat
- `CELERY_BROKER_URL=redis://localhost:6379/1`
- `CELERY_BEAT_SCHEDULER=django_celery_beat.schedulers:DatabaseScheduler`
- `DJANGO_SETTINGS_MODULE=config.settings`

### Variables needed by nginx
- `SERVER_NAME=the-bot.ru` (in nginx config, not .env)
- `UPSTREAM_HOST=127.0.0.1` (in nginx config)
- `UPSTREAM_PORT=8000` (in nginx config)

---

## Verification Commands - Full Health Check

```bash
#!/bin/bash
# Run this after deployment to verify everything is working

echo "=== PORT VERIFICATION ==="
echo "Daphne (8000):"
ss -tlnp | grep 8000 || echo "NOT LISTENING"

echo "nginx (80, 443):"
ss -tlnp | grep -E ':80|:443' || echo "NOT LISTENING"

echo ""
echo "=== SERVICE STATUS ==="
systemctl status thebot-daphne.service --no-pager | head -5
systemctl status thebot-celery-worker.service --no-pager | head -5
systemctl status thebot-celery-beat.service --no-pager | head -5
systemctl status nginx --no-pager | head -5

echo ""
echo "=== REDIS TEST ==="
redis-cli PING
redis-cli -n 0 PING
redis-cli -n 1 PING

echo ""
echo "=== POSTGRESQL TEST ==="
PGPASSWORD=$DB_PASS psql -U $DB_USER -h localhost -d $DB_NAME -c "SELECT 1;" || echo "CONNECTION FAILED"

echo ""
echo "=== API TESTS ==="
curl -s http://localhost:8000/api/health/ | python -m json.tool || echo "HEALTH ENDPOINT FAILED"

echo ""
echo "=== CERTIFICATE TEST ==="
openssl x509 -in /etc/letsencrypt/live/the-bot.ru/cert.pem -noout -dates

echo ""
echo "=== NGINX TEST ==="
curl -s https://the-bot.ru/api/health/ | head -20
```

---

## References & Documentation

- **Daphne**: https://github.com/django/daphne
- **Celery**: https://docs.celeryproject.org/
- **Django**: https://docs.djangoproject.com/
- **PostgreSQL**: https://www.postgresql.org/docs/
- **Redis**: https://redis.io/docs/
- **nginx**: https://nginx.org/en/docs/
- **Let's Encrypt**: https://letsencrypt.org/
- **systemd**: https://systemd.io/

---

## Deployment Run Checklist

Before running production deployment:

- [ ] All code committed and pushed
- [ ] `.env` file updated with correct values
- [ ] Database backups enabled
- [ ] SSH key access verified
- [ ] Sudo password available
- [ ] Backup directory has space (10GB+)
- [ ] All services stopped gracefully
- [ ] No lingering processes on ports

During deployment:

- [ ] Monitor log output for errors
- [ ] Verify each phase completes successfully
- [ ] Check no automatic rollback triggered

After deployment:

- [ ] All 10 deployment phases completed
- [ ] Version recording shows new commit hash
- [ ] All services running and stable
- [ ] API endpoints responding
- [ ] SSL certificate valid
- [ ] No error messages in systemd logs
- [ ] Database accepting queries
- [ ] Redis connections established
- [ ] Celery tasks being processed
