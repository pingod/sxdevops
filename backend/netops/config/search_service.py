"""Wave 2 配置全文搜索：查询、建议、索引、最近与保存的搜索。"""
from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime, timezone


def _search_engine():
    from netops.engine.services.config_search_service import (
        SEARCH_SCOPES,
        SEARCH_TYPES,
        index_status,
        rebuild_index,
        search_configurations,
        search_suggestions,
    )

    return {
        'SEARCH_SCOPES': SEARCH_SCOPES,
        'SEARCH_TYPES': SEARCH_TYPES,
        'index_status': index_status,
        'rebuild_index': rebuild_index,
        'search_configurations': search_configurations,
        'search_suggestions': search_suggestions,
    }


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def validate_options(search_type, scope):
    engine = _search_engine()
    normalized_type = str(search_type or 'AUTO').upper()
    normalized_scope = str(scope or 'LATEST_VALID_RUNNING').upper()
    if normalized_type not in engine['SEARCH_TYPES']:
        raise ValueError('不支持的搜索类型')
    if normalized_scope not in engine['SEARCH_SCOPES']:
        raise ValueError('不支持的搜索作用域')
    return normalized_type, normalized_scope


def query(payload, actor='', is_admin=False):
    search_type, scope = validate_options(
        payload.get('search_type'), payload.get('scope'),
    )
    if search_type == 'REGEX' and not is_admin:
        raise PermissionError('正则配置搜索仅管理员可用')
    include_sensitive = bool(
        payload.get('include_sensitive')
        and payload.get('sensitive_confirmed')
        and str(payload.get('sensitive_reason') or '').strip()
        and is_admin
    )
    if payload.get('include_sensitive') and not include_sensitive:
        raise PermissionError('查看敏感原文需要管理员权限、二次确认和查看原因')
    filters = payload.get('filters') or {}
    if not isinstance(filters, dict):
        raise ValueError('filters 必须是对象')
    return _search_engine()['search_configurations'](
        query=str(payload.get('query') or ''),
        requested_type=search_type,
        scope=scope,
        filters=filters,
        page=max(1, int(payload.get('page') or 1)),
        page_size=max(1, min(int(payload.get('page_size') or 20), 100)),
        context_lines=max(0, min(int(payload.get('context_lines') or 2), 8)),
        include_sensitive=include_sensitive,
        actor_username=actor,
    )


def suggestions(keyword, limit=12):
    return _search_engine()['search_suggestions'](
        str(keyword or ''), max(1, min(int(limit or 12), 30)),
    )


def status():
    return _search_engine()['index_status']()


def rebuild(conn, limit=500, scope_type='all', scope_value='', actor=''):
    limit = max(1, min(int(limit or 500), 2000))
    if scope_type not in {'all', 'device', 'platform', 'parser_version'}:
        raise ValueError('scope_type 不合法')
    job_id = str(uuid.uuid4())
    now = _now()
    conn.execute(
        '''
        INSERT INTO config_search_index_jobs (
            id, scope_type, scope_value, parser_version, status,
            requested_by, created_at, started_at
        ) VALUES (?, ?, ?, 'ncm-search-v1', 'running', ?, ?, ?)
        ''',
        (job_id, scope_type, scope_value, actor, now, now),
    )
    conn.commit()
    try:
        result = _search_engine()['rebuild_index'](
            limit=limit, scope_type=scope_type, scope_value=scope_value,
        )
        conn.execute(
            '''
            UPDATE config_search_index_jobs
            SET status = 'completed', total_items = ?, completed_items = ?,
                failed_items = ?, completed_at = ?
            WHERE id = ?
            ''',
            (
                result['indexed_snapshots'] + result['failed_snapshots'],
                result['indexed_snapshots'], result['failed_snapshots'],
                _now(), job_id,
            ),
        )
        conn.commit()
        return {'job_id': job_id, 'status': 'completed', **result}
    except Exception as exc:
        conn.execute(
            '''UPDATE config_search_index_jobs
               SET status = 'failed', error_text = ?, completed_at = ?
               WHERE id = ?''',
            (str(exc)[:2000], _now(), job_id),
        )
        conn.commit()
        raise


DEVICE_MATCH_QUERY_MAX = 512

ASSOCIATION_ADDRESS_MAX = 128
ASSOCIATION_DEVICE_MAX = 120
ASSOCIATION_IPAM_LIMIT = 50
ASSOCIATION_TOPOLOGY_LIMIT = 100

INDEX_JOB_LIMIT = 100


