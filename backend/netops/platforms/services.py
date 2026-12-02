"""平台注册与版本的领域服务。

HTTP 层只做参数整形与权限判定，版本生命周期与设备绑定规则仍在
vendored NEXORA ``platform_registry_service`` 中，避免绕过引擎的
安全校验。引擎函数自行管理连接与事务，本层不重复提交。
"""
from __future__ import annotations

import os
import re

PLATFORM_CODE_RE = re.compile(r'^[a-z][a-z0-9_]{2,63}$')
ACTION_CODE_RE = re.compile(r'^[a-z][a-z0-9_]{2,63}$')

PROFILE_FIELDS = (
    'platform_code',
    'name_zh',
    'name_en',
    'vendor',
    'connection_driver',
    'parser_platform',
    'description',
)
CONFLICT_STATUSES = {'OPEN', 'RESOLVED', 'IGNORED'}
RELEASE_EVENTS = {'submit', 'withdraw', 'approve', 'reject', 'publish'}


def _registry():
    from netops.engine.services import platform_registry_service

    return platform_registry_service


def _health():
    from netops.engine.services import platform_registry_health_service

    return platform_registry_health_service


def _identification():
    from netops.engine.services import platform_identification_service

    return platform_identification_service


def _text(value, field, *, max_length, required=False):
    text = str(value or '').strip()
    if not text:
        if required:
            raise ValueError(f'{field} 不能为空')
        return ''
    if len(text) > max_length:
        raise ValueError(f'{field} 长度不能超过 {max_length}')
    return text


def profile_payload(data, *, partial=False):
    """整形平台档案写入字段，并在触达引擎前完成基础校验。"""
    data = data if isinstance(data, dict) else {}
    payload = {}
    if not partial or 'platform_code' in data:
        code = _text(data.get('platform_code'), 'platform_code', max_length=64, required=True)
        if not PLATFORM_CODE_RE.match(code):
            raise ValueError('platform_code 必须以小写字母开头，仅含小写字母、数字与下划线，长度 3–64')
        payload['platform_code'] = code
    if not partial or 'connection_driver' in data:
        payload['connection_driver'] = _text(
            data.get('connection_driver'), 'connection_driver', max_length=64, required=True
        )
    if not partial or 'parser_platform' in data:
        payload['parser_platform'] = _text(
            data.get('parser_platform'), 'parser_platform', max_length=64, required=True
        )
    for field, limit in (
        ('name_zh', 128),
        ('name_en', 128),
        ('vendor', 128),
        ('description', 2000),
    ):
        if field in data:
            payload[field] = _text(data.get(field), field, max_length=limit)
    return payload


def release_payload(data):
    data = data if isinstance(data, dict) else {}
    safety_policy = data.get('safety_policy')
    if safety_policy is None:
        return {'safety_policy': {'read_only': True}}
    if not isinstance(safety_policy, dict):
        raise ValueError('safety_policy 必须是对象')
    return {'safety_policy': safety_policy}


def action_payload(data):
    data = data if isinstance(data, dict) else {}
    command = _text(data.get('command'), 'command', max_length=512, required=True)
    field_contract = data.get('field_contract')
    if field_contract is None:
        field_contract = {}
    if not isinstance(field_contract, dict):
        raise ValueError('field_contract 必须是对象')
    return {'command': command, 'field_contract': field_contract}


def reject_reason(data):
    data = data if isinstance(data, dict) else {}
    return _text(data.get('reason'), 'reason', max_length=2000)


def transition_event(value):
    event = str(value or '').strip().lower()
    if event not in RELEASE_EVENTS:
        raise ValueError('不支持的版本流转动作')
    return event


def conflict_status(value):
    status = str(value or 'OPEN').strip().upper()
    if status not in CONFLICT_STATUSES:
        raise ValueError('冲突状态仅支持 OPEN / RESOLVED / IGNORED')
    return status


def range_hours(value):
    try:
        hours = int(value or 168)
    except (TypeError, ValueError):
        raise ValueError('range_hours 必须是整数') from None
    if hours < 1 or hours > 720:
        raise ValueError('range_hours 必须在 1–720 之间')
    return hours


