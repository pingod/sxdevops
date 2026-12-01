"""自定义报表：数据集目录、定义 CRUD、运行取数与 CSV/JSON 导出。

数据集与列全部由服务端白名单固定，定义只保存列名与筛选值；取数时只拼接
白名单标识符，所有筛选值走参数绑定。单次运行最多返回 5000 行。
"""
from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime, timedelta, timezone

from netops.core.db import engine_connection

MAX_ROWS = 5000
MAX_NAME_LENGTH = 80
MAX_DESCRIPTION_LENGTH = 200
MAX_KEYWORD_LENGTH = 120
FORMATS = ('csv', 'json')

DATASETS = {
    'devices': {
        'label': '网络设备',
        'table': 'devices',
        'columns': {
            'hostname': {'label': '主机名', 'type': 'text'},
            'ip_address': {'label': '管理 IP', 'type': 'text'},
            'platform': {'label': '平台', 'type': 'text'},
            'status': {'label': '状态', 'type': 'text'},
            'model': {'label': '型号', 'type': 'text'},
            'site': {'label': '站点', 'type': 'text'},
            'role': {'label': '角色', 'type': 'text'},
            'cpu_usage': {'label': 'CPU %', 'type': 'number'},
            'memory_usage': {'label': '内存 %', 'type': 'number'},
            'uptime': {'label': '运行时长', 'type': 'text'},
        },
        'default_columns': ['hostname', 'ip_address', 'platform', 'status', 'cpu_usage', 'memory_usage'],
        'filters': {
            'keyword': {'label': '关键词', 'type': 'text', 'placeholder': '主机名 / 管理 IP / 型号'},
            'status': {'label': '状态', 'type': 'text', 'placeholder': '如 online'},
            'platform': {'label': '平台', 'type': 'text', 'placeholder': '模糊匹配'},
        },
    },
    'alerts': {
        'label': '告警事件',
        'table': 'alert_events',
        'columns': {
            'created_at': {'label': '发生时间', 'type': 'text'},
            'severity': {'label': '级别', 'type': 'text'},
            'workflow_status': {'label': '处理状态', 'type': 'text'},
            'title': {'label': '标题', 'type': 'text'},
            'device_id': {'label': '设备 ID', 'type': 'text'},
            'interface_name': {'label': '接口', 'type': 'text'},
            'resolved_at': {'label': '恢复时间', 'type': 'text'},
            'resolve_type': {'label': '恢复方式', 'type': 'text'},
        },
        'default_columns': ['created_at', 'severity', 'workflow_status', 'title', 'device_id', 'resolved_at'],
        'filters': {
            'keyword': {'label': '标题关键词', 'type': 'text', 'placeholder': '模糊匹配告警标题'},
            'severity': {'label': '级别', 'type': 'enum', 'options': ['critical', 'major', 'warning', 'minor', 'info']},
            'days': {'label': '最近天数', 'type': 'number', 'default': 7, 'min': 1, 'max': 365},
        },
    },
    'changes': {
        'label': '变更工单',
        'table': 'change_orders',
        'columns': {
            'order_number': {'label': '工单号', 'type': 'text'},
            'title': {'label': '标题', 'type': 'text'},
            'order_type': {'label': '类型', 'type': 'text'},
            'status': {'label': '状态', 'type': 'text'},
            'priority': {'label': '优先级', 'type': 'text'},
            'risk_level': {'label': '风险等级', 'type': 'text'},
            'requester_username': {'label': '申请人', 'type': 'text'},
            'scheduled_start': {'label': '计划开始', 'type': 'text'},
            'created_at': {'label': '创建时间', 'type': 'text'},
        },
        'default_columns': ['order_number', 'title', 'status', 'priority', 'risk_level', 'requester_username', 'created_at'],
        'filters': {
            'keyword': {'label': '关键词', 'type': 'text', 'placeholder': '工单号 / 标题'},
            'status': {'label': '状态', 'type': 'text', 'placeholder': '如 approved'},
            'days': {'label': '最近天数', 'type': 'number', 'default': 30, 'min': 1, 'max': 365},
        },
    },
    'capacity': {
        'label': '容量快照',
        'table': 'capacity_plan_snapshots',
        'columns': {
            'snapshot_date': {'label': '快照日期', 'type': 'text'},
            'source': {'label': '来源', 'type': 'text'},
            'total_devices': {'label': '设备数', 'type': 'number'},
            'avg_cpu': {'label': '平均 CPU %', 'type': 'number'},
            'avg_memory': {'label': '平均内存 %', 'type': 'number'},
            'high_cpu_count': {'label': '高 CPU 设备数', 'type': 'number'},
            'high_memory_count': {'label': '高内存设备数', 'type': 'number'},
            'risk_device_count': {'label': '风险设备数', 'type': 'number'},
            'critical_risk_count': {'label': '严重风险数', 'type': 'number'},
            'warning_risk_count': {'label': '警告风险数', 'type': 'number'},
        },
        'default_columns': [
            'snapshot_date', 'source', 'total_devices', 'avg_cpu', 'avg_memory',
            'risk_device_count', 'critical_risk_count',
        ],
        'filters': {
            'days': {'label': '最近天数', 'type': 'number', 'default': 30, 'min': 1, 'max': 365},
            'source': {'label': '来源', 'type': 'enum', 'options': ['manual', 'scheduled']},
        },
    },
}


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_json(value, fallback):
    try:
        parsed = json.loads(value or '')
    except (TypeError, ValueError):
        return fallback
    return parsed if isinstance(parsed, type(fallback)) else fallback


