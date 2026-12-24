import fnmatch
import logging
import threading
import time
from typing import Any, List, Optional, Set, Tuple

from alerta.app import db

logger = logging.getLogger('alerta.tag_matcher')

_CACHE_TTL_SECONDS = 5.0
_cache_lock = threading.Lock()
_cached_rules: List[Tuple[str, List[Tuple[str, bool]]]] = []
_cached_at: float = 0.0

_GENERIC_ORIGINS = {
    'cacti-thold-poller',
}

_IP_ATTRIBUTE_KEYS = (
    'ip',
    'sourceIp',
    'source_ip',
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
        pat = raw.strip().upper()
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


def get_managed_tag_names(
    rules: Optional[List[Tuple[str, List[Tuple[str, bool]]]]] = None,
    force: bool = False,
) -> Set[str]:
    active_rules = load_tag_rules(force=force) if rules is None else rules
    return {name.lower() for name, patterns in active_rules if name and patterns}


def extract_canonical_hostname(alert: Any) -> str:
    """Return the single canonical device hostname for an alert.

    Uses alert.origin when present and not a generic poller name; otherwise
    extracts the host prefix before ':' from alert.resource.
    Never inspects alert.text or interface suffixes after ':'.
    """
    origin = str(getattr(alert, 'origin', None) or '').strip()
    if origin and origin.lower() not in _GENERIC_ORIGINS:
        return origin

    resource = str(getattr(alert, 'resource', None) or '').strip()
    if resource:
        if ':' in resource:
            return resource.split(':', 1)[0].strip()
        return resource

    return ''


def _extract_candidates(alert: Any) -> List[str]:
    candidates: List[str] = []
    seen: Set[str] = set()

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
        upper = s.upper()
        if upper not in seen:
            seen.add(upper)
            candidates.append(upper)

    hostname = extract_canonical_hostname(alert)
    add(hostname)

    # Also allow matching optional IP attributes for IP/wildcard rules
    attributes = getattr(alert, 'attributes', None)
    if isinstance(attributes, dict):
        for key in _IP_ATTRIBUTE_KEYS:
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
                if candidate == pat:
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


def reconcile_tags(
    existing_tags: Any,
    matched_tags: List[str],
    managed_names_lower: Set[str],
    preserve_existing_casing: bool = False,
) -> List[str]:
    """Preserve non-managed manual tags and replace managed tags with fresh matches."""
    existing = list(existing_tags or [])
    result: List[str] = []
    seen_lower: Set[str] = set()

    matched_lower = {t.lower() for t in matched_tags}

    for tag in existing:
        if tag is None:
            continue
        tag_str = str(tag)
        low = tag_str.lower()
        if low in managed_names_lower:
            # Drop stale managed tags; keep matched tag casing only if requested
            if preserve_existing_casing and low in matched_lower and low not in seen_lower:
                result.append(tag_str)
                seen_lower.add(low)
            continue
        if low not in seen_lower:
            result.append(tag_str)
            seen_lower.add(low)

    for tag_name in matched_tags:
        low = tag_name.lower()
        if low not in seen_lower:
            result.append(tag_name)
            seen_lower.add(low)

    return result


def apply_tag_rules_to_alert(alert: Any, prune_managed: bool = True) -> List[str]:
    rules = load_tag_rules()
    if not rules:
        return []

    matched = match_tags_for_alert(alert, rules=rules)
    existing = list(getattr(alert, 'tags', None) or [])
    existing_lower = {str(t).lower() for t in existing}

    if prune_managed:
        managed_lower = get_managed_tag_names(rules=rules)
        reconciled = reconcile_tags(
            existing_tags=existing,
            matched_tags=matched,
            managed_names_lower=managed_lower,
            preserve_existing_casing=True,
        )
        added = [t for t in reconciled if t.lower() not in existing_lower]
        if reconciled != existing:
            alert.tags = reconciled
        return added

    added = []
    for tag_name in matched:
        if tag_name.lower() not in existing_lower:
            existing.append(tag_name)
            existing_lower.add(tag_name.lower())
            added.append(tag_name)

    if added:
        alert.tags = existing
    return added


def reapply_tag_rules(only_tag_name: Optional[str] = None) -> int:
    all_rules = load_tag_rules(force=True)
    if only_tag_name:
        target = only_tag_name.lower()
        target_rules = [(name, pats) for name, pats in all_rules if name.lower() == target]
        managed_lower = {target}
    else:
        target_rules = all_rules
        managed_lower = get_managed_tag_names(rules=all_rules)

    rows = db.get_alerts_for_tag_reapply() or []
    updates: List[Tuple[str, List[str]]] = []

    for row in rows:
        existing = list(getattr(row, 'tags', None) or [])
        matched = match_tags_for_alert(row, rules=target_rules)
        new_tags = reconcile_tags(
            existing_tags=existing,
            matched_tags=matched,
            managed_names_lower=managed_lower,
            preserve_existing_casing=False,
        )
        if new_tags != existing:
            updates.append((row.id, new_tags))

    if not updates:
        return 0

    return db.replace_tags_on_alerts(updates)
