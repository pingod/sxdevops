"""AI 用量总览与预算（适配层）。

累计请求与 Token 直接聚合 ``ai_request_log``，成本与提供商明细聚合
``ai_usage_daily``。只做只读查询与数值收敛，不写库、不触达模型或提供商；
预算取引擎配置 ``AI_DAILY_BUDGET_USD``，为 0 时不做预算告警。
"""
from __future__ import annotations

from datetime import datetime, timezone

MAX_PROVIDERS = 200
BUDGET_ALERT_RATIO = 0.8


def _int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _float(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _budget() -> float:
    try:
        from netops.engine.core.config import settings as engine_settings

        return max(0.0, _float(getattr(engine_settings, 'AI_DAILY_BUDGET_USD', 0.0)))
    except Exception:  # noqa: BLE001 - 预算读取失败按 0 处理，不影响用量视图
        return 0.0


def _counter_rows(rows) -> dict[str, int]:
    result = {}
    for row in rows or []:
        item = dict(row)
        key = str(item.get('key') or item.get('status') or item.get('scene') or 'unknown')
        value = item.get('value')
        if value is None:
            value = item.get('count')
        result[key] = _int(value)
    return result


def overview(conn) -> dict:
    """累计用量、状态/场景分布、提供商成本与当日预算。"""
    totals = conn.execute(
        """
        SELECT COUNT(*) AS request_count,
               COALESCE(SUM(input_tokens), 0) AS input_tokens,
               COALESCE(SUM(output_tokens), 0) AS output_tokens,
               COALESCE(AVG(latency_ms), 0) AS avg_latency_ms
        FROM ai_request_log
        """
    ).fetchone()
    totals = dict(totals) if totals else {}

    status_rows = conn.execute(
        "SELECT status AS key, COUNT(*) AS value FROM ai_request_log GROUP BY status"
    ).fetchall()
    scene_rows = conn.execute(
        "SELECT scene AS key, COUNT(*) AS value FROM ai_request_log GROUP BY scene"
    ).fetchall()

    today = datetime.now(timezone.utc).date().isoformat()
    daily = conn.execute(
        "SELECT COALESCE(SUM(estimated_cost), 0) AS cost FROM ai_usage_daily WHERE date = ?",
        (today,),
    ).fetchone()
    daily_cost = _float(dict(daily).get('cost') if daily else 0)

    provider_rows = conn.execute(
        """
        SELECT u.provider_id, p.name AS provider_name,
               u.model_id, m.name AS model_name, m.model_code,
               SUM(u.requests) AS requests,
               SUM(u.success_count) AS success_count,
               SUM(u.error_count) AS error_count,
               SUM(u.input_tokens) AS input_tokens,
               SUM(u.output_tokens) AS output_tokens,
               SUM(u.estimated_cost) AS estimated_cost,
               COALESCE(SUM(u.avg_latency * u.requests) / NULLIF(SUM(u.requests), 0), 0)
                   AS avg_latency_ms
        FROM ai_usage_daily u
        LEFT JOIN ai_provider p ON p.id = u.provider_id
        LEFT JOIN ai_model m ON m.id = u.model_id
        GROUP BY u.provider_id, u.model_id, p.name, m.name, m.model_code
        ORDER BY SUM(u.estimated_cost) DESC
        LIMIT ?
        """,
        (MAX_PROVIDERS,),
    ).fetchall()

    providers = []
    estimated_cost = 0.0
    for row in provider_rows or []:
        item = dict(row)
        requests = _int(item.get('requests'))
        success = _int(item.get('success_count'))
        errors = _int(item.get('error_count'))
        cost = _float(item.get('estimated_cost'))
        estimated_cost += cost
        providers.append({
            'provider_id': str(item.get('provider_id') or ''),
            'provider_name': str(item.get('provider_name') or item.get('provider_id') or ''),
            'model_id': str(item.get('model_id') or ''),
            'model_name': str(item.get('model_name') or item.get('model_id') or ''),
            'model_code': str(item.get('model_code') or ''),
            'requests': requests,
            'success': success,
            'errors': errors,
            'error_rate': round(errors / requests, 4) if requests else 0.0,
            'input_tokens': _int(item.get('input_tokens')),
            'output_tokens': _int(item.get('output_tokens')),
            'estimated_cost_usd': round(cost, 6),
            'avg_latency_ms': round(_float(item.get('avg_latency_ms')), 2),
        })

    budget = _budget()
    budget_percent = round((daily_cost / budget) * 100, 2) if budget > 0 else 0.0
    input_tokens = _int(totals.get('input_tokens'))
    output_tokens = _int(totals.get('output_tokens'))
    return {
        'total_requests': _int(totals.get('request_count')),
        'total_input_tokens': input_tokens,
        'total_output_tokens': output_tokens,
        'total_tokens': input_tokens + output_tokens,
        'avg_latency_ms': round(_float(totals.get('avg_latency_ms')), 2),
        'status_breakdown': _counter_rows(status_rows),
        'scene_breakdown': _counter_rows(scene_rows),
        'estimated_cost_usd': round(estimated_cost, 6),
        'daily_estimated_cost_usd': round(daily_cost, 6),
        'budget_usd': round(budget, 6),
        'budget_percent': budget_percent,
        'budget_alert': bool(budget > 0 and budget_percent >= BUDGET_ALERT_RATIO * 100),
        'providers': providers,
    }
