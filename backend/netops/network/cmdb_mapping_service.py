"""CMDB 配置项与 nexora.devices 的映射与一次性导入。

映射表在 nexora 库，只保存两侧主键与少量展示字段：CMDB 侧是 Django
默认库，跨库不能建外键。导入以 ``cmdb_ci_id`` 与 ``nexora_device_id``
双向唯一，重复执行时已映射项直接跳过，因此可以安全重跑。
"""
from __future__ import annotations

import ipaddress
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse

from django.db.models import Q

from cmdb.models import ConfigItem

MAX_ITEMS = 2000
DEFAULT_LIMIT = 500
MAX_MAPPINGS = 20000
MAX_PAGE_SIZE = 200

_HOST_KEYS = ('host_name', 'hostname', 'host', 'device_name')
_IP_KEYS = (
    'private_ip', 'management_ip', 'mgmt_ip', 'ip_address', 'ip',
    'vip', 'virtual_ip', 'access_address', 'endpoint',
)
_SERIAL_KEYS = ('serial_number', 'sn', 'asset_sn')
_VENDOR_KEYS = ('vendor', 'manufacturer', 'brand')
_MODEL_KEYS = ('model', 'hardware_model', 'device_model')
_PLATFORM_KEYS = ('platform', 'os_version', 'device_platform')
_SITE_KEYS = ('idc', 'site', 'datacenter', 'location')


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value) -> str:
    if value is None:
        return ''
    return str(value).strip()


def _norm(value) -> str:
    return _text(value).lower()


def _first(attrs, keys):
    for key in keys:
        value = _text(attrs.get(key))
        if value:
            return value
    return ''


def normalize_ip(value) -> str:
    """从 IP、``host:port`` 或 URL 中提取合法 IP；无法识别时返回空串。"""
    text = _text(value)
    if not text:
        return ''
    candidates = [text]
    parsed = urlparse(text if '://' in text else f'//{text}')
    if parsed.hostname:
        candidates.append(parsed.hostname)
    if ':' in text and not text.startswith('['):
        candidates.append(text.rsplit(':', 1)[0])
    for candidate in candidates:
        try:
            return str(ipaddress.ip_address(candidate.strip('[]')))
        except ValueError:
            continue
    return ''


def extract_identity(ci) -> dict:
    """把一条 CMDB 配置项压缩成导入所需的身份信息。"""
    attrs = ci.attributes if isinstance(ci.attributes, dict) else {}
    ci_type = getattr(ci, 'ci_type', None)
    ip = ''
    for key in _IP_KEYS:
        ip = normalize_ip(attrs.get(key))
        if ip:
            break
    hostname = _first(attrs, _HOST_KEYS) or _text(getattr(ci, 'name', ''))
    serial = _first(attrs, _SERIAL_KEYS)
    return {
        'cmdb_ci_id': str(getattr(ci, 'pk', '') or ''),
        'cmdb_ci_name': _text(getattr(ci, 'name', '')),
        'cmdb_ci_type': _text(
            getattr(ci_type, 'code', '') or getattr(ci_type, 'name', '')
        ),
        'hostname': hostname,
        'ip_address': ip,
        'serial_number': serial,
        'vendor': _first(attrs, _VENDOR_KEYS),
        'model': _first(attrs, _MODEL_KEYS),
        'platform': _first(attrs, _PLATFORM_KEYS),
        'site': _first(attrs, _SITE_KEYS),
        'lifecycle_status': _text(getattr(ci, 'status', '')) or 'active',
    }


def _page_params(page, page_size):
    try:
        page = int(page)
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(page_size)
    except (TypeError, ValueError):
        page_size = 50
    return max(1, page), max(1, min(page_size, MAX_PAGE_SIZE))


def _chunks(values, size=100):
    values = list(values)
    for index in range(0, len(values), size):
        yield values[index:index + size]


def _device_row(row) -> dict:
    return {
        'id': str(row.get('id') or ''),
        'hostname': _text(row.get('hostname')),
        'ip_address': _text(row.get('ip_address')),
        'sn': _text(row.get('sn')),
        'serial_number': _text(row.get('serial_number')),
    }


