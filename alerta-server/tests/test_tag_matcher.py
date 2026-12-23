import unittest
from types import SimpleNamespace
from unittest.mock import patch

from alerta.utils.tag_matcher import (
    _compile_patterns,
    apply_tag_rules_to_alert,
    invalidate_tag_matcher_cache,
    match_tags_for_alert,
)


def _make_alert(origin='', resource='', group='High/Low', attributes=None, tags=None):
    return SimpleNamespace(
        origin=origin,
        resource=resource,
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

    def test_resource_prefix_matches_when_origin_differs(self):
        rules = [
            ('Delhi NCR', _compile_patterns(['DMART'])),
            ('Delhi East', _compile_patterns(['MAR', 'MART'])),
        ]
        alert = _make_alert(origin='snmp-trap', resource='DMART:XGigabitEthernet0/0/3')
        self.assertEqual(match_tags_for_alert(alert, rules=rules), ['Delhi NCR'])

    def test_group_field_is_not_matched_as_hostname(self):
        rules = [
            ('Delhi East', _compile_patterns(['High/Low'])),
        ]
        alert = _make_alert(origin='DMART', resource='DMART:eth0', group='High/Low')
        self.assertEqual(match_tags_for_alert(alert, rules=rules), [])

    def test_apply_tag_rules_deduplicates(self):
        mock_defs = [
            SimpleNamespace(name='Delhi NCR', match_patterns=['DMART']),
            SimpleNamespace(name='Delhi East', match_patterns=['MAR', 'ART', 'DM']),
        ]
        alert = _make_alert(
            origin='DMART',
            resource='DMART:XGigabitEthernet0/0/3',
            tags=['delhi ncr'],
        )
        with patch('alerta.utils.tag_matcher.db.get_tag_definitions', return_value=mock_defs):
            added = apply_tag_rules_to_alert(alert)
        self.assertEqual(added, [])
        self.assertEqual(alert.tags, ['delhi ncr'])


if __name__ == '__main__':
    unittest.main()
