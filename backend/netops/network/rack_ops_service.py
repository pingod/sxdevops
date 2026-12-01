"""机架批量上架/调整与端口档案的适配辅助。

引擎的 ``rack_placement_service`` 已提供占用校验、资产唯一性与冲突明细；
本模块只补批量事务边界、按资产幂等判断与端口档案读取，不重复实现布局规则。
"""
from __future__ import annotations

from netops.engine.services import (
    rack_placement_service,
    rack_port_profile_service,
    rack_service,
)

from .services import RACK_DEVICE_CREATE_FIELDS, RACK_DEVICE_UPDATE_FIELDS

BATCH_ACTIONS = ('install', 'move', 'uninstall')
BATCH_MAX_ITEMS = 100
BATCH_FIELDS = tuple(dict.fromkeys((*RACK_DEVICE_CREATE_FIELDS, *RACK_DEVICE_UPDATE_FIELDS)))
HALL_MAX_RACKS = 12

# 重复提交时，资产位于同一机架、同一 U 位且同朝向视为幂等命中。
IDEMPOTENT_FIELDS = (
    'rack_id', 'device_type_id', 'start_u', 'position', 'mount_kind', 'height_u', 'name',
)


class RackBatchError(ValueError):
    """批量操作失败，携带逐条错误供前端定位。"""

    def __init__(self, message, *, items=None, status_code=409):
        super().__init__(message)
        self.items = list(items or [])
        self.status_code = status_code


def normalize_batch_items(data):
    items = data.get('items') if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        raise ValueError('items 必须是非空数组')
    if len(items) > BATCH_MAX_ITEMS:
        raise ValueError(f'单次最多处理 {BATCH_MAX_ITEMS} 条机架操作')
    normalized = []
    for index, raw in enumerate(items, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f'第 {index} 条不是对象')
        action = str(raw.get('action') or 'install').strip().lower()
        if action not in BATCH_ACTIONS:
            raise ValueError(f'第 {index} 条操作不支持：{action}')
        item = {'action': action}
        item.update({key: raw[key] for key in BATCH_FIELDS if key in raw})
        if raw.get('id') and 'id' not in item:
            item['id'] = raw['id']
        if raw.get('device_id') and 'device_id' not in item:
            item['device_id'] = raw['device_id']
        item['_index'] = index
        normalized.append(item)
    return normalized


def _existing_by_asset(conn, asset_id):
    if not asset_id:
        return None
    row = conn.execute(
        """SELECT id, name, rack_id, device_type_id, start_u, position,
                  mount_kind, height_u
             FROM rack_devices WHERE asset_id = ? LIMIT 1""",
        (asset_id,),
    ).fetchone()
    return dict(row) if row else None


def _same_placement(existing, item):
    for field in IDEMPOTENT_FIELDS:
        if field not in item or item[field] in (None, ''):
            continue
        if str(existing.get(field) or '') != str(item[field]):
            return False
    return True


def _install_fields(item):
    missing = [
        label for field, label in (
            ('name', '设备名称'), ('rack_id', '机架'), ('device_type_id', '设备类型'),
        ) if not str(item.get(field) or '').strip()
    ]
    if missing:
        raise ValueError(f'缺少必填字段：{"、".join(missing)}')
    return {key: item[key] for key in RACK_DEVICE_CREATE_FIELDS if key in item}


def _move_fields(item):
    device_id = str(item.get('id') or item.get('device_id') or '').strip()
    if not device_id:
        raise ValueError('调整操作缺少设备 ID')
    fields = {key: item[key] for key in RACK_DEVICE_UPDATE_FIELDS if key in item}
    if item.get('rack_id'):
        fields['rack_id'] = item['rack_id']
    if item.get('device_type_id'):
        fields['device_type_id'] = item['device_type_id']
    return device_id, fields


