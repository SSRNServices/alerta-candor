import html
import inspect
import logging
import os
import re
import threading
from collections import OrderedDict
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError
from importlib.metadata import entry_points as _entry_points
from typing import TYPE_CHECKING, Any, Dict, Optional

import requests
from flask import Config, Flask, current_app

from alerta.plugins import PluginBase, app

LOG = logging.getLogger('alerta.plugins')
_slack_override_tls = threading.local()
_slack_delivery_tls = threading.local()
_telegram_tls = threading.local()

TELEGRAM_API_BASE = 'https://api.telegram.org'
_TELEGRAM_TEMPLATE_VAR_RE = re.compile(r'\{([a-zA-Z_][a-zA-Z0-9_]*)\}')
_HTML_BR_RE = re.compile(r'<br\s*/?>', re.IGNORECASE)
_WHITESPACE_RE = re.compile(r'\s+')

if TYPE_CHECKING:
    from typing import Iterable, Tuple  # noqa

    from alerta.models.alert import Alert  # noqa


def get_dashboard_url(
    plugin_config: Optional[Dict[str, Any]] = None,
    flask_app: Optional[Flask] = None,
) -> str:
    """Resolve the public Alerta dashboard base URL without trailing slash."""
    if isinstance(plugin_config, dict):
        override = (
            plugin_config.get('dashboard_url')
            or plugin_config.get('dashboardUrl')
            or ''
        ).strip().rstrip('/')
        if override:
            return override

    env_url = (os.environ.get('DASHBOARD_URL') or '').strip().rstrip('/')
    if env_url:
        return env_url

    cfg_url = ''
    try:
        cfg_url = (current_app.config.get('DASHBOARD_URL') or '').strip().rstrip('/')
    except RuntimeError:
        if flask_app is not None:
            cfg_url = (flask_app.config.get('DASHBOARD_URL') or '').strip().rstrip('/')
    if cfg_url:
        return cfg_url

    return 'http://localhost:8085'


def _accepts_config(method) -> bool:
    try:
        sig = inspect.signature(method)
        params = sig.parameters
        return 'config' in params or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
        )
    except (ValueError, TypeError):
        return False


class _SlackRequestsProxy:
    """Observe Slack HTTP post outcomes without altering requests module behavior."""

    def __init__(self, real_requests: Any) -> None:
        self._real = real_requests

    def post(self, *args, **kwargs):
        outcome = getattr(_slack_delivery_tls, 'outcome', None)
        try:
            resp = self._real.post(*args, **kwargs)
        except Exception as exc:
            if outcome is not None:
                outcome['attempted'] = True
                outcome['ok'] = False
                outcome['error'] = str(exc)[:300]
            raise

        if outcome is not None:
            outcome['attempted'] = True
            status = getattr(resp, 'status_code', None)
            if status is not None and status >= 400:
                err_text = (getattr(resp, 'text', '') or getattr(resp, 'reason', '') or '').strip()
                outcome['ok'] = False
                outcome['error'] = f'Slack HTTP {status}: {err_text}'[:300]
            else:
                outcome['ok'] = True
                outcome['error'] = None
        return resp

    def __getattr__(self, item: str) -> Any:
        return getattr(self._real, item)


def _install_slack_requests_observer() -> None:
    try:
        import alerta_slack

        if not isinstance(alerta_slack.requests, _SlackRequestsProxy):
            alerta_slack.requests = _SlackRequestsProxy(alerta_slack.requests)
    except Exception as exc:
        LOG.debug('Could not attach Slack requests observer: %s', exc)


def _alert_matches_filters(
    alert: 'Alert',
    cfg: Dict[str, Any],
    status: Optional[str] = None,
    plugin_label: str = 'Plugin',
) -> bool:
    """Evaluate severity (with recovery pass-through) and environment filters."""
    from alerta.models.plugin_config import RECOVERY_SEVERITIES

    alert_sev = (getattr(alert, 'severity', '') or '').strip().lower()
    effective_status = (status if status is not None else getattr(alert, 'status', '') or '').strip().lower()
    is_recovery = alert_sev in RECOVERY_SEVERITIES or effective_status in ('closed', 'normal', 'ok', 'cleared')

    allowed_severities = cfg.get('severities')
    if allowed_severities is not None and not is_recovery:
        allowed_sev_set = {str(s).strip().lower() for s in allowed_severities}
        if alert_sev not in allowed_sev_set:
            LOG.debug('%s plugin skipped alert due to severity filter (%s).', plugin_label, alert_sev)
            return False

    allowed_envs = [str(e).strip() for e in (cfg.get('environments') or []) if str(e).strip()]
    if allowed_envs:
        alert_env = (getattr(alert, 'environment', '') or '').strip().lower()
        if alert_env not in {e.lower() for e in allowed_envs}:
            LOG.debug('%s plugin skipped alert due to environment filter (%s).', plugin_label, alert_env)
            return False

    return True


