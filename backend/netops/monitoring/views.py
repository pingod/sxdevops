"""Wave 3 监控、告警、拓扑、WAN 与容量接口。"""
from __future__ import annotations

from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import (
    APIException, NotFound, PermissionDenied, ValidationError,
)
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import (
    NetopsAPIView,
    NetopsConflict,
    NetopsEngineError,
    NetopsServiceViewSet,
    translate_engine_exception,
)

from . import (
    alert_analysis,
    alert_service,
    capacity_service,
    collection_diagnostics_ops,
    collection_health,
    collection_status_ops,
    export_ops,
    health_samples,
    mib_ops,
    report_ops,
    host_resources,
    knowledge_graph,
    services,
    wan_collection_ops,
    wan_interface_ops,
    wan_line_ops,
    wan_ops,
)


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _page_params(request, default_size=20):
    try:
        page = max(1, int(request.query_params.get('page') or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(
            request.query_params.get('page_size')
            or request.query_params.get('limit')
            or default_size
        )
    except (TypeError, ValueError):
        page_size = default_size
    page_size = max(1, min(page_size, 200))
    return page, page_size


def _require_permission(request, code, message):
    from rbac.services import user_has_permissions

    if not user_has_permissions(request.user, [code]):
        raise PermissionDenied(message)


def _wan_actor(request):
    username = request.user.get_username()
    return {'id': username, 'username': username, 'tenant_id': ''}


class WanLineProbeUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = 'WAN 线路探测与 SLA 依赖 PostgreSQL，当前数据库不可用。'
    default_code = 'wan_line_probe_unavailable'


class WanCollectionThrottled(APIException):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_detail = 'WAN 采集触发过于频繁，请稍后重试。'
    default_code = 'wan_collection_throttled'


def _run_line(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except RuntimeError as exc:
        if 'postgres' in str(exc).lower():
            raise WanLineProbeUnavailable() from exc
        raise translate_engine_exception(exc) from exc
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class MonitoringViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)
    rbac_permissions = {'history': 'netops.monitoring.view'}

    def list(self, request):
        with engine_connection() as conn:
            payload = _run(services.overview, conn)
        return Response(payload)

    def retrieve(self, request, pk=None):
        try:
            range_hours = int(request.query_params.get('range_hours') or 24)
        except (TypeError, ValueError):
            raise ValidationError('range_hours 必须是整数')
        with engine_connection() as conn:
            payload = _run(services.device_detail, conn, pk, range_hours)
        return Response(payload)

    @action(detail=False, methods=['get'])
    def history(self, request):
        try:
            range_hours = int(request.query_params.get('range_hours') or 24)
        except (TypeError, ValueError):
            raise ValidationError('range_hours 必须是整数')
        with engine_connection() as conn:
            payload = _run(services.history, conn, range_hours)
        return Response(payload)


class CollectionHealthView(NetopsAPIView):
    """采集分配健康：采集器 × 设备分配最近是否成功采样。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(
                collection_health.collection_health, conn, request.query_params,
            )
        return Response(payload)


class CollectionStatusView(NetopsAPIView):
    """设备采集状态：按设备 × 采集器浏览最近结果与熔断状态。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(
                collection_status_ops.list_status, conn,
                self.netops_user(), request.query_params,
            )
        return Response(payload)


class CollectionStatusSummaryView(NetopsAPIView):
    """采集状态汇总：状态/采集器计数与有界扫描、队列水位。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(
                collection_status_ops.status_summary, conn, self.netops_user(),
            )
        return Response(payload)


class MonitoringExportView(NetopsAPIView):
    """导出设备资源或接口流量报表（xlsx/csv）。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)
    report_type = 'devices'
    export_title = '导出设备监控报表'

    def get(self, request):
        try:
            with engine_connection() as conn:
                payload = _run(
                    export_ops.export, self.report_type,
                    request.query_params, conn,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.monitoring.export',
                title=f'{self.export_title}失败',
                error='导出监控报表失败，请稍后重试。',
                resource_type='monitoring_report',
                resource_id=self.report_type,
                metadata={'report_type': self.report_type},
            )
            raise
        response = HttpResponse(
            payload['content'], content_type=payload['media_type'],
        )
        response['Content-Disposition'] = (
            f'attachment; filename="{payload["filename"]}"'
        )
        response['X-Report-Format'] = payload['format']
        mirror_event(
            request,
            action='netops.monitoring.export',
            title=self.export_title,
            summary=f'{self.report_type} · {payload["format"]}',
            resource_type='monitoring_report',
            resource_id=self.report_type,
            metadata={
                'report_type': self.report_type,
                'format': payload['format'],
                'filters': payload['filters'],
            },
        )
        return response


class MonitoringReportDataView(NetopsAPIView):
    """报表预览：KPI、筛选选项与分页明细。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        report_type = str(request.query_params.get('report_type') or '').strip()
        if not report_type:
            raise ValidationError('report_type 不能为空。')
        with engine_connection() as conn:
            payload = _run(
                report_ops.preview, report_type,
                request.query_params, conn,
            )
        return Response(payload)


class MibRepositoryView(NetopsAPIView):
    """SNMP MIB 模块分页列表。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(mib_ops.list_mibs, request.query_params, conn)
        return Response(payload)


class MibDetailView(NetopsAPIView):
    """MIB 模块详情与 OID 符号节点；同一路径支持删除模块。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get_permissions(self):
        if str(getattr(self.request, 'method', 'GET')).upper() != 'GET':
            from rest_framework.permissions import IsAuthenticated

            from rbac.permissions import build_rbac_permission

            return [
                IsAuthenticated(),
                build_rbac_permission('netops.monitoring.manage')(),
            ]
        return super().get_permissions()

    def get(self, request, mib_id=None):
        with engine_connection() as conn:
            payload = _run(mib_ops.get_mib, mib_id, conn)
        return Response(payload)

    def delete(self, request, mib_id=None):
        try:
            with engine_connection() as conn:
                payload = _run(mib_ops.delete_module, mib_id, conn)
        except Exception:
            mirror_failure(
                request,
                action='netops.monitoring.mib_delete',
                title='删除 MIB 模块失败',
                error='删除 MIB 模块失败，请稍后重试。',
                resource_type='snmp_mib',
                resource_id=str(mib_id or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.monitoring.mib_delete',
            title=f'删除 MIB 模块 {payload.get("name") or mib_id}',
            summary=f'释放 {payload.get("released_nodes") or 0} 个符号节点',
            resource_type='snmp_mib',
            resource_id=payload.get('id') or str(mib_id or ''),
            resource_name=str(payload.get('name') or ''),
            metadata={'released_nodes': payload.get('released_nodes') or 0},
        )
        return Response(payload)


class MibNodeCatalogView(NetopsAPIView):
    """MIB 符号目录：按 public/private 分类分页浏览符号节点。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(mib_ops.list_nodes, request.query_params, conn)
        return Response(payload)


class MibNodeSearchView(NetopsAPIView):
    """跨 MIB 模块检索 OID 符号节点。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(mib_ops.search_nodes, request.query_params, conn)
        return Response(payload)


class MibBuiltinResetView(NetopsAPIView):
    """重建内置标准/厂商 MIB 资源库。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.manage',)

    def post(self, request):
        try:
            payload = _run(mib_ops.reset_builtin)
        except Exception:
            mirror_failure(
                request,
                action='netops.monitoring.mib_reset',
                title='重建内置 MIB 资源库失败',
                error='重建内置 MIB 资源库失败，请稍后重试。',
                resource_type='snmp_mib',
            )
            raise
        count = int(payload.get('count') or 0)
        mirror_event(
            request,
            action='netops.monitoring.mib_reset',
            title='重建内置 MIB 资源库',
            summary=f'重建 {count} 个内置 MIB 模块',
            resource_type='snmp_mib',
            metadata={'count': count},
        )
        return Response(payload)


class DeviceMonitoringExportView(MonitoringExportView):
    report_type = 'devices'
    export_title = '导出设备监控报表'


class InterfaceMonitoringExportView(MonitoringExportView):
    report_type = 'interfaces'
    export_title = '导出接口监控报表'


class OutboundMonitoringExportView(MonitoringExportView):
    report_type = 'outbound'
    export_title = '导出出向探测报表'


def _host_range_hours(request):
    try:
        value = int(request.query_params.get('range_hours') or 24)
    except (TypeError, ValueError):
        raise ValidationError('range_hours 必须是 1–168 的整数')
    if not 1 <= value <= 168:
        raise ValidationError('range_hours 必须是 1–168 的整数')
    return value


class HostResourceView(NetopsAPIView):
    """宿主机资源当前快照与历史趋势。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        range_hours = _host_range_hours(request)
        with engine_connection() as conn:
            payload = _run(host_resources.payload, conn, range_hours)
        return Response(payload)


class HostResourceRecordView(NetopsAPIView):
    """手动记录一条宿主机资源采样；调度进程另有每分钟采样。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.manage',)

    def post(self, request):
        with engine_connection() as conn:
            snapshot = _run(host_resources.record_snapshot, conn)
        mirror_event(
            request,
            action='netops.monitoring.host_resource_record',
            title='宿主机资源采样',
            summary=f"状态：{snapshot.get('status')}",
            result='success',
            severity='info',
            resource_type='netops.host',
            resource_id='host-resource',
            resource_name=snapshot.get('hostname') or '宿主机',
            metadata={
                'status': snapshot.get('status'),
                'cpu_percent': snapshot.get('cpu_percent'),
                'memory_percent': snapshot.get('memory_percent'),
                'disk_percent': snapshot.get('disk_percent'),
                'database_ok': snapshot.get('database_ok'),
            },
        )
        return Response(snapshot, status=status.HTTP_201_CREATED)


class HealthSampleView(NetopsAPIView):
    """设备健康快照覆盖读取与手动采样。"""

    netops_module = 'monitoring'

    def get_permissions(self):
        from rest_framework.permissions import IsAuthenticated

        from rbac.permissions import build_rbac_permission

        code = (
            'netops.monitoring.manage'
            if getattr(self.request, 'method', 'GET') == 'POST'
            else 'netops.monitoring.view'
        )
        return [IsAuthenticated(), build_rbac_permission(code)()]

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(health_samples.coverage, conn)
        return Response(payload)

    def post(self, request):
        payload = _run(health_samples.sample_once)
        mirror_event(
            request,
            action='netops.monitoring.health_sample',
            title='设备健康快照采样',
            summary=f"采样 {payload.get('sample_count') or 0} 台设备",
            result='success',
            severity='info',
            resource_type='netops.health_sample',
            resource_id=str(payload.get('ts') or ''),
            metadata={
                'ts': payload.get('ts'),
                'sample_count': payload.get('sample_count') or 0,
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)


class CollectionDiagnosticsView(NetopsAPIView):
    """按设备诊断采集链路：DNS、管理端口 TCP 与 SNMP 探测。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.manage',)

    def post(self, request):
        payload = _run(collection_diagnostics_ops.diagnose, request.data)
        failed = payload.get('failed_checks') or []
        mirror_event(
            request,
            action='netops.monitoring.collection_diagnostics',
            title=f"采集诊断 {payload.get('hostname') or payload.get('ip_address') or payload.get('device_id')}",
            summary=(
                f"检查 {len(payload.get('checks') or {})} 项，"
                f"失败 {len(failed)} 项"
            ),
            result='failure' if failed else 'success',
            severity='warning' if failed else 'info',
            resource_type='netops.device',
            resource_id=str(payload.get('device_id') or ''),
            resource_name=str(payload.get('hostname') or ''),
            metadata={
                'status': payload.get('status'),
                'failed_checks': failed,
                'checks': {
                    key: item.get('status')
                    for key, item in (payload.get('checks') or {}).items()
                },
            },
        )
        return Response(payload)


class KnowledgeGraphView(NetopsAPIView):
    """网络知识图谱：只读浏览设备、接口、IP、VLAN 与路由关系。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.topology.view',)

    def get(self, request):
        payload = _run(knowledge_graph.graph, request.query_params)
        return Response(payload)


class KnowledgeGraphSearchView(NetopsAPIView):
    """按关键词搜索知识图谱节点。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.topology.view',)

    def get(self, request):
        payload = _run(knowledge_graph.search, request.query_params)
        return Response(payload)


class KnowledgeGraphPathView(NetopsAPIView):
    """追踪知识图谱中两个节点之间的最短路径。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.topology.view',)

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        payload = _run(knowledge_graph.path, data)
        return Response(payload)


class AlertViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    rbac_permissions = {
        'list': 'netops.alert.view',
        'retrieve': 'netops.alert.view',
        'summary': 'netops.alert.view',
        'activity': 'netops.alert.view',
        'acknowledge': 'netops.alert.operate',
        'assign': 'netops.alert.operate',
        'resolve': 'netops.alert.operate',
        'note': 'netops.alert.operate',
        'batch_acknowledge': 'netops.alert.operate',
        'batch_assign': 'netops.alert.operate',
        'correlations': 'netops.alert.view',
        'deliveries': 'netops.alert.view',
        'storms': 'netops.alert.view',
        'analyze_batch': 'netops.alert.view',
        'health_evaluate': 'netops.alert.view',
        'dry_run': 'netops.alert.view',
    }

    def list(self, request):
        page, page_size = _page_params(request)
        with engine_connection() as conn:
            items, total = _run(
                alert_service.list_alerts, conn, request.query_params,
                page, page_size,
            )
        return Response({
            'items': items,
            'total': total,
            'page': page,
            'page_size': page_size,
        })

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            alert = _run(alert_service.get_alert, conn, pk)
            flow = _run(alert_service.activity, conn, pk, 100)
        return Response({'alert': alert, 'activity': flow})

    @action(detail=False, methods=['get'])
    def summary(self, request):
        with engine_connection() as conn:
            payload = _run(alert_service.summary, conn)
        return Response(payload)

    @action(detail=True, methods=['get'])
    def activity(self, request, pk=None):
        with engine_connection() as conn:
            items = _run(alert_service.activity, conn, pk, 200)
        return Response({'items': items, 'total': len(items)})

    @action(detail=True, methods=['post'])
    def acknowledge(self, request, pk=None):
        note = str(request.data.get('note') or '')
        with engine_connection() as conn:
            alert = _run(
                alert_service.acknowledge, conn, pk, request.user.username, note,
            )
        mirror_event(
            request,
            action='netops.alert.acknowledge',
            title=f'确认网络告警 {alert.get("title", "")}',
            resource_type='netops.alert',
            resource_id=pk,
            resource_name=str(alert.get('title') or ''),
        )
        return Response(alert)

    @action(detail=True, methods=['post'])
    def assign(self, request, pk=None):
        assignee = str(request.data.get('assignee') or '').strip()
        note = str(request.data.get('note') or '')
        with engine_connection() as conn:
            alert = _run(
                alert_service.assign, conn, pk, assignee,
                request.user.username, note,
            )
        mirror_event(
            request,
            action='netops.alert.assign',
            title=f'指派网络告警 {alert.get("title", "")}',
            resource_type='netops.alert',
            resource_id=pk,
            resource_name=str(alert.get('title') or ''),
        )
        return Response(alert)

    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        note = str(request.data.get('note') or '')
        resolve_type = str(request.data.get('resolve_type') or 'manual')
        with engine_connection() as conn:
            alert = _run(
                alert_service.resolve, conn, pk, request.user.username,
                note, resolve_type,
            )
        mirror_event(
            request,
            action='netops.alert.resolve',
            title=f'恢复网络告警 {alert.get("title", "")}',
            resource_type='netops.alert',
            resource_id=pk,
            resource_name=str(alert.get('title') or ''),
        )
        return Response(alert)

    @action(detail=True, methods=['post'])
    def note(self, request, pk=None):
        note = str(request.data.get('note') or '')
        with engine_connection() as conn:
            alert = _run(
                alert_service.update_note, conn, pk, note, request.user.username,
            )
        mirror_event(
            request,
            action='netops.alert.note',
            title=f'更新网络告警备注 {alert.get("title", "")}',
            resource_type='netops.alert',
            resource_id=pk,
            resource_name=str(alert.get('title') or ''),
            metadata={'note_length': len(note.strip())},
        )
        return Response(alert)

    @action(detail=False, methods=['post'], url_path='batch-acknowledge')
    def batch_acknowledge(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        status_value = str(data.get('status') or 'acknowledged').strip().lower()
        with engine_connection() as conn:
            payload = _run(
                alert_service.batch_acknowledge,
                conn,
                data.get('alert_ids'),
                request.user.username,
                status_value,
                str(data.get('note') or ''),
            )
        mirror_event(
            request,
            action='netops.alert.batch_acknowledge',
            title=f'批量处理 {payload["updated_count"]} 条网络告警',
            summary=f'状态 {status_value}，跳过 {payload["skipped_count"]} 条',
            resource_type='netops.alert',
            metadata={
                'alert_ids': data.get('alert_ids') or [],
                'status': status_value,
                'updated_count': payload['updated_count'],
                'skipped_count': payload['skipped_count'],
            },
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='batch-assign')
    def batch_assign(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        assignee = str(data.get('assignee') or '').strip()
        with engine_connection() as conn:
            payload = _run(
                alert_service.batch_assign,
                conn,
                data.get('alert_ids'),
                assignee,
                request.user.username,
                str(data.get('note') or ''),
            )
        mirror_event(
            request,
            action='netops.alert.batch_assign',
            title=f'批量指派 {payload["updated_count"]} 条网络告警',
            summary=f'处理人 {assignee}，跳过 {payload["skipped_count"]} 条',
            resource_type='netops.alert',
            metadata={
                'alert_ids': data.get('alert_ids') or [],
                'assignee': assignee,
                'updated_count': payload['updated_count'],
                'skipped_count': payload['skipped_count'],
            },
        )
        return Response(payload)


    @action(detail=True, methods=['get'])
    def correlations(self, request, pk=None):
        limit = request.query_params.get('limit')
        with engine_connection() as conn:
            alert = _run(alert_service.get_alert, conn, pk)
            items = _run(alert_analysis.list_correlations, conn, pk, limit)
        return Response({
            'alert_id': pk,
            'alert_title': alert.get('title') or '',
            'items': items,
            'total': len(items),
        })

    @action(detail=True, methods=['get'])
    def deliveries(self, request, pk=None):
        limit = request.query_params.get('limit')
        with engine_connection() as conn:
            _run(alert_service.get_alert, conn, pk)
            items, summary = _run(alert_analysis.list_deliveries, conn, pk, limit)
        return Response({
            'alert_id': pk,
            'items': items,
            'summary': summary,
            'total': len(items),
        })

    @action(detail=False, methods=['get'])
    def storms(self, request):
        with engine_connection() as conn:
            items = _run(
                alert_analysis.list_storms,
                conn,
                request.query_params.get('status'),
                request.query_params.get('limit'),
            )
        return Response({'items': items, 'total': len(items)})

    @action(detail=False, methods=['post'], url_path='analyze-batch')
    def analyze_batch(self, request):
        payload = _run(alert_analysis.analyze_batch, request.data or {})
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='health-evaluate')
    def health_evaluate(self, request):
        payload = _run(alert_analysis.evaluate_health, request.data or {})
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='dry-run')
    def dry_run(self, request):
        payload = _run(alert_analysis.dry_run, request.data or {})
        return Response(payload)


class TopologyViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    required_permissions = ('netops.topology.view',)
    rbac_permissions = {
        'list': 'netops.topology.view',
        'layout': 'netops.topology.view',
        'node_layouts': 'netops.topology.view',
        'edge_relation': 'netops.topology.view',
        'search': 'netops.topology.view',
        'find_path': 'netops.topology.view',
        'protocol_evidence': 'netops.topology.view',
        'links': 'netops.topology.view',
        'sites': 'netops.topology.view',
    }

    def get_permissions(self):
        if (
            getattr(self, 'action', None) in {'layout', 'node_layouts', 'edge_relation'}
            and self.request.method == 'PUT'
        ):
            from rest_framework.permissions import IsAuthenticated

            from rbac.permissions import build_rbac_permission

            return [
                IsAuthenticated(),
                build_rbac_permission('netops.topology.manage')(),
            ]
        return super().get_permissions()

    def list(self, request):
        params = request.query_params
        limit = params.get('limit')
        try:
            limit_value = int(limit) if limit not in (None, '') else 2000
        except (TypeError, ValueError):
            raise ValidationError('limit 必须是整数')

        def _graph():
            from netops.engine.services.topology_graph_service import get_graph

            return get_graph(
                tenant_id='tenant-default',
                view=str(params.get('view') or 'all'),
                site_id=str(params.get('site_id') or '') or None,
                limit=limit_value,
                include_stale=str(params.get('include_stale') or '').lower()
                in {'1', 'true', 'yes'},
            )

        return Response(_run(_graph))

    @action(detail=False, methods=['get'], url_path='links')
    def links(self, request):
        from . import topology_links_ops

        with engine_connection() as conn:
            payload = _run(
                topology_links_ops.list_links,
                conn,
                self.netops_user(),
                request.query_params,
            )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='sites')
    def sites(self, request):
        from . import topology_site_ops

        with engine_connection() as conn:
            payload = _run(
                topology_site_ops.list_sites, conn, self.netops_user(),
            )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='search')
    def search(self, request):
        query = str(request.query_params.get('q') or '').strip()
        if not query:
            raise ValidationError('请输入搜索关键词。')
        if len(query) > 100:
            raise ValidationError('搜索关键词不能超过 100 个字符。')
        try:
            limit = int(request.query_params.get('limit') or 20)
        except (TypeError, ValueError):
            raise ValidationError('limit 必须是整数')
        limit = max(1, min(limit, 50))

        def _search():
            from netops.engine.services.topology_graph_service import get_graph

            from . import topology_graph_ops

            graph = get_graph(tenant_id='tenant-default', view='all', limit=20000)
            return topology_graph_ops.search_nodes(graph, query, limit)

        return Response(_run(_search))

    @action(detail=False, methods=['post'], url_path='path')
    def find_path(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        source = str(data.get('source') or '').strip()
        target = str(data.get('target') or '').strip()
        if not source or not target:
            raise ValidationError('请提供起始节点与目标节点。')
        if len(source) > 200 or len(target) > 200:
            raise ValidationError('节点标识不能超过 200 个字符。')

        def _path():
            from netops.engine.services.topology_graph_service import get_graph

            from . import topology_graph_ops

            graph = get_graph(tenant_id='tenant-default', view='all', limit=20000)
            return topology_graph_ops.find_path(graph, source, target)

        return Response(_run(_path))

    @action(detail=False, methods=['get', 'put'], url_path='layout')
    def layout(self, request):
        from . import topology_service

        user_id = request.user.get_username()
        if request.method == 'GET':
            with engine_connection() as conn:
                payload = _run(topology_service.load_layout, conn, user_id)
            return Response(payload)
        with engine_connection() as conn:
            payload = _run(
                topology_service.save_layout, conn, user_id, request.data,
            )
        mirror_event(
            request,
            action='netops.topology.layout.save',
            title='保存网络拓扑布局',
            resource_type='netops.topology.layout',
            resource_id=user_id,
        )
        return Response(payload)

    @action(detail=False, methods=['get', 'put'], url_path='node-layouts')
    def node_layouts(self, request):
        from . import topology_overrides

        if request.method == 'GET':
            with engine_connection() as conn:
                payload = _run(topology_overrides.get_node_layouts, conn)
            return Response(payload)
        with engine_connection() as conn:
            payload = _run(
                topology_overrides.save_node_layouts, conn, request.data,
                request.user.username,
            )
        mirror_event(
            request,
            action='netops.topology.layout.global',
            title=f'保存全局拓扑布局（{payload.get("saved", 0)} 个节点）',
            resource_type='netops.topology.layout',
            resource_id='global',
        )
        return Response(payload)

    @action(
        detail=False, methods=['put'],
        url_path=r'graph/edges/(?P<edge_id>[^/]+)/relation',
    )
    def edge_relation(self, request, edge_id=None):
        from . import topology_overrides

        with engine_connection() as conn:
            payload = _run(
                topology_overrides.override_edge_relation, conn, edge_id,
                request.data or {}, request.user.username,
            )
        mirror_event(
            request,
            action='netops.topology.edge.relation',
            title=f'人工确认拓扑关系为 {payload.get("relation_type")}',
            resource_type='netops.topology.edge',
            resource_id=edge_id,
        )
        return Response(payload)

    # ----- 拓扑采集 -----

    @action(detail=False, methods=['post'], url_path='discover')
    def discover(self, request):
        _require_permission(request, 'netops.topology.manage', '没有发起拓扑采集的权限。')
        from . import topology_discovery_service

        payload = request.data if isinstance(request.data, dict) else {}
        try:
            result = topology_discovery_service.start_discovery(
                scope=str(payload.get('scope') or 'full'),
                site_id=str(payload.get('site_id') or ''),
                device_ids=payload.get('device_ids') or [],
                requested_by=request.user.get_username(),
                idempotency_key=str(payload.get('idempotency_key') or ''),
            )
        except RuntimeError as exc:
            from netops.core.views import NetopsConflict

            raise NetopsConflict(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.topology.discover',
            title='发起网络拓扑采集',
            resource_type='netops.topology.run',
            resource_id=str(result.get('run_id') or ''),
        )
        return Response(result, status=status.HTTP_202_ACCEPTED)

    @action(detail=False, methods=['get'], url_path='discovery-runs')
    def discovery_runs(self, request):
        from . import topology_discovery_service

        try:
            limit = int(request.query_params.get('limit') or 20)
        except (TypeError, ValueError):
            raise ValidationError('limit 必须是整数')
        return Response({'items': _run(topology_discovery_service.list_runs, limit)})

    @action(
        detail=False, methods=['get'],
        url_path=r'discovery-runs/(?P<run_id>[^/]+)',
    )
    def discovery_run(self, request, run_id=None):
        from . import topology_discovery_service

        try:
            device_limit = int(request.query_params.get('device_limit') or 100)
            device_offset = int(request.query_params.get('device_offset') or 0)
        except (TypeError, ValueError):
            raise ValidationError('device_limit 与 device_offset 必须是整数')
        payload = _run(
            topology_discovery_service.get_run, run_id,
            device_limit=device_limit, device_offset=device_offset,
        )
        if not payload:
            raise NotFound('拓扑采集记录不存在。')
        return Response(payload)

    @action(
        detail=False, methods=['get'],
        url_path=r'discovery-runs/(?P<run_id>[^/]+)/evidence',
    )
    def discovery_evidence(self, request, run_id=None):
        from . import topology_discovery_service

        try:
            limit = int(request.query_params.get('limit') or 100)
            offset = int(request.query_params.get('offset') or 0)
        except (TypeError, ValueError):
            raise ValidationError('limit 与 offset 必须是整数')
        include_raw = str(request.query_params.get('include_raw') or '').lower() in {
            '1', 'true', 'yes',
        }
        payload = _run(
            topology_discovery_service.get_evidence, run_id,
            limit=limit, offset=offset,
            match_status=str(request.query_params.get('match_status') or ''),
            include_raw=include_raw,
        )
        if payload is None:
            raise NotFound('拓扑采集记录不存在。')
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'discovery-runs/(?P<run_id>[^/]+)/cancel',
    )
    def cancel_discovery_run(self, request, run_id=None):
        _require_permission(request, 'netops.topology.manage', '没有取消拓扑采集的权限。')
        from . import topology_discovery_service

        cancelled = _run(topology_discovery_service.cancel_run, run_id)
        mirror_event(
            request,
            action='netops.topology.cancel',
            title='取消网络拓扑采集',
            resource_type='netops.topology.run',
            resource_id=run_id,
        )
        return Response({'cancelled': bool(cancelled), 'run_id': run_id})

    # ----- 协议证据 -----

    @action(detail=False, methods=['get'], url_path='protocol-evidence')
    def protocol_evidence(self, request):
        from . import topology_protocol_ops

        with engine_connection() as conn:
            payload = _run(
                topology_protocol_ops.list_evidence, request.query_params, conn=conn,
            )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'protocol-evidence/collect/(?P<device_id>[^/.]+)',
    )
    def collect_protocol_evidence(self, request, device_id=None):
        _require_permission(
            request, 'netops.topology.manage', '没有采集协议证据的权限。',
        )
        from . import topology_protocol_ops

        try:
            with engine_connection() as conn:
                payload = _run(
                    topology_protocol_ops.collect_evidence, device_id, conn=conn,
                )
        except Exception as exc:  # noqa: BLE001 - 失败写事件墙后继续抛出
            mirror_failure(
                request,
                action='netops.topology.protocol_evidence',
                title='采集拓扑协议证据失败',
                error='协议证据采集失败，请检查设备凭据、平台类型与采集策略。',
                resource_type='netops.topology.protocol_evidence',
                resource_id=str(device_id or ''),
            )
            raise
        device = payload.get('device') or {}
        mirror_event(
            request,
            action='netops.topology.protocol_evidence',
            title=f'采集拓扑协议证据：{device.get("hostname") or device.get("id") or device_id}',
            summary=f'写入 {payload.get("observations_count", 0)} 条协议观测',
            resource_type='netops.topology.protocol_evidence',
            resource_id=str(device.get('id') or device_id or ''),
            metadata={
                'observations_count': payload.get('observations_count', 0),
                'protocols': payload.get('protocols') or [],
            },
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='generation-status')
    def generation_status(self, request):
        from . import topology_discovery_service

        return Response(_run(topology_discovery_service.generation_status))

    @action(detail=False, methods=['post'], url_path='graph/rebuild')
    def rebuild_graph(self, request):
        _require_permission(request, 'netops.topology.manage', '没有重建拓扑图的权限。')
        from . import topology_discovery_service

        payload = _run(topology_discovery_service.rebuild_graph)
        mirror_event(
            request,
            action='netops.topology.rebuild',
            title='重建网络拓扑图',
            resource_type='netops.topology.graph',
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='graph/history')
    def graph_history(self, request):
        try:
            limit = int(request.query_params.get('limit') or 100)
            offset = int(request.query_params.get('offset') or 0)
        except (TypeError, ValueError):
            raise ValidationError('limit 与 offset 必须是整数')

        def _history():
            from netops.engine.services.topology_graph_service import get_topology_history

            return get_topology_history(
                tenant_id='tenant-default',
                edge_id=str(request.query_params.get('edge_id') or '') or None,
                node_id=str(request.query_params.get('node_id') or '') or None,
                event_type=str(request.query_params.get('event_type') or '') or None,
                limit=limit,
                offset=offset,
            )

        return Response(_run(_history))

    @action(
        detail=False, methods=['get'],
        url_path=r'graph/edges/(?P<edge_id>[^/]+)/evidence',
    )
    def edge_evidence(self, request, edge_id=None):
        try:
            limit = int(request.query_params.get('limit') or 200)
        except (TypeError, ValueError):
            raise ValidationError('limit 必须是整数')

        def _evidence():
            from netops.engine.services.topology_graph_service import get_edge_evidence

            return get_edge_evidence(
                edge_id, tenant_id='tenant-default', limit=limit,
            )

        return Response({'items': _run(_evidence)})

    # ----- 拓扑图标 -----

    @action(
        detail=False, methods=['get', 'post'], url_path='icons',
        parser_classes=[MultiPartParser, FormParser, JSONParser],
    )
    def icons(self, request):
        from netops.engine.services import topology_icon_service

        if request.method == 'GET':
            payload = _run(topology_icon_service.list_topology_icons)
            return Response(_rewrite_icon_urls(payload))
        _require_permission(request, 'netops.topology.manage', '没有管理拓扑图标的权限。')
        upload = request.FILES.get('file')
        if upload is None:
            raise ValidationError('请选择 SVG 或 PNG 图标文件。')
        content = upload.read(topology_icon_service.MAX_ICON_SIZE_BYTES + 1)
        payload = _run(
            topology_icon_service.create_topology_icon,
            device_type=str(request.data.get('device_type') or ''),
            name=str(request.data.get('name') or ''),
            filename=str(upload.name or ''),
            content_type=upload.content_type,
            content=content,
            actor_id=request.user.get_username(),
        )
        mirror_event(
            request,
            action='netops.topology.icon.create',
            title=f"上传拓扑图标 {payload.get('name')}",
            resource_type='netops.topology.icon',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('name') or ''),
        )
        return Response(_rewrite_icon_urls({'icons': [payload]})['icons'][0], status=status.HTTP_201_CREATED)

    @action(
        detail=False, methods=['get'],
        url_path=r'icons/(?P<icon_id>[^/]+)/content',
    )
    def icon_content(self, request, icon_id=None):
        from netops.engine.services import topology_icon_service

        content, content_type = _run(
            topology_icon_service.get_topology_icon_content, icon_id,
        )
        response = HttpResponse(content, content_type=content_type)
        response['Content-Disposition'] = 'inline'
        response['Cache-Control'] = 'private, max-age=3600'
        return response

    @action(
        detail=False, methods=['put'],
        url_path=r'icons/defaults/(?P<device_type>[^/]+)',
    )
    def icon_default(self, request, device_type=None):
        _require_permission(request, 'netops.topology.manage', '没有管理拓扑图标的权限。')
        from netops.engine.services import topology_icon_service

        payload = request.data if isinstance(request.data, dict) else {}
        icon_id = payload.get('icon_id')
        _run(
            topology_icon_service.set_topology_icon_default,
            device_type=device_type,
            icon_id=str(icon_id) if icon_id else None,
            actor_id=request.user.get_username(),
        )
        mirror_event(
            request,
            action='netops.topology.icon.default',
            title=f'设置 {device_type} 默认拓扑图标',
            resource_type='netops.topology.icon.default',
            resource_id=str(device_type or ''),
        )
        return Response({'device_type': device_type, 'icon_id': icon_id or None})

    @action(
        detail=False, methods=['put'],
        url_path=r'icons/devices/(?P<device_id>[^/]+)',
    )
    def device_icon(self, request, device_id=None):
        _require_permission(request, 'netops.topology.manage', '没有管理拓扑图标的权限。')
        from netops.engine.services import topology_icon_service

        payload = request.data if isinstance(request.data, dict) else {}
        icon_id = payload.get('icon_id')
        device_type = str(payload.get('device_type') or '')
        _run(
            topology_icon_service.set_topology_device_icon,
            device_id=device_id,
            device_type=device_type,
            icon_id=str(icon_id) if icon_id else None,
            actor_id=request.user.get_username(),
        )
        mirror_event(
            request,
            action='netops.topology.icon.device',
            title='设置设备拓扑图标',
            resource_type='netops.device',
            resource_id=str(device_id or ''),
        )
        return Response({
            'device_id': device_id,
            'device_type': device_type,
            'icon_id': icon_id or None,
        })


