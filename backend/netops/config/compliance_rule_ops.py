"""配置 Diff 合规规则维护。

规则存放在 ``config_compliance_rules``，由配置 Diff 的合规检查读取。
本模块只做参数校验、白名单投影与增删改查，不执行规则扫描。
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

MAX_NAME = 160
MAX_DESCRIPTION = 2000
MAX_PATTERN = 2000
MAX_REMEDIATION = 2000
MAX_MINIMUM_COUNT = 1000
MAX_QUERY = 512
RULE_TYPES = ('require', 'forbid')
SEVERITIES = ('critical', 'high', 'medium', 'low', 'info')

_COLUMNS = (
    'id, name, description, scope_json, rule_type, pattern, minimum_count, '
    'severity, remediation, enabled, created_by, created_at, updated_at'
)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value, limit: int) -> str:
    return str(value if value is not None else '').strip()[:limit]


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


def _parse_json(raw) -> dict[str, Any]:
    try:
        value = json.loads(raw or '{}')
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _int_value(value, field: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f'{field} 必须是 1 到 {MAX_MINIMUM_COUNT} 之间的整数。')
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(
            f'{field} 必须是 1 到 {MAX_MINIMUM_COUNT} 之间的整数。'
        ) from None
    if number < 1 or number > MAX_MINIMUM_COUNT:
        raise ValueError(f'{field} 必须是 1 到 {MAX_MINIMUM_COUNT} 之间的整数。')
    return number


def _serialize(row) -> dict[str, Any]:
    row = _row_dict(row)
    return {
        'id': row.get('id') or '',
        'name': row.get('name') or '',
        'description': row.get('description') or '',
        'scope': _parse_json(row.get('scope_json')),
        'rule_type': row.get('rule_type') or 'require',
        'pattern': row.get('pattern') or '',
        'minimum_count': int(row.get('minimum_count') or 1),
        'severity': row.get('severity') or 'medium',
        'remediation': row.get('remediation') or '',
        'enabled': bool(row.get('enabled', 1)),
        'created_by': row.get('created_by') or '',
        'created_at': row.get('created_at') or '',
        'updated_at': row.get('updated_at') or '',
    }


def _validate(payload) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError('规则参数必须是对象。')
    name = _text(payload.get('name'), MAX_NAME)
    if not name:
        raise ValueError('合规规则名称不能为空。')
    if len(str(payload.get('name') or '').strip()) > MAX_NAME:
        raise ValueError(f'合规规则名称不能超过 {MAX_NAME} 字符。')

    description = _text(payload.get('description'), MAX_DESCRIPTION)
    if len(str(payload.get('description') or '').strip()) > MAX_DESCRIPTION:
        raise ValueError(f'规则描述不能超过 {MAX_DESCRIPTION} 字符。')

    pattern = str(payload.get('pattern') if payload.get('pattern') is not None else '')
    if not pattern.strip():
        raise ValueError('规则匹配内容不能为空。')
    if len(pattern) > MAX_PATTERN:
        raise ValueError(f'规则匹配内容不能超过 {MAX_PATTERN} 字符。')
    try:
        re.compile(pattern)
    except re.error:
        raise ValueError('规则匹配内容不是合法的正则表达式。') from None

    rule_type = _text(payload.get('rule_type') or 'require', 16)
    if rule_type not in RULE_TYPES:
        raise ValueError('rule_type 只能是 require 或 forbid。')

    severity = _text(payload.get('severity') or 'medium', 16)
    if severity not in SEVERITIES:
        raise ValueError('severity 只能是 critical、high、medium、low 或 info。')

    scope = payload.get('scope')
    if scope is None:
        scope = {}
    if not isinstance(scope, dict):
        raise ValueError('scope 必须是对象。')

    remediation = _text(payload.get('remediation'), MAX_REMEDIATION)
    if len(str(payload.get('remediation') or '').strip()) > MAX_REMEDIATION:
        raise ValueError(f'整改建议不能超过 {MAX_REMEDIATION} 字符。')

    return {
        'name': name,
        'description': description,
        'scope_json': json.dumps(scope, ensure_ascii=False),
        'rule_type': rule_type,
        'pattern': pattern,
        'minimum_count': _int_value(
            payload.get('minimum_count', 1) if payload.get('minimum_count') not in (None, '') else 1,
            'minimum_count',
        ),
        'severity': severity,
        'remediation': remediation,
        'enabled': 1 if payload.get('enabled', True) else 0,
    }


def list_rules(conn):
    """列出全部合规规则：先按严重级别、再按名称排序。"""
    rows = conn.execute(
        f'SELECT {_COLUMNS} FROM config_compliance_rules '
        'ORDER BY severity, name'
    ).fetchall()
    items = [_serialize(row) for row in rows or []]
    return {'items': items, 'total': len(items)}


def save_rule(conn, payload, user, rule_id=None, actor=''):
    """创建或更新合规规则；更新时规则必须存在。"""
    data = _validate(payload)
    username = str(getattr(user, 'username', '') or '')
    now = _now()
    if rule_id:
        existing = conn.execute(
            'SELECT id FROM config_compliance_rules WHERE id = ?',
            (rule_id,),
        ).fetchone()
        if not existing:
            raise LookupError('合规规则不存在。')
        conn.execute(
            'UPDATE config_compliance_rules SET name = ?, description = ?, '
            'scope_json = ?, rule_type = ?, pattern = ?, minimum_count = ?, '
            'severity = ?, remediation = ?, enabled = ?, updated_at = ? '
            'WHERE id = ?',
            (
                data['name'], data['description'], data['scope_json'],
                data['rule_type'], data['pattern'], data['minimum_count'],
                data['severity'], data['remediation'], data['enabled'],
                now, rule_id,
            ),
        )
        conn.commit()
        return {'id': rule_id, 'success': True, 'created': False}

    new_id = str(uuid.uuid4())
    conn.execute(
        'INSERT INTO config_compliance_rules ('
        'id, name, description, scope_json, rule_type, pattern, minimum_count, '
        'severity, remediation, enabled, created_by, created_at, updated_at'
        ') VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (
            new_id, data['name'], data['description'], data['scope_json'],
            data['rule_type'], data['pattern'], data['minimum_count'],
            data['severity'], data['remediation'], data['enabled'],
            username, now, now,
        ),
    )
    conn.commit()
    return {'id': new_id, 'success': True, 'created': True}


def create_from_search(conn, payload, user):
    """把一次配置搜索条件固化成合规规则。

    ``REGEX`` 查询保留用户写的正则；其余搜索类型按字面量转义，
    避免 ``.``、``*`` 等字符在合规检查时被当成正则元字符。
    """
    from . import search_service

    payload = payload if isinstance(payload, dict) else {}
    query = str(payload.get('query') or '').strip()
    if not query:
        raise ValueError('查询条件不能为空。')
    if len(query) > MAX_QUERY:
        raise ValueError(f'查询条件不能超过 {MAX_QUERY} 字符。')
    search_type, _scope = search_service.validate_options(
        payload.get('search_type') or 'AUTO', 'LATEST_VALID_RUNNING',
    )
    pattern = query if search_type == 'REGEX' else re.escape(query)
    result = save_rule(
        conn,
        {
            'name': payload.get('name'),
            'description': payload.get('description'),
            'pattern': pattern,
            'rule_type': payload.get('rule_type'),
            'severity': payload.get('severity') or 'medium',
            'minimum_count': payload.get('minimum_count'),
            'scope': payload.get('scope') or {},
            'remediation': payload.get('remediation'),
            'enabled': payload.get('enabled', True),
        },
        user,
    )
    result['rule_type'] = _text(payload.get('rule_type') or 'require', 16)
    result['pattern'] = pattern
    return result


def delete_rule(conn, rule_id):
    """删除合规规则；不存在时返回 404 语义。"""
    row = conn.execute(
        'SELECT id FROM config_compliance_rules WHERE id = ?',
        (rule_id,),
    ).fetchone()
    if not row:
        raise LookupError('合规规则不存在。')
    conn.execute(
        'DELETE FROM config_compliance_rules WHERE id = ?',
        (rule_id,),
    )
    conn.commit()
    return {'success': True}
