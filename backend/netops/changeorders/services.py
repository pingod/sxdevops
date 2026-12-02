"""网络变更工单。

覆盖列表、汇总、创建、详情、更新、删除、过渡与模板/收藏，以及实施阶段的
责任人指派、技术/业务验证、控制表上传、紧急变更事后复核、执行时间线与
工单号预校验。审批职责分离沿用引擎语义：申请人不能审批自己的工单，最终
审批只授予管理员；进入实施前必须通过审批快照复核与 MFA。
"""
from __future__ import annotations

import logging
import uuid

from . import snapshot

logger = logging.getLogger('netops.changeorders')

TRANSITION_LABELS = {
    'draft': '草稿',
    'initial_review': '待初审',
    'final_review': '待终审',
    'approved': '已批准',
    'implementing': '实施中',
    'completed': '已完成',
    'implementation_review': '待实施复核',
    'implementation_result_review': '待结果复核',
    'rollback_in_progress': '回滚中',
    'rolled_back': '已回滚',
    'rejected': '已驳回',
    'failed': '实施失败',
    'cancelled': '已取消',
    'pending': '待审批',
    'executing': '执行中',
}
# 需要管理员关注的流转：新审批、结果复核与最终结论。
ADMIN_NOTIFY_STATUSES = {
    'initial_review', 'final_review', 'implementation_result_review',
    'approved', 'rejected', 'cancelled',
}


def _notify_transition(order, status, actor_id, comment=''):
    """把状态流转写成相关人员的站内消息；通知失败不影响流转结果。"""
    from netops.core import notifications

    order_id = str(order.get('id') or '')
    label = TRANSITION_LABELS.get(status, status)
    order_number = str(order.get('order_number') or order_id)
    order_title = str(order.get('title') or '').strip()
    title = f'变更工单{label}：{order_number}'
    body = f'工单「{order_title}」已流转为{label}。' if order_title else f'工单已流转为{label}。'
    if comment:
        body = f'{body}\n意见：{comment}'
    recipients = {
        value for value in (
            str(order.get('requester_id') or '').strip(),
            str(order.get('assigned_initial_reviewer_id') or '').strip(),
            str(order.get('assigned_final_approver_id') or '').strip(),
        ) if value
    }
    try:
        if status in ADMIN_NOTIFY_STATUSES:
            recipients.update(notifications.user_ids_for_roles(['Administrator']))
        notifications.notify_users(
            recipients,
            exclude_user_id=actor_id,
            category='change_order',
            title=title,
            body=body,
            link='/netops/change-orders',
            ref_type='change_order',
            ref_id=order_id,
        )
    except Exception:  # noqa: BLE001 - 通知失败不阻断状态流转
        logger.warning('change order notification failed', exc_info=True)


def _text(value, field, limit, *, required=False):
    text = str(value or '').strip()
    if not text:
        if required:
            raise ValueError(f'{field} 不能为空')
        return ''
    if len(text) > limit:
        raise ValueError(f'{field} 长度不能超过 {limit}')
    return text


