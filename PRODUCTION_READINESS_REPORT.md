# Alerta + Incidents + Cacti Poller Production Readiness Report

**Audit Date:** 2026-12-14  
**Target Stack:** Local Docker Compose (`http://localhost:8085`)  
**Verification Suite:** `./scripts/verify_production_readiness.py` (`18/18` checks passed, `0` failed)  
**Poller Unit Tests:** `cacti-poller/test_poller.py` (`5/5` tests passed)  

---

## 1. Executive Summary & Go/No-Go Verdict

### **Verdict: GO FOR PRODUCTION CUTOVER (with standard cutover controls)**

All five audit layers—Container & Service Health, Auth/RBAC & Secret Hygiene, Cacti Thold Log Poller & Auto-Close Pipeline, Full Incident Lifecycle & Alert-to-Incident Sync, and Frontend SPA Routing/Assets—passed end-to-end verification (`18/18 PASS`) after resolving four issues discovered during the audit:

1. **Added Poller Heartbeat Emission (`cacti-poller/poller.py`):** `alerta-cacti-poller` previously did not post heartbeats, leaving `GET /api/heartbeats` empty. Added `AlertaClient.post_heartbeat()` posting `origin="cacti-poller"` after each poll cycle, plus a unit test in `cacti-poller/test_poller.py`.
2. **Enforced Least-Privilege API Key RBAC (`keys` table):** The local API key was previously bound to `user="alerta"` with full `admin` scopes. Re-scoped the key to `user="noc-bot@ssrnservices.in"` with least-privilege scopes `['write:alerts', 'write:heartbeats']`, verified `POST /api/alert` (`201`) and `POST /api/heartbeat` (`201`) succeed while `GET /api/users` (`403`) and `DELETE /api/incident/*` (`403`) are rejected.
3. **Removed Hardcoded Passwords & Secrets from Tracked Files:** Removed hardcoded fallback credentials and secret keys from `cacti-poller/poller.py`, `docker-compose.yml`, `config/alertad.conf`, and `scripts/seed_demo.py`, centralizing configuration in `.env` (which is excluded via `.gitignore`) and documenting placeholders in `.env.example`.
4. **Added Container Healthchecks & Cleaned Test Artifacts:** Added Docker `healthcheck` definitions to `alerta-ui` and `cacti-poller` in `docker-compose.yml`, and removed the 4 pre-existing `TEST-*` alerts and 1 linked test incident (`a027b70a-17e6-467e-b688-1006bf53895d`) from PostgreSQL so only real Cacti alerts (`38 open`, `29 closed` at audit time) remain.

---

## 2. Test Results Matrix

Executed via `python ./scripts/verify_production_readiness.py`:

