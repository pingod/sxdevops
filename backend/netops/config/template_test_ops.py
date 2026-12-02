"""配置模板测试用例：断言渲染输出包含/不包含指定文本与风险等级。

测试用例只保存参数与断言，运行时不连接设备、不下发配置、不写渲染历史；
每次运行把结果写回 ``config_template_tests`` 的 last_* 字段。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

MAX_NAME = 80
MAX_PATTERNS = 20
MAX_PATTERN_LENGTH = 200
RISK_LEVELS = {'', 'none', 'low', 'medium', 'high', 'critical'}

_TEST_COLUMNS = (
    'id, template_id, template_version, name, parameters_json, '
    'expected_contains_json, expected_not_contains_json, expected_risk_level, '
    'enabled, last_status, last_result_json, last_run_at, created_by, '
    'created_at, updated_at'
)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value, limit: int) -> str:
    return str(value or '').strip()[:limit]


def _username(user) -> str:
    if isinstance(user, dict):
        return str(user.get('username') or '')
    return str(getattr(user, 'username', '') or '')


def _json_dict(raw) -> dict[str, Any]:
    try:
        value = json.loads(raw or '{}')
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _json_list(raw) -> list[str]:
    try:
        value = json.loads(raw or '[]')
    except (TypeError, ValueError):
        return []
    if not isinstance(value, list):
        return []
    return [_text(item, MAX_PATTERN_LENGTH) for item in value if _text(item, MAX_PATTERN_LENGTH)]


def _patterns(value, label: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        raw = [part.strip() for part in value.replace('；', ';').replace('\n', ';').split(';')]
    elif isinstance(value, (list, tuple)):
        raw = list(value)
    else:
        raise ValueError(f'{label}必须是文本列表。')
    items: list[str] = []
    for item in raw:
        text = _text(item, MAX_PATTERN_LENGTH)
        if text and text not in items:
            items.append(text)
    if len(items) > MAX_PATTERNS:
        raise ValueError(f'{label}最多 {MAX_PATTERNS} 条。')
    return items


def _payload(payload):
    name = _text(payload.get('name'), MAX_NAME)
    if not name:
        raise ValueError('测试用例名称不能为空。')
    parameters = payload.get('parameters')
    if parameters is None:
        parameters = payload.get('values')
    if parameters is not None and not isinstance(parameters, dict):
        raise ValueError('测试参数必须是 JSON 对象。')
    risk = _text(payload.get('expected_risk_level'), 16)
    if risk not in RISK_LEVELS:
        raise ValueError('期望风险等级不合法。')
    return {
        'name': name,
        'template_version': _text(payload.get('template_version') or payload.get('version'), 64),
        'parameters': parameters or {},
        'expected_contains': _patterns(payload.get('expected_contains'), '期望包含文本'),
        'expected_not_contains': _patterns(payload.get('expected_not_contains'), '不应包含文本'),
        'expected_risk_level': risk,
    }


def _serialize(row) -> dict[str, Any]:
    row = dict(row or {})
    return {
        'id': row.get('id') or '',
        'template_id': row.get('template_id') or '',
        'template_version': row.get('template_version') or '',
        'name': row.get('name') or '',
        'parameters': _json_dict(row.get('parameters_json')),
        'expected_contains': _json_list(row.get('expected_contains_json')),
        'expected_not_contains': _json_list(row.get('expected_not_contains_json')),
        'expected_risk_level': row.get('expected_risk_level') or '',
        'enabled': bool(row.get('enabled')),
        'last_status': row.get('last_status') or 'never',
        'last_result': _json_dict(row.get('last_result_json')),
        'last_run_at': row.get('last_run_at') or '',
        'created_by': row.get('created_by') or '',
        'created_at': row.get('created_at') or '',
        'updated_at': row.get('updated_at') or '',
    }


def list_tests(conn, template_id):
    """列出模板的全部测试用例，最近创建的在前。"""
    from . import template_service

    template_service.get_template(conn, template_id)
    rows = conn.execute(
        f'SELECT {_TEST_COLUMNS} FROM config_template_tests '
        'WHERE template_id = ? ORDER BY created_at DESC',
        (template_id,),
    ).fetchall()
    items = [_serialize(row) for row in rows or []]
    return {'items': items, 'total': len(items)}


def create_test(conn, template_id, payload, user, actor=''):
    """新增测试用例；只保存参数与断言，不触发渲染。"""
    from . import template_service

    template = template_service.get_template(conn, template_id)
    data = _payload(payload)
    test_id = str(uuid.uuid4())
    now = _now()
    conn.execute(
        'INSERT INTO config_template_tests ('
        'id, template_id, template_version, name, parameters_json, '
        'expected_contains_json, expected_not_contains_json, expected_risk_level, '
        'enabled, last_status, last_result_json, last_run_at, created_by, '
        'created_at, updated_at'
        ') VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)',
        (
            test_id, template_id,
            data['template_version'] or template.get('current_version') or '1.0',
            data['name'],
            json.dumps(data['parameters'], ensure_ascii=False),
            json.dumps(data['expected_contains'], ensure_ascii=False),
            json.dumps(data['expected_not_contains'], ensure_ascii=False),
            data['expected_risk_level'],
            'never', '{}', '',
            _username(user) or actor, now, now,
        ),
    )
    conn.commit()
    return {'id': test_id, 'success': True}


def run_test(conn, template_id, test_id, user=None):
    """渲染并对照断言，把结果写回测试用例；渲染失败也记录为失败。"""
    from . import template_service, template_render_ops

    template = template_service.get_template(conn, template_id)
    row = conn.execute(
        f'SELECT {_TEST_COLUMNS} FROM config_template_tests '
        'WHERE id = ? AND template_id = ?',
        (test_id, template_id),
    ).fetchone()
    if not row:
        raise LookupError('模板测试用例不存在。')
    test = _serialize(row)
    schema = template_service._schema_for(template)
    result = template_render_ops._render(
        template, schema, test['parameters'], {},
    ) or {}
    output = str(result.get('rendered_output') or '')
    failures = [
        f'缺少期望文本: {item}' for item in test['expected_contains']
        if item not in output
    ]
    failures.extend(
        f'不应出现文本: {item}' for item in test['expected_not_contains']
        if item in output
    )
    expected_risk = test['expected_risk_level']
    actual_risk = str(result.get('risk_level') or 'none')
    if expected_risk and actual_risk != expected_risk:
        failures.append(f'风险等级期望 {expected_risk}，实际 {actual_risk}')
    success = bool(result.get('success')) and not failures
    test_result = {
        'success': success,
        'failures': failures,
        'render_status': result.get('render_status') or 'error',
        'risk_level': actual_risk,
    }
    now = _now()
    conn.execute(
        'UPDATE config_template_tests SET last_status = ?, last_result_json = ?, '
        'last_run_at = ?, updated_at = ? WHERE id = ? AND template_id = ?',
        (
            'passed' if success else 'failed',
            json.dumps(test_result, ensure_ascii=False),
            now, now, test_id, template_id,
        ),
    )
    conn.commit()
    return {'id': test_id, 'name': test['name'], **test_result}
