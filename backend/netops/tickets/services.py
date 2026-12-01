"""Wave 6 工单、服务申请与 SLA 的服务封装。

引擎的 ``incident_ticket_service`` 与 ``service_request_service`` 都接收
``conn`` 并由调用方提交事务；本模块统一用 ``engine_connection`` 打开连接，
写操作显式 commit，异常回滚。引擎模块在导入期读取 ``DATABASE_URL``，
因此全部延迟到函数内部导入。
"""
from __future__ import annotations

import csv
import io
import logging
import uuid
from datetime import date, datetime, timedelta, timezone

from netops.core.db import engine_connection

logger = logging.getLogger('netops.tickets')

INCIDENT_ACTIONS = {
    'assign', 'claim', 'start', 'request_confirmation',
    'confirm_close', 'cancel', 'merge',
}
SERVICE_REQUEST_ACTIONS = {
    'approve', 'reject', 'assign', 'claim', 'acknowledge', 'start',
    'wait_external', 'resume', 'deliver', 'confirm_complete', 'return',
    'cancel', 'link_change_order',
}
MAX_BATCH_TICKETS = 100
BATCH_INCIDENT_ACTIONS = INCIDENT_ACTIONS - {'merge'}
BATCH_SERVICE_REQUEST_ACTIONS = SERVICE_REQUEST_ACTIONS - {'link_change_order'}
MAX_TICKET_EXPORT_ROWS = 50000
TICKET_EXPORT_PAGE_SIZE = 200
SLA_SOURCE_TYPES = ('incident', 'service_request')
SLA_PRIORITIES = ('P1', 'P2', 'P3', 'P4')
WEEKDAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
DEFAULT_SCHEDULE = {
    'monday': [{'start': '09:00', 'end': '18:00'}],
    'tuesday': [{'start': '09:00', 'end': '18:00'}],
    'wednesday': [{'start': '09:00', 'end': '18:00'}],
    'thursday': [{'start': '09:00', 'end': '18:00'}],
    'friday': [{'start': '09:00', 'end': '18:00'}],
    'saturday': [],
    'sunday': [],
}
GROUP_FIELDS = ('name', 'description')
CATALOG_CREATE_FIELDS = ('key', 'name', 'description')
CATALOG_VERSION_FIELDS = (
    'request_schema', 'requires_approval', 'assignment_group_id',
    'approval_group_id', 'fulfillment_instructions', 'acceptance_criteria',
    'sla_policy_version_id',
)
CALENDAR_FIELDS = ('id', 'name', 'timezone', 'schedule', 'holidays')
SLA_POLICY_FIELDS = (
    'id', 'name', 'source_type', 'priority', 'response_target_minutes',
    'restore_target_minutes', 'fulfillment_target_minutes',
    'warning_before_minutes', 'calendar_version_id',
)


def _int_value(value, default, *, minimum=1, maximum=None):
    try:
        result = int(value)
    except (TypeError, ValueError):
        return default
    result = max(minimum, result)
    if maximum is not None:
        result = min(result, maximum)
    return result


def _optional_int(value):
    if value in (None, ''):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError('服务时限必须是整数分钟')


def _payload_fields(data, allowed):
    return {key: data[key] for key in allowed if key in data}


def _as_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on', 'enabled'}


def _tenant(user):
    from netops.engine.core.tenant_policy import tenant_id_for_write

    return tenant_id_for_write(user=user)


def _service():
    from netops.engine.services import service_request_service

    return service_request_service


def _incidents():
    from netops.engine.services import incident_ticket_service

    return incident_ticket_service


def _paged(payload, default_page=1, default_page_size=10):
    total = int(payload.get('total') or 0)
    page = int(payload.get('page') or default_page)
    page_size = int(payload.get('page_size') or default_page_size)
    return {
        **payload,
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + max(page_size, 1) - 1) // max(page_size, 1)),
    }


# ──────────────────────────────────────────────
# 统一工单与摘要
# ──────────────────────────────────────────────

def list_unified_tickets(user, *, page=1, page_size=10, source_type='all', status='', search='', my_todo=False):
    source_type = str(source_type or 'all').strip() or 'all'
    if source_type not in {'all', 'incident', 'service_request'}:
        raise ValueError('工单类型无效')
    with engine_connection() as conn:
        payload = _service().list_unified_tickets(
            conn, user,
            page=_int_value(page, 1, minimum=1),
            page_size=_int_value(page_size, 10, minimum=1, maximum=200),
            source_type=source_type,
            status=str(status or '').strip(),
            search=str(search or '').strip(),
            my_todo=_as_bool(my_todo),
        )
    return _paged(payload)


def get_ticket_summary(user, *, from_date='', to_date=''):
    start = _date_value(from_date, date.today() - timedelta(days=30))
    end = _date_value(to_date, date.today())
    if start > end:
        raise ValueError('开始日期不能晚于结束日期')
    with engine_connection() as conn:
        return _service().get_ticket_summary(conn, user, from_date=start, to_date=end)


def _date_value(value, default):
    if value in (None, ''):
        return default
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ValueError('日期须使用 YYYY-MM-DD 格式')


# ──────────────────────────────────────────────
# 故障工单
# ──────────────────────────────────────────────

