"""PAM 会话操作摘要：存在性校验、引擎摘要生成与白名单投影。"""
from __future__ import annotations

INT_FIELDS = (
    'command_count',
    'configuration_command_count',
    'high_risk_count',
    'blocked_count',
)


def _as_int(value) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def get_summary(conn, session_id, tenant_id='') -> dict:
    """生成会话操作摘要；会话不存在返回 LookupError。"""
    normalized = str(session_id or '').strip()
    if not normalized:
        raise ValueError('会话 ID 不能为空。')
    row = conn.execute(
        'SELECT id FROM pam_sessions WHERE id = ?', (normalized,),
    ).fetchone()
    if not row:
        raise LookupError('PAM 会话不存在')
    from netops.engine.services import pam_audit_service

    try:
        payload = pam_audit_service.generate_session_summary(
            tenant_id=str(tenant_id or '').strip() or 'tenant-default',
            session_id=normalized,
            generated_by='sxdevops',
        )
    except ValueError as exc:
        raise ValueError('生成会话摘要失败，请检查会话命令流水。') from exc
    payload = payload if isinstance(payload, dict) else {}
    summary = {'session_id': normalized}
    for key in INT_FIELDS:
        summary[key] = _as_int(payload.get(key))
    actions = payload.get('commands_by_action')
    summary['commands_by_action'] = (
        {str(name): _as_int(count) for name, count in actions.items()}
        if isinstance(actions, dict)
        else {}
    )
    summary['final_verification'] = str(payload.get('final_verification') or 'unknown')
    if payload.get('generated_at'):
        summary['generated_at'] = str(payload.get('generated_at'))
    return summary
