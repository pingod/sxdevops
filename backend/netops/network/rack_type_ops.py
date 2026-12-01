"""机架类型目录的字段校验；唯一约束与引用保护由引擎负责。"""
from __future__ import annotations

FIELDS = (
    'name', 'vendor', 'model', 'total_u', 'width_mm', 'depth_mm',
    'max_weight_kg', 'power_capacity_watts', 'allow_front_rear_mount',
    'mount_policy', 'description',
)

MOUNT_POLICIES = ('front_only', 'front_rear', 'full_depth')

TEXT_LIMITS = {
    'name': 120,
    'vendor': 120,
    'model': 120,
    'description': 500,
}
TEXT_LABELS = {
    'name': '机架类型名称',
    'vendor': '厂商',
    'model': '型号',
    'description': '描述',
}

INT_RANGES = {
    'total_u': (1, 100, 42),
    'width_mm': (100, 2000, 600),
    'depth_mm': (100, 3000, 1000),
    'max_weight_kg': (0, 100000, 0),
    'power_capacity_watts': (0, 1000000, 0),
}
INT_LABELS = {
    'total_u': 'U 数',
    'width_mm': '宽度',
    'depth_mm': '深度',
    'max_weight_kg': '最大承重',
    'power_capacity_watts': '功率上限',
}

MAX_QUERY_LENGTH = 100


def _text(value, field, *, required=False):
    text = str(value or '').strip()
    if required and not text:
        raise ValueError(f'{TEXT_LABELS[field]}不能为空')
    limit = TEXT_LIMITS[field]
    if len(text) > limit:
        raise ValueError(f'{TEXT_LABELS[field]}不能超过 {limit} 个字符')
    return text


def _int(value, field):
    minimum, maximum, default = INT_RANGES[field]
    if value is None or value == '':
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{INT_LABELS[field]}必须是整数')
    if number < minimum or number > maximum:
        raise ValueError(
            f'{INT_LABELS[field]}必须在 {minimum}-{maximum} 之间'
        )
    return number


def _bool(value, *, default=True):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _mount_policy(value):
    text = str(value or '').strip().lower() or 'front_rear'
    if text not in MOUNT_POLICIES:
        raise ValueError('挂载策略仅支持 front_only、front_rear 或 full_depth')
    return text


def _normalize(data, *, partial):
    payload = {}
    if not partial or 'name' in data:
        payload['name'] = _text(data.get('name'), 'name', required=True)
    for key in ('vendor', 'model', 'description'):
        if not partial or key in data:
            payload[key] = _text(data.get(key), key)
    for key in INT_RANGES:
        if not partial or key in data:
            payload[key] = _int(data.get(key), key)
    if not partial or 'allow_front_rear_mount' in data:
        payload['allow_front_rear_mount'] = _bool(
            data.get('allow_front_rear_mount'),
        )
    if not partial or 'mount_policy' in data:
        payload['mount_policy'] = _mount_policy(data.get('mount_policy'))
    if payload.get('mount_policy') == 'front_only':
        payload['allow_front_rear_mount'] = False
    if partial and not payload:
        raise ValueError('请提供要更新的字段')
    return payload


def normalize_create(data):
    return _normalize(data, partial=False)


def normalize_update(data):
    return _normalize(data, partial=True)


def normalize_filters(params):
    q = str(params.get('q') or params.get('keyword') or '').strip()
    if len(q) > MAX_QUERY_LENGTH:
        raise ValueError(f'搜索关键词不能超过 {MAX_QUERY_LENGTH} 个字符')
    return {'q': q}