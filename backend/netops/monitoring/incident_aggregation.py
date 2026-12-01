"""故障事件聚合规则与通知联动配置。

规则保存在 `system_settings.platform_settings.incident_aggregation`：
- `group_by` 决定告警归并为故障事件的维度（设备 / 站点 / 告警类型 / 级别）；
- `reachability_merge` 保留引擎默认行为：同一设备的可达性告警合并为一个事件；
- `notify_on_open` / `notify_on_resolve` 控制新事件与恢复事件的全局通知；
- `notify_channels` 为空表示使用全部已启用的全局通知渠道。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

SETTINGS_KEY = 'platform_settings'
GROUP_FIELDS = ('device', 'site', 'alert_type', 'severity')
NOTIFY_CHANNELS = ('feishu', 'dingtalk', 'wechat')

DEFAULT_RULES = {
    'enabled': True,
    'group_by': ['alert_type'],
    'reachability_merge': True,
    'notify_on_open': True,
    'notify_on_resolve': True,
    'notify_channels': [],
}


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _load_json(value):
    try:
        data = json.loads(value or '{}')
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _read(conn):
    row = conn.execute(
        'SELECT value FROM system_settings WHERE key = ?', (SETTINGS_KEY,),
    ).fetchone()
    if not row:
        return {}
    value = row['value'] if hasattr(row, 'keys') else row[0]
    return _load_json(value)


def _payload(data):
    stored = data.get('incident_aggregation')
    stored = stored if isinstance(stored, dict) else {}
    enabled = stored.get('enabled')
    group_by = stored.get('group_by')
    channels = stored.get('notify_channels')
    rules = {
        'enabled': enabled if isinstance(enabled, bool) else DEFAULT_RULES['enabled'],
        'group_by': _normalize_groups(group_by, strict=False),
        'reachability_merge': _bool_value(
            stored.get('reachability_merge'),
            DEFAULT_RULES['reachability_merge'],
        ),
        'notify_on_open': _bool_value(
            stored.get('notify_on_open'), DEFAULT_RULES['notify_on_open'],
        ),
        'notify_on_resolve': _bool_value(
            stored.get('notify_on_resolve'), DEFAULT_RULES['notify_on_resolve'],
        ),
        'notify_channels': _normalize_channels(channels, strict=False),
        'updated_by': str(stored.get('updated_by') or ''),
        'updated_at': str(stored.get('updated_at') or ''),
    }
    return rules


def _bool_value(value, default):
    return value if isinstance(value, bool) else default


def _normalize_groups(value, *, strict=True):
    if value is None:
        return list(DEFAULT_RULES['group_by'])
    if not isinstance(value, list):
        if strict:
            raise ValueError('group_by 必须是数组')
        return list(DEFAULT_RULES['group_by'])
    normalized = []
    for item in value:
        key = str(item or '').strip().lower()
        if key not in GROUP_FIELDS:
            if strict:
                raise ValueError(f'不支持的聚合维度：{item}')
            continue
        if key not in normalized:
            normalized.append(key)
    if not normalized:
        if strict:
            raise ValueError('group_by 至少选择一个聚合维度')
        return list(DEFAULT_RULES['group_by'])
    return normalized


def _normalize_channels(value, *, strict=True):
    if value is None:
        return []
    if not isinstance(value, list):
        if strict:
            raise ValueError('notify_channels 必须是数组')
        return []
    normalized = []
    for item in value:
        key = str(item or '').strip().lower()
        if key not in NOTIFY_CHANNELS:
            if strict:
                raise ValueError(f'不支持的通知渠道：{item}')
            continue
        if key not in normalized:
            normalized.append(key)
    return normalized


def get_rules(conn=None):
    if conn is None:
        from netops.core.db import engine_connection

        with engine_connection() as owned:
            return get_rules(owned)
    return _payload(_read(conn))


def save_rules(data, user=None, conn=None):
    data = data if isinstance(data, dict) else {}
    if not data:
        raise ValueError('没有可保存的聚合规则字段')
    if conn is None:
        from netops.core.db import engine_connection

        with engine_connection() as owned:
            return save_rules(data, user, owned)
    settings = _read(conn)
    current = _payload(settings)
    incoming = dict(current)
    if 'enabled' in data:
        if not isinstance(data['enabled'], bool):
            raise ValueError('enabled 必须是布尔值')
        incoming['enabled'] = data['enabled']
    if 'group_by' in data:
        incoming['group_by'] = _normalize_groups(data['group_by'])
    if 'reachability_merge' in data:
        if not isinstance(data['reachability_merge'], bool):
            raise ValueError('reachability_merge 必须是布尔值')
        incoming['reachability_merge'] = data['reachability_merge']
    for key in ('notify_on_open', 'notify_on_resolve'):
        if key in data:
            if not isinstance(data[key], bool):
                raise ValueError(f'{key} 必须是布尔值')
            incoming[key] = data[key]
    if 'notify_channels' in data:
        incoming['notify_channels'] = _normalize_channels(data['notify_channels'])
    incoming['updated_by'] = str((user or {}).get('username') or '')
    incoming['updated_at'] = _now()
    settings['incident_aggregation'] = incoming
    conn.execute(
        '''INSERT INTO system_settings (key, value, updated_at)
           VALUES (?, ?, ?)
           ON CONFLICT (key) DO UPDATE
               SET value = EXCLUDED.value,
                   updated_at = EXCLUDED.updated_at''',
        (SETTINGS_KEY, json.dumps(settings, ensure_ascii=False), _now()),
    )
    conn.commit()
    return _payload(settings)


def grouping_policy(conn):
    """返回引擎 `sync_incidents` 可用的分组策略。"""
    rules = get_rules(conn)
    if not rules['enabled']:
        return None
    return {
        'enabled': True,
        'group_by': rules['group_by'],
        'reachability_merge': rules['reachability_merge'],
    }