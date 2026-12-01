"""机架数据质量：过滤参数归一与问题对象回填。

问题检测、去重与状态流转由 vendored 引擎
``rack_data_quality_service`` 完成；这里只做请求参数白名单校验，并为
列表补充对象名称与所属机架，便于页面直接展示。
"""
from __future__ import annotations

ENTITY_TYPES = ('', 'rack', 'rack_device', 'physical_asset')
SEVERITIES = ('', 'info', 'warning', 'error', 'critical')
STATUSES = ('open', 'resolved', 'all')
ISSUE_CODES = (
    'ASSET_NOT_FOUND',
    'DEVICE_TYPE_NOT_FOUND',
    'DUPLICATE_ASSET_INSTALLATION',
    'LEGACY_LOCATION_CONFLICT',
    'POWER_FIELD_CONFLICT',
    'RACK_NOT_FOUND',
    'RACK_TYPE_NOT_FOUND',
    'SITE_SCOPE_MISSING',
    'UNKNOWN_HEIGHT',
)
MAX_CODE_LENGTH = 64
MAX_NOTE_LENGTH = 2000


def normalize_filters(params):
    """校验并归一问题列表过滤条件；非法值抛 ValueError。"""
    status = str(params.get('status') or 'open').strip().lower()
    if status not in STATUSES:
        raise ValueError('状态仅支持 open、resolved 或 all')
    severity = str(params.get('severity') or '').strip().lower()
    if severity not in SEVERITIES:
        raise ValueError('级别仅支持 info、warning、error 或 critical')
    entity_type = str(params.get('entity_type') or '').strip().lower()
    if entity_type not in ENTITY_TYPES:
        raise ValueError('对象类型无效')
    issue_code = str(params.get('issue_code') or '').strip().upper()
    if len(issue_code) > MAX_CODE_LENGTH:
        raise ValueError('问题类型编码过长')
    rack_id = str(params.get('rack_id') or '').strip()
    if len(rack_id) > 128:
        raise ValueError('机架 ID 过长')
    return {
        'status': status,
        'severity': severity or None,
        'entity_type': entity_type or None,
        'issue_code': issue_code or None,
        'rack_id': rack_id or None,
    }


def normalize_note(value):
    note = str(value or '').strip()
    if len(note) > MAX_NOTE_LENGTH:
        raise ValueError(f'处置说明不能超过 {MAX_NOTE_LENGTH} 字')
    return note


def _in_clause(column, values):
    placeholders = ','.join('?' for _ in values)
    return f'{column} IN ({placeholders})', list(values)


def describe_issues(conn, items):
    """为问题条目补充 entity_name、rack_id 与 rack_name（就地修改并返回）。"""
    if not items:
        return items
    rack_ids, device_ids, asset_ids = set(), set(), set()
    for item in items:
        entity_id = str(item.get('entity_id') or '')
        if not entity_id:
            continue
        entity_type = str(item.get('entity_type') or '')
        if entity_type == 'rack':
            rack_ids.add(entity_id)
        elif entity_type == 'rack_device':
            device_ids.add(entity_id)
        elif entity_type == 'physical_asset':
            asset_ids.add(entity_id)

    labels = {}
    if rack_ids:
        clause, values = _in_clause('id', sorted(rack_ids))
        for row in conn.execute(
            f'SELECT id, name FROM racks WHERE {clause}', tuple(values)
        ).fetchall():
            labels[('rack', str(row['id']))] = {
                'entity_name': str(row['name'] or row['id']),
                'rack_id': str(row['id']),
                'rack_name': str(row['name'] or ''),
            }
    if device_ids:
        clause, values = _in_clause('rd.id', sorted(device_ids))
        for row in conn.execute(
            'SELECT rd.id, rd.name, rd.rack_id, r.name AS rack_name '
            'FROM rack_devices rd LEFT JOIN racks r ON r.id = rd.rack_id '
            f'WHERE {clause}',
            tuple(values),
        ).fetchall():
            labels[('rack_device', str(row['id']))] = {
                'entity_name': str(row['name'] or row['id']),
                'rack_id': str(row['rack_id'] or ''),
                'rack_name': str(row['rack_name'] or ''),
            }
    if asset_ids:
        clause, values = _in_clause('pa.id', sorted(asset_ids))
        for row in conn.execute(
            f'SELECT pa.id, pa.hostname FROM physical_assets pa WHERE {clause}',
            tuple(values),
        ).fetchall():
            labels[('physical_asset', str(row['id']))] = {
                'entity_name': str(row['hostname'] or row['id']),
                'rack_id': '',
                'rack_name': '',
            }
        clause, values = _in_clause('rd.asset_id', sorted(asset_ids))
        for row in conn.execute(
            'SELECT rd.asset_id, rd.rack_id, r.name AS rack_name '
            'FROM rack_devices rd LEFT JOIN racks r ON r.id = rd.rack_id '
            f'WHERE {clause} ORDER BY rd.id',
            tuple(values),
        ).fetchall():
            key = ('physical_asset', str(row['asset_id']))
            label = labels.setdefault(key, {
                'entity_name': str(row['asset_id']),
                'rack_id': '',
                'rack_name': '',
            })
            if not label['rack_id']:
                label['rack_id'] = str(row['rack_id'] or '')
                label['rack_name'] = str(row['rack_name'] or '')

    for item in items:
        key = (str(item.get('entity_type') or ''), str(item.get('entity_id') or ''))
        label = labels.get(key)
        if label:
            item.update(label)
    return items