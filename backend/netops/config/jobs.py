"""配置备份定时作业：worker 每轮检查已启用策略是否有到期的 cron 窗口。"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from netops.core.db import engine_connection
from netops.core.jobs import register

from .runner import mark_run_failed, new_run_id, run_backup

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
        'SELECT MAX(started_at) AS last FROM config_backup_runs WHERE policy_id = ?',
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
    """顺序执行到期策略；单个策略失败不影响其他策略。"""
    from netops.engine.services import config_backup_policy_service

    processed = 0
    with engine_connection() as conn:
        policies = config_backup_policy_service.list_enabled_policies(conn)
        due = [policy for policy in policies if is_policy_due(conn, policy)]
    for policy in due:
        run_id = new_run_id()
        try:
            run_backup(run_id, policy_id=policy['id'], author='scheduler')
            # 引擎按“是否传入 run_id”判断触发方式，worker 传入 run_id 会被记成
            # manual；这里纠正为 scheduled，便于页面区分定时与手动执行。
            with engine_connection() as conn:
                conn.execute(
                    "UPDATE config_backup_runs SET trigger = 'scheduled' WHERE id = ?",
                    (run_id,),
                )
                conn.commit()
            processed += 1
        except Exception as exc:  # noqa: BLE001 - 单个策略失败不阻塞后续
            logger.exception('配置备份策略执行失败: %s', policy.get('id'))
            try:
                mark_run_failed(
                    run_id, policy_id=policy['id'], author='scheduler',
                    error=exc, trigger='scheduled',
                )
            except Exception:  # noqa: BLE001 - 补记录失败不阻塞后续
                logger.exception('配置备份失败记录写入失败: %s', run_id)
    return processed