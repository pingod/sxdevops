"""设备采集计划与 NSOT 模板管理（适配层）。

引擎 ``collection_plan_service`` 负责「设备 × 采集器」的默认值与覆盖解析、
NSOT 模板目录与批量计划预览/应用；``nsot_collection_preview_service`` 把模板
映射到 Quick Ops 分类与只读命令目录。本适配层：

- 读接口按 ``allowed_resource_scope(asset/view)`` 收敛，受限账号没有授权设备
  时返回空结果；
- 写接口要求 ``asset/update`` 范围，范围为空时直接拒绝（fail-closed）；
- 批量应用校验预览快照，快照过期或目标变化映射为 409；
- 输出字段白名单，不透出凭据、团体名、租户标识或引擎原始异常。

设备计划只写 ``devices.collection_policy_json``，不触发采集，也不下发设备配置；
NSOT 模板仅用于操作目录，不参与设备计划的模板选择。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

COLLECTORS = (
    'reachability',
    'health_metrics',
    'interface_status',
    'interface_ip',
    'lldp',
    'arp',
    'mac_table',
    'vlan',
    'routes',
    'bgp',
    'ospf',
    'eigrp',
    'isis',
    'rip',
    'bfd',
    'endpoint_location',
    'prefix_projection',
)

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
MAX_NAME = 128
MAX_ROLE = 64
MAX_ID = 128
MAX_TEXT = 200
MAX_KEYWORD = 200
MAX_TOKEN = 128

_TEMPLATE_FIELDS = (
    'id', 'name_zh', 'name_en', 'description_zh', 'description_en',
    'collector_keys', 'builtin', 'editable', 'deletable',
    'created_at', 'updated_at',
)
_DEVICE_FIELDS = (
    'id', 'hostname', 'ip_address', 'platform', 'role', 'status',
    'site', 'site_id',
)
_PLAN_FIELDS = (
    'profile', 'role', 'platform', 'template_id', 'template_name_zh',
    'template_name_en', 'defaults', 'overrides', 'effective',
    'ignored_overrides',
)
_OPERATION_FIELDS = (
    'collector_key', 'quick_ops_category', 'quick_ops_categories', 'label',
    'transport', 'applicable_templates', 'action_code', 'action_bound',
    'status', 'condition', 'dynamic', 'commands',
)
_COMMAND_FIELDS = (
    'action_code', 'command', 'command_source', 'textfsm_template',
    'textfsm_source', 'status', 'condition',
)
_PROFILE_FIELDS = (
    'id', 'platform_code', 'name_zh', 'name_en', 'vendor',
    'parser_platform', 'release_number', 'release_status',
)


class PlanConflict(Exception):
    """批量预览快照失效或多设备共用同一 IP；映射为 409。"""

    status_code = 409


def _service():
    from netops.engine.services import collection_plan_service

    return collection_plan_service


def _preview_service():
    from netops.engine.services import nsot_collection_preview_service

    return nsot_collection_preview_service


def _params(params):
    if params is None:
        return {}
    if isinstance(params, dict):
        return params
    return dict(params)


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _row_get(row, key, default=None):
    if row is None:
        return default
    if isinstance(row, dict):
        return row.get(key, default)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return default


def page_params(params) -> tuple[int, int]:
    params = _params(params)
    try:
        page = int(params.get('page') or 1)
    except (TypeError, ValueError):
        raise ValueError('page 必须是正整数。') from None
    if page < 1:
        raise ValueError('page 必须是正整数。')
    try:
        page_size = int(
            params.get('page_size') or params.get('limit') or DEFAULT_PAGE_SIZE
        )
    except (TypeError, ValueError):
        raise ValueError('page_size 必须是整数。') from None
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(f'page_size 必须在 1 到 {MAX_PAGE_SIZE} 之间。')
    return page, page_size


def _scope(conn, user, action='view'):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(
        conn, user if isinstance(user, dict) else {}, 'asset', action,
    )


def _write_scope(conn, user):
    scope = _scope(conn, user, 'update')
    if scope.site_ids == () and scope.device_group_ids == ():
        raise PermissionError('没有可管理设备的采集计划权限。')
    return scope


def _scope_kwargs(scope) -> dict[str, Any]:
    return {
        'tenant_id': scope.tenant_id,
        'site_ids': scope.site_ids,
        'device_group_ids': scope.device_group_ids,
    }


# ── 错误文案收敛 ────────────────────────────────────────────────────────────

_TEMPLATE_ERRORS = {
    'template payload must be an object': '模板内容必须是对象。',
    'name_zh and name_en are required': '模板中英文名称均不能为空。',
    'template names must be 128 characters or fewer': '模板名称不能超过 128 个字符。',
    'collector_keys must be an array': 'collector_keys 必须是数组。',
}

_POLICY_ERRORS = {
    'collection policy must be an object': '采集策略必须是对象。',
    'collectors must be an object': 'collectors 必须是对象。',
    'monitoring must be an array of module assignments': 'monitoring 必须是模块分配数组。',
    'monitoring entries must be objects': 'monitoring 条目必须是对象。',
    'monitoring entries cannot contain credentials': 'monitoring 条目不能包含凭据字段。',
}

_BULK_ERRORS = {
    "operation must be 'apply' or 'reset'": 'operation 仅支持 apply 或 reset。',
    'template_id must be an assignable preset template': 'template_id 必须是可分配的预设模板。',
    'filters must be an object': 'filters 必须是对象。',
    'unsupported bulk filter': '不支持的批量筛选字段。',
    'at least one non-empty filter is required': '至少需要一个非空筛选条件。',
    'snapshot_token is required': 'snapshot_token 不能为空。',
}


def _template_error(message: str) -> str:
    if message in _TEMPLATE_ERRORS:
        return _TEMPLATE_ERRORS[message]
    if message.startswith('unsupported collector keys:'):
        keys = message.split(':', 1)[1].strip()
        return f'不支持的采集器：{keys}。'
    return '模板内容不合法。'


def _policy_error(message: str) -> str:
    if message in _POLICY_ERRORS:
        return _POLICY_ERRORS[message]
    if message.startswith('unknown collection template'):
        name = message.split("'")[1] if "'" in message else ''
        return f'未知的采集模板：{name}。' if name else '未知的采集模板。'
    if message.startswith("collector '") and 'enabled/disabled' in message:
        key = message.split("'")[1]
        return f'采集器 {key} 的开关必须是布尔值或 enabled/disabled。'
    return '采集策略不合法。'


def _bulk_error(message: str) -> str:
    if message in _BULK_ERRORS:
        return _BULK_ERRORS[message]
    if message.startswith("filter '") and 'must be a string' in message:
        key = message.split("'")[1]
        return f'筛选字段 {key} 必须是字符串。'
    if message.startswith('ip must be a valid'):
        return 'IP 地址不合法，请输入有效的 IPv4 或 IPv6 地址。'
    return '批量采集计划参数不合法。'


# ── 输出白名单 ──────────────────────────────────────────────────────────────

def _bool_map(value) -> dict[str, bool]:
    if not isinstance(value, dict):
        return {}
    return {key: bool(value[key]) for key in COLLECTORS if key in value}


def _template(item) -> dict[str, Any]:
    keys = _row_get(item, 'collector_keys') or []
    return {
        'id': _text(_row_get(item, 'id'), MAX_ID),
        'name_zh': _text(_row_get(item, 'name_zh'), MAX_NAME),
        'name_en': _text(_row_get(item, 'name_en'), MAX_NAME),
        'description_zh': _text(_row_get(item, 'description_zh'), 500),
        'description_en': _text(_row_get(item, 'description_en'), 500),
        'collector_keys': [
            _text(key, 64) for key in keys if _text(key, 64)
        ] if isinstance(keys, list) else [],
        'builtin': bool(_row_get(item, 'builtin')),
        'editable': bool(_row_get(item, 'editable', True)),
        'deletable': bool(_row_get(item, 'deletable', True)),
        'created_at': _text(_row_get(item, 'created_at'), 64),
        'updated_at': _text(_row_get(item, 'updated_at'), 64),
    }


def _device(row) -> dict[str, Any]:
    hostname = _text(_row_get(row, 'hostname'), MAX_TEXT)
    ip_address = _text(_row_get(row, 'ip_address'), MAX_ID)
    return {
        'id': _text(_row_get(row, 'id'), MAX_ID),
        'hostname': hostname or ip_address,
        'ip_address': ip_address,
        'platform': _text(_row_get(row, 'platform'), 64),
        'role': _text(_row_get(row, 'role'), 64),
        'status': _text(_row_get(row, 'status'), 32),
        'site': _text(_row_get(row, 'site'), MAX_ID),
        'site_id': _text(_row_get(row, 'site_id'), MAX_ID),
    }


def _plan(plan) -> dict[str, Any]:
    plan = plan if isinstance(plan, dict) else {}
    return {
        'profile': _text(plan.get('profile'), 64),
        'role': _text(plan.get('role'), 64),
        'platform': _text(plan.get('platform'), 64),
        'template_id': _text(plan.get('template_id'), MAX_ID),
        'template_name_zh': _text(plan.get('template_name_zh'), MAX_NAME),
        'template_name_en': _text(plan.get('template_name_en'), MAX_NAME),
        'defaults': _bool_map(plan.get('defaults')),
        'overrides': _bool_map(plan.get('overrides')),
        'effective': _bool_map(plan.get('effective')),
        'ignored_overrides': [
            _text(key, 64) for key in (plan.get('ignored_overrides') or [])
            if _text(key, 64)
        ],
    }


def _command(item) -> dict[str, Any]:
    item = item if isinstance(item, dict) else {}
    return {
        'action_code': _text(item.get('action_code'), MAX_ID),
        'command': _text(item.get('command'), 500),
        'command_source': _text(item.get('command_source'), 64),
        'textfsm_template': _text(item.get('textfsm_template'), MAX_TEXT),
        'textfsm_source': _text(item.get('textfsm_source'), 64),
        'status': _text(item.get('status'), 32),
        'condition': _text(item.get('condition'), 500),
    }


def _operation(item) -> dict[str, Any]:
    item = item if isinstance(item, dict) else {}
    commands = item.get('commands') or []
    return {
        'collector_key': _text(item.get('collector_key'), 64),
        'quick_ops_category': _text(item.get('quick_ops_category'), 64),
        'quick_ops_categories': [
            _text(value, 64) for value in (item.get('quick_ops_categories') or [])
            if _text(value, 64)
        ],
        'label': _text(item.get('label'), MAX_NAME),
        'transport': _text(item.get('transport'), MAX_TEXT),
        'applicable_templates': [
            _text(value, MAX_ID) for value in (item.get('applicable_templates') or [])
            if _text(value, MAX_ID)
        ],
        'action_code': _text(item.get('action_code'), MAX_ID),
        'action_bound': bool(item.get('action_bound')),
        'status': _text(item.get('status'), 32),
        'condition': _text(item.get('condition'), 500),
        'dynamic': bool(item.get('dynamic')),
        'commands': [_command(command) for command in commands if isinstance(command, dict)],
    }


def _profile(item) -> dict[str, Any]:
    item = item if isinstance(item, dict) else {}
    return {
        'id': _text(item.get('id'), MAX_ID),
        'platform_code': _text(item.get('platform_code'), 64),
        'name_zh': _text(item.get('name_zh'), MAX_NAME),
        'name_en': _text(item.get('name_en'), MAX_NAME),
        'vendor': _text(item.get('vendor'), 64),
        'parser_platform': _text(item.get('parser_platform'), 64),
        'release_number': item.get('release_number'),
        'release_status': _text(item.get('release_status'), 32),
    }


# ── 采集目录与模板 ──────────────────────────────────────────────────────────

def catalog(conn) -> dict[str, Any]:
    """采集器目录与模板目录（内置 + 持久化 NSOT 模板）。"""
    entries = _service().collection_catalog() or []
    templates = _service().collection_templates(conn) or []
    return {
        'catalog': [
            {
                'key': _text(item.get('key'), 64),
                'name_zh': _text(item.get('name_zh'), MAX_NAME),
                'transport': _text(item.get('transport'), MAX_TEXT),
                'default_interval': _text(item.get('default_interval'), 64),
            }
            for item in entries if isinstance(item, dict)
        ],
        'templates': [_template(item) for item in templates],
    }


def list_templates(conn) -> dict[str, Any]:
    templates = _service().collection_templates(conn) or []
    items = [_template(item) for item in templates]
    return {'items': items, 'total': len(items)}


def _normalized_template(data) -> dict[str, Any]:
    payload = data if isinstance(data, dict) else {}
    try:
        return _service().validate_nsot_template_payload(payload)
    except ValueError as exc:
        raise ValueError(_template_error(str(exc))) from exc


def _managed_template(conn, template_id: str) -> dict[str, Any]:
    for item in _service().collection_templates(conn) or []:
        if str(_row_get(item, 'id') or '') == template_id:
            return _template(item)
    raise LookupError('NSOT 采集模板不存在。')


def create_template(conn, data, actor='') -> dict[str, Any]:
    payload = _normalized_template(data)
    template_id = f'nsot-{uuid.uuid4().hex[:12]}'
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    conn.execute(
        """INSERT INTO nsot_collection_templates
          (id, name_zh, name_en, description_zh, description_en,
           collector_keys, builtin, created_by, created_at, updated_at)
         VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?)""",
        (
            template_id,
            payload['name_zh'],
            payload['name_en'],
            payload['description_zh'],
            payload['description_en'],
            json.dumps(payload['collector_keys'], ensure_ascii=False),
            _text(actor, MAX_TEXT),
            now,
            now,
        ),
    )
    conn.commit()
    return _managed_template(conn, template_id)


def update_template(conn, template_id: str, data) -> dict[str, Any]:
    target = _text(template_id, MAX_ID)
    if not target:
        raise LookupError('NSOT 采集模板不存在。')
    payload = _normalized_template(data)
    existing = conn.execute(
        'SELECT builtin FROM nsot_collection_templates WHERE id = ?', (target,),
    ).fetchone()
    if not existing:
        raise LookupError('NSOT 采集模板不存在。')
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    conn.execute(
        """UPDATE nsot_collection_templates
              SET name_zh = ?, name_en = ?, description_zh = ?, description_en = ?,
                  collector_keys = ?, updated_at = ?
            WHERE id = ?""",
        (
            payload['name_zh'],
            payload['name_en'],
            payload['description_zh'],
            payload['description_en'],
            json.dumps(payload['collector_keys'], ensure_ascii=False),
            now,
            target,
        ),
    )
    conn.commit()
    return _managed_template(conn, target)


def delete_template(conn, template_id: str) -> dict[str, Any]:
    target = _text(template_id, MAX_ID)
    if not target:
        raise LookupError('NSOT 采集模板不存在。')
    existing = conn.execute(
        'SELECT builtin FROM nsot_collection_templates WHERE id = ?', (target,),
    ).fetchone()
    if not existing:
        raise LookupError('NSOT 采集模板不存在。')
    conn.execute('DELETE FROM nsot_collection_templates WHERE id = ?', (target,))
    conn.commit()
    return {'deleted': True, 'id': target, 'builtin': bool(_row_get(existing, 'builtin'))}


# ── 操作目录 ────────────────────────────────────────────────────────────────

def operation_catalog(conn, user, params=None) -> dict[str, Any]:
    params = _params(params)
    platform_profile_id = _text(params.get('platform_profile_id'), MAX_ID) or None
    role = _text(params.get('role'), MAX_ROLE) or 'switch'
    data = _preview_service().build_operation_catalog(
        conn,
        user if isinstance(user, dict) else {},
        platform_profile_id=platform_profile_id,
        role=role,
    ) or {}
    selected = data.get('selected_profile')
    return {
        'templates': [
            {**_template(item), 'condition': _text(item.get('condition'), 500),
             'dynamic': bool(item.get('dynamic'))}
            for item in (data.get('templates') or []) if isinstance(item, dict)
        ],
        'profiles': [_profile(item) for item in (data.get('profiles') or [])],
        'selected_profile': _profile(selected) if selected else None,
        'operations': [_operation(item) for item in (data.get('operations') or [])],
    }


# ── 批量计划 ────────────────────────────────────────────────────────────────

def bulk_options(conn, user) -> dict[str, Any]:
    scope = _scope(conn, user, 'view')
    options = _service().bulk_collection_plan_options(
        conn, **_scope_kwargs(scope),
    ) or {}
    result: dict[str, Any] = {}
    for key, rows in options.items():
        result[_text(key, 32)] = [
            {
                'value': _text(row.get('value'), MAX_TEXT),
                'label': _text(row.get('label') or row.get('value'), MAX_TEXT),
                'count': int(row.get('count') or 0),
            }
            for row in (rows or []) if isinstance(row, dict)
        ]
    return result


def plan_by_ip(conn, user, ip) -> dict[str, Any]:
    service = _service()
    scope = _scope(conn, user, 'view')
    try:
        result = service.collection_plan_for_ip(
            conn, _text(ip, MAX_ID), **_scope_kwargs(scope),
        )
    except service.MultipleDevicesForIPAddress as exc:
        raise PlanConflict('多个授权设备使用该 IP，请改用设备 ID 查询。') from exc
    except ValueError as exc:
        raise ValueError(_bulk_error(str(exc))) from exc
    if result is None:
        raise LookupError('设备不存在。')
    return {
        'device': _device(result.get('device') or {}),
        'plan': _plan(result.get('plan')),
    }


def _bulk_scope(conn, user):
    return _write_scope(conn, user)


def _bulk_payload(data) -> dict[str, Any]:
    payload = data if isinstance(data, dict) else {}
    return {
        'operation': _text(payload.get('operation'), 16),
        'template_id': _text(payload.get('template_id'), MAX_ID) or None,
        'filters': payload.get('filters'),
        'snapshot_token': _text(payload.get('snapshot_token'), MAX_TOKEN),
    }


def bulk_preview(conn, user, data) -> dict[str, Any]:
    payload = _bulk_payload(data)
    scope = _bulk_scope(conn, user)
    try:
        preview = _service().preview_bulk_collection_plan(
            conn,
            operation=payload['operation'],
            template_id=payload['template_id'],
            filters=payload['filters'],
            **_scope_kwargs(scope),
        )
    except ValueError as exc:
        raise ValueError(_bulk_error(str(exc))) from exc
    return {
        'matched_count': int(preview.get('matched_count') or 0),
        'overridden_count': int(preview.get('overridden_count') or 0),
        'sample': [
            {
                'device_id': _text(item.get('device_id'), MAX_ID),
                'hostname': _text(item.get('hostname'), MAX_TEXT),
                'ip_address': _text(item.get('ip_address'), MAX_ID),
                'role': _text(item.get('role'), 64),
                'site': _text(item.get('site'), MAX_ID),
                'platform': _text(item.get('platform'), 64),
                'current_template': _text(item.get('current_template'), MAX_ID),
            }
            for item in (preview.get('sample') or []) if isinstance(item, dict)
        ],
        'snapshot_token': _text(preview.get('snapshot_token'), 128),
        'operation': _text(preview.get('operation'), 16),
        'template_id': _text(preview.get('template_id'), MAX_ID),
    }


def bulk_apply(conn, user, data) -> dict[str, Any]:
    payload = _bulk_payload(data)
    scope = _bulk_scope(conn, user)
    service = _service()
    try:
        result = service.apply_bulk_collection_plan(
            conn,
            operation=payload['operation'],
            template_id=payload['template_id'],
            filters=payload['filters'],
            snapshot_token=payload['snapshot_token'],
            **_scope_kwargs(scope),
        )
    except service.BulkSnapshotConflict as exc:
        message = str(exc)
        if 'target changed' in message:
            raise PlanConflict('批量目标已变化，请重新预览后再应用。') from exc
        raise PlanConflict('批量预览已过期，请重新预览后再应用。') from exc
    except ValueError as exc:
        raise ValueError(_bulk_error(str(exc))) from exc
    return {
        'affected_count': int(result.get('affected_count') or 0),
        'operation': _text(result.get('operation'), 16),
        'template_id': _text(result.get('template_id'), MAX_ID),
    }


# ── 设备计划 ────────────────────────────────────────────────────────────────

def _device_where(scope, device_id=None) -> tuple[str, tuple[Any, ...]]:
    from netops.engine.services.rack_scope_service import RackScope, device_scope_predicate

    clauses: list[str] = []
    params: list[Any] = []
    if device_id:
        clauses.append('d.id = ?')
        params.append(device_id)
    if scope.tenant_id:
        clauses.append("COALESCE(d.tenant_id, 'tenant-default') = ?")
        params.append(scope.tenant_id)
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
        params.extend(predicate_params)
    where = ' WHERE ' + ' AND '.join(clauses) if clauses else ''
    return where, tuple(params)


def _device_rows(conn, scope) -> list[dict[str, Any]]:
    where, params = _device_where(scope)
    rows = conn.execute(
        'SELECT d.id, d.hostname, d.ip_address, d.platform, d.role, d.status, '
        'd.site, d.site_id, d.collection_policy_json FROM devices d'
        + where + " ORDER BY COALESCE(d.hostname, ''), d.id",
        params,
    ).fetchall()
    return [dict(row) for row in rows or []]


def _device_row(conn, device_id: str, scope):
    where, params = _device_where(scope, device_id)
    row = conn.execute(
        'SELECT d.id, d.hostname, d.ip_address, d.platform, d.role, d.status, '
        'd.site, d.site_id, d.collection_policy_json FROM devices d' + where,
        params,
    ).fetchone()
    return dict(row) if row else None


def list_device_plans(conn, user, params=None) -> dict[str, Any]:
    params = _params(params)
    page, page_size = page_params(params)
    keyword = _text(params.get('q') or params.get('keyword'), MAX_KEYWORD).lower()
    rows = _device_rows(conn, _scope(conn, user, 'view'))
    items = [
        {'device': _device(row), 'plan': _plan(_service().resolve_collection_plan(row))}
        for row in rows
    ]
    if keyword:
        items = [
            item for item in items
            if keyword in item['device']['hostname'].lower()
            or keyword in item['device']['ip_address'].lower()
            or keyword in item['device']['id'].lower()
            or keyword in item['device']['site'].lower()
        ]
    total = len(items)
    start = (page - 1) * page_size
    return {
        'items': items[start:start + page_size],
        'total': total,
        'page': page,
        'page_size': page_size,
    }


def get_device_plan(conn, user, device_id) -> dict[str, Any]:
    row = _device_row(conn, _text(device_id, MAX_ID), _scope(conn, user, 'view'))
    if not row:
        raise LookupError('设备不存在。')
    return {
        'device': _device(row),
        'policy': _service().parse_collection_policy(row.get('collection_policy_json')),
        'plan': _plan(_service().resolve_collection_plan(row)),
    }


def _validate_policy(payload) -> dict[str, Any]:
    try:
        return _service().validate_policy(payload)
    except ValueError as exc:
        raise ValueError(_policy_error(str(exc))) from exc


def _stored_policy(payload, normalized, row) -> dict[str, Any]:
    if 'template' in payload:
        template_id = normalized.get('template') or 'role_default'
    else:
        template_id = _service().resolve_collection_plan(row)['template_id']
    overrides = normalized.get('collectors') or {}
    if 'template' in payload and 'collectors' not in payload:
        overrides = {}
    stored: dict[str, Any] = {'template': template_id, 'collectors': overrides}
    previous = _service().parse_collection_policy(row.get('collection_policy_json'))
    monitoring = normalized.get('monitoring')
    if monitoring is None:
        monitoring = previous.get('monitoring') or previous.get('monitoring_modules')
    if monitoring is not None:
        stored['monitoring'] = monitoring
    return stored


def _write_device_policy(conn, device_id: str, scope, stored: dict[str, Any]):
    where, params = _device_where(scope, device_id)
    cursor = conn.execute(
        'UPDATE devices AS d SET collection_policy_json = ?' + where,
        (json.dumps(stored, ensure_ascii=False), *params),
    )
    if int(getattr(cursor, 'rowcount', 0) or 0) != 1:
        raise LookupError('设备不存在。')
    conn.commit()


def update_device_plan(conn, user, device_id, data) -> dict[str, Any]:
    payload = data if isinstance(data, dict) else {}
    raw_policy = payload.get('policy', payload)
    if not isinstance(raw_policy, dict):
        raise ValueError('采集策略必须是对象。')
    normalized = _validate_policy(raw_policy)
    target = _text(device_id, MAX_ID)
    scope = _write_scope(conn, user)
    row = _device_row(conn, target, scope)
    if not row:
        raise LookupError('设备不存在。')
    stored = _stored_policy(raw_policy, normalized, row)
    _write_device_policy(conn, target, scope, stored)
    updated = _device_row(conn, target, scope) or row
    return {
        'device_id': target,
        'policy': _service().parse_collection_policy(updated.get('collection_policy_json')),
        'plan': _plan(_service().resolve_collection_plan(updated)),
        'ignored_keys': [
            _text(key, 64) for key in (normalized.get('ignored_keys') or [])
            if _text(key, 64)
        ],
    }


def reset_device_plan(conn, user, device_id) -> dict[str, Any]:
    target = _text(device_id, MAX_ID)
    scope = _write_scope(conn, user)
    row = _device_row(conn, target, scope)
    if not row:
        raise LookupError('设备不存在。')
    _write_device_policy(conn, target, scope, {'template': 'role_default', 'collectors': {}})
    updated = _device_row(conn, target, scope) or row
    return {
        'device_id': target,
        'policy': _service().parse_collection_policy(updated.get('collection_policy_json')),
        'plan': _plan(_service().resolve_collection_plan(updated)),
    }
