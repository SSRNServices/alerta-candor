<p align="center">
  <img src="alerta-webui/src/assets/logo.png" alt="Alerta Candor Logo" width="110" />
</p>

<h1 align="center">Alerta Candor</h1>

<p align="center">
  <strong>Unified NOC Monitoring, First-Class Incident Management &amp; Real-Time Cacti Thold Integration Platform</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Alerta%20Server-9.1.0-orange?style=for-the-badge&logo=python&logoColor=white" alt="Alerta Server 9.1.0" />
  <img src="https://img.shields.io/badge/Alerta%20WebUI-8.7.1-4FC08D?style=for-the-badge&logo=vue.js&logoColor=white" alt="Alerta WebUI 8.7.1" />
  <img src="https://img.shields.io/badge/PostgreSQL-16%20Alpine-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL 16" />
  <img src="https://img.shields.io/badge/Docker%20Compose-Production%20Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker Compose" />
  <img src="https://img.shields.io/badge/Verification-18%2F18%20PASS-2EA043?style=for-the-badge" alt="18/18 Verified" />
</p>

---

**Alerta Candor** is a production-hardened, Dockerized observability and incident-response stack built on **Alerta 9.1.0** and **Alerta WebUI 8.7.1**. It extends core Alerta with **first-class PostgreSQL-backed Incident Management** (UUID + 8-character incident codes, alert-to-incident lifecycle synchronization, notes, and full audit history), **database-backed Plugin Management** with live runtime Slack configuration and test notifications, a **real-time Cacti Thold Log Poller** with automatic restoral closing and active heartbeats, and **least-privilege RBAC** behind an Nginx reverse proxy.

---

## Table of Contents

