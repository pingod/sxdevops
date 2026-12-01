"""知识检索轨迹只读视图。

检索轨迹保存在产生检索的 worker 进程内（有界队列，最多 200 条），入库前已按
白名单投影为元数据：只有哈希、计数与打分，不含原始查询、原始分块或凭据。
这里只做参数校验与读取，不落库、不发起检索，也不跨进程汇总。
"""
from __future__ import annotations

MAX_LIMIT = 200
DEFAULT_LIMIT = 50
TRACE_STATUSES = ('all', 'hit', 'no_match', 'clarification_required', 'not_run')


def _store():
    from netops.engine.ai.services import retrieval_trace_store

    return retrieval_trace_store


def _text(value, limit):
    return str(value or '').strip()[:limit]


def _limit(params):
    params = params if isinstance(params, dict) else {}
    raw = params.get('limit')
    if raw in (None, ''):
        return DEFAULT_LIMIT
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是整数。') from None
    if value < 1 or value > MAX_LIMIT:
        raise ValueError(f'limit 必须在 1 到 {MAX_LIMIT} 之间。')
    return value


def _status(params):
    params = params if isinstance(params, dict) else {}
    status = _text(params.get('status'), 32).lower() or 'all'
    if status not in TRACE_STATUSES:
        raise ValueError(
            'status 仅支持：' + '、'.join(TRACE_STATUSES) + '。'
        )
    return status


def list_traces(params):
    limit = _limit(params)
    status = _status(params)
    items = _store().list_retrieval_traces(
        tenant_id=None, limit=limit, status=status,
    )
    return {
        'items': items,
        'total': len(items),
        'limit': limit,
        'status': status,
        'redacted': True,
    }


def get_trace(trace_id):
    trace_id = str(trace_id or '').strip()
    if not 3 <= len(trace_id) <= 64:
        raise ValueError('检索轨迹标识长度需在 3 到 64 个字符之间。')
    item = _store().get_retrieval_trace(tenant_id=None, trace_id=trace_id)
    if item is None:
        raise LookupError('检索轨迹不存在。')
    return item