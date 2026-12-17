import re
import threading
import time
from typing import Any, Dict, List, Optional

from alerta.app import db
from alerta.utils.format import DateTime

SLACK_WEBHOOK_PREFIX = 'https://hooks.slack.com/'
_CHANNEL_NAME_RE = re.compile(r'^#[A-Za-z0-9._-]+$')
_CHANNEL_ID_RE = re.compile(r'^[CGD][A-Za-z0-9]{4,}$')
_TELEGRAM_CHAT_ID_NUM_RE = re.compile(r'^-?\d+$')
_TELEGRAM_CHAT_ID_USER_RE = re.compile(r'^@[A-Za-z0-9_]{3,}$')

DEFAULT_PLUGIN_SEVERITIES: List[str] = ['critical', 'major', 'warning', 'minor', 'normal']
DEFAULT_TELEGRAM_SEVERITIES: List[str] = ['critical', 'major', 'warning', 'normal']
DEFAULT_TELEGRAM_TEMPLATE = (
    '{status_emoji} <b>{state_title} — {host}</b> {end_emoji}\n\n'
    '<b>🖥 Host:</b> <code>{host}</code>\n'
    '<b>📊 Status:</b> {status} ({severity})\n'
    '<b>🔌 Interface:</b> <code>{interface}</code>\n'
    '<b>📝 Details:</b> {details}\n\n'
    '🔗 <a href="{url}">Open in Alerta</a>'
)
RECOVERY_SEVERITIES = ('normal', 'cleared', 'ok')
VALID_SEVERITIES = {
    'security',
    'critical',
    'major',
    'minor',
    'warning',
    'indeterminate',
    'informational',
    'normal',
    'ok',
    'cleared',
    'debug',
    'trace',
    'unknown',
}


def mask_webhook_url(url: str) -> str:
    """Return a redacted representation of a Slack webhook URL."""
    url = (url or '').strip()
    if not url:
        return ''
    if len(url) <= 12:
        return '*' * len(url)
    services_prefix = 'https://hooks.slack.com/services/'
    if url.startswith(services_prefix) and len(url) > len(services_prefix) + 4:
        return f'{services_prefix}****{url[-4:]}'
    return f'{url[:28]}****{url[-4:]}'


def mask_bot_token(token: str) -> str:
    """Return a redacted representation of a Telegram Bot API token."""
    token = (token or '').strip()
    if not token:
        return ''
    if ':' in token:
        bot_id, secret = token.split(':', 1)
        if len(secret) <= 4:
            return f'{bot_id}:{"*" * len(secret)}'
        return f'{bot_id}:****{secret[-4:]}'
    if len(token) <= 8:
        return '*' * len(token)
    return f'{token[:4]}****{token[-4:]}'


def validate_telegram_bot_token(bot_token: Any) -> str:
    """Validate a Telegram Bot API token when provided."""
    if not isinstance(bot_token, str):
        raise ValueError('Telegram Bot Token must be a string.')
    value = bot_token.strip()
    if not value:
        return ''
    if ':' not in value or any(ch.isspace() for ch in value):
        raise ValueError("Invalid Telegram Bot Token: must contain ':' without spaces (e.g. 123456789:ABC...).")
    bot_id, secret = value.split(':', 1)
    if not bot_id or not secret:
        raise ValueError("Invalid Telegram Bot Token: must be in '<bot_id>:<secret>' format.")
    return value


def validate_telegram_chat_id(chat_id: Any) -> str:
    """Validate a Telegram numeric group/channel ID or @channelusername when provided."""
    if not isinstance(chat_id, str):
        raise ValueError('Telegram Chat ID must be a string.')
    value = chat_id.strip()
    if not value:
        return ''
    lowered = value.lower()
    if lowered.startswith(('http://', 'https://')) or 't.me/' in lowered:
        raise ValueError(
            'Invalid Telegram Chat ID: enter a numeric ID (e.g. -1001234567890) '
            'or @channel_username, not a URL.'
        )
    if not (_TELEGRAM_CHAT_ID_NUM_RE.fullmatch(value) or _TELEGRAM_CHAT_ID_USER_RE.fullmatch(value)):
        raise ValueError(
            'Invalid Telegram Chat ID: must be a numeric group/channel ID '
            '(e.g. -1001234567890) or @channel_username.'
        )
    return value


