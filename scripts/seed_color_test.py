#!/usr/bin/env python3
"""Post 4 color-coding verification alerts (2 Device Down critical + 2 Port Down major)."""

import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path


def load_dotenv(path: Path) -> dict:
    env = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


TEST_ALERTS = [
    {
        'origin': 'TEST-OLT-ROHINI-01',
        'resource': 'Device status - OLT TEST-OLT-ROHINI-01 (10.227.42.18)',
        'event': 'DeviceStatus',
        'environment': 'Production',
        'severity': 'critical',
        'service': ['Cacti', 'Thold'],
        'group': 'Device-Outage',
        'value': '0',
        'text': 'DEVICE-DOWN: OLT TEST-OLT-ROHINI-01 is UNREACHABLE via ICMP/SNMP',
        'tags': ['test', 'device-down'],
    },
    {
        'origin': 'TEST-CORE-SW-DWARKA',
        'resource': 'Device status - CORE-SW TEST-CORE-SW-DWARKA',
        'event': 'DeviceStatus',
        'environment': 'Production',
        'severity': 'critical',
        'service': ['Cacti', 'Thold'],
        'group': 'Device-Outage',
        'value': '0',
        'text': 'DEVICE-DOWN: Host TEST-CORE-SW-DWARKA went down',
        'tags': ['test', 'device-down'],
    },
    {
        'origin': 'TEST-PRAGATI-MARKET',
        'resource': 'Interface - Status [int_status] TEST-PRAGATI-MARKET - Status - GigabitEthernet0/0/10',
        'event': 'InterfaceStatus',
        'environment': 'Production',
        'severity': 'major',
        'service': ['Cacti', 'Thold'],
        'group': 'Interface-Outage',
        'value': '2',
        'text': 'PORT-DOWN: Interface GigabitEthernet0/0/10 went down',
        'tags': ['test', 'port-down'],
    },
    {
        'origin': 'TEST-40G-BISRAKH-POP',
        'resource': 'Interface - Status [int_status] TEST-40G-BISRAKH-POP - Status - 10GE1/0/2',
        'event': 'InterfaceStatus',
        'environment': 'Production',
        'severity': 'major',
        'service': ['Cacti', 'Thold'],
        'group': 'Interface-Outage',
        'value': '2',
        'text': 'PORT-DOWN: Interface 10GE1/0/2 went down',
        'tags': ['test', 'port-down'],
    },
]


def main():
    dotenv = load_dotenv(Path(__file__).resolve().parent.parent / '.env')
    default_api_url = os.environ.get('ALERTA_API_URL') or dotenv.get('ALERTA_API_URL') or 'http://localhost:8085/api'
    default_endpoint = default_api_url.rstrip('/') + '/alert'
    default_key = os.environ.get('ALERTA_API_KEY') or dotenv.get('ALERTA_API_KEY') or ''

    parser = argparse.ArgumentParser(description='Seed 4 Device Down & Port Down color test alerts')
    parser.add_argument('--url', default=default_endpoint, help='Alerta /alert endpoint URL')
    parser.add_argument('--api-key', default=default_key, help='Alerta API Key')
    args = parser.parse_args()

    if not args.api_key:
        raise SystemExit('ALERTA_API_KEY is required (set in .env or --api-key)')

    for item in TEST_ALERTS:
        req = urllib.request.Request(
            args.url,
            data=json.dumps(item).encode('utf-8'),
            headers={
                'Content-Type': 'application/json',
                'Authorization': f'Key {args.api_key}',
            },
            method='POST',
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = json.loads(resp.read().decode('utf-8'))
                alert = body.get('alert') or {}
                print(
                    f"HTTP {resp.status} | {alert.get('id', '?')[:8]} | "
                    f"{alert.get('severity'):8s} | {alert.get('event'):15s} | {alert.get('resource')}"
                )
        except urllib.error.HTTPError as e:
            err = e.read().decode('utf-8', errors='replace')
            raise SystemExit(f'POST {args.url} failed ({e.code}): {err}') from e


if __name__ == '__main__':
    main()
