"""VLAN 业务归属：字段白名单与本地校验。

站点/VRF 存在性、VLAN 站点归属与唯一性由引擎
``cmdb_service`` 维护；这里只做请求体白名单、长度与枚举校验，避免把
未知字段透传给引擎。
"""
from __future__ import annotations

BUSINESS_LEVELS = ('P1', 'P2', 'P3', 'P4')
STATUSES = ('active', 'planned', 'retired')
TEXT_LIMITS = {
    'business_system': 160,
    'department': 128,
    'owner': 128,
    'description': 500,
}
ID_LIMIT = 128
FIELDS = (
    'site_id', 'vrf_id', 'vlan_id', 'business_system', 'department',
    'owner', 'business_level', 'status', 'description',
)


def _identifier(value, field):
    text = str(value or '').strip()
    if len(text) > ID_LIMIT:
        raise ValueError(f'{field} 不能超过 {ID_LIMIT} 字')
    return text


def _text(value, field, *, required=False):
    text = str(value or '').strip()
    if required and not text:
        raise ValueError('业务系统不能为空')
    if len(text) > TEXT_LIMITS[field]:
        raise ValueError(f'{field} 不能超过 {TEXT_LIMITS[field]} 字')
    return text


def _vlan_id(value):
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('VLAN ID 必须是 1-4094 的整数') from exc
    if not 1 <= number <= 4094:
        raise ValueError('VLAN ID 必须在 1-4094 之间')
    return number


def _business_level(value, default='P3'):
    text = str(value or default).strip().upper()
    if text not in BUSINESS_LEVELS:
        raise ValueError('业务等级仅支持 P1、P2、P3 或 P4')
    return text


def _status(value, default='active'):
    text = str(value or default).strip().lower()
    if text not in STATUSES:
        raise ValueError('状态仅支持 active、planned 或 retired')
    return text


def _normalize(data, *, partial):
    if not isinstance(data, dict):
        data = {}
    if partial and not any(data.get(key) is not None for key in FIELDS):
        raise ValueError('请提供要更新的字段')
    payload = {}
    for key in ('site_id', 'vrf_id'):
        if not partial or key in data:
            payload[key] = _identifier(data.get(key), key)
    if not partial or 'vlan_id' in data:
        payload['vlan_id'] = _vlan_id(data.get('vlan_id'))
    if not partial or 'business_system' in data:
        payload['business_system'] = _text(
            data.get('business_system'), 'business_system', required=True,
        )
    for key in ('department', 'owner', 'description'):
        if not partial or key in data:
            payload[key] = _text(data.get(key), key)
    if not partial or 'business_level' in data:
        payload['business_level'] = _business_level(data.get('business_level'))
    if not partial or 'status' in data:
        payload['status'] = _status(data.get('status'))
    return payload


def normalize_create(data):
    return _normalize(data, partial=False)


def normalize_update(data):
    return _normalize(data, partial=True)


def normalize_filters(params):
    """校验列表过滤条件并返回引擎参数。"""
    status = str(params.get('status') or '').strip().lower()
    if status and status not in STATUSES:
        raise ValueError('状态仅支持 active、planned 或 retired')
    raw_vlan = params.get('vlan_id')
    vlan_id = None
    if raw_vlan not in (None, ''):
        vlan_id = _vlan_id(raw_vlan)
    q = str(params.get('q') or '').strip()[:100]
    return {
        'site_id': _identifier(params.get('site_id'), 'site_id'),
        'vrf_id': _identifier(params.get('vrf_id'), 'vrf_id'),
        'vlan_id': vlan_id,
        'q': q,
        'status': status,
    }