def apply_batch(conn, items, *, dry_run=False):
    """按顺序执行批量操作；任一条失败则整体回滚。"""
    results = []
    try:
        for item in items:
            action = item['action']
            index = item['_index']
            if action == 'install':
                asset_id = str(item.get('asset_id') or '').strip()
                existing = _existing_by_asset(conn, asset_id)
                if existing:
                    if _same_placement(existing, item):
                        results.append({
                            'index': index, 'action': action, 'status': 'skipped',
                            'id': existing['id'], 'name': existing.get('name') or '',
                        })
                        continue
                    raise RackBatchError(
                        '资产已安装在机架中，请先调整或下架原记录',
                        items=[{
                            'index': index, 'action': action,
                            'error': 'ASSET_ALREADY_INSTALLED',
                            'existing_id': existing['id'],
                        }],
                    )
                placement = rack_placement_service.install(
                    conn, commit=False, **_install_fields(item),
                )
                results.append({
                    'index': index, 'action': action, 'status': 'created',
                    'id': placement.get('id'), 'name': placement.get('name') or '',
                })
            elif action == 'move':
                device_id, fields = _move_fields(item)
                placement = rack_placement_service.move(
                    conn, device_id, commit=False, **fields,
                )
                results.append({
                    'index': index, 'action': action, 'status': 'updated',
                    'id': device_id, 'name': placement.get('name') or '',
                })
            else:
                device_id = str(item.get('id') or item.get('device_id') or '').strip()
                if not device_id:
                    raise ValueError('下架操作缺少设备 ID')
                rack_placement_service.uninstall(conn, device_id, commit=False)
                results.append({
                    'index': index, 'action': action, 'status': 'removed',
                    'id': device_id,
                })
    except RackBatchError:
        conn.rollback()
        raise
    except (rack_placement_service.RackPlacementError, ValueError) as exc:
        conn.rollback()
        raise RackBatchError(
            str(exc) or '机架批量操作失败',
            items=[{
                'index': item.get('_index'),
                'action': item.get('action'),
                'error': getattr(exc, 'code', None) or 'PLACEMENT_CONFLICT',
                'details': getattr(exc, 'details', None) or {},
            }],
        ) from exc

    if dry_run:
        conn.rollback()
        return {'dry_run': True, 'items': results}
    conn.commit()
    return {'dry_run': False, 'items': results}


def port_profile(conn, device_id):
    placement = rack_placement_service.get_placement(conn, device_id)
    enriched = rack_port_profile_service.enrich_rack_devices_with_port_profiles(
        conn, [placement],
    )[0]
    return {
        'placement': placement,
        'profile': enriched.get('physical_port_profile') or {
            'source': 'CMDB+SNMP',
            'total_ports': 0,
            'up_count': 0,
            'down_count': 0,
            'sampled_at': None,
            'slots': [],
            'ports': [],
        },
    }


def parse_rack_ids(raw):
    """解析 ``ids`` 查询参数：逗号分隔、去重、最多 ``HALL_MAX_RACKS`` 个。"""
    if isinstance(raw, (list, tuple)):
        values = [str(value) for value in raw]
    else:
        values = str(raw or '').split(',')
    ids = []
    for value in values:
        rack_id = value.strip()
        if rack_id and rack_id not in ids:
            ids.append(rack_id)
    if len(ids) > HALL_MAX_RACKS:
        raise ValueError(f'单次最多加载 {HALL_MAX_RACKS} 个机架')
    return ids


def hall_layout(conn, *, rack_ids=None, site_id='', room='', q=''):
    """多机架布局读模型，供三维编排视图一次取回多个机架。

    显式 ``ids`` 时逐个校验机架存在；否则按站点/机房与关键词取最近更新的
    前 ``HALL_MAX_RACKS`` 个机架。端口档案不参与编排，读取时跳过以减少
    SNMP 聚合开销。
    """
    explicit = parse_rack_ids(rack_ids)
    if explicit:
        racks = []
        for rack_id in explicit:
            try:
                racks.append(rack_service.get_rack(conn, rack_id))
            except (LookupError, ValueError) as exc:
                raise LookupError(f'机架不存在：{rack_id}') from exc
        total = len(racks)
    else:
        payload = rack_service.list_rack_summaries(
            conn,
            page=1,
            page_size=HALL_MAX_RACKS,
            keyword=str(q or '').strip(),
            site_id=str(site_id or '').strip(),
            room=str(room or '').strip(),
        )
        racks = list(payload.get('items') or [])
        total = int(payload.get('total') or len(racks))

    layouts = []
    for rack in racks:
        layouts.append(rack_service.get_rack_layout(
            conn,
            str(rack.get('id') or ''),
            include_ports=False,
            rack=rack,
        ))
    return {
        'items': layouts,
        'total': total,
        'limit': HALL_MAX_RACKS,
        'truncated': total > len(layouts),
    }