def build_plan(identities, devices, mappings, *, create_missing=True) -> dict:
    """纯函数：按主机名/IP/序列号生成逐条导入动作与冲突清单。"""
    device_by_id = {str(row['id']): row for row in devices if row.get('id')}
    by_host, by_ip, by_serial = {}, {}, {}
    for row in devices:
        device_id = str(row.get('id') or '')
        if not device_id:
            continue
        hostname = _norm(row.get('hostname'))
        if hostname:
            by_host.setdefault(hostname, set()).add(device_id)
        ip_address = _norm(row.get('ip_address'))
        if ip_address:
            by_ip.setdefault(ip_address, set()).add(device_id)
        for key in ('sn', 'serial_number'):
            serial = _norm(row.get(key))
            if serial and len(serial) >= 4:
                by_serial.setdefault(serial, set()).add(device_id)

    mapping_by_ci = {}
    mapping_by_device = {}
    for row in mappings:
        ci_id = str(row.get('cmdb_ci_id') or '')
        device_id = str(row.get('nexora_device_id') or '')
        if ci_id:
            mapping_by_ci[ci_id] = row
        if device_id:
            mapping_by_device[device_id] = row

    claimed = {}
    matched_devices = set()
    items = []
    summary = {
        'cmdb_total': len(identities), 'link': 0, 'create': 0,
        'unmatched': 0, 'conflict': 0, 'skip': 0,
    }

    for identity in identities:
        ci_id = str(identity.get('cmdb_ci_id') or '')
        matches = set()
        methods = []
        hostname = _norm(identity.get('hostname'))
        if hostname and hostname in by_host:
            matches |= by_host[hostname]
            methods.append('hostname')
        ip_address = _norm(identity.get('ip_address'))
        if ip_address and ip_address in by_ip:
            matches |= by_ip[ip_address]
            methods.append('ip')
        serial = _norm(identity.get('serial_number'))
        if serial and serial in by_serial:
            matches |= by_serial[serial]
            methods.append('serial')

        existing = mapping_by_ci.get(ci_id)
        device_id = ''
        action = ''
        reason = ''
        method = '+'.join(methods)

        if existing and str(existing.get('nexora_device_id')) in device_by_id:
            device_id = str(existing.get('nexora_device_id'))
            action = 'skip'
            method = _text(existing.get('match_method')) or method
        elif len(matches) > 1:
            action = 'conflict'
            reason = '匹配到多个网络设备'
        elif len(matches) == 1:
            candidate = next(iter(matches))
            claimed_by = claimed.get(candidate)
            existing_device_map = mapping_by_device.get(candidate)
            if claimed_by and claimed_by != ci_id:
                action = 'conflict'
                reason = '同一网络设备被多条台账匹配'
                matches = set()
            elif existing_device_map and str(existing_device_map.get('cmdb_ci_id')) != ci_id:
                action = 'conflict'
                reason = '网络设备已映射到其他台账'
                matches = set()
            else:
                device_id = candidate
                action = 'link'
                claimed[candidate] = ci_id
                matched_devices.add(candidate)
        else:
            action = 'create' if create_missing else 'unmatched'

        if action in {'link', 'skip'} and device_id:
            claimed[device_id] = ci_id
            matched_devices.add(device_id)

        device = device_by_id.get(device_id) if device_id else None
        candidates = sorted(matches) if action == 'conflict' else []
        summary[action] = summary.get(action, 0) + 1
        items.append({
            'cmdb_ci_id': ci_id,
            'cmdb_ci_name': identity.get('cmdb_ci_name') or '',
            'cmdb_ci_type': identity.get('cmdb_ci_type') or '',
            'hostname': identity.get('hostname') or '',
            'ip_address': identity.get('ip_address') or '',
            'serial_number': identity.get('serial_number') or '',
            'vendor': identity.get('vendor') or '',
            'model': identity.get('model') or '',
            'platform': identity.get('platform') or '',
            'site': identity.get('site') or '',
            'lifecycle_status': identity.get('lifecycle_status') or 'active',
            'action': action,
            'match_method': method,
            'device_id': device_id,
            'device_hostname': (device or {}).get('hostname', ''),
            'device_ip_address': (device or {}).get('ip_address', ''),
            'reason': reason,
            'candidates': candidates,
        })

    mapped_device_ids = set(matched_devices)
    for row in mappings:
        device_id = str(row.get('nexora_device_id') or '')
        if device_id in device_by_id:
            mapped_device_ids.add(device_id)
    orphans = [
        {
            'id': row['id'],
            'hostname': row.get('hostname') or '',
            'ip_address': row.get('ip_address') or '',
        }
        for row in devices
        if str(row.get('id') or '') not in mapped_device_ids
    ]
    summary['orphan_total'] = len(orphans)
    summary['mapped_total'] = len(mapped_device_ids)
    return {
        'items': items,
        'summary': summary,
        'orphans': orphans[:50],
        'orphan_total': len(orphans),
    }