ALLOWED_STATUSES = {
    'draft', 'initial_review', 'final_review', 'approved', 'implementing', 'completed',
    'implementation_review', 'implementation_result_review',
    'rollback_in_progress', 'rolled_back', 'rejected', 'failed', 'cancelled',
    'pending', 'executing',
}
ALLOWED_TRANSITIONS = {
    'draft': {'initial_review', 'cancelled'},
    'initial_review': {'final_review', 'rejected', 'cancelled'},
    'final_review': {'approved', 'rejected', 'cancelled', 'initial_review'},
    'approved': {'implementing', 'cancelled'},
    'implementing': {'completed', 'implementation_review', 'failed', 'rollback_in_progress', 'cancelled'},
    'rollback_in_progress': {'rolled_back', 'failed'},
    'failed': {'implementation_review', 'rollback_in_progress', 'cancelled'},
    'implementation_review': {'completed', 'implementation_result_review'},
    'implementation_result_review': {'completed', 'failed'},
    'rejected': {'draft', 'cancelled'},
    'completed': set(),
    'rolled_back': set(),
    'cancelled': set(),
    'pending': {'approved', 'rejected', 'cancelled'},
    'executing': {'completed', 'failed', 'rollback_in_progress', 'cancelled'},
}
EDITABLE_FIELDS = {
    'title': 256,
    'description': 20000,
    'priority': 32,
    'order_type': 32,
    'rollback_plan': 20000,
    'risk_level': 32,
    'scheduled_start': 64,
    'scheduled_end': 64,
    'assigned_initial_reviewer_id': 128,
    'assigned_initial_reviewer_username': 128,
    'assigned_final_approver_id': 128,
    'assigned_final_approver_username': 128,
    'emergency_reason': 4000,
    'emergency_review_owner_id': 128,
    'emergency_review_due_at': 64,
}
RESULT_REVIEW_STATUSES = {'implementation_review', 'implementation_result_review'}
# 进入这些状态后，附件与责任人变化会让原审批失效。
IMPLEMENTATION_STATUSES = {'implementing', 'executing', 'completed', 'failed', 'rollback_in_progress', 'rolled_back'}
TERMINAL_STATUSES = {'completed', 'rolled_back', 'cancelled'}
ASSIGNMENT_TERMINAL_STATUSES = {
    'completed', 'rolled_back', 'cancelled',
    'implementation_review', 'implementation_result_review',
}
VERIFICATION_STATUSES = {'implementing', 'failed', 'rollback_in_progress', 'rolled_back'}
VERIFICATION_KINDS = ('technical', 'business')
VERIFICATION_RESULTS = ('passed', 'failed')
CONTROL_SHEET_UPLOAD_STATUSES = {'draft', 'initial_review', 'final_review', 'approved', 'implementing'}
EMERGENCY_OUTCOMES = ('accepted', 'follow_up_required')
TIMELINE_LIMIT = 200


def _engine():
    from netops.engine.services import change_order_service

    return change_order_service


def _connection():
    from netops.engine.database.core import get_db_connection

    return get_db_connection()


def _tenant(user):
    from netops.engine.core.tenant_policy import tenant_id_for_write

    return tenant_id_for_write(user=user)


def _user_id(user):
    return str(user.get('id') or user.get('user_id') or user.get('username') or '')


def _page(value, field, default, minimum, maximum):
    try:
        number = int(value if value not in (None, '') else default)
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数') from None
    if number < minimum or number > maximum:
        raise ValueError(f'{field} 必须在 {minimum}–{maximum} 之间')
    return number


def _payload(data, partial=False):
    data = data if isinstance(data, dict) else {}
    payload = {}
    for field, limit in EDITABLE_FIELDS.items():
        if field not in data:
            continue
        payload[field] = _text(data.get(field), field, limit)
    if not partial and not payload.get('title'):
        raise ValueError('title 不能为空')
    for field in ('target_devices', 'commands', 'command_template', 'control_sheet'):
        if field in data:
            value = data.get(field)
            if value is not None and not isinstance(value, (list, dict)):
                raise ValueError(f'{field} 必须是对象或数组')
            payload[field] = value
    return payload


def list_orders(params, user):
    params = params if isinstance(params, dict) else {}
    bookmarked = str(params.get('bookmarked') or '').strip().lower() in {'1', 'true', 'yes'}
    with _connection() as conn:
        items, total = _engine().list_change_orders(
            conn,
            page=_page(params.get('page'), 'page', 1, 1, 10000),
            page_size=_page(params.get('page_size'), 'page_size', 20, 1, 100),
            status=_text(params.get('status'), 'status', 32),
            priority=_text(params.get('priority'), 'priority', 32),
            search=_text(params.get('search'), 'search', 200),
            order_type=_text(params.get('order_type'), 'order_type', 32),
            bookmarked_by=_user_id(user) if bookmarked else '',
            requester_id=_user_id(user),
            tenant_id=_tenant(user),
        )
    return {'items': items, 'total': total}


