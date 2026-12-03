"""配置模板参数方案与渲染统计。

参数方案保存「同一模板 + 一组已校验参数」，供渲染时复用；参数值在落库前
按引擎规则脱敏，只返回白名单字段。统计读取 ``config_template_render_history``
的渲染结果，不返回参数明文或渲染原文。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

MAX_NAME = 80
MAX_DESCRIPTION = 400
MAX_VERSION = 64
MAX_SCOPE_ITEMS = 200
SHARED_SCOPES = {'team', 'global', 'official_example'}
ALLOWED_SCOPES = {'private', *SHARED_SCOPES}

_PROFILE_COLUMNS = (
    'id, template_id, template_version, name, description, values_json, '
    'value_sources_json, scope, is_default, created_by, created_at, updated_at'
)


def _center():
    from netops.engine.services.config_template_center_service import (
        redact_parameter_values,
        validate_parameters,
    )

    return {
        'redact_parameter_values': redact_parameter_values,
        'validate_parameters': validate_parameters,
    }


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value, limit: int) -> str:
    return str(value or '').strip()[:limit]


def _username(user) -> str:
    if isinstance(user, dict):
        return str(user.get('username') or '')
    return str(getattr(user, 'username', '') or '')


def _role(user) -> str:
    if isinstance(user, dict):
        return str(user.get('role') or '')
    return ''


def _json_dict(value) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _parse_json(raw) -> dict[str, Any]:
    try:
        value = json.loads(raw or '{}')
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _name(payload) -> str:
    name = _text(payload.get('name'), MAX_NAME)
    if not name:
        raise ValueError('参数方案名称不能为空。')
    return name


def _scope(payload, user) -> str:
    scope = _text(payload.get('scope'), 32) or 'private'
    if scope not in ALLOWED_SCOPES:
        raise ValueError('参数方案范围不合法。')
    if scope in SHARED_SCOPES and _role(user) != 'Administrator':
        raise PermissionError('只有管理员可以创建共享参数方案。')
    return scope


def _value_sources(payload) -> dict[str, str]:
    raw = _json_dict(payload.get('value_sources'))
    sources: dict[str, str] = {}
    for key, value in list(raw.items())[:MAX_SCOPE_ITEMS]:
        name = _text(key, MAX_NAME)
        if name:
            sources[name] = _text(value, 120)
    return sources


def _validate(conn, template_id, payload, user):
    """读取模板并按变量定义校验参数，返回模板、脱敏后的参数与来源。"""
    from . import template_service

    template = template_service.get_template(conn, template_id)
    schema = template_service._schema_for(template)
    values = _json_dict(payload.get('values'))
    if not values:
        values = _json_dict(payload.get('parameters'))
    result = _center()['validate_parameters'](
        schema,
        values,
        vendor=template.get('vendor') or '',
        platform=template.get('platform_family') or '',
    )
    if not result.get('valid'):
        messages = []
        for error in result.get('errors') or []:
            message = ''
            if isinstance(error, dict):
                message = str(error.get('message') or '')
            else:
                message = str(error)
            if message:
                messages.append(message)
        raise ValueError('参数校验失败：' + '；'.join(messages[:5]) if messages else '参数校验失败。')
    redacted = _center()['redact_parameter_values'](
        schema, result.get('normalized_values') or {},
    )
    return template, redacted, _value_sources(payload)


def _serialize(row) -> dict[str, Any]:
    row = dict(row or {})
    return {
        'id': row.get('id') or '',
        'template_id': row.get('template_id') or '',
        'template_version': row.get('template_version') or '',
        'name': row.get('name') or '',
        'description': row.get('description') or '',
        'values': _parse_json(row.get('values_json')),
        'value_sources': _parse_json(row.get('value_sources_json')),
        'scope': row.get('scope') or 'private',
        'is_default': bool(row.get('is_default')),
        'created_by': row.get('created_by') or '',
        'created_at': row.get('created_at') or '',
        'updated_at': row.get('updated_at') or '',
    }


def list_profiles(conn, template_id, user):
    """列出模板参数方案：共享范围或本人创建，默认方案优先。"""
    from . import template_service

    template_service.get_template(conn, template_id)
    rows = conn.execute(
        f'SELECT {_PROFILE_COLUMNS} FROM config_template_parameter_profiles '
        "WHERE template_id = ? AND (scope IN ('global', 'official_example') OR created_by = ?) "
        'ORDER BY is_default DESC, updated_at DESC',
        (template_id, _username(user)),
    ).fetchall()
    items = [_serialize(row) for row in rows or []]
    return {'items': items, 'total': len(items)}


def save_profile(conn, template_id, payload, user, actor=''):
    """创建或更新参数方案；仅创建人可更新，默认方案互斥。"""
    from . import template_service

    profile_id = _text(payload.get('id') or payload.get('profile_id'), 128)
    template, values, sources = _validate(conn, template_id, payload, user)
    name = _name(payload)
    description = _text(payload.get('description'), MAX_DESCRIPTION)
    scope = _scope(payload, user)
    is_default = bool(payload.get('is_default'))
    username = _username(user)
    now = _now()
    if is_default:
        conn.execute(
            'UPDATE config_template_parameter_profiles SET is_default = 0 '
            'WHERE template_id = ? AND created_by = ?',
            (template_id, username),
        )
    if profile_id:
        existing = conn.execute(
            'SELECT id FROM config_template_parameter_profiles '
            'WHERE id = ? AND template_id = ? AND created_by = ?',
            (profile_id, template_id, username),
        ).fetchone()
        if not existing:
            raise LookupError('参数方案不存在或无权修改。')
        conn.execute(
            'UPDATE config_template_parameter_profiles SET template_version = ?, '
            'name = ?, description = ?, values_json = ?, value_sources_json = ?, '
            'scope = ?, is_default = ?, updated_at = ? '
            'WHERE id = ? AND template_id = ? AND created_by = ?',
            (
                template.get('current_version') or '1.0', name, description,
                json.dumps(values, ensure_ascii=False),
                json.dumps(sources, ensure_ascii=False),
                scope, 1 if is_default else 0, now,
                profile_id, template_id, username,
            ),
        )
        conn.commit()
        return {'id': profile_id, 'success': True, 'created': False}

    profile_id = str(uuid.uuid4())
    conn.execute(
        'INSERT INTO config_template_parameter_profiles ('
        'id, template_id, template_version, name, description, values_json, '
        'value_sources_json, scope, is_default, created_by, created_at, updated_at'
        ') VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (
            profile_id, template_id, template.get('current_version') or '1.0',
            name, description, json.dumps(values, ensure_ascii=False),
            json.dumps(sources, ensure_ascii=False), scope,
            1 if is_default else 0, username, now, now,
        ),
    )
    conn.commit()
    return {'id': profile_id, 'success': True, 'created': True}


def delete_profile(conn, template_id, profile_id, user):
    """删除本人创建的参数方案；共享方案只读。"""
    row = conn.execute(
        'SELECT id FROM config_template_parameter_profiles '
        'WHERE id = ? AND template_id = ? AND created_by = ?',
        (profile_id, template_id, _username(user)),
    ).fetchone()
    if not row:
        raise LookupError('参数方案不存在或无权删除。')
    conn.execute(
        'DELETE FROM config_template_parameter_profiles '
        'WHERE id = ? AND template_id = ? AND created_by = ?',
        (profile_id, template_id, _username(user)),
    )
    conn.commit()
    return {'success': True}


EXPORT_FORMAT = 'nexora-template-profile'
EXPORT_FORMAT_VERSION = 1


def _row_dict(row) -> dict[str, Any]:
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def export_profile(conn, template_id, profile_id, user):
    """导出可见参数方案为可移植文档；不包含记录 ID、创建人与内部时间戳。"""
    row = conn.execute(
        f'SELECT {_PROFILE_COLUMNS} FROM config_template_parameter_profiles '
        "WHERE id = ? AND template_id = ? "
        "AND (scope IN ('global', 'official_example') OR created_by = ?)",
        (profile_id, template_id, _username(user)),
    ).fetchone()
    if not row:
        raise LookupError('参数方案不存在或无权导出。')
    profile = _serialize(row)
    return {
        'format': EXPORT_FORMAT,
        'format_version': EXPORT_FORMAT_VERSION,
        'exported_at': _now(),
        'profile': {
            'name': profile['name'],
            'description': profile['description'],
            'template_version': profile['template_version'],
            'values': profile['values'],
            'value_sources': profile['value_sources'],
        },
    }


def _unique_profile_name(conn, template_id, username, base):
    rows = conn.execute(
        'SELECT name FROM config_template_parameter_profiles '
        'WHERE template_id = ? AND created_by = ?',
        (template_id, username),
    ).fetchall()
    existing = {
        str(_row_dict(row).get('name') or '')
        for row in rows or []
    }
    if base not in existing:
        return base
    for index in range(1, 100):
        suffix = '（导入）' if index == 1 else f'（导入 {index}）'
        candidate = (base[: max(1, MAX_NAME - len(suffix))] + suffix)[:MAX_NAME]
        if candidate not in existing:
            return candidate
    raise ValueError('同名参数方案过多，请先清理后再导入。')


def import_profile(conn, template_id, payload, user, actor=''):
    """从导出文档导入参数方案：范围固定私有、非默认，参数仍走模板校验。"""
    payload = payload if isinstance(payload, dict) else {}
    fmt = str(payload.get('format') or '').strip()
    if fmt and fmt != EXPORT_FORMAT:
        raise ValueError('不支持的参数方案文件格式。')
    raw_profile = payload.get('profile')
    if raw_profile is not None and not isinstance(raw_profile, dict):
        raise ValueError('参数方案文件格式不正确。')
    profile = raw_profile if isinstance(raw_profile, dict) else payload
    if not profile:
        raise ValueError('参数方案文件缺少内容。')
    values = _json_dict(profile.get('values'))
    if not values:
        values = _json_dict(profile.get('parameters'))
    if not values:
        raise ValueError('参数方案文件缺少参数值。')
    base_name = _text(profile.get('name'), MAX_NAME) or '导入参数方案'
    name = _unique_profile_name(conn, template_id, _username(user), base_name)
    result = save_profile(
        conn,
        template_id,
        {
            'name': name,
            'description': _text(profile.get('description'), MAX_DESCRIPTION),
            'values': values,
            'value_sources': _json_dict(profile.get('value_sources')),
            'scope': 'private',
            'is_default': False,
        },
        user,
        actor=actor,
    )
    return {
        **result,
        'name': name,
        'success': True,
    }


def _row_value(row, key, default=0):
    if row is None:
        return default
    if isinstance(row, dict):
        return row.get(key, default)
    try:
        return row[key]
    except (TypeError, KeyError, IndexError):
        return default


def template_statistics(conn, template_id, user, params=None, can_view_all=False):
    """读取模板渲染统计；普通账号只统计自己的渲染记录。"""
    from . import template_service

    template_service.get_template(conn, template_id)
    clauses = ['template_id = ?']
    values: list[Any] = [template_id]
    if not can_view_all:
        clauses.append('created_by = ?')
        values.append(_username(user))
    row = conn.execute(
        'SELECT COUNT(*) AS total, '
        "SUM(CASE WHEN render_status IN ('success', 'ok') THEN 1 ELSE 0 END) AS success_count, "
        "SUM(CASE WHEN render_status NOT IN ('success', 'ok') THEN 1 ELSE 0 END) AS failure_count, "
        'MAX(created_at) AS last_rendered_at '
        f'FROM config_template_render_history WHERE {" AND ".join(clauses)}',
        tuple(values),
    ).fetchone()
    total = int(_row_value(row, 'total', 0) or 0)
    success_count = int(_row_value(row, 'success_count', 0) or 0)
    failure_count = int(_row_value(row, 'failure_count', 0) or 0)
    return {
        'template_id': template_id,
        'total_renders': total,
        'success_count': success_count,
        'failure_count': failure_count,
        'success_rate': round(success_count / total * 100, 1) if total else None,
        'last_rendered_at': _row_value(row, 'last_rendered_at', '') or '',
        'generated_at': _now(),
    }