def conflict_limit(value):
    try:
        limit = int(value or 100)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是整数') from None
    if limit < 1 or limit > 500:
        raise ValueError('limit 必须在 1–500 之间')
    return limit


def preview_payload(data):
    data = data if isinstance(data, dict) else {}
    device_id = _text(data.get('device_id'), 'device_id', max_length=128, required=True)
    action_code = _text(data.get('action_code'), 'action_code', max_length=64, required=True)
    if not ACTION_CODE_RE.match(action_code):
        raise ValueError('action_code 必须以小写字母开头，仅含小写字母、数字与下划线')
    parameters = data.get('parameters')
    if parameters is None:
        parameters = {}
    if not isinstance(parameters, dict):
        raise ValueError('parameters 必须是对象')
    return {'device_id': device_id, 'action_code': action_code, 'parameters': parameters}


def execute_payload(data):
    """执行动作与预览使用同一份参数契约；原始输出一律不返回给调用方。"""
    return preview_payload(data)


def execute_action(data, user):
    payload = execute_payload(data)
    return _registry().execute_platform_action(
        payload['device_id'],
        payload['action_code'],
        user=user,
        parameters=payload['parameters'],
        include_raw_output=False,
    )


def action_runs(device_id, user, *, limit=20):
    """返回设备最近的平台动作执行记录（不含原始输出）。"""
    from netops.core.db import engine_connection
    from netops.engine.core.rbac import authorize_resource, is_global_administrator
    from netops.engine.core.tenant_policy import TENANT_ISOLATION_ENABLED

    device_id = _text(device_id, 'device_id', max_length=128, required=True)
    try:
        limit = int(20 if limit in (None, '') else limit)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是整数') from None
    if limit < 1 or limit > 100:
        raise ValueError('limit 必须在 1–100 之间')
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT id, tenant_id, site_id, device_group_id FROM devices WHERE id = ?',
            (device_id,),
        ).fetchone()
        if not row:
            raise LookupError('设备不存在')
        device = dict(row)
        user_tenant = str(user.get('tenant_id') or '').strip()
        device_tenant = str(device.get('tenant_id') or '').strip()
        if TENANT_ISOLATION_ENABLED and not is_global_administrator(user) and (
            not user_tenant or not device_tenant or user_tenant != device_tenant
        ):
            raise PermissionError('设备不在当前租户范围内')
        if not authorize_resource(
            user,
            'command',
            'execute',
            tenant_id=device_tenant or None,
            site_id=device.get('site_id'),
            device_group_id=device.get('device_group_id'),
        ):
            raise PermissionError('没有查看该设备动作执行记录的权限')
        rows = conn.execute(
            """SELECT id, action_code, status, failure_stage, error_code,
                      record_count, duration_ms, output_bytes, created_at
                 FROM platform_action_runs WHERE device_id = ?
                ORDER BY created_at DESC, id DESC LIMIT ?""",
            (device_id, limit),
        ).fetchall()
    return {'items': [dict(item) for item in rows]}


def capabilities():
    service = _registry()
    return {
        'write_enabled': True,
        'allowed_connection_drivers': sorted(service.ALLOWED_CONNECTION_DRIVERS),
        'legacy_textfsm_fallback_enabled': os.environ.get(
            'LEGACY_TEXTFSM_FILE_FALLBACK_ENABLED', '1'
        ).strip().lower() in {'1', 'true', 'yes', 'on'},
        'legacy_command_catalog_enabled': os.environ.get(
            'LEGACY_COMMAND_CATALOG_ENABLED', '1'
        ).strip().lower() in {'1', 'true', 'yes', 'on'},
    }


def list_profiles(user):
    return _registry().list_profiles(user)


def get_profile(profile_id, user):
    return _registry().get_profile(profile_id, user)


def create_profile(data, user):
    return _registry().create_profile(profile_payload(data), user)


def update_profile(profile_id, data, user):
    return _registry().update_profile(
        profile_id, profile_payload(data, partial=True), user
    )


def delete_profile(profile_id, user):
    return _registry().delete_profile(profile_id, user)