def get_summary(user):
    with _connection() as conn:
        return _engine().get_summary(
            conn,
            user_id=_user_id(user),
            username=str(user.get('username') or ''),
            tenant_id=_tenant(user),
            requester_id=_user_id(user),
        )


def get_order(order_id, user):
    with _connection() as conn:
        order = _engine().get_change_order(conn, order_id)
    if not order:
        raise LookupError('变更工单不存在')
    return order


def create_order(data, user):
    data = data if isinstance(data, dict) else {}
    payload = _payload(data)
    username = str(user.get('username') or '')
    with _connection() as conn:
        return _engine().create_change_order(
            conn,
            title=payload['title'],
            description=payload.get('description', ''),
            incident_id=_text(data.get('incident_id'), 'incident_id', 128),
            order_type=payload.get('order_type') or 'config_change',
            priority=payload.get('priority') or 'medium',
            requester_id=_user_id(user),
            requester_username=username,
            tenant_id=_tenant(user),
            assigned_initial_reviewer_id=payload.get('assigned_initial_reviewer_id', ''),
            assigned_initial_reviewer_username=payload.get('assigned_initial_reviewer_username', ''),
            assigned_final_approver_id=payload.get('assigned_final_approver_id', ''),
            assigned_final_approver_username=payload.get('assigned_final_approver_username', ''),
            command_template=data.get('command_template') or {},
            target_devices=data.get('target_devices') or [],
            commands=data.get('commands') or [],
            rollback_plan=payload.get('rollback_plan', ''),
            risk_level=payload.get('risk_level') or 'low',
            scheduled_start=payload.get('scheduled_start', ''),
            scheduled_end=payload.get('scheduled_end', ''),
        )


def update_order(order_id, data, user):
    payload = _payload(data, partial=True)
    if not payload:
        return get_order(order_id, user)
    with _connection() as conn:
        order = _engine().update_change_order(conn, order_id, payload)
    if not order:
        raise LookupError('变更工单不存在')
    return order


def delete_order(order_id, user):
    get_order(order_id, user)
    with _connection() as conn:
        return _engine().delete_change_order(conn, order_id)


