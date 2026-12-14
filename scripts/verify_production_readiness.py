#!/usr/bin/env python3
"""Automated end-to-end verification and production-readiness audit suite."""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

ROOT_DIR = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path) -> Dict[str, str]:
    env: Dict[str, str] = {}
    if not path.exists():
        return env
    for raw_line in path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def http_request(
    url: str,
    method: str = 'GET',
    payload: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 15,
) -> Tuple[int, Dict[str, str], str]:
    req_headers = dict(headers or {})
    data = None
    if payload is not None:
        data = json.dumps(payload).encode('utf-8')
        req_headers.setdefault('Content-Type', 'application/json')
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode('utf-8', errors='replace')
            return resp.status, dict(resp.headers), body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode('utf-8', errors='replace')
        return exc.code, dict(exc.headers), body


def http_json(
    url: str,
    method: str = 'GET',
    payload: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 15,
) -> Tuple[int, Dict[str, Any], str]:
    status, _, body = http_request(url, method=method, payload=payload, headers=headers, timeout=timeout)
    try:
        parsed = json.loads(body) if body else {}
    except json.JSONDecodeError:
        parsed = {}
    return status, parsed, body


def run_cmd(cmd: List[str], timeout: int = 20) -> Tuple[int, str, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=str(ROOT_DIR))
    return proc.returncode, proc.stdout, proc.stderr


