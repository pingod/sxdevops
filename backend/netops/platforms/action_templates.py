"""平台动作参数模板与批量执行。

模板是网络运维侧的控制面数据（``netops_platform_action_templates``），
只保存动作编码与参数 JSON，不保存命令或设备输出。批量执行仍逐台调用
引擎的平台动作执行入口，单台失败不影响其余设备。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from netops.core.db import engine_connection

from .services import ACTION_CODE_RE, PLATFORM_CODE_RE

MAX_BATCH_DEVICES = 50
MAX_PARAMETERS_BYTES = 20000

_COLUMNS = (
    'id, name, action_code, platform_code, parameters_json, description, '
    'created_by, created_at, updated_at'
)


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value, field, limit, *, required=False):
    text = str(value or '').strip()
    if not text:
        if required:
            raise ValueError(f'{field}不能为空')
        return ''
    if len(text) > limit:
        raise ValueError(f'{field}长度不能超过 {limit}')
    return text


def _user_id(user):
    value = str((user or {}).get('id') or '').strip()
    if not value:
        raise ValueError('当前账号缺少网络运维用户标识')
    return value


def _action_code(value):
    code = _text(value, '动作编码', 64, required=True)
    if not ACTION_CODE_RE.match(code):
        raise ValueError('action_code 必须以小写字母开头，仅含小写字母、数字与下划线')
    return code


def _platform_code(value):
    code = _text(value, '平台编码', 64)
    if code and not PLATFORM_CODE_RE.match(code):
        raise ValueError('platform_code 必须以小写字母开头，仅含小写字母、数字与下划线')
    return code


def _parameters(value):
    if value in (None, ''):
        return {}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError) as exc:
            raise ValueError('parameters 必须是 JSON 对象') from exc
    if not isinstance(value, dict):
        raise ValueError('parameters 必须是 JSON 对象')
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True)
    if len(encoded.encode('utf-8')) > MAX_PARAMETERS_BYTES:
        raise ValueError(f'parameters 超过 {MAX_PARAMETERS_BYTES} 字节')
    return value


def _iso(value):
    if value is None or value == '':
        return ''
    if isinstance(value, datetime):
        return value.isoformat(timespec='seconds')
    return str(value)


def _item(row):
    data = dict(row)
    try:
        parameters = json.loads(data.pop('parameters_json', '') or '{}')
    except (TypeError, ValueError):
        parameters = {}
    return {
        'id': str(data.get('id') or ''),
        'name': str(data.get('name') or ''),
        'action_code': str(data.get('action_code') or ''),
        'platform_code': str(data.get('platform_code') or ''),
        'parameters': parameters if isinstance(parameters, dict) else {},
        'description': str(data.get('description') or ''),
        'created_by': str(data.get('created_by') or ''),
        'created_at': _iso(data.get('created_at')),
        'updated_at': _iso(data.get('updated_at')),
    }


def get_template(template_id):
    template_id = str(template_id or '').strip()
    if not template_id:
        raise ValueError('模板标识不能为空')
    with engine_connection() as conn:
        row = conn.execute(
            f'SELECT {_COLUMNS} FROM netops_platform_action_templates WHERE id = ?',
            [template_id],
        ).fetchone()
    return _item(row) if row else None


def list_templates(search='', action_code=''):
    clauses = []
    values = []
    keyword = str(search or '').strip()
    if keyword:
        clauses.append('(name ILIKE ? OR description ILIKE ?)')
        values.extend([f'%{keyword}%'] * 2)
    code = str(action_code or '').strip()
    if code:
        clauses.append('action_code = ?')
        values.append(code)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    with engine_connection() as conn:
        rows = conn.execute(
            f'SELECT {_COLUMNS} FROM netops_platform_action_templates {where} '
            'ORDER BY updated_at DESC, name',
            values,
        ).fetchall()
    return {'items': [_item(row) for row in rows], 'total': len(rows)}


def create_template(user, data):
    data = data if isinstance(data, dict) else {}
    name = _text(data.get('name'), '模板名称', 128, required=True)
    action_code = _action_code(data.get('action_code'))
    platform_code = _platform_code(data.get('platform_code'))
    parameters = _parameters(data.get('parameters'))
    description = _text(data.get('description'), '模板说明', 2000)
    creator = _user_id(user)
    now = _now()
    template_id = f'pat-{uuid.uuid4().hex[:16]}'
    try:
        with engine_connection() as conn:
            conn.execute(
                '''INSERT INTO netops_platform_action_templates
                   (id, name, action_code, platform_code, parameters_json,
                    description, created_by, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (
                    template_id, name, action_code, platform_code,
                    json.dumps(parameters, ensure_ascii=False, sort_keys=True),
                    description, creator, now, now,
                ),
            )
            conn.commit()
    except Exception as exc:  # noqa: BLE001
        if 'unique' in str(exc).casefold() or 'duplicate' in str(exc).casefold():
            raise ValueError(f'参数模板 {name} 已存在') from exc
        raise
    return get_template(template_id)


def update_template(template_id, user, data):
    current = get_template(template_id)
    if not current:
        raise LookupError('参数模板不存在')
    data = data if isinstance(data, dict) else {}
    updates = {}
    if 'name' in data:
        updates['name'] = _text(data.get('name'), '模板名称', 128, required=True)
    if 'action_code' in data:
        updates['action_code'] = _action_code(data.get('action_code'))
    if 'platform_code' in data:
        updates['platform_code'] = _platform_code(data.get('platform_code'))
    if 'parameters' in data:
        updates['parameters_json'] = json.dumps(
            _parameters(data.get('parameters')), ensure_ascii=False, sort_keys=True,
        )
    if 'description' in data:
        updates['description'] = _text(data.get('description'), '模板说明', 2000)
    if not updates:
        raise ValueError('没有可更新的模板字段')
    updates['updated_at'] = _now()
    assignments = ', '.join(f'{field} = ?' for field in updates)
    try:
        with engine_connection() as conn:
            conn.execute(
                f'UPDATE netops_platform_action_templates SET {assignments} WHERE id = ?',
                [*updates.values(), template_id],
            )
            conn.commit()
    except Exception as exc:  # noqa: BLE001
        if 'unique' in str(exc).casefold() or 'duplicate' in str(exc).casefold():
            raise ValueError(f"参数模板 {updates.get('name') or current['name']} 已存在") from exc
        raise
    return get_template(template_id)


def delete_template(template_id, user):
    current = get_template(template_id)
    if not current:
        raise LookupError('参数模板不存在')
    with engine_connection() as conn:
        conn.execute(
            'DELETE FROM netops_platform_action_templates WHERE id = ?',
            [str(template_id)],
        )
        conn.commit()
    return {'id': str(template_id), 'deleted': True}


def _device_ids(values):
    if not isinstance(values, list) or not values:
        raise ValueError('device_ids 必须是非空数组')
    result = []
    for value in values:
        text = str(value or '').strip()
        if text and text not in result:
            result.append(text)
    if not result:
        raise ValueError('device_ids 必须是非空数组')
    if len(result) > MAX_BATCH_DEVICES:
        raise ValueError(f'单次最多执行 {MAX_BATCH_DEVICES} 台设备')
    return result


def batch_execute(data, user):
    """按模板或直接参数对多台设备执行同一动作，单台失败不影响其余设备。"""
    from . import services

    data = data if isinstance(data, dict) else {}
    device_ids = _device_ids(data.get('device_ids'))
    template = None
    template_id = str(data.get('template_id') or '').strip()
    if template_id:
        template = get_template(template_id)
        if not template:
            raise LookupError('参数模板不存在')
    action_code = str(data.get('action_code') or (template or {}).get('action_code') or '').strip()
    if not action_code:
        raise ValueError('请选择动作或参数模板')
    if not ACTION_CODE_RE.match(action_code):
        raise ValueError('action_code 必须以小写字母开头，仅含小写字母、数字与下划线')
    provided = data.get('parameters')
    parameters = dict((template or {}).get('parameters') or {})
    if provided is not None:
        parameters.update(_parameters(provided))
    items = []
    for device_id in device_ids:
        try:
            result = services.execute_action({
                'device_id': device_id,
                'action_code': action_code,
                'parameters': parameters,
            }, user)
            success = bool(result.get('success'))
            items.append({
                'device_id': device_id,
                'success': success,
                'record_count': len(result.get('records') or []),
                'parse_status': str(result.get('parse_status') or ''),
                'error': '' if success else str(result.get('error') or '执行失败'),
            })
        except Exception as exc:  # noqa: BLE001 - 逐台失败不影响其余设备
            items.append({
                'device_id': device_id,
                'success': False,
                'record_count': 0,
                'parse_status': '',
                'error': str(exc) or '执行失败',
            })
    return {
        'action_code': action_code,
        'template_id': template_id,
        'items': items,
        'succeeded': sum(1 for item in items if item['success']),
        'failed': sum(1 for item in items if not item['success']),
    }