def _transition_updates(order, status, data, user, request_user=None):
    """构造流转时要写入的字段，并在这里完成实施阶段的硬性校验。"""
    from netops.engine.services.change_order_service import control_sheet_result_reviewer

    actor_id = _user_id(user)
    actor_username = str(user.get('username') or '')
    updates = {'status': status}
    result_detail = dict(order.get('result_detail') or {})

    if status == 'initial_review':
        updates['emergency_review_status'] = ''
    if status == 'approved':
        snapshot.assert_window_approvable(order)
        updates.update({
            'approver_id': actor_id,
            'approver_username': actor_username,
            'final_approver_id': actor_id,
            'final_approver_username': actor_username,
        })
        result_detail.update({
            'approved_at': snapshot.utc_now_iso(),
            'approval_comment': _text(data.get('approval_comment'), 'approval_comment', 4000),
            'approval_snapshot_hash': snapshot.approval_snapshot_hash(order),
            'approval_snapshot_version': snapshot.APPROVAL_SNAPSHOT_VERSION,
        })
        updates['result_detail'] = result_detail
    if status == 'implementing':
        if control_sheet_result_reviewer(order.get('control_sheet')):
            raise ValueError('已指定复核人，请先提交实施复核')
        approved_hash = snapshot.assert_snapshot_matches(order)
        snapshot.assert_explicit_execution_profile(user, 'command')
        snapshot.assert_window_open(order)
        mfa_code = str(data.get('mfa_code') or '').strip()
        if not mfa_code:
            raise ValueError('配置变更实施前必须输入 MFA 动态验证码')
        from netops.core import mfa as mfa_service

        verification = mfa_service.verify(request_user, mfa_code)
        verified_at = snapshot.utc_now_iso()
        updates['actual_start'] = verified_at
        result_detail.update({
            'execution_token_id': f'exec-{uuid.uuid4().hex}',
            'execution_token_consumed_at': verified_at,
            'executing_snapshot_hash': approved_hash,
            'mfa_verified_at': verification.get('verified_until') or verified_at,
            'mfa_verified_by_id': actor_id,
            'mfa_verified_by': actor_username,
        })
        updates['result_detail'] = result_detail
    if status == 'rollback_in_progress':
        result_detail.update({
            'rollback_reason': _text(data.get('rollback_reason'), 'rollback_reason', 4000),
            'rollback_started_at': snapshot.utc_now_iso(),
        })
        updates['result_detail'] = result_detail
    if status in {'completed', 'rolled_back'}:
        snapshot.assert_verification_complete(order, rollback=status == 'rolled_back')
        updates['result_summary'] = _text(data.get('result_summary'), 'result_summary', 4000)
        updates['actual_end'] = snapshot.utc_now_iso()
    if status == 'failed':
        updates['result_summary'] = _text(data.get('result_summary'), 'result_summary', 4000)
    if status in {'failed', 'rollback_in_progress', 'rolled_back'}:
        events = result_detail.get('lifecycle_events')
        events = events if isinstance(events, list) else []
        events.append({
            'event_id': f'lifecycle-{uuid.uuid4().hex}',
            'status': status,
            'summary': str(
                data.get('result_summary') or data.get('rollback_reason') or ''
            ).strip(),
            'actor': {'id': actor_id, 'username': actor_username},
            'occurred_at': snapshot.utc_now_iso(),
        })
        result_detail['lifecycle_events'] = events
        updates['result_detail'] = result_detail
    if status == 'rejected' and str(order.get('status') or '') in {'initial_review', 'final_review'}:
        updates['rejected_reason'] = _text(data.get('rejected_reason'), 'rejected_reason', 4000)
        result_detail.update({
            'rejected_by': actor_username,
            'rejected_at': snapshot.utc_now_iso(),
            'rejected_stage': str(order.get('status') or ''),
        })
        updates['result_detail'] = result_detail
    return updates


def transition_order(order_id, data, user, request_user=None):
    data = data if isinstance(data, dict) else {}
    status = _text(data.get('status'), 'status', 32, required=True).lower()
    if status not in ALLOWED_STATUSES:
        raise ValueError(f'不支持的工单状态: {status}')
    order = get_order(order_id, user)
    current = str(order.get('status') or 'draft')
    if status == current:
        return order
    if current in RESULT_REVIEW_STATUSES or status in RESULT_REVIEW_STATUSES:
        raise ValueError('请通过实施复核操作提交结果')
    if status not in ALLOWED_TRANSITIONS.get(current, set()):
        raise ValueError(f'不允许的状态流转: {current} -> {status}')
    actor_id = _user_id(user)
    requester_id = str(order.get('requester_id') or '')
    is_admin = user.get('role') == 'Administrator'
    if requester_id and requester_id == actor_id and status in {'final_review', 'approved', 'rejected'}:
        raise ValueError('申请人不能审批自己的变更工单')
    if status == 'approved' and not is_admin:
        raise ValueError('只有管理员可以执行最终审批')
    if current in {'initial_review', 'final_review'} and status in {
        'final_review', 'approved', 'rejected', 'initial_review'
    } and not is_admin:
        raise ValueError('只有管理员可以处理审批阶段')
    if current == 'draft' and status == 'initial_review':
        if not order.get('assigned_initial_reviewer_id'):
            raise ValueError('提交初审前必须指定初审人')
    if status == 'final_review' and not (
        order.get('assigned_final_approver_id') or data.get('assigned_final_approver_id')
    ):
        raise ValueError('提交终审时必须指定终审人')
    if status == 'cancelled' and requester_id and requester_id != actor_id and not is_admin:
        raise ValueError('只有申请人或管理员可以取消工单')
    comment = _text(data.get('comment'), 'comment', 4000)

    updates = _transition_updates(order, status, data, user, request_user)
    with _connection() as conn:
        if status == 'implementing':
            implementer = snapshot.resolve_active_implementer(conn, order)
            if str(implementer.get('id') or '') != actor_id:
                raise PermissionError('只有工单指定的实施人可以开始实施')
            approver_id = str(order.get('final_approver_id') or order.get('approver_id') or '')
            if not approver_id or approver_id == actor_id:
                raise PermissionError('终审人不能实施，且工单必须保留独立终审身份')
        updated = _engine().update_change_order(conn, order_id, updates)
    if not updated:
        raise LookupError('变更工单不存在')
    if comment:
        from . import collaboration

        comment_type = 'rejection' if status == 'rejected' else (
            'approval' if status in {'final_review', 'approved'} else 'comment'
        )
        with collaboration._connection() as conn:
            collaboration.record_comment(
                conn, order_id, comment, user, comment_type,
            )
            conn.commit()
    _notify_transition({**order, **(updated or {})}, status, actor_id, comment)
    return updated


