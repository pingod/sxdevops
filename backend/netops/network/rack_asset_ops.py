"""机架视觉资产目录与解析（只读）。

引擎 ``rack_asset_resolver`` 维护 RackVision 三维渲染用的 GLB/程序化资产登记表
（``assets/catalog/asset_registry.json`` 与 ``model_mapping.json``），并按
「精确型号 → 同系列 → 厂商通用 → 全局通用」四级回退解析单台设备。机架布局
已经带出每台设备的解析结果，但目录本身与按型号试算没有任何入口，运维无法
确认某型号会命中哪个资产、是否已有可发布的 GLB。

本模块只做参数白名单校验与响应裁剪：不透出构建路径（``glb_path``）、
Blender 源文件、来源链接与引擎异常栈；解析结果只保留公开访问路径
``asset_url``。
"""
from __future__ import annotations

from rest_framework.exceptions import ValidationError

MAX_VENDOR_LENGTH = 64
MAX_DEVICE_TYPE_LENGTH = 64
MAX_MODEL_LENGTH = 128
MAX_MODEL_KEY_LENGTH = 128
MAX_EXACT_MODELS = 32
MIN_HEIGHT_U = 1
MAX_HEIGHT_U = 60

STATUS_VALUES = ('', 'draft', 'review', 'approved', 'deprecated')
STATUS_LABELS = {
    'draft': '草稿',
    'review': '待审',
    'approved': '已发布',
    'deprecated': '已弃用',
}

FIDELITY_LABELS = {
    'exact': '精确型号',
    'family': '同系列',
    'vendor': '厂商通用',
    'generic': '全局通用',
}

# 目录项白名单：不含 glb_path / source_blend / source_refs 等构建侧字段。
CATALOG_FIELDS = (
    'asset_key',
    'vendor',
    'family',
    'device_type',
    'deployment_domain',
    'height_u',
    'width_mm',
    'depth_mm',
    'height_mm',
    'dimension_status',
    'status',
    'render_strategy',
    'asset_kind',
)

RESOLVE_FIELDS = (
    'asset_key',
    'vendor',
    'family',
    'device_type',
    'height_u',
    'asset_url',
    'status',
    'available',
    'render_strategy',
    'resolution_level',
    'fidelity',
    'fallback_reason',
    'requested_vendor',
    'requested_model',
)

CATALOG_SOURCE = 'assets/catalog/asset_registry.json'


def _text(value, field, limit):
    text = str(value if value is not None else '').strip()
    if len(text) > limit:
        raise ValidationError(f'{field} 长度不能超过 {limit} 个字符')
    return text


def normalize_catalog_params(params):
    """校验目录筛选参数；``status`` 只接受登记表的四个状态。"""
    get = params.get if hasattr(params, 'get') else (lambda key: None)
    vendor = _text(get('vendor'), 'vendor', MAX_VENDOR_LENGTH)
    device_type = _text(get('device_type'), 'device_type', MAX_DEVICE_TYPE_LENGTH)
    status_value = _text(get('status'), 'status', 32).lower()
    if status_value not in STATUS_VALUES:
        raise ValidationError(
            'status 只能是 draft、review、approved、deprecated 或留空'
        )
    return {
        'vendor': vendor,
        'device_type': device_type,
        'status': status_value,
    }


def _height_param(value):
    text = str(value if value is not None else '').strip()
    if not text:
        return None
    try:
        height = int(text)
    except (TypeError, ValueError):
        raise ValidationError(
            f'height_u 必须是 {MIN_HEIGHT_U}–{MAX_HEIGHT_U} 之间的整数'
        ) from None
    if height < MIN_HEIGHT_U or height > MAX_HEIGHT_U:
        raise ValidationError(
            f'height_u 必须是 {MIN_HEIGHT_U}–{MAX_HEIGHT_U} 之间的整数'
        )
    return height


def normalize_resolve_params(params):
    """校验解析参数；缺省设备类型为 ``other``，与引擎默认一致。"""
    get = params.get if hasattr(params, 'get') else (lambda key: None)
    device_type = _text(get('device_type'), 'device_type', MAX_DEVICE_TYPE_LENGTH)
    return {
        'vendor': _text(get('vendor'), 'vendor', MAX_MODEL_LENGTH),
        'model': _text(get('model'), 'model', MAX_MODEL_LENGTH),
        'device_type': device_type or 'other',
        'height_u': _height_param(get('height_u')),
        'model_key': _text(get('model_key'), 'model_key', MAX_MODEL_KEY_LENGTH),
    }


def _number_or_none(value):
    if value in (None, ''):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def project_catalog_item(entry):
    item = {key: entry.get(key) for key in CATALOG_FIELDS if key in entry}
    models = [str(model) for model in (entry.get('exact_models') or [])]
    item['exact_models'] = models[:MAX_EXACT_MODELS]
    item['model_count'] = len(models)
    item['models_truncated'] = len(models) > MAX_EXACT_MODELS
    item['available'] = bool(entry.get('available'))
    item['status_label'] = STATUS_LABELS.get(str(entry.get('status') or ''), '')
    item['height_u'] = entry.get('height_u')
    for key in ('width_mm', 'depth_mm', 'height_mm'):
        item[key] = _number_or_none(entry.get(key))
    return item


def _summary(items):
    by_status = {}
    vendors = set()
    device_types = set()
    available = 0
    for item in items:
        status_value = str(item.get('status') or '')
        by_status[status_value] = by_status.get(status_value, 0) + 1
        if item.get('vendor'):
            vendors.add(str(item['vendor']))
        if item.get('device_type'):
            device_types.add(str(item['device_type']))
        if item.get('available'):
            available += 1
    return {
        'total': len(items),
        'available': available,
        'by_status': by_status,
        'vendors': sorted(vendors),
        'device_types': sorted(device_types),
    }


def list_catalog(params):
    """按筛选条件读取资产登记表，返回裁剪后的目录与汇总。"""
    filters = normalize_catalog_params(params)
    from netops.engine.services import rack_asset_resolver

    raw_items = rack_asset_resolver.list_catalog(**filters)
    items = [project_catalog_item(entry) for entry in raw_items]
    return {
        'items': items,
        'total': len(items),
        'summary': _summary(items),
        'filters': filters,
        'catalog_source': CATALOG_SOURCE,
        'read_only': True,
    }


def resolve_asset(params):
    """按厂商/型号/类型/高度试算视觉资产，返回白名单字段。"""
    filters = normalize_resolve_params(params)
    from netops.engine.services import rack_asset_resolver

    raw = rack_asset_resolver.resolve_asset(**filters)
    payload = {key: raw.get(key) for key in RESOLVE_FIELDS}
    payload['fidelity_label'] = FIDELITY_LABELS.get(
        str(raw.get('fidelity') or ''), ''
    )
    payload['status_label'] = STATUS_LABELS.get(str(raw.get('status') or ''), '')
    payload['height_u'] = raw.get('height_u')
    payload['available'] = bool(raw.get('available'))
    payload['request'] = dict(filters)
    payload['read_only'] = True
    return payload