def catalog():
    datasets = []
    for key, spec in DATASETS.items():
        datasets.append({
            'key': key,
            'label': spec['label'],
            'columns': [
                {'key': name, 'label': meta['label'], 'type': meta['type']}
                for name, meta in spec['columns'].items()
            ],
            'default_columns': list(spec['default_columns']),
            'filters': [
                {'key': name, **meta}
                for name, meta in spec['filters'].items()
            ],
        })
    return {'datasets': datasets, 'max_rows': MAX_ROWS}


def _normalize_filters(dataset, raw):
    spec = DATASETS[dataset]['filters']
    data = raw if isinstance(raw, dict) else {}
    unknown = [key for key in data if key not in spec]
    if unknown:
        raise ValueError(f'不支持的筛选条件：{unknown[0]}')
    filters = {}
    for key, meta in spec.items():
        value = data.get(key)
        if meta['type'] == 'number':
            if value in (None, ''):
                if 'default' in meta:
                    filters[key] = int(meta['default'])
                continue
            try:
                number = int(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f'筛选条件 {key} 必须是整数') from exc
            low, high = int(meta.get('min', 1)), int(meta.get('max', 365))
            filters[key] = max(low, min(number, high))
            continue
        text = str(value or '').strip()
        if not text:
            continue
        if meta['type'] == 'enum':
            if text not in meta['options']:
                raise ValueError(f'筛选值无效：{key}')
            filters[key] = text
            continue
        filters[key] = text[:MAX_KEYWORD_LENGTH]
    return filters


def _normalize_columns(dataset, raw):
    spec = DATASETS[dataset]
    if raw is None:
        return list(spec['default_columns'])
    if not isinstance(raw, list):
        raise ValueError('报表列必须为数组')
    columns = []
    for item in raw:
        name = str(item or '').strip()
        if name not in spec['columns']:
            raise ValueError(f'报表列无效：{name}')
        if name not in columns:
            columns.append(name)
    return columns or list(spec['default_columns'])


def normalize_payload(data, *, partial=None):
    data = data if isinstance(data, dict) else {}
    merged = dict(partial or {})
    merged.update(data)
    name = str(merged.get('name') or '').strip()
    if not name:
        raise ValueError('报表名称不能为空')
    if len(name) > MAX_NAME_LENGTH:
        raise ValueError(f'报表名称不能超过 {MAX_NAME_LENGTH} 个字符')
    dataset = str(merged.get('dataset') or 'devices').strip()
    if dataset not in DATASETS:
        raise ValueError('报表数据集无效')
    description = str(merged.get('description') or '').strip()
    if len(description) > MAX_DESCRIPTION_LENGTH:
        raise ValueError(f'报表说明不能超过 {MAX_DESCRIPTION_LENGTH} 个字符')
    return {
        'name': name,
        'description': description,
        'dataset': dataset,
        'columns': _normalize_columns(dataset, merged.get('columns')),
        'filters': _normalize_filters(dataset, merged.get('filters')),
        'shared': bool(merged.get('shared')),
    }