def assignment_options(user):
    """返回同租户可被指派为初审人/终审人/实施人的活跃账号。"""
    with _connection() as conn:
        rows = conn.execute(
            "SELECT id, username, role, role_profile, status, group_name, "
            "display_name FROM users "
            "WHERE LOWER(TRIM(COALESCE(status, ''))) = 'active' "
            "ORDER BY username",
        ).fetchall()
    return [
        {
            'id': str(row['id'] or ''),
            'username': str(row['username'] or ''),
            'role': str(row['role'] or ''),
            'role_profile': str(row['role_profile'] or ''),
            'status': str(row['status'] or ''),
            'group_name': str(row['group_name'] or ''),
            'display_name': str(row['display_name'] or ''),
        }
        for row in rows
    ]


def _user_row(conn, user_id):
    if not user_id:
        return None
    row = conn.execute(
        'SELECT id, username, role, role_profile, status, tenant_id '
        'FROM users WHERE id = ?',
        (user_id,),
    ).fetchone()
    return dict(row) if row else None


def _ensure_active(row, label):
    if not row or str(row.get('status') or '').lower() != 'active':
        raise ValueError(f'{label}账号不存在或已停用')
    return row


def assign_implementer(order_id, data, user):
    """指派 / 接手 / 转派工单实施人；审批后的变更会让原审批失效并退回初审。"""
    data = data if isinstance(data, dict) else {}
    action = _text(data.get('action'), 'action', 16, required=True).lower()
    if action not in {'assign', 'claim', 'transfer'}:
        raise ValueError('action 必须为 assign、claim 或 transfer')
    order = get_order(order_id, user)
    actor_id = _user_id(user)
    requester_id = str(order.get('requester_id') or '')
    is_requester = bool(requester_id and requester_id == actor_id)
    is_admin = user.get('role') == 'Administrator'
    status = str(order.get('status') or 'draft')
    if status in ASSIGNMENT_TERMINAL_STATUSES:
        raise ValueError('终态工单不能更改实施人')

    from netops.engine.services.change_order_service import (
        control_sheet_implementer,
        normalize_control_sheet_identity,
    )

    old_sheet = normalize_control_sheet_identity(order.get('control_sheet'))
    old_implementer = control_sheet_implementer(old_sheet)
    old_id = str(old_implementer.get('id') or '').strip()
    is_current_implementer = bool(old_id and old_id == actor_id)

    if action == 'claim':
        if old_id:
            raise ValueError('工单已指定实施人，请使用转派操作')
        if not (is_requester or is_admin):
            raise PermissionError('只有申请人或管理员可以接手该工单')
        implementer_id = actor_id
    else:
        implementer_id = _text(data.get('implementer_id'), 'implementer_id', 128, required=True)
        if action == 'assign' and not (is_requester or is_admin):
            raise PermissionError('只有申请人或管理员可以指派实施人')
        if action == 'transfer' and not (is_requester or is_current_implementer or is_admin):
            raise PermissionError('只有申请人、当前实施人或管理员可以转派')
    reason = _text(data.get('reason'), 'reason', 2000)
    if action == 'transfer' and not reason:
        raise ValueError('转派时必须填写原因')
    if old_id == implementer_id:
        raise ValueError('该账号已是工单实施人')

    detail = dict(order.get('result_detail') or {})
    if status == 'implementing' and str(detail.get('execution_started_at') or '').strip():
        raise ValueError('设备操作已经开始，不能在执行中转派')

    now = snapshot.utc_now_iso()
    with _connection() as conn:
        implementer = _ensure_active(_user_row(conn, implementer_id), '指定的实施人')
        approver_ids = {
            str(order.get('assigned_final_approver_id') or ''),
            str(order.get('final_approver_id') or ''),
            str(order.get('approver_id') or ''),
        }
        if implementer_id in approver_ids:
            raise ValueError('终审人不能被指派为该工单的实施人')
        snapshot.assert_explicit_execution_profile(implementer, 'command')
        updates = {}
        approval_invalidated = (
            status in {'approved', 'implementing', 'failed'}
            or bool(detail.get('approval_snapshot_hash'))
        )
        if approval_invalidated or status == 'final_review':
            snapshot.archive_authorization(
                detail,
                actor={'id': actor_id, 'username': str(user.get('username') or '')},
                reason=reason or f'{action}:{old_id}->{implementer_id}',
                at=now,
            )
            if any(
                str(order.get(key) or '').strip()
                for key in ('actual_start', 'actual_end', 'result_summary')
            ):
                cycles = detail.get('implementation_cycles')
                cycles = cycles if isinstance(cycles, list) else []
                cycles.append({
                    'status': status,
                    'actual_start': order.get('actual_start') or '',
                    'actual_end': order.get('actual_end') or '',
                    'result_summary': order.get('result_summary') or '',
                    'archived_at': now,
                })
                detail['implementation_cycles'] = cycles
            updates.update({
                'status': 'initial_review',
                'initial_reviewer_id': '',
                'initial_reviewer_username': '',
                'assigned_final_approver_id': '',
                'assigned_final_approver_username': '',
                'final_approver_id': '',
                'final_approver_username': '',
                'approver_id': '',
                'approver_username': '',
                'actual_start': '',
                'actual_end': '',
                'result_summary': '',
            })
        events = detail.get('assignment_events')
        events = events if isinstance(events, list) else []
        events.append({
            'action': action,
            'actor_id': actor_id,
            'actor_username': str(user.get('username') or ''),
            'from_implementer_id': old_id,
            'from_username': str(old_implementer.get('username') or ''),
            'to_implementer_id': implementer_id,
            'to_username': str(implementer.get('username') or ''),
            'implementer_id': implementer_id,
            'implementer_username': str(implementer.get('username') or ''),
            'reason': reason,
            'created_at': now,
        })
        detail['assignment_events'] = events
        new_sheet = dict(old_sheet)
        new_sheet['implementer'] = {
            'id': implementer_id,
            'username': str(implementer.get('username') or ''),
        }
        updates['control_sheet'] = new_sheet
        updates['result_detail'] = detail
        updated = _engine().update_change_order(conn, order_id, updates)
    if not updated:
        raise LookupError('变更工单不存在')
    return updated


