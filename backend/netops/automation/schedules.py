"""巡检计划的到期判定与执行。

``netops_scheduler`` 每分钟调用一次 ``run_due_inspections``：按计划自己的
cron 表达式（或一次性 ``scheduled_at``）判断是否到期，到期后先以
``last_run_at`` 做一次乐观占位，避免多实例重复执行，再调用引擎的同步巡检。
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from netops.core.db import engine_connection

logger = logging.getLogger('netops.automation')

BEIJING = ZoneInfo('Asia/Shanghai')


def _beijing_now_iso(now=None):
    now = now or datetime.now(timezone.utc)
    return now.astimezone(BEIJING).isoformat(timespec='seconds')


def parse_datetime(value):
    if not value:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip().replace('Z', '+00:00')
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=BEIJING)
    return parsed.astimezone(timezone.utc)


def schedule_is_due(schedule, now=None):
    """cron 的上一个触发点晚于上次运行（含创建时间）时视为到期。"""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    cron_expr = str(schedule.get('cron_expr') or '').strip()
    last_run = parse_datetime(schedule.get('last_run_at'))
    created_at = parse_datetime(schedule.get('created_at'))
    if cron_expr:
        from croniter import croniter

        try:
            previous = croniter(cron_expr, now.astimezone(BEIJING)).get_prev(datetime)
        except (ValueError, KeyError):
            logger.warning('巡检计划 cron 非法: %s (%s)', schedule.get('id'), cron_expr)
            return False
        previous = previous.astimezone(timezone.utc)
        baseline = last_run or created_at
        return bool(baseline and previous > baseline)
    scheduled_at = parse_datetime(schedule.get('scheduled_at'))
    return bool(scheduled_at and scheduled_at <= now and last_run is None)


def _parse_check_items(value):
    if not value:
        return None
    if isinstance(value, (list, tuple)):
        items = value
    else:
        try:
            items = json.loads(value)
        except (TypeError, ValueError):
            items = [item.strip() for item in str(value).split(',') if item.strip()]
    result = [str(item).strip() for item in items if str(item).strip()]
    return result or None


def _reserve_schedule(schedule_id, previous_last_run, now):
    stamp = _beijing_now_iso(now)
    with engine_connection() as conn:
        cursor = conn.execute(
            """UPDATE inspection_schedules SET last_run_at = ?, updated_at = ?
               WHERE id = ? AND COALESCE(last_run_at, '') = ?""",
            (stamp, stamp, schedule_id, str(previous_last_run or '')),
        )
        conn.commit()
        return cursor.rowcount > 0


def _disable_once_schedule(schedule_id, now):
    stamp = _beijing_now_iso(now)
    with engine_connection() as conn:
        conn.execute(
            'UPDATE inspection_schedules SET enabled = 0, updated_at = ? WHERE id = ?',
            (stamp, schedule_id),
        )
        conn.commit()


def run_due_inspections():
    """执行所有到期的巡检计划；返回本轮执行的计划数。"""
    from netops.engine.services.inspection_service import run_inspection

    now = datetime.now(timezone.utc)
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT * FROM inspection_schedules WHERE enabled = 1'
        ).fetchall()
    processed = 0
    for row in rows:
        schedule = dict(row)
        if not schedule_is_due(schedule, now):
            continue
        schedule_id = str(schedule.get('id') or '')
        if not _reserve_schedule(schedule_id, schedule.get('last_run_at'), now):
            continue
        try:
            result = run_inspection(
                scope_type=schedule.get('scope_type') or 'all',
                scope_filter=schedule.get('scope_filter') or '',
                trigger_type='scheduled',
                schedule_id=schedule_id,
                created_by='scheduler',
                check_items=_parse_check_items(schedule.get('check_items')),
            )
        except Exception:  # noqa: BLE001 - 单个计划失败不阻塞其他计划
            logger.exception('巡检计划执行失败: %s', schedule_id)
            result = {'success': False}
        if not result.get('success'):
            logger.warning('巡检计划未成功: %s (%s)', schedule_id, result.get('message'))
        if not str(schedule.get('cron_expr') or '').strip():
            _disable_once_schedule(schedule_id, now)
        processed += 1
    return processed