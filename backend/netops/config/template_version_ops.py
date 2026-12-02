"""配置模板版本对比与复制。

对比只读取 ``config_template_versions`` 的版本快照并生成统一 diff；复制会
新建一个自定义草稿模板并复制当前版本与兼容性行，不改动源模板。
"""
from __future__ import annotations

import difflib
import uuid

MAX_VERSION = 40
MAX_NAME = 120


def _text(value, limit: int) -> str:
    return str(value or '').strip()[:limit]


def _version_text(value, label: str) -> str:
    text = _text(value, MAX_VERSION)
    if not text:
        raise ValueError(f'{label}不能为空。')
    return text


def _content(row) -> str:
    return str(row.get('content') or row.get('source') or '')


def diff_versions(conn, template_id, params):
    """对比同一模板的两个版本，返回统一 diff 与增删行数。"""
    from . import template_service

    from_version = _version_text(
        (params or {}).get('from_version') or (params or {}).get('from'),
        '起始版本',
    )
    to_version = _version_text(
        (params or {}).get('to_version') or (params or {}).get('to'),
        '目标版本',
    )
    template_service.get_template(conn, template_id)
    left = template_service.get_version(conn, template_id, from_version)
    right = template_service.get_version(conn, template_id, to_version)
    if left.get('version') == right.get('version'):
        diff: list[str] = []
    else:
        diff = list(difflib.unified_diff(
            _content(left).splitlines(),
            _content(right).splitlines(),
            fromfile=from_version,
            tofile=to_version,
            lineterm='',
        ))
    return {
        'from_version': from_version,
        'to_version': to_version,
        'diff': diff,
        'summary': {
            'added': sum(1 for line in diff if line.startswith('+') and not line.startswith('+++')),
            'removed': sum(1 for line in diff if line.startswith('-') and not line.startswith('---')),
        },
    }


def _copy_compatibility(conn, source_id, target_id):
    rows = conn.execute(
        'SELECT vendor, platform, model_pattern, min_version, max_version, '
        'required_capabilities_json, excluded_versions_json '
        'FROM config_template_compatibility WHERE template_id = ?',
        (source_id,),
    ).fetchall()
    for row in rows or []:
        row = dict(row)
        conn.execute(
            'INSERT INTO config_template_compatibility ('
            'id, template_id, vendor, platform, model_pattern, min_version, '
            'max_version, required_capabilities_json, excluded_versions_json'
            ') VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (
                str(uuid.uuid4()), target_id,
                row.get('vendor') or '', row.get('platform') or '',
                row.get('model_pattern') or '', row.get('min_version') or '',
                row.get('max_version') or '',
                row.get('required_capabilities_json') or '[]',
                row.get('excluded_versions_json') or '[]',
            ),
        )
    return len(rows or [])


def copy_template(conn, template_id, payload, actor=''):
    """复制为新的自定义草稿模板：复制内容、当前版本快照与兼容性行。"""
    from . import template_service

    payload = payload or {}
    source = template_service.get_template(conn, template_id)
    name = _text(payload.get('name'), MAX_NAME) or f"{source.get('name') or '模板'} - 副本"
    code = _text(payload.get('code'), 80) or (
        f"{source.get('code') or template_id}-copy-{uuid.uuid4().hex[:8]}"
    )
    result = template_service.create_template(conn, {
        'name': name,
        'type': source.get('type') or 'Jinja2',
        'category': 'custom',
        'vendor': source.get('vendor') or '',
        'platform_family': source.get('platform_family') or '',
        'software_version': source.get('software_version') or '',
        'description': source.get('description') or '',
        'content': source.get('content') or '',
        'rollback': source.get('rollback') or '',
        'variable_schema': source.get('variable_schema') or [],
        'example_values': source.get('example_values') or {},
        'tags': source.get('tags') or [],
        'usage_notes': source.get('usage_notes') or '',
        'risk_notes': source.get('risk_notes') or '',
        'code': code,
    }, actor=actor)
    new_id = result.get('id')
    compatibility_count = _copy_compatibility(conn, template_id, new_id)
    if compatibility_count:
        conn.commit()
    return {
        'success': True,
        'id': new_id,
        'name': name,
        'version': result.get('version') or '1.0',
        'compatibility_count': compatibility_count,
        'source_id': template_id,
    }
