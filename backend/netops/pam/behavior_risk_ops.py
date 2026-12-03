"""PAM 行为风险识别（适配层）。

对齐上游 ``POST /pam/behavior-risk``：按运维提交的行为指标计算风险分值与
等级，分值达到 30 时由引擎写入 ``pam_behavior_flags``（状态 ``open``），
低于阈值只返回提示结果。

- 指标只接受四项计数与两项布尔信号，计数必须为非负整数，布尔接受
  布尔值或 true/1/yes/on 文本；
- 可选会话 ID 最长 128，用户标识取调用者的用户名或 ID；
- 引擎自行打开连接写库，本层只做参数校验与白名单投影，不返回租户标识。
"""
from __future__ import annotations

COUNT_METRICS = (
    'concurrent_sessions', 'blocked_commands', 'downloads', 'write_commands',
)
FLAG_METRICS = ('off_hours', 'critical_asset')
MAX_COUNT = 1_000_000
MAX_SESSION_ID = 128
DEFAULT_TENANT = 'tenant-default'
SIGNAL_LABELS = {
    'many_sessions': '多会话并发',
    'off_hours': '非工作时间访问',
    'blocked_commands': '命令多次被阻断',
    'critical_asset': '关键资产操作',
    'bulk_download': '批量下载',
    'many_writes': '大量写操作',
}


def _count(value, field: str) -> int:
    if value in (None, ''):
        return 0
    if isinstance(value, bool):
        raise ValueError(f'{field} 必须是非负整数。')
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是非负整数。') from None
    if number < 0 or number > MAX_COUNT:
        raise ValueError(f'{field} 必须在 0–{MAX_COUNT} 之间。')
    return number


def _flag(value, field: str) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ('true', '1', 'yes', 'on'):
        return True
    if text in ('false', '0', 'no', 'off', ''):
        return False
    raise ValueError(f'{field} 必须是布尔值。')


def normalize_metrics(value) -> dict:
    if value in (None, ''):
        value = {}
    if not isinstance(value, dict):
        raise ValueError('metrics 必须是 JSON 对象。')
    metrics = {}
    for field in COUNT_METRICS:
        metrics[field] = _count(value.get(field), field)
    for field in FLAG_METRICS:
        metrics[field] = _flag(value.get(field), field)
    return metrics


def normalize_session_id(value) -> str | None:
    text = str(value or '').strip()
    if len(text) > MAX_SESSION_ID:
        raise ValueError(f'session_id 不能超过 {MAX_SESSION_ID} 个字符。')
    return text or None


def _user_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('username') or actor.get('id') or 'unknown')


def _tenant_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('tenant_id') or DEFAULT_TENANT)


def _project(result) -> dict:
    payload = result if isinstance(result, dict) else {}
    raw_signals = payload.get('signals')
    signals = {}
    if isinstance(raw_signals, dict):
        signals = {
            str(key): bool(value) for key, value in raw_signals.items() if value
        }
    try:
        score = int(payload.get('risk_score') or 0)
    except (TypeError, ValueError):
        score = 0
    return {
        'id': str(payload.get('id') or ''),
        'user_id': str(payload.get('user_id') or ''),
        'session_id': str(payload.get('session_id') or ''),
        'risk_level': str(payload.get('risk_level') or 'L1'),
        'risk_score': max(0, min(100, score)),
        'signals': signals,
        'state': str(payload.get('state') or 'informational'),
        'created_at': str(payload.get('created_at') or ''),
    }


def detect(user, data) -> dict:
    """按行为指标识别风险并返回白名单结果。"""
    payload = data if isinstance(data, dict) else {}
    metrics = normalize_metrics(payload.get('metrics'))
    session_id = normalize_session_id(payload.get('session_id'))

    from netops.engine.services.pam_audit_service import detect_behavior_risk

    result = detect_behavior_risk(
        tenant_id=_tenant_id(user),
        user_id=_user_id(user),
        session_id=session_id,
        metrics=metrics,
    )
    return _project(result)
