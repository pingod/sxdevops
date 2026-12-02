"""服务器资产只读接口。

``physical_assets`` 里既有网络设备也有服务器；这里提供按 ``asset_type``
过滤的只读列表、详情与筛选选项。写操作不在本波范围内（引擎没有服务器
资产写入函数），也不返回任何密码、community 或指纹字段。
"""
from __future__ import annotations

from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import asset_ops, asset_summary, asset_tree, inventory_summary

PERMISSION = 'netops.device.view'


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class ServerAssetListView(NetopsAPIView):
    """服务器资产分页列表。"""

    netops_module = 'inventory'
    required_permissions = (PERMISSION,)

    def get(self, request):
        filters = asset_ops.normalize_filters(request.query_params)
        try:
            offset = max(int(request.query_params.get('offset') or 0), 0)
        except (TypeError, ValueError):
            raise ValidationError('offset 必须是整数')
        limit = filters['page_size']
        with engine_connection() as conn:
            payload = _run(asset_ops.list_assets, conn, filters, offset, limit)
        total = payload['total']
        page_size = limit
        payload['page'] = offset // page_size + 1
        payload['page_size'] = page_size
        payload['total_pages'] = max(1, -(-total // page_size))
        payload['filters'] = {
            key: value for key, value in filters.items() if key != 'page_size'
        }
        return Response(payload)


class ServerAssetDetailView(NetopsAPIView):
    """服务器资产详情（不含凭据与密钥字段）。"""

    netops_module = 'inventory'
    required_permissions = (PERMISSION,)

    def get(self, request, asset_id):
        with engine_connection() as conn:
            item = _run(asset_ops.get_asset, conn, asset_id)
        if not item:
            raise NotFound('服务器资产不存在。')
        return Response(item)


class AssetSummaryView(NetopsAPIView):
    """物理资产概览：类型、状态、厂商、站点、部门、在线状态与严重度计数。"""

    netops_module = 'inventory'
    required_permissions = (PERMISSION,)

    def get(self, request):
        try:
            soon_days = asset_summary.normalize_soon_days(
                request.query_params.get('soon_days'),
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        with engine_connection() as conn:
            payload = _run(asset_summary.build_summary, conn, soon_days)
        return Response(payload)


class AssetTreeView(NetopsAPIView):
    """物理资产分类树：站点 → 资产类型 → 设备类别 → 在线状态计数。"""

    netops_module = 'inventory'
    required_permissions = (PERMISSION,)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(asset_tree.build_tree, conn)
        return Response(payload)


class InventorySummaryView(NetopsAPIView):
    """库存总量概览：设备数、接口数与 CRC 错误累计，只返回计数。"""

    netops_module = 'inventory'
    required_permissions = (PERMISSION,)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(inventory_summary.build_summary, conn)
        return Response(payload)


class ServerAssetOptionsView(NetopsAPIView):
    """服务器资产筛选选项。"""

    netops_module = 'inventory'
    required_permissions = (PERMISSION,)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(asset_ops.list_options, conn)
        return Response(payload)
