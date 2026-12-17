#!/usr/bin/env python3
"""SNMPv1/v2c Trap receiver that classifies OLT/PON traps and forwards them to Alerta."""

import asyncio
import logging
import os
import re
import signal
import sys
from typing import Any, Dict, List, Optional, Tuple

import requests
from pysnmp.carrier.asyncio.dgram import udp
from pysnmp.entity import config, engine
from pysnmp.entity.rfc3413 import ntfrcv

logging.basicConfig(
    level=os.environ.get('LOG_LEVEL', 'INFO').upper(),
    format='%(asctime)s [%(levelname)s] snmp-trap-receiver: %(message)s',
)
LOG = logging.getLogger('snmp-trap-receiver')

SNMPV2_COLD_START_OID = '1.3.6.1.6.3.1.1.5.1'
SNMPV2_LINK_DOWN_OID = '1.3.6.1.6.3.1.1.5.3'
SNMPV2_LINK_UP_OID = '1.3.6.1.6.3.1.1.5.4'

RECOVERY_RE = re.compile(r'(?:RESTORE|CLEAR|LINKUP|\bUP\b|_UP\b|-UP\b)')
PON_IF_RE = re.compile(r'\b((?:G?E?PON)\s*[-_]?\s*\d+(?:/\d+)*)\b', re.IGNORECASE)


class GuardedUdpTransport(udp.UdpTransport):
    """Drop empty or non-ASN.1-SEQUENCE UDP datagrams before pysnmp BER decoding."""

    def datagram_received(self, datagram: bytes, transport_address: Any) -> None:
        if not datagram or datagram[0] != 0x30:
            host = transport_address[0] if isinstance(transport_address, tuple) and len(transport_address) >= 1 else 'unknown'
            port = transport_address[1] if isinstance(transport_address, tuple) and len(transport_address) >= 2 else '?'
            size = len(datagram) if datagram else 0
            LOG.warning('Ignoring non-SNMP packet from %s:%s (%d bytes)', host, port, size)
            return
        super().datagram_received(datagram, transport_address)


def load_config() -> Dict[str, Any]:
    return {
        'alerta_api_url': os.environ.get('ALERTA_API_URL', 'http://alerta-api:8080/api').strip().rstrip('/'),
        'alerta_api_key': os.environ.get('ALERTA_API_KEY', '').strip(),
        'snmp_community': os.environ.get('SNMP_COMMUNITY', 'public').strip() or 'public',
        'snmp_trap_port': int(os.environ.get('SNMP_TRAP_PORT', '162')),
        'heartbeat_interval': max(10, int(os.environ.get('HEARTBEAT_INTERVAL', '60'))),
    }


def classify_trap(text: str) -> Tuple[str, str, str, str]:
    """Return (environment, event, severity, value) from formatted trap text."""
    upper = (text or '').upper()
    if SNMPV2_LINK_UP_OID in upper:
        upper = f'{upper} LINKUP'
    if SNMPV2_LINK_DOWN_OID in upper:
        upper = f'{upper} LINKDOWN'
    if SNMPV2_COLD_START_OID in upper:
        upper = f'{upper} COLDBOOT'

    has_down_or_los = 'DOWN' in upper or 'LOS' in upper
    is_recovery = bool(RECOVERY_RE.search(upper)) and not has_down_or_los
    is_pon = any(kw in upper for kw in ('PON', 'LOS', 'DYING'))

    if is_recovery:
        if is_pon:
            return 'Last Mile', 'PonStatus', 'normal', 'UP'
        return 'Production', 'DeviceStatus', 'normal', 'UP'

    if is_pon:
        return 'Last Mile', 'PonStatus', 'major', 'DOWN'

    if any(kw in upper for kw in ('OLT', 'DOWN', 'UNREACHABLE', 'COLDBOOT', 'LINKDOWN')):
        return 'Production', 'DeviceStatus', 'critical', 'DOWN'

    return 'Production', 'SnmpTrap', 'warning', 'TRAP'


def extract_resource(sender_ip: str, event: str, text: str) -> str:
    """Derive a stable Alerta resource so alarms and recoveries correlate cleanly."""
    if event == 'PonStatus':
        match = PON_IF_RE.search(text or '')
        if match:
            pon_if = re.sub(r'\s+', '', match.group(1)).upper()
            return f'{sender_ip}:{pon_if}'
    return sender_ip


def build_alerta_payload(sender_ip: str, var_binds: List[Tuple[str, str]]) -> Dict[str, Any]:
    summary = '; '.join(f'{oid}={val}' for oid, val in var_binds)
    environment, event, severity, value = classify_trap(summary)
    resource = extract_resource(sender_ip, event, summary)

    return {
        'environment': environment,
        'service': ['OLT-SNMP'],
        'resource': resource,
        'event': event,
        'severity': severity,
        'value': value,
        'text': summary[:500] if summary else f'SNMP trap received from {sender_ip}',
        'origin': f'OLT-{sender_ip}',
    }


