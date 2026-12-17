#!/usr/bin/env python3
"""Real-time Cacti Thold Log poller that forwards threshold events into Alerta."""

import hashlib
import json
import logging
import os
import re
import signal
import sys
import time
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

import requests
from bs4 import BeautifulSoup
from dateutil import parser as date_parser

logging.basicConfig(
    level=os.environ.get('LOG_LEVEL', 'INFO').upper(),
    format='%(asctime)s [%(levelname)s] cacti-poller: %(message)s',
)
LOG = logging.getLogger('cacti-poller')

PLACEHOLDER_USERS = {'', 'your_cacti_username'}
PLACEHOLDER_PASSWORDS = {'', 'your_cacti_password'}
KNOWN_THOLD_STATUSES = {'Alarm', 'Restoral', 'Warning', 'Re-Alert', 'Trigger', 'Triggered', 'Normal'}
INVALID_HOST_VALUES = {'', 'cacti-thold-poller', 'cacti-poller', 'cacti-host', 'unknown-host'}
MAX_SEEN_FINGERPRINTS = 5000


def parse_bool_env(name: str, default: bool = False) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in {'1', 'true', 'yes', 'on'}


def load_config() -> Dict[str, Any]:
    base_url = os.environ.get('CACTI_BASE_URL', 'http://103.18.72.6/cacti').strip().rstrip('/')
    log_path = os.environ.get('CACTI_THOLD_LOG_PATH', '/plugins/thold/thold_graph.php?tab=log&rows=100').strip()
    if not log_path.startswith('/'):
        log_path = '/' + log_path

    return {
        'cacti_base_url': base_url,
        'cacti_thold_log_path': log_path,
        'cacti_username': os.environ.get('CACTI_USERNAME', '').strip(),
        'cacti_password': os.environ.get('CACTI_PASSWORD', ''),
        'poll_interval': max(5, int(os.environ.get('POLL_INTERVAL_SECONDS', '60'))),
        'lookback_hours': float(os.environ.get('INITIAL_LOOKBACK_HOURS', '6')),
        'tz_offset': timedelta(
            hours=int(os.environ.get('TIMEZONE_OFFSET_HOURS', '5')),
            minutes=int(os.environ.get('TIMEZONE_OFFSET_MINUTES', '30')),
        ),
        'alerta_api_url': os.environ.get('ALERTA_API_URL', 'http://alerta-api:8080/api').strip().rstrip('/'),
        'alerta_api_key': os.environ.get('ALERTA_API_KEY', '').strip(),
        'alerta_admin_user': os.environ.get('ALERTA_ADMIN_USER', '').strip(),
        'alerta_admin_password': os.environ.get('ALERTA_ADMIN_PASSWORD', ''),
        'verify_ssl': parse_bool_env('CACTI_VERIFY_SSL', default=True),
        'state_file': os.environ.get('POLLER_STATE_FILE', '/data/seen_ids.json'),
        'heartbeat_origin': os.environ.get('POLLER_HEARTBEAT_ORIGIN', 'cacti-poller').strip() or 'cacti-poller',
        'health_file': os.environ.get('POLLER_HEALTH_FILE', '/tmp/poller_healthy'),
    }


def extract_csrf_token(html: str) -> Optional[str]:
    soup = BeautifulSoup(html, 'html.parser')
    inp = soup.find('input', attrs={'name': '__csrf_magic'})
    if inp and inp.get('value'):
        return str(inp['value'])
    match = re.search(r"csrfMagicToken\s*=\s*['\"]([^'\"]+)['\"]", html)
    if match:
        return match.group(1)
    return None


def is_login_page(html: str) -> bool:
    soup = BeautifulSoup(html, 'html.parser')
    if soup.find('input', attrs={'name': 'login_username'}):
        return True
    if soup.find('input', attrs={'name': 'action', 'value': 'login'}):
        return True
    title = soup.title.get_text(' ', strip=True).lower() if soup.title else ''
    if 'login' in title and soup.find('form'):
        return True
    return False


