"""配置备份作业：scheduler 只负责入队，worker 统一领取执行。"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from netops.core.db import engine_connection
from netops.core.jobs import register

from .runner import enqueue_backup_run, new_run_id, process_queue_once

logger = logging.getLogger('netops.config')


def _parse_time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _last_started_at(conn, policy_id):
    row = conn.execute(
        '''SELECT MAX(COALESCE(NULLIF(started_at, ''), queued_at, created_at)) AS last
           FROM config_backup_runs WHERE policy_id = ?''',
        (policy_id,),
    ).fetchone()
    if not row:
        return None
    return _parse_time(dict(row).get('last'))


def is_policy_due(conn, policy, now=None):
    """cron 的上一个触发点晚于上次运行（含创建时间）时视为到期。"""
    from croniter import croniter

    now = now or datetime.now(timezone.utc)
    timezone_name = str(policy.get('timezone') or 'Asia/Shanghai')
    try:
        tz = ZoneInfo(timezone_name)
    except Exception:  # noqa: BLE001 - 非法时区回落到 UTC
        tz = timezone.utc
    expression = str(policy.get('cron_expr') or '').strip()
    if not expression:
        return False
    try:
        previous = croniter(expression, now.astimezone(tz)).get_prev(datetime)
    except (ValueError, KeyError):
        logger.warning('配置备份策略 cron 非法: %s (%s)', policy.get('id'), expression)
        return False
    previous = previous.astimezone(timezone.utc)
    last = _last_started_at(conn, policy.get('id'))
    if last is None:
        last = _parse_time(policy.get('created_at'))
    return bool(last and previous > last)


@register('config_backup_schedule')
def run_due_policies():
    """把到期策略写入备份队列；单个策略失败不影响其他策略。"""
    from netops.engine.services import config_backup_policy_service

    processed = 0
    with engine_connection() as conn:
        policies = config_backup_policy_service.list_enabled_policies(conn)
        due = [policy for policy in policies if is_policy_due(conn, policy)]
    for policy in due:
        run_id = new_run_id()
        try:
            enqueue_backup_run(
                run_id, policy_id=policy['id'], author='scheduler',
                trigger='scheduled',
            )
            processed += 1
        except Exception:  # noqa: BLE001 - 单个策略失败不阻塞后续
            logger.exception('配置备份策略入队失败: %s', policy.get('id'))
    return processed


@register('config_backup_queue')
def run_backup_queue():
    """worker 每轮领取并执行排队中的配置备份。"""
    return process_queue_once()