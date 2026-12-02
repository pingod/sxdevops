"""SNMP 型号指标模板管理。

列表、详情、创建、更新、删除、设备绑定与官方预置都复用引擎
``snmp_metric_profile_service`` 与 ``snmp_preset_service``。适配层只做参数
收敛、字段白名单与中文错误翻译：模板里的 OID 属于采集定义，不是凭据，
响应不会带出任何 SNMP 团体名、密码或 Vault 路径。
"""
from __future__ import annotations

MAX_SEARCH = 128
MAX_PROFILE_ID = 128
MAX_PRESET_ID = 160
MAX_DEVICE_IDS = 500
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

_PROFILE_FIELDS = (
    'profile_id', 'vendor', 'model', 'template_name', 'source',
    'official_preset_id', 'metric_keys', 'configured', 'cpu_oid',
    'memory_oid', 'verification_status', 'interface_configured',
    'interface_verification_status', 'collector_status',
    'hardware_collector_status', 'interface_collector_status',
    'bound_device_count', 'inventory_device_count', 'unbound_device_count',
    'profile_applied_device_count', 'blocked_device_count', 'platforms',
    'model_pattern', 'software_version_scope', 'min_version', 'max_version',
    'excluded_versions', 'scope_priority', 'sample_device_id',
    'sample_device_status', 'last_test_at', 'last_test_device_id',
    'last_test_message', 'interface_last_test_at',
    'interface_last_test_device_id', 'interface_last_test_message',
    'updated_at', 'updated_by',
)

_DETAIL_FIELDS = _PROFILE_FIELDS + (
    'metric_definitions', 'interface_config',
)

_PRESET_FIELDS = (
    'id', 'vendor', 'model', 'category', 'description', 'platforms',
    'supported_platforms', 'firmware_scope', 'testable',
)

_DEVICE_FIELDS = (
    'device_id', 'hostname', 'ip_address', 'vendor', 'platform', 'model',
    'version', 'status', 'profile_id',
)


def _service():
    from netops.engine.services import snmp_metric_profile_service

    return snmp_metric_profile_service


def _preset_service():
    from netops.engine.services import snmp_preset_service

    return snmp_preset_service


def _text(value, label, max_length):
    text = str(value or '').strip()
    if len(text) > max_length:
        raise ValueError(f'{label}长度不能超过 {max_length} 个字符。')
    return text


def _page_params(params):
    params = params or {}
    raw_page = params.get('page')
    if raw_page in (None, ''):
        page = 1
    else:
        try:
            page = int(raw_page)
        except (TypeError, ValueError):
            raise ValueError('page 必须是正整数。') from None
        if page < 1:
            raise ValueError('page 必须是正整数。')
    raw_size = params.get('page_size') or params.get('limit')
    if raw_size in (None, ''):
        page_size = DEFAULT_PAGE_SIZE
    else:
        try:
            page_size = int(raw_size)
        except (TypeError, ValueError):
            raise ValueError(f'page_size 必须在 1 到 {MAX_PAGE_SIZE} 之间。') from None
        if not 1 <= page_size <= MAX_PAGE_SIZE:
            raise ValueError(f'page_size 必须在 1 到 {MAX_PAGE_SIZE} 之间。')
    return page, page_size


def _translate_error(exc):
    """把引擎的英文异常收敛为中文 DRF 可翻译异常。"""
    message = str(exc or '').strip()
    lowered = message.casefold()
    if 'still bound' in lowered:
        return FileExistsError('模板仍绑定设备，请先解绑后再删除。')
    if 'not found' in lowered:
        return LookupError('指标模板不存在。')
    if 'read-only' in lowered:
        return ValueError('官方模板只读，请先克隆为自定义模板后再编辑。')
    if 'must be verified before it can be applied' in lowered:
        return ValueError('该官方预置尚未通过验证，暂不能应用。')
    if 'model is required' in lowered:
        return ValueError('请提供型号（model）。')
    if 'at least one hardware metric' in lowered:
        return ValueError('请至少配置一项硬件指标或接口 OID 定义。')
    if 'device not found' in lowered:
        return LookupError('设备不存在。')
    if 'incompatible' in lowered:
        return ValueError('设备型号或平台与模板适用范围不匹配。')
    if 'not bound' in lowered:
        return ValueError('设备未绑定该模板。')
    if 'at least one device_id' in lowered:
        return ValueError('请至少选择一个设备。')
    if 'preset_id is required' in lowered:
        return ValueError('preset_id 不能为空。')
    return ValueError('指标模板参数不合法，请检查指标定义与适用范围。')