def _login_error_details(html: str) -> str:
    soup = BeautifulSoup(html, 'html.parser')
    title = soup.title.get_text(' ', strip=True) if soup.title else 'no title'
    err = soup.select_one('.loginErrors, .textError, #message')
    err_text = err.get_text(' ', strip=True) if err else ''
    return f'title="{title}" error="{err_text}"'


def parse_cacti_timestamp(raw_ts: str, tz_offset: timedelta) -> Optional[datetime]:
    if not raw_ts or not raw_ts.strip():
        return None
    try:
        dt = date_parser.parse(raw_ts.strip())
    except (ValueError, TypeError):
        return None
    if dt.tzinfo is not None:
        return dt.astimezone().replace(tzinfo=None) - tz_offset
    return dt - tz_offset


def parse_thold_log_html(html: str, tz_offset: timedelta) -> List[Dict[str, Any]]:
    """Extract Cacti Threshold Log rows regardless of <th> vs <td> header layout."""
    soup = BeautifulSoup(html, 'html.parser')
    entries: List[Dict[str, Any]] = []
    seen_row_keys = set()

    for idx, tr in enumerate(soup.find_all('tr')):
        # Avoid outer wrapper layout tables by ignoring rows that contain nested tables
        if tr.find('table') is not None:
            continue

        direct_tds = tr.find_all('td', recursive=False)
        tds = direct_tds if direct_tds else tr.find_all('td')
        if len(tds) < 6:
            continue

        cols = [re.sub(r'\s+', ' ', td.get_text(' ', strip=True)) for td in tds]

        # Locate the status cell dynamically (normally cols[5])
        status_idx: Optional[int] = None
        if len(cols) > 5 and cols[5] in KNOWN_THOLD_STATUSES:
            status_idx = 5
        else:
            for pos in range(5, len(cols)):
                if cols[pos] in KNOWN_THOLD_STATUSES:
                    status_idx = pos
                    break
        if status_idx is None:
            continue

        host = extract_host({
            'host': cols[status_idx - 5],
            'threshold': cols[status_idx - 4],
            'desc': cols[status_idx + 2] if len(cols) > status_idx + 2 else cols[status_idx - 4],
        })
        threshold = cols[status_idx - 4]
        ts_raw = cols[status_idx - 3]
        alarm_val = cols[status_idx - 2]
        curr_val = cols[status_idx - 1]
        status = cols[status_idx]
        ev_type = cols[status_idx + 1] if len(cols) > status_idx + 1 else 'High/Low'
        desc = cols[status_idx + 2] if len(cols) > status_idx + 2 else threshold

        utc_dt = parse_cacti_timestamp(ts_raw, tz_offset)
        if utc_dt is None:
            continue

        dedup_key = (host, threshold, ts_raw, status, curr_val)
        if dedup_key in seen_row_keys:
            continue
        seen_row_keys.add(dedup_key)

        entries.append({
            'row_order': idx,
            'host': host,
            'threshold': threshold,
            'timestamp': ts_raw,
            'utc_time': utc_dt,
            'alarm_val': alarm_val,
            'curr_val': curr_val,
            'status': status,
            'ev_type': ev_type,
            'desc': desc,
            'row_class': ' '.join(tr.get('class') or []) + ' ' + (tr.get('style') or ''),
        })

    # Replay oldest -> newest so Restoral closes its preceding Alarm
    entries.sort(key=lambda item: (item['utc_time'], -item['row_order']))
    return entries


PLT_PON_KEYWORDS = (
    'plt pon',
    'plt-pon',
    'pon down',
    'pon-down',
    'pon up',
    'pon-up',
    'epon',
)
BGP_OUTAGE_KEYWORDS = (
    'l3 bgp',
    'bgppeerstate',
    'bgp-down',
    'bgp down',
    'bgp',
)
DEVICE_OUTAGE_KEYWORDS = (
    'olt down',
    'olt-down',
    'device-down',
    'host-down',
    'device status',
    'unreachable',
    'ping',
    'icmp',
)
INTERFACE_OUTAGE_KEYWORDS = (
    'port-down',
    'interface - status',
    'int_status',
    'gigabitethernet',
    '10ge',
    'xgigabitethernet',
    'ethernet',
)
EVENT_ENVIRONMENT_MAP = {
    'PonStatus': 'Last Mile',
    'BgpStatus': 'System',
    'DeviceStatus': 'Production',
    'InterfaceStatus': 'Production',
    'ThresholdBreach': 'Production',
}


