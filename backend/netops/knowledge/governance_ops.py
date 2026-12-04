"""AI 配置生成与变更草稿（适配层）。

对齐上游 ``/governance/generate-config`` 与 ``/governance/create-draft``：
- 生成由引擎 ``ai.services.config_generation`` 完成，默认关闭，未开启
  ``AI_ENABLED`` 时视图直接拒绝；
- 生成结果按白名单投影，并对命令、验证命令与回滚命令签发计划令牌，
  令牌绑定用户、租户、命令摘要与 30 分钟有效期；
- 草稿只接受服务端签发且未被篡改的方案，含高危告警时必须显式确认风险，
  再由引擎 ``ai.services.change_governance`` 写入 ``change_orders``。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from django.conf import settings

DEFAULT_TENANT = 'tenant-default'
MAX_INTENT = 2000
MAX_VENDOR = 64
MAX_PLATFORM = 64
DEFAULT_VENDOR = 'Huawei'
DEFAULT_PLATFORM = 'huawei_vrp'
MAX_TITLE = 200
MAX_DEVICE_ID = 128
MAX_COMMAND = 2000
MAX_COMMANDS = 500
MAX_VERIFICATION = 200
MAX_ROLLBACK = 500
MIN_TOKEN = 16
MAX_TOKEN = 4096
TOKEN_TTL_SECONDS = 30 * 60


class PlanTokenError(Exception):
    """计划令牌无效、过期或与提交内容不一致（映射 403）。"""


class DraftRiskNotAcknowledged(Exception):
    """方案含高危命令告警但未确认风险（映射 409）。"""


def _text(value, field: str, max_length: int, required: bool = False) -> str:
    text = str(value or '').strip()
    if required and not text:
        raise ValueError(f'{field} 不能为空。')
    if len(text) > max_length:
        raise ValueError(f'{field} 不能超过 {max_length} 个字符。')
    return text


def _identity(user) -> tuple[str, str, str]:
    actor = user if isinstance(user, dict) else {}
    username = str(actor.get('username') or '').strip()
    user_id = str(actor.get('id') or username or '').strip()
    tenant_id = str(actor.get('tenant_id') or DEFAULT_TENANT)
    return username, user_id, tenant_id


def _roles(user) -> list[str]:
    actor = user if isinstance(user, dict) else {}
    role = str(actor.get('role') or '').strip()
    return [role] if role else []


def _str_list(value, field: str, maximum: int, required: bool = False) -> list[str]:
    if value in (None, ''):
        value = []
    if not isinstance(value, list):
        raise ValueError(f'{field} 必须是数组。')
    if len(value) > maximum:
        raise ValueError(f'{field} 不能超过 {maximum} 条。')
    items = []
    for item in value:
        text = str(item or '').strip()
        if not text:
            continue
        if len(text) > MAX_COMMAND:
            raise ValueError(f'{field} 中每条命令不能超过 {MAX_COMMAND} 个字符。')
        items.append(text)
    if required and not items:
        raise ValueError(f'{field} 不能为空。')
    return items


def _digest(commands, verification, rollback) -> str:
    body = json.dumps(
        {
            'commands': list(commands or []),
            'verification': list(verification or []),
            'rollback': list(rollback or []),
        },
        ensure_ascii=False,
        separators=(',', ':'),
    )
    return hashlib.sha256(body.encode('utf-8')).hexdigest()


def _sign(raw: bytes) -> str:
    key = hashlib.sha256(
        ('nexora-ai-plan-token:' + str(settings.SECRET_KEY or '')).encode('utf-8')
    ).digest()
    return hmac.new(key, raw, hashlib.sha256).hexdigest()


def issue_plan_token(user, commands, verification, rollback, has_warnings) -> str:
    _, user_id, tenant_id = _identity(user)
    claims = {
        'u': user_id,
        't': tenant_id,
        'd': _digest(commands, verification, rollback),
        'w': bool(has_warnings),
        'e': int(time.time()) + TOKEN_TTL_SECONDS,
    }
    raw = json.dumps(claims, separators=(',', ':'), sort_keys=True).encode('utf-8')
    encoded = base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')
    return f'{encoded}.{_sign(raw)}'


def verify_plan_token(user, token, commands, verification, rollback) -> dict:
    _, user_id, tenant_id = _identity(user)

    def deny(code: str) -> PlanTokenError:
        return PlanTokenError(code)

    try:
        encoded, signature = str(token or '').rsplit('.', 1)
        raw = base64.urlsafe_b64decode(encoded + '=' * (-len(encoded) % 4))
        claims = json.loads(raw)
    except (TypeError, ValueError):
        raise deny('AI 计划令牌无效，请重新生成配置方案。') from None
    if not isinstance(claims, dict) or not hmac.compare_digest(_sign(raw), signature):
        raise deny('AI 计划令牌无效，请重新生成配置方案。')
    if int(claims.get('e') or 0) < int(time.time()):
        raise deny('AI 计划令牌已过期，请重新生成配置方案。')
    if claims.get('u') != user_id or claims.get('t') != tenant_id:
        raise deny('AI 计划令牌与当前账号或租户不匹配。')
    if claims.get('d') != _digest(commands, verification, rollback):
        raise deny('提交的命令与生成方案不一致，请重新生成。')
    return claims


def _project_warnings(value) -> list[dict]:
    result = []
    for item in value or []:
        if not isinstance(item, dict):
            continue
        result.append({
            'command': str(item.get('command') or ''),
            'risk': str(item.get('risk') or ''),
            'reason': str(item.get('reason') or ''),
        })
    return result[:50]


def generate_config(user, data) -> dict:
    """生成厂商配置方案并签发计划令牌；调用方负责 AI 开关校验。"""
    payload = data if isinstance(data, dict) else {}
    intent = _text(payload.get('intent'), 'intent', MAX_INTENT, required=True)
    vendor = _text(payload.get('vendor'), 'vendor', MAX_VENDOR) or DEFAULT_VENDOR
    platform = _text(payload.get('platform'), 'platform', MAX_PLATFORM) or DEFAULT_PLATFORM
    username, _, tenant_id = _identity(user)

    from netops.engine.ai.services.config_generation import config_generation_service
    from netops.knowledge.ai_analysis_ops import _run_async

    result = _run_async(
        config_generation_service.generate_config(
            intent=intent,
            vendor=vendor,
            platform=platform,
            user_id=username or 'user',
            tenant_id=tenant_id,
            roles=_roles(user),
        )
    )
    result = result if isinstance(result, dict) else {}
    commands = _str_list(result.get('commands'), 'commands', MAX_COMMANDS)
    verification = _str_list(
        result.get('verification_commands'), 'verification_commands', MAX_VERIFICATION,
    )
    rollback = _str_list(result.get('rollback_commands'), 'rollback_commands', MAX_ROLLBACK)
    warnings = _project_warnings(result.get('safety_warnings'))
    payload = {
        'intent': intent,
        'vendor': vendor,
        'platform': platform,
        'commands': commands,
        'verification_commands': verification,
        'rollback_commands': rollback,
        'summary': _text(result.get('summary'), 'summary', 4000),
        'safety_warnings': warnings,
        'requires_approval': bool(result.get('requires_approval')) or bool(commands),
        'request_id': _text(result.get('request_id'), 'request_id', 128),
        'expires_in': TOKEN_TTL_SECONDS,
    }
    if commands:
        payload['plan_token'] = issue_plan_token(
            user, commands, verification, rollback, bool(warnings),
        )
    else:
        payload['plan_token'] = ''
    return payload


def create_draft(user, data) -> dict:
    """用服务端签发的方案创建变更工单草稿。"""
    payload = data if isinstance(data, dict) else {}
    title = _text(payload.get('title'), 'title', MAX_TITLE, required=True)
    device_id = _text(payload.get('device_id'), 'device_id', MAX_DEVICE_ID, required=True)
    commands = _str_list(payload.get('commands'), 'commands', MAX_COMMANDS, required=True)
    verification = _str_list(
        payload.get('verification_commands'), 'verification_commands', MAX_VERIFICATION,
    )
    rollback = _str_list(payload.get('rollback_commands'), 'rollback_commands', MAX_ROLLBACK)
    token = _text(payload.get('plan_token'), 'plan_token', MAX_TOKEN, required=True)
    if len(token) < MIN_TOKEN:
        raise PlanTokenError('AI 计划令牌无效，请重新生成配置方案。')
    risk_acknowledged = payload.get('risk_acknowledged') is True

    claims = verify_plan_token(user, token, commands, verification, rollback)
    if claims.get('w') and not risk_acknowledged:
        raise DraftRiskNotAcknowledged(
            '该方案包含高危命令告警，请确认风险后再提交变更草稿。'
        )

    username, user_id, tenant_id = _identity(user)
    if not username or not user_id:
        raise PlanTokenError('当前账号缺少可用的请求人身份，无法创建变更草稿。')

    from netops.engine.ai.services.change_governance import change_governance_service

    result = change_governance_service.create_change_draft(
        title=title,
        device_id=device_id,
        commands=commands,
        verification_commands=verification,
        rollback_commands=rollback,
        created_by=username,
        requester_id=user_id,
        tenant_id=tenant_id,
    )
    result = result if isinstance(result, dict) else {}
    return {
        'change_id': str(result.get('change_id') or ''),
        'order_number': str(result.get('order_number') or ''),
        'title': str(result.get('title') or title),
        'device_id': str(result.get('device_id') or device_id),
        'status': str(result.get('status') or 'draft'),
        'requires_human_approval': bool(result.get('requires_human_approval', True)),
        'command_count': len(commands),
        'verification_count': len(verification),
        'rollback_count': len(rollback),
        'created_at': str(result.get('created_at') or ''),
    }