def list_incident_tickets(user, *, page=1, page_size=10, status='', search='', my_todo=False):
    with engine_connection() as conn:
        payload = _incidents().list_tickets(
            conn, user,
            page=_int_value(page, 1, minimum=1),
            page_size=_int_value(page_size, 10, minimum=1, maximum=200),
            status=str(status or '').strip(),
            search=str(search or '').strip(),
            my_todo=_as_bool(my_todo),
        )
    return _paged(payload)


def get_incident_ticket(ticket_id, user):
    with engine_connection() as conn:
        return _incidents().get_ticket_detail(conn, ticket_id, user)


def create_ticket_from_incident(incident_id, user):
    with engine_connection() as conn:
        try:
            ticket, created = _incidents().create_ticket_from_incident(conn, incident_id, user)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return {'ticket': ticket, 'created': bool(created)}


def _incident_action(conn, ticket_id, user, payload, action):
    return _incidents().perform_ticket_action(
        conn, ticket_id, user,
        action=action,
        assignment_group_id=str(payload.get('assignment_group_id') or ''),
        assignee_id=str(payload.get('assignee_id') or ''),
        target_ticket_id=str(payload.get('target_ticket_id') or ''),
        reason=str(payload.get('reason') or ''),
        summary=str(payload.get('summary') or ''),
        evidence=payload.get('evidence'),
    )


def perform_incident_action(ticket_id, user, data, conn=None):
    action = str((data or {}).get('action') or '').strip().lower()
    if action not in INCIDENT_ACTIONS:
        raise ValueError('不支持的故障工单操作')
    payload = data or {}
    if conn is not None:
        return _incident_action(conn, ticket_id, user, payload, action)
    with engine_connection() as owned:
        try:
            result = _incident_action(owned, ticket_id, user, payload, action)
            owned.commit()
        except Exception:
            owned.rollback()
            raise
    return result


def _batch_ids(values):
    if not isinstance(values, list) or not values:
        raise ValueError('ids 必须是非空数组')
    result = []
    for value in values:
        text = str(value or '').strip()
        if text and text not in result:
            result.append(text)
    if not result:
        raise ValueError('ids 必须是非空数组')
    if len(result) > MAX_BATCH_TICKETS:
        raise ValueError(f'单次最多处理 {MAX_BATCH_TICKETS} 张工单')
    return result


def _batch_in_transaction(values, action, payload, user, performer, number_key):
    """同一连接内执行全部条目；任一条失败则整批回滚。"""
    items = []
    current = None
    with engine_connection() as conn:
        try:
            for item_id in values:
                current = item_id
                result = performer(item_id, user, {**payload, 'action': action}, conn=conn)
                items.append({
                    'id': item_id,
                    'ok': True,
                    number_key: str(result.get(number_key) or ''),
                    'status': str(result.get('status') or ''),
                })
            conn.commit()
        except Exception as exc:  # noqa: BLE001 - 整批回滚并逐条说明
            conn.rollback()
            message = str(exc) or '操作失败'
            for item in items:
                item['ok'] = False
                item['rolled_back'] = True
                item['message'] = '因后续条目失败，已随整批回滚'
            items.append({'id': current, 'ok': False, 'message': message})
            return {
                'items': items,
                'action': action,
                'rolled_back': True,
                'succeeded': 0,
                'failed': len(items),
            }
    return {
        'items': items,
        'action': action,
        'rolled_back': False,
        'succeeded': len(items),
        'failed': 0,
    }


def batch_incident_actions(ids, user, data):
    """对多张故障工单逐条执行同一动作，失败项不影响其余工单。"""
    values = _batch_ids(ids)
    payload = dict(data or {})
    action = str(payload.get('action') or '').strip().lower()
    if action == 'merge':
        raise ValueError('批量操作不支持合并工单')
    if action not in BATCH_INCIDENT_ACTIONS:
        raise ValueError('不支持的故障工单操作')
    if _as_bool(payload.get('rollback_on_failure')):
        return _batch_in_transaction(
            values, action, payload, user, perform_incident_action, 'ticket_number',
        )
    items = []
    for ticket_id in values:
        try:
            ticket = perform_incident_action(ticket_id, user, {**payload, 'action': action})
            items.append({
                'id': ticket_id,
                'ok': True,
                'ticket_number': str(ticket.get('ticket_number') or ''),
                'status': str(ticket.get('status') or ''),
            })
        except Exception as exc:  # noqa: BLE001 - 逐条失败不影响其余工单
            items.append({'id': ticket_id, 'ok': False, 'message': str(exc) or '操作失败'})
    return {
        'items': items,
        'action': action,
        'rolled_back': False,
        'succeeded': sum(1 for item in items if item['ok']),
        'failed': sum(1 for item in items if not item['ok']),
    }


TICKET_EXPORT_COLUMNS = (
    ('ticket_number', '工单号'),
    ('title', '标题'),
    ('status', '状态'),
    ('severity', '严重级别'),
    ('priority_label', '优先级'),
    ('assigned_group_name', '责任组'),
    ('assignee_username', '处理人'),
    ('created_by_username', '提单人'),
    ('source_incident_id', '来源事件'),
    ('created_at', '创建时间'),
    ('updated_at', '更新时间'),
)