def list_release_actions(profile_id, user, release_id=None):
    return _registry().list_release_actions(profile_id, user, release_id or None)


def create_release(profile_id, data, user):
    return _registry().create_release(profile_id, release_payload(data), user)


def delete_release(release_id, user):
    return _registry().delete_release(release_id, user)


def update_release_action(release_id, action_code, data, user):
    return _registry().update_release_action(
        release_id, action_code, action_payload(data), user
    )


def validate_release(release_id, user):
    return _registry().validate_release(release_id, user)


def transition_release(release_id, event, user, reason=''):
    return _registry().transition_release(
        release_id, transition_event(event), user, reason=reject_reason({'reason': reason})
    )


def rollback_profile(profile_id, release_id, user):
    return _registry().rollback_profile(profile_id, release_id or None, user)


def preview_platform_migration(user):
    return _registry().preview_platform_migration(user)


def get_profile_health(profile_id, user, hours=168):
    return _health().get_profile_health(profile_id, user, range_hours=hours)


def list_identification_conflicts(user, status='OPEN', limit=100):
    return _identification().list_identification_conflicts(
        user, status=status, limit=limit
    )


def preview_platform_action(data, user):
    payload = preview_payload(data)
    return _registry().preview_platform_action(
        payload['device_id'],
        payload['action_code'],
        user=user,
        parameters=payload['parameters'],
    )

# ──────────────────────────────────────────────
# 设备平台识别与绑定
# ──────────────────────────────────────────────

MAX_IDENTIFICATION_COMMANDS = 20
MAX_IDENTIFICATION_OUTPUT = 100_000


def _observations(value):
    if value in (None, ''):
        return {}
    if isinstance(value, str):
        import json

        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f'识别命令输出不是合法 JSON：{exc}') from exc
    if not isinstance(value, dict):
        raise ValueError('observations 必须是「命令 -> 输出」的对象')
    normalized = {}
    for key, output in value.items():
        command = str(key or '').strip()
        if not command:
            continue
        text = str(output or '')
        if len(text) > MAX_IDENTIFICATION_OUTPUT:
            raise ValueError(f'命令输出过长：{command}')
        normalized[command] = text
    if len(normalized) > MAX_IDENTIFICATION_COMMANDS:
        raise ValueError(f'识别命令最多 {MAX_IDENTIFICATION_COMMANDS} 条')
    return normalized


def identify_observations(data, user):
    """根据调用方粘贴的命令输出推断设备平台，不连接设备。"""
    data = data if isinstance(data, dict) else {}
    observations = _observations(data.get('observations'))
    if not observations:
        raise ValueError('请提供至少一条识别命令输出')
    platform_code = _text(data.get('platform_code'), 'platform_code', max_length=64)
    return _identification().identify_platforms(
        observations, user, platform_code=platform_code
    )


def identify_device(device_id, data, user):
    """优先用已采集库存版本识别；仅当调用方提供命令输出时才比对规则。"""
    data = data if isinstance(data, dict) else {}
    observations = _observations(data.get('observations'))
    service = _identification()
    if observations:
        platform_code = _text(data.get('platform_code'), 'platform_code', max_length=64)
        return service.identify_device(
            device_id, observations, user, platform_code=platform_code
        )
    result = service.identify_device_from_inventory(device_id, user)
    if result is None:
        raise ValueError('设备没有已采集的版本信息，请提供识别命令输出后再试')
    return result


DETECT_SOURCES = ('snmp_live', 'snmp_inventory', 'cli', 'observations')

DETECT_FIELDS = (
    'device_id',
    'source',
    'source_detail',
    'version',
    'vendor',
    'detected_vendor',
    'inventory_vendor',
    'inventory_platform',
    'vendor_source',
    'parser_platform',
    'connection_driver',
    'commands',
    'success',
    'status',
    'reason',
    'suggestions',
    'selected',
)

