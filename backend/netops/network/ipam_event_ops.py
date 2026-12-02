"""IPAM / 拓扑事件触发增量刷新（适配层）。

外部 syslog / SNMP Trap 转发器（rsyslog、snmptrapd、Alertmanager）把设备侧
事件投递到本适配层，由引擎 ``ipam_event_refresh_service`` 完成事件分类、
按设备去抖与定向失效：

- ``config_change``：配置变更，失效 IPAM 前缀索引并排队接口增量刷新；
- ``link_state_change``：链路 up/down，失效索引并排队拓扑增量刷新；
- ``lldp_change``：LLDP 邻居变化，排队拓扑增量刷新；
- ``device_reboot``：设备重启，失效索引并排队拓扑与接口增量刷新。

本适配层负责：参数校验与中文错误收敛、按调用者资源范围解析并校验目标
设备、把引擎结果翻译为中文标签，并在 ``audit_events`` 写入一条
``ipam.event_refresh`` 记录供页面回看。不返回引擎原始异常或设备管理地址
以外的内部字段。
"""
from __future__ import annotations

import ipaddress
import json
from typing import Any

MAX_MESSAGE = 2000
MAX_TEXT = 200
MAX_HOSTNAME = 255
MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20
MAX_SCAN = 500
DEFAULT_DEBOUNCE_SECONDS = 30
MAX_DEBOUNCE_SECONDS = 300

EVENT_TYPES = ('config_change', 'link_state_change', 'lldp_change', 'device_reboot')

EVENT_TYPE_LABELS = {
    'config_change': '配置变更',
    'link_state_change': '链路状态变化',
    'lldp_change': 'LLDP 邻居变化',
    'device_reboot': '设备重启',
    'ignored': '未识别事件',
}

ACTION_LABELS = {
    'invalidated_radix_index': '已失效 IPAM 前缀索引',
    'queued_single_device_topology_refresh': '已排队拓扑增量刷新',
    'queued_single_device_interface_refresh': '已排队接口增量刷新',
}

REASON_UNRECOGNIZED = '无法识别的事件类型，请指定事件类型或提供包含已知关键字的原始消息。'
REASON_DEVICE_NOT_FOUND = '未找到匹配的设备，请检查设备 ID、IP 或主机名。'

AUDIT_EVENT_TYPE = 'ipam.event_refresh'


def _row_get(row, key, index=0):
    if row is None:
        return None
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        pass
    try:
        return row[index]
    except (IndexError, TypeError):
        return None


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _service():
    from netops.engine.services import ipam_event_refresh_service

    return ipam_event_refresh_service


def page_params(page, page_size) -> tuple[int, int]:
    try:
        page_no = int(page or 1)
    except (TypeError, ValueError):
        page_no = 1
    try:
        size = int(page_size or DEFAULT_PAGE_SIZE)
    except (TypeError, ValueError):
        size = DEFAULT_PAGE_SIZE
    return max(page_no, 1), min(max(size, 1), MAX_PAGE_SIZE)


def _debounce_seconds(value) -> int:
    if value in (None, ''):
        return DEFAULT_DEBOUNCE_SECONDS
    try:
        seconds = int(float(value))
    except (TypeError, ValueError):
        raise ValueError(
            f'去抖时间需为 0–{MAX_DEBOUNCE_SECONDS} 秒的整数。'
        ) from None
    if seconds < 0 or seconds > MAX_DEBOUNCE_SECONDS:
        raise ValueError(f'去抖时间需为 0–{MAX_DEBOUNCE_SECONDS} 秒的整数。')
    return seconds