- [Architecture & Data Flow](#architecture--data-flow)
- [Key Capabilities](#key-capabilities)
- [Technology Stack](#technology-stack)
- [Repository Structure](#repository-structure)
- [Quick Start](#quick-start)
- [Configuration & Security](#configuration--security)
- [Incident Management API Reference](#incident-management-api-reference)
- [Plugin Management API Reference](#plugin-management-api-reference)
- [Verification & Production Readiness](#verification--production-readiness)
- [Production Cutover Notes](#production-cutover-notes)

---

## Architecture & Data Flow

```mermaid
flowchart LR
    Cacti["Cacti Web UI<br/>(Thold > Log)"] -->|CSRF Auth + HTML Scrape| Poller["alerta-cacti-poller<br/>(Python 3.11)"]
    Poller -->|"POST /api/alert<br/>(Key: write:alerts)"| API["alerta-api<br/>(Flask 3.1 / Python 3.11)"]
    Poller -->|"POST /api/heartbeat<br/>(origin: cacti-poller)"| API
    Operator["NOC Operator<br/>Browser (:8085)"] -->|HTTP / SPA| Nginx["alerta-ui<br/>(Nginx Alpine)"]
    Nginx -->|Static Vue Bundle| Operator
    Nginx -->|"/api/* Reverse Proxy"| API
    API <-->|psycopg2 + JSONB/UUID| PG[("alerta-postgres<br/>(PostgreSQL 16)")]
    API -.->|"Runtime Override<br/>(plugin_configs + 3s TTL)"| Plugins["reject / blackout / slack"]
```

### How It Works
1. **`alerta-cacti-poller`** authenticates to Cacti (`index.php` with `__csrf_magic` CSRF token extraction), scrapes the Thold log page, converts IST timestamps to UTC, replays events chronologically (oldest to newest), classifies `DeviceStatus` (`critical`), `InterfaceStatus` (`major`), and `ThresholdBreach` (`warning`), deduplicates via SHA-256 fingerprints persisted in `/data/seen_ids.json`, and emits heartbeats to `/api/heartbeat`.
2. **`alerta-api`** processes alerts through Alerta's state machine (auto-closing open alerts when matching `normal` / `Restoral` events arrive), exposes `/api/incident*` and `/api/admin/plugins*` endpoints, keeps `alerts` and `incidents` synchronized in PostgreSQL, and enforces database-backed runtime settings for `alerta-slack`.
3. **`alerta-ui`** serves the compiled Vue 2 + Vuetify SPA on port `8085` and proxies `/api/` to `alerta-api:8080`.
4. **`alerta-postgres`** stores alerts, incidents, `plugin_configs`, users, least-privilege API keys, blackouts, and heartbeats with idempotent schema initialization (`alerta-server/alerta/sql/schema.sql`).

---

## Key Capabilities

### 1. First-Class Incident Management
- **PostgreSQL `incidents` Table & FK Sync:** Incidents are persisted with a UUID `id`, unique 8-character lowercase hex `incidentCode`, `title`, `severity`, `status` (`open`, `ack`, `shelved`, `closed`), `assignee`, `tags`, `attributes`, `notes` (JSONB), and `history` (JSONB). Linked alerts carry `incident_id` (`REFERENCES incidents(id) ON DELETE SET NULL`), `incident_title`, and `incident_code`.
- **Bi-Directional Lifecycle Synchronization:**
  - Actions on an incident (`ack`, `unack`, `shelve`, `unshelve`, `close` with `closeAlerts: true`) automatically transition linked alerts.
  - Updates or closure of linked alerts update `last_receive_time`, `allAlertsClosed`, and auto-close the parent incident when all linked alerts close.
- **Dedicated Incident UI Views:** Includes [Incidents.vue](alerta-webui/src/views/Incidents.vue), [IncidentDetail.vue](alerta-webui/src/views/IncidentDetail.vue), [IncidentAssignDialog.vue](alerta-webui/src/components/IncidentAssignDialog.vue), and [IncidentIcon.vue](alerta-webui/src/components/lib/IncidentIcon.vue), integrated directly into the 13-column Alerts view.

### 2. Real-Time Cacti Thold Log Poller
- **Zero-Agent Integration:** Works directly against Cacti's Web UI (`thold_graph.php?tab=log`) without modifying the Cacti server.
- **Intelligent Event Classification:**
  - `DeviceStatus` (`critical`): `device-down`, `host-down`, `olt down`, `device status`, `unreachable`, `ping`, `icmp`
  - `InterfaceStatus` (`major`): `port-down`, `interface - status`, `int_status`, `gigabitethernet`, `10ge`, `xgigabitethernet`, `ethernet` (extracts `<host>:<interface>` as `resource`)
  - `ThresholdBreach` (`warning`): all other threshold breaches
- **Auto-Close on Recovery:** `Restoral` / `Normal` log entries map to `severity: "normal"`, triggering Alerta's state machine to transition open alerts to `closed`.
- **Poller Health Visibility:** Posts `origin="cacti-poller"` heartbeats to Alerta and maintains `/tmp/poller_healthy` for Docker healthchecks.

### 3. Security & NOC UX Hardening
- **Least-Privilege API Key:** Dedicated service identity (`noc-bot@ssrnservices.in`) scoped strictly to `write:alerts` and `write:heartbeats` (denied `GET /api/users` and `DELETE /api/incident/*` with `403 Forbidden`).
- **Locked-Down Authentication:** `AUTH_REQUIRED = True`, `SIGNUP_ENABLED = False`, 256-bit `SECRET_KEY` JWT signing (zero `InsecureKeyLengthWarning`), and no hardcoded credentials or keys in tracked source files.
- **NOC-Tuned UI Configuration ([config/alertad.conf](config/alertad.conf)):**
  - Sorted by `createTime`, formatted with `ddd D MMM HH:mm`
  - Custom severity palette (`critical: #F78122`, `major: #FCE5D2`, `minor: #FEF9C3`, `warning: #F9C295`, `normal/cleared: #DCFCE7`)
  - 13 operational columns (`incident`, `severity`, `status`, `createTime`, `timeout`, `duplicateCount`, `customer`, `environment`, `service`, `resource`, `event`, `value`, `text`)

### 4. Live Plugin Management & Slack Integration
- **PostgreSQL `plugin_configs` Table:** Created idempotently at startup (`db.create_schema()`) with `name`, `display_name`, `description`, `enabled`, `config` (JSONB), `updated_at`, and `updated_by`. Seeds a default `'slack'` row (`ON CONFLICT (name) DO NOTHING`) from `SLACK_WEBHOOK_URL` and `SLACK_CHANNEL` (defaulting to `#alerts`, enabled when a webhook URL is present).
- **Dynamic Runtime Override (`DynamicSlackPluginWrapper`):** Wraps `alerta-slack`'s `post_receive()` and `status_change()` hooks via a thread-safe 3-second TTL cache (`PluginConfigCache`, invalidated immediately on `PUT /api/admin/plugins/slack`). Skipping when disabled or blank, and dynamically overriding `SLACK_WEBHOOK_URL` and `SLACK_CHANNEL` per request without restarting `alerta-api`.
- **Admin Plugins Console (`/plugins`):** Dedicated left-sidebar **Plugins** menu item (visible to `admin` scope) leading to [Plugins.vue](alerta-webui/src/views/Plugins.vue) with a modular plugin card grid, instant Enable/Disable switch, Slack channel (`#channel` or `C...` ID) and eye-toggled Incoming Webhook URL fields, audit timestamp/user metadata, **SEND TEST** verification, and **SAVE CONFIGURATION**.

---

## Technology Stack

| Layer | Technology & Version | Role |
|---|---|---|
| **Backend API** | Python `3.11` (`python:3.11-slim-bookworm`), Alerta Server `9.1.0`, Flask `3.1.3`, Werkzeug `3.1.7`, Flask-Cors `6.0.2`, Flask-Compress `1.23`, PyJWT `2.12.1`, bcrypt `5.0.0`, cryptography `46.0.6` | REST API, Alert State Machine, Incident Engine, RBAC & Plugins (`alerta-slack`) |
| **Database** | PostgreSQL `16` (`postgres:16-alpine`), `psycopg2 2.9.11` | Persistent storage for alerts, incidents, history composite types, JSONB notes/attributes, keys & heartbeats |
| **Frontend WebUI** | Alerta WebUI `8.7.1`, Vue `2.7.16`, Vuetify `1.5.24`, TypeScript `4.9.5`, Vuex `3.6.2`, Vue Router `3.6.5`, Axios `1.14.0`, Moment `2.30.1` | NOC Alerts Console, Incident Management Views, Heartbeats & Admin UI |
| **Reverse Proxy** | Nginx (`nginx:stable-alpine`) | Static SPA delivery (`/`, `/alerts`, `/incidents`), gzip compression & `/api/` proxy to `alerta-api:8080` |
| **Cacti Poller** | Python `3.11` (`python:3.11-slim-bookworm`), `requests 2.32.5`, `beautifulsoup4 4.12.3`, `python-dateutil 2.9.0.post0` | Cacti Thold HTML scraper, classifier, deduplicator & heartbeat emitter |
| **Orchestration** | Docker & Docker Compose v2 | 4-container stack with healthchecks, persistent volumes (`pgdata`, `pollerdata`), and isolated bridge network |

---

## Repository Structure

```text
.
├── alerta-server/                  # Customized Alerta 9.1.0 API server
│   ├── alerta/
│   │   ├── app.py                  # Flask app + ApiPrefixMiddleware (/api prefix support)
│   │   ├── models/
│   │   │   ├── incident.py         # Incident model, lifecycle actions, notes & alert sync
│   │   │   └── plugin_config.py    # PluginConfigCache (3s TTL), validators & serializers
│   │   ├── utils/plugin.py         # Plugin loader + DynamicSlackPluginWrapper runtime override
│   │   ├── views/
│   │   │   ├── incidents.py        # /incident, /incidents, /alerts/incident endpoints
│   │   │   └── plugins.py          # /admin/plugins* endpoints (admin-only)
│   │   ├── database/backends/postgres/
│   │   │   ├── base.py             # Postgres queries, plugin_configs seed & incident sync
│   │   │   └── utils.py            # Incident query parser & filter builders
│   │   └── sql/schema.sql          # Idempotent DDL for alerts, incidents, plugin_configs & indexes
│   ├── docker-entrypoint.sh        # Admin user bootstrap from env vars
│   └── Dockerfile
├── alerta-webui/                   # Customized Alerta WebUI 8.7.1 (Vue 2 + TypeScript)
│   ├── src/
│   │   ├── views/Incidents.vue     # Incident list, filtering & bulk actions
│   │   ├── views/IncidentDetail.vue# Incident timeline, notes, linked alerts & actions
│   │   ├── views/Plugins.vue       # Admin Plugins configuration UI (Slack toggle, form & test)
│   │   ├── components/
│   │   │   ├── IncidentAssignDialog.vue
│   │   │   ├── lib/IncidentIcon.vue
│   │   │   └── AlertList.vue       # Incident column & alert-to-incident assignment
│   │   ├── services/api/
│   │   │   ├── incident.service.ts
│   │   │   └── plugin.service.ts   # Admin plugin API client
│   │   ├── store/modules/incidents.store.ts
│   │   └── router.ts               # /alerts, /incidents, /incidents/:id, /plugins routes
│   ├── nginx.conf                  # SPA fallback & /api/ reverse proxy
│   └── Dockerfile                  # Multi-stage Node 18 build -> Nginx Alpine
├── cacti-poller/                   # Cacti Thold Log Poller service
│   ├── poller.py                   # Cacti CSRF auth, parser, classifier, Alerta client & heartbeat
│   ├── test_poller.py              # Unit tests for parsing, classification & heartbeats
│   ├── requirements.txt
│   └── Dockerfile
├── config/
│   └── alertad.conf                # Alerta server config (plugins, columns, colors, CORS)
├── scripts/
│   ├── verify_production_readiness.py  # Automated 18-check E2E audit suite
│   ├── seed_demo.py                # Demo NOC alert & incident seeder
│   └── seed_color_test.py          # Severity color-coding verification seeder
├── docker-compose.yml              # 4-service stack definition with healthchecks
├── .env.example                    # Safe environment variable template
├── .gitignore                      # Excludes .env, caches, node_modules, dist, logs
├── PRODUCTION_READINESS_REPORT.md  # Full audit verdict, test matrix & cutover checklist
└── README.md
```

---

## Quick Start

### Prerequisites
- Docker Engine & Docker Compose v2
- Python 3.10+ (for running verification or seed scripts locally)

### 1. Configure Environment
```bash
cp .env.example .env
```
Edit `.env` with your environment values:
- Generate a 64-character hex `SECRET_KEY`:
  ```bash
  python3 -c "import secrets; print(secrets.token_hex(32))"
  ```
- Set `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `ADMIN_USERS`, `ADMIN_PASSWORD`
- Set `CACTI_BASE_URL`, `CACTI_THOLD_LOG_PATH`, `CACTI_USERNAME`, `CACTI_PASSWORD`
- Set `ALERTA_API_KEY` (and `ALERTA_ADMIN_USER` / `ALERTA_ADMIN_PASSWORD` if using JWT fallback)
- Optionally set `SLACK_WEBHOOK_URL`, `SLACK_CHANNEL` (default `#alerts`), and `DASHBOARD_URL` (used to seed `plugin_configs` on initial startup and render Slack footer links)

### 2. Build & Start the Stack
```bash
docker compose up -d --build --wait
```

Verify all 4 containers are `healthy`:
```bash
docker compose ps
```

### 3. Access the Platform
- **Web UI:** [http://localhost:8085](http://localhost:8085)
- **Incidents Console:** [http://localhost:8085/incidents](http://localhost:8085/incidents)
- **Plugins Console (Admin):** [http://localhost:8085/plugins](http://localhost:8085/plugins)
- **API Config Endpoint:** [http://localhost:8085/api/config](http://localhost:8085/api/config)

### 4. Provision the Least-Privilege Poller API Key
Create an API key via the Alerta UI (`/keys`) or CLI/SQL for `noc-bot@ssrnservices.in` with scopes restricted strictly to `write:alerts` and `write:heartbeats`, then store it as `ALERTA_API_KEY` in `.env` and restart `cacti-poller`:
```bash
docker compose up -d cacti-poller
```

---

## Configuration & Security

| File | Purpose | Security Control |
|---|---|---|
| `.env` | Runtime secrets (DB, Admin, Cacti, API Key, 64-char `SECRET_KEY`) | Excluded from Git via `.gitignore`; never committed |
| `.env.example` | Safe template with placeholders | Tracked in Git with zero real secrets |
| `config/alertad.conf` | Alerta UI columns, colors, plugins, CORS, auth flags | `AUTH_REQUIRED = True`, `SIGNUP_ENABLED = False`, no hardcoded `SECRET_KEY` |
| `docker-compose.yml` | Container topology, healthchecks, env substitution | Uses `${VAR}` references from `.env`; zero hardcoded passwords |

---

## Incident Management API Reference

All endpoints are served under `/api` (via Nginx on `:8085/api/*` or directly on `:8080/*`) and enforce Bearer JWT or API Key scopes (`read:incidents`, `write:incidents`, `delete:incidents`):

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/incidents` | List incidents with pagination, filtering, `statusCounts`, and `severityCounts` |
| `POST` | `/api/incident` | Create an incident (auto-generates UUID `id` + 8-char `incidentCode`) and optionally link `alertIds` & initial `note` |
| `GET` | `/api/incident/<id>` | Fetch incident details, `history`, `notes`, and all linked `alerts` |
| `PUT` | `/api/incident/<id>` | Update `title`, `severity`, `status`, `assignee`, `tags`, or `attributes` with audit history |
| `POST` | `/api/incident/<id>/action` | Perform `open`, `ack`, `unack`, `shelve`, `unshelve`, or `close` (supports `closeAlerts` & `syncAlerts`) |
| `POST` | `/api/incident/<id>/alerts` | Link additional `alertIds` to an incident |
| `DELETE` | `/api/incident/<id>/alerts/<alert_id>` | Unlink a single alert from an incident |
| `POST` | `/api/incident/<id>/alerts/remove` | Bulk unlink `alertIds` from an incident |
| `POST` | `/api/incident/<id>/note` | Append an operator note (recorded in both `notes` and `history`) |
| `DELETE` | `/api/incident/<id>/note/<note_id>` | Remove a note and record dismissal in `history` |
| `DELETE` | `/api/incident/<id>` | Delete an incident (`alerts.incident_id` safely resets to `NULL` via `ON DELETE SET NULL`) |
| `PUT` | `/api/alerts/incident` | Bulk-assign `alertIds` to an existing `incidentId` or create a new incident on the fly |

---

## Plugin Management API Reference

All endpoints require an authenticated `admin` token/key (`Scope.admin`; unauthenticated callers receive `401`, non-admins receive `403`):

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/admin/plugins` | List configured plugins (`name`, `displayName`, `description`, `enabled`, `config` with `channel`, `webhookUrlMasked`, `hasWebhookUrl`, `updatedAt`, `updatedBy`). Pass `?reveal=true` to include `webhook_url`. |
| `GET` | `/api/admin/plugins/<plugin_name>` | Retrieve a single plugin configuration (supports `?reveal=true`). |
| `PUT` | `/api/admin/plugins/<plugin_name>` | Update `enabled` and/or `config` (`channel`, `webhook_url`). Validates Slack channels (`#name` or `C...`/`G...`/`D...`, rejecting web URLs) and `https://hooks.slack.com/` URLs, records `updated_by`, and invalidates the runtime cache. |
| `POST` | `/api/admin/plugins/slack/test` | Send `"Alerta test notification — Slack plugin configuration verified."` to the saved or request-supplied `webhook_url` and `channel`; returns `200` on Slack OK or `400`/`502` with Slack's response. |

---

## Verification & Production Readiness

### Run Poller Unit Tests
```bash
docker exec alerta-cacti-poller python -m unittest -v test_poller.py
```

### Run Full End-to-End Audit Suite
```bash
python ./scripts/verify_production_readiness.py --url http://localhost:8085
```
This script verifies:
1. Container health, zero restarts, zero Python tracebacks, and `/api/config` integrity.
2. Unauthenticated `401` enforcement, JWT login without `InsecureKeyLengthWarning`, least-privilege `noc-bot@ssrnservices.in` API key RBAC (`201` on `POST /api/alert`, `403` on admin/delete endpoints), and `.gitignore` / zero-secret-leak checks.
3. Cacti poller auth, active `origin="cacti-poller"` heartbeat, and `DeviceStatus` / `InterfaceStatus` open-to-closed recovery pipeline.
4. Full Incident CRUD, note creation, `ack`/`close` alert synchronization, unlinking, deletion, and zero orphaned PostgreSQL foreign keys.
5. Frontend SPA routes (`/`, `/alerts`, `/incidents`) and compiled JS/CSS asset delivery via Nginx.

See [PRODUCTION_READINESS_REPORT.md](PRODUCTION_READINESS_REPORT.md) for the complete test matrix, schema migration analysis, and Oracle VM cutover checklist.

---

## Production Cutover Notes

Before deploying to a live host:
1. **Back up the live database** with `pg_dump` before starting the upgraded `alerta-api` container.
2. **Stop legacy standalone pollers** (e.g., `cacti-alerta-poller`) before starting Compose so duplicate Cacti polls do not occur.
3. **Configure live plugins** in `config/alertad.conf` (`PLUGINS = ['reject', 'blackout', 'slack']`, `SLACK_PAYLOAD`) and `.env` (`SLACK_WEBHOOK_URL`, `SLACK_CHANNEL`, `DASHBOARD_URL`) for initial seeding; update `enabled`, `channel`, and `webhook_url` live anytime via `/plugins` (`PUT /api/admin/plugins/slack`).
4. **Terminate TLS via HTTPS reverse proxy** (e.g., Nginx/Caddy + Let's Encrypt) in front of port `8085`, bind `8085` to `127.0.0.1`, and avoid exposing port `8080` directly to public networks.

---

<p align="center">
  Built on <a href="https://alerta.io/">Alerta</a> &bull; Maintained by <strong>SSRNServices</strong>
</p>