def validate_telegram_message_template(template: Any) -> str:
    """Validate optional custom Telegram HTML message template."""
    if template is None:
        return ''
    if not isinstance(template, str):
        raise ValueError('Telegram message_template must be a string.')
    value = template.strip()
    if len(value) > 4000:
        raise ValueError('Telegram message_template must be 4000 characters or fewer.')
    return value


def validate_slack_channel(channel: Any) -> str:
    """Validate and normalize a Slack channel name (#channel) or ID (C...)."""
    if not isinstance(channel, str):
        raise ValueError(
            "Slack channel must be a string starting with '#' (e.g. #alerts) or a channel ID (e.g. C01234567)."
        )
    value = channel.strip()
    if not value:
        raise ValueError(
            "Slack channel cannot be empty. Enter a channel starting with '#' (e.g. #alerts) or a channel ID."
        )
    lowered = value.lower()
    if lowered.startswith(('http://', 'https://')) or 'slack.com' in lowered:
        raise ValueError(
            "Invalid Slack channel: enter a channel name starting with '#' (e.g. #alerts) "
            'or a Slack channel ID (e.g. C01234567), not a web URL.'
        )
    if not (_CHANNEL_NAME_RE.fullmatch(value) or _CHANNEL_ID_RE.fullmatch(value)):
        raise ValueError(
            "Invalid Slack channel format: channel must start with '#' (e.g. #alerts) "
            'or be a Slack channel ID (e.g. C01234567).'
        )
    return value


def validate_slack_webhook_url(webhook_url: Any) -> str:
    """Validate a Slack Incoming Webhook URL when provided."""
    if not isinstance(webhook_url, str):
        raise ValueError('Slack Webhook URL must be a string.')
    value = webhook_url.strip()
    if not value:
        return ''
    if not value.startswith(SLACK_WEBHOOK_PREFIX) or len(value) <= len(SLACK_WEBHOOK_PREFIX):
        raise ValueError(f"Invalid Slack Webhook URL: must start with '{SLACK_WEBHOOK_PREFIX}'.")
    return value


def validate_dashboard_url(dashboard_url: Any) -> str:
    """Validate an optional per-plugin public Dashboard URL override."""
    if dashboard_url is None:
        return ''
    if not isinstance(dashboard_url, str):
        raise ValueError('Dashboard URL must be a string.')
    value = dashboard_url.strip().rstrip('/')
    if not value:
        return ''
    lowered = value.lower()
    if not lowered.startswith(('http://', 'https://')) or any(ch.isspace() for ch in value):
        raise ValueError("Invalid Dashboard URL: must start with 'http://' or 'https://' without spaces.")
    return value


def validate_severities(severities: Any) -> List[str]:
    """Validate and normalize a list of alert severities."""
    if not isinstance(severities, list):
        raise ValueError("'severities' must be a list of severity names.")
    normalized: List[str] = []
    seen = set()
    for item in severities:
        if not isinstance(item, str):
            raise ValueError('Each severity in severities must be a string.')
        sev = item.strip().lower()
        if not sev:
            continue
        if sev not in VALID_SEVERITIES:
            raise ValueError(f"Invalid severity '{sev}'.")
        if sev not in seen:
            seen.add(sev)
            normalized.append(sev)
    return normalized


