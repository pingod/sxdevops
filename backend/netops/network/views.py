"""Wave 4：网络 CMDB（站点/机架/VLAN/VRF）、IPAM、对账与 IP 定位接口。"""
from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, NetopsConflict, NetopsServiceViewSet, translate_engine_exception

from . import cmdb_interface_ops
from . import cmdb_mapping_service
from . import cmdb_resource_ops
from . import endpoint_history_ops
from . import fhrp_current_ops
from . import fhrp_ops
from . import ipam_endpoint_action_ops
from . import ipam_native_ops
from . import ipam_pool_lease_ops
from . import ipam_prefix_ops
from . import ipam_utilization_ops
from . import ip_locator_run_ops
from . import interface_sync_ops
from . import locator_inventory_ops
from . import locator_ops_service
from . import mac_locate_ops
from . import mac_vendor_ops
from . import odf_ops
from . import panorama_ops
from . import prefix_classification_ops
from . import rack_asset_ops
from . import rack_ops_service
from . import rack_quality_ops
from . import rack_type_ops
from . import site_io
from . import vip_ops
from . import vlan_detail_ops
from . import vlan_discovery_ops
from . import vlan_binding_ops
from . import reconciliation_ops_service
from . import routing_neighbor_ops
from . import services as helpers

logger = logging.getLogger(__name__)


def _run(function, *args, **kwargs):
    """调用本模块的辅助函数并统一异常边界。"""
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001
        raise translate_engine_exception(exc) from exc


def _paged(request, default_size=20, max_size=200):
    page = helpers.int_param(request.query_params.get('page'), 1)
    page_size = helpers.int_param(
        request.query_params.get('page_size') or request.query_params.get('limit'),
        default_size,
        maximum=max_size,
    )
    return page, page_size


def _query(request, name, default=''):
    value = request.query_params.get(name)
    return default if value is None else str(value).strip()


def _exception_text(exc):
    """把逐行创建时的 DRF/引擎异常收敛为可写入错误清单的文本。"""
    detail = getattr(exc, 'detail', None)
    if detail is None:
        return str(exc) or '创建失败。'
    if isinstance(detail, (list, tuple)):
        return '；'.join(str(item) for item in detail)
    if isinstance(detail, dict):
        return str(detail.get('detail') or detail)
    return str(detail)


def _auth_context(view, request):
    return helpers.audit_context(request.user, request)


def _load_rack(view, conn, rack_id):
    """读取机架；不存在时返回 404 而不是空问题页。"""
    try:
        return view.call_service('rack_service', 'get_rack', conn, rack_id)
    except ValidationError as exc:
        raise NotFound(f'机架不存在：{rack_id}') from exc


def _space_target_id(request):
    target = str(request.data.get('address_space_id') or '').strip()
    if not target:
        raise ValidationError('address_space_id 不能为空')
    return target


def _id_list(data, key, *, required=False):
    raw = data.get(key)
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ValidationError(f'{key} 必须是数组')
    values = []
    seen = set()
    for item in raw:
        value = str(item or '').strip()
        if not value:
            continue
        if value in seen:
            raise ValidationError(f'{key} 不能包含重复项')
        seen.add(value)
        values.append(value)
    if required and not values:
        raise ValidationError(f'{key} 不能为空')
    return values


def _revision_value(raw, field='expected_revision'):
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValidationError(f'{field} 必须是整数')
    if value < 1:
        raise ValidationError(f'{field} 必须大于等于 1')
    return value


def _expected_revision(data):
    return _revision_value(data.get('expected_revision'))


def _space_overrides(data):
    raw = data.get('address_space_overrides')
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValidationError('address_space_overrides 必须是对象')
    overrides = {}
    for key, value in raw.items():
        key_text = str(key or '').strip()
        value_text = str(value or '').strip()
        if not key_text or not value_text:
            raise ValidationError('地址空间覆盖必须包含候选 ID 和地址空间 ID')
        overrides[key_text] = value_text
    return overrides