def normalize_payload(data) -> dict[str, Any]:
    """校验并规范化事件注入参数；非法值抛 ``ValueError``（中文说明）。"""
    data = data if isinstance(data, dict) else {}
    event_type = _clean(data.get('event_type'), 40).lower()
    if event_type in ('', 'auto'):
        event_type = ''
    elif event_type not in EVENT_TYPES:
        raise ValueError(
            '事件类型只接受 config_change、link_state_change、lldp_change 或 device_reboot。'
        )

    raw_message = str(data.get('raw_message') or '').strip()
    if len(raw_message) > MAX_MESSAGE:
        raise ValueError(f'原始消息不能超过 {MAX_MESSAGE} 个字符。')

    device_id = _clean(data.get('device_id'))
    device_ip = _clean(data.get('device_ip'), 64)
    hostname = _clean(data.get('hostname'), MAX_HOSTNAME)
    if not (device_id or device_ip or hostname):
        raise ValueError('设备 ID、设备 IP 与主机名至少填写一项。')
    if device_ip:
        try:
            ipaddress.ip_address(device_ip)
        except ValueError:
            raise ValueError('设备 IP 不是合法地址。') from None
    if not event_type and not raw_message:
        raise ValueError('未指定事件类型时必须提供原始消息。')

    return {
        'event_type': event_type,
        'raw_message': raw_message,
        'device_id': device_id,
        'device_ip': device_ip,
        'hostname': hostname,
        'debounce_seconds': _debounce_seconds(data.get('debounce_seconds')),
    }


def resolve_device(conn, user, *, device_id='', device_ip='', hostname=''):
    """按 ID / IP / 主机名解析设备，并按调用者范围校验；不存在返回 ``None``。

    越权访问由 ``enforce_loaded_resource`` 抛出 403，不在此处吞掉。
    """
    if device_id:
        clause, param = 'd.id = ?', device_id
    elif device_ip:
        clause, param = 'TRIM(d.ip_address) = ?', device_ip
    else:
        clause, param = 'LOWER(TRIM(d.hostname)) = LOWER(?)', hostname

    row = conn.execute(
        f"""SELECT d.id, d.hostname, d.ip_address, d.site_id, d.device_group_id,
                   COALESCE(s.tenant_id, '') AS site_tenant_id
              FROM devices d
              LEFT JOIN sites s ON s.id = d.site_id
             WHERE {clause}
             LIMIT 1""",
        (param,),
    ).fetchone()
    if not row:
        return None

    device = {
        'id': _clean(_row_get(row, 'id')),
        'hostname': _clean(_row_get(row, 'hostname'), MAX_HOSTNAME),
        'ip_address': _clean(_row_get(row, 'ip_address'), 64),
        'site_id': _clean(_row_get(row, 'site_id')),
        'device_group_id': _clean(_row_get(row, 'device_group_id')),
        'site_tenant_id': _clean(_row_get(row, 'site_tenant_id')),
    }

    from netops.engine.services.rack_scope_service import enforce_loaded_resource

    enforce_loaded_resource(user if isinstance(user, dict) else {}, device, 'asset', 'update')
    return device


def _device_public(device: dict | None) -> dict[str, str]:
    if not device:
        return {}
    return {
        'id': device['id'],
        'hostname': device['hostname'],
        'ip_address': device['ip_address'],
    }


def _result(
    *, accepted: bool, event_type: str, debounced: bool = False,
    device: dict | None = None, actions=None, reason: str = '',
) -> dict[str, Any]:
    actions = list(actions or [])
    return {
        'accepted': accepted,
        'debounced': bool(debounced),
        'event_type': event_type,
        'event_type_label': EVENT_TYPE_LABELS.get(event_type, event_type),
        'device': _device_public(device),
        'actions': actions,
        'action_labels': [ACTION_LABELS.get(item, item) for item in actions],
        'reason': reason,
    }


def ingest(conn, user, data, *, actor: str = '') -> dict[str, Any]:
    """校验、去抖并执行一次事件触发增量刷新；返回中文标注的结果。"""
    payload = normalize_payload(data)
    service = _service()

    classified = service.classify_network_event(
        payload['event_type'], payload['raw_message'],
    )
    if classified == 'ignored':
        return _result(
            accepted=False, event_type='ignored', reason=REASON_UNRECOGNIZED,
        )

    device = resolve_device(
        conn, user,
        device_id=payload['device_id'],
        device_ip=payload['device_ip'],
        hostname=payload['hostname'],
    )
    if device is None:
        return _result(
            accepted=False, event_type=classified, reason=REASON_DEVICE_NOT_FOUND,
        )

    result = service.ingest_network_change_event(
        event_type=payload['event_type'],
        raw_message=payload['raw_message'],
        device_id=device['id'],
        debounce_seconds=payload['debounce_seconds'],
    ) or {}
    accepted = bool(result.get('accepted'))
    debounced = bool(result.get('debounced'))
    actions = [str(item) for item in (result.get('actions') or [])]

    response = _result(
        accepted=accepted,
        event_type=str(result.get('event_type') or classified),
        debounced=debounced,
        device=device,
        actions=actions,
        reason='' if accepted else REASON_UNRECOGNIZED,
    )

    if accepted and not debounced:
        _write_audit(conn, device, response, actor=actor)
    return response


