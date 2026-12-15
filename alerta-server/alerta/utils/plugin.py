import inspect
import logging
import os
import threading
from collections import OrderedDict
from importlib.metadata import PackageNotFoundError
from importlib.metadata import entry_points as _entry_points
from typing import TYPE_CHECKING, Any, Dict, Optional

from flask import Config, Flask, current_app

from alerta.plugins import PluginBase, app

LOG = logging.getLogger('alerta.plugins')
_slack_override_tls = threading.local()
_slack_delivery_tls = threading.local()

if TYPE_CHECKING:
    from typing import Iterable, Tuple  # noqa

    from alerta.models.alert import Alert  # noqa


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
        from alerta.models.plugin_config import RECOVERY_SEVERITIES

        alert_sev = (getattr(alert, 'severity', '') or '').strip().lower()
        allowed_severities = cfg.get('severities')
        if allowed_severities is not None and alert_sev not in RECOVERY_SEVERITIES:
            allowed_sev_set = {str(s).strip().lower() for s in allowed_severities}
            if alert_sev not in allowed_sev_set:
                LOG.debug('Slack plugin skipped alert due to severity filter (%s).', alert_sev)
                return False

        allowed_envs = [str(e).strip() for e in (cfg.get('environments') or []) if str(e).strip()]
        if allowed_envs:
            alert_env = (getattr(alert, 'environment', '') or '').strip().lower()
            if alert_env not in {e.lower() for e in allowed_envs}:
                LOG.debug('Slack plugin skipped alert due to environment filter (%s).', alert_env)
                return False

        return True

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

        current_app.config['SLACK_WEBHOOK_URL'] = webhook_url
        current_app.config['SLACK_CHANNEL'] = channel

        merged_config = dict(kwargs.get('config') or {})
        merged_config['SLACK_WEBHOOK_URL'] = webhook_url
        merged_config['SLACK_CHANNEL'] = channel

        return {
            'overrides': {
                'SLACK_WEBHOOK_URL': webhook_url,
                'SLACK_CHANNEL': channel,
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
                plugin = ep_map[name].load()
                if plugin:
                    instance = plugin()
                    if name == 'slack':
                        instance = DynamicSlackPluginWrapper(instance, app)
                    self.plugins[name] = instance
                    LOG.info(f"Server plugin '{name}' loaded.")
            except Exception as e:
                LOG.error(f"Failed to load plugin '{name}': {str(e)}")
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
