"""AI 运行时指标快照（适配层）。

引擎的 ``AIMetrics`` 只保留低基数计数与耗时，不含提示词、请求体、提供商
响应或凭据。本层再做一次白名单投影，避免引擎后续新增的字段意外透出；
同时把导入/重建索引队列水位与告警合并到 ``jobs.observability``。
"""
from __future__ import annotations

from datetime import datetime, timezone

MAX_KEY_LENGTH = 160

SCENE_FIELDS = ('requests', 'avg_latency_ms', 'p95_latency_ms')
PROVIDER_FIELDS = (
    'requests', 'success', 'errors', 'error_rate',
    'avg_latency_ms', 'p95_latency_ms',
    'input_tokens', 'output_tokens', 'estimated_cost_usd',
)
RETRIEVAL_FIELDS = (
    'queries', 'no_match', 'no_match_rate', 'wrong_vendor',
    'version_conflict', 'low_confidence', 'errors',
)
ALERT_FIELDS = ('code', 'severity', 'kind', 'value', 'threshold', 'message')
DB_REDACTION_FIELDS = (
    'query_text', 'parameters', 'credentials', 'tenant_ids', 'document_content',
)
DB_TABLE_FIELDS = (
    'table', 'status', 'live_rows', 'dead_rows', 'total_bytes', 'index_bytes',
    'planner_estimated_rows', 'dead_to_live_ratio', 'vacuum_signal',
    'error_class', 'probe',
)
DB_QUERY_FIELDS = (
    'query_id', 'calls', 'total_exec_ms', 'mean_exec_ms', 'rows',
    'shared_blks_hit', 'shared_blks_read',
)
MAX_DB_TABLES = 20
MAX_DB_QUERIES = 20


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


def _key(value) -> str:
    return str(value or '')[:MAX_KEY_LENGTH]


def _counter(raw) -> dict[str, int]:
    if not isinstance(raw, dict):
        return {}
    return {_key(key): _int(value) for key, value in raw.items()}


def _nested(raw, fields) -> dict[str, dict]:
    if not isinstance(raw, dict):
        return {}
    projected = {}
    for key, item in raw.items():
        if not isinstance(item, dict):
            continue
        row = {}
        for field in fields:
            value = item.get(field)
            if field.endswith('_rate') or field == 'estimated_cost_usd':
                row[field] = _float(value)
            elif field.endswith('_latency_ms'):
                row[field] = round(_float(value), 2)
            else:
                row[field] = _int(value)
        projected[_key(key)] = row
    return projected


def _retrieval(raw) -> dict:
    item = raw if isinstance(raw, dict) else {}
    return {
        field: _float(item.get(field)) if field.endswith('_rate') else _int(item.get(field))
        for field in RETRIEVAL_FIELDS
    }


def _queue(raw) -> dict[str, int]:
    return _counter(raw)


def _observability(raw) -> dict:
    item = raw if isinstance(raw, dict) else {}
    queues = item.get('queues')
    thresholds = item.get('alert_thresholds')
    sources = item.get('sources')
    alerts = []
    for alert in item.get('alerts') or []:
        if not isinstance(alert, dict):
            continue
        alerts.append({
            'code': _key(alert.get('code')),
            'severity': _key(alert.get('severity')),
            'kind': _key(alert.get('kind')),
            'value': _int(alert.get('value')),
            'threshold': _int(alert.get('threshold')),
            'message': str(alert.get('message') or '')[:200],
        })
    return {
        'observed_at': str(item.get('observed_at') or ''),
        'sources': (
            {_key(name): str(value or '')[:64] for name, value in sources.items()}
            if isinstance(sources, dict) else {}
        ),
        'queues': (
            {_key(name): _queue(value) for name, value in queues.items()}
            if isinstance(queues, dict) else {}
        ),
        'alerts': alerts,
        'alert_thresholds': _counter(thresholds),
    }


def _probe_status(raw) -> dict:
    item = raw if isinstance(raw, dict) else {}
    return {
        'status': _key(item.get('status') or 'UNAVAILABLE'),
        'error_class': _key(item.get('error_class')),
        'probe': _key(item.get('probe')),
    }


def _relation_stats(raw) -> dict:
    item = raw if isinstance(raw, dict) else {}
    tables = []
    rows = item.get('tables')
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        table = {}
        for field in DB_TABLE_FIELDS:
            value = row.get(field)
            if field == 'planner_estimated_rows':
                table[field] = round(_float(value), 2)
            elif field == 'dead_to_live_ratio':
                table[field] = _float(value)
            elif field in {'table', 'status', 'vacuum_signal', 'error_class', 'probe'}:
                table[field] = _key(value)
            else:
                table[field] = _int(value)
        tables.append(table)
        if len(tables) >= MAX_DB_TABLES:
            break
    return {
        **_probe_status(item),
        'backend': _key(item.get('backend')),
        'read_only': bool(item.get('read_only')),
        'tables': tables,
    }