EXPORT_FORMATS = ('csv', 'xlsx', 'json', 'markdown')
EXPORT_PAGE_SIZE = 100
EXPORT_COLUMNS = (
    '设备', '管理IP', '厂商', '平台', '站点', '快照时间',
    '对象类型', '对象名称', '匹配类型', '行号', '内容',
)


def _export_rows(payload):
    rows = []
    for result in payload.get('results') or []:
        for match in result.get('matches') or []:
            rows.append((
                result.get('hostname') or result.get('device_id') or '',
                result.get('ip_address') or '',
                result.get('vendor') or '',
                result.get('platform') or '',
                result.get('site') or '',
                result.get('snapshot_time') or '',
                match.get('object_type') or '',
                match.get('object_key') or '',
                match.get('match_reason') or '',
                int(match.get('line') or 0),
                match.get('content') or '',
            ))
    return rows


def _export_markdown(query, payload):
    interpretation = payload.get('interpretation') or {}
    summary = payload.get('summary') or {}
    lines = [
        '# 配置搜索结果',
        '',
        f'- 查询：`{query}`',
        f"- 类型：{interpretation.get('search_type') or ''}",
        f"- 作用域：{payload.get('scope') or ''}",
        f"- 命中设备：{summary.get('devices') or 0}",
        f"- 命中行：{summary.get('matches') or 0}",
        '',
    ]
    for result in payload.get('results') or []:
        name = result.get('hostname') or result.get('device_id') or ''
        lines.extend([
            f"## {name} ({result.get('ip_address') or '-'})",
            '',
            f"快照：{result.get('snapshot_time') or '-'}，命中 {result.get('total_matches') or 0} 行。",
            '',
            '```text',
        ])
        for match in result.get('matches') or []:
            lines.append(f"{int(match.get('line') or 0):>6}  {match.get('content') or ''}")
        lines.extend(['```', ''])
    return '\n'.join(lines)


