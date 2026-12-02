"""告警规则洞察：通知分组、授权范围目录、规则预览与变更历史（只读适配层）。

对齐引擎 ``alert_rule_service`` 的四个只读函数：

- ``list_notification_groups``：按活跃账号分组，只返回分组名与成员数；
- ``get_scope_catalog``：按调用者资源范围返回站点/角色/类别/平台候选与
  有界设备检索结果；
- ``get_rules_preview``：近 24 小时告警量、重复告警与未关闭告警分组；
- ``list_rule_history``：按规则读取变更历史与规则快照。

四个引擎函数各自打开连接，因此调用方不需要 ``engine_connection()``；
只有范围目录要先借连接解析资源范围。本模块只做参数校验、范围收敛与
白名单投影，不透出租户、资产序列号、管理地址或凭据。
"""
from __future__ import annotations

from datetime import datetime, timezone

MAX_TEXT = 128
MAX_DEVICE_IDS = 200
MIN_LIMIT = 1
MAX_LIMIT = 100

_DEVICE_FIELDS = (
    'id', 'hostname', 'ip_address', 'platform', 'role', 'site',
    'category', 'status',
)
_SNAPSHOT_FIELDS = (
    'name', 'metric_type', 'severity', 'threshold', 'scope_type',
    'scope_value', 'scope_match_mode', 'enabled', 'for_duration_seconds',
    'notification_channels', 'notification_group_names', 'notify_on_active',
    'notify_on_recovery', 'notify_on_reopen_after_maintenance',
    'notification_repeat_window_seconds', 'aggregation_mode', 'created_by',
    'created_at', 'updated_by', 'updated_at',
)
_SNAPSHOT_BOOL_FIELDS = (
    'enabled', 'notify_on_active', 'notify_on_recovery',
    'notify_on_reopen_after_maintenance',
)
_SNAPSHOT_INT_FIELDS = (
    'for_duration_seconds', 'notification_repeat_window_seconds',
)
_SNAPSHOT_LIST_FIELDS = ('notification_channels', 'notification_group_names')