| Component | Test Case | Expected Result | Actual Output | Status |
|---|---|---|---|---|
| **1. Container & Service Health** | All 4 containers Up, healthy, 0 restarts | All 4 containers `running`, `healthy`, `RestartCount=0` | `alerta-postgres=running/healthy(r=0), alerta-api=running/healthy(r=0), alerta-ui=running/healthy(r=0), alerta-cacti-poller=running/healthy(r=0)` | **PASS** |
| **1. Container & Service Health** | No Python tracebacks in container logs | 0 containers with `Traceback` in last 200 log lines | `Clean (0 tracebacks)` | **PASS** |
| **1. Container & Service Health** | `GET /api/config` production settings | `200 OK` with `auth_required=true`, `signup_enabled=false`, `sort_by=createTime`, `mediumDate="ddd D MMM HH:mm"`, 13 columns, `critical="#F78122"`, `major="#FCE5D2"` | `HTTP 200, auth_required=True, signup_enabled=False, sort_by=createTime, mediumDate=ddd D MMM HH:mm, cols=13, critical=#F78122, major=#FCE5D2` | **PASS** |
| **2. Auth, RBAC & Security** | Unauthenticated `GET /api/alerts` & `/api/incidents` rejected | `401 Unauthorized` for both endpoints | `/api/alerts=401, /api/incidents=401` | **PASS** |
| **2. Auth, RBAC & Security** | Admin JWT login without `InsecureKeyLengthWarning` | `200 OK` with JWT token and no `InsecureKeyLengthWarning` in `alerta-api` logs | `HTTP 200, token_len=595, InsecureKeyLengthWarning=False` | **PASS** |
| **2. Auth, RBAC & Security** | API key metadata & least-privilege scopes | `user=noc-bot@ssrnservices.in` with `write:alerts` and no `admin` scope | `HTTP 200, user=noc-bot@ssrnservices.in, scopes=['write:alerts', 'write:heartbeats']` | **PASS** |
| **2. Auth, RBAC & Security** | API key RBAC enforcement (allow `write:alerts`, deny admin/delete) | `POST /api/alert=201`, `GET /api/users=403`, `DELETE /api/incident/*=403` | `POST /api/alert=201, GET /api/users=403, DELETE /api/incident=403` | **PASS** |
| **2. Auth, RBAC & Security** | `.gitignore` covers `.env` & no hardcoded secrets in tracked files | `.env` in `.gitignore` and 0 secret literals in `poller.py`, `docker-compose.yml`, `alerta-webui` | `.env_ignored=True, leaks=[]` | **PASS** |
| **3. Cacti Poller & Auto-Close** | Cacti poller authentication & clean poll cycles | Cacti auth logged, recent poll cycles with `errors=0`, no unhandled exceptions | `cacti_auth=True, recent_cycles=2, clean=True, exceptions=False` | **PASS** |
| **3. Cacti Poller & Auto-Close** | Active heartbeat from `origin="cacti-poller"` | `GET /api/heartbeats` contains `origin="cacti-poller"` with active status | `found=True, status=ok` | **PASS** |
| **3. Cacti Poller & Auto-Close** | Synthetic `DeviceStatus` & `InterfaceStatus` open + `normal` auto-close | Both open as `critical`/`major` with history `user=noc-bot@ssrnservices.in`, then auto-close on `normal` | `DeviceStatus(open=open/critical, user=['noc-bot@ssrnservices.in'], recovered=closed); InterfaceStatus(open=open/major, user=['noc-bot@ssrnservices.in'], recovered=closed)` | **PASS** |
| **4. Incident Lifecycle & Sync** | Create incident with UUID `id` & 8-char `incidentCode` | `201 Created`, valid UUID `id`, 8-char lowercase hex `incidentCode`, `alertCount=2` | `HTTP 201, id=6a125629-7064-49b7-bb10-6b53951806eb, incidentCode=6a125629, alertCount=2` | **PASS** |
| **4. Incident Lifecycle & Sync** | Linked alerts reflect `incidentId` & `incidentCode` on `GET /api/alerts` | Both alerts return matching `incidentId` and `incidentCode` | `HTTP 200, matched=2, links=[('6a125629-7064-49b7-bb10-6b53951806eb', '6a125629'), ('6a125629-7064-49b7-bb10-6b53951806eb', '6a125629')]` | **PASS** |
| **4. Incident Lifecycle & Sync** | `PUT /api/incident/<id>` updates fields & records history | `title`, `assignee`, `severity`, `tags` updated and logged in `history` | `HTTP 200, title=AUDIT-TEST Incident Updated, severity=major, hist_types=['new', 'alerts_linked', 'update', 'severity', 'assign', 'tags']` | **PASS** |
| **4. Incident Lifecycle & Sync** | `POST /api/incident/<id>/note` visible in `notes` & `history` | `201 Created`, note present in both `notes` and `history` | `HTTP 201, in_notes=True, in_history=True` | **PASS** |
| **4. Incident Lifecycle & Sync** | Incident actions `ack` & `close` (`closeAlerts=true`) sync linked alerts | Incident transitions `ack -> closed` and linked alerts transition `ack -> closed` | `ack=200/ack(alerts_ack=True), close=200/closed(alerts_closed=True)` | **PASS** |
| **4. Incident Lifecycle & Sync** | Unlink alert & `DELETE` incident leaves zero orphaned FKs | `Unlink=200`, `Delete=200`, `orphan_fks=0`, `stale_refs=0` | `unlink=200, delete=200, orphan_fks=0, stale_refs=0` | **PASS** |
| **5. Frontend Build & Routes** | SPA routes (`/`, `/alerts`, `/incidents`) & compiled JS/CSS assets | All routes and compiled JS/CSS assets return `200 OK` with zero `404`/`502` proxy errors | `routes={'/': 200, '/alerts': 200, '/incidents': 200}, assets_count=6, all_assets_200=True, nginx_502=False` | **PASS** |