def _export_xlsx(payload):
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = '配置搜索结果'
    sheet.append(list(EXPORT_COLUMNS))
    rows = _export_rows(payload)
    for row in rows:
        sheet.append(list(row))
    for column in sheet.columns:
        width = max(
            (len(str(cell.value or '')) for cell in column),
            default=0,
        )
        sheet.column_dimensions[column[0].column_letter].width = min(80, max(12, width + 2))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def export_search(payload, fmt, actor='', is_admin=False):
    """按格式导出配置搜索结果；只用查询结果，不写业务表。"""
    payload = payload if isinstance(payload, dict) else {}
    fmt = str(fmt or 'csv').strip().lower()
    if fmt not in EXPORT_FORMATS:
        raise ValueError('导出格式只支持 csv、xlsx、json 或 markdown。')
    query_text = str(payload.get('query') or '').strip()
    if not query_text:
        raise ValueError('查询条件不能为空。')
    search_type, scope = validate_options(
        payload.get('search_type'), payload.get('scope'),
    )
    if search_type == 'REGEX' and not is_admin:
        raise PermissionError('正则配置搜索仅管理员可用')
    filters = payload.get('filters') or {}
    if not isinstance(filters, dict):
        raise ValueError('filters 必须是对象')
    result = _search_engine()['search_configurations'](
        query=query_text,
        requested_type=search_type,
        scope=scope,
        filters=filters,
        page=1,
        page_size=EXPORT_PAGE_SIZE,
        context_lines=max(0, min(int(payload.get('context_lines') or 2), 8)),
        include_sensitive=False,
        actor_username=actor,
    )
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    if fmt == 'json':
        return {
            'format': fmt,
            'content': json.dumps(result, ensure_ascii=False, indent=2),
            'content_type': 'application/json; charset=utf-8',
            'filename': f'config_search_{stamp}.json',
        }
    if fmt == 'markdown':
        return {
            'format': fmt,
            'content': _export_markdown(query_text, result),
            'content_type': 'text/markdown; charset=utf-8',
            'filename': f'config_search_{stamp}.md',
        }
    if fmt == 'xlsx':
        return {
            'format': fmt,
            'content': _export_xlsx(result),
            'content_type': (
                'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            ),
            'filename': f'config_search_{stamp}.xlsx',
        }
    buffer = io.StringIO()
    buffer.write('\ufeff')
    writer = csv.writer(buffer)
    writer.writerow(list(EXPORT_COLUMNS))
    for row in _export_rows(result):
        writer.writerow(list(row))
    return {
        'format': fmt,
        'content': buffer.getvalue(),
        'content_type': 'text/csv; charset=utf-8',
        'filename': f'config_search_{stamp}.csv',
    }


def _row_dict(row):
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def associations(conn, params):
    """配置命中的 IPAM 地址与拓扑链路关联，只读白名单投影。"""
    params = params if hasattr(params, 'get') else {}
    address = str(params.get('address') or '').strip()
    device_id = str(params.get('device_id') or '').strip()
    if len(address) > ASSOCIATION_ADDRESS_MAX:
        raise ValueError(f'address 不能超过 {ASSOCIATION_ADDRESS_MAX} 字符。')
    if len(device_id) > ASSOCIATION_DEVICE_MAX:
        raise ValueError(f'device_id 不能超过 {ASSOCIATION_DEVICE_MAX} 字符。')

    ipam = []
    if address:
        rows = conn.execute(
            '''
            SELECT ia.id, ia.address, ia.hostname, ia.device_id, ia.interface_name,
                   ia.status, ia.description, p.prefix, p.name AS prefix_name, p.site_id
            FROM ip_addresses ia
            LEFT JOIN prefixes p ON p.id = ia.prefix_id
            WHERE ia.address = ? OR ia.ip_address = ?
            ORDER BY ia.updated_at DESC LIMIT ?
            ''',
            (address, address, ASSOCIATION_IPAM_LIMIT),
        ).fetchall()
        for row in rows or []:
            item = _row_dict(row)
            ipam.append({
                'id': str(item.get('id') or ''),
                'address': str(item.get('address') or ''),
                'hostname': str(item.get('hostname') or ''),
                'device_id': str(item.get('device_id') or ''),
                'interface_name': str(item.get('interface_name') or ''),
                'status': str(item.get('status') or ''),
                'description': str(item.get('description') or ''),
                'prefix': str(item.get('prefix') or ''),
                'prefix_name': str(item.get('prefix_name') or ''),
                'site_id': str(item.get('site_id') or ''),
            })

    topology = []
    if device_id:
        rows = conn.execute(
            '''
            SELECT id, source_device_id, source_hostname, source_port,
                   target_device_id, target_hostname, target_port,
                   confidence, status, last_seen, link_kind
            FROM topology_links
            WHERE source_device_id = ? OR target_device_id = ?
            ORDER BY confidence DESC, last_seen DESC LIMIT ?
            ''',
            (device_id, device_id, ASSOCIATION_TOPOLOGY_LIMIT),
        ).fetchall()
        for row in rows or []:
            item = _row_dict(row)
            topology.append({
                'id': str(item.get('id') or ''),
                'source_device_id': str(item.get('source_device_id') or ''),
                'source_hostname': str(item.get('source_hostname') or ''),
                'source_port': str(item.get('source_port') or ''),
                'target_device_id': str(item.get('target_device_id') or ''),
                'target_hostname': str(item.get('target_hostname') or ''),
                'target_port': str(item.get('target_port') or ''),
                'confidence': float(item.get('confidence') or 0),
                'status': str(item.get('status') or ''),
                'last_seen': str(item.get('last_seen') or ''),
                'link_kind': str(item.get('link_kind') or 'physical'),
            })
    return {'ipam': ipam, 'topology': topology}


def _int_value(value, default, minimum, maximum):
    if value in (None, ''):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError('分页参数必须是整数。') from None
    return max(minimum, min(number, maximum))


def device_matches(device_id, params, actor='', is_admin=False):
    """单台设备的配置命中明细：复用搜索查询并强制收敛到该设备。"""
    params = params if hasattr(params, 'get') else {}
    device_id = str(device_id or '').strip()
    if not device_id:
        raise ValueError('设备 ID 不能为空。')
    query_text = str(params.get('query') or params.get('q') or '').strip()
    if not query_text:
        raise ValueError('查询条件不能为空。')
    if len(query_text) > DEVICE_MATCH_QUERY_MAX:
        raise ValueError(f'查询条件不能超过 {DEVICE_MATCH_QUERY_MAX} 字符。')
    search_type, scope = validate_options(
        params.get('search_type') or 'AUTO',
        params.get('scope') or 'HISTORY',
    )
    if search_type == 'REGEX' and not is_admin:
        raise PermissionError('正则配置搜索仅管理员可用')
    return _search_engine()['search_configurations'](
        query=query_text,
        requested_type=search_type,
        scope=scope,
        filters={'device_ids': [device_id]},
        page=_int_value(params.get('page'), 1, 1, 100000),
        page_size=_int_value(params.get('page_size'), 20, 1, 100),
        context_lines=_int_value(params.get('context_lines'), 3, 0, 8),
        include_sensitive=False,
        actor_username=actor,
    )


def _index_job_limit(value):
    if value in (None, ''):
        return 20
    try:
        limit = int(value)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是 1 到 100 之间的整数。') from None
    return max(1, min(limit, INDEX_JOB_LIMIT))


def list_index_jobs(conn, limit=20):
    """按创建时间倒序返回最近索引重建任务，错误摘要截断且不含堆栈。"""
    limit = _index_job_limit(limit)
    rows = conn.execute(
        '''
        SELECT id, scope_type, scope_value, parser_version, status,
               total_items, completed_items, failed_items, error_text,
               requested_by, created_at, started_at, completed_at
        FROM config_search_index_jobs
        ORDER BY created_at DESC LIMIT ?
        ''',
        (limit,),
    ).fetchall()
    items = []
    for row in rows or []:
        item = dict(row)
        items.append({
            'id': str(item.get('id') or ''),
            'scope_type': str(item.get('scope_type') or 'all'),
            'scope_value': str(item.get('scope_value') or ''),
            'parser_version': str(item.get('parser_version') or ''),
            'status': str(item.get('status') or 'pending').lower(),
            'total_items': int(item.get('total_items') or 0),
            'completed_items': int(item.get('completed_items') or 0),
            'failed_items': int(item.get('failed_items') or 0),
            'error_text': str(item.get('error_text') or '')[:500],
            'requested_by': str(item.get('requested_by') or ''),
            'created_at': str(item.get('created_at') or ''),
            'started_at': str(item.get('started_at') or ''),
            'completed_at': str(item.get('completed_at') or ''),
        })
    return {'items': items, 'total': len(items)}


def recent(conn, actor, limit=20):
    rows = conn.execute(
        '''
        SELECT id, query_text, search_type, search_scope, filters_json,
               result_count, duration_ms, created_at
        FROM config_search_audit
        WHERE actor_username = ?
        ORDER BY created_at DESC LIMIT ?
        ''',
        (actor, max(1, min(int(limit or 20), 100))),
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        try:
            item['filters'] = json.loads(item.get('filters_json') or '{}')
        except ValueError:
            item['filters'] = {}
        items.append(item)
    return items


def clear_recent(conn, actor):
    cursor = conn.execute(
        'DELETE FROM config_search_audit WHERE actor_username = ?', (actor,),
    )
    conn.commit()
    return {'success': True, 'deleted': int(getattr(cursor, 'rowcount', 0) or 0)}


def list_saved(conn, actor):
    rows = conn.execute(
        '''
        SELECT * FROM saved_config_searches
        WHERE owner_username = ?
        ORDER BY is_favorite DESC, updated_at DESC
        ''',
        (actor,),
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        try:
            item['filters'] = json.loads(item.get('filters_json') or '{}')
        except ValueError:
            item['filters'] = {}
        item['is_favorite'] = bool(item.get('is_favorite'))
        items.append(item)
    return items


def create_saved(conn, payload, actor):
    search_type, scope = validate_options(
        payload.get('search_type'), payload.get('scope'),
    )
    name = str(payload.get('name') or '').strip()
    query_text = str(payload.get('query') or '').strip()
    if not name or not query_text:
        raise ValueError('名称与查询条件不能为空')
    saved_id = str(uuid.uuid4())
    now = _now()
    conn.execute(
        '''
        INSERT INTO saved_config_searches (
            id, owner_username, name, query_text, search_type, search_scope,
            filters_json, is_favorite, created_at, updated_at, last_used_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '')
        ''',
        (
            saved_id, actor, name, query_text, search_type, scope,
            json.dumps(payload.get('filters') or {}, ensure_ascii=False),
            1 if payload.get('is_favorite') else 0, now, now,
        ),
    )
    conn.commit()
    return {'id': saved_id, 'success': True}


def update_saved(conn, saved_id, payload, actor):
    search_type, scope = validate_options(
        payload.get('search_type'), payload.get('scope'),
    )
    cursor = conn.execute(
        '''
        UPDATE saved_config_searches
        SET name = ?, query_text = ?, search_type = ?, search_scope = ?,
            filters_json = ?, is_favorite = ?, updated_at = ?
        WHERE id = ? AND owner_username = ?
        ''',
        (
            str(payload.get('name') or ''), str(payload.get('query') or ''),
            search_type, scope,
            json.dumps(payload.get('filters') or {}, ensure_ascii=False),
            1 if payload.get('is_favorite') else 0, _now(), saved_id, actor,
        ),
    )
    if not cursor.rowcount:
        raise LookupError('保存的搜索条件不存在')
    conn.commit()
    return {'success': True}


def delete_saved(conn, saved_id, actor):
    cursor = conn.execute(
        'DELETE FROM saved_config_searches WHERE id = ? AND owner_username = ?',
        (saved_id, actor),
    )
    if not cursor.rowcount:
        raise LookupError('保存的搜索条件不存在')
    conn.commit()
    return {'success': True}