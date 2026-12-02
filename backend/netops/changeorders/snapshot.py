"""变更工单审批快照与执行前置校验。

引擎把「审批时冻结的内容」哈希进 ``result_detail.approval_snapshot_hash``，
并在进入实施、记录验证、完成工单前逐项复核。这里对齐同一份口径：

- 快照覆盖工单内容、目标设备、命令、控制表与附件摘要；
- 变更窗口以 UTC 比较，无时区的历史值按 Asia/Shanghai 解释；
- 实施授权要求实施人身份、独立终审人、明确的执行权限配置与 MFA；
- 完成工单前必须有通过的技术验证（配置业务验证时还要业务验证）。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

APPROVAL_SNAPSHOT_VERSION = 2
CHANGE_WINDOW_TIMEZONE = ZoneInfo('Asia/Shanghai')
MFA_VALID_SECONDS = 300


def _parse_window_time(value):
    raw = str(value or '').strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=CHANGE_WINDOW_TIMEZONE)
    return parsed.astimezone(timezone.utc)


def _snapshot_time_value(value):
    raw = str(value or '').strip()
    parsed = _parse_window_time(raw)
    return parsed.isoformat() if parsed else raw


def _attachment_scope(order):
    attachments = order.get('control_sheet_attachments')
    if not isinstance(attachments, list):
        attachments = []
    scope = [
        {
            'id': str(item.get('id') or ''),
            'file_name': str(item.get('file_name') or ''),
            'file_size': int(item.get('file_size') or 0),
            'created_at': str(item.get('created_at') or ''),
            'sha256': str(item.get('sha256') or ''),
        }
        for item in attachments if isinstance(item, dict)
    ]
    scope.sort(key=lambda item: (item['id'], item['created_at'], item['file_name']))
    return scope


def approval_snapshot_hash(order):
    """把影响审批结论与执行范围的内容规范化后求哈希。"""
    from netops.engine.services.change_order_service import normalize_control_sheet_identity

    order = order if isinstance(order, dict) else {}
    payload = {
        'version': APPROVAL_SNAPSHOT_VERSION,
        'title': order.get('title') or '',
        'description': order.get('description') or '',
        'requester_id': str(order.get('requester_id') or ''),
        'assigned_initial_reviewer_id': str(order.get('assigned_initial_reviewer_id') or ''),
        'assigned_final_approver_id': str(order.get('assigned_final_approver_id') or ''),
        'order_type': order.get('order_type') or '',
        'emergency_reason': str(order.get('emergency_reason') or '').strip(),
        'emergency_review_owner_id': str(order.get('emergency_review_owner_id') or '').strip(),
        'emergency_review_due_at_utc': _snapshot_time_value(order.get('emergency_review_due_at')),
        'priority': order.get('priority') or '',
        'target_devices': order.get('target_devices') or [],
        'commands': order.get('commands') or [],
        'rollback_plan': order.get('rollback_plan') or '',
        'risk_level': order.get('risk_level') or '',
        'scheduled_start_utc': _snapshot_time_value(order.get('scheduled_start')),
        'scheduled_end_utc': _snapshot_time_value(order.get('scheduled_end')),
        'authorization_exempt': bool(order.get('authorization_exempt')),
        'command_template': order.get('command_template') or {},
        'control_sheet': normalize_control_sheet_identity(order.get('control_sheet')),
        'control_sheet_attachments': _attachment_scope(order),
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _window_bounds(order):
    raw_start = str(order.get('scheduled_start') or '').strip()
    raw_end = str(order.get('scheduled_end') or '').strip()
    start = _parse_window_time(raw_start)
    end = _parse_window_time(raw_end)
    return raw_start, raw_end, start, end


def assert_window_approvable(order, now=None):
    """审批前允许窗口尚未开始，但必须存在且未过期。"""
    raw_start, raw_end, start, end = _window_bounds(order)
    if not raw_start or not raw_end:
        raise ValueError('变更窗口缺失，必须调整后重新提交审批')
    if start is None or end is None or start >= end:
        raise ValueError('变更窗口无效，必须修正后重新提交审批')
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    if current.astimezone(timezone.utc) >= end:
        raise ValueError('变更窗口已结束，请调整实施时间并重新提交审批')
    return start, end


def assert_window_open(order, now=None):
    """进入实施与执行前要求窗口已开始且未结束。"""
    raw_start, raw_end, start, end = _window_bounds(order)
    if not raw_start or not raw_end:
        raise ValueError('变更窗口缺失，必须重新申请并重新审批')
    if start is None or end is None or start >= end:
        raise ValueError('变更窗口无效，必须修正后重新审批')
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    if current < start:
        raise ValueError('变更窗口尚未开始，暂不能实施')
    if current >= end:
        raise ValueError('变更窗口已结束，必须重新申请并重新审批')
    return start, end


def assert_explicit_execution_profile(user, resource_type, action='execute'):
    """管理员的总角色通配不能替代明确的执行权限配置。"""
    user = user if isinstance(user, dict) else {}
    if user.get('role') == 'Administrator' and not str(user.get('role_profile') or '').strip():
        raise PermissionError(
            f'管理员账号必须具备明确的 {resource_type}.{action} 执行权限配置'
        )


def _detail(order):
    value = order.get('result_detail')
    return value if isinstance(value, dict) else {}


def assert_mfa_valid(order, user_id, username, now=None):
    detail = _detail(order)
    if (
        str(detail.get('mfa_verified_by_id') or '') != str(user_id or '')
        or str(detail.get('mfa_verified_by') or '') != str(username or '')
    ):
        raise PermissionError('实施 MFA 身份与当前账号不一致')
    raw_verified_at = str(detail.get('mfa_verified_at') or '').strip()
    try:
        verified_at = datetime.fromisoformat(raw_verified_at.replace('Z', '+00:00'))
        if verified_at.tzinfo is None:
            verified_at = verified_at.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        raise PermissionError('实施授权缺少有效的 MFA 记录') from None
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    age = (
        current.astimezone(timezone.utc) - verified_at.astimezone(timezone.utc)
    ).total_seconds()
    if age < -30 or age > MFA_VALID_SECONDS:
        raise PermissionError('实施 MFA 已过期或时间无效，请重新完成实施授权')


def current_records(order, *, rollback=False):
    """取出与当前审批快照一致的验证记录；回退时只看回退开始之后的记录。"""
    detail = _detail(order)
    records = detail.get('verification_records')
    if not isinstance(records, list):
        return []
    snapshot = approval_snapshot_hash(order)
    matched = [
        item for item in records
        if isinstance(item, dict)
        and str(item.get('approval_snapshot_hash') or '') == snapshot
    ]
    if not rollback:
        return matched
    rollback_started_at = str(detail.get('rollback_started_at') or '').strip()
    if not rollback_started_at:
        raise ValueError('回退恢复验证缺少回退开始记录')
    try:
        rollback_started = datetime.fromisoformat(
            rollback_started_at.replace('Z', '+00:00')
        )
    except ValueError:
        raise ValueError('回退开始时间无效，不能完成回退') from None
    if rollback_started.tzinfo is None:
        rollback_started = rollback_started.replace(tzinfo=timezone.utc)
    filtered = []
    for record in matched:
        try:
            recorded_at = datetime.fromisoformat(
                str(record.get('created_at') or '').replace('Z', '+00:00')
            )
        except ValueError:
            continue
        if recorded_at.tzinfo is None:
            recorded_at = recorded_at.replace(tzinfo=timezone.utc)
        if recorded_at.astimezone(timezone.utc) >= rollback_started.astimezone(timezone.utc):
            filtered.append(record)
    return filtered


def assert_verification_complete(order, *, rollback=False):
    from netops.engine.services.change_order_service import (
        control_sheet_business_confirmer,
        normalize_control_sheet_identity,
    )

    records = current_records(order, rollback=rollback)
    technical = [item for item in records if item.get('kind') == 'technical']
    if not technical or technical[-1].get('result') != 'passed':
        if rollback:
            raise ValueError('回退完成前必须记录回退后的技术恢复验证')
        raise ValueError('完成工单前必须有通过的技术验证记录')

    control_sheet = normalize_control_sheet_identity(order.get('control_sheet'))
    confirmer = control_sheet_business_confirmer(control_sheet)
    business_configured = bool(
        str(control_sheet.get('business_verify') or '').strip()
        or str(confirmer.get('id') or '').strip()
        or str(confirmer.get('username') or '').strip()
    )
    if business_configured:
        business = [item for item in records if item.get('kind') == 'business']
        if not business or business[-1].get('result') != 'passed':
            if rollback:
                raise ValueError('该工单已配置业务验证，回退完成前必须有通过的业务恢复验证')
            raise ValueError('该工单已配置业务验证，完成前必须有通过的业务验证记录')


def resolve_active_implementer(conn, order):
    """按稳定用户 ID 解析工单指定的实施人。"""
    from netops.engine.services.change_order_service import (
        control_sheet_implementer,
        normalize_control_sheet_identity,
    )

    control_sheet = normalize_control_sheet_identity(order.get('control_sheet'))
    implementer = control_sheet_implementer(control_sheet)
    implementer_id = str(implementer.get('id') or '').strip()
    if not implementer_id:
        raise ValueError('工单未指定实施人，必须指派实施人并重新审批')
    row = conn.execute(
        'SELECT id, username, role, role_profile, status, tenant_id, scope_mode '
        'FROM users WHERE id = ?',
        (implementer_id,),
    ).fetchone()
    if not row:
        raise PermissionError('指定实施人账号不存在，不能实施')
    resolved = dict(row)
    if str(resolved.get('status') or '').lower() != 'active':
        raise PermissionError('指定实施人账号已停用，不能实施')
    order_tenant = str(order.get('tenant_id') or '')
    implementer_tenant = str(resolved.get('tenant_id') or '')
    if order_tenant and implementer_tenant and order_tenant != implementer_tenant:
        raise PermissionError('指定实施人与工单不属于同一租户')
    return resolved


def assert_snapshot_matches(order):
    """审批快照必须存在、版本一致且内容未变化。"""
    detail = _detail(order)
    approved_hash = str(detail.get('approval_snapshot_hash') or '')
    if not approved_hash:
        raise ValueError('该工单缺少审批快照，必须退回并重新审批后才能实施')
    if int(detail.get('approval_snapshot_version') or 0) != APPROVAL_SNAPSHOT_VERSION:
        raise ValueError('工单使用旧版审批快照，必须重新审批后才能实施')
    if approved_hash != approval_snapshot_hash(order):
        raise ValueError('审批后的设备、参数、命令或 Playbook 快照已变化，必须重新审批')
    return approved_hash


def archive_authorization(result_detail, *, actor, reason, at):
    """保留并作废当前的一次性执行授权事实。"""
    from netops.engine.services.change_order_service import (
        archive_change_order_approval_authorization,
    )

    archive_change_order_approval_authorization(
        result_detail, actor=actor, reason=reason, at=at,
    )


def utc_now_iso():
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace('+00:00', 'Z')
    )


def iso_after(seconds):
    moment = datetime.now(timezone.utc) + timedelta(seconds=seconds)
    return moment.replace(microsecond=0).isoformat().replace('+00:00', 'Z')
