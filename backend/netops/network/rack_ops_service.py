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

from .services import (
    RACK_DEVICE_CREATE_FIELDS,
    RACK_DEVICE_UPDATE_FIELDS,
    RACK_FIELDS,
    as_bool,
)

BATCH_ACTIONS = ('install', 'move', 'uninstall')
BATCH_MAX_ITEMS = 100
BATCH_FIELDS = tuple(dict.fromkeys((*RACK_DEVICE_CREATE_FIELDS, *RACK_DEVICE_UPDATE_FIELDS)))
HALL_MAX_RACKS = 12
DEVICE_INDEX_MAX_RACKS = 100
# 索引只暴露设备身份键；租户、资产主键、地址与原始 LLDP 载荷一律不外带。
DEVICE_INDEX_FIELDS = (
    'id', 'name', 'physical_hostname', 'network_device_id', 'network_hostname',
)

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


def _split_device_index_ids(raw):
    """把逗号分隔的机架标识拆成去重后的列表，保持调用方顺序。"""
    result = []
    for part in str(raw or '').split(','):
        value = part.strip()
        if value and value not in result:
            result.append(value)
    return result


def _text_list(value):
    """只接受列表/元组，避免把字符串按字符拆开。"""
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item) for item in value]


def _positive_int(value, field, *, maximum):
    """把查询参数收敛为正整数；缺失或越界时抛中文 ValueError。"""
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是 1–{maximum} 的整数') from None
    if number < 1 or number > maximum:
        raise ValueError(f'{field} 必须在 1–{maximum} 之间')
    return number


def validate_u(
    conn,
    *,
    rack_ref,
    start_u,
    u_height,
    position='front',
    mount_kind='u_mount',
    exclude_asset_id='',
):
    """按机架引用与 U 位范围做只读占用预检。

    与 ``RackDeviceViewSet.validate`` 不同，这里不要求设备类型：调用方只需
    给出机架、起始 U、占用高度与安装面，适合拖拽前快速判断 U 位是否可用。
    只读取机架与占用关系，不写库，也不生成迁移批次。
    """
    reference = str(rack_ref or '').strip()
    if not reference:
        raise ValueError('必须指定机架名称、编码或 ID')
    start = _positive_int(start_u, 'start_u', maximum=200)
    height = _positive_int(u_height, 'u_height', maximum=100)
    rack = rack_service.resolve_rack_reference(conn, reference)
    if not rack:
        raise LookupError(f'机架不存在：{reference}')
    exclude_device_id = ''
    asset_id = str(exclude_asset_id or '').strip()
    if asset_id:
        row = conn.execute(
            'SELECT id FROM rack_devices WHERE asset_id = ?', (asset_id,),
        ).fetchone()
        if row:
            exclude_device_id = str(row['id'])
    result = rack_placement_service.validate(
        conn,
        rack_id=str(rack.get('id') or ''),
        device_type_id='',
        start_u=start,
        position=str(position or 'front').strip() or 'front',
        mount_kind=str(mount_kind or 'u_mount').strip() or 'u_mount',
        height_u=height,
        exclude_device_id=exclude_device_id,
        check_asset=False,
    )
    errors = _text_list(result.get('errors'))
    warnings = _text_list(result.get('warnings'))
    return {
        'valid': bool(result.get('valid')),
        'rack_id': str(rack.get('id') or ''),
        'rack_name': str(rack.get('name') or rack.get('rack_name') or ''),
        'rack_code': str(rack.get('rack_code') or ''),
        'start_u': start,
        'u_height': height,
        'position': str(position or 'front').strip() or 'front',
        'mount_kind': str(mount_kind or 'u_mount').strip() or 'u_mount',
        'reason': '; '.join(errors),
        'errors': errors,
        'warnings': warnings,
    }


def device_index(conn, rack_ids=''):
    """批量返回机架到设备身份的轻量索引，供跨柜链路映射使用。

    只返回请求里真实存在的机架，不存在的标识不会出现在结果中，避免调用方
    用空键判断机架是否存在；索引只含设备身份字段，不含凭据、地址或原始
    LLDP 载荷。
    """
    requested = _split_device_index_ids(rack_ids)
    capped = requested[:DEVICE_INDEX_MAX_RACKS]
    payload = {
        'racks': {},
        'requested_count': len(requested),
        'rack_count': 0,
        'device_count': 0,
        'limit': DEVICE_INDEX_MAX_RACKS,
        'truncated': len(requested) > DEVICE_INDEX_MAX_RACKS,
    }
    if not capped:
        return payload
    placeholders = ','.join('?' for _ in capped)
    rows = conn.execute(
        f'SELECT id FROM racks WHERE id IN ({placeholders})',
        tuple(capped),
    ).fetchall()
    known_ids = {str(row['id']) for row in rows}
    visible = [rack_id for rack_id in capped if rack_id in known_ids]
    index = rack_service.list_rack_device_index(conn, visible) if visible else {}
    payload['racks'] = {
        rack_id: [
            {key: str(item.get(key) or '') for key in DEVICE_INDEX_FIELDS}
            for item in (index.get(rack_id) or [])
            if isinstance(item, dict)
        ]
        for rack_id in visible
    }
    payload['rack_count'] = len(visible)
    payload['device_count'] = sum(len(items) for items in payload['racks'].values())
    return payload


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


