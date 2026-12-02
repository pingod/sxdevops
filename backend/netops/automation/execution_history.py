"""统一执行历史：巡检、Playbook 与配置备份的跨来源分页。

引擎 ``execution_history_service`` 已经做了三张表的 UNION、时间窗汇总与
权限裁剪；本模块只负责参数白名单、分页边界，以及把 Django 账号的权限
判断结果翻译成引擎需要的 ``include_playbooks`` / ``include_backup_runs``。
"""
from __future__ import annotations

TRIGGER_TYPES = ('all', 'manual', 'plan', 'job')
DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100
MAX_QUERY_LENGTH = 200
DEFAULT_SUMMARY_HOURS = 24
MAX_SUMMARY_HOURS = 168


def _int_value(value, default, *, minimum=1, maximum=None):
    try:
        result = int(value)
    except (TypeError, ValueError):
        return default
    result = max(minimum, result)
    if maximum is not None:
        result = min(result, maximum)
    return result


def normalize_trigger_type(value):
    trigger = str(value or 'all').strip() or 'all'
    if trigger not in TRIGGER_TYPES:
        raise ValueError(f'未知的执行来源筛选: {trigger}')
    return trigger


def normalize_query(value):
    query = str(value or '').strip()
    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError(f'关键词长度不能超过 {MAX_QUERY_LENGTH}')
    return query


def _history_service():
    from netops.engine.services import execution_history_service

    return execution_history_service


def list_execution_history(
    *, page=1, page_size=DEFAULT_PAGE_SIZE, trigger_type='all', query='',
    user=None, include_playbooks=False, include_backup_runs=False,
):
    """返回跨来源的一页执行记录；越界参数收敛到允许区间。"""
    page = _int_value(page, 1, minimum=1)
    page_size = _int_value(
        page_size, DEFAULT_PAGE_SIZE, minimum=1, maximum=MAX_PAGE_SIZE
    )
    payload = _history_service().get_execution_history(
        page=page,
        page_size=page_size,
        trigger_type=normalize_trigger_type(trigger_type),
        query=normalize_query(query),
        user=user or {},
        include_playbooks=bool(include_playbooks),
        include_backup_runs=bool(include_backup_runs),
    )
    total = int(payload.get('total') or 0)
    return {
        'items': payload.get('items') or [],
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
        'include_playbooks': bool(include_playbooks),
        'include_backup_runs': bool(include_backup_runs),
    }


def execution_summary(
    *, user=None, include_playbooks=False, include_backup_runs=False,
    window_hours=DEFAULT_SUMMARY_HOURS,
):
    """最近窗口内的待执行/执行中/成功/异常计数。"""
    window_hours = _int_value(
        window_hours, DEFAULT_SUMMARY_HOURS, minimum=1, maximum=MAX_SUMMARY_HOURS
    )
    payload = _history_service().get_recent_execution_status_summary(
        user=user or {},
        include_playbooks=bool(include_playbooks),
        include_backup_runs=bool(include_backup_runs),
        window_hours=window_hours,
    )
    return {
        **payload,
        'include_playbooks': bool(include_playbooks),
        'include_backup_runs': bool(include_backup_runs),
    }
