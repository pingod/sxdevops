"""VLAN 端口与终端明细、VLAN 清单导出（只读适配层）。

对齐引擎 ``cmdb_service.get_vlan_details`` 与 ``cmdb_service.export_vlans`` 的口径：

- ``details`` 返回单个 VLAN 的接入端口与 ARP/MAC 终端明细，以及端口数、
  无描述端口数、ARP/MAC 条数与各类采集时间等计数元数据；支持按站点与设备
  限定。观测型 VLAN（``cmdb-vlan-observed:<站点>:<VLAN>``）同样可用。
- ``export`` 返回与 UI 分页无关的完整行式清单：每个接入接口一行，没有接入
  接口时输出网关行，ARP/MAC 观测聚合为文本，供 CSV 导出。

两个接口都按调用者的资源范围收敛：站点授权要求 VLAN 站点在授权集合内；
纯设备组授权无法映射到 VLAN 站点，按失败关闭处理；受限账号导出必须指定
授权站点。本模块只做白名单投影与中文错误收敛，不透出租户、网关、管理 IP、
凭据或厂商内部字段。
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

MAX_ID = 128
OBSERVED_PREFIX = 'cmdb-vlan-observed:'

EXPORT_COLUMNS = (
    '站点', '设备名称', '设备IP', 'VLAN ID', 'VLAN描述', '网关', '网段',
    '接入接口', '接口描述', 'ARP/MAC信息', '接口采集时间', 'ARP采集时间',
    'MAC采集时间', '业务系统', '业务部门', '负责人',
)

_PORT_TEXT_FIELDS = (
    'device_id', 'device_hostname', 'device_ip', 'interface_name',
    'description', 'port_mode', 'tagging', 'source',
)
_ENDPOINT_TEXT_FIELDS = (
    'source', 'ip_address', 'mac_address', 'interface_name',
    'device_hostname', 'device_ip', 'last_updated',
)
_META_INT_FIELDS = (
    'port_count', 'undocumented_port_count', 'arp_count', 'mac_count',
)
_META_TEXT_FIELDS = (
    'endpoint_last_seen_at', 'interface_collected_at',
    'arp_collected_at', 'mac_collected_at',
)


def _text(value, limit=MAX_ID) -> str:
    return str(value or '').strip()[:limit]


def _as_int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _timestamp(now=None) -> str:
    return (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()


def _service():
    from netops.engine.services import cmdb_service

    return cmdb_service


def normalize_vlan_pk(value) -> str:
    """校验 VLAN 主键（目录 ID 或观测型合成 ID）。"""
    pk = _text(value)
    if not pk:
        raise ValueError('VLAN ID 不能为空。')
    return pk


def _observed_site(pk: str) -> str:
    token = pk[len(OBSERVED_PREFIX):].rsplit(':', 1)[0]
    return '' if token == 'unassigned' else token


def vlan_site_id(conn, vlan_pk) -> str:
    """读取 VLAN 所属站点；不存在抛 ``LookupError``。"""
    pk = normalize_vlan_pk(vlan_pk)
    if pk.startswith(OBSERVED_PREFIX):
        return _observed_site(pk)
    row = conn.execute(
        'SELECT site_id FROM vlans WHERE id = ?', (pk,),
    ).fetchone()
    if row is None:
        raise LookupError('VLAN 不存在。')
    try:
        return _text(row['site_id'])
    except (TypeError, IndexError, KeyError):
        return ''


def resource_scope(conn, user):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(
        conn, user if isinstance(user, dict) else {}, 'asset', 'view',
    )


def _restricted(scope) -> bool:
    return not (scope.site_ids is None and scope.device_group_ids is None)


def assert_site_visible(scope, site_id: str) -> None:
    """站点授权要求站点在授权集合内；纯设备组授权按失败关闭处理。"""
    if not _restricted(scope):
        return
    if scope.site_ids and site_id in set(scope.site_ids):
        return
    raise PermissionError('当前账号没有该站点 VLAN 的明细权限。')


def _project_port(row) -> dict:
    source = row if isinstance(row, dict) else {}
    return {field: _text(source.get(field)) for field in _PORT_TEXT_FIELDS}


def _project_endpoint(row) -> dict:
    source = row if isinstance(row, dict) else {}
    return {field: _text(source.get(field)) for field in _ENDPOINT_TEXT_FIELDS}


def _project_meta(payload) -> dict:
    source = payload if isinstance(payload, dict) else {}
    meta = {field: _as_int(source.get(field)) for field in _META_INT_FIELDS}
    for field in _META_TEXT_FIELDS:
        meta[field] = _text(source.get(field))
    return meta


def project_details(payload, *, now=None) -> dict:
    """把引擎 VLAN 明细投影为白名单响应。"""
    source = payload if isinstance(payload, dict) else {}
    ports = source.get('port_detail_rows')
    endpoints = source.get('endpoint_details')
    return {
        'observed_only': bool(source.get('cmdb_observed_only')),
        'port_detail_rows': [
            _project_port(row) for row in (ports if isinstance(ports, (list, tuple)) else [])
        ],
        'endpoint_details': [
            _project_endpoint(row)
            for row in (endpoints if isinstance(endpoints, (list, tuple)) else [])
        ],
        'meta': _project_meta(source.get('meta')),
        'generated_at': _timestamp(now),
    }


def load_details(conn, user, vlan_pk, *, site_id='', device_id=''):
    """读取单个 VLAN 的端口与终端明细（已做范围校验与白名单投影）。"""
    pk = normalize_vlan_pk(vlan_pk)
    scope = resource_scope(conn, user)
    assert_site_visible(scope, vlan_site_id(conn, pk))
    try:
        payload = _service().get_vlan_details(
            conn, pk, site_id=_text(site_id), device_id=_text(device_id),
        )
    except ValueError as exc:
        if 'not found' in str(exc).lower():
            raise LookupError('VLAN 不存在或不在指定范围内。') from exc
        raise
    return project_details(payload)


def _export_scope(scope, site_id: str) -> tuple[str, str]:
    """校验导出范围，返回 (站点, 租户) 过滤条件。"""
    if not _restricted(scope):
        return site_id, ''
    if not scope.site_ids:
        raise PermissionError('设备组授权无法导出 VLAN 清单。')
    if not site_id:
        raise ValueError('受限账号导出 VLAN 清单必须指定授权站点。')
    if site_id not in set(scope.site_ids):
        raise PermissionError('当前账号没有该站点的 VLAN 导出权限。')
    return site_id, _text(scope.tenant_id)


def project_export_row(row) -> dict:
    """把引擎导出行收敛到固定列。"""
    source = row if isinstance(row, dict) else {}
    projected: dict = {}
    for column in EXPORT_COLUMNS:
        if column == 'VLAN ID':
            projected[column] = _as_int(source.get(column))
        else:
            projected[column] = _text(source.get(column), 512)
    return projected


def export_rows(conn, user, *, site_id='', now=None):
    """返回 (行列表, 生成时间)；行已按固定列投影。"""
    scope = resource_scope(conn, user)
    site, tenant = _export_scope(scope, _text(site_id))
    rows = _service().export_vlans(conn, site_id=site, tenant_id=tenant)
    items = [project_export_row(row) for row in (rows or [])]
    return items, _timestamp(now)


def render_csv(rows) -> str:
    """把导出行为 CSV 文本（不含 BOM，由调用方按需添加）。"""
    output = io.StringIO()
    writer = csv.DictWriter(
        output, fieldnames=list(EXPORT_COLUMNS), extrasaction='ignore',
        lineterminator='\n',
    )
    writer.writeheader()
    for row in rows or []:
        writer.writerow(project_export_row(row))
    return output.getvalue()