def load_identities(*, ci_type_codes=None, q='', limit=DEFAULT_LIMIT):
    codes = [str(code).strip() for code in (ci_type_codes or []) if str(code).strip()]
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = DEFAULT_LIMIT
    limit = max(1, min(limit, MAX_ITEMS))
    queryset = ConfigItem.objects.select_related('ci_type').all()
    if codes:
        queryset = queryset.filter(
            Q(ci_type__code__in=codes) | Q(ci_type__name__in=codes)
        )
    keyword = _text(q)
    if keyword:
        queryset = queryset.filter(
            Q(name__icontains=keyword)
            | Q(admin_user__icontains=keyword)
            | Q(ci_type__name__icontains=keyword)
            | Q(attributes__private_ip__icontains=keyword)
            | Q(attributes__ip_address__icontains=keyword)
            | Q(attributes__management_ip__icontains=keyword)
            | Q(attributes__host_name__icontains=keyword)
        )
    rows = list(queryset.order_by('id')[:limit + 1])
    truncated = len(rows) > limit
    return [extract_identity(row) for row in rows[:limit]], truncated


def load_devices(identities, extra_device_ids=(), include_all=True, limit=50000):
    """取 nexora 设备用于匹配与孤岛对账；默认全量但设上限。"""
    from netops.inventory.models import Device

    hostnames, ips, serials = set(), set(), set()
    for identity in identities:
        if identity.get('hostname'):
            hostnames.add(identity['hostname'])
        if identity.get('ip_address'):
            ips.add(identity['ip_address'])
        if identity.get('serial_number'):
            serials.add(identity['serial_number'])
    fields = ('id', 'hostname', 'ip_address', 'sn', 'serial_number')
    found = {}
    queryset = Device.objects.using('netops')
    if include_all:
        for row in queryset.order_by('id').values(*fields)[:max(1, int(limit))]:
            found[str(row['id'])] = _device_row(row)
        return list(found.values())
    for chunk in _chunks(sorted({str(value) for value in extra_device_ids if value}), 100):
        for row in queryset.filter(pk__in=chunk).values(*fields):
            found[str(row['id'])] = _device_row(row)
    for chunk in _chunks(sorted(serials), 100):
        filters = Q(sn__in=chunk) | Q(serial_number__in=chunk)
        for row in queryset.filter(filters).values(*fields):
            found[str(row['id'])] = _device_row(row)
    for chunk in _chunks(sorted(ips), 100):
        for row in queryset.filter(ip_address__in=chunk).values(*fields):
            found[str(row['id'])] = _device_row(row)
    for chunk in _chunks(sorted(hostnames), 50):
        filters = Q()
        for hostname in chunk:
            filters |= Q(hostname__iexact=hostname)
        for row in queryset.filter(filters).values(*fields):
            found[str(row['id'])] = _device_row(row)
    return list(found.values())


def list_mappings(conn, *, page=1, page_size=50, q=''):
    page, page_size = _page_params(page, page_size)
    clauses, params = [], []
    keyword = _norm(q)
    if keyword:
        pattern = f'%{keyword}%'
        clauses.append(
            '(lower(cmdb_ci_name) LIKE ? OR lower(cmdb_ci_type) LIKE ? '
            'OR lower(nexora_hostname) LIKE ? OR lower(nexora_ip_address) LIKE ?)'
        )
        params.extend([pattern] * 4)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    total_row = conn.execute(
        f'SELECT COUNT(*) AS total FROM cmdb_device_mappings {where}', tuple(params),
    ).fetchone()
    total = int(total_row['total'] or 0) if total_row else 0
    rows = conn.execute(
        f'''SELECT * FROM cmdb_device_mappings {where}
             ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?''',
        tuple([*params, page_size, (page - 1) * page_size]),
    ).fetchall()
    return {
        'items': [dict(row) for row in rows],
        'total': total,
        'page': page,
        'page_size': page_size,
    }


def load_mappings(conn):
    rows = conn.execute(
        'SELECT * FROM cmdb_device_mappings ORDER BY created_at DESC LIMIT ?',
        (MAX_MAPPINGS,),
    ).fetchall()
    return [dict(row) for row in rows]