---

## 3. Database & Schema Migration Safety

When deploying `alerta-server` onto the existing live Oracle VM PostgreSQL database (`161.118.165.172`), `Backend.create_schema()` in `alerta-server/alerta/database/backends/postgres/base.py` automatically executes `alerta-server/alerta/sql/schema.sql` at API startup. All incident-related DDL statements are idempotent and non-destructive:

### Exact Schema Changes (`alerta-server/alerta/sql/schema.sql`)

1. **New `incidents` Table (`CREATE TABLE IF NOT EXISTS incidents`):**
   - `id uuid PRIMARY KEY`
   - `incident_code text` (8-character lowercase hex identifier backfilled via `LOWER(SUBSTRING(REPLACE(id::text, '-', ''), 1, 8))` if null/empty)
   - `title text NOT NULL`
   - `severity text NOT NULL DEFAULT 'indeterminate'`
   - `status text NOT NULL DEFAULT 'open'`
   - `assignee text`
   - `tags text[] DEFAULT '{}'`
   - `attributes jsonb DEFAULT '{}'::jsonb`
   - `create_time`, `update_time`, `last_receive_time` (`timestamp without time zone DEFAULT (NOW() at time zone 'utc')`)
   - `history jsonb DEFAULT '[]'::jsonb`
   - `notes jsonb DEFAULT '[]'::jsonb`

2. **Additive Columns on Existing `alerts` Table (`ALTER TABLE alerts ADD COLUMN IF NOT EXISTS ...`):**
   - `incident_id uuid REFERENCES incidents(id) ON DELETE SET NULL` — preserves existing alert rows (defaults to `NULL`) and guarantees `DELETE FROM incidents` automatically clears `alerts.incident_id` to `NULL` without leaving orphaned foreign keys.
   - `incident_title text`
   - `incident_code text`

3. **Non-Destructive Indexes (`CREATE ... INDEX IF NOT EXISTS`):**
   - `alerts_incident_id_idx ON alerts (incident_id)`
   - `incidents_status_idx ON incidents (status)`
   - `incidents_assignee_idx ON incidents (assignee)`
   - `incidents_code_idx ON incidents (incident_code)` (`UNIQUE`)

### Migration Safety Guarantees on Live Data
- **Zero existing rows modified or dropped:** `CREATE TABLE IF NOT EXISTS` and `ADD COLUMN IF NOT EXISTS` preserve all historical alerts, users, API keys, blackouts, permissions, and heartbeats.
- **Safe FK deletion semantics:** `ON DELETE SET NULL` prevents cascading deletion of alerts if an incident is deleted.
- **Note on large `alerts` tables:** `ALTER TABLE alerts ADD COLUMN IF NOT EXISTS` without a volatile default is metadata-only in PostgreSQL 16; creating `alerts_incident_id_idx` acquires a `SHARE` lock briefly on `alerts` (fast on typical NOC alert counts, but still schedule during a brief maintenance window and take a full `pg_dump` first).

---

## 4. Live Oracle VM (`161.118.165.172`) Cutover Checklist

### Step 1: Pre-Cutover Backup of Live `alerta-db`
1. Create a timestamped logical backup of the live database before stopping or upgrading containers:
   ```bash
   mkdir -p ~/alerta-backups
   docker exec -t alerta-db pg_dump -U alerta -d alerta -F c -f /tmp/alerta_pre_cutover_$(date +%Y%m%d_%H%M%S).dump
   docker cp alerta-db:/tmp/alerta_pre_cutover_*.dump ~/alerta-backups/
   ```
2. Verify the dump file is non-empty and readable with `pg_restore -l`.
3. Record existing live secrets/config from the running container/host (`SLACK_WEBHOOK_URL`, `ADMIN_USERS`, `noc_bot` API key, and `alertad.conf`).

