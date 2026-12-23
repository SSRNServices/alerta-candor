"""Unit tests for Cacti Thold Log HTML parsing, classification, timezone conversion, and Alerta payloads."""

import unittest
from datetime import datetime, timedelta
from unittest.mock import MagicMock

from poller import (
    AlertaClient,
    build_alerta_payload,
    classify_environment,
    classify_threshold_event,
    extract_csrf_token,
    is_login_page,
    map_severity,
    parse_thold_log_html,
)

SAMPLE_LOGIN_HTML = """
<html><body>
<form action="index.php" method="post">
  <input type="hidden" name="action" value="login" />
  <input type="hidden" name="__csrf_magic" value="sid:abc123def456" />
  <input type="text" name="login_username" />
  <input type="password" name="login_password" />
</form>
</body></html>
"""

SAMPLE_THOLD_LOG_HTML = """
<html><body>
<table class="cactiTable">
  <tr>
    <td>Host</td>
    <td>Threshold</td>
    <td>Time**</td>
    <td>Alarm Value</td>
    <td>Current Value</td>
    <td>Status</td>
    <td>Type</td>
    <td>Event Description</td>
  </tr>
  <tr>
    <td>40G-BISRAKH-POP</td>
    <td>Interface - Status [int_status] 40G-BISRAKH-POP - Status - 10GE1/0/2 - |query_ifAlias|</td>
    <td>2026-12-14 14:25:35</td>
    <td>N/A</td>
    <td>1</td>
    <td>Restoral</td>
    <td>High/Low</td>
    <td>PORT-UP: Interface - Status [int_status] 40G-BISRAKH-POP - Status - 10GE1/0/2 Restored</td>
  </tr>
  <tr>
    <td>40G-BISRAKH-POP</td>
    <td>Interface - Status [int_status] 40G-BISRAKH-POP - Status - 10GE1/0/2 - |query_ifAlias|</td>
    <td>2026-12-14 14:20:21</td>
    <td>1.5</td>
    <td>2</td>
    <td>Alarm</td>
    <td>High/Low</td>
    <td>PORT-DOWN: Interface - Status [int_status] 40G-BISRAKH-POP - Status - 10GE1/0/2 went above threshold</td>
  </tr>
  <tr>
    <td>OLT-ROHINI-01</td>
    <td>Device status - OLT-ROHINI-01 (10.227.42.18)</td>
    <td>2026-12-14 14:22:00</td>
    <td>1</td>
    <td>0</td>
    <td>Alarm</td>
    <td>High/Low</td>
    <td>DEVICE-DOWN: OLT-ROHINI-01 is UNREACHABLE via ICMP/SNMP</td>
  </tr>
  <tr>
    <td>OLT-ROHINI-01</td>
    <td>Device status - OLT-ROHINI-01 (10.227.42.18)</td>
    <td>2026-12-14 14:26:00</td>
    <td>1</td>
    <td>1</td>
    <td>Restoral</td>
    <td>High/Low</td>
    <td>HOST-UP: OLT-ROHINI-01 Restored to Normal</td>
  </tr>
</table>
</body></html>
"""