def _csv_cell(value):
    text = '' if value is None else str(value)
    if text.startswith(('=', '+', '-', '@')):
        return f"'{text}"
    return text


def ticket_export_csv_header():
    buffer = io.StringIO()
    csv.writer(buffer).writerow([label for _key, label in TICKET_EXPORT_COLUMNS])
    return buffer.getvalue()


def ticket_export_csv_row(row):
    buffer = io.StringIO()
    csv.writer(buffer).writerow([
        _csv_cell(row.get(key)) for key, _label in TICKET_EXPORT_COLUMNS
    ])
    return buffer.getvalue()


def ticket_export_plan(params, user, *, limit=MAX_TICKET_EXPORT_ROWS):
    """返回 (逐行迭代器, 总数, 是否截断)，按页读取故障工单。"""
    params = params if isinstance(params, dict) else {}
    base = {
        'status': str(params.get('status') or ''),
        'search': str(params.get('search') or params.get('q') or ''),
        'my_todo': str(params.get('my_todo') or '').strip().lower() in {'1', 'true', 'yes', 'on'},
    }
    first = list_incident_tickets(
        user, page=1, page_size=TICKET_EXPORT_PAGE_SIZE, **base,
    )
    first_items = list(first.get('items') or [])
    total = int(first.get('total') or 0)
    capped = max(0, min(total, int(limit or 0)))

    def rows():
        yielded = 0
        page_items, page = first_items, 1
        while page_items and yielded < capped:
            for item in page_items:
                if yielded >= capped:
                    return
                yielded += 1
                yield item
            if yielded >= total or yielded >= capped:
                return
            page += 1
            payload = list_incident_tickets(
                user, page=page, page_size=TICKET_EXPORT_PAGE_SIZE, **base,
            )
            page_items = list(payload.get('items') or [])

    return rows(), total, total > capped


# ──────────────────────────────────────────────
# 责任组
# ──────────────────────────────────────────────

def list_assignment_groups(user):
    with engine_connection() as conn:
        return {'items': _incidents().list_assignment_groups(conn, user)}


def get_assignment_group(group_id, user):
    with engine_connection() as conn:
        return _incidents().get_assignment_group(conn, group_id, user)