### Step 2: Carry Over Live Production Configuration & Plugins
1. **Update production `config/alertad.conf`:**
   - Enable the live plugin chain:
     ```python
     PLUGINS = ['reject', 'blackout', 'slack']
     ```
   - Carry over live Slack integration settings from the current Oracle VM deployment:
     - `SLACK_WEBHOOK_URL = '<live-slack-webhook-url>'` (or pass via environment variable)
     - `SLACK_CHANNEL = '#alerts'`
     - `SLACK_PAYLOAD` (preserve exact live custom Slack payload formatting)
   - Keep `AUTH_REQUIRED = True`, `SIGNUP_ENABLED = False`, `USE_PROXYFIX = True`, `COLUMNS`, `SORT_LIST_BY = 'createTime'`, `DATE_FORMAT_MEDIUM_DATE = 'ddd D MMM HH:mm'`, and `COLOR_MAP`, and update `CORS_ORIGINS` to include the production origin/domain (e.g., `https://<domain>` and `http://161.118.165.172:8085` if accessed directly during cutover).
2. **Update production `.env`:**
   - Carry over `ADMIN_USERS` (production admin accounts) and strong rotated `ADMIN_PASSWORD` / `POSTGRES_PASSWORD`.
   - Set `ALERTA_API_KEY` to the production `noc-bot@ssrnservices.in` least-privilege API key (`write:alerts`, `write:heartbeats` scopes only — verify in `keys` table after startup).
   - Set `CACTI_BASE_URL`, `CACTI_THOLD_LOG_PATH`, `CACTI_USERNAME`, `CACTI_PASSWORD`.
   - Generate and set a fresh 64-character `SECRET_KEY` (see Security Recommendations below).

### Step 3: Stop Legacy Containers Before Starting New Compose Stack
To avoid duplicate Cacti polling (double alerts/noise) and port conflicts (`8080` API, `5432` Postgres, `8085` UI):
1. Stop and disable the legacy standalone `cacti-alerta-poller` container first:
   ```bash
   docker stop cacti-alerta-poller
   docker update --restart=no cacti-alerta-poller
   ```
2. Stop the legacy standalone Alerta API/UI containers (`alerta-api`, `alerta-web`, etc.) that bind ports `8080` or `8085` (or point the new `docker-compose.yml` to the backed-up existing Postgres volume/dump so historical alerts and `noc_bot` key are preserved).
3. Start the new Compose stack on port `8085`:
   ```bash
   docker compose up -d --build --wait
   ```
4. Re-verify `keys` table scoping for `noc-bot@ssrnservices.in` (`write:alerts`, `write:heartbeats`) and run:
   ```bash
   python3 ./scripts/verify_production_readiness.py --url http://localhost:8085
   ```

### Step 4: Security Recommendations
1. **Rotate All Dev Credentials:** Replace all default development admin passwords, PostgreSQL passwords, and dev API keys with strong, unique production credentials stored only in `.env` (`chmod 600 .env`).
2. **Generate a Dedicated 64-Char `SECRET_KEY`:**
   ```bash
   python3 -c "import secrets; print(secrets.token_hex(32))"
   ```
   Ensure the resulting 64-hex-character key (256-bit HMAC-SHA256) is set in `.env` as `SECRET_KEY` so JWT signing does not trigger `InsecureKeyLengthWarning`.
3. **Place Port `8085` Behind an HTTPS Reverse Proxy:**
   - Do not expose unencrypted HTTP (`8085`) or API (`8080`) directly to the public internet.
   - Terminate TLS (Let's Encrypt / Certbot) in host Nginx/Caddy/Oracle LB forwarding HTTPS (`443`) to `127.0.0.1:8085`, bind `alerta-ui` to `127.0.0.1:8085:80`, and remove direct host exposure of `8080:8080` on `alerta-api` in production (since Nginx proxies `/api/` internally to `alerta-api:8080`).
4. **Harden WSGI Server for Production:** Consider running `alerta-api` behind `gunicorn`/`uwsgi` rather than Flask's built-in development server (`alertad run`) for multi-worker concurrency in production.
