"""全局自动通知开关的持久化配置。

配置保存在 `system_settings` 的 `platform_settings` JSON 中，与环境变量
`NEXORA_AUTOMATIC_NOTIFICATIONS_ENABLED` 共同决定最终是否允许自动投递：
环境变量关闭时始终阻断，页面开关只能在此基础上关闭或重新开启。
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from netops.core.db import engine_connection

SETTINGS_KEY = 'platform_settings'
ENV_VARIABLE = 'NEXORA_AUTOMATIC_NOTIFICATIONS_ENABLED'
_TRUE_VALUES = frozenset({'1', 'true', 'yes', 'on'})


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _load_json(value):
    try:
        data = json.loads(value or '{}')
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _env_enabled():
    configured = os.environ.get(ENV_VARIABLE)
    if configured is None:
        return True
    return configured.strip().lower() in _TRUE_VALUES


def _payload(data, env_enabled):
    stored = data.get('automatic_notifications_enabled')
    automatic = stored if isinstance(stored, bool) else True
    return {
        'automatic_enabled': automatic,
        'env_configured': os.environ.get(ENV_VARIABLE) is not None,
        'env_enabled': env_enabled,
        'effective_enabled': bool(automatic and env_enabled),
        'env_variable': ENV_VARIABLE,
        'updated_by': str(data.get('notification_settings_updated_by') or ''),
        'updated_at': str(data.get('notification_settings_updated_at') or ''),
    }


def _read(conn):
    row = conn.execute(
        'SELECT value FROM system_settings WHERE key = ?', (SETTINGS_KEY,),
    ).fetchone()
    if not row:
        return {}
    value = row['value'] if hasattr(row, 'keys') else row[0]
    return _load_json(value)


def get_notification_settings(conn=None):
    if conn is None:
        with engine_connection() as owned:
            return get_notification_settings(owned)
    return _payload(_read(conn), _env_enabled())


def save_notification_settings(data, user=None, conn=None):
    data = data if isinstance(data, dict) else {}
    if 'automatic_enabled' not in data or not isinstance(data['automatic_enabled'], bool):
        raise ValueError('automatic_enabled 必须是布尔值')
    if conn is None:
        with engine_connection() as owned:
            return save_notification_settings(data, user, owned)
    settings = _read(conn)
    settings['automatic_notifications_enabled'] = data['automatic_enabled']
    settings['notification_settings_updated_by'] = str((user or {}).get('username') or '')
    settings['notification_settings_updated_at'] = _now()
    conn.execute(
        '''INSERT INTO system_settings (key, value, updated_at)
           VALUES (?, ?, ?)
           ON CONFLICT (key) DO UPDATE
               SET value = EXCLUDED.value,
                   updated_at = EXCLUDED.updated_at''',
        (SETTINGS_KEY, json.dumps(settings, ensure_ascii=False), _now()),
    )
    conn.commit()
    refresh_engine_cache()
    return _payload(settings, _env_enabled())


def refresh_engine_cache():
    try:
        from netops.engine.services import notification_service

        notification_service.refresh_automatic_notifications_cache()
    except Exception:  # noqa: BLE001
        pass