def post_to_alerta(
    session: requests.Session,
    cfg: Dict[str, Any],
    endpoint: str,
    payload: Dict[str, Any],
) -> requests.Response:
    url = f"{cfg['alerta_api_url']}/{endpoint.lstrip('/')}"
    headers = {'Content-Type': 'application/json'}
    if cfg['alerta_api_key']:
        headers['Authorization'] = f"Key {cfg['alerta_api_key']}"
    return session.post(url, json=payload, headers=headers, timeout=10)


async def handle_trap(
    session: requests.Session,
    cfg: Dict[str, Any],
    sender_ip: str,
    var_binds: List[Tuple[str, str]],
) -> None:
    payload = build_alerta_payload(sender_ip, var_binds)
    try:
        resp = await asyncio.to_thread(post_to_alerta, session, cfg, 'alert', payload)
        if 200 <= resp.status_code < 300:
            LOG.info(
                '[%s] -> %s/%s/%s HTTP %s',
                sender_ip,
                payload['environment'],
                payload['event'],
                payload['severity'],
                resp.status_code,
            )
        else:
            LOG.error(
                '[%s] -> %s/%s/%s HTTP %s: %s',
                sender_ip,
                payload['environment'],
                payload['event'],
                payload['severity'],
                resp.status_code,
                resp.text,
            )
    except Exception as exc:
        LOG.error(
            '[%s] -> %s/%s/%s request failed: %s',
            sender_ip,
            payload['environment'],
            payload['event'],
            payload['severity'],
            exc,
        )


async def heartbeat_loop(session: requests.Session, cfg: Dict[str, Any], stop_event: asyncio.Event) -> None:
    interval = cfg['heartbeat_interval']
    timeout = max(interval * 3, 180)
    while not stop_event.is_set():
        hb_payload = {
            'origin': 'snmp-trap-receiver',
            'timeout': timeout,
            'tags': ['snmp', 'trap'],
        }
        try:
            resp = await asyncio.to_thread(post_to_alerta, session, cfg, 'heartbeat', hb_payload)
            if 200 <= resp.status_code < 300:
                LOG.debug('Heartbeat posted (origin=snmp-trap-receiver) HTTP %s', resp.status_code)
            else:
                LOG.warning('Heartbeat failed HTTP %s: %s', resp.status_code, resp.text)
        except Exception as exc:
            LOG.warning('Heartbeat error: %s', exc)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue


async def run_receiver(cfg: Dict[str, Any]) -> None:
    session = requests.Session()
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def loop_exception_handler(_loop: asyncio.AbstractEventLoop, context: Dict[str, Any]) -> None:
        exc = context.get('exception')
        msg = context.get('message') or 'Unhandled asyncio error'
        if exc is not None:
            LOG.warning('Dropping malformed SNMP packet or async error (%s: %s)', type(exc).__name__, exc)
        else:
            LOG.warning('Asyncio loop warning: %s', msg)

    loop.set_exception_handler(loop_exception_handler)

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    snmp_engine = engine.SnmpEngine()
    listen_addr = ('0.0.0.0', cfg['snmp_trap_port'])

    config.add_transport(
        snmp_engine,
        udp.DOMAIN_NAME,
        GuardedUdpTransport().open_server_mode(listen_addr),
    )
    config.add_v1_system(snmp_engine, 'trap-area', cfg['snmp_community'])

    def on_trap(
        cb_engine: engine.SnmpEngine,
        state_reference: Any,
        context_engine_id: Any,
        context_name: Any,
        var_binds: Any,
        cb_ctx: Any,
    ) -> None:
        sender_ip = 'unknown'
        try:
            exec_ctx = cb_engine.observer.get_execution_context('rfc3412.receiveMessage:request')
            transport_addr = exec_ctx.get('transportAddress')
            if transport_addr:
                sender_ip = str(transport_addr[0])
        except Exception as exc:
            LOG.warning('Failed to read sender IP from execution context: %s', exc)

        formatted_binds = [(oid.prettyPrint(), val.prettyPrint()) for oid, val in var_binds]
        loop.create_task(handle_trap(session, cfg, sender_ip, formatted_binds))

    ntfrcv.NotificationReceiver(snmp_engine, on_trap)
    snmp_engine.transport_dispatcher.job_started(1)

    LOG.info(
        'Listening for SNMPv1/v2c traps on %s:%s (community=%s, alerta=%s)',
        listen_addr[0],
        listen_addr[1],
        cfg['snmp_community'],
        cfg['alerta_api_url'],
    )

    hb_task = asyncio.create_task(heartbeat_loop(session, cfg, stop_event))
    try:
        await stop_event.wait()
    finally:
        hb_task.cancel()
        try:
            await hb_task
        except asyncio.CancelledError:
            pass
        snmp_engine.transport_dispatcher.close_dispatcher()
        session.close()


def main() -> int:
    cfg = load_config()
    if not cfg['alerta_api_key']:
        LOG.warning('ALERTA_API_KEY is empty; requests to %s may fail with 401', cfg['alerta_api_url'])
    asyncio.run(run_receiver(cfg))
    return 0


if __name__ == '__main__':
    sys.exit(main())
