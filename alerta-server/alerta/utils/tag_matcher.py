import fnmatch
import logging
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from alerta.app import db

logger = logging.getLogger('alerta.tag_matcher')

_CACHE_TTL_SECONDS = 5.0
_cache_lock = threading.Lock()
_cached_rules: List[Tuple[str, List[Tuple[str, bool]]]] = []
_cached_at: float = 0.0

_ATTRIBUTE_KEYS = (
    'ip',
    'sourceIp',
    'source_ip',
    'host',
    'hostname',
    'cactiHost',
    'device',
    'olt',
    'pop',
)


def invalidate_tag_matcher_cache() -> None:
    global _cached_rules, _cached_at
    with _cache_lock:
        _cached_rules = []
        _cached_at = 0.0


def _compile_patterns(patterns: Any) -> List[Tuple[str, bool]]:
    compiled: List[Tuple[str, bool]] = []
    if not patterns:
        return compiled
    for raw in patterns:
        if not isinstance(raw, str):
            continue
        pat = raw.strip().lower()
        if not pat:
            continue
        has_wildcard = ('*' in pat) or ('?' in pat)
        compiled.append((pat, has_wildcard))
    return compiled


def load_tag_rules(force: bool = False) -> List[Tuple[str, List[Tuple[str, bool]]]]:
    global _cached_rules, _cached_at
    now = time.monotonic()
    with _cache_lock:
        if not force and _cached_at and (now - _cached_at) < _CACHE_TTL_SECONDS:
            return list(_cached_rules)

    try:
        rows = db.get_tag_definitions() or []
    except Exception as e:
        logger.warning('Failed to load tag definitions for auto-tagging: %s', e)
        with _cache_lock:
            return list(_cached_rules)

    rules: List[Tuple[str, List[Tuple[str, bool]]]] = []
    for row in rows:
        name = getattr(row, 'name', None)
        raw_patterns = getattr(row, 'match_patterns', None) or []
        compiled = _compile_patterns(raw_patterns)
        if name and compiled:
            rules.append((name, compiled))

    with _cache_lock:
        _cached_rules = rules
        _cached_at = now
        return list(rules)


def _extract_candidates(alert: Any) -> List[str]:
    candidates: List[str] = []
    seen = set()

    def add(val: Any) -> None:
        if val is None:
            return
        if isinstance(val, (list, tuple, set)):
            for item in val:
                add(item)
            return
        s = str(val).strip()
        if not s:
            return
        low = s.lower()
        if low not in seen:
            seen.add(low)
            candidates.append(low)

    origin = getattr(alert, 'origin', None)
    resource = getattr(alert, 'resource', None)
    group = getattr(alert, 'group', None)
    attributes = getattr(alert, 'attributes', None)

    add(origin)
    add(resource)
    if isinstance(resource, str) and ':' in resource:
        add(resource.split(':', 1)[0])
    add(group)

    if isinstance(attributes, dict):
        for key in _ATTRIBUTE_KEYS:
            if key in attributes:
                add(attributes[key])

    return candidates


def _matches_patterns(candidates: List[str], patterns: List[Tuple[str, bool]]) -> bool:
    for candidate in candidates:
        for pat, has_wildcard in patterns:
            if has_wildcard:
                if fnmatch.fnmatchcase(candidate, pat):
                    return True
            else:
                if pat in candidate:
                    return True
    return False


def match_tags_for_alert(
    alert: Any,
    rules: Optional[List[Tuple[str, List[Tuple[str, bool]]]]] = None,
) -> List[str]:
    active_rules = load_tag_rules() if rules is None else rules
    if not active_rules:
        return []

    candidates = _extract_candidates(alert)
    if not candidates:
        return []

    matched: List[str] = []
    for tag_name, patterns in active_rules:
        if _matches_patterns(candidates, patterns):
            matched.append(tag_name)
    return matched


def apply_tag_rules_to_alert(alert: Any) -> List[str]:
    matched = match_tags_for_alert(alert)
    if not matched:
        return []

    existing = list(getattr(alert, 'tags', None) or [])
    existing_lower = {str(t).lower() for t in existing}
    added: List[str] = []

    for tag_name in matched:
        if tag_name.lower() not in existing_lower:
            existing.append(tag_name)
            existing_lower.add(tag_name.lower())
            added.append(tag_name)

    if added:
        alert.tags = existing
    return added


def reapply_tag_rules(only_tag_name: Optional[str] = None) -> int:
    rules = load_tag_rules(force=True)
    if only_tag_name:
        target = only_tag_name.lower()
        rules = [(name, pats) for name, pats in rules if name.lower() == target]

    if not rules:
        return 0

    rows = db.get_alerts_for_tag_reapply() or []
    updates: List[Tuple[str, List[str]]] = []

    for row in rows:
        matched = match_tags_for_alert(row, rules=rules)
        if not matched:
            continue
        existing_lower = {str(t).lower() for t in (getattr(row, 'tags', None) or [])}
        new_tags = [t for t in matched if t.lower() not in existing_lower]
        if new_tags:
            updates.append((row.id, new_tags))

    if not updates:
        return 0

    return db.append_tags_to_alerts(updates)
