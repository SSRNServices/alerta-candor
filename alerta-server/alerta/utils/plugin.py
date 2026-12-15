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


class DynamicSlackPluginWrapper(PluginBase):
    """Wrap alerta-slack to enforce PostgreSQL plugin_configs settings at runtime."""

    def __init__(self, plugin: PluginBase, flask_app: Flask) -> None:
        self._plugin = plugin
        self.name = getattr(plugin, 'name', 'slack')
        self._default_webhook_url = (
            os.environ.get('SLACK_WEBHOOK_URL') or flask_app.config.get('SLACK_WEBHOOK_URL') or ''
        ).strip()
        self._default_channel = (
            os.environ.get('SLACK_CHANNEL') or flask_app.config.get('SLACK_CHANNEL') or '#alerts'
        ).strip()

        orig_get_config = plugin.get_config

        def _overridden_get_config(key, default=None, type=None, **kwargs):
            overrides = getattr(_slack_override_tls, 'overrides', None)
            if overrides and key in overrides:
                return overrides[key]
            return orig_get_config(key, default=default, type=type, **kwargs)

        plugin.get_config = _overridden_get_config  # type: ignore

    def _resolve_runtime_settings(self, kwargs: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        from alerta.models.plugin_config import plugin_config_cache

        row = plugin_config_cache.get('slack')
        if row is None:
            enabled = bool(self._default_webhook_url)
            webhook_url = self._default_webhook_url
            channel = self._default_channel
        else:
            enabled = bool(row.get('enabled', False))
            cfg = row.get('config') or {}
            webhook_url = (cfg.get('webhook_url') or '').strip() or self._default_webhook_url
            channel = (cfg.get('channel') or '').strip() or self._default_channel

        if not enabled or not webhook_url:
            LOG.debug('Slack plugin disabled or webhook_url blank; skipping Slack notification.')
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

    def pre_receive(self, alert: 'Alert', **kwargs) -> 'Alert':
        if _accepts_config(self._plugin.pre_receive):
            return self._plugin.pre_receive(alert, **kwargs)
        return self._plugin.pre_receive(alert)

    def post_receive(self, alert: 'Alert', **kwargs) -> Optional['Alert']:
        resolved = self._resolve_runtime_settings(kwargs)
        if resolved is None:
            return None
        _slack_override_tls.overrides = resolved['overrides']
        try:
            if _accepts_config(self._plugin.post_receive):
                return self._plugin.post_receive(alert, **resolved['kwargs'])
            return self._plugin.post_receive(alert)
        finally:
            _slack_override_tls.overrides = None

    def status_change(self, alert: 'Alert', status: str, text: str, **kwargs) -> Any:
        resolved = self._resolve_runtime_settings(kwargs)
        if resolved is None:
            return None
        _slack_override_tls.overrides = resolved['overrides']
        try:
            if _accepts_config(self._plugin.status_change):
                return self._plugin.status_change(alert, status, text, **resolved['kwargs'])
            return self._plugin.status_change(alert, status, text)
        finally:
            _slack_override_tls.overrides = None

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