def _rewrite_icon_urls(payload):
    result = dict(payload or {})
    icons = []
    for item in result.get('icons') or []:
        icon = dict(item)
        icon['content_url'] = f"/api/netops/topology/icons/{icon.get('id')}/content/"
        icons.append(icon)
    result['icons'] = icons
    return result


class WanLinkViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    required_permissions = ('netops.wan.view',)
    rbac_permissions = {
        'list': 'netops.wan.view',
        'retrieve': 'netops.wan.view',
        'history': 'netops.wan.view',
        'maintenance_windows': 'netops.wan.view',
        'maintenance_window': 'netops.wan.view',
        'capacity_recommendations': 'netops.wan.view',
        'refresh_capacity': 'netops.wan.view',
        'update_capacity': 'netops.wan.view',
        'probe_targets': 'netops.wan.view',
        'probe_bindings': 'netops.wan.view',
        'probe_binding': 'netops.wan.view',
        'alert_events': 'netops.wan.view',
        'alert_workflow': 'netops.wan.view',
        'options': 'netops.wan.view',
        'refresh_device_interfaces': 'netops.wan.view',
        'cockpit': 'netops.wan.view',
        'create': 'netops.wan.view',
        'update': 'netops.wan.view',
        'partial_update': 'netops.wan.view',
        'destroy': 'netops.wan.view',
        'circuit': 'netops.wan.view',
        'sla': 'netops.wan.view',
        'sla_history': 'netops.wan.view',
        'endpoints': 'netops.wan.view',
        'endpoint_history': 'netops.wan.view',
        'archive': 'netops.wan.view',
        'test_config': 'netops.wan.view',
        'test_collection': 'netops.wan.view',
        'trigger': 'netops.wan.view',
        'line_sla': 'netops.wan.view',
        'quality_slots': 'netops.wan.view',
        'probe_samples': 'netops.wan.view',
        'probe_run': 'netops.wan.view',
    }

    def create(self, request):
        _require_permission(request, 'netops.wan.manage', '没有新建 WAN 链路的权限。')
        payload = request.data if isinstance(request.data, dict) else {}

        def _call():
            from netops.engine.services.wan_link_service import upsert_wan_link

            return upsert_wan_link(payload)

        result = _run(_call)
        mirror_event(
            request,
            action='netops.wan.link.create',
            title=f"新建 WAN 链路 {result.get('link_name') or result.get('id')}",
            resource_type='netops.wan.link',
            resource_id=str(result.get('id') or ''),
            resource_name=str(result.get('link_name') or ''),
        )
        return Response(result, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        return self._save_link(request, pk, partial=False)

    def partial_update(self, request, pk=None):
        return self._save_link(request, pk, partial=True)

    def _save_link(self, request, pk, partial):
        _require_permission(request, 'netops.wan.manage', '没有修改 WAN 链路的权限。')
        payload = dict(request.data) if isinstance(request.data, dict) else {}
        if partial:
            def _current():
                from netops.engine.services.wan_link_service import get_wan_link

                return get_wan_link(pk, tenant_id='')

            current = _run(_current)
            if current is None:
                raise NotFound('WAN 链路不存在')
            merged = {
                'device_id': current.get('device_id'),
                'interface_id': current.get('interface_id'),
                'site_id': current.get('site_id'),
                'link_name': current.get('link_name'),
                'link_role': current.get('link_role'),
                'direction_mode': current.get('direction_mode'),
                'contracted_download_mbps': (
                    (current.get('contracted_download_bps') or 0) / 1_000_000
                ),
                'contracted_upload_mbps': (
                    (current.get('contracted_upload_bps') or 0) / 1_000_000
                ),
                'collection_interval_sec': current.get('collection_interval_sec'),
                'enabled': current.get('enabled'),
            }
            merged.update(payload)
            payload = merged

        def _call():
            from netops.engine.services.wan_link_service import upsert_wan_link

            return upsert_wan_link(payload, pk)

        result = _run(_call)
        mirror_event(
            request,
            action='netops.wan.link.update',
            title=f"更新 WAN 链路 {result.get('link_name') or pk}",
            resource_type='netops.wan.link',
            resource_id=str(pk),
            resource_name=str(result.get('link_name') or ''),
        )
        return Response(result)

    def destroy(self, request, pk=None):
        _require_permission(request, 'netops.wan.manage', '没有删除 WAN 链路的权限。')
        from netops.engine.services.wan_link_service import delete_wan_link

        deleted = _run(delete_wan_link, pk)
        if not deleted:
            raise NotFound('WAN 链路不存在')
        mirror_event(
            request,
            action='netops.wan.link.delete',
            title='删除 WAN 链路',
            resource_type='netops.wan.link',
            resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['get'], url_path='line-sla')
    def line_sla(self, request, pk=None):
        persist = str(request.query_params.get('persist') or '').strip().lower() in {
            '1', 'true', 'yes', 'on',
        }
        payload = _run_line(
            wan_line_ops.line_sla, pk,
            window=str(request.query_params.get('window') or '24h'),
            persist_snapshot=persist,
        )
        if payload is None:
            raise NotFound('WAN 链路不存在')
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='quality-slots')
    def quality_slots(self, request, pk=None):
        page, page_size = _page_params(request, wan_line_ops.DEFAULT_PAGE_SIZE)
        with engine_connection() as conn:
            payload = _run(
                wan_line_ops.quality_slots, conn, pk,
                page=page, page_size=page_size,
            )
        if payload is None:
            raise NotFound('WAN 链路不存在')
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='probe-samples')
    def probe_samples(self, request, pk=None):
        page, page_size = _page_params(request, wan_line_ops.DEFAULT_PAGE_SIZE)
        with engine_connection() as conn:
            payload = _run(
                wan_line_ops.probe_samples, conn, pk,
                page=page, page_size=page_size,
            )
        if payload is None:
            raise NotFound('WAN 链路不存在')
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='probe-run')
    def probe_run(self, request, pk=None):
        _require_permission(request, 'netops.wan.manage', '没有执行 WAN 线路探测的权限。')
        payload = _run_line(wan_line_ops.run_probe, pk)
        mirror_event(
            request,
            action='netops.wan.line_probe.run',
            title=f"执行 WAN 线路探测 {pk}",
            summary=str(payload.get('status') or ''),
            resource_type='netops.wan.link',
            resource_id=str(pk),
            metadata={
                'contexts': payload.get('contexts'),
                'samples': payload.get('samples'),
                'reason_code': payload.get('reason_code'),
            },
        )
        return Response(payload)

    @action(detail=True, methods=['get', 'put'], url_path='circuit')
    def circuit(self, request, pk=None):
        from netops.engine.services import wan_circuit_service

        if request.method == 'GET':
            payload = _run(
                wan_circuit_service.get_wan_circuit, pk, tenant_id='',
            )
            if payload is None:
                raise NotFound('WAN 链路不存在')
            return Response(payload)
        _require_permission(request, 'netops.wan.manage', '没有修改 WAN 电路的权限。')

        payload = request.data if isinstance(request.data, dict) else {}
        actor = _wan_actor(request)
        result = _run(
            wan_circuit_service.save_wan_circuit,
            payload,
            tenant_id='',
            actor_id=str(actor.get('id') or ''),
            link_id=pk,
        )
        mirror_event(
            request,
            action='netops.wan.circuit.save',
            title=f"保存 WAN 电路 {result.get('link_name') or pk}",
            resource_type='netops.wan.circuit',
            resource_id=str(pk),
            resource_name=str(result.get('link_name') or ''),
            metadata={'configuration_version': result.get('configuration_version')},
        )
        return Response(result)

    @action(detail=True, methods=['get', 'put'], url_path='sla')
    def sla(self, request, pk=None):
        from netops.engine.services import wan_circuit_service

        if request.method == 'GET':
            window = str(request.query_params.get('window') or '24h')
            payload = _run(
                wan_circuit_service.get_wan_circuit_sla,
                pk, tenant_id='', window=window,
            )
            if payload is None:
                raise NotFound('WAN 链路不存在')
            return Response(payload)
        _require_permission(request, 'netops.wan.manage', '没有修改 WAN SLA 策略的权限。')
        payload = request.data if isinstance(request.data, dict) else {}
        actor = _wan_actor(request)
        result = _run(
            wan_circuit_service.upsert_wan_circuit_sla_policy,
            pk, payload, tenant_id='', actor_id=str(actor.get('id') or ''),
        )
        mirror_event(
            request,
            action='netops.wan.sla.save',
            title='更新 WAN SLA 策略',
            resource_type='netops.wan.sla',
            resource_id=str(pk),
            metadata={'policy_version': result.get('policy_version')},
        )
        return Response(result)

    @action(detail=True, methods=['get'], url_path='sla-history')
    def sla_history(self, request, pk=None):
        from netops.engine.services import wan_circuit_service

        page, page_size = _page_params(request)
        payload = _run(
            wan_circuit_service.list_wan_circuit_sla_history,
            pk, tenant_id='', page=page, page_size=page_size,
        )
        if payload is None:
            raise NotFound('WAN 链路不存在')
        return Response(payload)

    @action(detail=True, methods=['put'], url_path='endpoints')
    def endpoints(self, request, pk=None):
        _require_permission(request, 'netops.wan.manage', '没有修改 WAN 电路端点的权限。')
        from netops.engine.services import wan_circuit_service

        payload = request.data if isinstance(request.data, dict) else {}
        try:
            expected_version = int(payload.get('expected_version'))
        except (TypeError, ValueError):
            raise ValidationError('expected_version 必须是整数')
        endpoints = payload.get('endpoints')
        actor = _wan_actor(request)
        result = _run(
            wan_circuit_service.replace_wan_circuit_endpoints,
            pk, endpoints, expected_version=expected_version,
            tenant_id='', actor_id=str(actor.get('id') or ''),
        )
        mirror_event(
            request,
            action='netops.wan.endpoints.save',
            title='更新 WAN 电路端点',
            resource_type='netops.wan.circuit',
            resource_id=str(pk),
            metadata={'configuration_version': result.get('configuration_version')},
        )
        return Response(result)

    @action(detail=True, methods=['get'], url_path='endpoint-history')
    def endpoint_history(self, request, pk=None):
        from netops.engine.services import wan_circuit_service

        payload = _run(
            wan_circuit_service.list_wan_circuit_endpoint_history,
            pk, tenant_id='',
        )
        if payload is None:
            raise NotFound('WAN 链路不存在')
        return Response({'items': payload, 'total': len(payload)})

    @action(detail=True, methods=['post'], url_path='archive')
    def archive(self, request, pk=None):
        _require_permission(request, 'netops.wan.manage', '没有归档 WAN 电路的权限。')
        from netops.engine.services import wan_circuit_service

        actor = _wan_actor(request)
        result = _run(
            wan_circuit_service.archive_wan_circuit,
            pk, tenant_id='', actor_id=str(actor.get('id') or ''),
        )
        mirror_event(
            request,
            action='netops.wan.circuit.archive',
            title='归档 WAN 电路',
            resource_type='netops.wan.circuit',
            resource_id=str(pk),
        )
        return Response(result)

    @action(detail=True, methods=['post'], url_path='test-config')
    def test_config(self, request, pk=None):
        _require_permission(request, 'netops.wan.manage', '没有测试 WAN 链路配置的权限。')
        from netops.engine.services.wan_link_service import test_wan_link_configuration

        payload = dict(request.data) if isinstance(request.data, dict) else {}
        payload.setdefault('id', pk)

        def _call():
            return collection_diagnostics_ops._run_async(
                test_wan_link_configuration(payload),
            )

        return Response(_run(_call))

    @action(detail=True, methods=['post'], url_path='test')
    def test_collection(self, request, pk=None):
        _require_permission(request, 'netops.wan.manage', '没有测试 WAN 链路采集的权限。')
        from netops.engine.services.wan_link_service import test_wan_link_collection

        def _call():
            return collection_diagnostics_ops._run_async(
                test_wan_link_collection(pk),
            )

        result = _run(_call)
        if result is None:
            raise NotFound('WAN 链路不存在')
        return Response(result)

    @action(detail=False, methods=['post'])
    def trigger(self, request):
        _require_permission(request, 'netops.wan.manage', '没有手动触发 WAN 采集的权限。')
        try:
            with engine_connection() as conn:
                payload = wan_collection_ops.trigger(conn, self.netops_user())
        except wan_collection_ops.WanCollectionThrottled as exc:
            raise WanCollectionThrottled(str(exc)) from exc
        except wan_collection_ops.WanCollectionBusy as exc:
            raise NetopsConflict(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.wan.collection.trigger',
            title='手动触发 WAN 采集',
            summary=f"采集 {payload.get('total') or 0} 条链路",
            resource_type='netops.wan.collection',
            metadata={'counts': payload.get('counts') or {}},
        )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def options(self, request):
        params = request.query_params

        def _call():
            from netops.engine.services.wan_link_service import list_wan_link_options

            return list_wan_link_options(
                site_id=str(params.get('site_id') or ''),
                device_id=str(params.get('device_id') or ''),
                tenant_id='',
            )

        return Response(_run(_call))

    @action(
        detail=False,
        methods=['post'],
        url_path=r'options/devices/(?P<device_id>[^/.]+)/interfaces/refresh',
        url_name='options-devices-interfaces-refresh',
    )
    def refresh_device_interfaces(self, request, device_id=None):
        """按设备执行一次只读 SNMP 接口清单采集并落库，返回刷新后的接口。"""
        _require_permission(
            request, 'netops.wan.manage', '没有刷新 WAN 接口清单的权限。',
        )
        try:
            payload = wan_interface_ops.refresh(
                device_id,
                action=str(request.query_params.get('action') or 'create'),
            )
        except wan_interface_ops.InterfaceRefreshError as exc:
            if exc.conflict:
                raise NetopsConflict(str(exc)) from exc
            raise NetopsEngineError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc

        device = payload.get('device') or {}
        refresh_info = payload.get('refresh') or {}
        mirror_event(
            request,
            action='netops.wan.interface_refresh',
            title=f"刷新 WAN 设备接口 {device.get('hostname') or device_id}",
            summary=(
                f"接口 {payload.get('interface_count') or 0}，"
                f"更新 {refresh_info.get('updated_count') or 0}"
            ),
            resource_type='netops.device',
            resource_id=str(device_id),
            resource_name=str(device.get('hostname') or ''),
            metadata={
                'action': refresh_info.get('action'),
                'interface_count': payload.get('interface_count'),
                'updated_count': refresh_info.get('updated_count'),
            },
        )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def cockpit(self, request):
        from netops.engine.services import wan_p2_service

        return Response(_run(wan_p2_service.get_wan_cockpit, tenant_id=''))

    def list(self, request):
        page, page_size = _page_params(request)
        params = request.query_params

        def _call():
            from netops.engine.services.wan_link_service import list_wan_links

            return list_wan_links(
                page=page,
                page_size=page_size,
                site_id=str(params.get('site_id') or ''),
                provider=str(params.get('provider') or ''),
                health_status=str(params.get('health_status') or ''),
                link_role=str(params.get('link_role') or ''),
                group_id=str(params.get('group_id') or ''),
                keyword=str(params.get('keyword') or ''),
                tenant_id='',
            )

        payload = _run(_call)
        if isinstance(payload, dict):
            payload.setdefault('page', page)
            payload.setdefault('page_size', page_size)
        return Response(payload)

    def retrieve(self, request, pk=None):
        def _call():
            from netops.engine.services.wan_link_service import get_wan_link

            return get_wan_link(pk, tenant_id='')

        payload = _run(_call)
        if payload is None:
            from rest_framework.exceptions import NotFound

            raise NotFound('WAN 链路不存在')
        return Response(payload)

    @action(detail=True, methods=['get'])
    def history(self, request, pk=None):
        try:
            hours = int(request.query_params.get('history_hours') or 24)
        except (TypeError, ValueError):
            raise ValidationError('history_hours 必须是整数')

        def _call():
            from netops.engine.services.wan_link_service import get_wan_link_history

            return get_wan_link_history(pk, history_hours=hours, tenant_id='')

        payload = _run(_call)
        if payload is None:
            from rest_framework.exceptions import NotFound

            raise NotFound('WAN 链路不存在')
        return Response(payload)

    @action(detail=False, methods=['get', 'post'], url_path='maintenance-windows')
    def maintenance_windows(self, request):
        from netops.engine.services import wan_p1_service

        if request.method == 'GET':
            items = _run(
                wan_p1_service.list_wan_maintenance_windows, tenant_id='',
            )
            return Response({'items': items, 'total': len(items)})
        _require_permission(request, 'netops.wan.manage', '没有管理 WAN 维护窗口的权限。')
        payload = request.data if isinstance(request.data, dict) else {}
        window_id = str(payload.get('id') or '') or None
        result = _run(
            wan_p1_service.upsert_wan_maintenance_window,
            payload, _wan_actor(request), window_id,
        )
        mirror_event(
            request,
            action='netops.wan.window.save',
            title=f"保存 WAN 维护窗口 {result.get('name')}",
            resource_type='netops.wan.maintenance_window',
            resource_id=str(result.get('id') or ''),
            resource_name=str(result.get('name') or ''),
        )
        return Response(result, status=status.HTTP_201_CREATED if not window_id else status.HTTP_200_OK)

    @action(
        detail=False, methods=['put', 'patch', 'delete'],
        url_path=r'maintenance-windows/(?P<window_id>[^/]+)',
    )
    def maintenance_window(self, request, window_id=None):
        _require_permission(request, 'netops.wan.manage', '没有管理 WAN 维护窗口的权限。')
        from netops.engine.services import wan_p1_service

        if request.method == 'DELETE':
            deleted = _run(
                wan_p1_service.delete_wan_maintenance_window,
                window_id, tenant_id='',
            )
            if not deleted:
                raise NotFound('WAN 维护窗口不存在。')
            mirror_event(
                request,
                action='netops.wan.window.delete',
                title='删除 WAN 维护窗口',
                resource_type='netops.wan.maintenance_window',
                resource_id=window_id,
            )
            return Response(status=status.HTTP_204_NO_CONTENT)
        payload = dict(request.data) if isinstance(request.data, dict) else {}
        result = _run(
            wan_p1_service.upsert_wan_maintenance_window,
            payload, _wan_actor(request), window_id,
        )
        mirror_event(
            request,
            action='netops.wan.window.save',
            title=f"保存 WAN 维护窗口 {result.get('name')}",
            resource_type='netops.wan.maintenance_window',
            resource_id=window_id,
            resource_name=str(result.get('name') or ''),
        )
        return Response(result)

    @action(detail=False, methods=['get'], url_path='capacity-recommendations')
    def capacity_recommendations(self, request):
        from netops.engine.services import wan_p2_service

        items = _run(
            wan_p2_service.list_wan_capacity_recommendations,
            str(request.query_params.get('link_id') or ''),
            tenant_id='',
        )
        return Response({'items': items, 'total': len(items)})

    @action(detail=False, methods=['post'], url_path='capacity-recommendations/refresh')
    def refresh_capacity(self, request):
        _require_permission(request, 'netops.wan.manage', '没有刷新 WAN 容量建议的权限。')
        from netops.engine.services import wan_p2_service

        result = _run(wan_p2_service.build_capacity_recommendations)
        mirror_event(
            request,
            action='netops.wan.capacity.refresh',
            title='刷新 WAN 容量建议',
            resource_type='netops.wan.capacity',
        )
        return Response(result)

    @action(
        detail=False, methods=['patch'],
        url_path=r'capacity-recommendations/(?P<recommendation_id>[^/]+)',
    )
    def update_capacity(self, request, recommendation_id=None):
        _require_permission(request, 'netops.wan.manage', '没有处理 WAN 容量建议的权限。')
        from netops.engine.services import wan_p2_service

        payload = request.data if isinstance(request.data, dict) else {}
        result = _run(
            wan_p2_service.update_wan_capacity_recommendation,
            recommendation_id,
            str(payload.get('status') or ''),
            _wan_actor(request),
            str(payload.get('note') or ''),
        )
        if result is None:
            raise NotFound('WAN 容量建议不存在。')
        mirror_event(
            request,
            action='netops.wan.capacity.review',
            title='处理 WAN 容量建议',
            resource_type='netops.wan.capacity',
            resource_id=recommendation_id,
        )
        return Response(result)

    @action(detail=False, methods=['get'], url_path='probe-targets')
    def probe_targets(self, request):
        with engine_connection() as conn:
            payload = _run(
                wan_ops.list_probe_targets, conn,
                str(request.query_params.get('keyword') or ''),
            )
        return Response(payload)

    @action(detail=False, methods=['get', 'post'], url_path='probe-bindings')
    def probe_bindings(self, request):
        if request.method == 'GET':
            payload = _run(
                wan_ops.list_probe_bindings,
                str(request.query_params.get('link_id') or ''),
                str(request.query_params.get('target_id') or ''),
                str(request.query_params.get('purpose') or ''),
            )
            return Response(payload)
        _require_permission(request, 'netops.wan.manage', '没有管理 WAN 探测绑定的权限。')
        result = _run(
            wan_ops.save_probe_binding, request.data or {}, _wan_actor(request),
        )
        mirror_event(
            request,
            action='netops.wan.probe_binding.save',
            title=f"保存 WAN 探测绑定 {result.get('target_name') or result.get('target_id')}",
            summary=f"链路 {result.get('link_name') or result.get('link_id')}",
            resource_type='netops.wan.probe_binding',
            resource_id=str(result.get('id') or ''),
            resource_name=str(result.get('target_name') or ''),
            metadata={'purpose': result.get('purpose'), 'enabled': result.get('enabled')},
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(
        detail=False, methods=['put', 'patch', 'delete'],
        url_path=r'probe-bindings/(?P<binding_id>[^/]+)',
    )
    def probe_binding(self, request, binding_id=None):
        _require_permission(request, 'netops.wan.manage', '没有管理 WAN 探测绑定的权限。')
        if request.method == 'DELETE':
            deleted = _run(
                wan_ops.delete_probe_binding, binding_id, _wan_actor(request),
            )
            if not deleted:
                raise NotFound('WAN 探测绑定不存在。')
            mirror_event(
                request,
                action='netops.wan.probe_binding.delete',
                title='删除 WAN 探测绑定',
                resource_type='netops.wan.probe_binding',
                resource_id=binding_id,
            )
            return Response(status=status.HTTP_204_NO_CONTENT)
        result = _run(
            wan_ops.save_probe_binding,
            request.data or {}, _wan_actor(request), binding_id,
        )
        mirror_event(
            request,
            action='netops.wan.probe_binding.save',
            title=f"保存 WAN 探测绑定 {result.get('target_name') or result.get('target_id')}",
            summary=f"链路 {result.get('link_name') or result.get('link_id')}",
            resource_type='netops.wan.probe_binding',
            resource_id=binding_id,
            resource_name=str(result.get('target_name') or ''),
            metadata={'purpose': result.get('purpose'), 'enabled': result.get('enabled')},
        )
        return Response(result)

    @action(detail=False, methods=['get'], url_path='alerts')
    def alert_events(self, request):
        page, page_size = _page_params(request)
        params = request.query_params
        payload = _run(
            wan_ops.list_alert_events,
            page=page,
            page_size=page_size,
            status=str(params.get('status') or ''),
            severity=str(params.get('severity') or ''),
            site_id=str(params.get('site_id') or ''),
            provider=str(params.get('provider') or ''),
            link_id=str(params.get('link_id') or ''),
            keyword=str(params.get('keyword') or ''),
            start_at=str(params.get('start_at') or ''),
            end_at=str(params.get('end_at') or ''),
        )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'alerts/(?P<event_id>[^/]+)/workflow',
    )
    def alert_workflow(self, request, event_id=None):
        _require_permission(request, 'netops.wan.manage', '没有处理 WAN 告警的权限。')
        payload = request.data if isinstance(request.data, dict) else {}
        action_value = str(payload.get('action') or '')
        result = _run(
            wan_ops.update_alert_workflow,
            event_id, action_value, _wan_actor(request),
            str(payload.get('note') or ''),
        )
        if not result:
            raise NotFound('WAN 告警事件不存在。')
        mirror_event(
            request,
            action='netops.wan.alert.workflow',
            title=(
                f"确认 WAN 告警 {result.get('title') or event_id}"
                if action_value.strip().lower() == 'acknowledge'
                else f"关闭 WAN 告警 {result.get('title') or event_id}"
            ),
            summary=str(payload.get('note') or ''),
            resource_type='netops.wan.alert',
            resource_id=event_id,
            resource_name=str(result.get('title') or ''),
            metadata={'status': result.get('status')},
        )
        return Response(result)