def validate_environments(environments: Any) -> List[str]:
    """Validate and normalize a list of environment filters (empty = all)."""
    if isinstance(environments, str):
        items = [part.strip() for part in environments.split(',')]
    elif isinstance(environments, list):
        items = []
        for item in environments:
            if not isinstance(item, str):
                raise ValueError('Each environment in environments must be a string.')
            items.append(item.strip())
    else:
        raise ValueError("'environments' must be a list of environment names.")

    normalized: List[str] = []
    seen = set()
    for env_name in items:
        if env_name and env_name not in seen:
            seen.add(env_name)
            normalized.append(env_name)
    return normalized


def serialize_plugin_row(row: Any, reveal: bool = False) -> Dict[str, Any]:
    """Convert a database plugin_configs row into an API-ready dictionary."""
    raw_config = dict(row.config or {}) if getattr(row, 'config', None) else {}
    default_sevs = DEFAULT_TELEGRAM_SEVERITIES if row.name == 'telegram' else DEFAULT_PLUGIN_SEVERITIES
    severities = raw_config.get('severities')
    if severities is None:
        severities = list(default_sevs)
    environments = raw_config.get('environments')
    if environments is None:
        environments = []

    if row.name == 'slack':
        webhook_url = (raw_config.get('webhook_url') or '').strip()
        channel = (raw_config.get('channel') or '#alerts').strip()
        dashboard_url = (raw_config.get('dashboard_url') or '').strip().rstrip('/')
        config_payload: Dict[str, Any] = {
            'channel': channel,
            'webhookUrlMasked': mask_webhook_url(webhook_url),
            'hasWebhookUrl': bool(webhook_url),
            'dashboard_url': dashboard_url,
            'severities': list(severities),
            'environments': list(environments),
        }
        if reveal:
            config_payload['webhook_url'] = webhook_url
    elif row.name == 'telegram':
        bot_token = (raw_config.get('bot_token') or '').strip()
        chat_id = (raw_config.get('chat_id') or '').strip()
        message_template = (raw_config.get('message_template') or '').strip()
        dashboard_url = (raw_config.get('dashboard_url') or '').strip().rstrip('/')
        config_payload = {
            'chat_id': chat_id,
            'botTokenMasked': mask_bot_token(bot_token),
            'hasBotToken': bool(bot_token),
            'dashboard_url': dashboard_url,
            'severities': list(severities),
            'environments': list(environments),
            'message_template': message_template,
        }
        if reveal:
            config_payload['bot_token'] = bot_token
    else:
        config_payload = {
            **raw_config,
            'severities': list(severities),
            'environments': list(environments),
        }

    updated_at = getattr(row, 'updated_at', None)
    last_sent_at = getattr(row, 'last_sent_at', None)
    return {
        'name': row.name,
        'displayName': row.display_name,
        'description': row.description or '',
        'enabled': bool(row.enabled),
        'config': config_payload,
        'updatedAt': DateTime.iso8601(updated_at) if updated_at else None,
        'updatedBy': row.updated_by,
        'lastSentAt': DateTime.iso8601(last_sent_at) if last_sent_at else None,
        'lastError': getattr(row, 'last_error', None) or None,
    }


class PluginConfigCache:
    """Thread-safe short-TTL cache for database-backed plugin configurations."""

    def __init__(self, ttl_seconds: float = 3.0) -> None:
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._entries: Dict[str, tuple] = {}

    def get(self, name: str) -> Optional[Dict[str, Any]]:
        now = time.monotonic()
        with self._lock:
            cached = self._entries.get(name)
            if cached is not None:
                expires_at, data = cached
                if now < expires_at:
                    return data

        row = db.get_plugin_config(name)
        if row is None:
            data = None
        else:
            data = {
                'name': row.name,
                'enabled': bool(row.enabled),
                'config': dict(row.config or {}) if row.config else {},
            }

        with self._lock:
            self._entries[name] = (time.monotonic() + self.ttl_seconds, data)
        return data

    def invalidate(self, name: Optional[str] = None) -> None:
        with self._lock:
            if name is None:
                self._entries.clear()
            else:
                self._entries.pop(name, None)


plugin_config_cache = PluginConfigCache(ttl_seconds=3.0)