# ── 机架批量创建 ─────────────────────────────────────────

RACK_BATCH_MAX_ITEMS = 50

RACK_BATCH_LABELS = {
    'name': '机架名称',
    'site_id': '所属站点',
    'datacenter': '数据中心',
    'floor': '楼层',
    'room': '机房',
    'row': '列',
    'rack_code': '机架编码',
    'total_u': 'U 数',
    'description': '描述',
    'status': '状态',
    'power_capacity_watts': '功率上限',
    'placement_strategy': '放置策略',
    'rack_type_id': '机架类型',
    'width_mm': '宽度',
    'depth_mm': '深度',
    'allow_front_rear_mount': '前后挂载',
    'mount_policy': '挂载策略',
}

RACK_BATCH_TEXT_LIMITS = {
    'name': 160,
    'site_id': 128,
    'datacenter': 128,
    'floor': 64,
    'room': 64,
    'row': 64,
    'rack_code': 64,
    'description': 500,
    'status': 32,
    'placement_strategy': 32,
    'rack_type_id': 128,
    'mount_policy': 32,
}

RACK_BATCH_INT_RANGES = {
    'total_u': (1, 100),
    'power_capacity_watts': (0, 10000000),
    'width_mm': (100, 2000),
    'depth_mm': (100, 3000),
}

RACK_BATCH_MOUNT_POLICIES = ('front_only', 'front_rear', 'full_depth')


def _batch_text(value, label, *, required=False, limit=128):
    text = str(value or '').strip()
    if required and not text:
        raise ValueError(f'{label}不能为空')
    if len(text) > limit:
        raise ValueError(f'{label}不能超过 {limit} 个字符')
    return text


def _batch_int(value, label, minimum, maximum):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{label}必须是整数')
    if number < minimum or number > maximum:
        raise ValueError(f'{label}必须在 {minimum}-{maximum} 之间')
    return number


def normalize_rack_batch_items(data):
    """按机架创建字段白名单整理批量请求；只保留显式提供的字段。"""
    if not isinstance(data, dict):
        raise ValueError('请求体必须是对象')
    raw_items = data.get('items')
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError('items 必须是非空数组')
    if len(raw_items) > RACK_BATCH_MAX_ITEMS:
        raise ValueError(f'单次最多创建 {RACK_BATCH_MAX_ITEMS} 个机架')

    normalized = []
    for index, raw in enumerate(raw_items, 1):
        if not isinstance(raw, dict):
            raise ValueError(f'第 {index} 条不是对象')
        item = {
            'name': _batch_text(
                raw.get('name'), RACK_BATCH_LABELS['name'],
                required=True, limit=RACK_BATCH_TEXT_LIMITS['name'],
            ),
            'site_id': _batch_text(
                raw.get('site_id'), RACK_BATCH_LABELS['site_id'],
                required=True, limit=RACK_BATCH_TEXT_LIMITS['site_id'],
            ),
        }
        for key in RACK_FIELDS:
            if key in ('name', 'site_id') or key not in raw:
                continue
            value = raw[key]
            if key in RACK_BATCH_TEXT_LIMITS:
                item[key] = _batch_text(
                    value, RACK_BATCH_LABELS.get(key, key),
                    limit=RACK_BATCH_TEXT_LIMITS[key],
                )
            elif key in RACK_BATCH_INT_RANGES:
                if value in (None, ''):
                    continue
                minimum, maximum = RACK_BATCH_INT_RANGES[key]
                item[key] = _batch_int(
                    value, RACK_BATCH_LABELS.get(key, key), minimum, maximum,
                )
            elif key == 'allow_front_rear_mount':
                item[key] = as_bool(value, True)

        mount_policy = item.get('mount_policy')
        if mount_policy and mount_policy not in RACK_BATCH_MOUNT_POLICIES:
            raise ValueError(
                f'第 {index} 条挂载策略仅支持 front_only、front_rear 或 full_depth'
            )
        normalized.append(item)
    return normalized


def create_rack_batch(conn, items, *, dry_run=False):
    """单事务创建机架；任一行失败整体回滚，返回逐行结果。"""
    created = []
    index = 0
    try:
        conn.execute('BEGIN')
        for index, payload in enumerate(items, 1):
            rack = rack_service.create_rack(conn, commit=False, **payload)
            created.append({
                'index': index,
                'id': str(rack.get('id') or ''),
                'name': str(rack.get('name') or ''),
                'rack_code': str(rack.get('rack_code') or ''),
                'site_id': str(rack.get('site_id') or ''),
                'total_u': rack.get('total_u'),
            })
    except Exception as exc:
        conn.rollback()
        raise RackBatchError(
            f'第 {index} 个机架创建失败：{exc}' if index else str(exc),
            items=[{
                'index': index,
                'error': 'RACK_CREATE_FAILED',
                'message': str(exc),
            }],
            status_code=409 if getattr(exc, 'status_code', None) == 409 else 400,
        ) from exc

    if dry_run:
        conn.rollback()
        return {'dry_run': True, 'items': created}
    conn.commit()
    return {'dry_run': False, 'items': created}
