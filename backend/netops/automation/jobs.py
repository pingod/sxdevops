"""作业队列执行器：worker 每轮领取可执行的作业并运行。

只领取引擎 ``job_worker`` 已实现处理器的作业类型；历史库中其他类型的
queued 作业保持原状，避免被反复领取后立即失败。
"""
from __future__ import annotations

import logging

from django.conf import settings

from netops.core.db import engine_connection
from netops.core.jobs import register

logger = logging.getLogger('netops.automation')

EXECUTABLE_JOB_TYPES = (
    'discovery', 'interface_collection', 'script_run', 'credential_password_sync',
)


def queued_job_ids(limit=2):
    placeholders = ','.join('?' for _ in EXECUTABLE_JOB_TYPES)
    with engine_connection() as conn:
        rows = conn.execute(
            f"""SELECT j.id FROM jobs j
                WHERE j.status = 'queued'
                  AND COALESCE(j.cancel_requested, 0) = 0
                  AND j.job_type IN ({placeholders})
                  AND EXISTS (
                      SELECT 1 FROM job_targets t
                      WHERE t.job_id = j.id AND t.status = 'queued'
                  )
                ORDER BY j.created_at
                LIMIT ?""",
            (*EXECUTABLE_JOB_TYPES, max(1, int(limit))),
        ).fetchall()
    return [str(dict(row).get('id')) for row in rows]


@register('automation_job_queue')
def run_queued_jobs():
    from netops.automation.job_runner import run_job

    limit = max(1, int(getattr(settings, 'NETOPS_JOB_BATCH_SIZE', 2)))
    processed = 0
    for job_id in queued_job_ids(limit):
        try:
            run_job(job_id)
            processed += 1
        except Exception:  # noqa: BLE001 - 单个作业失败不阻塞其他作业
            logger.exception('自动化作业执行失败: %s', job_id)
    return processed