class WanCorrelationViewSet(NetopsServiceViewSet):
    """WAN 根因关联事件：列表、详情与重算。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.wan.view',)
    rbac_permissions = {
        'list': 'netops.wan.view',
        'retrieve': 'netops.wan.view',
        'recompute': 'netops.wan.view',
    }

    def list(self, request):
        page, page_size = _page_params(request)
        params = request.query_params
        from netops.engine.services import wan_p2_service

        payload = _run(
            wan_p2_service.list_wan_correlation_events,
            page=page,
            page_size=page_size,
            status=str(params.get('status') or ''),
            code=str(params.get('code') or ''),
            severity=str(params.get('severity') or ''),
            site_id=str(params.get('site_id') or ''),
            provider=str(params.get('provider') or ''),
            keyword=str(params.get('keyword') or ''),
            start_at=str(params.get('start_at') or ''),
            end_at=str(params.get('end_at') or ''),
            tenant_id='',
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        from netops.engine.services import wan_p2_service

        payload = _run(wan_p2_service.get_wan_correlation_event, pk, tenant_id='')
        if payload is None:
            raise NotFound('WAN 关联事件不存在')
        return Response(payload)

    @action(detail=False, methods=['post'])
    def recompute(self, request):
        _require_permission(request, 'netops.wan.manage', '没有重算 WAN 关联事件的权限。')
        from netops.engine.services import wan_p2_service

        result = _run(wan_p2_service.recompute_wan_correlations)
        mirror_event(
            request,
            action='netops.wan.correlation.recompute',
            title='重算 WAN 关联事件',
            summary=str(result.get('evaluated') if isinstance(result, dict) else ''),
            resource_type='netops.wan.correlation',
            metadata={'result': result if isinstance(result, dict) else None},
        )
        return Response(result)


class WanLinkGroupViewSet(NetopsServiceViewSet):
    """WAN 链路分组：主备/负载均衡成员编排。引擎不提供删除。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.wan.view',)
    rbac_permissions = {
        'list': 'netops.wan.view',
        'retrieve': 'netops.wan.view',
        'create': 'netops.wan.view',
        'update': 'netops.wan.view',
        'partial_update': 'netops.wan.view',
        'destroy': 'netops.wan.view',
    }

    def _groups(self):
        from netops.engine.services import wan_p1_service

        return _run(wan_p1_service.list_wan_link_groups, tenant_id='')

    def list(self, request):
        items = self._groups()
        return Response({'items': items, 'total': len(items)})

    def retrieve(self, request, pk=None):
        for item in self._groups():
            if str(item.get('id')) == str(pk):
                return Response(item)
        raise NotFound('WAN 链路分组不存在')

    def create(self, request):
        return self._save_group(request, None, status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        return self._save_group(request, pk)

    def partial_update(self, request, pk=None):
        return self._save_group(request, pk)

    def destroy(self, request, pk=None):
        _require_permission(request, 'netops.wan.manage', '没有删除 WAN 链路分组的权限。')
        from netops.engine.services import wan_p1_service

        try:
            result = wan_p1_service.delete_wan_link_group(pk, _wan_actor(request))
        except wan_p1_service.WanLinkGroupInUseError as exc:
            raise NetopsConflict('WAN 链路分组仍有成员，请先移除成员再删除。') from exc
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.wan.group.delete',
            title=f"删除 WAN 链路分组 {result.get('group_name') or ''}",
            resource_type='netops.wan.link_group',
            resource_id=str(pk),
            resource_name=str(result.get('group_name') or ''),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _save_group(self, request, group_id, success_status=status.HTTP_200_OK):
        _require_permission(request, 'netops.wan.manage', '没有管理 WAN 链路分组的权限。')
        from netops.engine.services import wan_p1_service

        payload = dict(request.data) if isinstance(request.data, dict) else {}
        if group_id:
            current = next(
                (item for item in self._groups() if str(item.get('id')) == str(group_id)),
                None,
            )
            if current is None:
                raise NotFound('WAN 链路分组不存在')
            merged = {
                'group_name': current.get('group_name'),
                'mode': current.get('mode'),
                'site_id': current.get('site_id'),
                'provider': current.get('provider'),
                'enabled': current.get('enabled'),
                'members': [
                    {
                        'link_id': member.get('link_id'),
                        'role': member.get('role'),
                        'priority': member.get('priority'),
                        'weight': member.get('weight'),
                    }
                    for member in (current.get('members') or [])
                ],
            }
            merged.update(payload)
            payload = merged
        result = _run(
            wan_p1_service.upsert_wan_link_group,
            payload, _wan_actor(request), group_id,
        )
        mirror_event(
            request,
            action='netops.wan.group.save',
            title=f"保存 WAN 链路分组 {result.get('group_name') or ''}",
            resource_type='netops.wan.link_group',
            resource_id=str(result.get('id') or ''),
            resource_name=str(result.get('group_name') or ''),
            metadata={'mode': result.get('mode')},
        )
        return Response(result, status=success_status)


class WanReportViewSet(NetopsServiceViewSet):
    """WAN 报表：生成、列表、详情与导出标记。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.wan.view',)
    rbac_permissions = {
        'list': 'netops.wan.view',
        'retrieve': 'netops.wan.view',
        'create': 'netops.wan.view',
        'exported': 'netops.wan.view',
    }

    def list(self, request):
        from netops.engine.services import wan_p1_service

        try:
            limit = int(request.query_params.get('limit') or 20)
        except (TypeError, ValueError):
            raise ValidationError('limit 必须是整数')
        items = _run(
            wan_p1_service.list_wan_reports,
            report_type=str(request.query_params.get('report_type') or ''),
            limit=limit,
            tenant_id='',
        )
        return Response({'items': items, 'total': len(items)})

    def retrieve(self, request, pk=None):
        from netops.engine.services import wan_p1_service

        payload = _run(wan_p1_service.get_wan_report, pk, tenant_id='')
        if payload is None:
            raise NotFound('WAN 报表不存在')
        return Response(payload)

    def create(self, request):
        _require_permission(request, 'netops.wan.manage', '没有生成 WAN 报表的权限。')
        from netops.engine.services import wan_p1_service

        payload = request.data if isinstance(request.data, dict) else {}
        result = _run(
            wan_p1_service.generate_wan_report,
            str(payload.get('report_type') or ''),
            str(payload.get('period_start') or ''),
            str(payload.get('period_end') or ''),
            _wan_actor(request),
        )
        mirror_event(
            request,
            action='netops.wan.report.generate',
            title=f"生成 WAN {result.get('report_type') or ''} 报表",
            resource_type='netops.wan.report',
            resource_id=str(result.get('report_id') or ''),
            metadata={
                'period_start': result.get('period_start'),
                'period_end': result.get('period_end'),
            },
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='exported')
    def exported(self, request, pk=None):
        _require_permission(request, 'netops.wan.manage', '没有导出 WAN 报表的权限。')
        from netops.engine.services import wan_p1_service

        result = _run(
            wan_p1_service.mark_wan_report_exported,
            pk, _wan_actor(request), tenant_id='',
        )
        if result is None:
            raise NotFound('WAN 报表不存在或尚未生成完成')
        mirror_event(
            request,
            action='netops.wan.report.export',
            title='标记 WAN 报表已导出',
            resource_type='netops.wan.report',
            resource_id=pk,
        )
        return Response(result)


class CapacityViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    rbac_permissions = {
        'list': 'netops.capacity.view',
        'forecast': 'netops.capacity.view',
        'device_trend': 'netops.capacity.view',
        'snapshots': 'netops.capacity.view',
        'snapshot_detail': 'netops.capacity.view',
        'snapshot_trend': 'netops.capacity.view',
    }

    def list(self, request):
        with engine_connection() as conn:
            payload = _run(capacity_service.overview, conn)
        return Response(payload)

    @action(detail=False, methods=['get'])
    def forecast(self, request):
        with engine_connection() as conn:
            payload = _run(capacity_service.forecast, conn)
        return Response(payload)

    @action(
        detail=False, methods=['get'],
        url_path=r'devices/(?P<device_id>[^/.]+)/trend',
    )
    def device_trend(self, request, device_id=None):
        try:
            days = int(request.query_params.get('days') or 30)
            top_n = int(request.query_params.get('top_n') or 5)
        except (TypeError, ValueError):
            raise ValidationError('days 与 top_n 必须是整数')
        with engine_connection() as conn:
            payload = _run(
                capacity_service.device_trend, conn, device_id, days, top_n,
            )
        return Response(payload)

    @action(detail=False, methods=['get', 'post'], url_path='snapshots')
    def snapshots(self, request):
        from . import capacity_history_service

        if request.method == 'GET':
            try:
                limit = int(request.query_params.get('limit') or 30)
                offset = int(request.query_params.get('offset') or 0)
            except (TypeError, ValueError):
                raise ValidationError('limit 与 offset 必须是整数')
            with engine_connection() as conn:
                payload = _run(
                    capacity_history_service.list_snapshots, conn, limit, offset,
                )
            return Response(payload)
        _require_permission(request, 'netops.capacity.manage', '没有创建容量快照的权限。')
        with engine_connection() as conn:
            payload = _run(
                capacity_history_service.create_snapshot,
                conn, request.user.get_username(), 'manual',
            )
        mirror_event(
            request,
            action='netops.capacity.snapshot',
            title='创建容量快照',
            resource_type='netops.capacity.snapshot',
            resource_id=str(payload.get('id') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(
        detail=False, methods=['get'],
        url_path=r'snapshots/(?P<snapshot_id>[^/]+)',
    )
    def snapshot_detail(self, request, snapshot_id=None):
        from . import capacity_history_service

        with engine_connection() as conn:
            payload = _run(
                capacity_history_service.get_snapshot, conn, snapshot_id,
            )
        if not payload:
            raise NotFound('容量快照不存在。')
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='snapshot-trend')
    def snapshot_trend(self, request):
        from . import capacity_history_service

        try:
            days = int(request.query_params.get('days') or 30)
        except (TypeError, ValueError):
            raise ValidationError('days 必须是整数')
        with engine_connection() as conn:
            payload = _run(capacity_history_service.trend, conn, days)
        return Response(payload)