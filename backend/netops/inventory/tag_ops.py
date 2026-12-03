"""标签定义创建与更新的字段白名单和校验。

视图层负责权限与调用引擎；本模块不依赖 Django，也不直接连库。
分类是否可写、编码唯一性与系统标签保护仍由引擎校验。
"""
from __future__ import annotations

import re

CODE_PATTERN = re.compile(r'^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$')
TEXT_LIMITS = {
    'category': 64,
    'label': 64,
    'label_zh': 64,
    'color': 32,
    'icon': 64,
    'description': 500,
    'exclusive_group': 64,
}
TEXT_FIELDS = (
    'label', 'label_zh', 'color', 'icon', 'description', 'exclusive_group',
)
INT_RANGE = (-10000, 10000)
MAX_RESOURCE_TYPES = 16
MAX_RESOURCE_TYPE_LENGTH = 64
MAX_BATCH_DEVICES = 200
MAX_BATCH_TAGS = 50
MAX_BATCH_ID_LENGTH = 128


def _text(value):
    return str(value or '').strip()


def normalize_code(value):
    code = _text(value).lower()
    if not code:
        raise ValueError('标签编码不能为空。')
    if len(code) > 96:
        raise ValueError('标签编码不能超过 96 字符。')
    if not CODE_PATTERN.match(code):
        raise ValueError(
            '标签编码须以小写字母开头，仅含小写字母、数字、点、短横线或下划线。'
        )
    return code


def _int(value, field):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{field} 必须是整数。') from exc
    minimum, maximum = INT_RANGE
    if not minimum <= number <= maximum:
        raise ValueError(f'{field} 必须在 {minimum}–{maximum} 之间。')
    return number


def _text_value(data, field, *, required=False):
    value = _text(data.get(field))
    if required and not value:
        raise ValueError('标签名称不能为空。')
    limit = TEXT_LIMITS[field]
    if len(value) > limit:
        raise ValueError(f'{field} 不能超过 {limit} 字符。')
    return value


def _active(value):
    if isinstance(value, bool):
        return 1 if value else 0
    text = _text(value).lower()
    if text in {'1', 'true', 'yes', 'on', 'active'}:
        return 1
    if text in {'0', 'false', 'no', 'off', 'inactive'}:
        return 0
    raise ValueError('is_active 只接受 0 或 1。')


def _resource_types(value):
    if not isinstance(value, list) or not value:
        raise ValueError('resource_types 必须是非空数组。')
    if len(value) > MAX_RESOURCE_TYPES:
        raise ValueError(f'resource_types 最多 {MAX_RESOURCE_TYPES} 项。')
    cleaned = []
    for item in value:
        text = _text(item)
        if not text:
            raise ValueError('resource_types 不能包含空值。')
        if len(text) > MAX_RESOURCE_TYPE_LENGTH:
            raise ValueError(
                f'resource_types 单项不能超过 {MAX_RESOURCE_TYPE_LENGTH} 字符。'
            )
        if text not in cleaned:
            cleaned.append(text)
    return cleaned


def normalize_create(data):
    """整理创建请求；返回可直接传给引擎的关键字参数。"""
    data = data or {}
    category = _text(data.get('category'))
    if not category:
        raise ValueError('标签分类不能为空。')
    if len(category) > TEXT_LIMITS['category']:
        raise ValueError(f'标签分类不能超过 {TEXT_LIMITS["category"]} 字符。')
    payload = {
        'category': category,
        'code': normalize_code(data.get('code')),
        'label': _text_value(data, 'label', required=True),
    }
    for field in TEXT_FIELDS:
        if field == 'label' or field not in data:
            continue
        value = _text_value(data, field)
        if value:
            payload[field] = value
    for field in ('priority', 'sort_order'):
        if field in data and _text(data.get(field)):
            payload[field] = _int(data[field], field)
    if 'resource_types' in data and data.get('resource_types') is not None:
        payload['resource_types'] = _resource_types(data.get('resource_types'))
    return payload


def normalize_update(data):
    """整理更新请求；只允许白名单字段，拒绝空更新。"""
    data = data or {}
    payload = {}
    for field in TEXT_FIELDS:
        if field not in data:
            continue
        value = _text_value(data, field, required=field == 'label')
        payload[field] = value
    for field in ('priority', 'sort_order'):
        if field in data:
            payload[field] = _int(data[field], field)
    if 'is_active' in data:
        payload['is_active'] = _active(data.get('is_active'))
    if not payload:
        raise ValueError('至少需要提供一个可更新字段。')
    return payload