def _text(value, limit=MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _as_int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _timestamp(now=None) -> str:
    return (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()


def _service():
    from netops.engine.services import alert_rule_service

    return alert_rule_service


def normalize_search(value) -> str:
    text = _text(value)
    if len(str(value or '').strip()) > MAX_TEXT:
        raise ValueError(f'搜索关键词不能超过 {MAX_TEXT} 个字符。')
    return text


def normalize_rule_id(value) -> str:
    raw = str(value or '').strip()
    if len(raw) > MAX_TEXT:
        raise ValueError(f'规则 ID 不能超过 {MAX_TEXT} 个字符。')
    return raw


def parse_device_ids(value) -> list[str]:
    """解析逗号分隔的设备 ID，去重并限制数量。"""
    if value is None:
        return []
    raw = value if isinstance(value, (list, tuple)) else str(value).split(',')
    ids = [str(item or '').strip() for item in raw]
    ids = [item for item in ids if item]
    unique = list(dict.fromkeys(ids))
    if len(unique) > MAX_DEVICE_IDS:
        raise ValueError(f'一次最多解析 {MAX_DEVICE_IDS} 个设备。')
    return unique


def parse_limit(value, default=20) -> int:
    if value is None or str(value).strip() == '':
        return default
    try:
        limit = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError('limit 必须是整数。') from None
    if limit < MIN_LIMIT or limit > MAX_LIMIT:
        raise ValueError(f'limit 必须在 {MIN_LIMIT} 到 {MAX_LIMIT} 之间。')
    return limit


def resource_scope(conn, user):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(
        conn, user if isinstance(user, dict) else {}, 'asset', 'view',
    )


def _project_device(row) -> dict:
    source = row if isinstance(row, dict) else {}
    return {field: _text(source.get(field)) for field in _DEVICE_FIELDS}


def _project_option(row) -> dict:
    source = row if isinstance(row, dict) else {}
    return {'value': _text(source.get('value')), 'count': _as_int(source.get('count'))}


def _project_options(rows) -> list[dict]:
    return [_project_option(row) for row in (rows if isinstance(rows, (list, tuple)) else [])]


def load_notification_groups(tenant_id=None, *, now=None) -> dict:
    rows = _service().list_notification_groups(tenant_id)
    items = [
        {'name': _text(row.get('name')), 'member_count': _as_int(row.get('member_count'))}
        for row in (rows or [])
        if isinstance(row, dict)
    ]
    return {'items': items, 'generated_at': _timestamp(now)}


def load_scope_catalog(conn, user, *, search='', device_ids=None, now=None) -> dict:
    scope = resource_scope(conn, user)
    payload = _service().get_scope_catalog(
        scope.tenant_id,
        search=search,
        device_ids=list(device_ids or []),
        site_ids=scope.site_ids,
        device_group_ids=scope.device_group_ids,
    )
    source = payload if isinstance(payload, dict) else {}
    devices = source.get('devices')
    missing = source.get('missing_device_ids')
    return {
        'sites': _project_options(source.get('sites')),
        'roles': _project_options(source.get('roles')),
        'categories': _project_options(source.get('categories')),
        'platforms': _project_options(source.get('platforms')),
        'devices': [
            _project_device(row)
            for row in (devices if isinstance(devices, (list, tuple)) else [])
        ],
        'device_total': _as_int(source.get('device_total')),
        'missing_device_ids': [
            _text(item) for item in (missing if isinstance(missing, (list, tuple)) else [])
        ],
        'generated_at': _timestamp(now),
    }


def load_rule_preview(*, now=None) -> dict:
    payload = _service().get_rules_preview()
    source = payload if isinstance(payload, dict) else {}
    repeated = source.get('top_repeated_alerts')
    groups = source.get('open_alert_groups')
    return {
        'alerts_24h': _as_int(source.get('alerts_24h')),
        'resolved_24h': _as_int(source.get('resolved_24h')),
        'repeated_key_count': _as_int(source.get('repeated_key_count')),
        'top_repeated_alerts': [
            {
                'dedupe_key': _text(row.get('dedupe_key')),
                'title': _text(row.get('title')),
                'severity': _text(row.get('severity')),
                'event_count': _as_int(row.get('event_count')),
                'last_seen': _text(row.get('last_seen')),
            }
            for row in (repeated if isinstance(repeated, (list, tuple)) else [])
            if isinstance(row, dict)
        ],
        'open_alert_groups': [
            {
                'title': _text(row.get('title')),
                'severity': _text(row.get('severity')),
                'open_count': _as_int(row.get('open_count')),
            }
            for row in (groups if isinstance(groups, (list, tuple)) else [])
            if isinstance(row, dict)
        ],
        'generated_at': _timestamp(now),
    }


def _project_snapshot(value) -> dict:
    source = value if isinstance(value, dict) else {}
    snapshot: dict = {}
    for field in _SNAPSHOT_FIELDS:
        if field in _SNAPSHOT_BOOL_FIELDS:
            snapshot[field] = bool(source.get(field))
        elif field in _SNAPSHOT_INT_FIELDS:
            snapshot[field] = _as_int(source.get(field))
        elif field in _SNAPSHOT_LIST_FIELDS:
            items = source.get(field)
            snapshot[field] = [
                _text(item) for item in (items if isinstance(items, (list, tuple)) else [])
            ]
        elif field == 'threshold':
            raw = source.get(field)
            try:
                snapshot[field] = None if raw is None else round(float(raw), 1)
            except (TypeError, ValueError):
                snapshot[field] = None
        else:
            snapshot[field] = _text(source.get(field))
    return snapshot


def load_rule_history(*, limit=20, rule_id='', tenant_id=None, now=None) -> dict:
    rows = _service().list_rule_history(
        limit=limit, rule_id=rule_id or None, tenant_id=tenant_id,
    )
    items = [
        {
            'id': _text(row.get('id')),
            'rule_id': _text(row.get('rule_id')),
            'changed_by': _text(row.get('changed_by')),
            'created_at': _text(row.get('created_at')),
            'snapshot': _project_snapshot(row.get('snapshot')),
        }
        for row in (rows or [])
        if isinstance(row, dict)
    ]
    return {'items': items, 'generated_at': _timestamp(now)}
