"""网络变更工单。

首期覆盖列表、汇总、创建、详情、更新、删除、过渡与模板/收藏。
审批职责分离沿用引擎语义：申请人不能审批自己的工单，最终审批只授予管理员。
"""
from __future__ import annotations

import logging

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
}
RESULT_REVIEW_STATUSES = {'implementation_review', 'implementation_result_review'}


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


def transition_order(order_id, data, user):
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
    if status == 'cancelled' and requester_id and requester_id != actor_id and not is_admin:
        raise ValueError('只有申请人或管理员可以取消工单')
    comment = _text(data.get('comment'), 'comment', 4000)
    with _connection() as conn:
        updated = _engine().update_change_order(conn, order_id, {'status': status})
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