def upsert_mapping(conn, item, *, created_by=''):
    ci_id = str(item.get('cmdb_ci_id') or '')
    device_id = str(item.get('device_id') or '')
    if not ci_id or not device_id:
        raise ValueError('映射必须同时包含 CMDB 台账与网络设备')
    conflict = conn.execute(
        '''SELECT id, cmdb_ci_name FROM cmdb_device_mappings
            WHERE nexora_device_id = ? AND cmdb_ci_id <> ? LIMIT 1''',
        (device_id, ci_id),
    ).fetchone()
    if conflict:
        raise ValueError(
            f"网络设备已映射到台账 {conflict['cmdb_ci_name'] or conflict['id']}"
        )
    existing = conn.execute(
        'SELECT id FROM cmdb_device_mappings WHERE cmdb_ci_id = ?', (ci_id,),
    ).fetchone()
    now = _now()
    if existing:
        conn.execute(
            '''UPDATE cmdb_device_mappings
                  SET nexora_device_id = ?, nexora_hostname = ?, nexora_ip_address = ?,
                      match_method = ?, cmdb_ci_name = ?, cmdb_ci_type = ?,
                      updated_at = ?
                WHERE cmdb_ci_id = ?''',
            (
                device_id, str(item.get('device_hostname') or ''),
                str(item.get('device_ip_address') or ''),
                str(item.get('match_method') or 'manual'),
                str(item.get('cmdb_ci_name') or ''),
                str(item.get('cmdb_ci_type') or ''),
                now, ci_id,
            ),
        )
        mapping_id = existing['id']
    else:
        mapping_id = f'map-{uuid.uuid4().hex[:12]}'
        conn.execute(
            '''INSERT INTO cmdb_device_mappings
                   (id, cmdb_ci_id, cmdb_ci_name, cmdb_ci_type,
                    nexora_device_id, nexora_hostname, nexora_ip_address,
                    match_method, source, created_by, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'import', ?, ?, ?)''',
            (
                mapping_id, ci_id, str(item.get('cmdb_ci_name') or ''),
                str(item.get('cmdb_ci_type') or ''), device_id,
                str(item.get('device_hostname') or ''),
                str(item.get('device_ip_address') or ''),
                str(item.get('match_method') or 'manual'),
                str(created_by or ''), now, now,
            ),
        )
    conn.commit()
    row = conn.execute(
        'SELECT * FROM cmdb_device_mappings WHERE id = ?', (mapping_id,),
    ).fetchone()
    return dict(row) if row else {}


def create_device(identity):
    """为无匹配的台账创建网络设备；ID 确定，重复导入不会重复建。"""
    from netops.inventory.models import Device

    device_id = f"dev-cmdb-{identity['cmdb_ci_id']}"
    existing = Device.objects.using('netops').filter(pk=device_id).first()
    if existing:
        return {
            'id': existing.id, 'hostname': existing.hostname,
            'ip_address': existing.ip_address,
        }
    device = Device.objects.using('netops').create(
        id=device_id,
        hostname=_text(identity.get('hostname')),
        ip_address=_text(identity.get('ip_address')),
        vendor=_text(identity.get('vendor')),
        model=_text(identity.get('model')),
        sn=_text(identity.get('serial_number')),
        serial_number=_text(identity.get('serial_number')),
        platform=_text(identity.get('platform')),
        site=_text(identity.get('site')),
        status='unknown',
        lifecycle_status=_text(identity.get('lifecycle_status')) or 'staging',
        source_type='cmdb_import',
        monitoring_enabled=0,
        config_backup_enabled=0,
    )
    return {
        'id': device.id, 'hostname': device.hostname,
        'ip_address': device.ip_address,
    }


def apply_plan(conn, plan, *, created_by='', create_missing=True):
    applied, failed = [], []
    for item in plan.get('items', []):
        action = item.get('action')
        if action not in {'link', 'create', 'skip'}:
            continue
        if action == 'create' and not create_missing:
            continue
        try:
            if action == 'create':
                device = create_device(item)
                item = {**item, 'device_id': device['id'],
                        'device_hostname': device['hostname'],
                        'device_ip_address': device['ip_address'],
                        'match_method': 'created'}
            mapping = upsert_mapping(conn, item, created_by=created_by)
            applied.append({
                'cmdb_ci_id': item.get('cmdb_ci_id'),
                'device_id': item.get('device_id'),
                'mapping_id': mapping.get('id'),
                'action': action,
            })
        except Exception as exc:  # noqa: BLE001 - 逐条失败不阻断其余台账
            failed.append({
                'cmdb_ci_id': item.get('cmdb_ci_id'),
                'cmdb_ci_name': item.get('cmdb_ci_name'),
                'message': str(exc) or '导入失败',
            })
    return {
        'applied': applied,
        'failed': failed,
        'summary': {
            'applied': len(applied),
            'failed': len(failed),
            'skipped': sum(1 for item in plan.get('items', [])
                           if item.get('action') in {'unmatched', 'conflict'}),
        },
    }


def delete_mapping(conn, mapping_id):
    deleted = conn.execute(
        'DELETE FROM cmdb_device_mappings WHERE id = ?', (mapping_id,),
    )
    if int(getattr(deleted, 'rowcount', 0) or 0) != 1:
        raise LookupError('映射不存在')
    conn.commit()
    return {'id': mapping_id, 'deleted': True}