def _call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except (ValueError, LookupError) as exc:
        raise _translate_error(exc) from exc


def _pick(item, fields):
    source = item if isinstance(item, dict) else {}
    return {field: source.get(field) for field in fields}


def _profile_item(item):
    payload = _pick(item, _PROFILE_FIELDS)
    payload['configured'] = bool(payload.get('configured'))
    payload['interface_configured'] = bool(payload.get('interface_configured'))
    payload['metric_keys'] = list(payload.get('metric_keys') or [])
    payload['platforms'] = list(payload.get('platforms') or [])
    return payload


def _find_profile(conn, profile_id):
    profile_id = _text(profile_id, 'profile_id', MAX_PROFILE_ID)
    if not profile_id:
        raise ValueError('profile_id 不能为空。')
    for item in _call(_service().list_model_metric_profiles, conn, ''):
        if str(item.get('profile_id') or '') == profile_id:
            return item
    raise LookupError('指标模板不存在。')


def _raw_profile_id(result):
    """引擎写操作返回原始表行，这里统一取出模板 ID。"""
    if not isinstance(result, dict):
        return ''
    return str(result.get('profile_id') or result.get('id') or '').strip()


def _canonical(conn, profile_id):
    """写操作后按列表口径回读，避免把引擎原始列直接暴露给前端。"""
    return _profile_item(_find_profile(conn, profile_id))


def list_profiles(conn, params):
    page, page_size = _page_params(params)
    search = _text((params or {}).get('search'), 'search', MAX_SEARCH)
    result = _call(
        _service().list_model_metric_profiles_page, conn, search, page, page_size,
    )
    return {
        'items': [_profile_item(item) for item in result.get('items') or []],
        'total': int(result.get('total') or 0),
        'page': int(result.get('page') or page),
        'page_size': int(result.get('page_size') or page_size),
        'total_pages': int(result.get('total_pages') or 1),
    }


def get_profile(conn, profile_id):
    item = _find_profile(conn, profile_id)
    mapping = _call(_service().get_model_metric_profile_mapping, conn, profile_id)
    payload = _pick(item, _DETAIL_FIELDS)
    payload['metric_definitions'] = _metric_definitions(conn, profile_id)
    payload['interface_config'] = mapping.get('interface_config') or {}
    payload['configured'] = bool(payload.get('configured'))
    payload['interface_configured'] = bool(payload.get('interface_configured'))
    payload['metric_keys'] = list(payload.get('metric_keys') or [])
    payload['platforms'] = list(payload.get('platforms') or [])
    payload['mapping'] = _pick(mapping, (
        'collector_status', 'hardware_collector_status',
        'interface_collector_status', 'matched_device_count',
        'bound_device_count', 'inventory_device_count',
        'unbound_device_count', 'profile_applied_device_count',
        'blocked_device_count', 'same_model_other_vendor_count',
        'truncated',
    ))
    payload['devices'] = [
        _pick(device, _DEVICE_FIELDS) for device in mapping.get('devices') or []
    ]
    return payload


def _metric_definitions(conn, profile_id):
    """只解码指标定义，不把原始表行（含 OID 列与审计列）返回给前端。"""
    row = conn.execute(
        'SELECT * FROM snmp_metric_profiles WHERE id = ?', (profile_id,),
    ).fetchone()
    if not row:
        raise LookupError('指标模板不存在。')
    definitions = _call(_service().profile_metric_definitions, row)
    return definitions if isinstance(definitions, dict) else {}


def list_devices(conn, profile_id):
    _find_profile(conn, profile_id)
    rows = _call(_service().list_model_metric_profile_devices, conn, profile_id)
    return {
        'items': [_pick(row, _DEVICE_FIELDS) for row in rows],
        'total': len(rows),
    }


def create_profile(conn, payload, actor=''):
    payload = payload if isinstance(payload, dict) else {}
    result = _call(_service().create_model_metric_profile, conn, payload, actor)
    profile_id = _raw_profile_id(result)
    conn.commit()
    return _canonical(conn, profile_id)