def _write_audit(conn, device: dict, response: dict, *, actor: str) -> None:
    """把已生效的事件写入 ``audit_events``，供页面回看。"""
    from netops.engine.services.audit_service import log_audit_event

    host = device.get('hostname') or device.get('ip_address') or device.get('id') or ''
    action_text = '、'.join(response['action_labels']) or '无后续动作'
    log_audit_event(
        event_type=AUDIT_EVENT_TYPE,
        category='ipam',
        severity='info',
        status='success',
        summary=f"{response['event_type_label']}：{host}，{action_text}",
        actor_id=actor or 'system',
        actor_username=actor or 'system',
        target_type='device',
        target_id=device.get('id') or '',
        target_name=host,
        device_id=device.get('id') or '',
        details={
            'event_type': response['event_type'],
            'actions': response['actions'],
            'hostname': device.get('hostname') or '',
        },
        conn=conn,
    )
    conn.commit()


def _visible_device_ids(conn, user) -> set[str] | None:
    """返回授权设备集合；``None`` 表示不受限。"""
    from netops.engine.services.rack_scope_service import (
        allowed_resource_scope,
        device_scope_predicate,
    )

    scope = allowed_resource_scope(conn, user if isinstance(user, dict) else {}, 'asset', 'view')
    if scope.site_ids is None and scope.device_group_ids is None:
        return None
    predicate, params = device_scope_predicate(scope, device_alias='d')
    if not predicate:
        return set()
    rows = conn.execute(
        f'SELECT d.id FROM devices d WHERE {predicate}', tuple(params),
    ).fetchall() or []
    visible = {str(_row_get(row, 'id') or '').strip() for row in rows}
    visible.discard('')
    return visible


def _parse_details(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        data = json.loads(raw or '{}')
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def list_events(conn, user, *, page=1, page_size=DEFAULT_PAGE_SIZE,
                device_id='') -> dict[str, Any]:
    """分页返回最近的事件触发记录（按调用者设备范围收敛）。"""
    page_no, size = page_params(page, page_size)
    target = _clean(device_id)

    clauses = ['event_type = ?']
    params: list[Any] = [AUDIT_EVENT_TYPE]
    if target:
        clauses.append('device_id = ?')
        params.append(target)
    where_sql = ' AND '.join(clauses)

    rows = conn.execute(
        f"""SELECT id, device_id, target_name, actor_username, summary,
                   details_json, created_at
              FROM audit_events
             WHERE {where_sql}
             ORDER BY created_at DESC, id DESC
             LIMIT ?""",
        tuple([*params, MAX_SCAN]),
    ).fetchall() or []

    visible = _visible_device_ids(conn, user)
    entries: list[dict] = []
    for row in rows:
        device_pk = _clean(_row_get(row, 'device_id'))
        if visible is not None and device_pk not in visible:
            continue
        details = _parse_details(_row_get(row, 'details_json'))
        event_type = _clean(details.get('event_type'), 40)
        actions = [str(item) for item in (details.get('actions') or [])]
        entries.append({
            'id': _clean(_row_get(row, 'id')),
            'device_id': device_pk,
            'device_name': _clean(_row_get(row, 'target_name'), MAX_HOSTNAME),
            'event_type': event_type,
            'event_type_label': EVENT_TYPE_LABELS.get(event_type, event_type or '未识别事件'),
            'actions': actions,
            'action_labels': [ACTION_LABELS.get(item, item) for item in actions],
            'actor': _clean(_row_get(row, 'actor_username'), 150),
            'created_at': _clean(_row_get(row, 'created_at'), 40),
        })

    total = len(entries)
    start = (page_no - 1) * size
    return {
        'items': entries[start:start + size],
        'total': total,
        'page': page_no,
        'page_size': size,
        'truncated': len(rows) >= MAX_SCAN,
    }
