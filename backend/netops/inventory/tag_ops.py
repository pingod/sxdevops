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