"""配置模板渲染深化：按设备渲染、渲染历史与跨模板对比。

三个能力都是预览口径：按设备渲染与跨模板对比只做 Jinja2 渲染与参数校验，
不连接设备、不下发配置、不写渲染历史；渲染历史只读
``config_template_render_history``，不返回参数明文或渲染原文之外的内部字段。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

MAX_DEVICES = 100
MAX_COMPARE_TEMPLATES = 5
MIN_COMPARE_TEMPLATES = 2
DEFAULT_HISTORY_LIMIT = 20
MAX_HISTORY_LIMIT = 100
MAX_ID = 128

_DEVICE_COLUMNS = 'd.id, d.hostname, d.ip_address, d.platform, d.model, d.version, d.role, d.site'


def _center():
    from netops.engine.services.config_template_center_service import (
        redact_output,
        render_template_center,
    )

    return {
        'redact_output': redact_output,
        'render_template_center': render_template_center,
    }


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value, limit=MAX_ID) -> str:
    return str(value or '').strip()[:limit]


def _parameters(payload) -> dict[str, Any]:
    raw = payload.get('parameters')
    if raw is None:
        raw = payload.get('values')
    return raw if isinstance(raw, dict) else {}


def _options(payload) -> dict[str, Any]:
    raw = payload.get('options')
    return raw if isinstance(raw, dict) else {}


def _device_ids(payload) -> list[str]:
    raw = payload.get('device_ids')
    if isinstance(raw, str):
        raw = [item.strip() for item in raw.split(',')]
    if not isinstance(raw, (list, tuple)):
        raw = []
    ids: list[str] = []
    for item in raw:
        device_id = _text(item)
        if device_id and device_id not in ids:
            ids.append(device_id)
    if not ids:
        raise ValueError('至少选择一台设备。')
    if len(ids) > MAX_DEVICES:
        raise ValueError(f'单次最多渲染 {MAX_DEVICES} 台设备。')
    return ids


def _compare_template_ids(payload) -> list[str]:
    raw = payload.get('template_ids')
    if isinstance(raw, str):
        raw = [item.strip() for item in raw.split(',')]
    if not isinstance(raw, (list, tuple)):
        raw = []
    ids: list[str] = []
    for item in raw:
        template_id = _text(item)
        if template_id and template_id not in ids:
            ids.append(template_id)
    if len(ids) < MIN_COMPARE_TEMPLATES:
        raise ValueError(f'至少选择 {MIN_COMPARE_TEMPLATES} 个模板进行对比。')
    if len(ids) > MAX_COMPARE_TEMPLATES:
        raise ValueError(f'单次最多对比 {MAX_COMPARE_TEMPLATES} 个模板。')
    return ids


def _history_limit(value) -> int:
    if value in (None, ''):
        return DEFAULT_HISTORY_LIMIT
    try:
        limit = int(value)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是 1–100 的整数。') from None
    if limit < 1 or limit > MAX_HISTORY_LIMIT:
        raise ValueError('limit 必须是 1–100 的整数。')
    return limit


def _scope(conn, user):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(
        conn, user if isinstance(user, dict) else {}, 'asset', 'view',
    )


def _scope_predicate(scope):
    from netops.engine.services.rack_scope_service import (
        RackScope, device_scope_predicate,
    )

    return device_scope_predicate(
        RackScope(
            tenant_id=scope.tenant_id,
            site_ids=scope.site_ids,
            device_group_ids=scope.device_group_ids,
        ),
        device_alias='d',
    )


def _placeholders(count: int) -> str:
    return ', '.join('?' for _ in range(count))


def _count(conn, clauses, values) -> int:
    row = conn.execute(
        f'SELECT COUNT(*) AS count FROM devices d WHERE {" AND ".join(clauses)}',
        tuple(values),
    ).fetchone()
    if isinstance(row, dict):
        return int(row.get('count') or 0)
    try:
        return int(row['count'] or 0)
    except (TypeError, KeyError, IndexError):
        return 0


def _load_devices(conn, device_ids, user):
    """读取授权范围内的设备；不存在返回 404，越权返回 403。"""
    scope = _scope(conn, user)
    predicate, predicate_params = _scope_predicate(scope)
    id_clause = f'd.id IN ({_placeholders(len(device_ids))})'
    id_values: list[Any] = list(device_ids)
    existing = _count(conn, [id_clause], id_values)
    if existing == 0:
        raise LookupError('设备不存在或不在授权范围内。')
    if existing < len(device_ids):
        raise LookupError('部分设备不存在，请重新选择。')
    clauses = [id_clause]
    values: list[Any] = list(id_values)
    if scope.tenant_id:
        clauses.append("COALESCE(d.tenant_id, 'tenant-default') = ?")
        values.append(scope.tenant_id)
    if predicate:
        clauses.append(predicate)
        values.extend(predicate_params)
    rows = conn.execute(
        f'SELECT {_DEVICE_COLUMNS} FROM devices d '
        f'WHERE {" AND ".join(clauses)} ORDER BY d.hostname',
        tuple(values),
    ).fetchall()
    rows = [dict(row) for row in rows or []]
    if len(rows) < existing:
        raise PermissionError('部分设备不在当前账号授权范围内。')
    return rows


def _render(template, schema, values, options):
    center = _center()
    return center['render_template_center'](
        content=template.get('content') or '',
        rollback=template.get('rollback') or '',
        schema=schema,
        values=values,
        vendor=template.get('vendor') or '',
        platform=template.get('platform_family') or '',
        software_version=template.get('software_version') or '',
        options=options,
    )


def _device_context(device) -> dict[str, str]:
    return {
        'device': device,
        'device.hostname': str(device.get('hostname') or ''),
        'device.ip_address': str(device.get('ip_address') or ''),
        'device.model': str(device.get('model') or ''),
        'device.version': str(device.get('version') or ''),
    }


def _render_item(device, template, schema, parameters, options):
    center = _center()
    merged = {**parameters, **_device_context(device)}
    result = _render(template, schema, merged, options)
    return {
        'device_id': device.get('id'),
        'hostname': device.get('hostname') or '',
        'ip_address': device.get('ip_address') or '',
        'platform': device.get('platform') or '',
        'success': bool(result.get('success')),
        'render_status': result.get('render_status') or 'error',
        'rendered_output': center['redact_output'](result.get('rendered_output') or ''),
        'warnings': list(result.get('warnings') or []),
        'errors': list(result.get('errors') or []),
        'risk_level': result.get('risk_level') or 'none',
        'template_version': template.get('current_version') or '1.0',
    }


def render_per_device(conn, template_id, payload, user, actor=''):
    """按设备合并上下文渲染，返回逐台结果；不写库、不连接设备。"""
    from . import template_service

    device_ids = _device_ids(payload)
    template = template_service.get_template(conn, template_id)
    devices = _load_devices(conn, device_ids, user)
    schema = template_service._schema_for(template)
    parameters = _parameters(payload)
    options = _options(payload)
    items = [
        _render_item(device, template, schema, parameters, options)
        for device in devices
    ]
    success_count = sum(1 for item in items if item['success'])
    return {
        'items': items,
        'total': len(items),
        'success_count': success_count,
        'failed_count': len(items) - success_count,
        'template_id': template_id,
        'template_version': template.get('current_version') or '1.0',
        'generated_at': _now(),
    }


def _history_item(row) -> dict[str, Any]:
    row = dict(row or {})
    try:
        validation = json.loads(row.get('validation_result_json') or '{}')
    except (TypeError, ValueError):
        validation = {}
    if not isinstance(validation, dict):
        validation = {}
    return {
        'id': row.get('id'),
        'template_version': row.get('template_version') or '',
        'parameter_profile_id': row.get('parameter_profile_id') or '',
        'render_status': row.get('render_status') or '',
        'risk_level': validation.get('risk_level') or 'none',
        'warnings': list(validation.get('warnings') or []),
        'errors': list(validation.get('errors') or []),
        'created_by': row.get('created_by') or '',
        'created_at': row.get('created_at') or '',
    }


def list_render_history(conn, template_id, params, user, can_view_all=False):
    """读取模板渲染历史；普通账号只看自己的记录。"""
    from . import template_service

    limit = _history_limit((params or {}).get('limit'))
    template_service.get_template(conn, template_id)
    clauses = ['template_id = ?']
    values: list[Any] = [template_id]
    if not can_view_all:
        username = ''
        if isinstance(user, dict):
            username = str(user.get('username') or '')
        else:
            username = str(getattr(user, 'username', '') or '')
        clauses.append('created_by = ?')
        values.append(username)
    rows = conn.execute(
        'SELECT id, template_version, parameter_profile_id, render_status, '
        'validation_result_json, created_by, created_at '
        f'FROM config_template_render_history WHERE {" AND ".join(clauses)} '
        'ORDER BY created_at DESC LIMIT ?',
        tuple([*values, limit]),
    ).fetchall()
    items = [_history_item(row) for row in rows or []]
    return {
        'items': items,
        'total': len(items),
        'limit': limit,
        'generated_at': _now(),
    }


def compare_templates(conn, payload):
    """按同一组参数渲染 2–5 个模板并返回对比结果；不写库。"""
    from . import template_service

    template_ids = _compare_template_ids(payload)
    parameters = _parameters(payload)
    options = _options(payload)
    items = []
    for template_id in template_ids:
        template = template_service.get_template(conn, template_id)
        schema = template_service._schema_for(template)
        result = _render(template, schema, parameters, options)
        center = _center()
        items.append({
            'template_id': template_id,
            'name': template.get('name') or '',
            'vendor': template.get('vendor') or '',
            'platform': template.get('platform_family') or '',
            'version': template.get('current_version') or '1.0',
            'success': bool(result.get('success')),
            'render_status': result.get('render_status') or 'error',
            'rendered_output': center['redact_output'](result.get('rendered_output') or ''),
            'warnings': list(result.get('warnings') or []),
            'errors': list(result.get('errors') or []),
            'risk_level': result.get('risk_level') or 'none',
        })
    return {
        'items': items,
        'total': len(items),
        'generated_at': _now(),
    }
