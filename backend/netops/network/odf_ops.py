"""ODF 熔配盘元数据维护。

熔配盘标签、光纤模式、接口类型、状态与备注保存在 `odf_trays`；更新前校验
托盘属于目标配线架，避免通过其他配线架的路径改写托盘。端子绑定与链路追踪
仍由引擎 `odf_service` 负责。
"""
from __future__ import annotations

from netops.engine.services import odf_service

TRAY_FIELDS = ('label', 'fiber_mode', 'connector_type', 'status', 'remarks')
FIBER_MODES = ('OS2', 'OM4', 'OM3')
TRAY_STATUSES = ('active', 'planned', 'maintenance', 'retired')
MAX_LABEL_LENGTH = 80
MAX_REMARKS_LENGTH = 500


def _payload(data):
    data = data if isinstance(data, dict) else {}
    payload = {}
    for key in TRAY_FIELDS:
        if key not in data or data[key] is None:
            continue
        payload[key] = str(data[key]).strip()
    if not payload:
        raise ValueError('没有可更新的熔配盘字段')
    if 'fiber_mode' in payload and payload['fiber_mode'] not in FIBER_MODES:
        raise ValueError('fiber_mode 必须是 OS2、OM4 或 OM3')
    if 'connector_type' in payload and (
        payload['connector_type'] not in odf_service.VALID_CONNECTOR_TYPES
    ):
        raise ValueError('connector_type 不在支持的接口类型内')
    if 'status' in payload and payload['status'] not in TRAY_STATUSES:
        raise ValueError('status 必须是 active、planned、maintenance 或 retired')
    if len(payload.get('label') or '') > MAX_LABEL_LENGTH:
        raise ValueError('熔配盘标签不能超过 80 个字符')
    if len(payload.get('remarks') or '') > MAX_REMARKS_LENGTH:
        raise ValueError('熔配盘备注不能超过 500 个字符')
    return payload


def update_tray(conn, frame_id, tray_id, data):
    payload = _payload(data)
    row = conn.execute(
        'SELECT id, frame_id FROM odf_trays WHERE id = ?', (str(tray_id),),
    ).fetchone()
    if not row:
        raise LookupError('ODF 熔配盘不存在')
    item = dict(row) if hasattr(row, 'keys') else {
        'id': row[0], 'frame_id': row[1],
    }
    if str(item.get('frame_id') or '') != str(frame_id):
        raise LookupError('ODF 熔配盘不存在')
    return odf_service.update_odf_tray(conn, str(tray_id), **payload)