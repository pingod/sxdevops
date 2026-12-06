"""接口状态时间线（只读）。

引擎在 SNMP 接口同步时写入 ``interface_status_history``；这里只按接口 ID
回读最近的翻转记录，不触发采集、不写库，也不返回凭据或原始 SNMP 载荷。
"""
from __future__ import annotations

from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

PERMISSION = 'netops.device.view'
MAX_LIMIT = 200


def _iso(value):
    if value is None:
        return ''
    return value.isoformat() if hasattr(value, 'isoformat') else str(value)


def list_status_history(conn, interface_id, limit=50):
    exists = conn.execute(
        'SELECT 1 FROM interfaces WHERE id = ?', (interface_id,),
    ).fetchone()
    if not exists:
        raise LookupError('接口不存在。')
    rows = conn.execute(
        'SELECT ts, old_status, new_status, reason FROM interface_status_history '
        'WHERE interface_id = ? ORDER BY ts DESC, id DESC LIMIT ?',
        (interface_id, limit),
    ).fetchall()
    return {
        'interface_id': interface_id,
        'items': [
            {
                'time': _iso(row['ts']),
                'old_status': str(row['old_status'] or ''),
                'new_status': str(row['new_status'] or ''),
                'reason': str(row['reason'] or ''),
            }
            for row in rows
        ],
    }


class InterfaceStatusHistoryView(NetopsAPIView):
    netops_module = 'inventory'
    required_permissions = (PERMISSION,)

    def get(self, request, interface_id):
        try:
            limit = int(request.query_params.get('limit') or 50)
        except (TypeError, ValueError):
            raise ValidationError('limit 必须是 1–200 的整数。')
        if limit < 1 or limit > MAX_LIMIT:
            raise ValidationError('limit 必须是 1–200 的整数。')
        try:
            with engine_connection() as conn:
                payload = list_status_history(conn, interface_id, limit)
        except LookupError as exc:
            raise NotFound(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)
