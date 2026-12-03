"""配置模板导出、导入与收藏。

导出把模板与当前版本快照打包为 JSON（含校验和）；导入校验源码、校验和与
可选签名后创建新的自定义草稿模板，并写入 ``config_template_import_audit``；
收藏按账号记录在 ``config_template_favorites`` 并回写模板收藏计数。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

EXPORT_FORMAT = 'nexora-config-template'
EXPORT_FORMAT_VERSION = 1
MAX_NAME = 120
MAX_CODE = 80


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value, limit: int) -> str:
    return str(value or '').strip()[:limit]


def _checksum(content: str) -> str:
    from netops.engine.services.config_template_center_service import checksum

    return checksum(content)


def _username(user) -> str:
    if isinstance(user, dict):
        return str(user.get('username') or '')
    return str(getattr(user, 'username', '') or '')


def _role(user) -> str:
    if isinstance(user, dict):
        return str(user.get('role') or '')
    return ''


def toggle_favorite(conn, template_id, favorite=True, user=None):
    """切换当前账号对模板的收藏，并同步模板收藏计数。"""
    from . import template_service

    template_service.get_template(conn, template_id)
    username = _username(user)
    if not username:
        raise PermissionError('缺少当前账号，无法切换模板收藏。')
    exists = conn.execute(
        'SELECT 1 FROM config_template_favorites '
        'WHERE template_id = ? AND username = ?',
        (template_id, username),
    ).fetchone()
    changed = False
    if favorite and not exists:
        conn.execute(
            'INSERT INTO config_template_favorites (template_id, username, created_at) '
            'VALUES (?, ?, ?)',
            (template_id, username, _now()),
        )
        changed = True
    elif not favorite and exists:
        conn.execute(
            'DELETE FROM config_template_favorites '
            'WHERE template_id = ? AND username = ?',
            (template_id, username),
        )
        changed = True
    count = conn.execute(
        'SELECT COUNT(*) AS count FROM config_template_favorites '
        'WHERE template_id = ?',
        (template_id,),
    ).fetchone()['count']
    count = int(count or 0)
    conn.execute(
        'UPDATE templates SET favorite_count = ? WHERE id = ?',
        (count, template_id),
    )
    conn.commit()
    return {
        'success': True,
        'favorite': bool(favorite),
        'favorite_count': count,
        'changed': changed,
    }


def _template_payload(template) -> dict:
    keys = (
        'id', 'name', 'type', 'category', 'vendor', 'platform_family',
        'software_version', 'description', 'content', 'rollback',
        'variable_schema', 'example_values', 'tags', 'usage_notes',
        'risk_notes', 'code', 'risk_level', 'status', 'current_version',
    )
    payload = {key: template.get(key) for key in keys}
    payload['is_official'] = bool(template.get('is_official'))
    return payload


def export_template(conn, template_id):
    """导出模板与当前版本快照，返回可直接序列化为 JSON 文件的内容。"""
    from . import template_service

    template = template_service.get_template(conn, template_id)
    version_name = template.get('current_version') or '1.0'
    version = template_service.get_version(conn, template_id, version_name)
    content = str(version.get('source') or template.get('content') or '')
    version_payload = {
        'version': version.get('version') or version_name,
        'source': content,
        'rollback_source': version.get('rollback_source') or template.get('rollback') or '',
        'variable_schema': (
            version.get('variable_schema') or template.get('variable_schema') or []
        ),
        'example_values': (
            version.get('example_values') or template.get('example_values') or {}
        ),
        'change_summary': version.get('change_summary') or '',
        'checksum': _checksum(content),
    }
    return {
        'format': EXPORT_FORMAT,
        'format_version': EXPORT_FORMAT_VERSION,
        'exported_at': _now(),
        'template': _template_payload(template),
        'version': version_payload,
        'checksum': version_payload['checksum'],
    }


def import_template(conn, payload, user=None, actor=''):
    """校验导入文件后创建新的自定义草稿模板，并记录导入审计。"""
    from . import template_service

    payload = payload if isinstance(payload, dict) else {}
    template_data = payload.get('template')
    if not isinstance(template_data, dict):
        template_data = payload
    version_data = payload.get('version')
    if not isinstance(version_data, dict):
        version_data = {}

    source = str(version_data.get('source') or template_data.get('content') or '')
    if not source.strip():
        raise ValueError('导入文件缺少模板源码。')
    actual_checksum = _checksum(source)
    expected_checksum = str(
        payload.get('expected_checksum') or template_data.get('expected_checksum') or ''
    ).strip()
    if expected_checksum and expected_checksum != actual_checksum:
        raise ValueError('导入文件校验和不匹配。')
    if template_data.get('is_official') and _role(user) != 'Administrator':
        raise PermissionError('只有管理员可以导入官方模板。')
    signature_status = 'unsigned'
    signature = str(payload.get('signature') or '').strip()
    if signature:
        if signature != actual_checksum:
            raise ValueError('模板签名校验失败，请重新导出或联系模板发布者。')
        signature_status = 'verified'

    name = _text(template_data.get('name'), MAX_NAME) or '导入模板'
    code = _text(template_data.get('code'), MAX_CODE) or (
        f'import-{uuid.uuid4().hex[:8]}'
    )
    result = template_service.create_template(conn, {
        'name': name,
        'type': template_data.get('type') or 'Jinja2',
        'category': 'custom',
        'vendor': template_data.get('vendor') or '',
        'platform_family': template_data.get('platform_family') or '',
        'software_version': template_data.get('software_version') or '',
        'description': template_data.get('description') or '',
        'content': source,
        'rollback': (
            version_data.get('rollback_source') or template_data.get('rollback') or ''
        ),
        'variable_schema': (
            version_data.get('variable_schema')
            or template_data.get('variable_schema') or []
        ),
        'example_values': (
            version_data.get('example_values')
            or template_data.get('example_values') or {}
        ),
        'tags': template_data.get('tags') or [],
        'usage_notes': template_data.get('usage_notes') or '',
        'risk_notes': template_data.get('risk_notes') or '',
        'code': code,
    }, actor=actor)
    template_id = result.get('id')
    conn.execute(
        'INSERT INTO config_template_import_audit ('
        'id, template_id, source_type, source_name, checksum, '
        'expected_checksum, signature_status, imported_by, imported_at'
        ') VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (
            str(uuid.uuid4()), template_id, 'custom', name, actual_checksum,
            expected_checksum, signature_status, actor, _now(),
        ),
    )
    conn.commit()
    return {
        'success': True,
        'id': template_id,
        'name': name,
        'code': code,
        'version': result.get('version') or '1.0',
        'checksum': actual_checksum,
        'signature_status': signature_status,
    }