def extract_telegram_error(resp: Any) -> str:
    """Return Telegram's API description field when present, else HTTP status/text."""
    try:
        body = resp.json()
        if isinstance(body, dict) and body.get('description'):
            return str(body['description']).strip()[:300]
    except Exception:
        pass
    err_text = (getattr(resp, 'text', '') or getattr(resp, 'reason', '') or '').strip()
    status = getattr(resp, 'status_code', None)
    if err_text:
        return err_text[:300]
    return f'Telegram HTTP {status}' if status is not None else 'Unknown error from Telegram'


@contextmanager
def telegram_process_alert_context():
    """Defer correlated/duplicate status_change notifications during process_alert to post_receive."""
    prev_in_process = getattr(_telegram_tls, 'in_process_alert', False)
    prev_changed_ids = getattr(_telegram_tls, 'status_changed_ids', None)
    _telegram_tls.in_process_alert = True
    _telegram_tls.status_changed_ids = set()
    try:
        yield
    finally:
        _telegram_tls.in_process_alert = prev_in_process
        _telegram_tls.status_changed_ids = prev_changed_ids


class DynamicSlackPluginWrapper(PluginBase):
    """Wrap alerta-slack to enforce PostgreSQL plugin_configs settings and delivery tracking."""

    def __init__(self, plugin: PluginBase, flask_app: Flask) -> None:
        self._plugin = plugin
        self.name = getattr(plugin, 'name', 'slack')
        self._default_webhook_url = (
            os.environ.get('SLACK_WEBHOOK_URL') or flask_app.config.get('SLACK_WEBHOOK_URL') or ''
        ).strip()
        self._default_channel = (
            os.environ.get('SLACK_CHANNEL') or flask_app.config.get('SLACK_CHANNEL') or '#alerts'
        ).strip()

        _install_slack_requests_observer()
        orig_get_config = plugin.get_config

        def _overridden_get_config(key, default=None, type=None, **kwargs):
            overrides = getattr(_slack_override_tls, 'overrides', None)
            if overrides and key in overrides:
                return overrides[key]
            return orig_get_config(key, default=default, type=type, **kwargs)

        plugin.get_config = _overridden_get_config  # type: ignore

    @staticmethod
    def _alert_matches_filters(alert: 'Alert', cfg: Dict[str, Any]) -> bool:
        return _alert_matches_filters(alert, cfg, plugin_label='Slack')

    def _resolve_runtime_settings(self, alert: 'Alert', kwargs: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        from alerta.models.plugin_config import plugin_config_cache

        row = plugin_config_cache.get('slack')
        if row is None:
            enabled = bool(self._default_webhook_url)
            webhook_url = self._default_webhook_url
            channel = self._default_channel
            cfg: Dict[str, Any] = {}
        else:
            enabled = bool(row.get('enabled', False))
            cfg = row.get('config') or {}
            webhook_url = (cfg.get('webhook_url') or '').strip() or self._default_webhook_url
            channel = (cfg.get('channel') or '').strip() or self._default_channel

        if not enabled or not webhook_url:
            LOG.debug('Slack plugin disabled or webhook_url blank; skipping Slack notification.')
            return None

        if not self._alert_matches_filters(alert, cfg):
            return None

        dashboard_url = get_dashboard_url(plugin_config=cfg)
        current_app.config['SLACK_WEBHOOK_URL'] = webhook_url
        current_app.config['SLACK_CHANNEL'] = channel
        current_app.config['DASHBOARD_URL'] = dashboard_url
        app.config['DASHBOARD_URL'] = dashboard_url

        merged_config = dict(kwargs.get('config') or {})
        merged_config['SLACK_WEBHOOK_URL'] = webhook_url
        merged_config['SLACK_CHANNEL'] = channel
        merged_config['DASHBOARD_URL'] = dashboard_url

        return {
            'overrides': {
                'SLACK_WEBHOOK_URL': webhook_url,
                'SLACK_CHANNEL': channel,
                'DASHBOARD_URL': dashboard_url,
            },
            'kwargs': {**kwargs, 'config': merged_config},
        }

    @staticmethod
    def _record_delivery_outcome(outcome: Dict[str, Any], caught_error: Optional[Exception] = None) -> None:
        from alerta.app import db
        from alerta.models.plugin_config import plugin_config_cache

        if caught_error is not None:
            err_msg = outcome.get('error') or str(caught_error)[:300]
            try:
                db.record_plugin_delivery('slack', error=err_msg)
                plugin_config_cache.invalidate('slack')
            except Exception as db_exc:
                LOG.warning('Failed to record Slack delivery error: %s', db_exc)
            return

        if not outcome.get('attempted'):
            return

        try:
            if outcome.get('ok'):
                db.record_plugin_delivery('slack', error=None)
            else:
                db.record_plugin_delivery('slack', error=outcome.get('error') or 'Slack delivery failed')
            plugin_config_cache.invalidate('slack')
        except Exception as db_exc:
            LOG.warning('Failed to record Slack delivery status: %s', db_exc)

    def pre_receive(self, alert: 'Alert', **kwargs) -> 'Alert':
        if _accepts_config(self._plugin.pre_receive):
            return self._plugin.pre_receive(alert, **kwargs)
        return self._plugin.pre_receive(alert)

    def post_receive(self, alert: 'Alert', **kwargs) -> Optional['Alert']:
        resolved = self._resolve_runtime_settings(alert, kwargs)
        if resolved is None:
            return None
        outcome: Dict[str, Any] = {'attempted': False, 'ok': False, 'error': None}
        _slack_override_tls.overrides = resolved['overrides']
        _slack_delivery_tls.outcome = outcome
        caught_error: Optional[Exception] = None
        try:
            if _accepts_config(self._plugin.post_receive):
                return self._plugin.post_receive(alert, **resolved['kwargs'])
            return self._plugin.post_receive(alert)
        except Exception as exc:
            caught_error = exc
            LOG.warning('Slack notification delivery failed (alert preserved): %s', exc)
            return None
        finally:
            _slack_override_tls.overrides = None
            _slack_delivery_tls.outcome = None
            self._record_delivery_outcome(outcome, caught_error=caught_error)

    def status_change(self, alert: 'Alert', status: str, text: str, **kwargs) -> Any:
        resolved = self._resolve_runtime_settings(alert, kwargs)
        if resolved is None:
            return None
        outcome: Dict[str, Any] = {'attempted': False, 'ok': False, 'error': None}
        _slack_override_tls.overrides = resolved['overrides']
        _slack_delivery_tls.outcome = outcome
        caught_error: Optional[Exception] = None
        try:
            if _accepts_config(self._plugin.status_change):
                return self._plugin.status_change(alert, status, text, **resolved['kwargs'])
            return self._plugin.status_change(alert, status, text)
        except Exception as exc:
            caught_error = exc
            LOG.warning('Slack status_change delivery failed (alert preserved): %s', exc)
            return None
        finally:
            _slack_override_tls.overrides = None
            _slack_delivery_tls.outcome = None
            self._record_delivery_outcome(outcome, caught_error=caught_error)

    def take_action(self, alert: 'Alert', action: str, text: str, **kwargs) -> Any:
        return self._plugin.take_action(alert, action, text, **kwargs)

    def post_action(self, alert: 'Alert', action: str, text: str, **kwargs) -> Any:
        return self._plugin.post_action(alert, action, text, **kwargs)

    def take_note(self, alert: 'Alert', text: Optional[str], **kwargs) -> Any:
        return self._plugin.take_note(alert, text, **kwargs)

    def delete(self, alert: 'Alert', **kwargs) -> bool:
        return self._plugin.delete(alert, **kwargs)


class DynamicTelegramPlugin(PluginBase):
    """Runtime dispatcher that sends Telegram Bot API HTML alerts from plugin_configs."""

    def __init__(self, flask_app: Optional[Flask] = None) -> None:
        super().__init__('telegram')
        self.name = 'telegram'
        self._flask_app = flask_app

    @staticmethod
    def _escape_html(value: Any) -> str:
        return html.escape(str(value or ''), quote=False)

    @staticmethod
    def _clean_details(raw_text: Any) -> str:
        text_val = str(raw_text or '').strip()
        if not text_val:
            return 'No details provided.'
        text_val = _HTML_BR_RE.sub(' ', text_val)
        text_val = _WHITESPACE_RE.sub(' ', text_val).strip()
        return text_val or 'No details provided.'

    @staticmethod
    def _extract_host_and_interface(alert: Any) -> tuple:
        raw_origin = (getattr(alert, 'origin', None) or '').strip()
        raw_resource = (getattr(alert, 'resource', None) or '').strip()

        if raw_origin and raw_origin.lower() != 'cacti-thold-poller':
            host = raw_origin
        elif ':' in raw_resource:
            host = raw_resource.split(':', 1)[0].strip() or 'Unknown Host'
        else:
            host = 'Unknown Host'

        if ':' in raw_resource and raw_resource.startswith(f'{host}:'):
            interface = raw_resource[len(host) + 1:].strip() or raw_resource
        elif ':' in raw_resource:
            interface = raw_resource.split(':', 1)[1].strip() or raw_resource
        else:
            interface = raw_resource or 'N/A'

        return host, interface, raw_resource or 'N/A'

    def _resolve_dashboard_url(self, plugin_config: Optional[Dict[str, Any]] = None) -> str:
        return get_dashboard_url(plugin_config=plugin_config, flask_app=self._flask_app)

    def _build_html_message(
        self,
        alert: Any,
        status: Optional[str] = None,
        text: Optional[str] = None,
        template: Optional[str] = None,
        dashboard_url: Optional[str] = None,
    ) -> str:
        from alerta.models.plugin_config import DEFAULT_TELEGRAM_TEMPLATE

        effective_status = (status or getattr(alert, 'status', '') or 'open').strip().lower()
        effective_severity = (getattr(alert, 'severity', '') or 'unknown').strip().lower()
        host, interface, raw_resource = self._extract_host_and_interface(alert)

        raw_details = text if (text is not None and str(text).strip()) else (getattr(alert, 'text', None) or '')
        details = self._clean_details(raw_details)
        environment = (getattr(alert, 'environment', None) or '').strip() or 'Production'
        value = (getattr(alert, 'value', None) or '').strip() or 'N/A'
        alert_id = getattr(alert, 'id', '') or ''
        base_url = (dashboard_url or '').strip().rstrip('/') or self._resolve_dashboard_url()
        alert_url = f'{base_url}/#/alert/{alert_id}'

        is_restored = effective_status == 'closed' or effective_severity in ('normal', 'ok', 'cleared')
        if is_restored:
            status_emoji = '✅'
            state_title = 'LINK RESTORED'
            end_emoji = '🎉'
        else:
            status_emoji = '🔥'
            state_title = 'LINK DOWN'
            end_emoji = '🚨'

        context = {
            'status_emoji': status_emoji,
            'state_title': state_title,
            'end_emoji': end_emoji,
            'host': self._escape_html(host),
            'status': self._escape_html(effective_status.capitalize()),
            'severity': self._escape_html(effective_severity.capitalize()),
            'interface': self._escape_html(interface),
            'resource': self._escape_html(raw_resource),
            'details': self._escape_html(details),
            'environment': self._escape_html(environment),
            'value': self._escape_html(value),
            'url': html.escape(alert_url, quote=True),
        }

        chosen_template = (template or '').strip() or DEFAULT_TELEGRAM_TEMPLATE
        return _TELEGRAM_TEMPLATE_VAR_RE.sub(
            lambda m: context[m.group(1)] if m.group(1) in context else m.group(0),
            chosen_template,
        )

    @staticmethod
    def _record_delivery(error: Optional[str] = None) -> None:
        from alerta.app import db
        from alerta.models.plugin_config import plugin_config_cache

        try:
            db.record_plugin_delivery('telegram', error=error)
            plugin_config_cache.invalidate('telegram')
        except Exception as db_exc:
            LOG.warning('Failed to record Telegram delivery status: %s', db_exc)

    def _dispatch(
        self,
        alert: 'Alert',
        status: Optional[str] = None,
        text: Optional[str] = None,
    ) -> None:
        from alerta.models.plugin_config import plugin_config_cache

        try:
            row = plugin_config_cache.get('telegram')
        except Exception as exc:
            LOG.debug('Telegram plugin skipped (plugin_configs unavailable): %s', exc)
            return

        if not row or not row.get('enabled', False):
            return

        cfg = row.get('config') or {}
        bot_token = (cfg.get('bot_token') or '').strip()
        chat_id = (cfg.get('chat_id') or '').strip()
        if not bot_token or not chat_id:
            return

        if not _alert_matches_filters(alert, cfg, status=status, plugin_label='Telegram'):
            return

        message_html = self._build_html_message(
            alert,
            status=status,
            text=text,
            template=cfg.get('message_template'),
            dashboard_url=self._resolve_dashboard_url(cfg),
        )
        url = f'{TELEGRAM_API_BASE}/bot{bot_token}/sendMessage'
        payload = {
            'chat_id': chat_id,
            'text': message_html,
            'parse_mode': 'HTML',
            'disable_web_page_preview': True,
        }

        try:
            resp = requests.post(url, json=payload, timeout=8)
        except Exception as exc:
            LOG.warning('Telegram notification delivery failed (alert preserved): %s', exc)
            self._record_delivery(error=str(exc)[:300])
            return

        ok_flag = False
        if resp.status_code == 200:
            try:
                body = resp.json()
                ok_flag = isinstance(body, dict) and body.get('ok') is True
            except Exception:
                ok_flag = False

        if ok_flag:
            self._record_delivery(error=None)
        else:
            err_msg = extract_telegram_error(resp)
            LOG.warning('Telegram API returned error (alert preserved): %s', err_msg)
            self._record_delivery(error=err_msg)

    def pre_receive(self, alert: 'Alert', **kwargs) -> 'Alert':
        return alert

    def post_receive(self, alert: 'Alert', **kwargs) -> Optional['Alert']:
        changed_ids = getattr(_telegram_tls, 'status_changed_ids', None) or set()
        if getattr(alert, 'repeat', False) and getattr(alert, 'id', None) not in changed_ids:
            return None
        try:
            self._dispatch(alert)
        except Exception as exc:
            LOG.warning('Telegram post_receive failed (alert preserved): %s', exc)
            self._record_delivery(error=str(exc)[:300])
        return None

    def status_change(self, alert: 'Alert', status: str, text: str, **kwargs) -> Any:
        if getattr(_telegram_tls, 'in_process_alert', False):
            changed_ids = getattr(_telegram_tls, 'status_changed_ids', None)
            if changed_ids is not None:
                changed_ids.add(getattr(alert, 'id', None))
            return None
        try:
            self._dispatch(alert, status=status, text=text)
        except Exception as exc:
            LOG.warning('Telegram status_change failed (alert preserved): %s', exc)
            self._record_delivery(error=str(exc)[:300])
        return None


class Plugins:

    def __init__(self) -> None:
        self.plugins = OrderedDict()  # type: OrderedDict[str, PluginBase]
        self.rules = None  # entry point

        self.config = Config('/')

        app.init_app()  # fake app for plugin config (deprecated)

    def register(self, app: Flask) -> None:
        self.config = app.config

        try:
            all_eps = _entry_points(group='alerta.plugins')
        except TypeError:
            all_eps = _entry_points().get('alerta.plugins', [])
        ep_map = {}
        for ep in all_eps:
            LOG.debug(f"Server plugin '{ep.name}' found.")
            ep_map[ep.name] = ep

        for name in self.config['PLUGINS']:
            try:
                if name in ep_map:
                    plugin = ep_map[name].load()
                    if plugin:
                        instance = plugin()
                        if name == 'slack':
                            instance = DynamicSlackPluginWrapper(instance, app)
                        self.plugins[name] = instance
                        LOG.info(f"Server plugin '{name}' loaded.")
                elif name == 'telegram':
                    self.plugins['telegram'] = DynamicTelegramPlugin(app)
                    LOG.info("Server plugin 'telegram' loaded.")
                else:
                    raise KeyError(name)
            except Exception as e:
                LOG.error(f"Failed to load plugin '{name}': {str(e)}")
        if 'telegram' not in self.plugins and ('slack' in self.plugins or not app.config.get('TESTING')):
            self.plugins['telegram'] = DynamicTelegramPlugin(app)
            LOG.info("Server plugin 'telegram' loaded.")
        LOG.info(f"All server plugins enabled: {', '.join(self.plugins.keys())}")
        try:
            try:
                routing_eps = _entry_points(group='alerta.routing', name='rules')
            except TypeError:
                routing_eps = [ep for ep in _entry_points().get('alerta.routing', []) if ep.name == 'rules']
            if routing_eps:
                self.rules = routing_eps[0].load()  # type: ignore
            else:
                raise ImportError('No routing entry point found')
        except (PackageNotFoundError, ImportError):
            LOG.info('No plugin routing rules found. All plugins will be evaluated.')

    def routing(self, alert: 'Alert') -> 'Tuple[Iterable[PluginBase], Config]':
        try:
            if self.plugins and self.rules:
                try:
                    r = self.rules(alert, self.plugins, config=self.config)
                except TypeError:
                    r = self.rules(alert, self.plugins)

                if isinstance(r, list):
                    return r, self.config
                else:
                    plugins, config = r
                    return plugins, Config('/', {**self.config, **config})

        except Exception as e:
            LOG.warning(f'Plugin routing rules failed: {e}')

        # default when no routing rules defined
        return self.plugins.values(), self.config
