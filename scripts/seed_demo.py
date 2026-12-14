#!/usr/bin/env python3
"""Seed realistic NOC alerts and a sample incident into the local Alerta stack."""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def request_json(base_url, path, method='GET', payload=None, token=None):
    url = f"{base_url.rstrip('/')}{path}"
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode('utf-8')
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='replace')
        raise RuntimeError(f'{method} {url} failed ({e.code}): {err_body}') from e


def login(base_url, username, password):
    resp = request_json(
        base_url,
        '/auth/login',
        method='POST',
        payload={'username': username, 'password': password},
    )
    token = resp.get('token')
    if not token:
        raise RuntimeError(f'Login did not return a token: {resp}')
    return token


DEMO_ALERTS = [
    {
        'resource': 'olt-metro-01.dc1',
        'event': 'OltDeviceDown',
        'environment': 'Production',
        'severity': 'critical',
        'service': ['FTTH-Access', 'Metro-PON'],
        'group': 'Access-Network',
        'value': 'UNREACHABLE',
        'text': 'OLT chassis unreachable via SNMP/ICMP; 384 ONTs offline',
        'tags': ['olt', 'fiber', 'noc-p1'],
        'origin': 'zabbix/noc-poller-01',
        'attributes': {'region': 'Metro-North', 'ponPorts': '16'},
    },
    {
        'resource': 'agg-sw-02.dc1:xe-0/0/12',
        'event': 'LinkDownFiberCut',
        'environment': 'Production',
        'severity': 'critical',
        'service': ['FTTH-Access', 'Backhaul'],
        'group': 'Transport',
        'value': 'LOS (-40.0 dBm)',
        'text': 'Port-down loss of signal detected on uplink trunk to olt-metro-01',
        'tags': ['fiber-cut', 'port-down', 'noc-p1'],
        'origin': 'librenms/noc-poller-01',
        'attributes': {'circuitId': 'CKT-88412', 'rxPower': '-40.0 dBm'},
    },
    {
        'resource': 'dwdm-mux-04.dc1:line-2',
        'event': 'OpticalRxLow',
        'environment': 'Production',
        'severity': 'major',
        'service': ['Backhaul'],
        'group': 'Optical',
        'value': '-29.4 dBm',
        'text': 'High optical attenuation on Metro-North ring span B',
        'tags': ['optical', 'fiber', 'noc-p1'],
        'origin': 'nagios/noc-poller-02',
        'attributes': {'span': 'Ring-North-B'},
    },
    {
        'resource': 'dist-sw-11.pop3:ge-0/1/4',
        'event': 'InterfaceErrorRateHigh',
        'environment': 'Production',
        'severity': 'warning',
        'service': ['Enterprise-LAN'],
        'group': 'Switching',
        'value': '4.8% CRC',
        'text': 'Switch port CRC input error rate exceeded 2% threshold',
        'tags': ['switch', 'crc-errors'],
        'origin': 'prometheus/noc-alertmanager',
        'attributes': {'vlan': '120'},
    },
    {
        'resource': 'core-rtr-01.dc1',
        'event': 'BgpPeerFlap',
        'environment': 'Production',
        'severity': 'major',
        'service': ['Core-Routing'],
        'group': 'Routing',
        'value': 'AS64512 Idle',
        'text': 'eBGP peer session 198.51.100.2 flapped 4 times in 5m',
        'tags': ['bgp', 'routing'],
        'origin': 'exabgp/monitor',
        'attributes': {'asn': '64512'},
    },
    {
        'resource': 'bras-stg-01.lab',
        'event': 'CpuUtilizationHigh',
        'environment': 'Development',
        'severity': 'minor',
        'service': ['Subscriber-Mgmt'],
        'group': 'Compute',
        'value': '88%',
        'text': 'Staging BRAS control-plane CPU utilization elevated during soak test',
        'tags': ['cpu', 'staging'],
        'origin': 'telegraf/lab',
        'attributes': {'cores': '16'},
    },
]


def main():
    parser = argparse.ArgumentParser(description='Seed demo NOC alerts and sample incident')
    parser.add_argument(
        '--url',
        default=os.environ.get('ALERTA_API_URL', 'http://localhost:8085/api'),
        help='Alerta API base URL (default: http://localhost:8085/api)',
    )
    parser.add_argument('--username', default=os.environ.get('ALERTA_USER', ''))
    parser.add_argument('--password', default=os.environ.get('ALERTA_PASSWORD', ''))
    args = parser.parse_args()

    if not args.username or not args.password:
        raise SystemExit('ALERTA_USER/--username and ALERTA_PASSWORD/--password are required')

    print(f'Authenticating to {args.url} as {args.username}...')
    token = login(args.url, args.username, args.password)

    created_alerts = []
    for item in DEMO_ALERTS:
        resp = request_json(args.url, '/alert', method='POST', payload=item, token=token)
        alert = resp.get('alert') or {}
        created_alerts.append(alert)
        print(f"Created alert {alert.get('id', '?')[:8]} | {item['severity']:8s} | {item['resource']} - {item['event']}")

    group_ids = [a['id'] for a in created_alerts[:3] if a.get('id')]
    if len(group_ids) == 3:
        inc_resp = request_json(
            args.url,
            '/incident',
            method='POST',
            payload={
                'title': 'Metro-North Fiber Cut & OLT-01 Outage',
                'severity': 'critical',
                'status': 'open',
                'assignee': args.username,
                'tags': ['fiber-cut', 'olt', 'noc-p1'],
                'alertIds': group_ids,
                'note': 'OTDR dispatched to Metro-North ring span B; field tech en route.',
            },
            token=token,
        )
        inc = inc_resp.get('incident') or {}
        print(f"Created sample incident {inc.get('id')} ({inc.get('alertCount')} alerts linked): {inc.get('title')}")
    else:
        print('Warning: fewer than 3 alert IDs returned; skipped sample incident creation.', file=sys.stderr)


if __name__ == '__main__':
    main()
