import re
from urllib.parse import unquote

from flask import current_app, g, jsonify, request
from flask_cors import cross_origin

from alerta.app import db, qb
from alerta.auth.decorators import permission
from alerta.exceptions import ApiError
from alerta.models.alert import Alert
from alerta.models.enums import Scope
from alerta.utils.audit import write_audit_trail
from alerta.utils.format import DateTime
from alerta.utils.response import jsonp
from alerta.utils.tag_matcher import invalidate_tag_matcher_cache, reapply_tag_rules

from . import api

DEFAULT_TAG_COLOR = '#64748B'
HEX_COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')


def _validate_name(raw_name):
    if not isinstance(raw_name, str):
        raise ApiError("Tag 'name' must be a string", 400)
    name = raw_name.strip()
    if not name:
        raise ApiError("Tag 'name' is required", 400)
    if len(name) > 100:
        raise ApiError("Tag 'name' must be 100 characters or fewer", 400)
    return name


def _validate_description(raw_description):
    if raw_description is None:
        return ''
    if not isinstance(raw_description, str):
        raise ApiError("Tag 'description' must be a string", 400)
    desc = raw_description.strip()
    if len(desc) > 500:
        raise ApiError("Tag 'description' must be 500 characters or fewer", 400)
    return desc


def _validate_color(raw_color):
    if raw_color is None or raw_color == '':
        return DEFAULT_TAG_COLOR
    if not isinstance(raw_color, str):
        raise ApiError("Tag 'color' must be a hex color string (e.g. #64748B)", 400)
    color = raw_color.strip()
    if not HEX_COLOR_RE.match(color):
        raise ApiError("Tag 'color' must be a valid 6-digit hex color (e.g. #64748B)", 400)
    return color.upper()


def _validate_match_patterns(raw_patterns):
    if raw_patterns is None:
        return []
    if not isinstance(raw_patterns, list):
        raise ApiError("Tag 'matchPatterns' must be a list of strings", 400)
    cleaned = []
    seen = set()
    for item in raw_patterns:
        if not isinstance(item, str):
            raise ApiError("Each entry in 'matchPatterns' must be a string", 400)
        pat = item.strip()
        if not pat:
            continue
        if len(pat) > 120:
            raise ApiError("Each pattern in 'matchPatterns' must be 120 characters or fewer", 400)
        key = pat.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(pat)
    if len(cleaned) > 200:
        raise ApiError("A tag can have at most 200 match patterns", 400)
    return cleaned


def _serialize_tag(row, count=0):
    if not row:
        return None
    updated_at = getattr(row, 'updated_at', None)
    created_at = getattr(row, 'created_at', None)
    patterns = list(getattr(row, 'match_patterns', None) or [])
    return {
        'id': str(row.id) if getattr(row, 'id', None) else None,
        'name': row.name,
        'description': row.description or '',
        'color': row.color or DEFAULT_TAG_COLOR,
        'matchPatterns': patterns,
        'count': int(count or 0),
        'managed': True,
        'createdAt': DateTime.iso8601(created_at) if created_at else None,
        'updatedAt': DateTime.iso8601(updated_at) if updated_at else None,
    }


def _get_live_tag_counts():
    query = qb.alerts.from_params(request.args, customers=g.get('customers', None))
    alert_tags = Alert.get_tags(query) or []
    counts = {}
    canonical_names = {}
    for entry in alert_tags:
        tag_name = entry.get('tag')
        if not tag_name:
            continue
        key = tag_name.lower()
        counts[key] = counts.get(key, 0) + int(entry.get('count') or 0)
        canonical_names.setdefault(key, tag_name)
    return counts, canonical_names


@api.route('/tags', methods=['OPTIONS', 'GET'])
@cross_origin()
@permission(Scope.read_alerts)
@jsonp
def list_managed_tags():
    definitions = db.get_tag_definitions() or []
    counts, canonical_names = _get_live_tag_counts()

    merged = []
    seen = set()

    for row in definitions:
        key = row.name.lower()
        seen.add(key)
        merged.append(_serialize_tag(row, count=counts.get(key, 0)))

    for key, count in counts.items():
        if key in seen:
            continue
        merged.append({
            'id': None,
            'name': canonical_names[key],
            'description': '',
            'color': DEFAULT_TAG_COLOR,
            'matchPatterns': [],
            'count': int(count),
            'managed': False,
            'createdAt': None,
            'updatedAt': None,
        })

    merged.sort(key=lambda t: (t['name'] or '').lower())
    return jsonify(status='ok', tags=merged, total=len(merged))


@api.route('/tags/reapply', methods=['OPTIONS', 'POST'])
@cross_origin()
@permission(Scope.write_alerts)
@jsonp
def reapply_managed_tag_rules():
    updated_alerts = reapply_tag_rules()
    write_audit_trail.send(
        current_app._get_current_object(),
        event='tags-reapplied',
        message=f'Re-applied tag match rules across existing alerts ({updated_alerts} updated)',
        user=getattr(g, 'login', None) or 'unknown',
        customers=getattr(g, 'customers', []),
        scopes=getattr(g, 'scopes', []),
        resource_id='tags',
        type='tag',
        request=request,
    )
    return jsonify(status='ok', updatedAlerts=updated_alerts)