def classify_threshold_event(threshold: str, desc: str = '', host: str = '') -> Tuple[str, str]:
    """Return (alarm_severity, event_name) based on Cacti threshold, description, and host."""
    haystack = f'{host or ""} {threshold or ""} {desc or ""}'.lower()
    if any(kw in haystack for kw in PLT_PON_KEYWORDS) or (
        'plt' in haystack and ('gpon' in haystack or 'pon' in haystack)
    ):
        return 'major', 'PonStatus'
    if any(kw in haystack for kw in BGP_OUTAGE_KEYWORDS):
        return 'critical', 'BgpStatus'
    if any(kw in haystack for kw in DEVICE_OUTAGE_KEYWORDS):
        return 'critical', 'DeviceStatus'
    if any(kw in haystack for kw in INTERFACE_OUTAGE_KEYWORDS):
        return 'major', 'InterfaceStatus'
    return 'warning', 'ThresholdBreach'


def classify_environment(event_name: str) -> str:
    """Return the Alerta target environment for a classified Cacti event."""
    return EVENT_ENVIRONMENT_MAP.get(event_name, 'Production')


def map_severity(status_text: str, row_class: str = '', alarm_severity: str = 'warning') -> str:
    s = (status_text or '').strip().lower()
    rc = (row_class or '').strip().lower()

    if any(k in s for k in ('restoral', 'restored', 'normal', 'ok', 'cleared', 'recover')):
        return 'normal'
    if any(k in s for k in ('alarm', 'alert', 'triggered', 'crit', 'down', 'breach', 'fail')) and 're-alert' not in s:
        return alarm_severity
    if any(k in s for k in ('re-alert', 'realert', 'repeat')):
        return alarm_severity
    if any(k in s for k in ('warn', 'notify')):
        return 'warning'
    if 'ack' in s:
        return 'indeterminate'

    if any(k in rc for k in ('alert', 'crit', 'red')):
        return alarm_severity
    if any(k in rc for k in ('warn', 'yellow', 'orange')):
        return 'warning'
    if any(k in rc for k in ('normal', 'ok', 'green')):
        return 'normal'
    return alarm_severity


def extract_host(entry: Dict[str, Any]) -> str:
    """Resolve the real Cacti device hostname from table host, resource, or threshold text."""
    raw_host = (entry.get('host') or '').strip()
    if raw_host and raw_host.lower() not in INVALID_HOST_VALUES:
        return raw_host

    raw_resource = (entry.get('resource') or '').strip()
    if ':' in raw_resource:
        res_host = raw_resource.split(':', 1)[0].strip()
        if res_host and res_host.lower() not in INVALID_HOST_VALUES:
            return res_host

    threshold = (entry.get('threshold') or '').strip()
    desc = (entry.get('desc') or '').strip()

    # Pattern: "Interface - Status [int_status] SK-BROADBAND - Status - GigabitEthernet0/0/2 ..."
    iface_match = re.search(r'\[[^\]]+\]\s*([^\s].*?)\s+-\s+Status\s+-', threshold, re.IGNORECASE)
    if iface_match:
        candidate = iface_match.group(1).strip()
        if candidate and candidate.lower() not in INVALID_HOST_VALUES:
            return candidate

    # Pattern: "Device status - OLT-ROHINI-01 (10.227.42.18)"
    dev_match = re.search(r'(?:device|host)\s+status\s*-\s*([^\s(]+)', f'{threshold} {desc}', re.IGNORECASE)
    if dev_match:
        candidate = dev_match.group(1).strip()
        if candidate and candidate.lower() not in INVALID_HOST_VALUES:
            return candidate

    return 'unknown-host'