def _definition_row(row):
    item = dict(row)
    item['columns'] = _parse_json(item.pop('columns_json', '[]'), [])
    item['filters'] = _parse_json(item.pop('filters_json', '{}'), {})
    item['shared'] = bool(item.get('shared'))
    spec = DATASETS.get(item.get('dataset')) or {}
    item['dataset_label'] = spec.get('label') or item.get('dataset') or ''
    item['column_specs'] = [
        {
            'key': key,
            'label': (spec.get('columns', {}).get(key) or {}).get('label', key),
            'type': (spec.get('columns', {}).get(key) or {}).get('type', 'text'),
        }
        for key in item['columns']
    ]
    return item


def list_definitions():
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT * FROM netops_custom_reports ORDER BY updated_at DESC, created_at DESC'
        ).fetchall()
    return {'items': [_definition_row(row) for row in rows], 'total': len(rows)}


def get_definition(report_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT * FROM netops_custom_reports WHERE id = ?', (str(report_id),)
        ).fetchone()
    if not row:
        raise LookupError('自定义报表不存在')
    return _definition_row(row)


def create_definition(data, *, owner_id=''):
    payload = normalize_payload(data)
    now = _now()
    report_id = f'cr_{uuid.uuid4().hex[:16]}'
    with engine_connection() as conn:
        conn.execute(
            'INSERT INTO netops_custom_reports '
            '(id, name, description, dataset, columns_json, filters_json, owner_id, shared, '
            'created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (
                report_id, payload['name'], payload['description'], payload['dataset'],
                json.dumps(payload['columns'], ensure_ascii=False),
                json.dumps(payload['filters'], ensure_ascii=False),
                str(owner_id or ''), int(payload['shared']), now, now,
            ),
        )
        conn.commit()
    return get_definition(report_id)


def update_definition(report_id, data):
    existing = get_definition(report_id)
    payload = normalize_payload(data, partial=existing)
    with engine_connection() as conn:
        conn.execute(
            'UPDATE netops_custom_reports SET name = ?, description = ?, dataset = ?, '
            'columns_json = ?, filters_json = ?, shared = ?, updated_at = ? WHERE id = ?',
            (
                payload['name'], payload['description'], payload['dataset'],
                json.dumps(payload['columns'], ensure_ascii=False),
                json.dumps(payload['filters'], ensure_ascii=False),
                int(payload['shared']), _now(), str(report_id),
            ),
        )
        conn.commit()
    return get_definition(report_id)


def delete_definition(report_id):
    get_definition(report_id)
    with engine_connection() as conn:
        conn.execute('DELETE FROM netops_custom_reports WHERE id = ?', (str(report_id),))
        conn.commit()
    return {'id': str(report_id), 'deleted': True}


def _query_devices(conn, columns, filters):
    clauses, params = [], []
    if filters.get('status'):
        clauses.append('status = ?')
        params.append(filters['status'])
    if filters.get('platform'):
        clauses.append('platform LIKE ?')
        params.append(f'%{filters["platform"]}%')
    if filters.get('keyword'):
        like = f'%{filters["keyword"]}%'
        clauses.append('(hostname LIKE ? OR ip_address LIKE ? OR model LIKE ?)')
        params.extend([like, like, like])
    sql = f'SELECT {", ".join(columns)} FROM devices'
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    sql += ' ORDER BY hostname LIMIT ?'
    rows = conn.execute(sql, tuple([*params, MAX_ROWS + 1])).fetchall()
    return [dict(row) for row in rows]