DETECT_ERROR_MESSAGES = {
    'DEVICE_NOT_FOUND': (404, '设备不存在'),
    'DEVICE_SCOPE_DENIED': (403, '设备不在当前资源范围内'),
    'PLATFORM_SCOPE_DENIED': (403, '平台档案不在当前资源范围内'),
    'IDENTIFICATION_DRIVER_UNSUPPORTED': (409, '该设备的连接驱动没有获批的识别命令'),
    'IDENTIFICATION_COMMAND_FAILED': (502, '设备识别命令执行失败'),
    'IDENTIFICATION_OUTPUT_EMPTY': (502, '设备识别命令没有返回内容'),
}


class PlatformDetectError(ValueError):
    """自动识别失败的中文错误；视图层按 ``status_code`` 转成 DRF 异常。"""

    def __init__(self, message, *, status_code=400):
        super().__init__(message)
        self.status_code = status_code


def _detect_error(exc):
    """把引擎识别异常转成中文错误，避免透出引擎原文与设备输出。"""
    code = str(getattr(exc, 'code', '') or '').strip().upper()
    if code in DETECT_ERROR_MESSAGES:
        status_code, message = DETECT_ERROR_MESSAGES[code]
        return PlatformDetectError(message, status_code=status_code)
    if isinstance(exc, PermissionError):
        return PlatformDetectError('设备不在当前资源范围内', status_code=403)
    if isinstance(exc, LookupError):
        return PlatformDetectError('设备不存在', status_code=404)
    return PlatformDetectError('设备平台识别失败，请稍后重试', status_code=502)


def _detect_message(source):
    if source == 'snmp_live':
        return '已使用实时 SNMP 身份识别，跳过 CLI 探测'
    if source == 'snmp_inventory':
        return '已使用已采集的 SNMP 库存版本识别，跳过 CLI 探测'
    if source == 'cli':
        return '已使用 CLI 识别命令，原始输出不会返回'
    return ''


def _detect_payload(result):
    """只保留白名单字段；``commands`` 只返回命令名，不返回输出。"""
    if not isinstance(result, dict):
        raise PlatformDetectError('设备平台识别失败，请稍后重试', status_code=502)
    payload = {}
    for field in DETECT_FIELDS:
        if field not in result:
            continue
        value = result[field]
        if field == 'commands':
            payload[field] = [str(item) for item in value or [] if str(item or '').strip()]
        elif field in ('suggestions', 'selected'):
            payload[field] = value if isinstance(value, (list, dict)) else None
        else:
            payload[field] = value
    source = str(payload.get('source') or '')
    if source not in DETECT_SOURCES:
        payload.pop('source', None)
    return payload


def detect_platform_device(device_id, data, user):
    """按引擎识别链自动识别设备平台：命令输出 → SNMP → 库存 → CLI。"""
    device_id = _text(device_id, 'device_id', max_length=128, required=True)
    data = data if isinstance(data, dict) else {}
    observations = _observations(data.get('observations'))
    service = _identification()
    try:
        if observations:
            platform_code = _text(data.get('platform_code'), 'platform_code', max_length=64)
            result = service.identify_device(
                device_id, observations, user, platform_code=platform_code
            )
            source = 'observations'
        else:
            result = service.identify_device_from_snmp(device_id, user)
            source = 'snmp_live'
            if result is None:
                result = service.identify_device_from_inventory(device_id, user)
                source = 'snmp_inventory'
            if result is None:
                result = service.identify_device_live(device_id, user)
                source = 'cli'
    except Exception as exc:  # noqa: BLE001 - 统一识别错误边界
        raise _detect_error(exc) from exc
    payload = _detect_payload(result)
    payload.setdefault('device_id', device_id)
    payload.setdefault('source', source)
    return {
        'success': True,
        'data': payload,
        'message': _detect_message(str(payload.get('source') or source)),
    }


def bind_device(device_id, data, user):
    data = data if isinstance(data, dict) else {}
    profile_id = _text(
        data.get('platform_profile_id'), 'platform_profile_id', max_length=64, required=True
    )
    return _identification().bind_device(
        device_id,
        profile_id,
        user,
        force=bool(data.get('force')),
        allow_version_mismatch=bool(data.get('allow_version_mismatch')),
        binding_source='MANUAL',
    )
