"""设备自定义只读查询：按已发布平台动作执行并收敛输出。

对齐上游 ``POST /devices/{device_id}/parsed-command``。命令必须逐条精确匹配设备
当前已发布平台版本中的动作，先预览再执行，避免把任意命令直接下发到设备。
这里只做参数校验、执行编排与输出裁剪，凭据解析与设备连接由引擎完成。
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

MAX_COMMANDS = 20
MAX_COMMAND_LEN = 200
MAX_OUTPUT_CHARS = 20000
MAX_JOINT_OUTPUT_CHARS = 40000
MAX_RECORDS = 1000
MAX_FIELDS = 32
MAX_TEXT = 500

AUTH_ROLES = ('normal', 'auto')
DEFAULT_AUTH_ROLE = 'normal'


def _service():
    from netops.engine.services import platform_registry_service

    return platform_registry_service


def _commands(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('请填写需要执行的查询命令。')
    commands = [line.strip() for line in value.splitlines() if line.strip()]
    if not commands:
        raise ValueError('请填写需要执行的查询命令。')
    if len(commands) > MAX_COMMANDS:
        raise ValueError(f'一次最多执行 {MAX_COMMANDS} 条命令。')
    for item in commands:
        if len(item) > MAX_COMMAND_LEN:
            raise ValueError(f'单条命令最多 {MAX_COMMAND_LEN} 个字符。')
    return commands


def _auth_role(value):
    role = str(value or DEFAULT_AUTH_ROLE).strip().lower()
    if role not in AUTH_ROLES:
        raise PermissionError('查询操作只能使用普通设备账号。')
    return role


def _name(value):
    text = str(value or '').strip()
    return text[:80] or '自定义只读查询'


def _raise_engine_error(exc):
    """把平台注册表错误转换成仓库通用异常语义。"""
    status = getattr(exc, 'status_code', None)
    detail = str(exc) or '平台动作执行失败。'
    if status in {401, 403} or isinstance(exc, PermissionError):
        raise PermissionError(detail) from exc
    if status == 404 or isinstance(exc, LookupError):
        raise LookupError(detail) from exc
    if isinstance(exc, ValueError):
        raise ValueError(detail) from exc
    raise RuntimeError('平台动作执行失败，请稍后重试。') from exc


def _text(value, limit=MAX_TEXT):
    return str(value if value is not None else '')[:limit]


def _json_safe(value, depth=0):
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, str):
        return value[:MAX_TEXT]
    if depth >= 3:
        return _text(value)
    if isinstance(value, Mapping):
        return {
            _text(key, 80): _json_safe(item, depth + 1)
            for key, item in list(value.items())[:MAX_FIELDS]
        }
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item, depth + 1) for item in list(value)[:MAX_FIELDS]]
    return _text(value)


def _records(value):
    items = []
    for item in list(value or [])[:MAX_RECORDS]:
        items.append(_json_safe(item))
    return items


def _fields(records):
    fields = []
    for record in records:
        if not isinstance(record, Mapping):
            continue
        for key in record:
            if key not in fields:
                fields.append(key)
                if len(fields) >= MAX_FIELDS:
                    return fields
    return fields


def run(device_id, data=None, user=None):
    """按已发布平台动作执行自定义只读命令，返回裁剪后的结果。"""
    data = data if isinstance(data, dict) else {}
    commands = _commands(data.get('command'))
    auth_role = _auth_role(data.get('auth_role'))
    name = _name(data.get('name'))
    registry = _service()
    user = user or {}

    action_codes = []
    for command in commands:
        try:
            code = registry.resolve_device_action_code(device_id, command)
            if not code:
                raise PermissionError(
                    '命令未绑定到当前已发布平台动作，只能执行已发布的只读操作。'
                )
            registry.preview_platform_action(device_id, code, user=user)
        except PermissionError:
            raise
        except Exception as exc:  # noqa: BLE001 - 统一转为仓库异常语义
            _raise_engine_error(exc)
        action_codes.append(code)

    records = []
    raw_outputs = []
    failures = []
    for command, code in zip(commands, action_codes):
        try:
            result = registry.execute_platform_action(
                device_id, code, user=user, include_raw_output=True,
            )
        except Exception as exc:  # noqa: BLE001 - 统一转为仓库异常语义
            _raise_engine_error(exc)
        result = result if isinstance(result, dict) else {}
        result_records = _records(result.get('records'))
        remaining = MAX_RECORDS - len(records)
        if remaining > 0:
            records.extend(result_records[:remaining])
        output = str(result.get('raw_output') or '')
        raw_outputs.append({
            'command': command,
            'action_code': code,
            'output': output[:MAX_OUTPUT_CHARS],
            'truncated': len(output) > MAX_OUTPUT_CHARS,
        })
        if not result.get('success'):
            failures.append(
                str(result.get('error') or result.get('error_code') or '查询失败')
            )

    success = not failures
    joined = '\n\n'.join(
        f"# {item['command']}\n{item['output']}".rstrip() for item in raw_outputs
    )
    return {
        'success': success,
        'name': name,
        'auth_role': auth_role,
        'commands': commands,
        'action_codes': action_codes,
        'categories': [{
            'key': name,
            'success': success,
            'commands': commands,
            'action_codes': action_codes,
            'records': records,
            'fields': _fields(records),
            'count': len(records),
            'raw_outputs': raw_outputs,
            'error': '; '.join(failures) if failures else '',
        }],
        'records': records,
        'fields': _fields(records),
        'count': len(records),
        'raw_output': joined[:MAX_JOINT_OUTPUT_CHARS],
        'truncated': (
            len(joined) > MAX_JOINT_OUTPUT_CHARS
            or any(item['truncated'] for item in raw_outputs)
        ),
        'error': '; '.join(failures) if failures else '',
    }
