import unittest
from types import SimpleNamespace
from unittest.mock import patch

from alerta.utils.tag_matcher import (
    _compile_patterns,
    apply_tag_rules_to_alert,
    extract_canonical_hostname,
    invalidate_tag_matcher_cache,
    match_tags_for_alert,
    reapply_tag_rules,
)


def _make_alert(origin='', resource='', text='', group='High/Low', attributes=None, tags=None, alert_id='a1'):
    return SimpleNamespace(
        id=alert_id,
        origin=origin,
        resource=resource,
        text=text,
        group=group,
        attributes=attributes or {},
        tags=list(tags or []),
    )


class TagMatcherTestCase(unittest.TestCase):

    def setUp(self):
        invalidate_tag_matcher_cache()

    def tearDown(self):
        invalidate_tag_matcher_cache()

    def test_exact_match_prevents_dmart_false_positive(self):
        rules = [
            ('Delhi NCR', _compile_patterns(['DMART'])),
            ('Delhi East', _compile_patterns(['MAR', 'ART', 'DM', 'DMART-EAST'])),
        ]
        alert = _make_alert(origin='DMART', resource='DMART:XGigabitEthernet0/0/3')
        matched = match_tags_for_alert(alert, rules=rules)
        self.assertEqual(matched, ['Delhi NCR'])
        self.assertNotIn('Delhi East', matched)

    def test_exact_match_is_case_insensitive(self):
        rules = [
            ('Delhi NCR', _compile_patterns(['dmart'])),
        ]
        alert = _make_alert(origin='DMART', resource='DMART:XGigabitEthernet0/0/3')
        self.assertEqual(match_tags_for_alert(alert, rules=rules), ['Delhi NCR'])

        alert_lower = _make_alert(origin='dmart', resource='dmart:10GE1/0/1')
        self.assertEqual(match_tags_for_alert(alert_lower, rules=rules), ['Delhi NCR'])

    def test_exact_match_does_not_match_partial_prefix_or_ip_prefix(self):
        rules = [
            ('Delhi NCR', _compile_patterns(['DMART', '103.18.72.5'])),
        ]
        alert_ext = _make_alert(origin='DMART-EXT', resource='DMART-EXT:eth0')
        self.assertEqual(match_tags_for_alert(alert_ext, rules=rules), [])

        alert_ip = _make_alert(
            origin='snmp-trap',
            resource='olt-1',
            attributes={'sourceIp': '103.18.72.55'},
        )
        self.assertEqual(match_tags_for_alert(alert_ip, rules=rules), [])

    def test_explicit_wildcard_rules_still_match(self):
        rules = [
            ('Bihar North', _compile_patterns(['BIHAR-*', '103.18.72.*'])),
            ('Single Char', _compile_patterns(['OLT-?'])),
        ]
        self.assertEqual(
            match_tags_for_alert(_make_alert(origin='BIHAR-SARIF-L2', resource='BIHAR-SARIF-L2:GE0/1'), rules=rules),
            ['Bihar North'],
        )
        self.assertEqual(
            match_tags_for_alert(_make_alert(origin='snmp-trap', attributes={'sourceIp': '103.18.72.55'}), rules=rules),
            ['Bihar North'],
        )
        self.assertEqual(
            match_tags_for_alert(_make_alert(origin='OLT-1', resource='OLT-1:GPON0/1'), rules=rules),
            ['Single Char'],
        )
        self.assertEqual(
            match_tags_for_alert(_make_alert(origin='OLT-12', resource='OLT-12:GPON0/1'), rules=rules),
            [],
        )

    def test_canonical_hostname_falls_back_from_cacti_thold_poller(self):
        rules = [
            ('Delhi NCR', _compile_patterns(['DMART'])),
            ('Delhi East', _compile_patterns(['MAR', 'MART'])),
        ]
        alert = _make_alert(origin='cacti-thold-poller', resource='DMART:XGigabitEthernet0/0/3')
        self.assertEqual(extract_canonical_hostname(alert), 'DMART')
        self.assertEqual(match_tags_for_alert(alert, rules=rules), ['Delhi NCR'])

    def test_non_generic_origin_takes_precedence_over_resource(self):
        rules = [
            ('Delhi NCR', _compile_patterns(['DMART'])),
        ]
        alert = _make_alert(origin='OTHER-HOST', resource='DMART:XGigabitEthernet0/0/3')
        self.assertEqual(extract_canonical_hostname(alert), 'OTHER-HOST')
        self.assertEqual(match_tags_for_alert(alert, rules=rules), [])

    def test_delhi_ncr_devices_do_not_match_delhi_east_from_description_or_interface(self):
        rules = [
            ('Delhi NCR', _compile_patterns(['DECATHLON', 'OM-TOWER', 'MALAKPUR'])),
            ('Delhi East', _compile_patterns(['*NOIDA*', '10G-G-NOIDA-*', 'GIGABITETHERNET*', '10GE*'])),
        ]
        cases = [
            _make_alert(
                origin='cacti-thold-poller',
                resource='DECATHLON:GigabitEthernet0/0/11',
                text='Interface down: 10G-G-NOIDA-SECTOR-62 backbone link',
            ),
            _make_alert(
                origin='OM-TOWER',
                resource='OM-TOWER:XGigabitEthernet0/0/4',
                text='Link down towards 10G-G-NOIDA-CORE',
            ),
            _make_alert(
                origin='cacti-thold-poller',
                resource='MALAKPUR:10GE1/0/1',
                text='10G-G-NOIDA-EAST flapping',
                attributes={'cactiHost': '10G-G-NOIDA-EAST'},
            ),
        ]
        for alert in cases:
            matched = match_tags_for_alert(alert, rules=rules)
            self.assertEqual(matched, ['Delhi NCR'], msg=f'Unexpected tags for {alert.resource}: {matched}')
            self.assertNotIn('Delhi East', matched)

    def test_group_field_is_not_matched_as_hostname(self):
        rules = [
            ('Delhi East', _compile_patterns(['High/Low'])),
        ]
        alert = _make_alert(origin='DMART', resource='DMART:eth0', group='High/Low')
        self.assertEqual(match_tags_for_alert(alert, rules=rules), [])

    def test_apply_tag_rules_deduplicates_and_prunes_stale_managed(self):
        mock_defs = [
            SimpleNamespace(name='Delhi NCR', match_patterns=['DECATHLON', 'DMART']),
            SimpleNamespace(name='Delhi East', match_patterns=['*NOIDA*', 'MAR', 'ART', 'DM']),
        ]
        alert_dedup = _make_alert(
            origin='DMART',
            resource='DMART:XGigabitEthernet0/0/3',
            tags=['delhi ncr'],
        )
        with patch('alerta.utils.tag_matcher.db.get_tag_definitions', return_value=mock_defs):
            added = apply_tag_rules_to_alert(alert_dedup)
        self.assertEqual(added, [])
        self.assertEqual(alert_dedup.tags, ['delhi ncr'])

        alert_stale = _make_alert(
            origin='cacti-thold-poller',
            resource='DECATHLON:GigabitEthernet0/0/11',
            text='10G-G-NOIDA-SECTOR-62',
            tags=['manual-vip', 'Delhi East', 'Delhi NCR'],
        )
        with patch('alerta.utils.tag_matcher.db.get_tag_definitions', return_value=mock_defs):
            apply_tag_rules_to_alert(alert_stale, prune_managed=True)
        self.assertEqual(alert_stale.tags, ['manual-vip', 'Delhi NCR'])

    def test_reapply_tag_rules_prunes_stale_managed_tags_and_preserves_manual(self):
        mock_defs = [
            SimpleNamespace(name='Delhi NCR', match_patterns=['DECATHLON', 'OM-TOWER', 'MALAKPUR']),
            SimpleNamespace(name='Delhi East', match_patterns=['*NOIDA*', 'EAST-*']),
        ]
        mock_alerts = [
            _make_alert(
                alert_id='id-decathlon',
                origin='cacti-thold-poller',
                resource='DECATHLON:GigabitEthernet0/0/11',
                text='10G-G-NOIDA-S1',
                tags=['Delhi East', 'Delhi NCR'],
            ),
            _make_alert(
                alert_id='id-om-tower',
                origin='OM-TOWER',
                resource='OM-TOWER:XGigabitEthernet0/0/4',
                tags=['Delhi East', 'Delhi NCR', 'vip-link'],
            ),
            _make_alert(
                alert_id='id-malakpur',
                origin='cacti-thold-poller',
                resource='MALAKPUR:10GE1/0/1',
                tags=['Delhi NCR'],
            ),
        ]
        with patch('alerta.utils.tag_matcher.db.get_tag_definitions', return_value=mock_defs), \
             patch('alerta.utils.tag_matcher.db.get_alerts_for_tag_reapply', return_value=mock_alerts), \
             patch('alerta.utils.tag_matcher.db.replace_tags_on_alerts', return_value=2) as mock_replace:
            updated = reapply_tag_rules()

        self.assertEqual(updated, 2)
        mock_replace.assert_called_once_with([
            ('id-decathlon', ['Delhi NCR']),
            ('id-om-tower', ['vip-link', 'Delhi NCR']),
        ])


if __name__ == '__main__':
    unittest.main()