def _query_alerts(conn, columns, filters):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=filters.get('days') or 7)).isoformat()
    clauses, params = ['created_at >= ?'], [cutoff]
    if filters.get('severity'):
        clauses.append('severity = ?')
        params.append(filters['severity'])
    if filters.get('keyword'):
        clauses.append('title LIKE ?')
        params.append(f'%{filters["keyword"]}%')
    sql = (
        f'SELECT {", ".join(columns)} FROM alert_events WHERE '
        + ' AND '.join(clauses)
        + ' ORDER BY created_at DESC LIMIT ?'
    )
    rows = conn.execute(sql, tuple([*params, MAX_ROWS + 1])).fetchall()
    return [dict(row) for row in rows]


def _query_changes(conn, columns, filters):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=filters.get('days') or 30)).isoformat()
    clauses, params = ['created_at >= ?'], [cutoff]
    if filters.get('status'):
        clauses.append('status = ?')
        params.append(filters['status'])
    if filters.get('keyword'):
        like = f'%{filters["keyword"]}%'
        clauses.append('(order_number LIKE ? OR title LIKE ?)')
        params.extend([like, like])
    sql = (
        f'SELECT {", ".join(columns)} FROM change_orders WHERE '
        + ' AND '.join(clauses)
        + ' ORDER BY created_at DESC LIMIT ?'
    )
    rows = conn.execute(sql, tuple([*params, MAX_ROWS + 1])).fetchall()
    return [dict(row) for row in rows]


def _query_capacity(conn, columns, filters):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=filters.get('days') or 30)).isoformat()
    clauses, params = ['captured_at >= ?'], [cutoff]
    if filters.get('source'):
        clauses.append('source = ?')
        params.append(filters['source'])
    sql = (
        'SELECT snapshot_date, source, summary_json FROM capacity_plan_snapshots WHERE '
        + ' AND '.join(clauses)
        + ' ORDER BY snapshot_date DESC, captured_at DESC LIMIT ?'
    )
    rows = conn.execute(sql, tuple([*params, MAX_ROWS + 1])).fetchall()
    items = []
    for row in rows:
        source_row = dict(row)
        summary = _parse_json(source_row.get('summary_json'), {})
        record = {
            'snapshot_date': source_row.get('snapshot_date'),
            'source': source_row.get('source'),
        }
        record.update({key: summary.get(key) for key in columns if key in summary})
        items.append({key: record.get(key) for key in columns})
    return items


_QUERY_BUILDERS = {
    'devices': _query_devices,
    'alerts': _query_alerts,
    'changes': _query_changes,
    'capacity': _query_capacity,
}


def run_definition(report_id):
    definition = get_definition(report_id)
    dataset = definition['dataset']
    columns = definition['columns']
    with engine_connection() as conn:
        items = _QUERY_BUILDERS[dataset](conn, columns, definition['filters'])
    truncated = len(items) > MAX_ROWS
    items = items[:MAX_ROWS]
    return {
        'definition': definition,
        'columns': [
            {
                'key': key,
                'label': (DATASETS[dataset]['columns'].get(key) or {}).get('label', key),
                'type': (DATASETS[dataset]['columns'].get(key) or {}).get('type', 'text'),
            }
            for key in columns
        ],
        'items': items,
        'total': len(items),
        'limit': MAX_ROWS,
        'truncated': truncated,
        'generated_at': _now(),
    }


def _safe_cell(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@')):
        return f"'{value}"
    return '' if value is None else value


def export_definition(report_id, fmt='csv'):
    fmt = str(fmt or 'csv').strip().lower()
    if fmt not in FORMATS:
        raise ValueError('导出格式仅支持 csv 或 json')
    payload = run_definition(report_id)
    if fmt == 'json':
        content = json.dumps(payload, ensure_ascii=False, indent=2).encode('utf-8')
        return {
            'content': content,
            'content_type': 'application/json; charset=utf-8',
            'filename': f'custom-report-{datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")}.json',
        }
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\r\n')
    writer.writerow([_safe_cell(column['label']) for column in payload['columns']])
    for item in payload['items']:
        writer.writerow([_safe_cell(item.get(column['key'])) for column in payload['columns']])
    return {
        'content': ('\ufeff' + buffer.getvalue()).encode('utf-8'),
        'content_type': 'text/csv; charset=utf-8',
        'filename': f'custom-report-{datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")}.csv',
    }