def _configured_business_verifier(conn, order):
    from netops.engine.services.change_order_service import control_sheet_business_confirmer

    configured = control_sheet_business_confirmer(order.get('control_sheet'))
    user_id = str(configured.get('id') or '').strip()
    username = str(configured.get('username') or '').strip()
    row = None
    if user_id:
        row = _user_row(conn, user_id)
    elif username:
        found = conn.execute(
            'SELECT id, username, role, role_profile, status, tenant_id '
            'FROM users WHERE username = ?',
            (username,),
        ).fetchone()
        row = dict(found) if found else None
    else:
        row = _user_row(conn, str(order.get('requester_id') or '').strip())
    return _ensure_active(row, '业务确认人')


def record_verification(order_id, data, user):
    """记录技术验证或业务验证；技术验证人必须独立于实施人。"""
    data = data if isinstance(data, dict) else {}
    kind = _text(data.get('kind'), 'kind', 16, required=True).lower()
    if kind not in VERIFICATION_KINDS:
        raise ValueError('kind 必须为 technical 或 business')
    result = _text(data.get('result'), 'result', 16, required=True).lower()
    if result not in VERIFICATION_RESULTS:
        raise ValueError('result 必须为 passed 或 failed')
    summary = _text(data.get('summary'), 'summary', 4000, required=True)
    evidence = data.get('evidence')
    if evidence is not None and not isinstance(evidence, (dict, list, str)):
        raise ValueError('evidence 必须是对象、数组或文本')

    order = get_order(order_id, user)
    status = str(order.get('status') or '')
    if status not in VERIFICATION_STATUSES:
        raise ValueError('工单尚未实施或已处于终态，不能记录验证')
    detail = dict(order.get('result_detail') or {})
    if int(detail.get('approval_snapshot_version') or 0) != snapshot.APPROVAL_SNAPSHOT_VERSION:
        raise ValueError('工单缺少有效审批快照，不能记录验证')
    current_hash = snapshot.approval_snapshot_hash(order)
    if str(detail.get('approval_snapshot_hash') or '') != current_hash:
        raise ValueError('工单审批快照已变化，不能记录验证')

    from netops.engine.services.change_order_service import control_sheet_implementer

    implementer = control_sheet_implementer(order.get('control_sheet'))
    implementer_id = str(implementer.get('id') or '')
    actor_id = _user_id(user)
    with _connection() as conn:
        if kind == 'technical':
            if actor_id == implementer_id:
                raise PermissionError('技术验证人必须独立于实施人')
        else:
            verifier = _configured_business_verifier(conn, order)
            if actor_id != str(verifier.get('id') or ''):
                raise PermissionError('只有申请人或工单指定的业务确认人可以提交业务验证')

        records = detail.get('verification_records')
        records = records if isinstance(records, list) else []
        records.append({
            'kind': kind,
            'result': result,
            'actor_id': actor_id,
            'actor_username': str(user.get('username') or ''),
            'summary': summary,
            'evidence': evidence,
            'created_at': snapshot.utc_now_iso(),
            'approval_snapshot_hash': current_hash,
        })
        detail['verification_records'] = records
        updated = _engine().update_change_order(conn, order_id, {'result_detail': detail})
    if not updated:
        raise LookupError('变更工单不存在')
    return updated


