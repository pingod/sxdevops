"""路由邻居 SNMP 采集：按设备与协议取一次完整快照并替换事实。

引擎 ``routing_neighbor_service.collect_device_routing_neighbors_snmp`` 只支持
BGP 与 OSPF，并在返回前校验 MIB 表列完整性；本模块负责设备存在性检查、
记录归一化、中文错误收敛与「成功快照才替换」的落库语义：

- 采集成功（含明确空表）才删除该设备该协议的旧行并写入新行；
- 采集失败或快照含无法归一化的行时整体放弃，不改动已有邻居事实。

不返回团体名、凭据、设备地址或命令原文。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

PROTOCOLS = ('bgp', 'ospf')
MAX_DEVICE_ID = 128
_BEIJING_TZ = timezone(timedelta(hours=8))


def _service():
    from netops.engine.services import routing_neighbor_service

    return routing_neighbor_service


def _now_iso() -> str:
    return datetime.now(_BEIJING_TZ).isoformat(timespec='seconds')


def _text(value, limit=MAX_DEVICE_ID):
    return str(value or '').strip()[:limit]


def _int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError, OverflowError):
        return 0


def normalize_protocol(value):
    protocol = str(value or '').strip().lower()
    if protocol not in PROTOCOLS:
        raise ValueError('protocol 仅支持 bgp 或 ospf。')
    return protocol


def _record(protocol, record):
    """把一条 SNMP 记录归一化为 ``routing_neighbors`` 行；无法归一化返回 None。"""
    neighbor_ip = str(record.get('neighbor_ip') or record.get('peer_ip') or '').strip()
    local_interface = str(record.get('interface') or '').strip()
    if protocol == 'bgp':
        if not neighbor_ip:
            return None
        neighbor_id = str(record.get('router_id') or neighbor_ip).strip()
        uptime_seconds = record.get('uptime_seconds')
        return {
            'protocol': 'bgp',
            'neighbor_id': neighbor_id,
            'neighbor_ip': neighbor_ip,
            'local_interface': local_interface,
            'state': str(record.get('state') or ''),
            'uptime': '' if uptime_seconds is None else str(uptime_seconds),
            'local_as': _int(record.get('local_as')),
            'remote_as': _int(record.get('remote_as')),
            'area_id': '',
        }
    neighbor_id = str(
        record.get('router_id') or record.get('neighbor_id') or neighbor_ip
    ).strip()
    if not neighbor_id and not neighbor_ip:
        return None
    return {
        'protocol': 'ospf',
        'neighbor_id': neighbor_id or neighbor_ip,
        'neighbor_ip': neighbor_ip or neighbor_id,
        'local_interface': local_interface,
        'state': str(record.get('state') or ''),
        'uptime': '',
        'local_as': 0,
        'remote_as': 0,
        'area_id': str(record.get('area_id') or '0.0.0.0'),
    }


def _normalize_records(protocol, records):
    """归一化整份快照；任一行无法归一化即视为不完整快照。"""
    normalized = []
    for record in records:
        if not isinstance(record, dict):
            return None
        item = _record(protocol, record)
        if item is None:
            return None
        normalized.append(item)
    return normalized


def _load_device(conn, device_id):
    row = conn.execute('SELECT * FROM devices WHERE id = ?', (device_id,)).fetchone()
    device = dict(row) if row else {}
    if not device:
        raise LookupError('设备不存在。')
    return device


def _replace(conn, device_id, protocol, rows, last_updated):
    """删除该设备该协议旧行并写入本次快照，最后提交事务。"""
    conn.execute(
        'DELETE FROM routing_neighbors WHERE device_id = ? AND LOWER(protocol) = ?',
        (device_id, protocol),
    )
    unique = {}
    for item in rows:
        uid = (
            f"{device_id}_{protocol}_"
            f"{item['neighbor_ip'] or item['neighbor_id']}_{item['local_interface']}"
        )
        unique[uid] = item
    for uid, item in unique.items():
        conn.execute(
            '''INSERT INTO routing_neighbors (
                   id, device_id, protocol, neighbor_id, neighbor_ip,
                   local_interface, state, uptime, local_as, remote_as,
                   area_id, last_updated
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (
                uid,
                device_id,
                protocol,
                item['neighbor_id'],
                item['neighbor_ip'],
                item['local_interface'],
                item['state'],
                item['uptime'],
                item['local_as'],
                item['remote_as'],
                item['area_id'],
                last_updated,
            ),
        )
    conn.commit()
    return len(unique)


def collect(conn, device_id, protocol):
    """采集一次 BGP/OSPF 邻居快照并按替换语义落库。

    采集失败、快照不完整或引擎返回异常结构时抛出异常，不写库。
    """
    device_id = _text(device_id)
    if not device_id:
        raise ValueError('请提供 device_id。')
    protocol = normalize_protocol(protocol)
    device = _load_device(conn, device_id)

    try:
        result = _service().collect_device_routing_neighbors_snmp(device, protocol)
    except (ValueError, LookupError):
        raise
    except Exception as exc:  # noqa: BLE001 - 统一收敛为中文提示
        raise RuntimeError(
            '路由邻居采集失败，请检查设备 SNMP 策略、凭据与网络可达性。'
        ) from exc

    if not isinstance(result, dict):
        raise RuntimeError('路由邻居采集返回结构不合法，已保留原有邻居事实。')
    status = str(result.get('status') or '').strip().lower()
    records = result.get('records')
    if status not in {'success', 'no_neighbors'} or not isinstance(records, list):
        raise RuntimeError('路由邻居采集结果不完整，已保留原有邻居事实。')
    rows = _normalize_records(protocol, records)
    if rows is None:
        raise RuntimeError('路由邻居快照包含无法识别的记录，已保留原有邻居事实。')

    last_updated = _now_iso()
    inserted = _replace(conn, device_id, protocol, rows, last_updated)
    return {
        'device': {
            'id': str(device.get('id') or ''),
            'hostname': str(device.get('hostname') or ''),
            'ip_address': str(device.get('ip_address') or ''),
            'platform': str(device.get('platform') or ''),
        },
        'protocol': protocol,
        'status': status,
        'records': len(records),
        'inserted': inserted,
        'last_updated': last_updated,
    }