def create_assignment_group(user, data):
    payload = _payload_fields(data or {}, GROUP_FIELDS)
    name = str(payload.get('name') or '').strip()
    if not name:
        raise ValueError('责任组名称不能为空')
    with engine_connection() as conn:
        try:
            result = _incidents().create_assignment_group(
                conn, user, name, str(payload.get('description') or '')
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result


def update_assignment_group(group_id, user, data):
    payload = _payload_fields(data or {}, GROUP_FIELDS)
    if not payload:
        raise ValueError('没有可更新的字段')
    with engine_connection() as conn:
        try:
            result = _incidents().update_assignment_group(
                conn, group_id, user,
                name=payload.get('name'),
                description=payload.get('description'),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result


def delete_assignment_group(group_id, user):
    with engine_connection() as conn:
        try:
            _incidents().delete_assignment_group(conn, group_id, user)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return {'id': group_id, 'deleted': True}


def list_assignment_group_members(group_id, user):
    with engine_connection() as conn:
        items = _incidents().list_assignment_group_members(conn, group_id, user)
    return {'items': items, 'total': len(items)}


def resolve_netops_user_id(user_id):
    """把 Django 用户主键、用户名或 sx- 前缀 ID 解析为 nexora 用户 ID。"""
    raw = str(user_id or '').strip()
    if not raw:
        raise ValueError('请选择成员')
    from django.contrib.auth import get_user_model

    model = get_user_model()
    django_user = None
    if raw.isdigit():
        django_user = model.objects.filter(pk=int(raw)).first()
    if django_user is None:
        username = raw[3:] if raw.startswith('sx-') else raw
        django_user = model.objects.filter(username=username).first()
    if django_user is not None:
        from netops.core.users import sync_netops_user

        return sync_netops_user(django_user)
    return raw


def list_ticket_users(keyword='', limit=50):
    """从 Django 用户表列出可加入责任组的成员。"""
    from django.contrib.auth import get_user_model
    from django.db.models import Q

    from netops.core.users import netops_user_id

    model = get_user_model()
    queryset = model.objects.filter(is_active=True)
    keyword = str(keyword or '').strip()
    if keyword:
        queryset = queryset.filter(
            Q(username__icontains=keyword)
            | Q(first_name__icontains=keyword)
            | Q(last_name__icontains=keyword)
            | Q(email__icontains=keyword)
        )
    items = []
    for user in queryset.order_by('username')[: max(1, min(int(limit or 50), 100))]:
        display_name = (user.get_full_name() or '').strip() or user.username
        items.append({
            'id': str(user.pk),
            'user_id': netops_user_id(user.get_username()),
            'username': user.get_username(),
            'display_name': display_name,
            'email': user.email or '',
        })
    return {'items': items, 'total': len(items)}


def add_assignment_group_member(group_id, user, user_id):
    user_id = resolve_netops_user_id(user_id)
    with engine_connection() as conn:
        try:
            result = _incidents().add_assignment_group_member(conn, group_id, user, user_id)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result


def remove_assignment_group_member(group_id, user, user_id):
    with engine_connection() as conn:
        try:
            _incidents().remove_assignment_group_member(conn, group_id, user, user_id)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return {'group_id': group_id, 'user_id': user_id, 'removed': True}


# ──────────────────────────────────────────────
# 服务目录
# ──────────────────────────────────────────────

def list_service_catalog(user, *, include_inactive=False):
    with engine_connection() as conn:
        if include_inactive:
            # 引擎只允许 Administrator 查看停用项；管理页由 Django 权限控制，
            # 这里逐项读取以保留停用目录的版本信息。
            rows = conn.execute(
                '''SELECT id FROM service_catalog_items
                    WHERE tenant_id = ? ORDER BY name, item_key''',
                (_tenant(user),),
            ).fetchall()
            items = [
                _service().get_service_catalog_item(
                    conn, str(row['id']), user, include_inactive=True,
                )
                for row in rows
            ]
            return {'items': items, 'total': len(items)}
        items = _service().list_service_catalog(
            conn, user, include_inactive=False
        )
    return {'items': items, 'total': len(items)}


def set_catalog_item_active(item_id, user, active):
    with engine_connection() as conn:
        row = conn.execute(
            '''SELECT id FROM service_catalog_items
                WHERE id = ? AND tenant_id = ?''',
            (item_id, _tenant(user)),
        ).fetchone()
        if not row:
            raise LookupError('服务目录项不存在')
        conn.execute(
            'UPDATE service_catalog_items SET active = ?, updated_at = now() WHERE id = ?',
            (bool(active), item_id),
        )
        conn.commit()
        return _service().get_service_catalog_item(
            conn, item_id, user, include_inactive=True,
        )


def delete_catalog_item(item_id, user):
    with engine_connection() as conn:
        row = conn.execute(
            '''SELECT id FROM service_catalog_items
                WHERE id = ? AND tenant_id = ?''',
            (item_id, _tenant(user)),
        ).fetchone()
        if not row:
            raise LookupError('服务目录项不存在')
        versions = conn.execute(
            'SELECT COUNT(*) AS total FROM service_catalog_versions WHERE catalog_item_id = ?',
            (item_id,),
        ).fetchone()['total']
        if versions:
            raise ValueError('已发布过版本的服务目录不能删除，请改为停用')
        requests = conn.execute(
            'SELECT COUNT(*) AS total FROM service_requests WHERE catalog_item_id = ?',
            (item_id,),
        ).fetchone()['total']
        if requests:
            raise ValueError('已有历史服务申请，不能删除；请改为停用')
        conn.execute('DELETE FROM service_catalog_items WHERE id = ?', (item_id,))
        conn.commit()
    return {'id': item_id, 'deleted': True}


def get_catalog_item(item_id, user, *, include_inactive=True):
    with engine_connection() as conn:
        return _service().get_service_catalog_item(
            conn, item_id, user, include_inactive=bool(include_inactive)
        )


def create_catalog_item(user, data):
    payload = _payload_fields(data or {}, CATALOG_CREATE_FIELDS)
    with engine_connection() as conn:
        try:
            result = _service().create_catalog_item(
                conn, user,
                key=str(payload.get('key') or ''),
                name=str(payload.get('name') or ''),
                description=str(payload.get('description') or ''),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result


def publish_catalog_version(item_id, user, data):
    payload = _payload_fields(data or {}, CATALOG_VERSION_FIELDS)
    request_schema = payload.get('request_schema') or {'fields': []}
    if not isinstance(request_schema, dict):
        raise ValueError('申请字段须使用 {fields: [...]} 格式')
    requires_approval = _as_bool(payload.get('requires_approval'))
    if requires_approval and not str(payload.get('approval_group_id') or '').strip():
        raise ValueError('启用审批时必须指定审批责任组')
    with engine_connection() as conn:
        try:
            result = _service().publish_catalog_version(
                conn, item_id, user,
                request_schema=request_schema,
                requires_approval=requires_approval,
                assignment_group_id=str(payload.get('assignment_group_id') or '').strip() or None,
                approval_group_id=str(payload.get('approval_group_id') or '').strip() or None,
                fulfillment_instructions=str(payload.get('fulfillment_instructions') or ''),
                acceptance_criteria=str(payload.get('acceptance_criteria') or ''),
                sla_policy_version_id=str(payload.get('sla_policy_version_id') or '').strip() or None,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result


# ──────────────────────────────────────────────
# 服务申请
# ──────────────────────────────────────────────

def list_service_requests(user, *, page=1, page_size=10, status='', search='', my_todo=False):
    with engine_connection() as conn:
        payload = _service().list_service_requests(
            conn, user,
            page=_int_value(page, 1, minimum=1),
            page_size=_int_value(page_size, 10, minimum=1, maximum=200),
            status=str(status or '').strip(),
            search=str(search or '').strip(),
            my_todo=_as_bool(my_todo),
        )
    return _paged(payload)


def get_service_request(request_id, user):
    with engine_connection() as conn:
        return _service().get_service_request_detail(conn, request_id, user)


def create_service_request(user, data):
    payload = data or {}
    catalog_item_id = str(payload.get('catalog_item_id') or '').strip()
    title = str(payload.get('title') or '').strip()
    details = payload.get('details')
    if not catalog_item_id:
        raise ValueError('请选择服务目录项')
    if not title:
        raise ValueError('申请标题不能为空')
    if details is None:
        details = {}
    if not isinstance(details, dict):
        raise ValueError('申请内容必须是对象')
    with engine_connection() as conn:
        try:
            result = _service().create_service_request(
                conn, user,
                catalog_item_id=catalog_item_id,
                version=_int_value(payload.get('version'), 0, minimum=0),
                title=title,
                details=details,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result


def _service_request_action(conn, request_id, user, payload, action):
    return _service().perform_service_request_action(
        conn, request_id, user,
        action=action,
        assignment_group_id=str(payload.get('assignment_group_id') or '').strip() or None,
        assignee_id=str(payload.get('assignee_id') or '').strip() or None,
        reason=str(payload.get('reason') or ''),
        summary=str(payload.get('summary') or ''),
        evidence=payload.get('evidence'),
        change_order_number=str(payload.get('change_order_number') or '').strip() or None,
    )


def perform_service_request_action(request_id, user, data, conn=None):
    payload = data or {}
    action = str(payload.get('action') or '').strip().lower()
    if action not in SERVICE_REQUEST_ACTIONS:
        raise ValueError('不支持的服务申请操作')
    if conn is not None:
        return _service_request_action(conn, request_id, user, payload, action)
    with engine_connection() as owned:
        try:
            result = _service_request_action(owned, request_id, user, payload, action)
            owned.commit()
        except Exception:
            owned.rollback()
            raise
    return result


def batch_service_request_actions(ids, user, data):
    """对多个服务申请逐条执行同一动作，失败项不影响其余申请。"""
    values = _batch_ids(ids)
    payload = dict(data or {})
    action = str(payload.get('action') or '').strip().lower()
    if action not in BATCH_SERVICE_REQUEST_ACTIONS:
        raise ValueError('不支持的服务申请操作')
    if _as_bool(payload.get('rollback_on_failure')):
        return _batch_in_transaction(
            values, action, payload, user, perform_service_request_action,
            'request_number',
        )
    items = []
    for request_id in values:
        try:
            request = perform_service_request_action(
                request_id, user, {**payload, 'action': action},
            )
            items.append({
                'id': request_id,
                'ok': True,
                'request_number': str(request.get('request_number') or ''),
                'status': str(request.get('status') or ''),
            })
        except Exception as exc:  # noqa: BLE001 - 逐条失败不影响其余申请
            items.append({'id': request_id, 'ok': False, 'message': str(exc) or '操作失败'})
    return {
        'items': items,
        'action': action,
        'rolled_back': False,
        'succeeded': sum(1 for item in items if item['ok']),
        'failed': sum(1 for item in items if not item['ok']),
    }


SERVICE_REQUEST_EXPORT_COLUMNS = (
    ('request_number', '申请编号'),
    ('title', '标题'),
    ('status', '状态'),
    ('priority', '优先级'),
    ('requester_username', '申请人'),
    ('assignment_group_name', '责任组'),
    ('assignee_username', '处理人'),
    ('next_step', '下一步'),
    ('created_at', '创建时间'),
    ('updated_at', '更新时间'),
)


def service_request_export_csv_header():
    buffer = io.StringIO()
    csv.writer(buffer).writerow([label for _key, label in SERVICE_REQUEST_EXPORT_COLUMNS])
    return buffer.getvalue()


def service_request_export_csv_row(row):
    buffer = io.StringIO()
    csv.writer(buffer).writerow([
        _csv_cell(row.get(key)) for key, _label in SERVICE_REQUEST_EXPORT_COLUMNS
    ])
    return buffer.getvalue()


def service_request_export_plan(params, user, *, limit=MAX_TICKET_EXPORT_ROWS):
    """返回 (逐行迭代器, 总数, 是否截断)，按页读取服务申请。"""
    params = params if isinstance(params, dict) else {}
    base = {
        'status': str(params.get('status') or ''),
        'search': str(params.get('search') or params.get('q') or ''),
        'my_todo': str(params.get('my_todo') or '').strip().lower() in {'1', 'true', 'yes', 'on'},
    }
    first = list_service_requests(
        user, page=1, page_size=TICKET_EXPORT_PAGE_SIZE, **base,
    )
    first_items = list(first.get('items') or [])
    total = int(first.get('total') or 0)
    capped = max(0, min(total, int(limit or 0)))

    def rows():
        yielded = 0
        page_items, page = first_items, 1
        while page_items and yielded < capped:
            for item in page_items:
                if yielded >= capped:
                    return
                yielded += 1
                yield item
            if yielded >= total or yielded >= capped:
                return
            page += 1
            payload = list_service_requests(
                user, page=page, page_size=TICKET_EXPORT_PAGE_SIZE, **base,
            )
            page_items = list(payload.get('items') or [])

    return rows(), total, total > capped


def link_change_order(request_id, user, change_order_number):
    change_order_number = str(change_order_number or '').strip()
    if not change_order_number:
        raise ValueError('请填写变更单编号')
    with engine_connection() as conn:
        try:
            result = _service().link_change_order_to_service_request(
                conn, request_id, user, change_order_number=change_order_number
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result


# ──────────────────────────────────────────────
# 工作日历与 SLA 策略
# ──────────────────────────────────────────────

def list_work_calendars(user):
    with engine_connection() as conn:
        items = _service().list_work_calendars(conn, user)
    return {'items': items, 'total': len(items), 'default_schedule': DEFAULT_SCHEDULE}


def create_or_version_work_calendar(user, data):
    payload = _payload_fields(data or {}, CALENDAR_FIELDS)
    name = str(payload.get('name') or '').strip()
    if not name:
        raise ValueError('工作日历名称不能为空')
    schedule = payload.get('schedule')
    if schedule is None:
        schedule = DEFAULT_SCHEDULE
    if not isinstance(schedule, dict):
        raise ValueError('工作时间须按 monday 至 sunday 设置')
    holidays = payload.get('holidays') or []
    if not isinstance(holidays, list):
        raise ValueError('节假日必须是日期列表')
    with engine_connection() as conn:
        try:
            result = _service().create_or_version_work_calendar(
                conn, user,
                calendar_id=str(payload.get('id') or '').strip() or None,
                name=name,
                timezone_name=str(payload.get('timezone') or 'Asia/Shanghai').strip(),
                schedule=schedule,
                holidays=holidays,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result


def list_sla_policies(user):
    with engine_connection() as conn:
        items = _service().list_sla_policies(conn, user)
    return {'items': items, 'total': len(items)}


SLA_CLOCK_STATUSES = ('running', 'paused', 'met', 'breached', 'stopped')


def _iso_value(value):
    if value is None:
        return ''
    if hasattr(value, 'isoformat'):
        return value.isoformat()
    return str(value)


def _automatic_notifications_enabled():
    try:
        from netops.engine.services.notification_service import (
            automatic_notifications_enabled,
        )

        return bool(automatic_notifications_enabled())
    except Exception:  # noqa: BLE001 - 配置读取失败时不阻断页面
        return True


def get_sla_notification_settings():
    with engine_connection() as conn:
        row = conn.execute(
            "SELECT enabled, updated_by, updated_at "
            "FROM netops_sla_notification_settings WHERE id = 'default'"
        ).fetchone()
    enabled = bool(row['enabled']) if row else True
    automatic = _automatic_notifications_enabled()
    return {
        'enabled': enabled,
        'automatic_enabled': automatic,
        'delivery_enabled': enabled and automatic,
        'blocked_reason': (
            '' if enabled and automatic
            else ('全局自动通知已关闭（NEXORA_AUTOMATIC_NOTIFICATIONS_ENABLED）' if enabled else '')
        ),
        'updated_by': str(row['updated_by'] or '') if row else '',
        'updated_at': _iso_value(row['updated_at']) if row else '',
    }


def update_sla_notification_settings(user, data):
    enabled = _as_bool((data or {}).get('enabled'), True)
    username = str(user.get('username') or '')
    with engine_connection() as conn:
        conn.execute(
            '''INSERT INTO netops_sla_notification_settings
                   (id, enabled, updated_by, updated_at)
               VALUES ('default', ?, ?, now())
               ON CONFLICT (id) DO UPDATE
                   SET enabled = EXCLUDED.enabled,
                       updated_by = EXCLUDED.updated_by,
                       updated_at = now()''',
            (enabled, username),
        )
        conn.commit()
    return get_sla_notification_settings()


SLA_BREACH_SELECT = """
            SELECT clock.id, clock.source_type, clock.kind, clock.status,
                   clock.started_at, clock.deadline_at, clock.completed_at,
                   clock.warning_sent_at, clock.updated_at,
                   policy.policy_id, policy.priority, policy.version AS policy_version,
                   COALESCE(incident.ticket_number, request.request_number) AS source_number,
                   COALESCE(incident.title, request.title) AS source_title,
                   COALESCE(incident.status, request.status) AS source_status,
                   COALESCE(grp.id, '') AS assignment_group_id,
                   COALESCE(grp.name, '未分组') AS assignment_group_name
"""

SLA_BREACH_JOINS = """
        FROM ticket_sla_clocks clock
        JOIN ticket_sla_policy_versions policy ON policy.id = clock.policy_version_id
        LEFT JOIN incident_tickets incident ON incident.id = clock.incident_ticket_id
        LEFT JOIN service_requests request ON request.id = clock.service_request_id
        LEFT JOIN ticket_assignment_groups grp
               ON grp.id = COALESCE(incident.assigned_group_id, request.assignment_group_id)
              AND grp.tenant_id = clock.tenant_id
       WHERE {where}
"""

SLA_BREACH_GROUP_SELECT = """
            SELECT COALESCE(grp.id, '') AS assignment_group_id,
                   COALESCE(grp.name, '未分组') AS assignment_group_name,
                   COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE clock.status = 'breached') AS breached,
                   COUNT(*) FILTER (WHERE clock.status = 'running') AS running,
                   COUNT(*) FILTER (WHERE clock.status = 'met') AS met,
                   COUNT(*) FILTER (WHERE clock.status = 'paused') AS paused,
                   COUNT(*) FILTER (WHERE clock.status = 'stopped') AS stopped
"""


def _sla_breach_filters(user, *, source_type='', kind='', status='breached',
                        from_date='', to_date=''):
    source_type = str(source_type or '').strip()
    kind = str(kind or '').strip()
    status = str(status or '').strip()
    if source_type and source_type not in SLA_SOURCE_TYPES:
        raise ValueError('SLA 来源类型无效')
    if kind and kind not in {'response', 'restore', 'fulfillment'}:
        raise ValueError('SLA 时钟类型无效')
    if status and status not in SLA_CLOCK_STATUSES:
        raise ValueError('SLA 状态无效')
    clauses = ['clock.tenant_id = ?']
    params = [_tenant(user)]
    if source_type:
        clauses.append('clock.source_type = ?')
        params.append(source_type)
    if kind:
        clauses.append('clock.kind = ?')
        params.append(kind)
    if status:
        clauses.append('clock.status = ?')
        params.append(status)
    if from_date:
        clauses.append('clock.deadline_at >= ?::date')
        params.append(_date_value(from_date, date.today()).isoformat())
    if to_date:
        clauses.append("clock.deadline_at < (?::date + INTERVAL '1 day')")
        params.append(_date_value(to_date, date.today()).isoformat())
    return ' AND '.join(clauses), params


def _sla_breach_item(row):
    item = dict(row)
    for field in ('started_at', 'deadline_at', 'completed_at',
                  'warning_sent_at', 'updated_at'):
        item[field] = _iso_value(item.get(field))
    return item


def _sla_group_item(row):
    item = dict(row)
    for field in ('total', 'breached', 'running', 'met', 'paused', 'stopped'):
        item[field] = int(item.get(field) or 0)
    return item


def _sla_breach_groups(conn, base, params):
    rows = conn.execute(
        f'{SLA_BREACH_GROUP_SELECT}{base} '
        'GROUP BY 1, 2 ORDER BY breached DESC, total DESC, assignment_group_name',
        tuple(params),
    ).fetchall()
    return [_sla_group_item(row) for row in rows]


def list_sla_breaches(user, *, page=1, page_size=20, source_type='', kind='',
                      status='breached', from_date='', to_date=''):
    where, params = _sla_breach_filters(
        user, source_type=source_type, kind=kind, status=status,
        from_date=from_date, to_date=to_date,
    )
    page = _int_value(page, 1, minimum=1)
    page_size = _int_value(page_size, 20, minimum=1, maximum=200)
    base = SLA_BREACH_JOINS.format(where=where)
    with engine_connection() as conn:
        total = conn.execute(
            f'SELECT COUNT(*) AS total {base}', tuple(params),
        ).fetchone()['total']
        rows = conn.execute(
            f'{SLA_BREACH_SELECT}{base} '
            'ORDER BY clock.deadline_at DESC, clock.id LIMIT ? OFFSET ?',
            tuple(params) + (page_size, (page - 1) * page_size),
        ).fetchall()
        summary_rows = conn.execute(
            '''SELECT status, COUNT(*) AS total
                 FROM ticket_sla_clocks
                WHERE tenant_id = ?
                GROUP BY status''',
            (_tenant(user),),
        ).fetchall()
        groups = _sla_breach_groups(conn, base, params)
    summary = {clock_status: 0 for clock_status in SLA_CLOCK_STATUSES}
    for row in summary_rows:
        summary[str(row['status'])] = int(row['total'] or 0)
    return {
        'items': [_sla_breach_item(row) for row in rows],
        'total': int(total or 0),
        'page': page,
        'page_size': page_size,
        'summary': summary,
        'groups': groups,
    }


def _fetch_sla_export_rows(conn, base, sql_params, total, limit, page_size):
    """按页读取导出明细，避免单条大 LIMIT 一次性加载全部结果。"""
    rows = []
    target = max(0, min(int(total or 0), int(limit or 0)))
    offset = 0
    while len(rows) < target:
        batch_size = min(page_size, target - len(rows))
        batch = conn.execute(
            f'{SLA_BREACH_SELECT}{base} '
            'ORDER BY clock.deadline_at DESC, clock.id LIMIT ? OFFSET ?',
            tuple(sql_params) + (batch_size, offset),
        ).fetchall()
        if not batch:
            break
        rows.extend(batch)
        offset += len(batch)
        if len(batch) < batch_size:
            break
    return rows


def export_sla_breaches(user, params):
    """按当前筛选导出 SLA 违约报表（CSV/HTML/JSON，按页读取，最多 50000 条）。"""
    from . import sla_export

    data = params if isinstance(params, dict) else {}
    fmt = sla_export.normalize_format(data.get('format'))
    where, sql_params = _sla_breach_filters(
        user,
        source_type=data.get('source_type'),
        kind=data.get('kind'),
        status=data.get('status'),
        from_date=data.get('from'),
        to_date=data.get('to'),
    )
    base = SLA_BREACH_JOINS.format(where=where)
    with engine_connection() as conn:
        total = conn.execute(
            f'SELECT COUNT(*) AS total {base}', tuple(sql_params),
        ).fetchone()['total']
        rows = _fetch_sla_export_rows(
            conn, base, sql_params, total,
            sla_export.MAX_EXPORT_ROWS, sla_export.EXPORT_PAGE_SIZE,
        )
        groups = _sla_breach_groups(conn, base, sql_params)
    items = [_sla_breach_item(row) for row in rows]
    report = {
        'items': items,
        'total': int(total or 0),
        'groups': groups,
        'filters': {
            'source_type': str(data.get('source_type') or ''),
            'kind': str(data.get('kind') or ''),
            'status': str(data.get('status') or 'breached'),
            'from': str(data.get('from') or ''),
            'to': str(data.get('to') or ''),
        },
        'exported_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'truncated': int(total or 0) > len(items),
    }
    content = sla_export.render(report, fmt)
    return {
        'content': content,
        'content_type': sla_export.FORMAT_META[fmt][0],
        'filename': sla_export.filename(fmt),
        'row_count': len(items),
        'total': report['total'],
        'truncated': report['truncated'],
    }


def run_sla_sweep(limit=100):
    """评估 SLA 时钟并投递违约通知；通知开关关闭时只更新状态。"""
    from netops.engine.services import notification_service, service_request_service

    settings_payload = get_sla_notification_settings()
    worker_id = ''
    with engine_connection() as conn:
        evaluated = service_request_service.evaluate_due_sla_clocks(
            conn, limit=max(1, min(int(limit or 100), 500)),
        )
        conn.commit()
        if not settings_payload.get('enabled'):
            return {
                'enabled': False, 'automatic_enabled': True, 'evaluated': evaluated,
                'claimed': 0, 'sent': 0, 'failed': 0, 'suppressed': 0,
            }
        if not notification_service.automatic_notifications_enabled():
            return {
                'enabled': True, 'automatic_enabled': False, 'evaluated': evaluated,
                'claimed': 0, 'sent': 0, 'failed': 0, 'suppressed': 0,
            }
        worker_id = str(uuid.uuid4())
        rows = service_request_service.claim_ticket_notifications(
            conn, limit=max(1, min(int(limit or 100), 100)), worker_id=worker_id,
        )
        conn.commit()
    counts = {
        'enabled': True, 'automatic_enabled': True,
        'evaluated': evaluated, 'claimed': len(rows),
        'sent': 0, 'failed': 0, 'suppressed': 0,
    }
    from netops.core import notifications

    for row in rows:
        payload = service_request_service.ticket_notification_delivery_payload(row)
        try:
            notifications.notify_users(
                [str(row['recipient_user_id'])],
                category='sla',
                title=str(payload.get('title') or '工单通知'),
                body=str(payload.get('message') or 'SLA 计时有更新'),
                link='/netops/tickets',
                ref_type='ticket_notification',
                ref_id=str(row.get('id') or ''),
                dedupe_key=f'sla-notification:{row.get("id")}',
            )
        except Exception:  # noqa: BLE001 - 站内消息失败不阻断外部投递
            logger.warning('sla in-app notification failed', exc_info=True)
        with engine_connection() as conn:
            try:
                results = notification_service.dispatch_to_user_ids(
                    payload, [str(row['recipient_user_id'])], str(row['tenant_id']),
                    raise_on_error=True,
                )
                failures = [item for item in results if not item.get('success', False)]
                if not results or failures:
                    error = str(failures[0].get('error') or 'delivery_unavailable') if failures else 'delivery_unavailable'
                    service_request_service.finish_ticket_notification(
                        conn, delivery_id=row['id'], worker_id=worker_id,
                        success=False, error_code=error,
                    )
                    counts['failed'] += 1
                else:
                    service_request_service.finish_ticket_notification(
                        conn, delivery_id=row['id'], worker_id=worker_id, success=True,
                    )
                    counts['sent'] += 1
                conn.commit()
            except Exception as exc:  # noqa: BLE001 - 单条投递失败不影响其余
                conn.rollback()
                counts['failed'] += 1
                try:
                    service_request_service.finish_ticket_notification(
                        conn, delivery_id=row['id'], worker_id=worker_id,
                        success=False, error_code=type(exc).__name__,
                    )
                    conn.commit()
                except Exception:  # noqa: BLE001
                    conn.rollback()
    return counts


def create_or_version_sla_policy(user, data):
    payload = _payload_fields(data or {}, SLA_POLICY_FIELDS)
    name = str(payload.get('name') or '').strip()
    source_type = str(payload.get('source_type') or '').strip()
    priority = str(payload.get('priority') or '').strip()
    calendar_version_id = str(payload.get('calendar_version_id') or '').strip()
    if not name:
        raise ValueError('SLA 策略名称不能为空')
    if source_type not in SLA_SOURCE_TYPES:
        raise ValueError('SLA 来源类型无效')
    if priority not in SLA_PRIORITIES:
        raise ValueError('SLA 优先级无效')
    if not calendar_version_id:
        raise ValueError('请选择工作日历版本')
    response = _optional_int(payload.get('response_target_minutes'))
    restore = _optional_int(payload.get('restore_target_minutes'))
    fulfillment = _optional_int(payload.get('fulfillment_target_minutes'))
    warning = _optional_int(payload.get('warning_before_minutes'))
    if not any((response, restore, fulfillment)):
        raise ValueError('至少设置一项正数服务时限')
    with engine_connection() as conn:
        try:
            result = _service().create_or_version_sla_policy(
                conn, user,
                policy_id=str(payload.get('id') or '').strip() or None,
                name=name,
                source_type=source_type,
                priority=priority,
                response_target_minutes=response,
                restore_target_minutes=restore,
                fulfillment_target_minutes=fulfillment,
                warning_before_minutes=warning,
                calendar_version_id=calendar_version_id,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result