def record_emergency_review(order_id, data, user):
    """紧急变更的事后复核：只有指定复核人可以登记结论。"""
    data = data if isinstance(data, dict) else {}
    outcome = _text(data.get('outcome'), 'outcome', 32, required=True).lower()
    if outcome not in EMERGENCY_OUTCOMES:
        raise ValueError('事后复核结论无效')
    note = _text(data.get('note'), 'note', 4000, required=True)
    order = get_order(order_id, user)
    if str(order.get('order_type') or '') != 'emergency':
        raise ValueError('该工单不是紧急变更')
    if str(order.get('emergency_review_status') or '') != 'pending':
        raise ValueError('该紧急变更已完成事后复核')
    if str(order.get('status') or '') not in {'completed', 'rolled_back'} or not order.get('actual_end'):
        raise ValueError('实施结果完成或已回退后，才能进行事后复核')
    actor_id = _user_id(user)
    reviewer_id = str(order.get('emergency_review_owner_id') or '')
    if not reviewer_id or actor_id != reviewer_id:
        raise PermissionError('只有指定的事后复核人可以登记复核结论')
    if actor_id == str(order.get('requester_id') or ''):
        raise PermissionError('申请人不能复核自己的紧急变更')

    detail = dict(order.get('result_detail') or {})
    detail['emergency_post_review'] = {
        'outcome': outcome,
        'note': note,
        'reviewer_id': actor_id,
        'reviewer_username': str(user.get('username') or ''),
        'reviewed_at': snapshot.utc_now_iso(),
    }
    with _connection() as conn:
        updated = _engine().update_change_order(conn, order_id, {
            'emergency_review_status': outcome,
            'emergency_reviewed_by_id': actor_id,
            'emergency_reviewed_by': str(user.get('username') or ''),
            'emergency_reviewed_at': snapshot.utc_now_iso(),
            'emergency_review_note': note,
            'result_detail': detail,
        })
    if not updated:
        raise LookupError('变更工单不存在')
    return updated