def derive_resource_and_event(host: str, threshold: str, desc: str = '') -> Tuple[str, str, str]:
    host_clean = (host or 'unknown-host').strip()
    thresh_clean = (threshold or '').strip()
    alarm_severity, event_name = classify_threshold_event(thresh_clean, desc, host=host_clean)

    if event_name in ('InterfaceStatus', 'PonStatus', 'BgpStatus'):
        if ' - Status - ' in thresh_clean:
            after_status = thresh_clean.split(' - Status - ', 1)[1].strip()
            iface = re.split(r'\s+-\s+', after_status, maxsplit=1)[0].strip()
            resource = f'{host_clean}:{iface}' if iface else host_clean
            return resource, event_name, alarm_severity
        if thresh_clean:
            return f'{host_clean}:{thresh_clean}', event_name, alarm_severity

    return host_clean, event_name, alarm_severity


def entry_fingerprint(entry: Dict[str, Any]) -> str:
    raw = '|'.join([
        entry.get('timestamp', ''),
        entry.get('host', ''),
        entry.get('threshold', ''),
        entry.get('status', ''),
        entry.get('curr_val', ''),
    ])
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def build_alerta_payload(entry: Dict[str, Any]) -> Dict[str, Any]:
    host = extract_host(entry)
    origin = host
    threshold = entry.get('threshold') or 'Cacti Thold Event'
    desc = entry.get('desc') or threshold
    raw_status = entry.get('status') or 'Alarm'
    resource, event_name, alarm_severity = derive_resource_and_event(host, threshold, desc)
    environment = classify_environment(event_name)
    severity = map_severity(raw_status, entry.get('row_class', ''), alarm_severity=alarm_severity)

    curr_val = entry.get('curr_val') or ''
    alarm_val = entry.get('alarm_val') or ''
    status_slug = re.sub(r'[^a-z0-9_-]+', '_', raw_status.lower()).strip('_') or 'unknown'

    return {
        'resource': resource,
        'event': event_name,
        'environment': environment,
        'severity': severity,
        'service': ['Cacti', 'Thold'],
        'group': entry.get('ev_type') or 'High/Low',
        'value': curr_val or raw_status,
        'text': desc,
        'tags': ['cacti', 'thold', f'cacti_status:{status_slug}'],
        'origin': origin,
        'type': 'cactiTholdAlert',
        'createTime': entry['utc_time'].strftime('%Y-%m-%dT%H:%M:%S.000Z'),
        'attributes': {
            'cactiHost': host,
            'sourcePoller': 'cacti-thold-poller',
            'threshold': threshold,
            'cactiStatus': raw_status,
            'cactiTimestamp': entry.get('timestamp', ''),
            'alarmValue': alarm_val,
            'currentValue': curr_val,
        },
    }


class CactiClient:
    """HTTP session client for Cacti Web UI with CSRF + re-login support."""

    def __init__(self, base_url: str, log_path: str, username: str, password: str, verify_ssl: bool = True) -> None:
        self.base_url = base_url
        self.log_path = log_path
        self.username = username
        self.password = password
        self.verify_ssl = verify_ssl
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': 'Alerta-Cacti-Thold-Poller/1.0'})

    def login(self) -> None:
        login_url = f'{self.base_url}/index.php'
        resp = self.session.get(login_url, timeout=20, verify=self.verify_ssl, allow_redirects=True)
        resp.raise_for_status()

        payload = {
            'action': 'login',
            'login_username': self.username,
            'login_password': self.password,
        }
        csrf = extract_csrf_token(resp.text)
        if csrf:
            payload['__csrf_magic'] = csrf

        post_resp = self.session.post(login_url, data=payload, timeout=20, verify=self.verify_ssl, allow_redirects=True)
        post_resp.raise_for_status()
        if is_login_page(post_resp.text):
            raise RuntimeError(f'Cacti login failed ({_login_error_details(post_resp.text)})')
        LOG.info('Authenticated to Cacti Web UI at %s', self.base_url)

    def login_and_fetch(self) -> str:
        target_url = f'{self.base_url}{self.log_path}'
        resp = self.session.get(target_url, timeout=25, verify=self.verify_ssl, allow_redirects=True)
        resp.raise_for_status()
        if is_login_page(resp.text):
            self.login()
            resp = self.session.get(target_url, timeout=25, verify=self.verify_ssl, allow_redirects=True)
            resp.raise_for_status()
            if is_login_page(resp.text):
                raise RuntimeError(f'Cacti still returned login page after auth ({_login_error_details(resp.text)})')
        return resp.text

    def fetch_thold_log_html(self) -> str:
        return self.login_and_fetch()