def filter_definitions(rows, keyword):
    """按编码、名称、分类与说明做不区分大小写的关键词过滤。"""
    text = _text(keyword).lower()
    if not text:
        return list(rows or [])
    fields = (
        'code', 'label', 'label_zh', 'description', 'category',
        'category_label', 'category_label_zh',
    )
    return [
        row for row in rows or []
        if any(text in _text(row.get(field)).lower() for field in fields)
    ]

def _id_list(value, field, limit):
    if not isinstance(value, list):
        raise ValueError(f'{field} 必须是数组。')
    items = []
    seen = set()
    for raw in value:
        text = _text(raw)
        if not text:
            raise ValueError(f'{field} 不能包含空值。')
        if len(text) > MAX_BATCH_ID_LENGTH:
            raise ValueError(f'{field} 单个 ID 不能超过 {MAX_BATCH_ID_LENGTH} 字符。')
        if text in seen:
            continue
        seen.add(text)
        items.append(text)
    if not items:
        raise ValueError(f'{field} 不能为空。')
    if len(items) > limit:
        raise ValueError(f'{field} 一次最多 {limit} 个。')
    return items


def normalize_batch_devices(data):
    data = data if isinstance(data, dict) else {}
    device_ids = _id_list(data.get('device_ids'), '设备 ID', MAX_BATCH_DEVICES)
    tag_ids = _id_list(data.get('tag_ids'), '标签 ID', MAX_BATCH_TAGS)
    return device_ids, tag_ids


def _service():
    from netops.engine.services import tag_service

    return tag_service


def batch_tag_devices(conn, data, actor=''):
    """把一组标签追加到多台设备；先校验存在性与互斥冲突再写入。"""
    device_ids, tag_ids = normalize_batch_devices(data)

    placeholders = ','.join('?' for _ in tag_ids)
    tag_rows = conn.execute(
        f'SELECT id, exclusive_group FROM tag_definitions '
        f'WHERE id IN ({placeholders}) AND is_active = 1',
        tuple(tag_ids),
    ).fetchall()
    known_tags = {}
    for row in tag_rows or []:
        item = dict(row) if hasattr(row, 'keys') else {}
        if item.get('id'):
            known_tags[str(item['id'])] = str(item.get('exclusive_group') or '')
    missing_tags = [tag_id for tag_id in tag_ids if tag_id not in known_tags]
    if missing_tags:
        raise ValueError(f'有 {len(missing_tags)} 个标签不存在或已停用。')

    device_placeholders = ','.join('?' for _ in device_ids)
    device_rows = conn.execute(
        f'SELECT id FROM devices WHERE id IN ({device_placeholders})',
        tuple(device_ids),
    ).fetchall()
    known_devices = {
        str((dict(row) if hasattr(row, 'keys') else {}).get('id') or '')
        for row in device_rows or []
    }
    missing_devices = [item for item in device_ids if item not in known_devices]
    if missing_devices:
        raise ValueError(f'有 {len(missing_devices)} 台设备不存在。')

    groups = {group for group in known_tags.values() if group}
    if groups:
        group_placeholders = ','.join('?' for _ in groups)
        conflict_sql = (
            'SELECT ta.resource_id AS device_id, td.code AS tag_code '
            'FROM tag_assignments ta '
            'JOIN tag_definitions td ON td.id = ta.tag_id '
            "WHERE ta.resource_type = 'device' "
            f'AND ta.resource_id IN ({device_placeholders}) '
            f'AND td.exclusive_group IN ({group_placeholders}) '
            f'AND ta.tag_id NOT IN ({placeholders})'
        )
        conflicts = conn.execute(
            conflict_sql, (*device_ids, *groups, *tag_ids),
        ).fetchall()
        if conflicts:
            raise ValueError('所选标签与设备已有互斥标签冲突，请调整后重试。')

    assigned = _service().batch_set_device_tags(
        conn, device_ids, tag_ids, created_by=_text(actor),
    )
    return {
        'assigned': int(assigned or 0),
        'device_count': len(device_ids),
        'tag_count': len(tag_ids),
    }
