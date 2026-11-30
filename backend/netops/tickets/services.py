"""Wave 6 工单、服务申请与 SLA 的服务封装。

引擎的 ``incident_ticket_service`` 与 ``service_request_service`` 都接收
``conn`` 并由调用方提交事务；本模块统一用 ``engine_connection`` 打开连接，
写操作显式 commit，异常回滚。引擎模块在导入期读取 ``DATABASE_URL``，
因此全部延迟到函数内部导入。
"""
from __future__ import annotations

from datetime import date, timedelta

from netops.core.db import engine_connection

INCIDENT_ACTIONS = {
    'assign', 'claim', 'start', 'request_confirmation',
    'confirm_close', 'cancel', 'merge',
}
SERVICE_REQUEST_ACTIONS = {
    'approve', 'reject', 'assign', 'claim', 'acknowledge', 'start',
    'wait_external', 'resume', 'deliver', 'confirm_complete', 'return',
    'cancel', 'link_change_order',
}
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


def perform_incident_action(ticket_id, user, data):
    action = str((data or {}).get('action') or '').strip().lower()
    if action not in INCIDENT_ACTIONS:
        raise ValueError('不支持的故障工单操作')
    payload = data or {}
    with engine_connection() as conn:
        try:
            result = _incidents().perform_ticket_action(
                conn, ticket_id, user,
                action=action,
                assignment_group_id=str(payload.get('assignment_group_id') or ''),
                assignee_id=str(payload.get('assignee_id') or ''),
                target_ticket_id=str(payload.get('target_ticket_id') or ''),
                reason=str(payload.get('reason') or ''),
                summary=str(payload.get('summary') or ''),
                evidence=payload.get('evidence'),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result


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


def add_assignment_group_member(group_id, user, user_id):
    user_id = str(user_id or '').strip()
    if not user_id:
        raise ValueError('请选择成员')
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
        items = _service().list_service_catalog(
            conn, user, include_inactive=bool(include_inactive)
        )
    return {'items': items, 'total': len(items)}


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


def perform_service_request_action(request_id, user, data):
    payload = data or {}
    action = str(payload.get('action') or '').strip().lower()
    if action not in SERVICE_REQUEST_ACTIONS:
        raise ValueError('不支持的服务申请操作')
    with engine_connection() as conn:
        try:
            result = _service().perform_service_request_action(
                conn, request_id, user,
                action=action,
                assignment_group_id=str(payload.get('assignment_group_id') or '').strip() or None,
                assignee_id=str(payload.get('assignee_id') or '').strip() or None,
                reason=str(payload.get('reason') or ''),
                summary=str(payload.get('summary') or ''),
                evidence=payload.get('evidence'),
                change_order_number=str(payload.get('change_order_number') or '').strip() or None,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result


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