class AlertaClient:
    """Client for posting alerts to Alerta API using API Key or BasicAuth JWT fallback."""

    def __init__(self, api_url: str, api_key: str, admin_user: str, admin_password: str) -> None:
        self.api_url = api_url
        self.api_key = api_key
        self.admin_user = admin_user
        self.admin_password = admin_password
        self.bearer_token: Optional[str] = None
        self.session = requests.Session()

    def _auth_headers(self) -> Dict[str, str]:
        if self.api_key:
            return {'Authorization': f'Key {self.api_key}'}
        if not self.bearer_token:
            self._login()
        return {'Authorization': f'Bearer {self.bearer_token}'}

    def _login(self) -> None:
        resp = self.session.post(
            f'{self.api_url}/auth/login',
            json={'username': self.admin_user, 'password': self.admin_password},
            timeout=15,
        )
        if not resp.ok:
            raise RuntimeError(f'Alerta login failed ({resp.status_code}): {resp.text}')
        token = resp.json().get('token')
        if not token:
            raise RuntimeError('Alerta login did not return a JWT token')
        self.bearer_token = token
        LOG.info('Authenticated to Alerta API at %s as %s', self.api_url, self.admin_user)

    def post_alert(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f'{self.api_url}/alert'
        resp = self.session.post(url, json=payload, headers=self._auth_headers(), timeout=15)
        if resp.status_code == 401 and not self.api_key:
            self._login()
            resp = self.session.post(url, json=payload, headers=self._auth_headers(), timeout=15)
        if not resp.ok:
            LOG.error('POST %s failed (%s): %s', url, resp.status_code, resp.text)
            resp.raise_for_status()
        return resp.json()

    def post_heartbeat(
        self,
        origin: str = 'cacti-poller',
        timeout: int = 300,
        tags: Optional[List[str]] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        url = f'{self.api_url}/heartbeat'
        payload = {
            'origin': origin,
            'timeout': int(timeout),
            'tags': tags or ['cacti', 'thold'],
            'attributes': attributes or {},
        }
        resp = self.session.post(url, json=payload, headers=self._auth_headers(), timeout=15)
        if resp.status_code == 401 and not self.api_key:
            self._login()
            resp = self.session.post(url, json=payload, headers=self._auth_headers(), timeout=15)
        if not resp.ok:
            LOG.error('POST %s failed (%s): %s', url, resp.status_code, resp.text)
            resp.raise_for_status()
        return resp.json()


class PollerState:
    """Persist seen fingerprints across restarts so historical rows are not duplicated."""

    def __init__(self, path: str) -> None:
        self.path = Path(path)
        self.fingerprints: Deque[str] = deque(maxlen=MAX_SEEN_FINGERPRINTS)
        self._set = set()
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
            for fp in data.get('seen', [])[-MAX_SEEN_FINGERPRINTS:]:
                self.fingerprints.append(fp)
                self._set.add(fp)
        except Exception as exc:
            LOG.warning('Failed to load state file %s: %s', self.path, exc)

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({'seen': list(self.fingerprints)}), encoding='utf-8')
        except Exception as exc:
            LOG.warning('Failed to save state file %s: %s', self.path, exc)

    def contains(self, fp: str) -> bool:
        return fp in self._set

    def add(self, fp: str) -> None:
        if fp in self._set:
            return
        if len(self.fingerprints) >= MAX_SEEN_FINGERPRINTS:
            oldest = self.fingerprints.popleft()
            self._set.discard(oldest)
        self.fingerprints.append(fp)
        self._set.add(fp)


def poll_once(cacti: CactiClient, alerta: AlertaClient, state: PollerState, cfg: Dict[str, Any]) -> Dict[str, int]:
    html = cacti.login_and_fetch()
    entries = parse_thold_log_html(html, cfg['tz_offset'])
    cutoff = datetime.utcnow() - timedelta(hours=cfg['lookback_hours'])

    within_cutoff = 0
    sent = 0
    skipped = 0
    errors = 0

    for entry in entries:
        if entry['utc_time'] < cutoff:
            skipped += 1
            continue
        within_cutoff += 1
        fp = entry_fingerprint(entry)
        if state.contains(fp):
            skipped += 1
            continue

        payload = build_alerta_payload(entry)
        try:
            alerta.post_alert(payload)
            state.add(fp)
            sent += 1
        except Exception as exc:
            errors += 1
            LOG.error('Failed posting alert for %s (%s): %s', payload['resource'], entry.get('status'), exc)

    if sent > 0:
        state.save()

    stats = {
        'html_bytes': len(html),
        'matched_rows': len(entries),
        'within_cutoff': within_cutoff,
        'sent': sent,
        'skipped': skipped,
        'errors': errors,
    }
    LOG.info(
        'Fetched HTML bytes=%d, matched_rows=%d, within_cutoff=%d, sent=%d, skipped=%d, errors=%d',
        stats['html_bytes'],
        stats['matched_rows'],
        stats['within_cutoff'],
        stats['sent'],
        stats['skipped'],
        stats['errors'],
    )
    try:
        hb_timeout = max(cfg['poll_interval'] * 3, 300)
        alerta.post_heartbeat(
            origin=cfg['heartbeat_origin'],
            timeout=hb_timeout,
            tags=['cacti', 'thold'],
            attributes={
                'target': cfg['cacti_base_url'],
                'matchedRows': stats['matched_rows'],
                'sent': stats['sent'],
                'errors': stats['errors'],
            },
        )
    except Exception as exc:
        LOG.warning('Failed posting heartbeat (%s): %s', cfg['heartbeat_origin'], exc)
    return stats


def main() -> None:
    cfg = load_config()
    running = True

    def handle_signal(signum, _frame):
        nonlocal running
        LOG.info('Received signal %s, shutting down...', signum)
        running = False

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    cacti = CactiClient(
        base_url=cfg['cacti_base_url'],
        log_path=cfg['cacti_thold_log_path'],
        username=cfg['cacti_username'],
        password=cfg['cacti_password'],
        verify_ssl=cfg['verify_ssl'],
    )
    alerta = AlertaClient(
        api_url=cfg['alerta_api_url'],
        api_key=cfg['alerta_api_key'],
        admin_user=cfg['alerta_admin_user'],
        admin_password=cfg['alerta_admin_password'],
    )
    state = PollerState(cfg['state_file'])

    LOG.info(
        'Starting Cacti Thold poller (target=%s%s, interval=%ss, lookback=%sh, alerta=%s)',
        cfg['cacti_base_url'],
        cfg['cacti_thold_log_path'],
        cfg['poll_interval'],
        cfg['lookback_hours'],
        cfg['alerta_api_url'],
    )

    while running:
        try:
            Path(cfg['health_file']).write_text(str(int(time.time())), encoding='utf-8')
        except Exception:
            pass
        if cfg['cacti_username'] in PLACEHOLDER_USERS or cfg['cacti_password'] in PLACEHOLDER_PASSWORDS:
            LOG.warning(
                'Cacti credentials are not configured yet (set CACTI_USERNAME and CACTI_PASSWORD in .env). '
                'Sleeping %ss...',
                cfg['poll_interval'],
            )
        else:
            try:
                poll_once(cacti, alerta, state, cfg)
            except Exception as exc:
                LOG.error('Poll cycle failed: %s', exc)

        for _ in range(cfg['poll_interval']):
            if not running:
                break
            time.sleep(1)


if __name__ == '__main__':
    sys.exit(main())
