"""服务器资产查询与连通性验证接口。

``physical_assets`` 里既有网络设备也有服务器；这里提供按 ``asset_type``
过滤的只读列表、详情、筛选选项与连通性验证。除连通性验证会按资产管理地址
做 ICMP 与管理端口 TCP 探测外，其余操作只读；资产写入不在本波范围内
（引擎没有服务器资产写入函数），也不返回任何密码、community 或指纹字段。
"""
from __future__ import annotations

from rest_framework.exceptions import NotFound, Throttled, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import asset_ops, asset_summary, asset_tree, asset_verify_ops, inventory_summary, rotation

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


class ServerAssetRotationStatusView(NetopsAPIView):
    """按资产返回关联设备的密码轮换状态（只读，不含口令或密文）。"""

    netops_module = 'inventory'
    required_permissions = (PERMISSION,)

    def get(self, request, asset_id):
        try:
            with engine_connection() as conn:
                payload = rotation.get_asset_rotation_status(conn, asset_id)
        except LookupError as exc:
            raise NotFound(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)


class ServerAssetVerifyView(NetopsAPIView):
    """物理资产连通性验证：ICMP + 管理端口 TCP，不使用任何凭据。"""

    netops_module = 'inventory'
    required_permissions = (PERMISSION,)

    def post(self, request, asset_id):
        try:
            with engine_connection() as conn:
                result = asset_verify_ops.verify_asset(conn, asset_id)
        except asset_verify_ops.AssetVerifyBusy as exc:
            raise Throttled(detail=str(exc)) from exc
        except LookupError as exc:
            raise NotFound(str(exc)) from exc
        except ValueError as exc:
            mirror_failure(
                request,
                action='netops.asset.connectivity',
                title='资产连通性验证',
                error=str(exc),
                resource_type='netops.server_asset',
                resource_id=str(asset_id or ''),
            )
            raise ValidationError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            mirror_failure(
                request,
                action='netops.asset.connectivity',
                title='资产连通性验证',
                error='资产连通性验证失败。',
                resource_type='netops.server_asset',
                resource_id=str(asset_id or ''),
            )
            raise translate_engine_exception(exc) from exc

        mirror_event(
            request,
            action='netops.asset.connectivity',
            title=f"资产连通性验证 {result.get('hostname') or result.get('asset_id')}",
            summary=result.get('message') or '',
            result='success' if result.get('success') else 'failure',
            severity='info' if result.get('success') else 'warning',
            resource_type='netops.server_asset',
            resource_id=result.get('asset_id') or str(asset_id or ''),
            metadata={
                'success': bool(result.get('success')),
                'port': result.get('port'),
                'stages': [
                    {'key': stage.get('key'), 'ok': stage.get('ok')}
                    for stage in result.get('stages') or []
                ],
            },
        )
        return Response(result)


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