@api.route('/tag', methods=['OPTIONS', 'POST'])
@api.route('/tags', methods=['POST'])
@cross_origin()
@permission(Scope.write_alerts)
@jsonp
def create_managed_tag():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        raise ApiError('must supply JSON payload', 400)

    name = _validate_name(data.get('name'))
    description = _validate_description(data.get('description', ''))
    color = _validate_color(data.get('color', DEFAULT_TAG_COLOR))
    match_patterns = _validate_match_patterns(data.get('matchPatterns', []))
    apply_to_existing = bool(data.get('applyToExisting', True))

    existing = db.get_tag_definition(name)
    if existing:
        raise ApiError(f"Tag '{existing.name}' already exists", 409)

    row = db.create_tag_definition(
        name=name,
        description=description,
        color=color,
        match_patterns=match_patterns,
    )
    invalidate_tag_matcher_cache()

    updated_alerts = 0
    if apply_to_existing and match_patterns:
        updated_alerts = reapply_tag_rules(only_tag_name=row.name)

    counts, _ = _get_live_tag_counts()

    write_audit_trail.send(
        current_app._get_current_object(),
        event='tag-created',
        message=f'Created tag {name}',
        user=getattr(g, 'login', None) or 'unknown',
        customers=getattr(g, 'customers', []),
        scopes=getattr(g, 'scopes', []),
        resource_id=str(row.id) if row and getattr(row, 'id', None) else name,
        type='tag',
        request=request,
    )

    return jsonify(
        status='ok',
        tag=_serialize_tag(row, count=counts.get(name.lower(), 0)),
        updatedAlerts=updated_alerts,
    ), 201


@api.route('/tag/<path:tag_name>', methods=['OPTIONS', 'PUT'])
@cross_origin()
@permission(Scope.write_alerts)
@jsonp
def update_managed_tag(tag_name):
    old_name = unquote(tag_name).strip()
    if not old_name:
        raise ApiError('Tag name is required', 400)

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        raise ApiError('must supply JSON payload', 400)

    existing = db.get_tag_definition(old_name)

    new_name = _validate_name(data['name']) if 'name' in data else (existing.name if existing else old_name)
    description = _validate_description(data['description']) if 'description' in data else (existing.description if existing else '')
    color = _validate_color(data['color']) if 'color' in data else (existing.color if existing else DEFAULT_TAG_COLOR)
    if 'matchPatterns' in data:
        match_patterns = _validate_match_patterns(data['matchPatterns'])
    else:
        match_patterns = list(getattr(existing, 'match_patterns', None) or []) if existing else []
    apply_to_existing = bool(data.get('applyToExisting', True))

    if new_name.lower() != old_name.lower():
        conflict = db.get_tag_definition(new_name)
        if conflict:
            raise ApiError(f"Tag '{conflict.name}' already exists", 409)

    alerts_renamed = 0
    if existing:
        source_name = existing.name
        row = db.update_tag_definition(
            old_name=source_name,
            name=new_name,
            description=description,
            color=color,
            match_patterns=match_patterns,
        )
        if new_name != source_name:
            alerts_renamed = db.rename_tag_on_alerts(source_name, new_name)
    else:
        # Upsert metadata for an auto-discovered tag arriving from alerts
        row = db.create_tag_definition(
            name=new_name,
            description=description,
            color=color,
            match_patterns=match_patterns,
        )
        if new_name != old_name:
            alerts_renamed = db.rename_tag_on_alerts(old_name, new_name)

    invalidate_tag_matcher_cache()

    updated_alerts = 0
    if apply_to_existing and match_patterns:
        updated_alerts = reapply_tag_rules(only_tag_name=row.name)

    counts, _ = _get_live_tag_counts()

    write_audit_trail.send(
        current_app._get_current_object(),
        event='tag-updated',
        message=f'Updated tag {old_name} -> {new_name}',
        user=getattr(g, 'login', None) or 'unknown',
        customers=getattr(g, 'customers', []),
        scopes=getattr(g, 'scopes', []),
        resource_id=str(row.id) if row and getattr(row, 'id', None) else new_name,
        type='tag',
        request=request,
    )

    return jsonify(
        status='ok',
        tag=_serialize_tag(row, count=counts.get(new_name.lower(), 0)),
        alertsUpdated=alerts_renamed,
        updatedAlerts=updated_alerts,
    )


@api.route('/tag/<path:tag_name>', methods=['OPTIONS', 'DELETE'])
@cross_origin()
@permission(Scope.write_alerts)
@jsonp
def delete_managed_tag(tag_name):
    target_name = unquote(tag_name).strip()
    if not target_name:
        raise ApiError('Tag name is required', 400)

    remove_from_alerts = request.args.get('removeFromAlerts', '').lower() in ('true', '1', 'yes')
    existing = db.get_tag_definition(target_name)
    deleted = db.delete_tag_definition(target_name) if existing else None

    alerts_updated = 0
    if remove_from_alerts:
        canonical = existing.name if existing else target_name
        alerts_updated = db.remove_tag_from_alerts(canonical)

    if not deleted and not alerts_updated:
        raise ApiError(f"Tag '{target_name}' not found", 404)

    invalidate_tag_matcher_cache()

    write_audit_trail.send(
        current_app._get_current_object(),
        event='tag-deleted',
        message=f'Deleted tag {target_name} (removeFromAlerts={remove_from_alerts})',
        user=getattr(g, 'login', None) or 'unknown',
        customers=getattr(g, 'customers', []),
        scopes=getattr(g, 'scopes', []),
        resource_id=str(deleted.id) if deleted and getattr(deleted, 'id', None) else target_name,
        type='tag',
        request=request,
    )

    return jsonify(status='ok', deleted=bool(deleted), alertsUpdated=alerts_updated)
