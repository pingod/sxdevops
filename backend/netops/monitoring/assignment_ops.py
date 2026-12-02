"""采集分配浏览与设备分配预览（适配层）。

引擎 ``monitoring_compiler.build_assignments`` 负责把「设备 × 采集计划 × 模块
变体」编译成稳定的采集分配；``monitoring_collection_assignments`` 保存最近一次
编译落库的结果。本适配层提供两个只读能力：

- 分配浏览：按调用者资源范围（``allowed_resource_scope(asset/view)``）收敛到
  授权设备，支持采集器、设备、模块变体、启用状态与关键词筛选，服务端分页，
  并返回按采集器分组的计数；
- 设备分配预览：复用编译输入加载与引擎 ``build_assignments``，只对目标设备
  计算「如果现在编译会得到哪些分配」，不写库、不触发采集、不下发配置。

两个接口都只返回白名单字段，丢弃 ``credential_id``、``auth_alias``、
``assignment_hash``、租户标识与引擎原始异常；预览的问题项翻译为中文。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .collection_plan_ops import page_params

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
MAX_ID = 128
MAX_TEXT = 200
MAX_KEYWORD = 200
MAX_COLLECTOR = 64

_ENABLED_TRUE = ('1', 'true', 'yes', 'enabled', 'on')
_ENABLED_FALSE = ('0', 'false', 'no', 'disabled', 'off')

_ASSIGNMENT_SQL = """
SELECT a.id, a.asset_id, a.collector_id, a.module_variant_id,
       a.interval_seconds, a.scrape_timeout_seconds, a.enabled,
       a.source_type, a.source_plan_id, a.last_compiled_at,
       a.last_config_version, a.updated_at,
       d.hostname, d.ip_address,
       c.name AS collector_name,
       v.variant_key AS variant_key,
       m.module_key AS module_key
  FROM monitoring_collection_assignments a
  JOIN devices d ON d.id = a.asset_id
  LEFT JOIN monitoring_collectors c ON c.id = a.collector_id
  LEFT JOIN snmp_module_variants v ON v.id = a.module_variant_id
  LEFT JOIN snmp_modules m ON m.id = v.module_id
