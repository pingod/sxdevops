"""FHRP 组当前 HSRP/VRRP 观测状态（只读适配层）。

复用引擎 ``ipam_current_fhrp_projection_service`` 与
``ipam_current_fhrp_observation_service``，按组内成员与协议/组号/地址族
过滤当前 SNMP 观测，并附带每台成员的最近采集状态。不写库、不触发采集、
不创建或修改正式 VIP 记录。
"""
from __future__ import annotations

from typing import Any

from . import fhrp_ops

MAX_ITEMS = 500
MAX_TEXT = 200

_OBSERVATION_FIELDS = (
    'id', 'device_id', 'device_name', 'hostname', 'site_name',
    'address_space_id', 'address_space_name', 'scope_status', 'scope_reason',
    'protocol', 'group_id', 'address_family', 'interface_name',
    'normalized_interface_name', 'priority', 'state', 'master_address',
    'virtual_ip', 'virtual_mac', 'generation', 'observed_at',
    'last_success_at', 'collection_status', 'coverage_complete',
    'evidence_status',
)
_STATE_FIELDS = (
    'device_id', 'protocol', 'latest_status', 'latest_attempt_generation',
    'last_success_generation', 'last_attempt_at', 'last_completed_at',
    'last_success_at', 'current_row_count', 'last_error_code', 'updated_at',
)


def _text(value, limit: int = MAX_TEXT) -> str:
    return str(value if value is not None else '').strip()[:limit]


def _row_dict(row) -> dict[str, Any]:
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _int_value(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _project_observation(row) -> dict[str, Any]:
    raw = _row_dict(row)
    result: dict[str, Any] = {}
    for field in _OBSERVATION_FIELDS:
        value = raw.get(field)
        if field in {'group_id', 'address_family', 'generation'}:
            result[field] = _int_value(value)
        elif field == 'priority':
            result[field] = None if value is None else _int_value(value)
        elif field == 'coverage_complete':
            result[field] = bool(value)
        else:
            result[field] = _text(value)
    return result


def _project_state(row) -> dict[str, Any]:
    raw = _row_dict(row)
    result: dict[str, Any] = {}
    for field in _STATE_FIELDS:
        value = raw.get(field)
        if field in {
            'latest_attempt_generation', 'last_success_generation',
            'current_row_count',
        }:
            result[field] = _int_value(value)
        else:
            result[field] = _text(value)
    return result


def current_group(conn, group_id) -> dict[str, Any]:
    """返回指定冗余组的当前观测与成员采集状态。"""
    group = fhrp_ops.get_group(str(group_id or '').strip())
    protocol = _text(group.get('protocol'), 32).lower()
    group_number = _text(group.get('group_id'), 100)
    address_family = _int_value(group.get('address_family'))
    members = [
        member for member in group.get('members') or []
        if isinstance(member, dict) and _text(member.get('device_id'))
    ]
    payload = {
        'id': _text(group.get('id'), 128),
        'protocol': protocol,
        'group_id': group_number,
        'address_family': address_family,
        'member_count': len(members),
        'items': [],
        'collection_states': [],
    }
    if protocol not in {'hsrp', 'vrrp'} or not members:
        return payload

    identities = {
        (
            _text(member.get('device_id')),
            _text(
                member.get('normalized_interface_name')
                or member.get('interface_name')
            ).casefold(),
        )
        for member in members
    }
    device_names = {
        _text(member.get('device_id')): _text(
            member.get('device_name') or member.get('device_id')
        )
        for member in members
    }
    device_ids = sorted(device_names)

    from netops.engine.services.ipam_current_fhrp_observation_service import (
        get_current_fhrp_collection_states,
    )
    from netops.engine.services.ipam_current_fhrp_projection_service import (
        list_current_fhrp_observation_projection,
    )

    observations = list_current_fhrp_observation_projection(
        conn, device_ids=device_ids, protocol=protocol,
    )
    items = []
    for observation in observations or []:
        raw = _row_dict(observation)
        identity = (
            _text(raw.get('source_device_id') or raw.get('device_id')),
            _text(
                raw.get('normalized_interface_name') or raw.get('interface_name')
            ).casefold(),
        )
        if identity not in identities:
            continue
        if _text(raw.get('protocol'), 32).lower() != protocol:
            continue
        if _text(raw.get('group_id'), 100) != group_number:
            continue
        if _int_value(raw.get('address_family')) != address_family:
            continue
        items.append(_project_observation(raw))
        if len(items) >= MAX_ITEMS:
            break

    states = []
    for state in get_current_fhrp_collection_states(
        conn, device_ids=device_ids, protocol=protocol,
    ) or []:
        raw = _row_dict(state)
        device_id = _text(raw.get('device_id'))
        if device_id not in device_names:
            continue
        states.append({**_project_state(raw), 'device_name': device_names[device_id]})

    payload['items'] = items
    payload['collection_states'] = states
    return payload
