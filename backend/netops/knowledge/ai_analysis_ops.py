"""AI 分析、用量与审计的适配层。

引擎侧四类分析服务（命令解释、配置解析、配置 Diff、告警分析）都是 ``async``
函数并接收 Pydantic 请求对象；这里负责参数收敛、异步桥接与响应转换。
用量读 ``ai_usage_daily``，审计读 ``ai_outbound_audits``（出向决策）与
``audit_events``（AI 相关变更），均为只读。
"""
from __future__ import annotations

import asyncio
import importlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

ANALYSIS_KINDS = ('command', 'config', 'diff', 'alarm')
ANALYSIS_SERVICES = {
    'command': ('netops.engine.ai.services.command_analysis', 'command_analysis_service'),
    'config': ('netops.engine.ai.services.config_analysis', 'config_analysis_service'),
    'diff': ('netops.engine.ai.services.diff_analysis', 'diff_analysis_service'),
    'alarm': ('netops.engine.ai.services.alarm_analysis', 'alarm_analysis_service'),
}
MAX_TITLE = 2000
MAX_BODY = 200000
MAX_IDENT = 128
DEFAULT_DAYS = 7
MAX_DAYS = 90
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 200
AUDIT_SOURCES = ('outbound', 'events')
AUDIT_EVENT_TARGETS = ('ai_prompt', 'ai_document', 'ai_provider', 'ai_model')
AUDIT_EVENT_CATEGORIES = ('ai', 'knowledge_document')

OUTBOUND_COLUMNS = (
    'id', 'request_id', 'scene', 'provider_type', 'model_code', 'decision',
    'max_data_level', 'status', 'error_code', 'input_tokens', 'output_tokens',
    'payload_bytes', 'created_at',
)
EVENT_COLUMNS = (
    'id', 'event_type', 'category', 'severity', 'status', 'actor_username',
    'target_type', 'target_id', 'target_name', 'summary', 'created_at',
)


def _run_async(coroutine):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coroutine).result()


def _required(data, field, limit=MAX_BODY):
    text = str(data.get(field) or '').strip()
    if not text:
        raise ValueError(f'{field} 不能为空')
    if len(text) > limit:
        raise ValueError(f'{field} 长度不能超过 {limit} 字符')
    return text


def _optional(data, field, limit=MAX_IDENT):
    text = str(data.get(field) or '').strip()
    if len(text) > limit:
        raise ValueError(f'{field} 长度不能超过 {limit} 字符')
    return text or None


def _context(value):
    if value in (None, ''):
        return None
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError) as exc:
            raise ValueError('context_data 必须是 JSON 对象') from exc
        if not isinstance(parsed, dict):
            raise ValueError('context_data 必须是 JSON 对象')
        return parsed
    raise ValueError('context_data 必须是 JSON 对象')


def _schema(kind):
    from netops.engine.ai.schemas.analysis import (
        AlarmAnalysisRequest,
        CommandAnalysisRequest,
        ConfigAnalysisRequest,
        DiffAnalysisRequest,
    )

    return {
        'command': CommandAnalysisRequest,
        'config': ConfigAnalysisRequest,
        'diff': DiffAnalysisRequest,
        'alarm': AlarmAnalysisRequest,
    }[kind]


def _service(kind):
    module_name, attribute = ANALYSIS_SERVICES[kind]
    return getattr(importlib.import_module(module_name), attribute)


def build_request(kind, data):
    """按分析类型构造引擎请求对象；非法参数抛 ``ValueError``。"""
    if kind not in ANALYSIS_KINDS:
        raise LookupError(f'AI 分析类型不存在：{kind}')
    data = data if isinstance(data, dict) else {}
    common = {
        'device_id': _optional(data, 'device_id'),
        'vendor': _optional(data, 'vendor'),
        'platform': _optional(data, 'platform'),
    }
    if kind == 'command':
        payload = {
            'command': _required(data, 'command', MAX_TITLE),
            'output': _required(data, 'output'),
            **common,
        }
    elif kind == 'config':
        payload = {'config_text': _required(data, 'config_text'), **common}
    elif kind == 'diff':
        payload = {'diff_text': _required(data, 'diff_text'), **common}
    else:
        payload = {
            'alarm_id': _optional(data, 'alarm_id'),
            'device_id': common['device_id'],
            'alarm_title': _required(data, 'alarm_title', MAX_TITLE),
            'severity': _required(data, 'severity', 64),
            'fingerprint': _optional(data, 'fingerprint'),
            'raw_content': str(data.get('raw_content') or '') or None,
            'context_data': _context(data.get('context_data')),
        }
    return _schema(kind)(**payload)