def update_profile(conn, profile_id, payload, actor=''):
    _find_profile(conn, profile_id)
    payload = payload if isinstance(payload, dict) else {}
    _call(
        _service().update_model_metric_profile, conn, profile_id, payload, actor,
    )
    conn.commit()
    return _canonical(conn, profile_id)


def delete_profile(conn, profile_id):
    _find_profile(conn, profile_id)
    _call(_service().delete_model_metric_profile, conn, profile_id)
    conn.commit()
    return {'profile_id': profile_id, 'deleted': True}


def _device_ids(value):
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, (list, tuple, set, frozenset)):
        values = list(value)
    elif value is None:
        values = []
    else:
        raise ValueError('device_ids 必须是设备 ID 列表。')
    normalized = []
    for raw in values:
        device_id = _text(raw, 'device_id', MAX_PROFILE_ID)
        if device_id and device_id not in normalized:
            normalized.append(device_id)
    if not normalized:
        raise ValueError('请至少选择一个设备。')
    if len(normalized) > MAX_DEVICE_IDS:
        raise ValueError(f'单次最多绑定 {MAX_DEVICE_IDS} 个设备。')
    return normalized


def bind_devices(conn, profile_id, device_ids):
    _find_profile(conn, profile_id)
    ids = _device_ids(device_ids)
    result = _call(
        _service().bind_model_metric_profile, conn, profile_id, ids,
    )
    conn.commit()
    return {
        'profile_id': profile_id,
        'device_ids': ids,
        'bound_device_count': int(result.get('bound_device_count') or 0),
    }


def unbind_devices(conn, profile_id, device_ids):
    _find_profile(conn, profile_id)
    ids = _device_ids(device_ids)
    result = _call(
        _service().unbind_model_metric_profile, conn, profile_id, ids,
    )
    conn.commit()
    return {
        'profile_id': profile_id,
        'device_ids': ids,
        'bound_device_count': int(result.get('bound_device_count') or 0),
    }


def _optional_flag(value):
    if value is None or value == '':
        return None
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on', 'passed'}


def mark_test(conn, profile_id, payload):
    _find_profile(conn, profile_id)
    payload = payload if isinstance(payload, dict) else {}
    device_id = _text(payload.get('device_id'), 'device_id', MAX_PROFILE_ID)
    hardware = _optional_flag(
        payload.get('hardware_passed', payload.get('passed')),
    )
    interface = _optional_flag(payload.get('interface_passed'))
    if hardware is None and interface is None:
        raise ValueError('请至少提供 hardware_passed 或 interface_passed。')
    if device_id and not _device_exists(conn, device_id):
        raise LookupError('设备不存在。')
    _call(
        _service().mark_model_metric_profile_test,
        conn, profile_id, device_id,
        hardware_passed=hardware,
        interface_passed=interface,
        message=_text(payload.get('message'), 'message', 500),
        interface_message=_text(payload.get('interface_message'), 'interface_message', 500),
    )
    conn.commit()
    return _canonical(conn, profile_id)


def _device_exists(conn, device_id):
    row = conn.execute(
        'SELECT id FROM devices WHERE id = ?', (device_id,),
    ).fetchone()
    return bool(row)


def list_official_presets():
    items = []
    for preset in _preset_service().list_preset_profiles():
        payload = _pick(preset, _PRESET_FIELDS)
        definitions = preset.get('metric_definitions') or {}
        payload['metric_keys'] = sorted(definitions) if isinstance(definitions, dict) else []
        payload['interface_configured'] = bool(preset.get('interface_config'))
        payload['testable'] = preset.get('testable') is not False
        items.append(payload)
    return {'items': items, 'total': len(items)}


def apply_official_preset(conn, preset_id, actor=''):
    preset_id = _text(preset_id, 'preset_id', MAX_PRESET_ID)
    if not preset_id:
        raise ValueError('preset_id 不能为空。')
    result = _call(
        _service().apply_official_model_preset, conn, preset_id, actor,
    )
    profile_id = _raw_profile_id(result)
    applied_mode = result.get('applied_mode') if isinstance(result, dict) else ''
    conn.commit()
    payload = _canonical(conn, profile_id)
    payload['applied_mode'] = applied_mode
    payload['applied_preset_id'] = preset_id
    return payload
