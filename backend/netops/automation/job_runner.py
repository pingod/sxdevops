"""作业执行器：在引擎领取/完成目标的基础上补充逐目标日志。

与 vendored ``job_worker.run_job`` 相比，这里只在目标开始与结束时写入
``job_target_logs``，不改变领取、并发与完成语义；日志写入失败不会影响
作业本身。
"""
from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from netops.automation import job_monitor

logger = logging.getLogger('netops.automation')

TERMINAL_STATUSES = {
    'succeeded', 'partially_failed', 'failed', 'cancelled', 'timeout',
}
MAX_OUTPUT_LINES = 400
MAX_LOG_LINE = 2000


def _result_digest(result):
    """把引擎结果压成一行摘要；过长时截断，避免日志行膨胀。"""
    if isinstance(result, dict):
        parts = []
        message = result.get('message') or result.get('status')
        if message:
            parts.append(str(message))
        for key in ('device', 'hostname', 'interfaces', 'collected', 'updated', 'created'):
            value = result.get(key)
            if value in (None, '', [], {}):
                continue
            if isinstance(value, (list, tuple, dict)):
                parts.append(f'{key}={len(value)}')
            else:
                parts.append(f'{key}={value}')
        if parts:
            text = ' · '.join(parts)
        else:
            text = json.dumps(result, ensure_ascii=False, default=str)
    else:
        text = str(result or '')
    return text[:400]


def _target_label(target):
    hostname = str(target.get('target_hostname') or '').strip()
    target_id = str(target.get('target_id') or '').strip()
    return hostname or target_id or '未知目标'


def _log_entry(target, message, *, level='info', stream='stdout'):
    return {
        'target_row_id': str(target.get('id') or ''),
        'target_id': str(target.get('target_id') or ''),
        'level': level,
        'stream': stream,
        'message': message,
    }


def _output_entries(target, text, *, level='info'):
    """把脚本输出拆成日志行；空行跳过，超长输出截断。"""
    lines = str(text or '').splitlines()
    entries = [
        _log_entry(target, line[:MAX_LOG_LINE], level=level)
        for line in lines[:MAX_OUTPUT_LINES]
        if line.strip()
    ]
    if len(lines) > MAX_OUTPUT_LINES:
        entries.append(_log_entry(
            target,
            f'输出超过 {MAX_OUTPUT_LINES} 行，其余已截断',
            level='warning',
        ))
    return entries


def _result_output_entries(target, result):
    if not isinstance(result, dict):
        return []
    entries = _output_entries(
        target, result.get('output') or result.get('stdout') or ''
    )
    stderr = result.get('stderr') or result.get('error') or ''
    if str(stderr).strip():
        entries.extend(_output_entries(target, stderr, level='warning'))
    return entries


def _target_executor(job):
    """脚本作业使用 Django 侧执行器，其余沿用引擎 ``job_worker``。"""
    if str(job.get('job_type') or '') == 'script_run':
        from netops.automation.script_exec import execute_script_target

        return execute_script_target
    from netops.engine.services import job_worker as engine_worker

    return engine_worker._execute_target


def run_job(job_id):
    """执行单个作业直到目标耗尽或作业终止。"""
    from netops.engine.services.job_service import (
        claim_targets,
        complete_target,
        get_job,
    )

    job_id = str(job_id or '')
    while True:
        job = get_job(job_id)
        if job.get('cancel_requested') or str(job.get('status')) in TERMINAL_STATUSES:
            return job

        targets = claim_targets(job_id)
        if not targets:
            return get_job(job_id)

        workers = min(max(1, int(job.get('concurrency_limit') or 1)), len(targets))
        timeout = max(1, int(job.get('timeout_seconds') or 300))
        started_at = {str(target.get('id')): time.monotonic() for target in targets}
        job_monitor.append_logs(job_id, [
            _log_entry(
                target,
                f'开始执行 · {_target_label(target)} · 第 {int(target.get("attempt_count") or 1)} 次尝试',
            )
            for target in targets
        ])

        execute_target = _target_executor(job)
        entries = []
        with ThreadPoolExecutor(
            max_workers=workers, thread_name_prefix=f'netops-job-{job_id[:8]}'
        ) as executor:
            futures = {
                executor.submit(execute_target, job, target): target
                for target in targets
            }
            for future in as_completed(futures):
                target = futures[future]
                key = str(target.get('id'))
                elapsed = max(0.0, time.monotonic() - started_at.get(key, time.monotonic()))
                try:
                    result = future.result(timeout=timeout)
                    if isinstance(result, dict) and result.get('success') is False:
                        entries.extend(_result_output_entries(target, result))
                        raise RuntimeError(result.get('message') or '作业目标执行失败')
                    complete_target(target.get('id'), status='succeeded', result=result)
                    entries.extend(_result_output_entries(target, result))
                    entries.append(_log_entry(
                        target,
                        f'执行完成 · 耗时 {elapsed:.1f}s · {_result_digest(result)}',
                    ))
                except Exception as exc:  # noqa: BLE001 - 单个目标失败不阻塞其他目标
                    logger.error(
                        'Job %s target %s failed: %s',
                        job_id, target.get('target_id'), exc, exc_info=True,
                    )
                    output = getattr(exc, 'output', '')
                    if output:
                        entries.extend(_output_entries(target, output, level='warning'))
                    try:
                        complete_target(
                            target.get('id'), status='failed', error_message=str(exc)
                        )
                    except Exception:  # noqa: BLE001 - 状态回写失败只记录
                        logger.exception('作业目标状态回写失败: %s', target.get('id'))
                    entries.append(_log_entry(
                        target,
                        f'执行失败 · 耗时 {elapsed:.1f}s · {str(exc)[:300]}',
                        level='error',
                        stream='stderr',
                    ))
        job_monitor.append_logs(job_id, entries)