def _cache_stats(raw) -> dict:
    item = raw if isinstance(raw, dict) else {}
    return {
        **_probe_status(item),
        'scope': _key(item.get('scope')),
        'hits': _int(item.get('hits')),
        'reads': _int(item.get('reads')),
        'hit_rate': _float(item.get('hit_rate')),
    }


def _slow_queries(raw) -> dict:
    item = raw if isinstance(raw, dict) else {}
    queries = []
    rows = item.get('queries')
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        query = {}
        for field in DB_QUERY_FIELDS:
            value = row.get(field)
            if field == 'query_id':
                query[field] = _key(value)
            elif field.endswith('_ms'):
                query[field] = round(_float(value), 3)
            else:
                query[field] = _int(value)
        queries.append(query)
        if len(queries) >= MAX_DB_QUERIES:
            break
    return {
        **_probe_status(item),
        'extension': _key(item.get('extension')),
        'extension_status': _key(item.get('extension_status')),
        'extension_error_class': _key(item.get('extension_error_class')),
        'threshold_ms': round(_float(item.get('threshold_ms')), 3),
        'sample_size': _int(item.get('sample_size')),
        'slow_query_count': _int(item.get('slow_query_count')),
        'max_active_ms': round(_float(item.get('max_active_ms')), 3),
        'query_text_included': bool(item.get('query_text_included')),
        'queries': queries,
    }


def _capacity(raw) -> dict:
    item = raw if isinstance(raw, dict) else {}
    return {
        **_probe_status(item),
        'scope': _key(item.get('scope')),
        'database_bytes': _int(item.get('database_bytes')),
        'budget_bytes': _int(item.get('budget_bytes')),
        'usage_ratio': _float(item.get('usage_ratio')),
        'budget_source': _key(item.get('budget_source')),
        'synthetic_rows_inserted': bool(item.get('synthetic_rows_inserted')),
    }


def _database(raw) -> dict:
    item = raw if isinstance(raw, dict) else {}
    redaction = item.get('redaction')
    redaction = redaction if isinstance(redaction, dict) else {}
    return {
        'backend': _key(item.get('backend') or 'postgresql'),
        'status': _key(item.get('status') or 'UNAVAILABLE'),
        'read_only': bool(item.get('read_only')),
        'production_authority': _key(item.get('production_authority')),
        'relation_stats': _relation_stats(item.get('relation_stats')),
        'cache': _cache_stats(item.get('cache')),
        'slow_queries': _slow_queries(item.get('slow_queries')),
        'capacity': _capacity(item.get('capacity')),
        'redaction': {
            field: bool(redaction.get(field)) for field in DB_REDACTION_FIELDS
        },
    }


def project(raw) -> dict:
    """把引擎快照投影为页面可直接消费的固定结构。"""
    payload = raw if isinstance(raw, dict) else {}
    jobs = payload.get('jobs') if isinstance(payload.get('jobs'), dict) else {}
    queues = jobs.get('queues')
    cache = payload.get('cache') if isinstance(payload.get('cache'), dict) else {}
    return {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'requests': _counter(payload.get('requests')),
        'by_scene': _nested(payload.get('by_scene'), SCENE_FIELDS),
        'providers': _nested(payload.get('providers'), PROVIDER_FIELDS),
        'limits': _counter(payload.get('limits')),
        'fallbacks': _counter(payload.get('fallbacks')),
        'intent': _counter(payload.get('intent')),
        'retrieval': _retrieval(payload.get('retrieval')),
        'clarification': _counter(payload.get('clarification')),
        'tools': _counter(payload.get('tools')),
        'agents': _counter(payload.get('agents')),
        'cache': {
            'hits': _int(cache.get('hits')),
            'misses': _int(cache.get('misses')),
        },
        'jobs': {
            'events': _counter(jobs.get('events')),
            'queues': (
                {_key(name): _queue(value) for name, value in queues.items()}
                if isinstance(queues, dict) else {}
            ),
        },
        'database': _database(payload.get('database')),
    }


def snapshot() -> dict:
    """读取引擎内存指标并合并队列观测；只读、不触达模型。"""
    from netops.engine.ai.services import job_observability
    from netops.engine.ai.services.metrics import ai_metrics

    from netops.engine.ai.services.database_observability import (
        snapshot as database_snapshot,
    )

    payload = project(ai_metrics.snapshot())
    observability = _observability(job_observability.snapshot())
    payload['jobs']['observability'] = observability
    payload['database'] = _database(database_snapshot())
    return payload