def _model_dump(value):
    if hasattr(value, 'model_dump'):
        return value.model_dump()
    if hasattr(value, 'dict'):
        return value.dict()
    return value


def analyze(kind, data, user=None):
    """运行一次 AI 分析；调用方需先确认 AI 已启用。"""
    request = build_request(kind, data)
    user = user or {}
    roles = [user.get('role')] if user.get('role') else None
    coroutine = _service(kind).analyze(
        request,
        user_id=str(user.get('id') or '') or None,
        tenant_id=str(user.get('tenant_id') or '') or None,
        roles=roles,
    )
    return _model_dump(_run_async(coroutine))


def _int_param(value, label, default, minimum, maximum):
    if value in (None, ''):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{label} 必须是整数') from exc
    if number < minimum or number > maximum:
        raise ValueError(f'{label} 必须在 {minimum}–{maximum} 之间')
    return number


def normalize_days(value):
    return _int_param(value, 'days', DEFAULT_DAYS, 1, MAX_DAYS)


_days = normalize_days


def _cutoff(days):
    return (
        datetime.now(timezone.utc).date() - timedelta(days=days - 1)
    ).isoformat()


def _row_dict(row, columns):
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        data = {key: row[key] for key in row.keys()}
    else:
        data = dict(zip(columns, row))
    return {key: data.get(key) for key in columns}


def _count(row):
    if row is None:
        return 0
    data = dict(row) if hasattr(row, 'keys') else {'cnt': row[0]}
    return int(data.get('cnt') or 0)


def usage_summary(conn, days=DEFAULT_DAYS):
    """按天与按场景聚合 ``ai_usage_daily``。"""
    cutoff = _cutoff(days)
    date_rows = conn.execute(
        '''SELECT date,
                  COALESCE(SUM(requests), 0) AS requests,
                  COALESCE(SUM(input_tokens), 0) AS input_tokens,
                  COALESCE(SUM(output_tokens), 0) AS output_tokens,
                  COALESCE(SUM(estimated_cost), 0) AS estimated_cost,
                  COALESCE(SUM(success_count), 0) AS success_count,
                  COALESCE(SUM(error_count), 0) AS error_count
             FROM ai_usage_daily
            WHERE date >= ?
            GROUP BY date
            ORDER BY date ASC''',
        (cutoff,),
    ).fetchall()
    columns = (
        'date', 'requests', 'input_tokens', 'output_tokens', 'estimated_cost',
        'success_count', 'error_count',
    )
    by_date = []
    totals = {
        'requests': 0, 'input_tokens': 0, 'output_tokens': 0,
        'estimated_cost': 0.0, 'success_count': 0, 'error_count': 0,
    }
    for row in date_rows:
        item = _row_dict(row, columns)
        item['requests'] = int(item.get('requests') or 0)
        item['input_tokens'] = int(item.get('input_tokens') or 0)
        item['output_tokens'] = int(item.get('output_tokens') or 0)
        item['estimated_cost'] = round(float(item.get('estimated_cost') or 0), 6)
        item['success_count'] = int(item.get('success_count') or 0)
        item['error_count'] = int(item.get('error_count') or 0)
        by_date.append(item)
        for key in ('requests', 'input_tokens', 'output_tokens', 'success_count', 'error_count'):
            totals[key] += item[key]
        totals['estimated_cost'] += item['estimated_cost']

    scene_rows = conn.execute(
        '''SELECT scene,
                  COALESCE(SUM(requests), 0) AS requests,
                  COALESCE(SUM(input_tokens), 0) AS input_tokens,
                  COALESCE(SUM(output_tokens), 0) AS output_tokens,
                  COALESCE(SUM(estimated_cost), 0) AS estimated_cost
             FROM ai_usage_daily
            WHERE date >= ?
            GROUP BY scene
            ORDER BY requests DESC, scene ASC''',
        (cutoff,),
    ).fetchall()
    scene_columns = (
        'scene', 'requests', 'input_tokens', 'output_tokens', 'estimated_cost',
    )
    by_scene = []
    for row in scene_rows:
        item = _row_dict(row, scene_columns)
        item['requests'] = int(item.get('requests') or 0)
        item['input_tokens'] = int(item.get('input_tokens') or 0)
        item['output_tokens'] = int(item.get('output_tokens') or 0)
        item['estimated_cost'] = round(float(item.get('estimated_cost') or 0), 6)
        by_scene.append(item)
    totals['estimated_cost'] = round(totals['estimated_cost'], 6)
    return {
        'days': days,
        'cutoff': cutoff,
        'totals': totals,
        'by_date': by_date,
        'by_scene': by_scene,
    }


