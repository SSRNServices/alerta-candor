import os

import requests
from flask import current_app, g, jsonify, request
from flask_cors import cross_origin

from alerta.app import db
from alerta.auth.decorators import permission
from alerta.exceptions import ApiError
from alerta.models.enums import Scope
from alerta.models.plugin_config import (
    plugin_config_cache,
    serialize_plugin_row,
    validate_environments,
    validate_severities,
    validate_slack_channel,
    validate_slack_webhook_url,
)
from alerta.utils.audit import admin_audit_trail
from alerta.utils.response import jsonp

from . import api


def _should_reveal() -> bool:
    return request.args.get('reveal', '').lower() in ('true', '1', 'yes')


@api.route('/admin/plugins', methods=['OPTIONS', 'GET'])
@cross_origin()
@permission(Scope.admin)
@jsonp
def list_plugins():
    reveal = _should_reveal()
    rows = db.get_plugin_configs()
    plugins = [serialize_plugin_row(row, reveal=reveal) for row in rows]
    return jsonify(status='ok', plugins=plugins, total=len(plugins))


@api.route('/admin/plugins/<plugin_name>', methods=['OPTIONS', 'GET'])
@cross_origin()
@permission(Scope.admin)
@jsonp
def get_plugin(plugin_name):
    row = db.get_plugin_config(plugin_name)
    if not row:
        raise ApiError(f"Plugin '{plugin_name}' not found", 404)
    return jsonify(status='ok', plugin=serialize_plugin_row(row, reveal=_should_reveal()))


@api.route('/admin/plugins/<plugin_name>', methods=['OPTIONS', 'PUT'])
@cross_origin()
@permission(Scope.admin)
@jsonp
def update_plugin(plugin_name):
    if not request.json or not isinstance(request.json, dict):
        raise ApiError('nothing to change', 400)

    existing = db.get_plugin_config(plugin_name)
    if not existing:
        raise ApiError(f"Plugin '{plugin_name}' not found", 404)

    enabled = None
    if 'enabled' in request.json:
        if not isinstance(request.json['enabled'], bool):
            raise ApiError("'enabled' must be a boolean", 400)
        enabled = request.json['enabled']

    new_config = None
    if 'config' in request.json:
        incoming_cfg = request.json['config']
        if not isinstance(incoming_cfg, dict):
            raise ApiError("'config' must be a JSON object", 400)

        merged_cfg = dict(existing.config or {})
        try:
            if plugin_name == 'slack':
                if 'channel' in incoming_cfg:
                    merged_cfg['channel'] = validate_slack_channel(incoming_cfg['channel'])
                if 'webhook_url' in incoming_cfg or 'webhookUrl' in incoming_cfg:
                    raw_url = (
                        incoming_cfg.get('webhook_url')
                        if 'webhook_url' in incoming_cfg
                        else incoming_cfg.get('webhookUrl')
                    )
                    merged_cfg['webhook_url'] = validate_slack_webhook_url(raw_url or '')
            else:
                merged_cfg.update(incoming_cfg)

            if 'severities' in incoming_cfg:
                merged_cfg['severities'] = validate_severities(incoming_cfg['severities'])
            if 'environments' in incoming_cfg:
                merged_cfg['environments'] = validate_environments(incoming_cfg['environments'])
        except ValueError as e:
            raise ApiError(str(e), 400)
        new_config = merged_cfg

    if enabled is None and new_config is None:
        raise ApiError('nothing to change', 400)

    updated_by = getattr(g, 'login', None) or 'admin'
    updated = db.update_plugin_config(
        plugin_name,
        enabled=enabled,
        config=new_config,
        updated_by=updated_by,
    )
    plugin_config_cache.invalidate(plugin_name)

    admin_audit_trail.send(
        current_app._get_current_object(),
        event='plugin-updated',
        message=f'Updated plugin {plugin_name}',
        user=updated_by,
        customers=getattr(g, 'customers', []),
        scopes=getattr(g, 'scopes', []),
        resource_id=plugin_name,
        type='plugin',
        request=request,
    )

    return jsonify(status='ok', plugin=serialize_plugin_row(updated, reveal=_should_reveal()))


@api.route('/admin/plugins/slack/test', methods=['OPTIONS', 'POST'])
@cross_origin()
@permission(Scope.admin)
@jsonp
def test_slack_plugin():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        raise ApiError('must supply JSON payload', 400)

    req_cfg = data.get('config') if isinstance(data.get('config'), dict) else {}
    existing = db.get_plugin_config('slack')
    saved_cfg = dict(existing.config or {}) if existing and existing.config else {}

    try:
        if 'webhook_url' in req_cfg and (req_cfg.get('webhook_url') or '').strip():
            webhook_url = validate_slack_webhook_url(req_cfg.get('webhook_url'))
        elif 'webhookUrl' in req_cfg and (req_cfg.get('webhookUrl') or '').strip():
            webhook_url = validate_slack_webhook_url(req_cfg.get('webhookUrl'))
        else:
            webhook_url = (
                (saved_cfg.get('webhook_url') or '').strip()
                or (os.environ.get('SLACK_WEBHOOK_URL') or current_app.config.get('SLACK_WEBHOOK_URL') or '').strip()
            )

        if 'channel' in req_cfg and (req_cfg.get('channel') or '').strip():
            channel = validate_slack_channel(req_cfg.get('channel'))
        else:
            channel = (
                (saved_cfg.get('channel') or '').strip()
                or (os.environ.get('SLACK_CHANNEL') or current_app.config.get('SLACK_CHANNEL') or '#alerts').strip()
            )

        if 'severities' in req_cfg:
            validate_severities(req_cfg['severities'])
        if 'environments' in req_cfg:
            validate_environments(req_cfg['environments'])
    except ValueError as e:
        raise ApiError(str(e), 400)

    if not webhook_url:
        raise ApiError('Slack Incoming Webhook URL is not configured.', 400)

    payload = {
        'channel': channel,
        'username': 'Alerta Monitor',
        'text': 'Alerta test notification — Slack plugin configuration verified.',
    }

    try:
        resp = requests.post(webhook_url, json=payload, timeout=5)
    except requests.RequestException as e:
        err_msg = f'Failed to connect to Slack webhook: {str(e)}'
        db.record_plugin_delivery('slack', error=err_msg)
        plugin_config_cache.invalidate('slack')
        raise ApiError(err_msg, 502)

    if resp.status_code == 200:
        updated = db.record_plugin_delivery('slack', error=None)
        plugin_config_cache.invalidate('slack')
        return jsonify(
            status='ok',
            message=f'Test notification sent to Slack ({channel}).',
            channel=channel,
            plugin=serialize_plugin_row(updated, reveal=_should_reveal()) if updated else None,
        )

    slack_error = (resp.text or '').strip() or resp.reason or 'Unknown error from Slack'
    err_msg = f'Slack returned HTTP {resp.status_code}: {slack_error}'
    db.record_plugin_delivery('slack', error=err_msg)
    plugin_config_cache.invalidate('slack')
    status_code = 400 if 400 <= resp.status_code < 500 else 502
    raise ApiError(err_msg, status_code)