"""


def _params(params):
    if params is None:
        return {}
    if isinstance(params, dict):
        return params
    return dict(params)


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return default


def _row_get(row, key, default=None):
    if row is None:
        return default
    if isinstance(row, dict):
        return row.get(key, default)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return default


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _scope(conn, user, action='view'):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(
        conn, user if isinstance(user, dict) else {}, 'asset', action,
    )


def _scope_limited(scope) -> bool:
    return not (scope.site_ids is None and scope.device_group_ids is None)


def _device_where(scope, device_id='') -> tuple[str, tuple[Any, ...]]:
    from netops.engine.services.rack_scope_service import (
        RackScope, device_scope_predicate,
    )

    clauses: list[str] = []
    values: list[Any] = []
    if device_id:
        clauses.append('d.id = ?')
        values.append(device_id)
    if scope.tenant_id:
        clauses.append("COALESCE(d.tenant_id, 'tenant-default') = ?")
        values.append(scope.tenant_id)
    predicate, predicate_params = device_scope_predicate(
        RackScope(
            tenant_id=scope.tenant_id,
            site_ids=scope.site_ids,
            device_group_ids=scope.device_group_ids,
        ),
        device_alias='d',
    )
    if predicate:
        clauses.append(predicate)
        values.extend(predicate_params)
    where = ' WHERE ' + ' AND '.join(clauses) if clauses else ''
    return where, tuple(values)


def _enabled_param(params) -> bool | None:
    raw = _params(params).get('enabled')
    if raw in (None, ''):
        return None
    value = str(raw).strip().lower()
    if value in _ENABLED_TRUE:
        return True
    if value in _ENABLED_FALSE:
        return False
    raise ValueError('enabled 仅支持 true 或 false。')


def _record(row) -> dict[str, Any]:
    return {
        'id': _text(_row_get(row, 'id'), MAX_ID),
        'asset_id': _text(_row_get(row, 'asset_id'), MAX_ID),
        'hostname': _text(_row_get(row, 'hostname'), MAX_TEXT),
        'ip_address': _text(_row_get(row, 'ip_address'), MAX_ID),
        'collector_id': _text(_row_get(row, 'collector_id'), MAX_ID),
        'collector_name': _text(_row_get(row, 'collector_name'), MAX_TEXT),
        'module_key': _text(_row_get(row, 'module_key'), MAX_COLLECTOR),
        'variant_key': _text(_row_get(row, 'variant_key'), MAX_COLLECTOR),
        'module_variant_id': _text(_row_get(row, 'module_variant_id'), MAX_ID),
        'interval_seconds': _int(_row_get(row, 'interval_seconds')),
        'scrape_timeout_seconds': _int(
            _row_get(row, 'scrape_timeout_seconds'),
        ),
        'enabled': bool(_int(_row_get(row, 'enabled'), 1)),
        'source_type': _text(_row_get(row, 'source_type'), 32),
        'source_plan_id': _text(_row_get(row, 'source_plan_id'), MAX_ID),
        'last_compiled_at': _text(_row_get(row, 'last_compiled_at'), 64),
        'last_config_version': _row_get(row, 'last_config_version'),
        'updated_at': _text(_row_get(row, 'updated_at'), 64),
    }


def summarize(records) -> dict[str, Any]:
    by_collector: dict[str, dict[str, Any]] = {}
    devices: set[str] = set()
    variants: set[str] = set()
    enabled = 0
    for item in records:
        if item['enabled']:
            enabled += 1
        collector_id = item['collector_id'] or ''
        entry = by_collector.setdefault(collector_id, {
            'collector_id': collector_id,
            'collector_name': item['collector_name'],
            'total': 0,
            'enabled': 0,
        })
        entry['total'] += 1
        if item['enabled']:
            entry['enabled'] += 1
        if item['asset_id']:
            devices.add(item['asset_id'])
        if item['module_variant_id']:
            variants.add(item['module_variant_id'])
    return {
        'total': len(records),
        'enabled': enabled,
        'disabled': len(records) - enabled,
        'device_count': len(devices),
        'variant_count': len(variants),
        'collector_count': len(by_collector),
        'by_collector': sorted(
            by_collector.values(),
            key=lambda item: (item['collector_name'], item['collector_id']),
        ),
    }


def list_assignments(conn, user, params=None) -> dict[str, Any]:
    """分页返回授权设备上已编译的采集分配。"""
    params = _params(params)
    page, page_size = page_params(params)
    enabled_filter = _enabled_param(params)
    collector_id = _text(params.get('collector_id'), MAX_ID)
    device_id = _text(params.get('device_id') or params.get('asset_id'), MAX_ID)
    variant_id = _text(params.get('module_variant_id'), MAX_ID)
    keyword = _text(params.get('q') or params.get('keyword'), MAX_KEYWORD).lower()

    scope = _scope(conn, user, 'view')
    where, values = _device_where(scope, device_id=device_id)
    clauses = [where[len(' WHERE '):]] if where else []
    sql_values: list[Any] = list(values)
    if collector_id:
        clauses.append('a.collector_id = ?')
        sql_values.append(collector_id)
    if variant_id:
        clauses.append('a.module_variant_id = ?')
        sql_values.append(variant_id)
    sql = _ASSIGNMENT_SQL
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    sql += ' ORDER BY COALESCE(d.hostname, \'\'), a.asset_id, m.module_key, v.variant_key'
    rows = conn.execute(sql, tuple(sql_values)).fetchall()

    records = [_record(row) for row in rows or []]
    if enabled_filter is not None:
        records = [item for item in records if item['enabled'] is enabled_filter]
    if keyword:
        records = [
            item for item in records
            if keyword in item['hostname'].lower()
            or keyword in item['ip_address'].lower()
            or keyword in item['asset_id'].lower()
            or keyword in item['module_key'].lower()
            or keyword in item['variant_key'].lower()
        ]

    summary = summarize(records)
    total = len(records)
    start = (page - 1) * page_size
    return {
        'items': records[start:start + page_size],
        'total': total,
        'page': page,
        'page_size': page_size,
        'summary': summary,
        'collectors': [
            {'id': item['collector_id'], 'name': item['collector_name']}
            for item in summary['by_collector']
            if item['collector_id']
        ],
        'scope_limited': _scope_limited(scope),
        'generated_at': _now(),
    }


def list_device_assignments(conn, user, device_id) -> dict[str, Any]:
    """单台设备的采集分配；设备不存在或不在授权范围内返回 404。"""
    device_id = _text(device_id, MAX_ID)
    if not device_id:
        raise ValueError('device_id 不能为空。')
    scope = _scope(conn, user, 'view')
    if not _device_row(conn, device_id, scope):
        raise LookupError('设备不存在或不在授权范围内。')
    return list_assignments(conn, user, {'device_id': device_id, 'page_size': MAX_PAGE_SIZE})


# ── 设备分配预览 ────────────────────────────────────────────────────────────

_ISSUE_MESSAGES = {
    'ASSIGNMENT_IDENTITY_MISSING': '分配缺少设备或采集变体标识。',
    'TIMEOUT_INVALID': '采集超时时间必须小于采集周期。',
}


def _issue_message(raw: str) -> str:
    code = raw.split(':', 1)[0]
    if code in _ISSUE_MESSAGES:
        return _ISSUE_MESSAGES[code]
    if code == 'AUTH_NOT_CONFIGURED':
        return '设备尚未绑定可用的 SNMP 凭据。'
    if code == 'AUTH_NOT_FOUND':
        return '设备绑定的 SNMP 凭据不存在。'
    if code == 'CollectionAssignmentConflict':
        return '同一设备同一采集变体出现冲突的分配参数。'
    if code == 'interval':
        return '采集周期不合法。'
    if code == 'scrape_timeout':
        return '采集超时时间不合法。'
    return '采集分配校验未通过。'


def _compile_error_message(message: str) -> str:
    text = str(message or '')
    code = text.split(':', 1)[0]
    if code == 'AUTH_NOT_CONFIGURED':
        return '设备尚未绑定可用的 SNMP 凭据，无法生成采集分配。'
    if code == 'AUTH_NOT_FOUND':
        return '设备绑定的 SNMP 凭据不存在，无法生成采集分配。'
    if code == 'COLLECTOR_NOT_FOUND':
        return '设备关联的采集器不存在或未启用。'
    if code == 'MODULE_NOT_FOUND':
        return '采集计划引用的采集模块不存在。'
    if code == 'MODULE_VARIANT_NOT_FOUND':
        return '采集计划引用的采集模块变体不存在。'
    return '采集分配预览失败，请检查采集计划与模块配置。'


def _preview_item(item) -> dict[str, Any]:
    return {
        'asset_id': _text(_row_get(item, 'asset_id'), MAX_ID),
        'hostname': _text(_row_get(item, 'hostname'), MAX_TEXT),
        'collector_id': _text(_row_get(item, 'collector_id'), MAX_ID),
        'module_key': _text(_row_get(item, 'module_key'), MAX_COLLECTOR),
        'variant_key': _text(_row_get(item, 'variant_key'), MAX_COLLECTOR),
        'module_variant_id': _text(_row_get(item, 'module_variant_id'), MAX_ID),
        'interval_seconds': _int(_row_get(item, 'interval_seconds')),
        'scrape_timeout_seconds': _int(
            _row_get(item, 'scrape_timeout_seconds'),
        ),
        'enabled': bool(_row_get(item, 'enabled', True)),
        'source_type': _text(_row_get(item, 'source_type'), 32),
        'source_plan_id': _text(_row_get(item, 'source_plan_id'), MAX_ID),
    }


def _device_row(conn, device_id: str, scope):
    where, values = _device_where(scope, device_id=device_id)
    row = conn.execute(
        'SELECT d.id, d.hostname, d.ip_address, d.platform, d.role, '
        'd.site, d.site_id FROM devices d' + where,
        values,
    ).fetchone()
    return dict(row) if row else None


def _default_collector(conn) -> str:
    """预览使用的默认采集器：优先第一个启用的采集器。"""
    try:
        row = conn.execute(
            'SELECT id FROM monitoring_collectors WHERE enabled = 1 '
            "AND collector_type = 'LOCAL' ORDER BY id LIMIT 1",
        ).fetchone()
    except Exception:  # noqa: BLE001 - 旧库缺少采集器表时回退默认值
        conn.rollback()
        return 'collector-local'
    value = str(_row_get(row, 'id') or '').strip()
    return value or 'collector-local'


def _load_inputs(conn, collector_id):
    from .collector_compile_service import load_compile_inputs

    return load_compile_inputs(conn, collector_id)


def preview_device_assignments(conn, user, device_id) -> dict[str, Any]:
    """计算单台设备「如果现在编译」会得到的采集分配，不写库。"""
    from netops.engine.services.monitoring_compiler import (
        CompileError, build_assignments, validate_assignments,
    )

    device_id = _text(device_id, MAX_ID)
    if not device_id:
        raise ValueError('device_id 不能为空。')
    scope = _scope(conn, user, 'view')
    device = _device_row(conn, device_id, scope)
    if not device:
        raise LookupError('设备不存在或不在授权范围内。')
    collector_id = _default_collector(conn)

    inputs = _load_inputs(conn, collector_id)
    devices, plans, modules, variants, collectors, _credentials, aliases = inputs[:7]
    target = [
        item for item in devices
        if str(_row_get(item, 'id') or '') == device_id
    ]
    if not target:
        target = [{
            'id': device_id,
            'asset_id': device_id,
            'hostname': device.get('hostname') or '',
            'ip_address': device.get('ip_address') or '',
            'platform': device.get('platform') or '',
            'role': device.get('role') or '',
            'site': device.get('site') or '',
            'site_id': device.get('site_id') or '',
            'collector_id': collector_id,
            'status': 'online',
        }]
    try:
        assignments = build_assignments(
            target, plans, modules, variants, collectors,
            credential_aliases=aliases,
        )
    except CompileError as exc:
        raise ValueError(_compile_error_message(str(exc))) from exc

    issues = [
        _issue_message(str(item)) for item in validate_assignments(assignments)
    ]
    items = [_preview_item(item) for item in assignments]
    return {
        'device': {
            'id': _text(device.get('id'), MAX_ID),
            'hostname': _text(device.get('hostname'), MAX_TEXT),
            'ip_address': _text(device.get('ip_address'), MAX_ID),
            'platform': _text(device.get('platform'), 64),
            'role': _text(device.get('role'), 64),
        },
        'collector_id': collector_id,
        'items': items,
        'issues': issues,
        'can_apply': bool(items) and not issues,
        'generated_at': _now(),
    }
