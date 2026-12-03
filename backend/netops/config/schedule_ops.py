"""配置备份全局调度策略：读取、校验、保存与执行预览。"""
from __future__ import annotations

DEFAULT_SCHEDULE = {'enabled': True, 'cron': '0 2 * * *'}
MAX_CRON_LENGTH = 100
PREVIEW_DEFAULT = 10
PREVIEW_MIN = 1
PREVIEW_MAX = 50


def normalize_enabled(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ('true', '1', 'yes', 'on'):
            return True
        if normalized in ('false', '0', 'no', 'off'):
            return False
    raise ValueError('enabled 必须是布尔值。')


def normalize_cron(value) -> str:
    cron = str(value or '').strip()
    if not cron:
        raise ValueError('cron 表达式不能为空。')
    if len(cron) > MAX_CRON_LENGTH:
        raise ValueError(f'cron 表达式不能超过 {MAX_CRON_LENGTH} 个字符。')
    try:
        from croniter import croniter
    except ImportError:  # pragma: no cover - 运行环境缺失依赖
        raise ValueError('当前环境缺少 cron 解析依赖，无法校验调度表达式。') from None
    if not croniter.is_valid(cron):
        raise ValueError('cron 表达式无效，请使用标准 5 段格式。')
    return cron


def normalize_preview_count(value) -> int:
    if value in (None, ''):
        return PREVIEW_DEFAULT
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError(f'n 必须是 {PREVIEW_MIN}–{PREVIEW_MAX} 的整数。')
    try:
        count = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'n 必须是 {PREVIEW_MIN}–{PREVIEW_MAX} 的整数。') from None
    if count < PREVIEW_MIN or count > PREVIEW_MAX:
        raise ValueError(f'n 必须在 {PREVIEW_MIN}–{PREVIEW_MAX} 之间。')
    return count


def _project_schedule(raw) -> dict:
    payload = raw if isinstance(raw, dict) else {}
    cron = str(payload.get('cron') or '').strip()
    if not cron:
        try:
            cron = f"{int(payload.get('minute', 0))} {int(payload.get('hour', 2))} * * *"
        except (TypeError, ValueError):
            cron = DEFAULT_SCHEDULE['cron']
    return {'enabled': bool(payload.get('enabled', True)), 'cron': cron}


def get_schedule() -> dict:
    from netops.engine import config_backup_runner as runner

    return _project_schedule(runner.get_schedule())


def update_schedule(data) -> dict:
    """校验并保存调度策略，同时让引擎刷新默认策略的定时任务。"""
    payload = data if isinstance(data, dict) else {}
    config = {
        'enabled': normalize_enabled(payload.get('enabled', True)),
        'cron': normalize_cron(payload.get('cron', DEFAULT_SCHEDULE['cron'])),
    }
    from netops.engine import config_backup_runner as runner

    runner._save_schedule_to_db(config)
    runner.reschedule_backup(config)
    return config


def get_preview(count) -> dict:
    from netops.engine import config_backup_runner as runner

    result = runner.preview_schedule(normalize_preview_count(count))
    payload = result if isinstance(result, dict) else {}
    devices = []
    for row in payload.get('devices') or []:
        if not isinstance(row, dict):
            continue
        devices.append({
            'id': str(row.get('id') or ''),
            'hostname': str(row.get('hostname') or ''),
            'ip_address': str(row.get('ip_address') or ''),
            'platform': str(row.get('platform') or ''),
            'status': str(row.get('status') or ''),
        })
    try:
        device_count = int(payload.get('device_count'))
    except (TypeError, ValueError):
        device_count = len(devices)
    return {
        **_project_schedule(payload),
        'upcoming': [str(item) for item in (payload.get('upcoming') or [])],
        'devices': devices,
        'device_count': device_count,
    }
