"""IP 定位的路由、BGP 与邻居只读查询。

引擎函数会一次性读取全表；这里改为服务端分页，并在事务内设置
``statement_timeout``，避免大表或慢查询拖住 web 请求。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

STATEMENT_TIMEOUT_MS = 5000
MAX_PAGE_SIZE = 200
_BEIJING_TZ = timezone(timedelta(hours=8))


def _now_iso() -> str:
    return datetime.now(_BEIJING_TZ).isoformat(timespec='seconds')


def _int_param(value, default, minimum, maximum):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(parsed, maximum))


def _page_params(page, page_size):
    return (
        _int_param(page, 1, 1, 1_000_000),
        _int_param(page_size, 50, 1, MAX_PAGE_SIZE),
    )


def _run_bounded(conn, callback):
    conn.execute(f'SET LOCAL statement_timeout = {int(STATEMENT_TIMEOUT_MS)}')
    try:
        return callback()
    except Exception as exc:  # noqa: BLE001 - 统一识别 PostgreSQL 取消
        if getattr(exc, 'pgcode', '') == '57014':
            raise TimeoutError('查询超时，请缩小筛选范围后重试') from exc
        raise


def _stats(conn, sql, params):
    rows = conn.execute(sql, tuple(params)).fetchall()
    return {str(row['key'] or 'unknown'): int(row['total'] or 0) for row in rows}


def _filters(alias, *, q='', protocol='', device_id='', search_columns=()):
    clauses, params = [], []
    if protocol and protocol != 'all':
        clauses.append(f'{alias}.protocol = ?')
        params.append(protocol)
    if device_id:
        clauses.append(f'{alias}.device_id = ?')
        params.append(device_id)
    keyword = str(q or '').strip().lower()
    if keyword:
        pattern = f'%{keyword}%'
        clauses.append('(' + ' OR '.join(
            f"lower(COALESCE({column}, '')) LIKE ?" for column in search_columns
        ) + ')')
        params.extend([pattern] * len(search_columns))
    return clauses, params


def list_route_cache(conn, *, page=1, page_size=50, q='', protocol='', device_id=''):
    page, page_size = _page_params(page, page_size)

    def _load():
        clauses, params = _filters(
            'rc', q=q, protocol=protocol, device_id=device_id,
            search_columns=(
                'rc.destination', 'rc.next_hop', 'rc.protocol', 'rc.outgoing_interface',
                'd.hostname', 's.site_name', 's.site_code',
            ),
        )
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
        total_row = conn.execute(
            f'''SELECT COUNT(*) AS total
                  FROM route_table rc
                  LEFT JOIN devices d ON rc.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where}''',
            tuple(params),
        ).fetchone()
        total = int(total_row['total'] or 0) if total_row else 0
        rows = conn.execute(
            f'''SELECT rc.id, rc.device_id, rc.vrf_name, rc.destination, rc.next_hop,
                       rc.protocol, rc.outgoing_interface, rc.metric, rc.last_updated,
                       d.hostname AS device_name,
                       COALESCE(s.site_name, s.site_code, NULLIF(d.site, ''), '未分配站点') AS site_name
                  FROM route_table rc
                  LEFT JOIN devices d ON rc.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where}
                 ORDER BY rc.device_id, rc.destination, rc.id
                 LIMIT ? OFFSET ?''',
            tuple([*params, page_size, (page - 1) * page_size]),
        ).fetchall()
        protocol_stats = _stats(
            conn,
            f'''SELECT rc.protocol AS key, COUNT(*) AS total
                  FROM route_table rc
                  LEFT JOIN devices d ON rc.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where} GROUP BY rc.protocol''',
            params,
        )
        device_stats = _stats(
            conn,
            f'''SELECT COALESCE(d.hostname, rc.device_id) AS key, COUNT(*) AS total
                  FROM route_table rc
                  LEFT JOIN devices d ON rc.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where} GROUP BY COALESCE(d.hostname, rc.device_id)''',
            params,
        )
        site_stats = _stats(
            conn,
            f'''SELECT COALESCE(s.site_name, s.site_code, NULLIF(d.site, ''), '未分配站点') AS key,
                       COUNT(*) AS total
                  FROM route_table rc
                  LEFT JOIN devices d ON rc.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where} GROUP BY COALESCE(s.site_name, s.site_code, NULLIF(d.site, ''), '未分配站点')''',
            params,
        )
        entries = []
        for row in rows:
            row_dict = dict(row)
            destination = str(row_dict.get('destination') or '')
            prefix, mask = destination, ''
            if '/' in destination:
                try:
                    prefix, mask_len_text = destination.split('/', 1)
                    mask_len = int(mask_len_text)
                    mask_int = (0xFFFFFFFF >> (32 - mask_len)) << (32 - mask_len)
                    mask = '.'.join(str((mask_int >> shift) & 0xFF) for shift in (24, 16, 8, 0))
                except (TypeError, ValueError):
                    prefix, mask = destination, ''
            entries.append({
                'id': row_dict.get('id'),
                'device_id': row_dict.get('device_id'),
                'device_name': row_dict.get('device_name'),
                'site_name': row_dict.get('site_name') or '未分配站点',
                'vrf_name': row_dict.get('vrf_name') or 'default',
                'prefix': prefix,
                'mask': mask,
                'next_hop': row_dict.get('next_hop'),
                'protocol': row_dict.get('protocol'),
                'interface': row_dict.get('outgoing_interface'),
                'metric': row_dict.get('metric'),
                'last_update': row_dict.get('last_updated'),
            })
        return {
            'total': total,
            'protocol_stats': protocol_stats,
            'device_stats': device_stats,
            'site_stats': site_stats,
            'entries': entries,
            'page': page,
            'page_size': page_size,
            'table_name': 'route_table',
            'timestamp': _now_iso(),
        }

    return _run_bounded(conn, _load)


def list_mac_changes(conn, *, page=1, page_size=50, q=''):
    page, page_size = _page_params(page, page_size)

    def _load():
        clauses, params = _filters(
            'mc', q=q,
            search_columns=(
                'mc.ip', 'mc.old_mac', 'mc.new_mac', 'mc.old_vendor',
                'mc.new_vendor', 'mc.old_device', 'mc.new_device',
            ),
        )
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
        total_row = conn.execute(
            f'SELECT COUNT(*) AS total FROM mac_change_log mc {where}',
            tuple(params),
        ).fetchone()
        total = int(total_row['total'] or 0) if total_row else 0
        rows = conn.execute(
            f'''SELECT mc.id, mc.ip, mc.old_mac, mc.new_mac, mc.old_vendor,
                       mc.new_vendor, mc.old_device, mc.new_device, mc.detected_at
                  FROM mac_change_log mc {where}
                 ORDER BY mc.detected_at DESC, mc.id DESC
                 LIMIT ? OFFSET ?''',
            tuple([*params, page_size, (page - 1) * page_size]),
        ).fetchall()
        entries = []
        for row in rows:
            row_dict = dict(row)
            entries.append({
                'id': row_dict.get('id'),
                'ip': row_dict.get('ip'),
                'old_mac': row_dict.get('old_mac'),
                'new_mac': row_dict.get('new_mac'),
                'old_vendor': row_dict.get('old_vendor'),
                'new_vendor': row_dict.get('new_vendor'),
                'old_device': row_dict.get('old_device'),
                'new_device': row_dict.get('new_device'),
                'detected_at': row_dict.get('detected_at'),
            })
        return {
            'total': total,
            'entries': entries,
            'page': page,
            'page_size': page_size,
            'table_name': 'mac_change_log',
            'timestamp': _now_iso(),
        }

    return _run_bounded(conn, _load)


def list_bgp_routes(conn, *, page=1, page_size=50, q='', device_id=''):
    page, page_size = _page_params(page, page_size)

    def _load():
        clauses, params = _filters(
            'br', q=q, device_id=device_id,
            search_columns=(
                'br.prefix', 'br.next_hop', 'br.as_path', 'br.vrf_name',
                'd.hostname', 's.site_name', 's.site_code',
            ),
        )
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
        total_row = conn.execute(
            f'''SELECT COUNT(*) AS total
                  FROM bgp_route_table br
                  LEFT JOIN devices d ON br.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where}''',
            tuple(params),
        ).fetchone()
        total = int(total_row['total'] or 0) if total_row else 0
        rows = conn.execute(
            f'''SELECT br.id, br.device_id, br.vrf_name, br.prefix, br.next_hop, br.metric,
                       br.loc_pref, br.weight, br.as_path, br.local_as, br.is_best,
                       br.is_active, br.last_updated, d.hostname AS device_name,
                       COALESCE(s.site_name, s.site_code, NULLIF(d.site, ''), '未分配站点') AS site_name
                  FROM bgp_route_table br
                  LEFT JOIN devices d ON br.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where}
                 ORDER BY br.device_id, br.vrf_name, br.prefix, br.next_hop, br.id
                 LIMIT ? OFFSET ?''',
            tuple([*params, page_size, (page - 1) * page_size]),
        ).fetchall()
        device_stats = _stats(
            conn,
            f'''SELECT COALESCE(d.hostname, br.device_id) AS key, COUNT(*) AS total
                  FROM bgp_route_table br
                  LEFT JOIN devices d ON br.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where} GROUP BY COALESCE(d.hostname, br.device_id)''',
            params,
        )
        entries = []
        for row in rows:
            row_dict = dict(row)
            entries.append({
                'id': row_dict.get('id'),
                'device_id': row_dict.get('device_id'),
                'device_name': row_dict.get('device_name'),
                'site_name': row_dict.get('site_name') or '未分配站点',
                'vrf_name': row_dict.get('vrf_name'),
                'prefix': row_dict.get('prefix'),
                'next_hop': row_dict.get('next_hop'),
                'metric': row_dict.get('metric'),
                'loc_pref': row_dict.get('loc_pref'),
                'weight': row_dict.get('weight'),
                'as_path': row_dict.get('as_path'),
                'local_as': row_dict.get('local_as'),
                'is_best': row_dict.get('is_best'),
                'is_active': row_dict.get('is_active'),
                'last_update': row_dict.get('last_updated'),
            })
        return {
            'total': total,
            'device_stats': device_stats,
            'entries': entries,
            'page': page,
            'page_size': page_size,
            'table_name': 'bgp_route_table',
            'timestamp': _now_iso(),
        }

    return _run_bounded(conn, _load)


def list_routing_neighbors(conn, *, page=1, page_size=50, q='', protocol='', device_id=''):
    page, page_size = _page_params(page, page_size)

    def _load():
        clauses, params = _filters(
            'rn', q=q, protocol=protocol, device_id=device_id,
            search_columns=(
                'rn.neighbor_id', 'rn.neighbor_ip', 'rn.local_interface',
                'rn.state', 'rn.protocol', 'd.hostname', 's.site_name', 's.site_code',
            ),
        )
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
        total_row = conn.execute(
            f'''SELECT COUNT(*) AS total
                  FROM routing_neighbors rn
                  LEFT JOIN devices d ON rn.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where}''',
            tuple(params),
        ).fetchone()
        total = int(total_row['total'] or 0) if total_row else 0
        rows = conn.execute(
            f'''SELECT rn.id, rn.device_id, rn.protocol, rn.neighbor_id, rn.neighbor_ip,
                       rn.local_interface, rn.state, rn.uptime, rn.local_as, rn.remote_as,
                       rn.area_id, rn.last_updated, d.hostname AS device_name,
                       COALESCE(s.site_name, s.site_code, NULLIF(d.site, ''), '未分配站点') AS site_name
                  FROM routing_neighbors rn
                  LEFT JOIN devices d ON rn.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where}
                 ORDER BY rn.device_id, rn.protocol, rn.neighbor_ip, rn.id
                 LIMIT ? OFFSET ?''',
            tuple([*params, page_size, (page - 1) * page_size]),
        ).fetchall()
        protocol_stats = _stats(
            conn,
            f'''SELECT rn.protocol AS key, COUNT(*) AS total
                  FROM routing_neighbors rn
                  LEFT JOIN devices d ON rn.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where} GROUP BY rn.protocol''',
            params,
        )
        device_stats = _stats(
            conn,
            f'''SELECT COALESCE(d.hostname, rn.device_id) AS key, COUNT(*) AS total
                  FROM routing_neighbors rn
                  LEFT JOIN devices d ON rn.device_id = d.id
                  LEFT JOIN sites s ON s.id = COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''))
                  {where} GROUP BY COALESCE(d.hostname, rn.device_id)''',
            params,
        )
        entries = []
        for row in rows:
            row_dict = dict(row)
            entries.append({
                'id': row_dict.get('id'),
                'device_id': row_dict.get('device_id'),
                'device_name': row_dict.get('device_name'),
                'site_name': row_dict.get('site_name') or '未分配站点',
                'protocol': row_dict.get('protocol'),
                'neighbor_id': row_dict.get('neighbor_id'),
                'neighbor_ip': row_dict.get('neighbor_ip'),
                'local_interface': row_dict.get('local_interface'),
                'state': row_dict.get('state'),
                'uptime': row_dict.get('uptime'),
                'local_as': row_dict.get('local_as'),
                'remote_as': row_dict.get('remote_as'),
                'area_id': row_dict.get('area_id'),
                'last_update': row_dict.get('last_updated'),
            })
        return {
            'total': total,
            'protocol_stats': protocol_stats,
            'device_stats': device_stats,
            'entries': entries,
            'page': page,
            'page_size': page_size,
            'table_name': 'routing_neighbors',
            'timestamp': _now_iso(),
        }

    return _run_bounded(conn, _load)