class SiteViewSet(NetopsServiceViewSet):
    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'retrieve': 'netops.cmdb.view',
        'export': 'netops.cmdb.view',
        'import_template': 'netops.cmdb.view',
        'import_sites': 'netops.cmdb.manage',
        'create': 'netops.cmdb.manage',
        'update': 'netops.cmdb.manage',
        'partial_update': 'netops.cmdb.manage',
        'destroy': 'netops.cmdb.manage',
    }

    def list(self, request):
        page, page_size = _paged(request)
        with engine_connection() as conn:
            payload = self.call_service(
                'cmdb_service', 'list_sites', conn,
                tenant_id=_query(request, 'tenant_id'),
                q=_query(request, 'q') or _query(request, 'search'),
                page=page, page_size=page_size,
            )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='export')
    def export(self, request):
        with engine_connection() as conn:
            rows = self.call_service(
                'cmdb_service', 'list_sites', conn,
                tenant_id=_query(request, 'tenant_id'),
                q=_query(request, 'q') or _query(request, 'search'),
            )
        response = HttpResponse(
            site_io.export_csv(rows).encode('utf-8-sig'),
            content_type='text/csv; charset=utf-8',
        )
        response['Content-Disposition'] = 'attachment; filename="sites_export.csv"'
        return response

    @action(
        detail=False, methods=['get'],
        url_path='import-template', url_name='import-template',
    )
    def import_template(self, request):
        response = HttpResponse(
            site_io.template_csv().encode('utf-8-sig'),
            content_type='text/csv; charset=utf-8',
        )
        response['Content-Disposition'] = (
            'attachment; filename="netops-site-import-template.csv"'
        )
        return response

    @action(
        detail=False, methods=['post'],
        url_path='import', url_name='import',
    )
    def import_sites(self, request):
        upload = request.FILES.get('file')
        content = upload.read() if upload else request.data.get('content')
        if not content:
            raise ValidationError('请上传 CSV 文件或提供 content 字段。')
        dry_run = helpers.as_bool(request.data.get('dry_run'))
        try:
            records, errors = site_io.parse_import(content)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        with engine_connection() as conn:
            try:
                existing = site_io.load_existing_names(conn)
            except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
                raise translate_engine_exception(exc) from exc
            records, errors = site_io.merge_conflicts(records, errors, existing)
            failed_rows = len({
                item.get('row') for item in errors if item.get('row')
            })
            base = {
                'dry_run': dry_run,
                'total': len(records) + failed_rows,
                'imported': 0,
                'failed': failed_rows,
                'errors': errors,
                'items': [],
            }
            if errors or dry_run:
                return Response(base)

            created = []
            failures = []
            for record in records:
                row_number = record.get('row', 0)
                payload = {
                    key: value for key, value in record.items() if key != 'row'
                }
                try:
                    created.append(self.call_service(
                        'cmdb_service', 'create_site', conn, **payload,
                    ))
                except Exception as exc:  # noqa: BLE001 - 单行失败不阻断其余行
                    failures.append({
                        'row': row_number,
                        'site_name': payload.get('site_name') or '',
                        'field': '',
                        'message': _exception_text(exc),
                    })

            if created or failures:
                mirror_event(
                    request,
                    action='netops.cmdb.site.import',
                    title='批量导入网络站点',
                    summary=(
                        f"新增 {len(created)} 个站点，失败 {len(failures)} 行"
                    ),
                    resource_type='site_batch',
                    metadata={
                        'created': len(created),
                        'failed': len(failures),
                    },
                )
            return Response({
                **base,
                'imported': len(created),
                'failed': len(failures),
                'errors': failures,
                'items': created,
            })

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            payload = self.call_service('cmdb_service', 'get_site', conn, pk)
        return Response(payload)

    def create(self, request):
        payload = helpers.payload_fields(request.data, helpers.SITE_FIELDS)
        if not payload.get('site_name'):
            raise ValidationError('站点名称不能为空')
        with engine_connection() as conn:
            site = self.call_service('cmdb_service', 'create_site', conn, **payload)
        mirror_event(
            request, action='netops.cmdb.site.create', title='创建网络站点',
            summary=str(site.get('site_name') or ''),
            resource_type='site', resource_id=str(site.get('id') or ''),
        )
        return Response(site, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = helpers.payload_fields(request.data, helpers.SITE_UPDATE_FIELDS)
        with engine_connection() as conn:
            site = self.call_service('cmdb_service', 'update_site', conn, pk, **payload)
        mirror_event(
            request, action='netops.cmdb.site.update', title='更新网络站点',
            summary=str(site.get('site_name') or ''),
            resource_type='site', resource_id=pk,
        )
        return Response(site)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        replacement = str(request.query_params.get('replacement_site_id') or '')
        with engine_connection() as conn:
            result = self.call_service(
                'cmdb_service', 'delete_site', conn, pk,
                replacement_site_id=replacement,
            )
        mirror_event(
            request, action='netops.cmdb.site.delete', title='删除网络站点',
            resource_type='site', resource_id=pk,
        )
        return Response(result)


def _quality_page(view, conn, request, rack_id=''):
    """按过滤条件读取机架数据质量问题并补充对象名称。"""
    filters = _run(rack_quality_ops.normalize_filters, request.query_params)
    page, page_size = _paged(request, 20, 500)
    scope_id = rack_id or filters['rack_id'] or ''
    if scope_id:
        _load_rack(view, conn, scope_id)
    result = view.call_service(
        'rack_data_quality_service', 'list_issues', conn,
        rack_id=scope_id,
        status=filters['status'],
        issue_code=filters['issue_code'] or '',
        entity_type=filters['entity_type'] or '',
        severity=filters['severity'] or '',
        page=page,
        page_size=page_size,
    )
    summary = view.call_service(
        'rack_data_quality_service', 'summarize', conn, rack_id=scope_id,
    )
    rack_quality_ops.describe_issues(conn, result.get('items') or [])
    return {**result, 'summary': summary}


class RackViewSet(NetopsServiceViewSet):
    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'retrieve': 'netops.cmdb.view',
        'layout': 'netops.cmdb.view',
        'hall': 'netops.cmdb.view',
        'device_index': 'netops.cmdb.view',
        'stats': 'netops.cmdb.view',
        'quality_issues': 'netops.cmdb.view',
        'audit_quality': 'netops.cmdb.manage',
        'batch_create': 'netops.cmdb.manage',
        'create': 'netops.cmdb.manage',
        'update': 'netops.cmdb.manage',
        'partial_update': 'netops.cmdb.manage',
        'destroy': 'netops.cmdb.manage',
    }

    def list(self, request):
        page, page_size = _paged(request, 50)
        with engine_connection() as conn:
            payload = self.call_service(
                'rack_service', 'list_rack_summaries', conn,
                page=page, page_size=page_size,
                keyword=_query(request, 'q') or _query(request, 'keyword'),
                site_id=_query(request, 'site_id'),
                floor=_query(request, 'floor'),
                room=_query(request, 'room'),
                row=_query(request, 'row'),
                status=_query(request, 'status'),
                health=_query(request, 'health'),
            )
        return Response(payload)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            payload = self.call_service('rack_service', 'get_rack', conn, pk)
        return Response(payload)

    @action(detail=True, methods=['get'])
    def layout(self, request, pk=None):
        with engine_connection() as conn:
            payload = self.call_service('rack_service', 'get_rack_layout', conn, pk)
        return Response(payload)

    @action(detail=False, methods=['get'])
    def stats(self, request):
        with engine_connection() as conn:
            payload = self.call_service('rack_service', 'get_rack_stats', conn)
        return Response(payload)

    @action(detail=False, methods=['get'])
    def hall(self, request):
        with engine_connection() as conn:
            payload = _run(
                rack_ops_service.hall_layout, conn,
                rack_ids=_query(request, 'ids'),
                site_id=_query(request, 'site_id'),
                room=_query(request, 'room'),
                q=_query(request, 'q') or _query(request, 'keyword'),
            )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='device-index')
    def device_index(self, request):
        """批量机架设备索引：一次取回多机架的设备身份，供跨柜链路映射。"""
        with engine_connection() as conn:
            payload = _run(
                rack_ops_service.device_index, conn,
                rack_ids=_query(request, 'rack_ids') or _query(request, 'ids'),
            )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='quality-issues')
    def quality_issues(self, request, pk=None):
        with engine_connection() as conn:
            payload = _quality_page(self, conn, request, pk)
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='quality-issues/audit')
    def audit_quality(self, request, pk=None):
        with engine_connection() as conn:
            rack = _load_rack(self, conn, pk)
            payload = self.call_service(
                'rack_data_quality_service', 'audit_rack', conn, pk, commit=True,
            )
        mirror_event(
            request, action='netops.cmdb.rack_quality.audit',
            title='审计机架数据质量',
            summary=(
                f"{rack.get('name') or pk} · 发现 "
                f"{payload.get('issues_detected') or 0} 项"
            ),
            resource_type='rack', resource_id=pk,
            resource_name=str(rack.get('name') or ''),
            metadata={
                'checked_devices': payload.get('checked_devices') or 0,
                'issues_detected': payload.get('issues_detected') or 0,
            },
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='batch', url_name='batch')
    def batch_create(self, request):
        dry_run = helpers.as_bool(request.data.get('dry_run'))
        try:
            items = rack_ops_service.normalize_rack_batch_items(request.data or {})
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        try:
            with engine_connection() as conn:
                payload = rack_ops_service.create_rack_batch(
                    conn, items, dry_run=dry_run,
                )
        except rack_ops_service.RackBatchError as exc:
            detail = {'detail': str(exc), 'errors': exc.items}
            if exc.status_code == 409:
                raise NetopsConflict(detail) from exc
            raise ValidationError(detail) from exc
        mirror_event(
            request, action='netops.cmdb.rack.batch', title='批量创建机架',
            summary=f"创建 {len(payload.get('items') or [])} 个机架，dry_run={dry_run}",
            resource_type='rack',
            metadata={
                'dry_run': dry_run,
                'count': len(payload.get('items') or []),
            },
        )
        return Response(
            payload,
            status=status.HTTP_200_OK if dry_run else status.HTTP_201_CREATED,
        )

    def create(self, request):
        payload = helpers.payload_fields(request.data, helpers.RACK_FIELDS)
        if not payload.get('name'):
            raise ValidationError('机架名称不能为空')
        if not payload.get('site_id'):
            raise ValidationError('机架必须指定站点')
        with engine_connection() as conn:
            rack = self.call_service('rack_service', 'create_rack', conn, **payload)
        mirror_event(
            request, action='netops.cmdb.rack.create', title='创建机架',
            summary=str(rack.get('name') or ''),
            resource_type='rack', resource_id=str(rack.get('id') or ''),
        )
        return Response(rack, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = helpers.payload_fields(request.data, helpers.RACK_UPDATE_FIELDS)
        with engine_connection() as conn:
            rack = self.call_service('rack_service', 'update_rack', conn, pk, **payload)
        mirror_event(
            request, action='netops.cmdb.rack.update', title='更新机架',
            summary=str(rack.get('name') or ''),
            resource_type='rack', resource_id=pk,
        )
        return Response(rack)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            self.call_service('rack_service', 'delete_rack', conn, pk)
        mirror_event(
            request, action='netops.cmdb.rack.delete', title='删除机架',
            resource_type='rack', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class RackQualityViewSet(NetopsServiceViewSet):
    """机架数据质量：问题列表、全量/范围审计与问题处置。"""

    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'audit': 'netops.cmdb.manage',
        'resolve': 'netops.cmdb.manage',
    }

    def list(self, request):
        with engine_connection() as conn:
            payload = _quality_page(self, conn, request)
        return Response(payload)

    @action(detail=False, methods=['post'])
    def audit(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        rack_id = str(
            data.get('rack_id') or request.query_params.get('rack_id') or ''
        ).strip()[:128]
        rack = None
        with engine_connection() as conn:
            if rack_id:
                rack = _load_rack(self, conn, rack_id)
            payload = self.call_service(
                'rack_data_quality_service', 'audit_all', conn,
                rack_ids=(rack_id,) if rack_id else None,
                commit=True,
            )
        mirror_event(
            request, action='netops.cmdb.rack_quality.audit',
            title='执行机架数据质量审计',
            summary=(
                f"检查机架 {payload.get('racks_checked') or 0} 个，"
                f"发现 {payload.get('issues_detected') or 0} 项"
            ),
            resource_type='rack', resource_id=rack_id,
            resource_name=str((rack or {}).get('name') or ''),
            metadata={
                'racks_checked': payload.get('racks_checked') or 0,
                'rack_devices_checked': payload.get('rack_devices_checked') or 0,
                'physical_assets_checked': payload.get('physical_assets_checked') or 0,
                'issues_detected': payload.get('issues_detected') or 0,
            },
        )
        return Response(payload)

    @action(
        detail=False, methods=['put'],
        url_path=r'issues/(?P<issue_id>[^/.]+)/resolve',
    )
    def resolve(self, request, issue_id=None):
        data = request.data if isinstance(request.data, dict) else {}
        note = _run(rack_quality_ops.normalize_note, data.get('resolution_note'))
        user = self.netops_user()
        with engine_connection() as conn:
            try:
                self.call_service(
                    'rack_data_quality_service', 'get_issue', conn, issue_id,
                )
            except ValidationError as exc:
                raise NotFound('机架数据质量问题不存在') from exc
            issue = self.call_service(
                'rack_data_quality_service', 'resolve_issue', conn, issue_id,
                resolved_by=str(user.get('username') or ''),
                resolution_note=note,
                commit=True,
            )
        mirror_event(
            request, action='netops.cmdb.rack_quality.resolve',
            title='处置机架数据质量问题',
            summary=f"{issue.get('issue_code') or ''} · {issue.get('entity_id') or ''}",
            resource_type='rack_quality_issue', resource_id=str(issue_id),
            resource_name=str(issue.get('issue_code') or ''),
            metadata={
                'entity_type': issue.get('entity_type') or '',
                'entity_id': issue.get('entity_id') or '',
                'resolution_note': note,
            },
        )
        return Response(issue)


class CmdbResourceViewSet(NetopsServiceViewSet):
    """CMDB 统一资源检索、租户目录、字段权威质量与权威字段回填。"""

    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'tenants': 'netops.cmdb.view',
        'field_authority': 'netops.cmdb.view',
        'backfill_authority': 'netops.cmdb.manage',
    }

    def list(self, request):
        filters = _run(cmdb_resource_ops.normalize_search_filters, request.query_params)
        with engine_connection() as conn:
            payload = self.call_service(
                'cmdb_service', 'list_resource_search', conn, **filters,
            )
            result = cmdb_resource_ops.project_resources(conn, payload)
        return Response(result)

    @action(detail=False, methods=['get'], url_path='tenants')
    def tenants(self, request):
        with engine_connection() as conn:
            rows = self.call_service('cmdb_service', 'list_tenants', conn)
        items = cmdb_resource_ops.project_tenants(rows)
        return Response({'items': items, 'total': len(items)})

    @action(
        detail=False, methods=['get'],
        url_path='field-authority', url_name='field-authority',
    )
    def field_authority(self, request):
        with engine_connection() as conn:
            payload = self.call_service(
                'cmdb_service', 'get_field_authority_quality', conn,
            )
        return Response(cmdb_resource_ops.project_field_authority(payload))

    @action(
        detail=False, methods=['post'],
        url_path='backfill-authority', url_name='backfill-authority',
    )
    def backfill_authority(self, request):
        try:
            with engine_connection() as conn:
                payload = self.call_service(
                    'cmdb_service', 'backfill_field_authority', conn,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.cmdb.backfill_authority',
                title='CMDB 字段权威回填',
                error='字段权威回填失败，请检查台账关联数据。',
                resource_type='cmdb_data_quality',
                resource_id='field-authority',
            )
            raise
        result = cmdb_resource_ops.project_backfill_result(payload)
        mirror_event(
            request,
            action='netops.cmdb.backfill_authority',
            title='CMDB 字段权威回填',
            summary=f"变更 {result['changed']} 条权威引用",
            resource_type='cmdb_data_quality',
            resource_id='field-authority',
            metadata={
                item['key']: item['count'] for item in result['updated']
            },
        )
        return Response(result)


class VrfViewSet(NetopsServiceViewSet):
    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'retrieve': 'netops.cmdb.view',
        'create': 'netops.cmdb.manage',
        'update': 'netops.cmdb.manage',
        'partial_update': 'netops.cmdb.manage',
        'destroy': 'netops.cmdb.manage',
    }

    def list(self, request):
        page, page_size = _paged(request)
        with engine_connection() as conn:
            payload = self.call_service(
                'cmdb_service', 'list_vrfs', conn,
                tenant_id=_query(request, 'tenant_id'),
                q=_query(request, 'q') or _query(request, 'search'),
                page=page, page_size=page_size,
            )
        return Response(payload)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            payload = self.call_service('cmdb_service', 'get_vrf', conn, pk)
        return Response(payload)

    def create(self, request):
        payload = helpers.payload_fields(request.data, helpers.VRF_FIELDS)
        if not payload.get('vrf_name'):
            raise ValidationError('VRF 名称不能为空')
        with engine_connection() as conn:
            vrf = self.call_service('cmdb_service', 'create_vrf', conn, **payload)
        mirror_event(
            request, action='netops.cmdb.vrf.create', title='创建 VRF',
            summary=str(vrf.get('vrf_name') or ''),
            resource_type='vrf', resource_id=str(vrf.get('id') or ''),
        )
        return Response(vrf, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = helpers.payload_fields(request.data, helpers.VRF_FIELDS)
        with engine_connection() as conn:
            vrf = self.call_service('cmdb_service', 'update_vrf', conn, pk, **payload)
        mirror_event(
            request, action='netops.cmdb.vrf.update', title='更新 VRF',
            summary=str(vrf.get('vrf_name') or ''),
            resource_type='vrf', resource_id=pk,
        )
        return Response(vrf)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            self.call_service('cmdb_service', 'delete_vrf', conn, pk)
        mirror_event(
            request, action='netops.cmdb.vrf.delete', title='删除 VRF',
            resource_type='vrf', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class VlanViewSet(NetopsServiceViewSet):
    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'retrieve': 'netops.cmdb.view',
        'create': 'netops.cmdb.manage',
        'update': 'netops.cmdb.manage',
        'partial_update': 'netops.cmdb.manage',
        'destroy': 'netops.cmdb.manage',
        'evidence': 'netops.cmdb.view',
        'details': 'netops.cmdb.view',
        'export': 'netops.cmdb.view',
        'reconcile': 'netops.cmdb.manage',
    }

    def list(self, request):
        page, page_size = _paged(request)
        with engine_connection() as conn:
            payload = self.call_service(
                'cmdb_service', 'list_vlans', conn,
                site_id=_query(request, 'site_id'),
                tenant_id=_query(request, 'tenant_id'),
                q=_query(request, 'q') or _query(request, 'search'),
                status=_query(request, 'status', 'all'),
                page=page, page_size=page_size,
            )
        return Response(payload)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            payload = self.call_service('cmdb_service', 'get_vlan', conn, pk)
        return Response(payload)

    def create(self, request):
        payload = helpers.payload_fields(request.data, helpers.VLAN_FIELDS)
        try:
            payload['vlan_id'] = int(payload.get('vlan_id'))
        except (TypeError, ValueError):
            raise ValidationError('VLAN ID 必须是 1-4094 的整数')
        if not payload.get('name'):
            raise ValidationError('VLAN 名称不能为空')
        with engine_connection() as conn:
            vlan = self.call_service('cmdb_service', 'create_vlan', conn, **payload)
        mirror_event(
            request, action='netops.cmdb.vlan.create', title='创建 VLAN',
            summary=f"VLAN {vlan.get('vlan_id')} · {vlan.get('name') or ''}",
            resource_type='vlan', resource_id=str(vlan.get('id') or ''),
        )
        return Response(vlan, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = helpers.payload_fields(request.data, helpers.VLAN_FIELDS)
        if 'vlan_id' in payload:
            try:
                payload['vlan_id'] = int(payload['vlan_id'])
            except (TypeError, ValueError):
                raise ValidationError('VLAN ID 必须是 1-4094 的整数')
        with engine_connection() as conn:
            vlan = self.call_service('cmdb_service', 'update_vlan', conn, pk, **payload)
        mirror_event(
            request, action='netops.cmdb.vlan.update', title='更新 VLAN',
            summary=f"VLAN {vlan.get('vlan_id')} · {vlan.get('name') or ''}",
            resource_type='vlan', resource_id=pk,
        )
        return Response(vlan)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            self.call_service('cmdb_service', 'delete_vlan', conn, pk)
        mirror_event(
            request, action='netops.cmdb.vlan.delete', title='删除 VLAN',
            resource_type='vlan', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['get'])
    def evidence(self, request, pk=None):
        page, page_size = _paged(request)
        with engine_connection() as conn:
            payload = _run(
                vlan_discovery_ops.vlan_evidence, conn, self.netops_user(), pk,
                page=page, page_size=page_size,
            )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def reconcile(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        with engine_connection() as conn:
            payload = _run(
                vlan_discovery_ops.reconcile, conn, self.netops_user(),
                site_id=data.get('site_id') or '',
            )
            conn.commit()
        mirror_event(
            request,
            action='netops.cmdb.vlan.reconcile',
            title='重算 VLAN 目录',
            summary=(
                f"观测 {payload.get('observed') or 0} · "
                f"新建 {payload.get('created') or 0} · "
                f"更新 {payload.get('updated') or 0} · "
                f"删除 {payload.get('deleted') or 0}"
            ),
            resource_type='vlan',
            resource_id=payload.get('site_id') or 'all',
            metadata={
                'site_id': payload.get('site_id') or '',
                'observed': payload.get('observed'),
                'created': payload.get('created'),
                'updated': payload.get('updated'),
                'deleted': payload.get('deleted'),
                'linked_prefixes': payload.get('linked_prefixes'),
            },
        )
        return Response(payload)

    @action(detail=True, methods=['get'])
    def details(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(
                vlan_detail_ops.load_details, conn, self.netops_user(), pk,
                site_id=_query(request, 'site_id'),
                device_id=_query(request, 'device_id'),
            )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def export(self, request):
        with engine_connection() as conn:
            rows, generated_at = _run(
                vlan_detail_ops.export_rows, conn, self.netops_user(),
                site_id=_query(request, 'site_id'),
            )
        content = '\ufeff' + vlan_detail_ops.render_csv(rows)
        response = HttpResponse(
            content.encode('utf-8'), content_type='text/csv; charset=utf-8',
        )
        response['Content-Disposition'] = 'attachment; filename="vlan_inventory.csv"'
        response['X-Total-Count'] = str(len(rows))
        response['X-Generated-At'] = generated_at
        return response


class VlanBusinessBindingViewSet(NetopsServiceViewSet):
    """VLAN 业务归属：同一站点/VRF 下的 VLAN 与业务系统绑定。"""

    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'create': 'netops.cmdb.manage',
        'update': 'netops.cmdb.manage',
        'partial_update': 'netops.cmdb.manage',
        'destroy': 'netops.cmdb.manage',
    }

    def _binding_or_404(self, conn, pk):
        try:
            return self.call_service(
                'cmdb_service', 'get_vlan_business_binding', conn, pk,
            )
        except ValidationError as exc:
            raise NotFound('VLAN 业务归属绑定不存在') from exc

    def list(self, request):
        filters = _run(vlan_binding_ops.normalize_filters, request.query_params)
        page, page_size = _paged(request, 20, 100)
        with engine_connection() as conn:
            payload = self.call_service(
                'cmdb_service', 'list_vlan_business_bindings', conn,
                page=page, page_size=page_size, **filters,
            )
        return Response(payload)

    def create(self, request):
        payload = _run(vlan_binding_ops.normalize_create, request.data)
        with engine_connection() as conn:
            binding = self.call_service(
                'cmdb_service', 'create_vlan_business_binding', conn, **payload,
            )
        mirror_event(
            request, action='netops.cmdb.vlan_binding.create',
            title='创建 VLAN 业务归属',
            summary=f"VLAN {binding.get('vlan_id')} · {binding.get('business_system') or ''}",
            resource_type='vlan_business_binding',
            resource_id=str(binding.get('id') or ''),
            resource_name=str(binding.get('business_system') or ''),
            metadata={
                'site_id': binding.get('site_id') or '',
                'vrf_id': binding.get('vrf_id') or '',
                'business_level': binding.get('business_level') or '',
                'status': binding.get('status') or '',
            },
        )
        return Response(binding, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = _run(vlan_binding_ops.normalize_update, request.data)
        with engine_connection() as conn:
            self._binding_or_404(conn, pk)
            binding = self.call_service(
                'cmdb_service', 'update_vlan_business_binding', conn, pk, **payload,
            )
        mirror_event(
            request, action='netops.cmdb.vlan_binding.update',
            title='更新 VLAN 业务归属',
            summary=f"VLAN {binding.get('vlan_id')} · {binding.get('business_system') or ''}",
            resource_type='vlan_business_binding', resource_id=pk,
            resource_name=str(binding.get('business_system') or ''),
            metadata={
                'site_id': binding.get('site_id') or '',
                'vrf_id': binding.get('vrf_id') or '',
                'business_level': binding.get('business_level') or '',
                'status': binding.get('status') or '',
            },
        )
        return Response(binding)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            binding = self._binding_or_404(conn, pk)
            self.call_service(
                'cmdb_service', 'delete_vlan_business_binding', conn, pk,
            )
        mirror_event(
            request, action='netops.cmdb.vlan_binding.delete',
            title='删除 VLAN 业务归属',
            summary=str(binding.get('business_system') or ''),
            resource_type='vlan_business_binding', resource_id=pk,
            resource_name=str(binding.get('business_system') or ''),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class DeviceTypeViewSet(NetopsServiceViewSet):
    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'retrieve': 'netops.cmdb.view',
        'create': 'netops.cmdb.manage',
        'update': 'netops.cmdb.manage',
        'partial_update': 'netops.cmdb.manage',
        'destroy': 'netops.cmdb.manage',
    }

    def list(self, request):
        page, page_size = _paged(request, 50)
        with engine_connection() as conn:
            rows = self.call_service('rack_service', 'list_device_types', conn)
        keyword = (_query(request, 'q') or _query(request, 'keyword')).lower()
        if keyword:
            rows = [
                row for row in rows
                if keyword in str(row.get('model') or '').lower()
                or keyword in str(row.get('vendor') or '').lower()
                or keyword in str(row.get('device_role') or '').lower()
            ]
        start = (page - 1) * page_size
        return Response({
            'items': rows[start:start + page_size],
            'total': len(rows),
            'page': page,
            'page_size': page_size,
        })

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            payload = self.call_service('rack_service', 'get_device_type', conn, pk)
        return Response(payload)

    def create(self, request):
        payload = helpers.payload_fields(request.data, helpers.DEVICE_TYPE_FIELDS)
        if not payload.get('model'):
            raise ValidationError('设备型号不能为空')
        with engine_connection() as conn:
            item = self.call_service('rack_service', 'create_device_type', conn, **payload)
        mirror_event(
            request, action='netops.cmdb.device_type.create', title='创建设备类型',
            summary=f"{item.get('vendor') or ''} {item.get('model') or ''}".strip(),
            resource_type='device_type', resource_id=str(item.get('id') or ''),
        )
        return Response(item, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = helpers.payload_fields(request.data, helpers.DEVICE_TYPE_FIELDS)
        with engine_connection() as conn:
            item = self.call_service('rack_service', 'update_device_type', conn, pk, **payload)
        mirror_event(
            request, action='netops.cmdb.device_type.update', title='更新设备类型',
            summary=f"{item.get('vendor') or ''} {item.get('model') or ''}".strip(),
            resource_type='device_type', resource_id=pk,
        )
        return Response(item)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            self.call_service('rack_service', 'delete_device_type', conn, pk)
        mirror_event(
            request, action='netops.cmdb.device_type.delete', title='删除设备类型',
            resource_type='device_type', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class RackTypeViewSet(NetopsServiceViewSet):
    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'retrieve': 'netops.cmdb.view',
        'create': 'netops.cmdb.manage',
        'update': 'netops.cmdb.manage',
        'partial_update': 'netops.cmdb.manage',
        'destroy': 'netops.cmdb.manage',
    }

    def list(self, request):
        page, page_size = _paged(request, 50)
        filters = _run(rack_type_ops.normalize_filters, request.query_params)
        with engine_connection() as conn:
            rows = self.call_service('rack_service', 'list_rack_types', conn)
        keyword = filters['q'].lower()
        if keyword:
            rows = [
                row for row in rows
                if keyword in str(row.get('name') or '').lower()
                or keyword in str(row.get('vendor') or '').lower()
                or keyword in str(row.get('model') or '').lower()
            ]
        start = (page - 1) * page_size
        return Response({
            'items': rows[start:start + page_size],
            'total': len(rows),
            'page': page,
            'page_size': page_size,
        })

    def _rack_type_or_404(self, conn, pk):
        try:
            return self.call_service('rack_service', 'get_rack_type', conn, pk)
        except ValidationError as exc:
            raise NotFound('机架类型不存在') from exc

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            payload = self._rack_type_or_404(conn, pk)
        return Response(payload)

    def create(self, request):
        payload = _run(rack_type_ops.normalize_create, request.data)
        with engine_connection() as conn:
            item = self.call_service(
                'rack_service', 'create_rack_type', conn, **payload,
            )
        mirror_event(
            request, action='netops.cmdb.rack_type.create', title='创建机架类型',
            summary=str(item.get('name') or ''),
            resource_type='rack_type', resource_id=str(item.get('id') or ''),
            metadata={'mount_policy': item.get('mount_policy') or ''},
        )
        return Response(item, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = _run(rack_type_ops.normalize_update, request.data)
        with engine_connection() as conn:
            self._rack_type_or_404(conn, pk)
            item = self.call_service(
                'rack_service', 'update_rack_type', conn, pk, **payload,
            )
        mirror_event(
            request, action='netops.cmdb.rack_type.update', title='更新机架类型',
            summary=str(item.get('name') or ''),
            resource_type='rack_type', resource_id=pk,
        )
        return Response(item)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            self._rack_type_or_404(conn, pk)
            try:
                self.call_service('rack_service', 'delete_rack_type', conn, pk)
            except ValidationError as exc:
                detail = str(getattr(exc, 'detail', exc))
                if 'Cannot delete rack type' in detail:
                    raise ValidationError('机架类型已被机架引用，无法删除') from exc
                raise
        mirror_event(
            request, action='netops.cmdb.rack_type.delete', title='删除机架类型',
            resource_type='rack_type', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class RackDeviceViewSet(NetopsServiceViewSet):
    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'retrieve': 'netops.cmdb.view',
        'ports': 'netops.cmdb.view',
        'validate': 'netops.cmdb.view',
        'validate_u': 'netops.cmdb.view',
        'create': 'netops.cmdb.manage',
        'update': 'netops.cmdb.manage',
        'partial_update': 'netops.cmdb.manage',
        'destroy': 'netops.cmdb.manage',
        'batch': 'netops.cmdb.manage',
    }

    def list(self, request):
        rack_id = _query(request, 'rack_id')
        if not rack_id:
            raise ValidationError('必须指定 rack_id')
        with engine_connection() as conn:
            rows = self.call_service('rack_service', 'list_rack_devices', conn, rack_id)
        return Response({'items': rows, 'total': len(rows)})

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            payload = self.call_service('rack_service', 'get_rack_device', conn, pk)
        return Response(payload)

    @action(detail=True, methods=['get'])
    def ports(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(rack_ops_service.port_profile, conn, pk)
        return Response(payload)

    @action(detail=False, methods=['post'])
    def validate(self, request):
        allowed = (
            'start_u', 'position', 'mount_kind', 'height_u', 'asset_id',
            'exclude_device_id', 'location_note', 'placement_status',
            'placement_source', 'dimension_status', 'model_key',
            'require_asset_record',
        )
        payload = {key: request.data[key] for key in allowed if key in request.data}
        payload['rack_id'] = str(request.data.get('rack_id') or '').strip()
        payload['device_type_id'] = str(request.data.get('device_type_id') or '').strip()
        if not payload['rack_id']:
            raise ValidationError('必须指定机架')
        if not payload['device_type_id']:
            raise ValidationError('必须选择设备类型')
        with engine_connection() as conn:
            result = self.call_service(
                'rack_placement_service', 'validate', conn, **payload,
            )
        return Response(result)

    @action(detail=False, methods=['get'], url_path='validate-u')
    def validate_u(self, request):
        """按机架与 U 位范围做只读占用预检，不要求设备类型。"""
        with engine_connection() as conn:
            payload = _run(
                rack_ops_service.validate_u, conn,
                rack_ref=_query(request, 'rack') or _query(request, 'rack_id'),
                start_u=_query(request, 'start_u'),
                u_height=_query(request, 'u_height'),
                position=_query(request, 'position') or 'front',
                mount_kind=_query(request, 'mount_kind') or 'u_mount',
                exclude_asset_id=_query(request, 'exclude_asset_id'),
            )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def batch(self, request):
        dry_run = helpers.as_bool(request.data.get('dry_run'))
        items = rack_ops_service.normalize_batch_items(request.data or {})
        try:
            with engine_connection() as conn:
                payload = rack_ops_service.apply_batch(conn, items, dry_run=dry_run)
        except rack_ops_service.RackBatchError as exc:
            raise NetopsConflict({
                'detail': str(exc),
                'errors': exc.items,
            }) from exc
        mirror_event(
            request,
            action='netops.cmdb.rack_device.batch',
            title='批量调整机架设备',
            summary=f'处理 {len(payload.get("items") or [])} 条，dry_run={dry_run}',
            resource_type='rack_device',
            metadata={'dry_run': dry_run, 'count': len(payload.get('items') or [])},
        )
        return Response(payload)

    def create(self, request):
        payload = helpers.payload_fields(request.data, helpers.RACK_DEVICE_CREATE_FIELDS)
        for field, message in (
            ('name', '设备名称不能为空'),
            ('rack_id', '必须指定机架'),
            ('device_type_id', '必须选择设备类型'),
        ):
            if not payload.get(field):
                raise ValidationError(message)
        with engine_connection() as conn:
            item = self.call_service('rack_service', 'create_rack_device', conn, **payload)
        mirror_event(
            request, action='netops.cmdb.rack_device.create', title='机架上架设备',
            summary=str(item.get('name') or ''),
            resource_type='rack_device', resource_id=str(item.get('id') or ''),
        )
        return Response(item, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = helpers.payload_fields(request.data, helpers.RACK_DEVICE_UPDATE_FIELDS)
        with engine_connection() as conn:
            item = self.call_service('rack_service', 'update_rack_device', conn, pk, **payload)
        mirror_event(
            request, action='netops.cmdb.rack_device.update', title='调整机架设备',
            summary=str(item.get('name') or ''),
            resource_type='rack_device', resource_id=pk,
        )
        return Response(item)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            self.call_service('rack_service', 'delete_rack_device', conn, pk)
        mirror_event(
            request, action='netops.cmdb.rack_device.delete', title='机架下架设备',
            resource_type='rack_device', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class OdfViewSet(NetopsServiceViewSet):
    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'retrieve': 'netops.cmdb.view',
        'stats': 'netops.cmdb.view',
        'trace': 'netops.cmdb.view',
        'bindable_devices': 'netops.cmdb.view',
        'device_interfaces': 'netops.cmdb.view',
        'create': 'netops.cmdb.manage',
        'update': 'netops.cmdb.manage',
        'partial_update': 'netops.cmdb.manage',
        'destroy': 'netops.cmdb.manage',
        'ports': 'netops.cmdb.manage',
        'trays': 'netops.cmdb.manage',
    }

    def list(self, request):
        page, page_size = _paged(request, 50)
        with engine_connection() as conn:
            rows = self.call_service(
                'odf_service', 'list_odf_frames', conn,
                site_id=_query(request, 'site_id'),
                keyword=_query(request, 'q') or _query(request, 'keyword'),
            )
        start = (page - 1) * page_size
        return Response({
            'items': rows[start:start + page_size],
            'total': len(rows),
            'page': page,
            'page_size': page_size,
        })

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            payload = self.call_service('odf_service', 'get_odf_frame_detail', conn, pk)
        return Response(payload)

    @action(detail=False, methods=['get'])
    def stats(self, request):
        with engine_connection() as conn:
            payload = self.call_service('odf_service', 'get_odf_stats', conn)
        return Response(payload)

    @action(detail=False, methods=['get'])
    def trace(self, request):
        keyword = str(request.query_params.get('q') or '').strip()
        if not keyword:
            raise ValidationError('请输入端子、设备、接口、光缆或电路查询条件')
        try:
            limit = int(request.query_params.get('limit') or 100)
        except (TypeError, ValueError):
            limit = 100
        with engine_connection() as conn:
            items = self.call_service(
                'odf_service', 'trace_odf_links', conn,
                query=keyword, limit=limit,
            )
        return Response({'items': items, 'total': len(items)})

    @action(detail=False, methods=['get'], url_path='bindable-devices')
    def bindable_devices(self, request):
        with engine_connection() as conn:
            items = self.call_service(
                'odf_service', 'lookup_bindable_devices', conn,
                keyword=str(request.query_params.get('q') or '').strip(),
                limit=80,
            )
        return Response({'items': items, 'total': len(items)})

    @action(detail=False, methods=['get'], url_path='device-interfaces')
    def device_interfaces(self, request):
        device_id = str(request.query_params.get('device_id') or '').strip()
        if not device_id:
            raise ValidationError('必须指定 device_id')
        with engine_connection() as conn:
            items = self.call_service(
                'odf_service', 'lookup_device_interfaces', conn, device_id,
            )
        return Response({'items': items, 'total': len(items)})

    @action(
        detail=True, methods=['put', 'patch'],
        url_path=r'trays/(?P<tray_id>[^/]+)',
    )
    def trays(self, request, pk=None, tray_id=None):
        payload = helpers.payload_fields(request.data, helpers.ODF_TRAY_FIELDS)
        with engine_connection() as conn:
            item = _run(odf_ops.update_tray, conn, pk, tray_id, payload)
        mirror_event(
            request,
            action='netops.cmdb.odf.tray.update',
            title='更新 ODF 熔配盘',
            summary=f"{pk} 托盘 {item.get('tray_code') or tray_id}",
            resource_type='odf_tray',
            resource_id=str(item.get('id') or tray_id),
            resource_name=str(item.get('label') or item.get('tray_code') or ''),
            metadata={
                'fiber_mode': item.get('fiber_mode'),
                'status': item.get('status'),
            },
        )
        return Response(item)

    @action(detail=True, methods=['post'])
    def ports(self, request, pk=None):
        payload = helpers.payload_fields(request.data, helpers.ODF_PORT_FIELDS)
        for field, message in (('tray_no', '必须指定托盘'), ('port_no', '必须指定端口')):
            if payload.get(field) in (None, ''):
                raise ValidationError(message)
        try:
            payload['tray_no'] = int(payload['tray_no'])
            payload['port_no'] = int(payload['port_no'])
        except (TypeError, ValueError):
            raise ValidationError('托盘与端口必须是整数')
        payload['updated_by'] = request.user.username
        with engine_connection() as conn:
            saved = self.call_service(
                'odf_service', 'upsert_odf_port', conn, frame_id=pk, **payload,
            )
        mirror_event(
            request,
            action='netops.cmdb.odf.port.upsert',
            title='登记 ODF 端子',
            summary=f'{pk} 托盘 {payload["tray_no"]} 端口 {payload["port_no"]}',
            resource_type='odf_port',
            resource_id=str((saved[0] or {}).get('id') or '') if saved else '',
            metadata={'status': payload.get('status') or 'occupied'},
        )
        return Response({'items': saved, 'total': len(saved)})

    def create(self, request):
        payload = helpers.payload_fields(request.data, helpers.ODF_FRAME_FIELDS)
        if not payload.get('name'):
            raise ValidationError('ODF 名称不能为空')
        with engine_connection() as conn:
            item = self.call_service('odf_service', 'create_odf_frame', conn, **payload)
        mirror_event(
            request, action='netops.cmdb.odf.create', title='创建 ODF 配线架',
            summary=str(item.get('name') or ''),
            resource_type='odf_frame', resource_id=str(item.get('id') or ''),
        )
        return Response(item, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = helpers.payload_fields(request.data, helpers.ODF_FRAME_UPDATE_FIELDS)
        with engine_connection() as conn:
            item = self.call_service('odf_service', 'update_odf_frame', conn, pk, **payload)
        mirror_event(
            request, action='netops.cmdb.odf.update', title='更新 ODF 配线架',
            summary=str(item.get('name') or ''),
            resource_type='odf_frame', resource_id=pk,
        )
        return Response(item)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        force = helpers.as_bool(request.query_params.get('force'))
        with engine_connection() as conn:
            self.call_service('odf_service', 'delete_odf_frame', conn, pk, force=force)
        mirror_event(
            request, action='netops.cmdb.odf.delete', title='删除 ODF 配线架',
            resource_type='odf_frame', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AddressSpaceViewSet(NetopsServiceViewSet):
    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
    }

    def list(self, request):
        page, page_size = _paged(request, 50)
        rows = self.call_service(
            'ipam_address_space_service', 'list_address_spaces',
            security_tenant_id=_query(request, 'tenant_id') or None,
            include_inactive=helpers.as_bool(request.query_params.get('include_inactive')),
        )
        keyword = _query(request, 'q').lower()
        if keyword:
            rows = [
                row for row in rows
                if keyword in str(row.get('name') or '').lower()
                or keyword in str(row.get('vrf_name') or '').lower()
            ]
        start = (page - 1) * page_size
        return Response({
            'items': rows[start:start + page_size],
            'total': len(rows),
            'page': page,
            'page_size': page_size,
        })

    def create(self, request):
        name = str(request.data.get('name') or '').strip()
        kind = str(request.data.get('kind') or '').strip().lower()
        if not name:
            raise ValidationError('地址空间名称不能为空')
        if kind not in {'global', 'vrf'}:
            raise ValidationError('kind 必须为 global 或 vrf')
        space = self.call_service(
            'ipam_address_space_service', 'create_address_space',
            name=name,
            kind=kind,
            vrf_id=str(request.data.get('vrf_id') or '').strip() or None,
            security_tenant_id=str(
                request.data.get('tenant_id') or helpers.DEFAULT_TENANT
            ).strip(),
        )
        mirror_event(
            request, action='netops.ipam.space.create', title='创建 IPAM 地址空间',
            summary=name, resource_type='address_space',
            resource_id=str(space.get('id') or ''),
        )
        return Response(space, status=status.HTTP_201_CREATED)


class FhrpGroupViewSet(NetopsServiceViewSet):
    """HSRP/VRRP/Anycast 冗余组、成员与虚拟 IP 关联。"""

    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'retrieve': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
        'update': 'netops.ipam.manage',
        'partial_update': 'netops.ipam.manage',
        'destroy': 'netops.ipam.manage',
        'add_member': 'netops.ipam.manage',
        'remove_member': 'netops.ipam.manage',
        'attach_vip': 'netops.ipam.manage',
        'detach_vip': 'netops.ipam.manage',
        'vip_candidates': 'netops.ipam.view',
        'current': 'netops.ipam.view',
    }

    def _revision_from(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        raw = _query(request, 'expected_revision') or data.get('expected_revision')
        return raw

    def list(self, request):
        page, page_size = _paged(request, 20, 100)
        payload = _run(
            fhrp_ops.list_groups,
            security_tenant_id=_query(request, 'tenant_id') or None,
            address_space_id=_query(request, 'address_space_id') or None,
            q=_query(request, 'q') or _query(request, 'search'),
            page=page,
            page_size=page_size,
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        return Response(_run(fhrp_ops.get_group, pk))

    def create(self, request):
        payload = _run(
            fhrp_ops.create_group,
            request.data if isinstance(request.data, dict) else {},
            request.user.get_username(),
            self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.ipam.fhrp.create',
            title=f"创建冗余组 {payload.get('display_name') or payload.get('group_id') or ''}",
            summary=f"{str(payload.get('protocol') or '').upper()} {payload.get('group_id') or ''}",
            resource_type='ipam_fhrp_group',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('display_name') or payload.get('group_id') or ''),
            metadata={
                'address_space_id': payload.get('address_space_id'),
                'group_type': payload.get('group_type'),
                'protocol': payload.get('protocol'),
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = _run(
            fhrp_ops.update_group,
            pk,
            request.data if isinstance(request.data, dict) else {},
            request.user.get_username(),
            self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.ipam.fhrp.update',
            title=f"更新冗余组 {payload.get('display_name') or payload.get('group_id') or ''}",
            resource_type='ipam_fhrp_group',
            resource_id=str(payload.get('id') or pk),
            metadata={'revision': payload.get('revision')},
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        payload = _run(
            fhrp_ops.delete_group,
            pk,
            self._revision_from(request),
            request.user.get_username(),
            self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.ipam.fhrp.delete',
            title=f'删除冗余组 {pk}',
            resource_type='ipam_fhrp_group',
            resource_id=pk,
            metadata={'revision': payload.get('revision')},
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='members')
    def add_member(self, request, pk=None):
        payload = _run(
            fhrp_ops.add_member,
            pk,
            request.data if isinstance(request.data, dict) else {},
            request.user.get_username(),
            self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.ipam.fhrp.member.add',
            title=f'添加冗余组成员 {pk}',
            resource_type='ipam_fhrp_group',
            resource_id=pk,
            metadata={
                'member_id': payload.get('id'),
                'device_id': payload.get('device_id'),
                'interface_name': payload.get('interface_name'),
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(
        detail=True, methods=['delete'],
        url_path=r'members/(?P<member_id>[^/.]+)',
    )
    def remove_member(self, request, pk=None, member_id=None):
        payload = _run(
            fhrp_ops.remove_member,
            pk,
            member_id,
            self._revision_from(request),
            request.user.get_username(),
            self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.ipam.fhrp.member.remove',
            title=f'移除冗余组成员 {pk}',
            resource_type='ipam_fhrp_group',
            resource_id=pk,
            metadata={'member_id': member_id},
        )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='vip-candidates')
    def vip_candidates(self, request, pk=None):
        payload = _run(
            fhrp_ops.vip_candidates, pk, _query(request, 'q'),
        )
        return Response(payload)

    @action(detail=True, methods=['get'])
    def current(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(fhrp_current_ops.current_group, conn, pk)
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='vips')
    def attach_vip(self, request, pk=None):
        payload = _run(
            fhrp_ops.attach_vip,
            pk,
            request.data if isinstance(request.data, dict) else {},
            request.user.get_username(),
            self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.ipam.fhrp.vip.attach',
            title=f'挂接虚拟 IP {payload.get("vip_id") or ""}',
            resource_type='ipam_fhrp_group',
            resource_id=pk,
            metadata={'vip_id': payload.get('vip_id')},
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(
        detail=True, methods=['delete'],
        url_path=r'vips/(?P<vip_id>[^/.]+)',
    )
    def detach_vip(self, request, pk=None, vip_id=None):
        payload = _run(
            fhrp_ops.detach_vip,
            pk,
            vip_id,
            self._revision_from(request),
            request.user.get_username(),
            self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.ipam.fhrp.vip.detach',
            title=f'解绑虚拟 IP {vip_id}',
            resource_type='ipam_fhrp_group',
            resource_id=pk,
            metadata={'vip_id': vip_id},
        )
        return Response(payload)


class VipViewSet(NetopsServiceViewSet):
    """虚拟 IP：列表、创建、更新与删除，删除受冗余组引用保护。"""

    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
        'update': 'netops.ipam.manage',
        'partial_update': 'netops.ipam.manage',
        'destroy': 'netops.ipam.manage',
    }

    def list(self, request):
        page, page_size = _paged(request, 20, vip_ops.MAX_PAGE_SIZE)
        payload = _run(
            vip_ops.list_vips,
            q=_query(request, 'q') or _query(request, 'search'),
            vip_type=_query(request, 'vip_type'),
            status=_query(request, 'status'),
            prefix_id=_query(request, 'prefix_id'),
            page=page,
            page_size=page_size,
        )
        return Response(payload)

    def create(self, request):
        payload = _run(
            vip_ops.create_vip,
            request.data if isinstance(request.data, dict) else {},
            request.user.get_username(),
            self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.ipam.vip.create',
            title=f"创建虚拟 IP {payload.get('address') or ''}",
            summary=str(payload.get('address') or ''),
            resource_type='ipam_vip',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('address') or ''),
            metadata={
                'prefix_id': payload.get('prefix_id'),
                'vip_type': payload.get('vip_type'),
                'status': payload.get('status'),
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = _run(
            vip_ops.update_vip,
            pk,
            request.data if isinstance(request.data, dict) else {},
            request.user.get_username(),
            self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.ipam.vip.update',
            title=f'更新虚拟 IP {pk}',
            resource_type='ipam_vip',
            resource_id=pk,
            metadata={'revision': request.data.get('expected_revision')},
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        revision = _query(request, 'expected_revision')
        if not revision:
            data = request.data if isinstance(request.data, dict) else {}
            revision = data.get('expected_revision')
        payload = _run(
            vip_ops.delete_vip,
            pk,
            revision,
            request.user.get_username(),
            self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.ipam.vip.delete',
            title=f'删除虚拟 IP {pk}',
            resource_type='ipam_vip',
            resource_id=pk,
            metadata={'revision': revision},
        )
        return Response(payload)


class PoolViewSet(NetopsServiceViewSet):
    """IPAM 地址池：按调用者可见前缀收敛的读写接口与地址冲突检测。"""

    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
        'update': 'netops.ipam.manage',
        'partial_update': 'netops.ipam.manage',
        'destroy': 'netops.ipam.manage',
        'conflicts': 'netops.ipam.view',
    }

    def _data(self, request):
        return request.data if isinstance(request.data, dict) else {}

    def _revision_from(self, request):
        raw = _query(request, 'expected_revision')
        if raw:
            return raw
        return self._data(request).get('expected_revision')

    def list(self, request):
        page, page_size = _paged(request, 20, ipam_pool_lease_ops.MAX_PAGE_SIZE)
        with engine_connection() as conn:
            payload = _run(
                ipam_pool_lease_ops.list_pools,
                conn,
                self.netops_user(),
                q=_query(request, 'q') or _query(request, 'search'),
                status=_query(request, 'status'),
                prefix_id=_query(request, 'prefix_id'),
                page=page,
                page_size=page_size,
            )
        return Response(payload)

    def create(self, request):
        with engine_connection() as conn:
            payload = _run(
                ipam_pool_lease_ops.create_pool,
                conn,
                self._data(request),
                request.user.get_username(),
                self.netops_user(),
            )
            conn.commit()
        mirror_event(
            request,
            action='netops.ipam.pool.create',
            title=f"创建地址池 {payload.get('name') or ''}",
            summary=f"{payload.get('start_ip') or ''} - {payload.get('end_ip') or ''}",
            resource_type='ipam_pool',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('name') or ''),
            metadata={
                'prefix_id': payload.get('prefix_id'),
                'management_mode': payload.get('management_mode'),
                'allocation_allowed': payload.get('allocation_allowed'),
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(
                ipam_pool_lease_ops.update_pool,
                conn,
                pk,
                self._data(request),
                request.user.get_username(),
                self.netops_user(),
            )
            conn.commit()
        mirror_event(
            request,
            action='netops.ipam.pool.update',
            title=f'更新地址池 {pk}',
            resource_type='ipam_pool',
            resource_id=pk,
            metadata={'revision': self._data(request).get('expected_revision')},
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(
                ipam_pool_lease_ops.delete_pool,
                conn,
                pk,
                self._revision_from(request),
                request.user.get_username(),
                self.netops_user(),
            )
            conn.commit()
        mirror_event(
            request,
            action='netops.ipam.pool.delete',
            title=f'删除地址池 {pk}',
            resource_type='ipam_pool',
            resource_id=pk,
            metadata={'revision': self._revision_from(request)},
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='conflicts')
    def conflicts(self, request):
        with engine_connection() as conn:
            payload = _run(
                ipam_pool_lease_ops.detect_conflicts,
                conn,
                self.netops_user(),
            )
        return Response(payload)


class LeaseViewSet(NetopsServiceViewSet):
    """DHCP 租约：按可见地址池收敛的读写接口。"""

    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
        'update': 'netops.ipam.manage',
        'partial_update': 'netops.ipam.manage',
        'destroy': 'netops.ipam.manage',
    }

    def _data(self, request):
        return request.data if isinstance(request.data, dict) else {}

    def _revision_from(self, request):
        raw = _query(request, 'expected_revision')
        if raw:
            return raw
        return self._data(request).get('expected_revision')

    def list(self, request):
        page, page_size = _paged(request, 20, ipam_pool_lease_ops.MAX_PAGE_SIZE)
        with engine_connection() as conn:
            payload = _run(
                ipam_pool_lease_ops.list_leases,
                conn,
                self.netops_user(),
                q=_query(request, 'q') or _query(request, 'search'),
                state=_query(request, 'state') or _query(request, 'lease_state'),
                page=page,
                page_size=page_size,
            )
        return Response(payload)

    def create(self, request):
        with engine_connection() as conn:
            payload = _run(
                ipam_pool_lease_ops.create_lease,
                conn,
                self._data(request),
                request.user.get_username(),
                self.netops_user(),
            )
            conn.commit()
        mirror_event(
            request,
            action='netops.ipam.lease.create',
            title=f"创建 DHCP 租约 {payload.get('address') or ''}",
            summary=str(payload.get('mac_address') or ''),
            resource_type='ipam_dhcp_lease',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('address') or ''),
            metadata={
                'pool_id': payload.get('pool_id'),
                'lease_state': payload.get('effective_state') or payload.get('lease_state'),
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(
                ipam_pool_lease_ops.update_lease,
                conn,
                pk,
                self._data(request),
                request.user.get_username(),
                self.netops_user(),
            )
            conn.commit()
        mirror_event(
            request,
            action='netops.ipam.lease.update',
            title=f'更新 DHCP 租约 {pk}',
            resource_type='ipam_dhcp_lease',
            resource_id=pk,
            metadata={'revision': self._data(request).get('expected_revision')},
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(
                ipam_pool_lease_ops.delete_lease,
                conn,
                pk,
                self._revision_from(request),
                request.user.get_username(),
                self.netops_user(),
            )
            conn.commit()
        mirror_event(
            request,
            action='netops.ipam.lease.delete',
            title=f'删除 DHCP 租约 {pk}',
            resource_type='ipam_dhcp_lease',
            resource_id=pk,
            metadata={'revision': self._revision_from(request)},
        )
        return Response(payload)


class SubnetViewSet(NetopsServiceViewSet):
    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'retrieve': 'netops.ipam.view',
        'tree': 'netops.ipam.view',
        'addresses': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
        'update': 'netops.ipam.manage',
        'partial_update': 'netops.ipam.manage',
        'destroy': 'netops.ipam.manage',
        'allocate': 'netops.ipam.manage',
        'address_space_preview': 'netops.ipam.view',
        'address_space_apply': 'netops.ipam.manage',
        'address_space_batch_preview': 'netops.ipam.view',
        'address_space_batch_apply': 'netops.ipam.manage',
        'gateway_candidates': 'netops.ipam.view',
        'classification_summary': 'netops.ipam.view',
        'analytics': 'netops.ipam.view',
        'summary': 'netops.ipam.view',
        'batch_network_type': 'netops.ipam.manage',
        'batch_delete': 'netops.ipam.manage',
        'next_available_ip': 'netops.ipam.view',
        'next_available_prefix': 'netops.ipam.view',
        'delete_preview': 'netops.ipam.view',
        'scope_integrity': 'netops.ipam.view',
    }

    def get_permissions(self):
        # ``addresses`` 同时承载 GET（查看）与 POST（登记地址），按 HTTP 方法细分权限。
        if (
            getattr(self, 'action', None) == 'addresses'
            and getattr(self.request, 'method', 'GET') == 'POST'
        ):
            from rest_framework.permissions import IsAuthenticated
            from rbac.permissions import build_rbac_permission

            return [
                IsAuthenticated(),
                build_rbac_permission('netops.ipam.manage')(),
            ]
        return super().get_permissions()

    def list(self, request):
        page, page_size = _paged(request)
        payload = self.call_service(
            'ipam_service', 'list_subnets',
            site=_query(request, 'site', 'all') or 'all',
            status=_query(request, 'status', 'all') or 'all',
            q=_query(request, 'q') or _query(request, 'search'),
            family=_query(request, 'family', 'all') or 'all',
            classification=_query(request, 'classification', 'all') or 'all',
            page=page, page_size=page_size,
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            row = _run(helpers.get_prefix_detail, conn, pk)
        if not row:
            raise NotFound('前缀不存在')
        return Response(row)

    @action(detail=False, methods=['get'])
    def tree(self, request):
        payload = self.call_service('ipam_service', 'get_subnets_tree')
        return Response({'items': payload, 'total': len(payload)})

    @action(detail=False, methods=['get'], url_path='classification-summary')
    def classification_summary(self, request):
        with engine_connection() as conn:
            payload = _run(
                prefix_classification_ops.classification_summary, conn,
                self.netops_user(),
                site=_query(request, 'site', 'all') or 'all',
                status=_query(request, 'status', 'all') or 'all',
                q=_query(request, 'q') or _query(request, 'search'),
                family=_query(request, 'family', 'all') or 'all',
            )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def analytics(self, request):
        network_scope = _run(
            ipam_utilization_ops.normalize_network_scope,
            _query(request, 'network_scope', ipam_utilization_ops.DEFAULT_NETWORK_SCOPE),
        )
        user = self.netops_user()
        with engine_connection() as conn:
            visible_ids = _run(ipam_utilization_ops.visible_prefix_ids, conn, user)
        payload = self.call_service(
            'ipam_service', 'get_utilization_analytics',
            network_scope=network_scope, allowed_prefix_ids=visible_ids,
        )
        return Response(ipam_utilization_ops.project_analytics(
            payload, network_scope=network_scope,
        ))

    @action(detail=False, methods=['get'])
    def summary(self, request):
        user = self.netops_user()
        with engine_connection() as conn:
            visible_ids = _run(ipam_utilization_ops.visible_prefix_ids, conn, user)
        payload = self.call_service(
            'ipam_service', 'ipam_summary', allowed_prefix_ids=visible_ids,
        )
        return Response(ipam_utilization_ops.project_summary(payload))

    @action(detail=True, methods=['get'], url_path='next-available-ip')
    def next_available_ip(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(
                ipam_prefix_ops.load_next_available_ip, conn,
                self.netops_user(), pk,
                pool_id=_query(request, 'pool_id'),
            )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='next-available-prefix')
    def next_available_prefix(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(
                ipam_prefix_ops.load_next_available_prefix, conn,
                self.netops_user(), pk,
                _query(request, 'prefix_len'),
            )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='delete-preview')
    def delete_preview(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(
                ipam_prefix_ops.load_delete_preview, conn,
                self.netops_user(), pk,
            )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='scope-integrity')
    def scope_integrity(self, request):
        with engine_connection() as conn:
            payload = _run(
                ipam_prefix_ops.load_scope_integrity, conn, self.netops_user(),
            )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='batch-network-type')
    def batch_network_type(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        with engine_connection() as conn:
            payload = _run(
                prefix_classification_ops.batch_set_network_type, conn,
                self.netops_user(), request.user.get_username(),
                data.get('ids'), data.get('network_type'),
                data.get('expected_revisions'),
            )
        mirror_event(
            request,
            action='netops.ipam.prefix.batch_network_type',
            title=f"批量设置前缀网络类型 {payload.get('network_type') or ''}",
            summary=f"更新 {payload.get('updated') or 0} 个前缀",
            resource_type='prefix',
            resource_id='batch',
            metadata={
                'network_type': payload.get('network_type'),
                'updated': payload.get('updated'),
                'ids': payload.get('ids') or [],
            },
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='batch-delete')
    def batch_delete(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        with engine_connection() as conn:
            payload = _run(
                ipam_prefix_ops.delete_batch, conn,
                self.netops_user(),
                data.get('ids'),
                data.get('expected_revisions'),
                audit_context=_auth_context(self, request),
            )
        mirror_event(
            request,
            action='netops.ipam.prefix.batch_delete',
            title='批量删除 IP 前缀',
            summary=f"删除 {payload.get('deleted') or 0} 个前缀",
            resource_type='prefix',
            resource_id='batch',
            metadata={'deleted': payload.get('deleted'), 'ids': payload.get('ids') or []},
        )
        return Response(payload)

    @action(detail=True, methods=['get', 'post'])
    def addresses(self, request, pk=None):
        if request.method == 'POST':
            return self._create_address(request, pk)
        page, page_size = _paged(request)
        payload = self.call_service(
            'ipam_service', 'list_addresses', pk,
            q=_query(request, 'q') or _query(request, 'search'),
            status=_query(request, 'status', 'all') or 'all',
            device_type=_query(request, 'device_type', 'all') or 'all',
            purpose=_query(request, 'purpose', 'all') or 'all',
            page=page, page_size=page_size,
        )
        return Response(payload)

    def _create_address(self, request, pk):
        payload = helpers.payload_fields(request.data, helpers.ADDRESS_CREATE_FIELDS)
        if not payload.get('address'):
            raise ValidationError('IP 地址不能为空')
        payload.setdefault('requested_by', request.user.username)
        if request.user.username:
            payload['audit_context'] = _auth_context(self, request)
        address = self.call_service('ipam_service', 'create_address', pk, **payload)
        mirror_event(
            request, action='netops.ipam.address.create', title='登记 IP 地址',
            summary=str(address.get('address') or ''),
            resource_type='ip_address', resource_id=str(address.get('id') or ''),
        )
        return Response(address, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def allocate(self, request, pk=None):
        payload = helpers.payload_fields(request.data, helpers.ALLOCATE_FIELDS)
        payload.setdefault('requested_by', request.user.username)
        if request.user.username:
            payload['audit_context'] = _auth_context(self, request)
        address = self.call_service(
            'ipam_service', 'allocate_next_address', pk, **payload
        )
        mirror_event(
            request, action='netops.ipam.address.allocate', title='自动分配 IP 地址',
            summary=str(address.get('address') or ''),
            resource_type='ip_address', resource_id=str(address.get('id') or ''),
        )
        return Response(address, status=status.HTTP_201_CREATED)

    def create(self, request):
        payload = helpers.payload_fields(request.data, helpers.PREFIX_CREATE_FIELDS)
        if not payload.get('prefix'):
            raise ValidationError('前缀不能为空')
        payload['audit_context'] = _auth_context(self, request)
        prefix = self.call_service('ipam_service', 'create_subnet', **payload)
        mirror_event(
            request, action='netops.ipam.prefix.create', title='创建 IP 前缀',
            summary=str(prefix.get('prefix') or ''),
            resource_type='prefix', resource_id=str(prefix.get('id') or ''),
        )
        return Response(prefix, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = helpers.payload_fields(request.data, helpers.PREFIX_UPDATE_FIELDS)
        payload['audit_context'] = _auth_context(self, request)
        self.call_service('ipam_service', 'update_subnet', pk, **payload)
        with engine_connection() as conn:
            row = _run(helpers.get_prefix_detail, conn, pk)
        if not row:
            raise NotFound('前缀不存在')
        mirror_event(
            request, action='netops.ipam.prefix.update', title='更新 IP 前缀',
            summary=str(row.get('prefix') or ''), resource_type='prefix', resource_id=pk,
        )
        return Response(row)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        revision = request.query_params.get('expected_revision')
        with engine_connection() as conn:
            row = _run(helpers.get_prefix_detail, conn, pk)
        if not row:
            raise NotFound('前缀不存在')
        expected = None
        if revision not in (None, ''):
            try:
                expected = int(revision)
            except (TypeError, ValueError):
                raise ValidationError('expected_revision 必须是整数')
        self.call_service(
            'ipam_service', 'delete_subnet', pk,
            expected_revision=expected,
            audit_context=_auth_context(self, request),
        )
        mirror_event(
            request, action='netops.ipam.prefix.delete', title='删除 IP 前缀',
            summary=str(row.get('prefix') or ''), resource_type='prefix', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['post'], url_path='address-space/preview')
    def address_space_preview(self, request, pk=None):
        target_space_id = _space_target_id(request)
        with engine_connection() as conn:
            row = _run(helpers.get_prefix_detail, conn, pk)
        if not row:
            raise NotFound('前缀不存在')
        mode = 'move' if str(row.get('address_space_id') or '').strip() else 'resolve'
        function = (
            'preview_prefix_address_space_move'
            if mode == 'move'
            else 'preview_prefix_address_space'
        )
        payload = self.call_service(
            'ipam_address_space_service', function, pk,
            address_space_id=target_space_id,
            security_tenant_id=str(request.data.get('tenant_id') or '').strip() or None,
        )
        if payload is None:
            raise NotFound('前缀不存在')
        return Response({**payload, 'mode': mode})

    @action(detail=True, methods=['post'], url_path='address-space')
    def address_space_apply(self, request, pk=None):
        target_space_id = _space_target_id(request)
        expected_updated_at = str(request.data.get('expected_updated_at') or '').strip()
        if not expected_updated_at:
            raise ValidationError('expected_updated_at 不能为空，请先预览')
        expected_revision = _expected_revision(request.data)
        with engine_connection() as conn:
            row = _run(helpers.get_prefix_detail, conn, pk)
        if not row:
            raise NotFound('前缀不存在')
        mode = 'move' if str(row.get('address_space_id') or '').strip() else 'resolve'
        function = (
            'move_prefix_address_space' if mode == 'move'
            else 'resolve_prefix_address_space'
        )
        payload = self.call_service(
            'ipam_address_space_service', function, pk,
            address_space_id=target_space_id,
            expected_updated_at=expected_updated_at,
            expected_revision=expected_revision,
            confirmed=helpers.as_bool(request.data.get('confirmed')),
            security_tenant_id=str(request.data.get('tenant_id') or '').strip() or None,
            audit_context=_auth_context(self, request),
        )
        mirror_event(
            request, action='netops.ipam.prefix.address_space', title='迁移前缀地址空间',
            summary=str(row.get('prefix') or ''),
            resource_type='prefix', resource_id=pk,
        )
        return Response({**payload, 'mode': mode})

    @action(detail=False, methods=['post'], url_path='address-space/batch/preview')
    def address_space_batch_preview(self, request):
        prefix_ids = _id_list(request.data, 'prefix_ids', required=True)
        payload = self.call_service(
            'ipam_address_space_service', 'preview_prefix_address_space_batch',
            prefix_ids,
            address_space_id=_space_target_id(request),
            security_tenant_id=str(request.data.get('tenant_id') or '').strip() or None,
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='address-space/batch')
    def address_space_batch_apply(self, request):
        raw_items = request.data.get('items')
        if not isinstance(raw_items, list) or not raw_items:
            raise ValidationError('items 不能为空')
        items = []
        for raw in raw_items:
            if not isinstance(raw, dict):
                raise ValidationError('items 每一项必须是对象')
            items.append({
                'prefix_id': str(raw.get('prefix_id') or '').strip(),
                'expected_updated_at': str(raw.get('expected_updated_at') or '').strip(),
                'expected_revision': _revision_value(raw.get('expected_revision')),
            })
        payload = self.call_service(
            'ipam_address_space_service', 'resolve_prefix_address_space_batch',
            items,
            address_space_id=_space_target_id(request),
            expected_target_revision=_revision_value(
                request.data.get('expected_target_revision'),
                'expected_target_revision',
            ),
            confirmed=helpers.as_bool(request.data.get('confirmed')),
            security_tenant_id=str(request.data.get('tenant_id') or '').strip() or None,
            audit_context=_auth_context(self, request),
        )
        mirror_event(
            request, action='netops.ipam.prefix.space_batch',
            title='批量归位前缀地址空间', summary=f'{len(items)} 个前缀',
            resource_type='prefix',
        )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='gateway-candidates')
    def gateway_candidates(self, request, pk=None):
        with engine_connection() as conn:
            row = _run(helpers.get_prefix_detail, conn, pk)
        if not row:
            raise NotFound('前缀不存在')
        payload = self.call_service(
            'ipam_service', 'get_prefix_gateway_candidates',
            prefix=str(row.get('prefix') or ''),
            site_id=str(row.get('site_id') or '').strip() or None,
            tenant_id=str(
                request.query_params.get('tenant_id') or helpers.DEFAULT_TENANT
            ).strip(),
            gateway_ip=_query(request, 'gateway_ip') or None,
            address_space_id=str(row.get('address_space_id') or '').strip() or None,
        )
        return Response(payload)


class InterfacePrefixViewSet(NetopsServiceViewSet):
    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'preview': 'netops.ipam.view',
        'generate': 'netops.ipam.manage',
    }

    def list(self, request):
        page, page_size = _paged(request, default_size=25)
        payload = self.call_service(
            'ipam_service', 'preview_interface_prefixes',
            page=page, page_size=page_size,
            status=_query(request, 'status', 'all') or 'all',
            q=_query(request, 'q') or _query(request, 'search'),
        )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def preview(self, request):
        payload = self.call_service(
            'ipam_service', 'preview_interface_prefix_import',
            _id_list(request.data, 'candidate_ids', required=True),
            address_space_overrides=_space_overrides(request.data),
        )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def generate(self, request):
        candidate_ids = _id_list(request.data, 'candidate_ids')
        all_pending = helpers.as_bool(request.data.get('all_pending'))
        if not candidate_ids and not all_pending:
            raise ValidationError('请提供 candidate_ids，或显式设置 all_pending=true')
        kwargs = {
            'all_pending': all_pending,
            'address_space_overrides': _space_overrides(request.data),
            'audit_context': _auth_context(self, request),
            'idempotency_key': str(request.data.get('idempotency_key') or '').strip() or None,
            'idempotency_tenant_id': (
                str(request.data.get('tenant_id') or '').strip() or None
            ),
        }
        if candidate_ids:
            kwargs['candidate_ids'] = candidate_ids
        payload = self.call_service(
            'ipam_service', 'generate_interface_prefixes', **kwargs
        )
        mirror_event(
            request, action='netops.ipam.prefix.import',
            title='从接口预览导入 IP 前缀',
            summary=f"创建 {payload.get('created_prefixes', 0)} 个前缀",
            resource_type='prefix',
        )
        return Response(payload, status=status.HTTP_201_CREATED)


class AddressViewSet(NetopsServiceViewSet):
    netops_module = 'ipam'
    rbac_permissions = {
        'retrieve': 'netops.ipam.view',
        'update': 'netops.ipam.manage',
        'partial_update': 'netops.ipam.manage',
        'destroy': 'netops.ipam.manage',
        'release': 'netops.ipam.manage',
    }

    def retrieve(self, request, pk=None):
        payload = self.call_service('ipam_service', 'get_address_detail', pk)
        if not payload:
            raise NotFound('IP 地址不存在')
        return Response(payload)

    def update(self, request, pk=None):
        payload = helpers.payload_fields(request.data, helpers.ADDRESS_UPDATE_FIELDS)
        payload['audit_context'] = _auth_context(self, request)
        self.call_service('ipam_service', 'update_address', pk, **payload)
        mirror_event(
            request, action='netops.ipam.address.update', title='更新 IP 地址',
            resource_type='ip_address', resource_id=pk,
        )
        return Response(self.call_service('ipam_service', 'get_address_detail', pk) or {})

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    @action(detail=True, methods=['post'])
    def release(self, request, pk=None):
        self.call_service(
            'ipam_service', 'release_address', pk,
            released_by=request.user.username,
            audit_context=_auth_context(self, request),
        )
        mirror_event(
            request, action='netops.ipam.address.release', title='释放 IP 地址',
            resource_type='ip_address', resource_id=pk,
        )
        return Response({'id': pk, 'status': 'released'})

    def destroy(self, request, pk=None):
        self.call_service(
            'ipam_service', 'delete_address', pk,
            audit_context=_auth_context(self, request),
        )
        mirror_event(
            request, action='netops.ipam.address.delete', title='删除 IP 地址',
            resource_type='ip_address', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class VlanGroupViewSet(NetopsServiceViewSet):
    """IPAM VLAN 分组目录。"""

    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
        'destroy': 'netops.ipam.manage',
        'assign': 'netops.ipam.manage',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            ipam_native_ops.list_vlan_groups,
            scope_id=_query(request, 'scope_id'),
            page=page, page_size=page_size,
        )
        return Response(payload)

    def create(self, request):
        payload = _run(ipam_native_ops.create_vlan_group, request.data)
        mirror_event(
            request, action='netops.ipam.vlan_group.create', title='创建 VLAN 分组',
            summary=str(payload.get('name') or ''),
            resource_type='ipam_vlan_group', resource_id=str(payload.get('id') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def destroy(self, request, pk=None):
        payload = _run(ipam_native_ops.delete_vlan_group, pk)
        mirror_event(
            request, action='netops.ipam.vlan_group.delete', title='删除 VLAN 分组',
            resource_type='ipam_vlan_group', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['post'])
    def assign(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        payload = _run(
            ipam_native_ops.assign_vlan_group,
            data.get('vlan_id'), data.get('vlan_group_id'),
        )
        mirror_event(
            request, action='netops.ipam.vlan_group.assign', title='VLAN 归入分组',
            summary=f"VLAN {payload.get('vlan_id')}",
            resource_type='vlan', resource_id=str(payload.get('id') or ''),
            metadata={'vlan_group_id': payload.get('vlan_group_id')},
        )
        return Response(payload)


class RouteTargetViewSet(NetopsServiceViewSet):
    """IPAM 路由目标目录与 VRF 绑定。"""

    netops_module = 'ipam'
    required_permissions = ('netops.ipam.view',)
    required_write_permissions = ('netops.ipam.manage',)
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
        'destroy': 'netops.ipam.manage',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(ipam_native_ops.list_route_targets, page=page, page_size=page_size)
        return Response(payload)

    def create(self, request):
        payload = _run(ipam_native_ops.create_route_target, request.data)
        mirror_event(
            request, action='netops.ipam.route_target.create', title='创建路由目标',
            summary=str(payload.get('name') or ''),
            resource_type='ipam_route_target', resource_id=str(payload.get('id') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def destroy(self, request, pk=None):
        _run(ipam_native_ops.delete_route_target, pk)
        mirror_event(
            request, action='netops.ipam.route_target.delete', title='删除路由目标',
            resource_type='ipam_route_target', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['get', 'put'], url_path='vrf-targets')
    def vrf_targets(self, request):
        if request.method == 'PUT':
            data = request.data if isinstance(request.data, dict) else {}
            payload = _run(
                ipam_native_ops.set_vrf_route_targets,
                data.get('vrf_id') or request.query_params.get('vrf_id'),
                data,
            )
            mirror_event(
                request, action='netops.ipam.vrf_route_targets.update',
                title='更新 VRF 路由目标',
                summary=str(payload.get('vrf_name') or payload.get('vrf_id') or ''),
                resource_type='vrf', resource_id=str(payload.get('vrf_id') or ''),
                metadata={
                    'import_count': len(payload.get('import_targets') or []),
                    'export_count': len(payload.get('export_targets') or []),
                },
            )
            return Response(payload)
        payload = _run(
            ipam_native_ops.get_vrf_route_targets, _query(request, 'vrf_id'),
        )
        return Response(payload)


class RirViewSet(NetopsServiceViewSet):
    """IPAM RIR 目录。"""

    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
        'destroy': 'netops.ipam.manage',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(ipam_native_ops.list_rirs, page=page, page_size=page_size)
        return Response(payload)

    def create(self, request):
        payload = _run(ipam_native_ops.create_rir, request.data)
        mirror_event(
            request, action='netops.ipam.rir.create', title='创建 RIR',
            summary=str(payload.get('name') or ''),
            resource_type='ipam_rir', resource_id=str(payload.get('id') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def destroy(self, request, pk=None):
        _run(ipam_native_ops.delete_rir, pk)
        mirror_event(
            request, action='netops.ipam.rir.delete', title='删除 RIR',
            resource_type='ipam_rir', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AggregateViewSet(NetopsServiceViewSet):
    """IPAM 聚合目录。"""

    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
        'destroy': 'netops.ipam.manage',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            ipam_native_ops.list_aggregates,
            rir_id=_query(request, 'rir_id'), page=page, page_size=page_size,
        )
        return Response(payload)

    def create(self, request):
        payload = _run(ipam_native_ops.create_aggregate, request.data)
        mirror_event(
            request, action='netops.ipam.aggregate.create', title='创建聚合',
            summary=str(payload.get('prefix') or ''),
            resource_type='ipam_aggregate', resource_id=str(payload.get('id') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def destroy(self, request, pk=None):
        _run(ipam_native_ops.delete_aggregate, pk)
        mirror_event(
            request, action='netops.ipam.aggregate.delete', title='删除聚合',
            resource_type='ipam_aggregate', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AsnViewSet(NetopsServiceViewSet):
    """IPAM ASN 目录。"""

    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
        'destroy': 'netops.ipam.manage',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            ipam_native_ops.list_asns,
            rir_id=_query(request, 'rir_id'), page=page, page_size=page_size,
        )
        return Response(payload)

    def create(self, request):
        payload = _run(ipam_native_ops.create_asn, request.data)
        mirror_event(
            request, action='netops.ipam.asn.create', title='创建 ASN',
            summary=f"AS {payload.get('asn')}",
            resource_type='ipam_asn', resource_id=str(payload.get('id') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def destroy(self, request, pk=None):
        _run(ipam_native_ops.delete_asn, pk)
        mirror_event(
            request, action='netops.ipam.asn.delete', title='删除 ASN',
            resource_type='ipam_asn', resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class IpInventoryViewSet(NetopsServiceViewSet):
    netops_module = 'ipam'
    required_permissions = ('netops.ipam.view',)

    def list(self, request):
        page, page_size = _paged(request)
        payload = self.call_service(
            'ipam_service', 'list_ip_inventory',
            site_id=_query(request, 'site_id', 'all') or 'all',
            prefix_id=_query(request, 'prefix_id'),
            q=_query(request, 'q') or _query(request, 'search'),
            status=_query(request, 'status', 'all') or 'all',
            device_type=_query(request, 'device_type', 'all') or 'all',
            purpose=_query(request, 'purpose', 'all') or 'all',
            page=page, page_size=page_size,
            registered_only=helpers.as_bool(request.query_params.get('registered_only')),
        )
        return Response(payload)


class ReconciliationViewSet(NetopsServiceViewSet):
    netops_module = 'ipam'
    rbac_permissions = {
        'list': 'netops.reconcile.view',
        'findings': 'netops.reconcile.view',
        'materialize': 'netops.reconcile.operate',
        'request_action': 'netops.reconcile.operate',
        'approve_action': 'netops.reconcile.operate',
        'reject_action': 'netops.reconcile.operate',
        'actions': 'netops.reconcile.view',
        'ignore_rules': 'netops.reconcile.view',
        'ignore_rule_detail': 'netops.reconcile.operate',
        'register': 'netops.ipam.manage',
        'calibrate': 'netops.ipam.manage',
    }

    def get_permissions(self):
        if (
            getattr(self, 'action', None) == 'ignore_rules'
            and getattr(self.request, 'method', 'GET') == 'POST'
        ):
            from rest_framework.permissions import IsAuthenticated
            from rbac.permissions import build_rbac_permission

            return [
                IsAuthenticated(),
                build_rbac_permission('netops.reconcile.operate')(),
            ]
        return super().get_permissions()

    def list(self, request):
        page, page_size = _paged(request, 50)
        payload = self.call_service(
            'reconciliation_service', 'list_runs',
            status=_query(request, 'status'),
            page=page, page_size=page_size,
        )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def findings(self, request):
        page, page_size = _paged(request, 50)
        rows = self.call_service(
            'reconciliation_service', 'list_findings',
            run_id=_query(request, 'run_id'),
            status=_query(request, 'status'),
            risk_level=_query(request, 'risk_level'),
        )
        with engine_connection() as conn:
            rows = _run(reconciliation_ops_service.annotate_findings, conn, rows)
        total = len(rows)
        start = (page - 1) * page_size
        return Response({
            'items': rows[start:start + page_size],
            'total': total,
            'page': page,
            'page_size': page_size,
        })

    @action(detail=False, methods=['get'])
    def actions(self, request):
        page, page_size = _paged(request, 50)
        with engine_connection() as conn:
            payload = _run(
                reconciliation_ops_service.list_actions, conn,
                status=_query(request, 'status', 'all') or 'all',
                finding_id=_query(request, 'finding_id'),
                page=page, page_size=page_size,
            )
        return Response(payload)

    @action(detail=False, methods=['get', 'post'], url_path='ignore-rules')
    def ignore_rules(self, request):
        if request.method == 'POST':
            fields = {
                key: request.data.get(key)
                for key in reconciliation_ops_service.RULE_CREATE_FIELDS
                if key in request.data
            }
            if not str(fields.get('finding_type') or '').strip():
                raise ValidationError('finding_type 不能为空')
            with engine_connection() as conn:
                rule = _run(
                    reconciliation_ops_service.create_ignore_rule, conn,
                    created_by=request.user.username, **fields,
                )
            mirror_event(
                request, action='netops.reconcile.ignore.create',
                title='创建对账忽略规则',
                summary=str(rule.get('finding_type') or ''),
                resource_type='reconciliation_ignore_rule',
                resource_id=str(rule.get('id') or ''),
            )
            return Response(rule, status=status.HTTP_201_CREATED)
        with engine_connection() as conn:
            rows = _run(
                reconciliation_ops_service.list_ignore_rules, conn,
                status=_query(request, 'status', 'all') or 'all',
                q=_query(request, 'q'),
            )
        return Response({'items': rows, 'total': len(rows)})

    @action(
        detail=False, methods=['patch', 'delete'],
        url_path=r'ignore-rules/(?P<rule_id>[^/.]+)',
    )
    def ignore_rule_detail(self, request, rule_id=None):
        with engine_connection() as conn:
            if request.method == 'DELETE':
                payload = _run(reconciliation_ops_service.delete_ignore_rule, conn, rule_id)
                action = 'netops.reconcile.ignore.delete'
                title = '删除对账忽略规则'
                result_status = status.HTTP_204_NO_CONTENT
            else:
                fields = {
                    key: request.data.get(key)
                    for key in reconciliation_ops_service.RULE_UPDATE_FIELDS
                    if key in request.data
                }
                payload = _run(
                    reconciliation_ops_service.update_ignore_rule, conn, rule_id, **fields,
                )
                action = 'netops.reconcile.ignore.update'
                title = '更新对账忽略规则'
                result_status = status.HTTP_200_OK
        mirror_event(
            request, action=action, title=title,
            resource_type='reconciliation_ignore_rule', resource_id=rule_id,
        )
        if result_status == status.HTTP_204_NO_CONTENT:
            return Response(status=result_status)
        return Response(payload)

    @action(detail=False, methods=['post'])
    def materialize(self, request):
        result = self.call_service(
            'reconciliation_service', 'materialize_current_ipam_findings',
            requested_by=request.user.username,
        )
        mirror_event(
            request, action='netops.reconcile.materialize', title='生成 IPAM 对账发现',
            summary=str(result.get('run_id') or result.get('id') or ''),
            resource_type='reconciliation_run',
            resource_id=str(result.get('run_id') or result.get('id') or ''),
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'])
    def register(self, request):
        with engine_connection() as conn:
            payload = _run(
                ipam_endpoint_action_ops.register, conn,
                self.netops_user(), request.data,
                requested_by=request.user.get_username(),
            )
        mirror_event(
            request, action='netops.ipam.discovery.register',
            title='登记当前发现终端',
            summary=str(payload.get('ipam_address_id') or ''),
            resource_type='ip_address',
            resource_id=str(payload.get('ipam_address_id') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'])
    def calibrate(self, request):
        with engine_connection() as conn:
            payload = _run(
                ipam_endpoint_action_ops.calibrate, conn,
                self.netops_user(), request.data,
            )
        mirror_event(
            request, action='netops.ipam.discovery.mac_calibrate',
            title='校准发现终端 MAC',
            summary=str(payload.get('mac') or ''),
            resource_type='ip_address',
            resource_id=str(payload.get('ipam_address_id') or ''),
        )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'findings/(?P<finding_id>[^/.]+)/actions',
    )
    def request_action(self, request, finding_id=None):
        action_type = str(request.data.get('action_type') or '').strip()
        if not action_type:
            raise ValidationError('action_type 不能为空')
        result = self.call_service(
            'reconciliation_service', 'request_action',
            finding_id,
            action_type=action_type,
            requested_by=request.user.username,
            payload=request.data.get('payload') or {},
        )
        mirror_event(
            request, action='netops.reconcile.action.request', title='提交对账处理动作',
            summary=action_type, resource_type='reconciliation_finding',
            resource_id=finding_id,
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(
        detail=False, methods=['post'],
        url_path=r'actions/(?P<action_id>[^/.]+)/approve',
    )
    def approve_action(self, request, action_id=None):
        with engine_connection() as conn:
            action_row = _run(reconciliation_ops_service.get_action, conn, action_id)
        result = self.call_service(
            'reconciliation_service', 'approve_action',
            action_id, approved_by=request.user.username,
        )
        if action_row and action_row.get('action_type') == 'ignore_rule':
            try:
                with engine_connection() as conn:
                    reconciliation_ops_service.create_rule_from_action(
                        conn, action_id, created_by=request.user.username,
                    )
            except Exception:  # noqa: BLE001 - 动作已生效，规则补写失败只记录日志
                logger.warning('reconciliation ignore rule creation failed', exc_info=True)
        mirror_event(
            request, action='netops.reconcile.action.approve', title='审批对账处理动作',
            resource_type='reconciliation_action', resource_id=action_id,
        )
        return Response(result)

    @action(
        detail=False, methods=['post'],
        url_path=r'actions/(?P<action_id>[^/.]+)/reject',
    )
    def reject_action(self, request, action_id=None):
        result = self.call_service(
            'reconciliation_service', 'reject_action',
            action_id,
            rejected_by=request.user.username,
            reason=str(request.data.get('reason') or ''),
        )
        mirror_event(
            request, action='netops.reconcile.action.reject', title='驳回对账处理动作',
            resource_type='reconciliation_action', resource_id=action_id,
        )
        return Response(result)


class CmdbInterfaceListView(NetopsAPIView):
    """CMDB 接口台账分页；只读，不写事件墙。"""

    netops_module = 'cmdb'
    required_permissions = ('netops.cmdb.view',)

    def get(self, request):
        filters = _run(cmdb_interface_ops.normalize_list_params, request.query_params)
        with engine_connection() as conn:
            payload = self.call_service(
                'cmdb_service', 'list_cmdb_interfaces', conn, **filters,
            )
        return Response(cmdb_interface_ops.project_page(payload))


class CmdbInterfaceSyncView(NetopsAPIView):
    """触发全部在线网络设备的接口状态采集；作业只入队，由后台 worker 执行。"""

    netops_module = 'cmdb'
    required_permissions = ('netops.cmdb.manage',)

    def post(self, request):
        try:
            with engine_connection() as conn:
                payload = _run(
                    interface_sync_ops.start_sync, conn, self.netops_user(),
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.cmdb.interface_sync',
                title='触发 CMDB 接口采集失败',
                error='接口采集任务创建失败，请稍后重试。',
                resource_type='netops_job',
            )
            raise
        mirror_event(
            request,
            action='netops.cmdb.interface_sync',
            title='触发 CMDB 接口采集',
            summary=(
                f"{'复用执行中任务' if payload.get('reused') else '新建采集任务'} "
                f"{payload.get('job_id')}"
            ),
            resource_type='netops_job',
            resource_id=payload.get('job_id'),
            metadata={
                'reused': bool(payload.get('reused')),
                'target_count': payload.get('target_count') or 0,
                'collector': payload.get('collector'),
            },
        )
        return Response(payload, status=status.HTTP_202_ACCEPTED)


class CmdbInterfaceSyncStatusView(NetopsAPIView):
    """读取接口采集任务的设备级进度；只读，不写事件墙。"""

    netops_module = 'cmdb'
    required_permissions = ('netops.cmdb.view',)

    def get(self, request, job_id):
        with engine_connection() as conn:
            payload = _run(interface_sync_ops.sync_status, conn, job_id)
        return Response(payload)


class CmdbInterfaceMonitoringProfileView(NetopsAPIView):
    """更新单个 CMDB 接口的监控阈值档案；写入需 manage 并镜像事件墙。"""

    netops_module = 'cmdb'
    required_permissions = ('netops.cmdb.manage',)

    def patch(self, request, interface_id):
        data = request.data if isinstance(request.data, dict) else {}
        updates = _run(cmdb_interface_ops.normalize_profile_payload, data)
        try:
            with engine_connection() as conn:
                profile = self.call_service(
                    'cmdb_service', 'update_interface_monitoring_profile',
                    conn, interface_id, **updates,
                )
        except Exception as exc:  # noqa: BLE001 - 失败写事件墙后继续抛出
            mirror_failure(
                request,
                action='netops.cmdb.interface_monitoring_profile',
                title='更新接口监控阈值失败',
                error='更新接口监控阈值失败，请检查接口是否存在与阈值是否合法。',
                resource_type='netops.cmdb.interface',
                resource_id=str(interface_id or ''),
            )
            if cmdb_interface_ops.not_found(exc):
                raise NotFound('接口不存在。') from exc
            raise
        projected = cmdb_interface_ops.project_profile(profile)
        mirror_event(
            request,
            action='netops.cmdb.interface_monitoring_profile',
            title=f"更新接口监控阈值：{projected['interface_name'] or interface_id}",
            summary=(
                f"角色 {cmdb_interface_ops.role_label(projected['interface_role'])}，"
                f"阈值 {projected['utilization_warn_pct']:g}/"
                f"{projected['utilization_high_pct']:g}/"
                f"{projected['utilization_critical_pct']:g}"
            ),
            resource_type='netops.cmdb.interface',
            resource_id=str(projected['id'] or interface_id or ''),
            resource_name=projected['interface_name'],
            metadata={
                'device_id': projected['device_id'],
                'interface_role': projected['interface_role'],
                'utilization_warn_pct': projected['utilization_warn_pct'],
                'utilization_high_pct': projected['utilization_high_pct'],
                'utilization_critical_pct': projected['utilization_critical_pct'],
            },
        )
        return Response(projected)


class RackAssetCatalogView(NetopsAPIView):
    """机架视觉资产目录：只读登记表，不访问数据库、不写事件墙。"""

    netops_module = 'cmdb'
    required_permissions = ('netops.cmdb.view',)

    def get(self, request):
        return Response(_run(rack_asset_ops.list_catalog, request.query_params))


class RackAssetResolveView(NetopsAPIView):
    """按厂商/型号试算三维资产；只读，不访问数据库、不写事件墙。"""

    netops_module = 'cmdb'
    required_permissions = ('netops.cmdb.view',)

    def get(self, request):
        return Response(_run(rack_asset_ops.resolve_asset, request.query_params))


class DevicePanoramaView(NetopsAPIView):
    """设备全息视图（IPAM 全景），只读查询，不修改任何表。"""

    netops_module = 'ipam'
    required_permissions = ('netops.locate.view',)

    def get(self, request, device_id):
        try:
            payload = panorama_ops.get_device_panorama(device_id, request.query_params)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)


class IpLocatorViewSet(NetopsServiceViewSet):
    netops_module = 'ipam'
    rbac_permissions = {
        'locate': 'netops.locate.operate',
        'locate_mac': 'netops.locate.operate',
        'mac_vendor': 'netops.locate.view',
        'endpoints': 'netops.locate.view',
        'arp_table': 'netops.locate.view',
        'arp_sweep': 'netops.locate.operate',
        'ip_inventory': 'netops.locate.view',
        'mac_changes': 'netops.locate.view',
        'endpoint_history': 'netops.locate.view',
        'route_cache': 'netops.locate.view',
        'bgp_routes': 'netops.locate.view',
        'diagnose': 'netops.locate.operate',
        'probe': 'netops.locate.operate',
        'nsot_sync': 'netops.ipam.manage',
        'routing_contexts': 'netops.locate.view',
        'routing_neighbors': 'netops.locate.view',
        'collect_routing_neighbors': 'netops.locate.operate',
        'trace': 'netops.locate.operate',
        'runs': 'netops.locate.operate',
        'run_detail': 'netops.locate.operate',
        'run_cancel': 'netops.locate.operate',
        'health': 'netops.locate.view',
    }

    def _data(self, request):
        return request.data if isinstance(request.data, dict) else {}

    def _run_async(self, coroutine):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(coroutine)
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coroutine).result()

    @action(detail=False, methods=['post', 'get'])
    def locate(self, request):
        target_ip = str(
            request.data.get('target_ip')
            or request.query_params.get('target_ip')
            or ''
        ).strip()
        if not target_ip:
            raise ValidationError('target_ip 不能为空')
        force_refresh = helpers.as_bool(
            request.data.get('force_refresh')
            if request.method == 'POST'
            else request.query_params.get('force_refresh')
        )
        payload = self.call_service(
            'ip_locator_service', 'locate_ip', target_ip,
            force_refresh=force_refresh,
        )
        return Response(payload)

    @action(detail=False, methods=['post', 'get'], url_path='locate-mac')
    def locate_mac(self, request):
        data = self._data(request) if request.method == 'POST' else {}
        mac = str(
            data.get('mac')
            or request.query_params.get('mac')
            or ''
        ).strip()
        if not mac:
            raise ValidationError('mac 不能为空')
        site_id = str(
            data.get('site_id')
            or request.query_params.get('site_id')
            or ''
        ).strip()
        with engine_connection() as conn:
            payload = _run(
                mac_locate_ops.locate,
                conn,
                self.netops_user(),
                mac,
                site_id=site_id,
            )
        mirror_event(
            request,
            action='netops.locate.mac',
            title='MAC 地址接入位置定位',
            summary=f"MAC {payload.get('mac_display') or mac}（位置 {len(payload.get('locations') or [])} 处）",
            resource_type='netops.locate.mac',
            resource_name=payload.get('mac_display') or mac,
            metadata={
                'found': bool(payload.get('found')),
                'location_count': len(payload.get('locations') or []),
                'related_ip_count': len(payload.get('related_ips') or []),
                'authorized_device_count': (payload.get('scope') or {}).get('authorized_device_count', 0),
            },
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='mac-vendor')
    def mac_vendor(self, request):
        mac = str(request.query_params.get('mac') or '').strip()
        if not mac:
            raise ValidationError('mac 不能为空')
        payload = _run(mac_vendor_ops.lookup, mac)
        return Response(payload)

    @action(detail=False, methods=['get'])
    def endpoints(self, request):
        payload = self.call_service('ip_locator_service', 'get_network_endpoints')
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='arp-table')
    def arp_table(self, request):
        payload = self.call_service('ip_locator_service', 'get_arp_table')
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='arp-sweep')
    def arp_sweep(self, request):
        try:
            payload = _run(
                locator_inventory_ops.trigger_arp_sweep,
                self._run_async,
            )
        except Exception:  # noqa: BLE001 - 失败写事件墙后继续抛出
            mirror_failure(
                request,
                action='netops.locate.arp_sweep',
                title='ARP 手动采集失败',
                error='ARP 采集失败，请检查采集锁、设备可达性与 SNMP 策略。',
                resource_type='netops.locate.arp_sweep',
            )
            raise
        sweep = payload.get('sweep') or {}
        mirror_event(
            request,
            action='netops.locate.arp_sweep',
            title='手动触发 ARP 采集',
            summary=str(payload.get('message') or ''),
            resource_type='netops.locate.arp_sweep',
            metadata={
                'skipped': bool(sweep.get('skipped')),
                'eligible_devices': sweep.get('eligible_devices') or 0,
                'collected_entries': sweep.get('collected_entries') or 0,
                'total': (payload.get('data') or {}).get('total') or 0,
            },
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='ip-inventory')
    def ip_inventory(self, request):
        payload = _run(locator_inventory_ops.ip_inventory)
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='mac-changes')
    def mac_changes(self, request):
        page, page_size = _paged(request, 50)
        with engine_connection() as conn:
            payload = _run(
                locator_ops_service.list_mac_changes, conn,
                page=page, page_size=page_size,
                q=_query(request, 'q'),
            )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='endpoint-history')
    def endpoint_history(self, request):
        page, page_size = _paged(request, 50)
        with engine_connection() as conn:
            payload = _run(
                endpoint_history_ops.list_endpoint_history, conn,
                self.netops_user(),
                page=page, page_size=page_size,
                keyword=_query(request, 'q') or _query(request, 'keyword'),
                drift_type=_query(request, 'drift_type', 'all') or 'all',
                hours=_query(request, 'hours'),
            )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='route-cache')
    def route_cache(self, request):
        page, page_size = _paged(request, 50)
        with engine_connection() as conn:
            payload = _run(
                locator_ops_service.list_route_cache, conn,
                page=page, page_size=page_size,
                q=_query(request, 'q'),
                protocol=_query(request, 'protocol', 'all') or 'all',
                device_id=_query(request, 'device_id'),
            )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='bgp-routes')
    def bgp_routes(self, request):
        page, page_size = _paged(request, 50)
        with engine_connection() as conn:
            payload = _run(
                locator_ops_service.list_bgp_routes, conn,
                page=page, page_size=page_size,
                q=_query(request, 'q'),
                device_id=_query(request, 'device_id'),
            )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def diagnose(self, request):
        data = self._data(request)
        source_ip = str(data.get('source_ip') or '').strip()
        target_ip = str(data.get('target_ip') or '').strip()
        if not source_ip or not target_ip:
            raise ValidationError('source_ip 与 target_ip 不能为空')
        try:
            port = int(data.get('port') or 443)
        except (TypeError, ValueError):
            raise ValidationError('port 必须是整数')
        if not 1 <= port <= 65535:
            raise ValidationError('port 必须在 1-65535 之间')
        protocol = str(data.get('protocol') or 'TCP').strip().upper()
        if protocol not in {'TCP', 'UDP', 'ICMP'}:
            raise ValidationError('protocol 仅支持 TCP、UDP 或 ICMP')
        vrf = str(data.get('vrf') or data.get('src_vrf') or '').strip() or None
        from netops.engine.services import diagnose_service

        def _call():
            return diagnose_service.run_diagnose_async(
                source_ip, target_ip,
                port=port, protocol=protocol, vrf=vrf,
            )

        payload = _run(self._run_async, _call())
        return Response(payload)

    @action(detail=False, methods=['post'])
    def probe(self, request):
        data = self._data(request)
        target = str(data.get('target') or data.get('target_ip') or '').strip()
        if not target:
            raise ValidationError('target 不能为空')
        tests = data.get('tests')
        if tests is not None:
            if not isinstance(tests, (list, tuple)):
                raise ValidationError('tests 必须是数组')
            tests = [str(item).strip().lower() for item in tests if str(item).strip()]
            unknown = [item for item in tests if item not in {'ping', 'tcp', 'traceroute'}]
            if unknown:
                raise ValidationError(f'不支持的探测类型：{", ".join(unknown)}')
        raw_ports = data.get('tcp_ports')
        tcp_ports = None
        if raw_ports is not None:
            if not isinstance(raw_ports, (list, tuple)):
                raise ValidationError('tcp_ports 必须是数组')
            try:
                tcp_ports = [int(item) for item in raw_ports]
            except (TypeError, ValueError):
                raise ValidationError('tcp_ports 必须是整数数组')
            if any(port < 1 or port > 65535 for port in tcp_ports):
                raise ValidationError('tcp_ports 必须在 1-65535 之间')
        try:
            ping_count = int(data.get('ping_count') or 4)
        except (TypeError, ValueError):
            raise ValidationError('ping_count 必须是整数')
        ping_count = max(1, min(ping_count, 10))
        from netops.engine.services import connectivity_service

        def _call():
            return connectivity_service.run_probe_async(
                target,
                tests=tests,
                tcp_ports=tcp_ports,
                source_device_id=data.get('source_device_id') or None,
                source_interface=str(data.get('source_interface') or ''),
                ping_count=ping_count,
            )

        payload = _run(self._run_async, _call())
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='nsot-sync')
    def nsot_sync(self, request):
        data = self._data(request)
        raw_ids = data.get('device_ids')
        if raw_ids is not None and not isinstance(raw_ids, (list, tuple)):
            raise ValidationError('device_ids 必须是数组')
        device_ids = [str(item).strip() for item in (raw_ids or []) if str(item).strip()] or None
        from netops.engine.services import ip_locator_service

        result = _run(ip_locator_service.run_unified_nsot_sync, device_ids)
        mirror_event(
            request,
            action='netops.ipam.nsot_sync',
            title='执行 NSOT 统一同步',
            resource_type='netops.ipam.nsot_sync',
            summary=f"设备 {len(device_ids) if device_ids else '全部'}",
            metadata={'result': result if isinstance(result, dict) else None},
        )
        return Response(result)

    @action(detail=False, methods=['get'], url_path='routing-contexts')
    def routing_contexts(self, request):
        from netops.engine.services import ipam_routing_context_service

        device_id = _query(request, 'device_id') or None
        items = _run(
            ipam_routing_context_service.list_device_routing_contexts,
            device_id=device_id,
        )
        return Response({'items': items, 'total': len(items)})

    @action(detail=False, methods=['get'], url_path='routing-neighbors')
    def routing_neighbors(self, request):
        page, page_size = _paged(request, 50)
        with engine_connection() as conn:
            payload = _run(
                locator_ops_service.list_routing_neighbors, conn,
                page=page, page_size=page_size,
                q=_query(request, 'q'),
                protocol=_query(request, 'protocol', 'all') or 'all',
                device_id=_query(request, 'device_id'),
            )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'routing-neighbors/collect/(?P<device_id>[^/.]+)',
    )
    def collect_routing_neighbors(self, request, device_id=None):
        data = self._data(request)
        protocol = str(
            data.get('protocol') or request.query_params.get('protocol') or ''
        ).strip().lower()
        try:
            with engine_connection() as conn:
                payload = _run(
                    routing_neighbor_ops.collect, conn, device_id, protocol,
                )
        except Exception:  # noqa: BLE001 - 失败写事件墙后继续抛出
            mirror_failure(
                request,
                action='netops.locate.routing_neighbors',
                title='采集路由邻居失败',
                error='路由邻居采集失败，请检查设备 SNMP 策略、凭据与网络可达性。',
                resource_type='netops.locate.routing_neighbors',
                resource_id=str(device_id or ''),
            )
            raise
        device = payload.get('device') or {}
        mirror_event(
            request,
            action='netops.locate.routing_neighbors',
            title=f'采集路由邻居：{device.get("hostname") or device.get("id") or device_id}',
            summary=(
                f"{payload.get('protocol', '')} 写入 {payload.get('inserted', 0)} 条邻居"
            ),
            resource_type='netops.locate.routing_neighbors',
            resource_id=str(device.get('id') or device_id or ''),
            metadata={
                'protocol': payload.get('protocol'),
                'status': payload.get('status'),
                'inserted': payload.get('inserted', 0),
            },
        )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def trace(self, request):
        try:
            with engine_connection() as conn:
                payload, audit = _run(
                    ip_locator_run_ops.trace,
                    conn, self.netops_user(), self._data(request),
                    runner=self._run_async,
                )
        except Exception:  # noqa: BLE001 - 失败写事件墙后继续抛出
            mirror_failure(
                request,
                action='netops.locate.trace',
                title='IP 四阶段定位失败',
                error='IP 定位执行失败，请检查设备可达性、凭据与定位范围。',
                resource_type='netops.locate.trace',
            )
            raise
        mirror_event(
            request,
            action='netops.locate.trace',
            title=f"IP 四阶段定位：{payload.get('target_ip') or ''}",
            summary=(
                f"结论 {payload.get('conclusion') or '-'}"
                f"（命中 {'是' if payload.get('found') else '否'}）"
            ),
            resource_type='netops.locate.trace',
            resource_name=payload.get('target_ip') or '',
            metadata={
                'found': bool(payload.get('found')),
                'conclusion': payload.get('conclusion'),
                'status': payload.get('status'),
                'authorized_device_count': audit.get('authorized_device_count', 0),
                'site_id': audit.get('site_id'),
                'vrf': audit.get('vrf'),
                'force_refresh': audit.get('force_refresh'),
                'coverage_gap_count': len(payload.get('coverage_gaps') or []),
            },
        )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def runs(self, request):
        try:
            with engine_connection() as conn:
                params, authorized, run = _run(
                    ip_locator_run_ops.create_run,
                    conn, self.netops_user(), self._data(request),
                )
        except Exception:  # noqa: BLE001 - 失败写事件墙后继续抛出
            mirror_failure(
                request,
                action='netops.locate.run_create',
                title='创建 IP 定位任务失败',
                error='IP 定位任务创建失败，请稍后重试。',
                resource_type='netops.locate.run',
            )
            raise
        payload = ip_locator_run_ops.project_run(run)
        run_id = str(payload.get('id') or '')
        mirror_event(
            request,
            action='netops.locate.run_create',
            title=f"创建 IP 定位任务：{payload.get('target_ip') or params['ip']}",
            summary=f"运行 {run_id}（{payload.get('status_label') or payload.get('status') or '-'}）",
            resource_type='netops.locate.run',
            resource_id=run_id,
            resource_name=payload.get('target_ip') or params['ip'],
            metadata={
                'status': payload.get('status'),
                'site_id': params['site_id'],
                'vrf': params['vrf'],
                'force_refresh': params['force_refresh'],
                'authorized_device_count': len(authorized),
            },
        )
        ip_locator_run_ops.start_run_background(run_id)
        return Response(payload, status=status.HTTP_202_ACCEPTED)

    @action(
        detail=False, methods=['get'],
        url_path=r'runs/(?P<run_id>[^/.]+)',
    )
    def run_detail(self, request, run_id=None):
        with engine_connection() as conn:
            payload = _run(
                ip_locator_run_ops.get_run,
                conn, self.netops_user(), run_id,
            )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'runs/(?P<run_id>[^/.]+)/cancel',
    )
    def run_cancel(self, request, run_id=None):
        try:
            with engine_connection() as conn:
                _authorized, payload = _run(
                    ip_locator_run_ops.cancel_run,
                    conn, self.netops_user(), run_id,
                )
        except Exception:  # noqa: BLE001 - 失败写事件墙后继续抛出
            mirror_failure(
                request,
                action='netops.locate.run_cancel',
                title='取消 IP 定位任务失败',
                error='IP 定位任务取消失败，请稍后重试。',
                resource_type='netops.locate.run',
                resource_id=str(run_id or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.locate.run_cancel',
            title=f"取消 IP 定位任务：{payload.get('target_ip') or run_id}",
            summary=f"运行 {run_id}（{payload.get('status_label') or payload.get('status') or '-'}）",
            resource_type='netops.locate.run',
            resource_id=str(run_id or ''),
            resource_name=payload.get('target_ip') or '',
            metadata={'status': payload.get('status')},
        )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def health(self, request):
        payload = _run(ip_locator_run_ops.health)
        return Response(payload)


def _mapping_codes(data):
    raw = data.get('ci_type_codes')
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = raw.split(',')
    if not isinstance(raw, (list, tuple)):
        raise ValidationError('ci_type_codes 必须是数组或逗号分隔字符串')
    return [str(value).strip() for value in raw if str(value).strip()]


def _mapping_limit(data, default=500):
    return helpers.int_param(
        data.get('limit'), default, maximum=cmdb_mapping_service.MAX_ITEMS,
    )


class CmdbMappingViewSet(NetopsServiceViewSet):
    """CMDB 配置项与 nexora.devices 的映射、一次性导入与对账报告。"""

    netops_module = 'cmdb'
    rbac_permissions = {
        'list': 'netops.cmdb.view',
        'preview': 'netops.cmdb.view',
        'report': 'netops.cmdb.view',
        'import_plan': 'netops.cmdb.manage',
        'destroy': 'netops.cmdb.manage',
    }

    def _data(self, request):
        return request.data if isinstance(request.data, dict) else {}

    def _build_plan(self, request, *, create_missing=False):
        data = self._data(request)
        codes = _mapping_codes(data) or _mapping_codes(request.query_params)
        q = str(data.get('q') or request.query_params.get('q') or '').strip()
        limit = _mapping_limit(data) if 'limit' in data else _mapping_limit(request.query_params)
        identities, truncated = _run(
            cmdb_mapping_service.load_identities,
            ci_type_codes=codes, q=q, limit=limit,
        )
        with engine_connection() as conn:
            mappings = _run(cmdb_mapping_service.load_mappings, conn)
        devices = _run(
            cmdb_mapping_service.load_devices, identities,
            [row.get('nexora_device_id') for row in mappings],
        )
        plan = _run(
            cmdb_mapping_service.build_plan, identities, devices, mappings,
            create_missing=create_missing,
        )
        plan['truncated'] = truncated
        plan['limit'] = limit
        plan['filters'] = {'ci_type_codes': codes, 'q': q}
        return plan

    def list(self, request):
        page, page_size = _paged(request, 50)
        with engine_connection() as conn:
            payload = _run(
                cmdb_mapping_service.list_mappings, conn,
                page=page, page_size=page_size, q=_query(request, 'q'),
            )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def preview(self, request):
        data = self._data(request)
        create_missing = helpers.as_bool(data.get('create_missing'))
        return Response(self._build_plan(request, create_missing=create_missing))

    @action(detail=False, methods=['get'])
    def report(self, request):
        plan = self._build_plan(request, create_missing=False)
        items = plan.get('items') or []
        return Response({
            'summary': plan.get('summary') or {},
            'conflicts': [item for item in items if item.get('action') == 'conflict'],
            'unmatched': [item for item in items if item.get('action') == 'unmatched'],
            'orphans': plan.get('orphans') or [],
            'orphan_total': plan.get('orphan_total') or 0,
            'truncated': plan.get('truncated') or False,
            'limit': plan.get('limit') or 0,
        })

    @action(detail=False, methods=['post'], url_path='import')
    def import_plan(self, request):
        data = self._data(request)
        if not helpers.as_bool(data.get('confirmed')):
            raise ValidationError('执行导入需要 confirmed=true')
        create_missing = helpers.as_bool(data.get('create_missing'))
        plan = self._build_plan(request, create_missing=create_missing)
        with engine_connection() as conn:
            result = _run(
                cmdb_mapping_service.apply_plan, conn, plan,
                created_by=request.user.username, create_missing=create_missing,
            )
        mirror_event(
            request, action='netops.cmdb.mapping.import',
            title='导入 CMDB 台账映射',
            summary=(
                f"成功 {result['summary']['applied']} 条，"
                f"失败 {result['summary']['failed']} 条"
            ),
            resource_type='cmdb_device_mapping',
        )
        return Response({**result, 'preview': plan.get('summary') or {}})

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(cmdb_mapping_service.delete_mapping, conn, pk)
        mirror_event(
            request, action='netops.cmdb.mapping.unmap',
            title='解除 CMDB 台账映射',
            resource_type='cmdb_device_mapping', resource_id=str(pk),
        )
        del payload
        return Response(status=status.HTTP_204_NO_CONTENT)