class PollerTests(unittest.TestCase):
    def test_login_detection_and_csrf(self):
        self.assertTrue(is_login_page(SAMPLE_LOGIN_HTML))
        self.assertEqual(extract_csrf_token(SAMPLE_LOGIN_HTML), 'sid:abc123def456')
        self.assertFalse(is_login_page(SAMPLE_THOLD_LOG_HTML))

    def test_device_vs_port_classification_and_restoral(self):
        self.assertEqual(
            classify_threshold_event('Device status - OLT-01', 'DEVICE-DOWN: unreachable'),
            ('critical', 'DeviceStatus'),
        )
        self.assertEqual(
            classify_threshold_event('OLT-01 Status', 'OLT-DOWN: host unreachable via ping'),
            ('critical', 'DeviceStatus'),
        )
        self.assertEqual(
            classify_threshold_event('Interface - Status [int_status] X - Status - 10GE1/0/2', 'PORT-DOWN'),
            ('major', 'InterfaceStatus'),
        )
        self.assertEqual(
            classify_threshold_event('Interface - Status [int_status] PLT-01 - Status - EPON0/1/1', 'PLT PON down'),
            ('major', 'PonStatus'),
        )
        self.assertEqual(
            classify_threshold_event('PLT-PON-02 GPON 0/1/2', 'GPON link down'),
            ('major', 'PonStatus'),
        )
        self.assertEqual(
            classify_threshold_event('L3 BGP Peer 10.10.10.1 [bgpPeerState]', 'BGP-DOWN: peer unreachable'),
            ('critical', 'BgpStatus'),
        )
        self.assertEqual(
            classify_threshold_event('CPU Utilization [cpu]', 'went above threshold'),
            ('warning', 'ThresholdBreach'),
        )
        self.assertEqual(classify_environment('PonStatus'), 'Last Mile')
        self.assertEqual(classify_environment('BgpStatus'), 'System')
        self.assertEqual(classify_environment('DeviceStatus'), 'Production')
        self.assertEqual(classify_environment('InterfaceStatus'), 'Production')

    def test_environment_routing_and_restoral_payloads(self):
        tz_offset = timedelta(hours=5, minutes=30)
        html = """
        <html><body>
        <table>
          <tr>
            <td>PLT-NOIDA-01</td>
            <td>Interface - Status [int_status] PLT-NOIDA-01 - Status - GPON0/1/3 - Client</td>
            <td>2026-12-14 15:00:00</td>
            <td>1</td>
            <td>2</td>
            <td>Alarm</td>
            <td>High/Low</td>
            <td>PLT PON down: GPON0/1/3 went down</td>
          </tr>
          <tr>
            <td>PLT-NOIDA-01</td>
            <td>Interface - Status [int_status] PLT-NOIDA-01 - Status - GPON0/1/3 - Client</td>
            <td>2026-12-14 15:05:00</td>
            <td>1</td>
            <td>1</td>
            <td>Restoral</td>
            <td>High/Low</td>
            <td>PLT PON UP: GPON0/1/3 restored</td>
          </tr>
          <tr>
            <td>OLT-CORE-02</td>
            <td>OLT-DOWN [icmp] OLT-CORE-02</td>
            <td>2026-12-14 15:01:00</td>
            <td>1</td>
            <td>0</td>
            <td>Alarm</td>
            <td>High/Low</td>
            <td>OLT Down: OLT-CORE-02 unreachable</td>
          </tr>
          <tr>
            <td>OLT-CORE-02</td>
            <td>OLT-DOWN [icmp] OLT-CORE-02</td>
            <td>2026-12-14 15:06:00</td>
            <td>1</td>
            <td>1</td>
            <td>Restoral</td>
            <td>High/Low</td>
            <td>OLT UP: OLT-CORE-02 restored</td>
          </tr>
          <tr>
            <td>BGP-RTR-01</td>
            <td>L3 BGP [bgpPeerState] 10.20.30.40</td>
            <td>2026-12-14 15:02:00</td>
            <td>6</td>
            <td>1</td>
            <td>Alarm</td>
            <td>High/Low</td>
            <td>BGP DOWN: L3 BGP session 10.20.30.40 Idle</td>
          </tr>
          <tr>
            <td>BGP-RTR-01</td>
            <td>L3 BGP [bgpPeerState] 10.20.30.40</td>
            <td>2026-12-14 15:07:00</td>
            <td>6</td>
            <td>6</td>
            <td>Restoral</td>
            <td>High/Low</td>
            <td>BGP UP: L3 BGP session 10.20.30.40 Established</td>
          </tr>
          <tr>
            <td>AGG-SW-01</td>
            <td>Interface - Status [int_status] AGG-SW-01 - Status - 10GE1/0/5 - Uplink</td>
            <td>2026-12-14 15:03:00</td>
            <td>1</td>
            <td>2</td>
            <td>Alarm</td>
            <td>High/Low</td>
            <td>PORT-DOWN: 10GE1/0/5 down</td>
          </tr>
          <tr>
            <td>AGG-SW-01</td>
            <td>Interface - Status [int_status] AGG-SW-01 - Status - 10GE1/0/5 - Uplink</td>
            <td>2026-12-14 15:08:00</td>
            <td>1</td>
            <td>1</td>
            <td>Restoral</td>
            <td>High/Low</td>
            <td>PORT-UP: 10GE1/0/5 restored</td>
          </tr>
        </table>
        </body></html>
        """
        entries = parse_thold_log_html(html, tz_offset)
        self.assertEqual(len(entries), 8)
        payloads = [build_alerta_payload(e) for e in entries]

        # 0: PLT PON Alarm -> Last Mile, major, PonStatus
        self.assertEqual(payloads[0]['environment'], 'Last Mile')
        self.assertEqual(payloads[0]['event'], 'PonStatus')
        self.assertEqual(payloads[0]['severity'], 'major')
        self.assertEqual(payloads[0]['resource'], 'PLT-NOIDA-01:GPON0/1/3')

        # 1: OLT Down Alarm -> Production, critical, DeviceStatus
        self.assertEqual(payloads[1]['environment'], 'Production')
        self.assertEqual(payloads[1]['event'], 'DeviceStatus')
        self.assertEqual(payloads[1]['severity'], 'critical')
        self.assertEqual(payloads[1]['resource'], 'OLT-CORE-02')

        # 2: L3 BGP Alarm -> System, critical, BgpStatus
        self.assertEqual(payloads[2]['environment'], 'System')
        self.assertEqual(payloads[2]['event'], 'BgpStatus')
        self.assertEqual(payloads[2]['severity'], 'critical')
        self.assertEqual(payloads[2]['resource'], 'BGP-RTR-01:L3 BGP [bgpPeerState] 10.20.30.40')

        # 3: PORT-DOWN Alarm -> Production, major, InterfaceStatus
        self.assertEqual(payloads[3]['environment'], 'Production')
        self.assertEqual(payloads[3]['event'], 'InterfaceStatus')
        self.assertEqual(payloads[3]['severity'], 'major')
        self.assertEqual(payloads[3]['resource'], 'AGG-SW-01:10GE1/0/5')

        # 4-7: Restorals match exact same environment + resource + event and severity='normal'
        self.assertEqual(
            (payloads[4]['environment'], payloads[4]['resource'], payloads[4]['event'], payloads[4]['severity']),
            ('Last Mile', payloads[0]['resource'], 'PonStatus', 'normal'),
        )
        self.assertEqual(
            (payloads[5]['environment'], payloads[5]['resource'], payloads[5]['event'], payloads[5]['severity']),
            ('Production', payloads[1]['resource'], 'DeviceStatus', 'normal'),
        )
        self.assertEqual(
            (payloads[6]['environment'], payloads[6]['resource'], payloads[6]['event'], payloads[6]['severity']),
            ('System', payloads[2]['resource'], 'BgpStatus', 'normal'),
        )
        self.assertEqual(
            (payloads[7]['environment'], payloads[7]['resource'], payloads[7]['event'], payloads[7]['severity']),
            ('Production', payloads[3]['resource'], 'InterfaceStatus', 'normal'),
        )

    def test_parse_thold_log_chronological_and_ist_to_utc(self):
        tz_offset = timedelta(hours=5, minutes=30)
        entries = parse_thold_log_html(SAMPLE_THOLD_LOG_HTML, tz_offset)
        self.assertEqual(len(entries), 4)

        # Port Down Alarm (major / InterfaceStatus)
        port_alarm = build_alerta_payload(entries[0])
        self.assertEqual(port_alarm['resource'], '40G-BISRAKH-POP:10GE1/0/2')
        self.assertEqual(port_alarm['event'], 'InterfaceStatus')
        self.assertEqual(port_alarm['severity'], 'major')
        self.assertEqual(port_alarm['origin'], '40G-BISRAKH-POP')
        self.assertEqual(port_alarm['tags'], [])
        self.assertEqual(port_alarm['attributes']['cactiStatus'], 'Alarm')
        self.assertEqual(port_alarm['attributes']['sourcePoller'], 'cacti-thold-poller')
        self.assertEqual(port_alarm['createTime'], '2026-12-14T08:50:21.000Z')

        # Device Down Alarm (critical / DeviceStatus)
        dev_alarm = build_alerta_payload(entries[1])
        self.assertEqual(dev_alarm['resource'], 'OLT-ROHINI-01')
        self.assertEqual(dev_alarm['event'], 'DeviceStatus')
        self.assertEqual(dev_alarm['severity'], 'critical')
        self.assertEqual(dev_alarm['origin'], 'OLT-ROHINI-01')
        self.assertEqual(dev_alarm['tags'], [])
        self.assertEqual(dev_alarm['attributes']['cactiStatus'], 'Alarm')
        self.assertEqual(dev_alarm['attributes']['sourcePoller'], 'cacti-thold-poller')

        # Port Restoral (normal / InterfaceStatus)
        port_restoral = build_alerta_payload(entries[2])
        self.assertEqual(port_restoral['resource'], '40G-BISRAKH-POP:10GE1/0/2')
        self.assertEqual(port_restoral['event'], 'InterfaceStatus')
        self.assertEqual(port_restoral['severity'], 'normal')
        self.assertEqual(port_restoral['origin'], '40G-BISRAKH-POP')
        self.assertEqual(port_restoral['tags'], [])
        self.assertEqual(port_restoral['attributes']['cactiStatus'], 'Restoral')

        # Device Restoral (normal / DeviceStatus)
        dev_restoral = build_alerta_payload(entries[3])
        self.assertEqual(dev_restoral['resource'], 'OLT-ROHINI-01')
        self.assertEqual(dev_restoral['event'], 'DeviceStatus')
        self.assertEqual(dev_restoral['severity'], 'normal')
        self.assertEqual(dev_restoral['origin'], 'OLT-ROHINI-01')
        self.assertEqual(dev_restoral['tags'], [])
        self.assertEqual(dev_restoral['attributes']['cactiStatus'], 'Restoral')

    def test_no_hardcoded_cacti_tags_in_alert_payload(self):
        for status in ('Alarm', 'Restoral', 'Warning'):
            payload = build_alerta_payload({
                'host': 'BIHAR-SARIF-L2',
                'threshold': 'Interface - Status',
                'status': status,
                'utc_time': datetime(2026, 12, 14, 10, 0, 0),
            })
            self.assertEqual(payload['tags'], [])
            self.assertNotIn('cacti', payload['tags'])
            self.assertNotIn('thold', payload['tags'])
            self.assertFalse(any(t.startswith('cacti_status:') for t in payload['tags']))
            self.assertEqual(payload['attributes']['cactiStatus'], status)

    def test_origin_falls_back_when_host_empty(self):
        # 1. Empty host in HTML table row extracts hostname from threshold string
        html = """
        <html><body><table>
          <tr>
            <td></td>
            <td>Interface - Status [int_status] SK-BROADBAND - Status - GigabitEthernet0/0/2 - VLAN-367</td>
            <td>2026-12-14 14:20:00</td>
            <td>1.5</td>
            <td>2</td>
            <td>Alarm</td>
            <td>High/Low</td>
            <td>PORT-DOWN: SK-BROADBAND GigabitEthernet0/0/2</td>
          </tr>
        </table></body></html>
        """
        entries = parse_thold_log_html(html, timedelta(hours=5, minutes=30))
        self.assertEqual(len(entries), 1)
        iface_payload = build_alerta_payload(entries[0])
        self.assertEqual(iface_payload['origin'], 'SK-BROADBAND')
        self.assertEqual(iface_payload['resource'], 'SK-BROADBAND:GigabitEthernet0/0/2')
        self.assertEqual(iface_payload['attributes']['cactiHost'], 'SK-BROADBAND')
        self.assertEqual(iface_payload['attributes']['sourcePoller'], 'cacti-thold-poller')

        # 2. Poller-name host falls back to resource prefix or threshold host
        res_payload = build_alerta_payload({
            'host': 'cacti-thold-poller',
            'resource': 'SK-BROADBAND:GigabitEthernet0/0/5',
            'threshold': 'CPU Utilization',
            'status': 'Alarm',
            'utc_time': datetime(2026, 12, 14, 10, 0, 0),
        })
        self.assertEqual(res_payload['origin'], 'SK-BROADBAND')
        self.assertNotEqual(res_payload['origin'], 'cacti-thold-poller')

        # 3. Unparseable host falls back to 'unknown-host', never 'cacti-thold-poller'
        unknown_payload = build_alerta_payload({
            'host': '   ',
            'threshold': 'CPU Utilization',
            'status': 'Alarm',
            'utc_time': datetime(2026, 12, 14, 10, 0, 0),
        })
        self.assertEqual(unknown_payload['origin'], 'unknown-host')
        self.assertEqual(unknown_payload['attributes']['cactiHost'], 'unknown-host')
        self.assertEqual(unknown_payload['attributes']['sourcePoller'], 'cacti-thold-poller')

    def test_severity_mapping(self):
        self.assertEqual(map_severity('Alarm', alarm_severity='critical'), 'critical')
        self.assertEqual(map_severity('Alarm', alarm_severity='major'), 'major')
        self.assertEqual(map_severity('Warning', alarm_severity='major'), 'warning')
        self.assertEqual(map_severity('Restoral', alarm_severity='critical'), 'normal')

    def test_post_heartbeat_uses_cacti_poller_origin(self):
        client = AlertaClient('http://alerta-api:8080/api', 'test-key', '', '')
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {'status': 'ok', 'id': 'hb-1'}
        client.session.post = MagicMock(return_value=mock_resp)

        res = client.post_heartbeat(origin='cacti-poller', timeout=300)
        self.assertEqual(res['status'], 'ok')
        client.session.post.assert_called_once()
        call_args = client.session.post.call_args
        self.assertEqual(call_args.args[0], 'http://alerta-api:8080/api/heartbeat')
        self.assertEqual(call_args.kwargs['json']['origin'], 'cacti-poller')
        self.assertEqual(call_args.kwargs['headers'], {'Authorization': 'Key test-key'})


if __name__ == '__main__':
    unittest.main()