class AuditRunner:
    def __init__(self, base_url: str, env: Dict[str, str]) -> None:
        self.base_url = base_url.rstrip('/')
        self.api_url = f'{self.base_url}/api'
        self.env = env
        self.admin_user = env.get('ADMIN_USERS', '').split(',')[0].strip() or env.get('ALERTA_ADMIN_USER', '')
        self.admin_password = env.get('ADMIN_PASSWORD', '') or env.get('ALERTA_ADMIN_PASSWORD', '')
        self.api_key = env.get('ALERTA_API_KEY', '').strip()
        self.jwt_token: Optional[str] = None
        self.results: List[Dict[str, str]] = []
        self.created_alert_ids: List[str] = []
        self.created_incident_ids: List[str] = []

    def record(self, component: str, test_case: str, expected: str, actual: str, passed: bool) -> None:
        status = 'PASS' if passed else 'FAIL'
        self.results.append({
            'component': component,
            'test_case': test_case,
            'expected': expected,
            'actual': actual,
            'status': status,
        })
        marker = '[PASS]' if passed else '[FAIL]'
        print(f'{marker} {component} | {test_case}: {actual}')

    def admin_headers(self) -> Dict[str, str]:
        return {'Authorization': f'Bearer {self.jwt_token}'} if self.jwt_token else {}

    def key_headers(self) -> Dict[str, str]:
        return {'Authorization': f'Key {self.api_key}'} if self.api_key else {}

    def verify_containers_and_config(self) -> None:
        comp = '1. Container & Service Health'
        containers = ['alerta-postgres', 'alerta-api', 'alerta-ui', 'alerta-cacti-poller']
        rc, out, err = run_cmd([
            'docker', 'inspect', '--format',
            '{{.Name}}|{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}|{{.RestartCount}}',
            *containers,
        ])
        statuses: Dict[str, Dict[str, str]] = {}
        if rc == 0:
            for line in out.strip().splitlines():
                parts = line.strip().split('|')
                if len(parts) == 4:
                    name = parts[0].lstrip('/')
                    statuses[name] = {'state': parts[1], 'health': parts[2], 'restarts': parts[3]}

        all_up = len(statuses) == 4 and all(
            v['state'] == 'running' and v['health'] == 'healthy' and int(v['restarts']) == 0
            for v in statuses.values()
        )
        summary = ', '.join(
            f"{k}={v['state']}/{v['health']}(r={v['restarts']})" for k, v in statuses.items()
        ) or err.strip()
        self.record(
            comp,
            'All 4 containers Up, healthy, 0 restarts',
            'All 4 containers running, healthy, RestartCount=0',
            summary,
            all_up,
        )

        # Check recent logs for Python tracebacks
        tracebacks_found: List[str] = []
        for cname in containers:
            _, l_out, l_err = run_cmd(['docker', 'logs', '--tail', '200', cname])
            combined = f'{l_out}\n{l_err}'
            if 'Traceback (most recent call last):' in combined:
                tracebacks_found.append(cname)
        self.record(
            comp,
            'No Python tracebacks in container logs',
            '0 containers with Traceback in last 200 log lines',
            'Clean (0 tracebacks)' if not tracebacks_found else f'Tracebacks in: {tracebacks_found}',
            len(tracebacks_found) == 0,
        )

        # GET /api/config
        code, cfg, body = http_json(f'{self.api_url}/config')
        expected_cols = [
            'incident', 'severity', 'status', 'createTime', 'timeout',
            'duplicateCount', 'customer', 'environment', 'service',
            'resource', 'event', 'value', 'text',
        ]
        sev_colors = ((cfg.get('colors') or {}).get('severity') or {})
        dates_cfg = cfg.get('dates') or {}
        cfg_ok = (
            code == 200
            and cfg.get('auth_required') is True
            and cfg.get('signup_enabled') is False
            and cfg.get('sort_by') == 'createTime'
            and dates_cfg.get('mediumDate') == 'ddd D MMM HH:mm'
            and cfg.get('columns') == expected_cols
            and sev_colors.get('critical') == '#F78122'
            and sev_colors.get('major') == '#FCE5D2'
        )
        actual_cfg = (
            f"HTTP {code}, auth_required={cfg.get('auth_required')}, signup_enabled={cfg.get('signup_enabled')}, "
            f"sort_by={cfg.get('sort_by')}, mediumDate={dates_cfg.get('mediumDate')}, "
            f"cols={len(cfg.get('columns') or [])}, critical={sev_colors.get('critical')}, major={sev_colors.get('major')}"
        )
        self.record(
            comp,
            'GET /api/config production settings',
            '200 OK with auth_required=true, signup_enabled=false, sort_by=createTime, mediumDate, 13 columns, custom colors',
            actual_cfg,
            cfg_ok,
        )

    def verify_auth_rbac_and_secrets(self) -> None:
        comp = '2. Auth, RBAC & Security'

        # Unauthenticated requests
        c_alerts, _, _ = http_json(f'{self.api_url}/alerts')
        c_incidents, _, _ = http_json(f'{self.api_url}/incidents')
        self.record(
            comp,
            'Unauthenticated GET /api/alerts & /api/incidents rejected',
            '401 Unauthorized for both endpoints',
            f'/api/alerts={c_alerts}, /api/incidents={c_incidents}',
            c_alerts == 401 and c_incidents == 401,
        )

        # Admin login & InsecureKeyLengthWarning check
        c_login, login_data, login_raw = http_json(
            f'{self.api_url}/auth/login',
            method='POST',
            payload={'username': self.admin_user, 'password': self.admin_password},
        )
        self.jwt_token = login_data.get('token')
        _, api_out, api_err = run_cmd(['docker', 'logs', 'alerta-api'])
        insecure_warn = 'InsecureKeyLengthWarning' in (api_out + api_err)
        self.record(
            comp,
            'Admin JWT login without InsecureKeyLengthWarning',
            '200 OK with JWT token and no InsecureKeyLengthWarning in alerta-api logs',
            f'HTTP {c_login}, token_len={len(self.jwt_token or "")}, InsecureKeyLengthWarning={insecure_warn}',
            c_login == 200 and bool(self.jwt_token) and not insecure_warn,
        )

        # Verify noc-bot@ssrnservices.in API key scope & least-privilege RBAC
        c_keys, keys_data, _ = http_json(f'{self.api_url}/keys', headers=self.admin_headers())
        matching_key = None
        for k in keys_data.get('keys', []):
            if k.get('key') == self.api_key:
                matching_key = k
                break
        key_user = matching_key.get('user') if matching_key else None
        key_scopes = matching_key.get('scopes') or [] if matching_key else []
        key_meta_ok = (
            c_keys == 200
            and key_user == 'noc-bot@ssrnservices.in'
            and 'write:alerts' in key_scopes
            and 'admin' not in key_scopes
        )
        self.record(
            comp,
            'API key metadata & least-privilege scopes',
            'user=noc-bot@ssrnservices.in with write:alerts and no admin scope',
            f'HTTP {c_keys}, user={key_user}, scopes={key_scopes}',
            key_meta_ok,
        )

        # POST /api/alert with noc-bot API key
        c_post, post_data, post_raw = http_json(
            f'{self.api_url}/alert',
            method='POST',
            headers=self.key_headers(),
            payload={
                'resource': 'AUDIT-RBAC-CHECK',
                'event': 'AuditProbe',
                'environment': 'Production',
                'severity': 'warning',
                'service': ['Audit'],
                'text': 'RBAC write:alerts check',
                'origin': 'audit-script',
            },
        )
        if post_data.get('id'):
            self.created_alert_ids.append(post_data['id'])
        c_users, _, _ = http_json(f'{self.api_url}/users', headers=self.key_headers())
        c_del_inc, _, _ = http_json(
            f'{self.api_url}/incident/00000000-0000-0000-0000-000000000000',
            method='DELETE',
            headers=self.key_headers(),
        )
        rbac_ok = c_post == 201 and c_users == 403 and c_del_inc == 403
        self.record(
            comp,
            'API key RBAC enforcement (allow write:alerts, deny admin/delete)',
            'POST /api/alert=201, GET /api/users=403, DELETE /api/incident/*=403',
            f'POST /api/alert={c_post}, GET /api/users={c_users}, DELETE /api/incident={c_del_inc}',
            rbac_ok,
        )

        # .gitignore & no hardcoded secrets in tracked source files
        gitignore_path = ROOT_DIR / '.gitignore'
        gitignore_lines = [ln.strip() for ln in gitignore_path.read_text(encoding='utf-8').splitlines()] if gitignore_path.exists() else []
        env_ignored = '.env' in gitignore_lines

        secret_literals = [v for v in [self.api_key, self.admin_password, self.env.get('CACTI_PASSWORD', ''), self.env.get('SECRET_KEY', '')] if v]
        secret_patterns = [re.compile(re.escape(lit)) for lit in secret_literals] + [
            re.compile(r'ADMIN_PASSWORD\s*[:=]\s*(?!\$\{)[^\s#]+'),
            re.compile(r'ALERTA_ADMIN_PASSWORD\s*[:=]\s*(?!\$\{)[^\s#]+'),
        ]

        scan_targets: List[Path] = [
            ROOT_DIR / 'cacti-poller' / 'poller.py',
            ROOT_DIR / 'docker-compose.yml',
        ]
        webui_src = ROOT_DIR / 'alerta-webui' / 'src'
        if webui_src.exists():
            scan_targets.extend(p for p in webui_src.rglob('*') if p.is_file())
        webui_nginx = ROOT_DIR / 'alerta-webui' / 'nginx.conf'
        if webui_nginx.exists():
            scan_targets.append(webui_nginx)

        leaks: List[str] = []
        for fpath in scan_targets:
            content = fpath.read_text(encoding='utf-8', errors='ignore')
            for pat in secret_patterns:
                if pat.search(content):
                    leaks.append(f'{fpath.relative_to(ROOT_DIR)}({pat.pattern[:16]}...)')
        self.record(
            comp,
            '.gitignore covers .env & no hardcoded secrets in tracked files',
            '.env in .gitignore and 0 secret literals in poller.py, docker-compose.yml, alerta-webui',
            f'.env_ignored={env_ignored}, leaks={leaks}',
            env_ignored and len(leaks) == 0,
        )

    def verify_poller_and_autoclose(self) -> None:
        comp = '3. Cacti Poller & Auto-Close'

        _, p_all_out, p_all_err = run_cmd(['docker', 'logs', 'alerta-cacti-poller'])
        _, p_out, p_err = run_cmd(['docker', 'logs', '--tail', '30', 'alerta-cacti-poller'])
        poller_logs = p_out + '\n' + p_err
        auth_ok = 'Authenticated to Cacti Web UI' in (p_all_out + '\n' + p_all_err)
        poll_matches = re.findall(r'Fetched HTML bytes=\d+, matched_rows=(\d+), within_cutoff=\d+, sent=\d+, skipped=\d+, errors=(\d+)', poller_logs)
        recent_clean = bool(poll_matches) and all(int(errs) == 0 for _, errs in poll_matches[-3:])
        has_exc = 'Traceback (most recent call last):' in poller_logs or 'Poll cycle failed:' in poller_logs
        self.record(
            comp,
            'Cacti poller authentication & clean poll cycles',
            'Cacti auth logged, recent poll cycles with errors=0, no unhandled exceptions',
            f'cacti_auth={auth_ok}, recent_cycles={len(poll_matches)}, clean={recent_clean}, exceptions={has_exc}',
            auth_ok and recent_clean and not has_exc,
        )

        # Heartbeat check (wait briefly if poller just started)
        hb_found = None
        for _ in range(5):
            c_hb, hb_data, _ = http_json(f'{self.api_url}/heartbeats', headers=self.admin_headers())
            if c_hb == 200:
                for hb in hb_data.get('heartbeats', []):
                    if hb.get('origin') == 'cacti-poller':
                        hb_found = hb
                        break
            if hb_found:
                break
            time.sleep(2)
        hb_ok = bool(hb_found and hb_found.get('status') in ('ok', 'slow'))
        self.record(
            comp,
            'Active heartbeat from origin="cacti-poller"',
            'GET /api/heartbeats contains origin="cacti-poller" with active status',
            f"found={bool(hb_found)}, status={hb_found.get('status') if hb_found else None}",
            hb_ok,
        )

        # Synthetic DeviceStatus (critical) and InterfaceStatus (major) -> auto-close on normal
        synth_cases = [
            {
                'resource': 'AUDIT-SYNTH-OLT-01',
                'event': 'DeviceStatus',
                'severity': 'critical',
                'text': 'Synthetic DEVICE-DOWN audit test',
                'value': '0',
            },
            {
                'resource': 'AUDIT-SYNTH-SW-01:10GE1/0/1',
                'event': 'InterfaceStatus',
                'severity': 'major',
                'text': 'Synthetic PORT-DOWN audit test',
                'value': '2',
            },
        ]
        pipeline_ok = True
        details: List[str] = []
        for case in synth_cases:
            open_payload = {
                'resource': case['resource'],
                'event': case['event'],
                'environment': 'Production',
                'severity': case['severity'],
                'service': ['Cacti', 'Thold'],
                'group': 'High/Low',
                'value': case['value'],
                'text': case['text'],
                'tags': ['audit', 'synthetic'],
                'origin': case['resource'].split(':', 1)[0],
                'type': 'cactiTholdAlert',
            }
            c1, r1, _ = http_json(f'{self.api_url}/alert', method='POST', headers=self.key_headers(), payload=open_payload)
            a1 = r1.get('alert') or {}
            aid = a1.get('id')
            if aid:
                self.created_alert_ids.append(aid)
            hist_users = [h.get('user') for h in (a1.get('history') or [])]
            opened_ok = (
                c1 == 201
                and a1.get('status') == 'open'
                and a1.get('severity') == case['severity']
                and 'noc-bot@ssrnservices.in' in hist_users
            )

            recovery_payload = dict(open_payload)
            recovery_payload['severity'] = 'normal'
            recovery_payload['value'] = '1'
            recovery_payload['text'] = f"Recovered: {case['text']}"
            c2, r2, _ = http_json(f'{self.api_url}/alert', method='POST', headers=self.key_headers(), payload=recovery_payload)
            a2 = r2.get('alert') or {}
            closed_ok = c2 == 201 and a2.get('status') == 'closed' and a2.get('severity') == 'normal'

            if not (opened_ok and closed_ok):
                pipeline_ok = False
            details.append(
                f"{case['event']}(open={a1.get('status')}/{a1.get('severity')}, user={hist_users[:1]}, recovered={a2.get('status')})"
            )

        self.record(
            comp,
            'Synthetic DeviceStatus & InterfaceStatus open + normal auto-close',
            'Both open as critical/major with history user=noc-bot@ssrnservices.in, then auto-close on normal',
            '; '.join(details),
            pipeline_ok,
        )

    def verify_incident_lifecycle(self) -> None:
        comp = '4. Incident Lifecycle & Sync'

        # Create 2 test alerts
        a_ids: List[str] = []
        for idx, (sev, evt) in enumerate([('major', 'InterfaceStatus'), ('critical', 'DeviceStatus')], start=1):
            c_a, r_a, _ = http_json(
                f'{self.api_url}/alert',
                method='POST',
                headers=self.admin_headers(),
                payload={
                    'resource': f'AUDIT-INC-HOST-{idx}',
                    'event': evt,
                    'environment': 'Production',
                    'severity': sev,
                    'service': ['Cacti'],
                    'text': f'Incident lifecycle audit alert {idx}',
                    'origin': 'audit-script',
                },
            )
            if c_a == 201 and r_a.get('id'):
                a_ids.append(r_a['id'])
                self.created_alert_ids.append(r_a['id'])

        # POST /api/incident linking both alertIds
        c_inc, r_inc, _ = http_json(
            f'{self.api_url}/incident',
            method='POST',
            headers=self.admin_headers(),
            payload={
                'title': 'AUDIT-TEST Incident Sync',
                'severity': 'critical',
                'status': 'open',
                'assignee': self.admin_user,
                'tags': ['audit', 'initial'],
                'alertIds': a_ids,
            },
        )
        inc = r_inc.get('incident') or {}
        inc_id = inc.get('id') or ''
        inc_code = inc.get('incidentCode') or ''
        if inc_id:
            self.created_incident_ids.append(inc_id)

        try:
            UUID(inc_id)
            valid_uuid = True
        except Exception:
            valid_uuid = False
        valid_code = bool(re.fullmatch(r'[a-f0-9]{8}', inc_code))

        self.record(
            comp,
            'Create incident with UUID id & 8-char incidentCode',
            '201 Created, valid UUID id, 8-char lowercase hex incidentCode, alertCount=2',
            f'HTTP {c_inc}, id={inc_id}, incidentCode={inc_code}, alertCount={inc.get("alertCount")}',
            c_inc == 201 and valid_uuid and valid_code and inc.get('alertCount') == 2,
        )

        # Verify GET /api/alerts returns matching incidentId and incidentCode
        q = urllib.parse.urlencode([('id', a_ids[0]), ('id', a_ids[1])]) if len(a_ids) == 2 else ''
        c_get_a, r_get_a, _ = http_json(f'{self.api_url}/alerts?{q}', headers=self.admin_headers())
        fetched_alerts = r_get_a.get('alerts') or []
        linked_ok = (
            c_get_a == 200
            and len(fetched_alerts) == 2
            and all(al.get('incidentId') == inc_id and al.get('incidentCode') == inc_code for al in fetched_alerts)
        )
        self.record(
            comp,
            'Linked alerts reflect incidentId & incidentCode on GET /api/alerts',
            'Both alerts return matching incidentId and incidentCode',
            f'HTTP {c_get_a}, matched={len(fetched_alerts)}, links={[(a.get("incidentId"), a.get("incidentCode")) for a in fetched_alerts]}',
            linked_ok,
        )

        # PUT /api/incident/<id>
        c_put, r_put, _ = http_json(
            f'{self.api_url}/incident/{inc_id}',
            method='PUT',
            headers=self.admin_headers(),
            payload={
                'title': 'AUDIT-TEST Incident Updated',
                'assignee': 'noc-lead@ssrnservices.in',
                'severity': 'major',
                'tags': ['audit', 'updated'],
            },
        )
        u_inc = r_put.get('incident') or {}
        u_hist_types = [h.get('type') for h in (u_inc.get('history') or [])]
        put_ok = (
            c_put == 200
            and u_inc.get('title') == 'AUDIT-TEST Incident Updated'
            and u_inc.get('assignee') == 'noc-lead@ssrnservices.in'
            and u_inc.get('severity') == 'major'
            and u_inc.get('tags') == ['audit', 'updated']
            and all(t in u_hist_types for t in ('update', 'assign', 'severity', 'tags'))
        )
        self.record(
            comp,
            'PUT /api/incident/<id> updates fields & records history',
            'title, assignee, severity, tags updated and logged in history',
            f'HTTP {c_put}, title={u_inc.get("title")}, severity={u_inc.get("severity")}, hist_types={u_hist_types}',
            put_ok,
        )

        # POST /api/incident/<id>/note
        note_text = 'Audit verification note'
        c_note, r_note, _ = http_json(
            f'{self.api_url}/incident/{inc_id}/note',
            method='POST',
            headers=self.admin_headers(),
            payload={'text': note_text},
        )
        n_inc = r_note.get('incident') or {}
        in_notes = any(n.get('text') == note_text for n in (n_inc.get('notes') or []))
        in_hist = any(h.get('type') == 'note' and h.get('text') == note_text for h in (n_inc.get('history') or []))
        self.record(
            comp,
            'POST /api/incident/<id>/note visible in notes & history',
            '201 Created, note present in both notes and history',
            f'HTTP {c_note}, in_notes={in_notes}, in_history={in_hist}',
            c_note == 201 and in_notes and in_hist,
        )

        # POST /api/incident/<id>/action (ack then close with closeAlerts=true)
        c_ack, r_ack, _ = http_json(
            f'{self.api_url}/incident/{inc_id}/action',
            method='POST',
            headers=self.admin_headers(),
            payload={'action': 'ack', 'text': 'Acked in audit'},
        )
        ack_inc = r_ack.get('incident') or {}
        _, r_ack_alerts, _ = http_json(f'{self.api_url}/alerts?{q}', headers=self.admin_headers())
        alerts_acked = all(al.get('status') == 'ack' for al in (r_ack_alerts.get('alerts') or []))

        c_cls, r_cls, _ = http_json(
            f'{self.api_url}/incident/{inc_id}/action',
            method='POST',
            headers=self.admin_headers(),
            payload={'action': 'close', 'closeAlerts': True, 'text': 'Closed in audit'},
        )
        cls_inc = r_cls.get('incident') or {}
        _, r_cls_alerts, _ = http_json(f'{self.api_url}/alerts?{q}', headers=self.admin_headers())
        alerts_closed = all(al.get('status') == 'closed' for al in (r_cls_alerts.get('alerts') or []))

        self.record(
            comp,
            'Incident actions ack & close (closeAlerts=true) sync linked alerts',
            'Incident transitions ack->closed and linked alerts transition ack->closed',
            f'ack={c_ack}/{ack_inc.get("status")}(alerts_ack={alerts_acked}), close={c_cls}/{cls_inc.get("status")}(alerts_closed={alerts_closed})',
            c_ack == 200 and ack_inc.get('status') == 'ack' and alerts_acked and c_cls == 200 and cls_inc.get('status') == 'closed' and alerts_closed,
        )

        # Unlink 1 alert & delete incident, then check Postgres for orphaned FKs
        c_unlink, r_unlink, _ = http_json(
            f'{self.api_url}/incident/{inc_id}/alerts/{a_ids[0]}',
            method='DELETE',
            headers=self.admin_headers(),
        )
        c_del_inc, _, _ = http_json(
            f'{self.api_url}/incident/{inc_id}',
            method='DELETE',
            headers=self.admin_headers(),
        )
        if c_del_inc == 200 and inc_id in self.created_incident_ids:
            self.created_incident_ids.remove(inc_id)

        rc_fk, fk_out, _ = run_cmd([
            'docker', 'exec', 'alerta-postgres', 'psql', '-U', 'alerta', '-d', 'alerta', '-t', '-A', '-c',
            'SELECT COUNT(*) FROM alerts a LEFT JOIN incidents i ON a.incident_id = i.id WHERE a.incident_id IS NOT NULL AND i.id IS NULL;',
        ])
        rc_rem, rem_out, _ = run_cmd([
            'docker', 'exec', 'alerta-postgres', 'psql', '-U', 'alerta', '-d', 'alerta', '-t', '-A', '-c',
            f"SELECT COUNT(*) FROM alerts WHERE incident_id = '{inc_id}';",
        ])
        orphan_count = int(fk_out.strip()) if rc_fk == 0 and fk_out.strip().isdigit() else -1
        rem_count = int(rem_out.strip()) if rc_rem == 0 and rem_out.strip().isdigit() else -1
        self.record(
            comp,
            'Unlink alert & DELETE incident leaves zero orphaned FKs',
            'Unlink=200, Delete=200, orphaned_fks=0, alerts_referencing_deleted_incident=0',
            f'unlink={c_unlink}, delete={c_del_inc}, orphan_fks={orphan_count}, stale_refs={rem_count}',
            c_unlink == 200 and c_del_inc == 200 and orphan_count == 0 and rem_count == 0,
        )

    def verify_frontend_routes(self) -> None:
        comp = '5. Frontend Build & Routes'

        routes = ['/', '/alerts', '/incidents']
        route_statuses: Dict[str, int] = {}
        index_html = ''
        for rt in routes:
            code, _, body = http_request(f'{self.base_url}{rt}')
            route_statuses[rt] = code
            if rt == '/':
                index_html = body

        assets = sorted(set(re.findall(r'(?:src|href)="(/js/[^"]+|/css/[^"]+)"', index_html)))
        asset_statuses: Dict[str, int] = {}
        for asset in assets:
            code, _, _ = http_request(f'{self.base_url}{asset}')
            asset_statuses[asset] = code

        _, ui_out, ui_err = run_cmd(['docker', 'logs', '--tail', '30', 'alerta-ui'])
        ui_logs = ui_out + '\n' + ui_err
        has_502 = ' 502 ' in ui_logs or 'upstream prematurely closed' in ui_logs or 'connect() failed' in ui_logs
        routes_ok = all(v == 200 for v in route_statuses.values())
        assets_ok = len(assets) >= 2 and all(v == 200 for v in asset_statuses.values())
        self.record(
            comp,
            'SPA routes (/, /alerts, /incidents) & compiled JS/CSS assets',
            'All routes and compiled JS/CSS assets return 200 OK with zero 404/502 proxy errors',
            f'routes={route_statuses}, assets_count={len(assets)}, all_assets_200={assets_ok}, nginx_502={has_502}',
            routes_ok and assets_ok and not has_502,
        )

    def cleanup(self) -> None:
        if not self.jwt_token:
            return
        for inc_id in list(self.created_incident_ids):
            http_json(f'{self.api_url}/incident/{inc_id}', method='DELETE', headers=self.admin_headers())
        for aid in list(self.created_alert_ids):
            http_json(f'{self.api_url}/alert/{aid}', method='DELETE', headers=self.admin_headers())


def main() -> int:
    parser = argparse.ArgumentParser(description='Verify Alerta + Incidents + Cacti Poller production readiness')
    parser.add_argument('--url', default='http://localhost:8085', help='Base URL (default: http://localhost:8085)')
    parser.add_argument('--json-out', default='', help='Optional path to write structured JSON results')
    args = parser.parse_args()

    env = load_dotenv(ROOT_DIR / '.env')
    runner = AuditRunner(args.url, env)
    try:
        runner.verify_containers_and_config()
        runner.verify_auth_rbac_and_secrets()
        runner.verify_poller_and_autoclose()
        runner.verify_incident_lifecycle()
        runner.verify_frontend_routes()
    finally:
        runner.cleanup()

    passed = sum(1 for r in runner.results if r['status'] == 'PASS')
    failed = sum(1 for r in runner.results if r['status'] == 'FAIL')
    print(f'\nSummary: {passed}/{len(runner.results)} checks passed, {failed} failed.')

    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({'passed': passed, 'failed': failed, 'results': runner.results}, indent=2), encoding='utf-8')

    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
