"""配置备份执行入口：Web 手动触发与 worker 定时触发。"""
from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from datetime import datetime, timezone

logger = logging.getLogger('netops.config')


def new_run_id():
    return f'run-{uuid.uuid4().hex[:12]}'


def run_backup(run_id, policy_id=None, author='web'):
    """在当前进程执行一次配置备份；调用方负责放到线程或 worker 里。"""
    from netops.core.db import ensure_engine_environment

    ensure_engine_environment()
    from netops.engine.config_backup_runner import run_scheduled_backup

    asyncio.run(run_scheduled_backup(
        run_id=run_id, policy_id=policy_id, author=author,
    ))


def mark_run_failed(run_id, policy_id=None, author='web', error='', trigger='manual'):
    """引擎在写入运行记录前就失败时补一条 failed，避免前端一直等不到任务。"""
    from netops.core.db import engine_connection

    now = datetime.now(timezone.utc).isoformat()
    with engine_connection() as conn:
        existing = conn.execute(
            'SELECT status FROM config_backup_runs WHERE id = ?', (run_id,),
        ).fetchone()
        if existing:
            if existing['status'] != 'running':
                return False
            conn.execute(
                '''UPDATE config_backup_runs
                   SET status = 'failed', finished_at = ?, error_message = ?
                   WHERE id = ?''',
                (now, str(error)[:500], run_id),
            )
            conn.commit()
            return True
        conn.execute(
            '''INSERT INTO config_backup_runs
               (id, trigger, author, status, started_at, finished_at,
                total_devices, success_count, failed_count, skipped_count,
                policy_id, policy_snapshot, error_message, created_at)
               VALUES (?, ?, ?, 'failed', ?, ?, 0, 0, 0, 0, ?, '', ?, ?)''',
            (run_id, trigger, author, now, now, policy_id or '', str(error)[:500], now),
        )
        conn.commit()
    return True


def start_backup_thread(run_id, policy_id=None, author='web'):
    """Web 请求内触发：后台线程执行，立即返回 run_id。"""
    def _target():
        try:
            run_backup(run_id, policy_id=policy_id, author=author)
        except Exception as exc:  # noqa: BLE001 - 线程异常只记录
            logger.exception('配置备份执行失败 run=%s', run_id)
            try:
                mark_run_failed(run_id, policy_id=policy_id, author=author, error=exc)
            except Exception:  # noqa: BLE001 - 补记录失败不再抛出
                logger.exception('配置备份失败记录写入失败 run=%s', run_id)

    thread = threading.Thread(
        target=_target, name=f'netops-config-backup-{run_id}', daemon=True,
    )
    thread.start()
    return thread