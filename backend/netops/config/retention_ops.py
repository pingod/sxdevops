"""配置快照全局保留策略：校验、读取与保存。"""
from __future__ import annotations

DEFAULT_RETENTION = {'max_days': 90, 'max_per_device': 30}
MAX_DAYS_LIMIT = 3650
MAX_PER_DEVICE_LIMIT = 5000

FIELDS = (
    ('max_days', '保留天数', MAX_DAYS_LIMIT),
    ('max_per_device', '每设备保留份数', MAX_PER_DEVICE_LIMIT),
)


def _bounded_int(data, field, label, maximum, default):
    value = data.get(field, default)
    if isinstance(value, bool) or value is None or value == '':
        raise ValueError(f'{label} 必须是 1–{maximum} 的整数。')
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError(f'{label} 必须是 1–{maximum} 的整数。')
        value = int(value)
    try:
        number = int(str(value).strip()) if not isinstance(value, int) else value
    except (TypeError, ValueError):
        raise ValueError(f'{label} 必须是 1–{maximum} 的整数。') from None
    if number < 1 or number > maximum:
        raise ValueError(f'{label} 必须在 1–{maximum} 之间。')
    return number


def normalize(data) -> dict:
    """校验并规范化保留策略；缺省字段使用引擎默认值。"""
    payload = data if isinstance(data, dict) else {}
    return {
        field: _bounded_int(
            payload, field, label, maximum, DEFAULT_RETENTION[field],
        )
        for field, label, maximum in FIELDS
    }


def _project(raw) -> dict:
    payload = raw if isinstance(raw, dict) else {}
    result = {}
    for field, _label, maximum in FIELDS:
        try:
            number = int(payload.get(field, DEFAULT_RETENTION[field]))
        except (TypeError, ValueError):
            number = DEFAULT_RETENTION[field]
        result[field] = max(1, min(maximum, number))
    return result


def get_retention() -> dict:
    from netops.engine import config_backup_runner as runner

    return _project(runner._get_retention_from_db())


def update_retention(data) -> dict:
    """保存全局保留策略并回显规范化后的值。"""
    config = normalize(data)
    from netops.engine import config_backup_runner as runner

    runner._save_retention_to_db(config)
    return config
