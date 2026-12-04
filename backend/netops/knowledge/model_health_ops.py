"""AI 模型健康巡检（适配层）。

汇总引擎 ``ai_model_health_check`` 的窗口可用性，并复用
``ai.services.model_health`` 执行单模型与全量探测。探测走正常 AI 网关，
因此安全策略、限流与审计与生产流量一致；本层只返回状态、延迟、错误码与
SLA 统计，不返回提示词或模型输出。
"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

DEFAULT_WINDOW_DAYS = 90
MIN_WINDOW_DAYS = 7
MAX_WINDOW_DAYS = 90
MAX_MODEL_ID = 128
SUPPORTED_TYPES = ('chat', 'reasoning', 'embedding')


def _window_days(value) -> int:
    if value in (None, ''):
        return DEFAULT_WINDOW_DAYS
    if isinstance(value, bool):
        raise ValueError('window_days 必须是整数。')
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError('window_days 必须是整数。') from None
    if not MIN_WINDOW_DAYS <= number <= MAX_WINDOW_DAYS:
        raise ValueError(
            f'window_days 必须在 {MIN_WINDOW_DAYS} 到 {MAX_WINDOW_DAYS} 之间。'
        )
    return number


def _model_id(value) -> str:
    text = str(value or '').strip()
    if not text:
        raise ValueError('model_id 不能为空。')
    if len(text) > MAX_MODEL_ID:
        raise ValueError(f'model_id 不能超过 {MAX_MODEL_ID} 个字符。')
    return text


def _identity(user) -> tuple[str, str, list[str]]:
    actor = user if isinstance(user, dict) else {}
    user_id = str(actor.get('id') or actor.get('username') or 'model-health-check')
    tenant_id = str(actor.get('tenant_id') or 'tenant-default')
    role = str(actor.get('role') or '').strip()
    return user_id, tenant_id, [role] if role else ['admin']


def _summary_payload(user, params) -> tuple[int, str, str]:
    days = _window_days((params or {}).get('window_days'))
    now = datetime.now(timezone.utc)
    start_date = (now - timedelta(days=days - 1)).date()
    window_start = datetime.combine(start_date, time.min, tzinfo=timezone.utc).isoformat()
    return days, window_start, now.isoformat()


def summary(conn, user, params) -> dict:
    """窗口模型健康汇总，供配置页状态条与明细表使用。"""
    days, window_start, generated_at = _summary_payload(user, params)
    model_rows = conn.execute(
        """
        SELECT m.id, m.provider_id, p.name AS provider_name, m.name, m.model_code,
               m.model_type, m.enabled, p.enabled AS provider_enabled,
               m.health_status, m.last_health_check_at
        FROM ai_model m
        JOIN ai_provider p ON p.id = m.provider_id
        ORDER BY m.priority DESC, m.created_at DESC
        """
    ).fetchall()
    daily_rows = conn.execute(
        """
        SELECT model_id, substr(checked_at, 1, 10) AS bucket_date,
               COUNT(*) AS check_count,
               SUM(CASE WHEN status = 'healthy' THEN 1 ELSE 0 END) AS success_count,
               AVG(CASE WHEN status = 'healthy' THEN latency_ms END) AS avg_latency_ms
        FROM ai_model_health_check
        WHERE checked_at >= ?
        GROUP BY model_id, substr(checked_at, 1, 10)
        ORDER BY bucket_date
        """,
        (window_start,),
    ).fetchall()

    daily: dict[str, dict[str, tuple[int, int, float | None]]] = {}
    for row in daily_rows:
        item = dict(row)
        daily.setdefault(str(item.get('model_id') or ''), {})[
            str(item.get('bucket_date') or '')
        ] = (
            int(item.get('check_count') or 0),
            int(item.get('success_count') or 0),
            item.get('avg_latency_ms'),
        )

    from netops.engine.ai.services.model_health import build_health_timeline

    now = datetime.now(timezone.utc)
    start_date = (now - timedelta(days=days - 1)).date()
    services = []
    monitored = 0
    checked = 0
    total_checks = 0
    total_success = 0
    weighted_latency = 0.0
    current_statuses = []
    all_statuses = []
    for row in model_rows:
        item = dict(row)
        model_type = str(item.get('model_type') or 'chat').lower()
        enabled = bool(item.get('enabled')) and bool(item.get('provider_enabled'))
        if not enabled:
            health_status = 'disabled'
        elif model_type not in SUPPORTED_TYPES:
            health_status = 'not_supported'
        else:
            health_status = str(item.get('health_status') or 'unknown')
            monitored += 1
            current_statuses.append(health_status)
            all_statuses.append(health_status)

        model_daily = daily.get(str(item.get('id') or ''), {})
        check_count = sum(value[0] for value in model_daily.values())
        success_count = sum(value[1] for value in model_daily.values())
        latencies = [
            (value[2], value[1]) for value in model_daily.values()
            if value[2] is not None and value[1]
        ]
        avg_latency = None
        if latencies:
            total_weight = sum(weight for _, weight in latencies)
            if total_weight:
                avg_latency = sum(float(value) * weight for value, weight in latencies) / total_weight
        if check_count:
            checked += 1
            total_checks += check_count
            total_success += success_count
        if avg_latency is not None and success_count:
            weighted_latency += avg_latency * success_count

        services.append({
            'model_id': str(item.get('id') or ''),
            'provider_id': str(item.get('provider_id') or ''),
            'provider_name': str(item.get('provider_name') or ''),
            'model_name': str(item.get('name') or item.get('model_code') or ''),
            'model_code': str(item.get('model_code') or ''),
            'model_type': model_type,
            'enabled': enabled,
            'health_status': health_status,
            'last_health_check_at': item.get('last_health_check_at') or '',
            'window_check_count': check_count,
            'window_success_count': success_count,
            'window_failure_count': max(0, check_count - success_count),
            'window_availability_percent': (
                round((success_count / check_count) * 100, 2) if check_count else None
            ),
            'window_avg_latency_ms': (
                int(round(avg_latency)) if avg_latency is not None else None
            ),
            'timeline': build_health_timeline(
                model_daily, start_date=start_date, end_date=now.date(),
            ),
        })

    if not monitored:
        overall = 'unknown'
    elif 'unhealthy' in current_statuses:
        overall = 'unhealthy'
    elif 'degraded' in current_statuses:
        overall = 'degraded'
    elif 'unknown' in all_statuses:
        overall = 'unknown'
    else:
        overall = 'healthy'

    return {
        'window_days': days,
        'window_start': window_start,
        'generated_at': generated_at,
        'overall_status': overall,
        'service_count': len(services),
        'monitored_service_count': monitored,
        'checked_service_count': checked,
        'total_check_count': total_checks,
        'total_success_count': total_success,
        'total_failure_count': max(0, total_checks - total_success),
        'availability_percent': (
            round((total_success / total_checks) * 100, 2) if total_checks else None
        ),
        'avg_latency_ms': (
            int(round(weighted_latency / total_success)) if total_success else None
        ),
        'services': services,
    }


def _project_check(result) -> dict:
    item = result if isinstance(result, dict) else {}
    sla = item.get('sla') if isinstance(item.get('sla'), dict) else {}
    return {
        'model_id': str(item.get('model_id') or ''),
        'model_name': str(item.get('model_name') or ''),
        'model_code': str(item.get('model_code') or ''),
        'success': bool(item.get('success')),
        'health_status': str(item.get('health_status') or 'unknown'),
        'latency_ms': int(item.get('latency_ms') or 0),
        'last_health_check_at': str(item.get('last_health_check_at') or ''),
        'error_code': str(item.get('error_code') or ''),
        'message': str(item.get('message') or ''),
        'sla_window_hours': int(sla.get('window_hours') or 24),
        'sla_check_count': int(sla.get('check_count') or 0),
        'sla_success_count': int(sla.get('success_count') or 0),
        'sla_failure_count': int(sla.get('failure_count') or 0),
        'sla_availability_percent': sla.get('availability_percent'),
        'sla_avg_latency_ms': sla.get('avg_latency_ms'),
    }


def check_model(model_id, user) -> dict:
    """探测单个模型；调用方负责 AI 开关校验。"""
    model_id = _model_id(model_id)
    user_id, tenant_id, roles = _identity(user)

    from netops.engine.ai.services.model_health import check_model_health
    from netops.knowledge.ai_analysis_ops import _run_async

    result = _run_async(
        check_model_health(
            model_id, user_id=user_id, tenant_id=tenant_id, roles=roles,
        )
    )
    return _project_check(result)


def check_all(user) -> dict:
    """探测所有已启用且 Provider 已启用的模型；调用方负责 AI 开关校验。"""
    from netops.engine.ai.services.model_health import run_scheduled_model_health_checks
    from netops.knowledge.ai_analysis_ops import _run_async

    result = _run_async(run_scheduled_model_health_checks())
    result = result if isinstance(result, dict) else {}
    return {
        'checked': int(result.get('checked') or 0),
        'healthy': int(result.get('healthy') or 0),
        'unhealthy': int(result.get('unhealthy') or 0),
        'skipped': int(result.get('skipped') or 0),
    }