def normalize_audit_filters(params):
    params = params or {}
    source = str(params.get('source') or 'outbound').strip().lower()
    if source not in AUDIT_SOURCES:
        raise ValueError('source 仅支持 outbound、events')
    return {
        'source': source,
        'days': _days(params.get('days')),
        'scene': str(params.get('scene') or '').strip()[:64],
        'decision': str(params.get('decision') or '').strip()[:64],
        'status': str(params.get('status') or '').strip()[:64],
        'page': _int_param(params.get('page'), 'page', 1, 1, 10_000_000),
        'page_size': _int_param(
            params.get('page_size'), 'page_size', DEFAULT_PAGE_SIZE, 1, MAX_PAGE_SIZE,
        ),
    }


def list_outbound_audit(conn, filters):
    conditions = ['created_at >= ?']
    params = [_cutoff(filters['days'])]
    for field in ('scene', 'decision', 'status'):
        if filters.get(field):
            conditions.append(f'{field} = ?')
            params.append(filters[field])
    where = ' AND '.join(conditions)
    total = _count(conn.execute(
        f'SELECT COUNT(*) AS cnt FROM ai_outbound_audits WHERE {where}', params,
    ).fetchone())
    offset = (filters['page'] - 1) * filters['page_size']
    rows = conn.execute(
        f"SELECT {', '.join(OUTBOUND_COLUMNS)} FROM ai_outbound_audits "
        f'WHERE {where} ORDER BY created_at DESC LIMIT ? OFFSET ?',
        params + [filters['page_size'], offset],
    ).fetchall()
    items = [_row_dict(row, OUTBOUND_COLUMNS) for row in rows]
    return {
        'source': 'outbound',
        'items': items,
        'total': total,
        'page': filters['page'],
        'page_size': filters['page_size'],
        'total_pages': max(1, -(-total // filters['page_size'])),
    }


def list_event_audit(conn, filters):
    placeholders = ', '.join('?' for _ in AUDIT_EVENT_TARGETS)
    category_placeholders = ', '.join('?' for _ in AUDIT_EVENT_CATEGORIES)
    conditions = [
        f"(target_type IN ({placeholders}) OR category IN ({category_placeholders}))",
        'created_at >= ?',
    ]
    params = [*AUDIT_EVENT_TARGETS, *AUDIT_EVENT_CATEGORIES, _cutoff(filters['days'])]
    if filters['status']:
        conditions.append('status = ?')
        params.append(filters['status'])
    where = ' AND '.join(conditions)
    total = _count(conn.execute(
        f'SELECT COUNT(*) AS cnt FROM audit_events WHERE {where}', params,
    ).fetchone())
    offset = (filters['page'] - 1) * filters['page_size']
    rows = conn.execute(
        f"SELECT {', '.join(EVENT_COLUMNS)} FROM audit_events "
        f'WHERE {where} ORDER BY created_at DESC LIMIT ? OFFSET ?',
        params + [filters['page_size'], offset],
    ).fetchall()
    items = [_row_dict(row, EVENT_COLUMNS) for row in rows]
    return {
        'source': 'events',
        'items': items,
        'total': total,
        'page': filters['page'],
        'page_size': filters['page_size'],
        'total_pages': max(1, -(-total // filters['page_size'])),
    }


def list_audit(conn, filters):
    if filters['source'] == 'events':
        return list_event_audit(conn, filters)
    return list_outbound_audit(conn, filters)