def get_timeline(order_id, user):
    """按审计事件时间顺序返回工单时间线。"""
    get_order(order_id, user)
    with _connection() as conn:
        rows = conn.execute(
            "SELECT id, event_type, summary, actor_username, created_at "
            "FROM audit_events WHERE category = 'change_order' AND target_id = ? "
            "ORDER BY created_at ASC, id ASC LIMIT ?",
            (order_id, TIMELINE_LIMIT),
        ).fetchall()
    return [
        {
            'id': str(row['id'] or ''),
            'event_type': str(row['event_type'] or ''),
            'summary': str(row['summary'] or ''),
            'actor_username': str(row['actor_username'] or ''),
            'created_at': str(row['created_at'] or ''),
        }
        for row in rows
    ]


def validate_ticket(order_number, user):
    """校验工单号是否可用于自动化执行：状态与时间窗。"""
    reference = _text(order_number, 'order_number', 128, required=True)
    with _connection() as conn:
        row = conn.execute(
            'SELECT id, order_number, title, status, scheduled_start, scheduled_end '
            'FROM change_orders WHERE order_number = ?',
            (reference,),
        ).fetchone()
    if not row:
        return {
            'found': False, 'valid': False, 'reason': 'not_found',
            'message': '未找到该变更工单',
        }
    order = dict(row)
    status = str(order.get('status') or '')
    result = {
        'found': True,
        'valid': False,
        'reason': 'ok',
        'status': status,
        'title': str(order.get('title') or ''),
        'order_number': str(order.get('order_number') or ''),
        'scheduled_start': str(order.get('scheduled_start') or ''),
        'scheduled_end': str(order.get('scheduled_end') or ''),
        'message': '',
    }
    if status not in {'approved', 'implementing'}:
        result['reason'] = 'invalid_status'
        result['message'] = f'工单状态为 {status}，必须已审批通过或处于实施中才能执行'
        return result
    start = snapshot._parse_window_time(order.get('scheduled_start'))
    end = snapshot._parse_window_time(order.get('scheduled_end'))
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    if order.get('scheduled_start') and start is None:
        result['reason'] = 'invalid_schedule'
        result['message'] = '计划开始时间格式无效'
        return result
    if order.get('scheduled_end') and end is None:
        result['reason'] = 'invalid_schedule'
        result['message'] = '计划结束时间格式无效'
        return result
    if start and now < start:
        result['reason'] = 'not_started'
        result['message'] = '变更窗口尚未开始'
        return result
    if end and now > end:
        result['reason'] = 'expired'
        result['message'] = '变更窗口已超时'
        return result
    result['valid'] = True
    result['message'] = '工单有效，可以执行'
    return result


def toggle_bookmark(order_id, user):
    get_order(order_id, user)
    with _connection() as conn:
        return _engine().toggle_bookmark(conn, _user_id(user), order_id)


def list_bookmarks(user):
    with _connection() as conn:
        return _engine().get_user_bookmarks(conn, _user_id(user))


def list_templates(user):
    with _connection() as conn:
        return _engine().list_templates(conn, creator_id=_user_id(user))


def create_template(data, user):
    data = data if isinstance(data, dict) else {}
    name = _text(data.get('name'), 'name', 256, required=True)
    order = data.get('order') if isinstance(data.get('order'), dict) else {}
    with _connection() as conn:
        return _engine().save_order_as_template(
            conn,
            name=name,
            description=_text(data.get('description'), 'description', 4000),
            order=order,
            creator_id=_user_id(user),
            creator_username=str(user.get('username') or ''),
        )


def delete_template(template_id, user):
    with _connection() as conn:
        return _engine().delete_template(conn, template_id)