"""Wave 2 配置深化接口：Diff、漂移、模板、搜索与 TextFSM。"""
from __future__ import annotations

import json

from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import (
    compliance_rule_ops,
    compliance_scan_ops,
    diff_reports,
    diff_workflow_ops,
    diff_service,
    drift_notifications,
    drift_service,
    push_service,
    rollback_preview_ops,
    search_service,
    template_render_ops,
    template_draft_ops,
    template_profile_ops,
    template_review_ops,
    template_service,
    template_test_ops,
    template_transfer_ops,
    template_version_ops,
    textfsm_service,
)


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc




def _permissions_map(user, view_code='netops.config.view', manage_code='netops.config.manage'):
    from rbac.services import user_has_permissions

    return {
        'view': user_has_permissions(user, [view_code]),
        'manage': user_has_permissions(user, [manage_code]),
    }


class ConfigDiffViewSet(NetopsServiceViewSet):
    netops_module = 'config'
    lookup_value_regex = r'[^/]+'
    rbac_permissions = {
        'analysis': 'netops.config.view',
        'inline_analysis': 'netops.config.view',
        'export': 'netops.config.view',
        'reports': 'netops.config.view',
        'report_detail': 'netops.config.view',
        'report_approve': 'netops.config.manage',
        'report_reject': 'netops.config.manage',
        'report_export': 'netops.config.view',
        'confirm': 'netops.config.manage',
        'source_links': 'netops.config.manage',
        'workflows': 'netops.config.view',
        'compliance_rules': 'netops.config.view',
        'compliance_rule': 'netops.config.manage',
        'compliance_scan': 'netops.config.manage',
    }

    @action(detail=False, methods=['post'])
    def analysis(self, request):
        payload = request.data
        with engine_connection() as conn:
            result = _run(
                diff_service.analyze,
                conn,
                str(payload.get('device_id') or '').strip(),
                str(payload.get('snapshot_a_id') or '').strip(),
                str(payload.get('snapshot_b_id') or '').strip(),
                mode=str(payload.get('mode') or 'normalized'),
                force_refresh=bool(payload.get('force_refresh')),
            )
        return Response(result)

    @action(detail=False, methods=['post'], url_path='inline-analysis')
    def inline_analysis(self, request):
        payload = request.data
        result = _run(
            diff_service.inline_analysis,
            payload.get('before_content') or payload.get('before') or '',
            payload.get('after_content') or payload.get('after') or '',
            vendor=str(payload.get('vendor') or ''),
            device=payload.get('device') or {},
            mode=str(payload.get('mode') or 'normalized'),
        )
        return Response(result)

    @action(detail=False, methods=['get'])
    def export(self, request):
        params = request.query_params
        # 不要使用 format 查询参数：DRF 会把它当成渲染器格式并提前返回 404。
        fmt = str(params.get('fmt') or 'markdown').lower()
        if fmt not in {'markdown', 'html', 'json'}:
            raise ValidationError('fmt 只能是 markdown、html 或 json。')
        with engine_connection() as conn:
            content, content_type, filename = _run(
                diff_service.export_report,
                conn,
                str(params.get('device_id') or '').strip(),
                str(params.get('snapshot_a_id') or '').strip(),
                str(params.get('snapshot_b_id') or '').strip(),
                mode=str(params.get('mode') or 'normalized'),
                fmt=fmt,
            )
        response = HttpResponse(content, content_type=content_type)
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response

    def _require_manage(self, request):
        from rbac.services import user_has_permissions

        if not user_has_permissions(request.user, ['netops.config.manage']):
            raise PermissionDenied('缺少 netops.config.manage 权限。')

    @action(detail=False, methods=['post'], url_path='confirm')
    def confirm(self, request):
        self._require_manage(request)
        data = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = _run(
                    diff_workflow_ops.confirm, conn, data,
                    actor=request.user.username,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.diff.confirm',
                title='配置 Diff 人工确认',
                error='差异确认失败，请检查快照与设备。',
                resource_type='netops.config.diff_confirmation',
                resource_id=str(data.get('device_id') or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.diff.confirm',
            title='配置 Diff 人工确认',
            summary=f"{data.get('device_id')} → {result.get('status')}",
            resource_type='netops.config.diff_confirmation',
            resource_id=result.get('id'),
            resource_name=str(data.get('device_id') or ''),
            metadata={
                'snapshot_a_id': data.get('snapshot_a_id'),
                'snapshot_b_id': data.get('snapshot_b_id'),
                'status': result.get('status'),
            },
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'], url_path='source-links')
    def source_links(self, request):
        self._require_manage(request)
        data = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = _run(
                    diff_workflow_ops.link_source, conn, data,
                    actor=request.user.username,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.diff.source_link',
                title='关联配置 Diff 来源',
                error='差异来源关联失败，请检查快照与来源。',
                resource_type='netops.config.diff_source_link',
                resource_id=str(data.get('device_id') or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.diff.source_link',
            title='关联配置 Diff 来源',
            summary=f"{data.get('device_id')} · {result.get('source_type')} "
                    f"{data.get('source_id')}",
            resource_type='netops.config.diff_source_link',
            resource_id=result.get('id'),
            resource_name=str(data.get('source_id') or ''),
            metadata={
                'source_type': result.get('source_type'),
                'source_id': data.get('source_id'),
                'snapshot_a_id': data.get('snapshot_a_id'),
                'snapshot_b_id': data.get('snapshot_b_id'),
            },
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get', 'post'], url_path='workflows')
    def workflows(self, request):
        if request.method == 'POST':
            self._require_manage(request)
            data = request.data if isinstance(request.data, dict) else {}
            try:
                with engine_connection() as conn:
                    result = _run(
                        diff_workflow_ops.create_workflow, conn, data,
                        actor=request.user.username,
                    )
            except Exception:
                mirror_failure(
                    request,
                    action='netops.diff.workflow.create',
                    title='创建配置变更验证工作流',
                    error='变更验证工作流创建失败，请检查设备与快照。',
                    resource_type='netops.config.validation_workflow',
                    resource_id=str(data.get('device_id') or ''),
                )
                raise
            mirror_event(
                request,
                action='netops.diff.workflow.create',
                title='创建配置变更验证工作流',
                summary=f"{data.get('device_id')} · {result.get('stage')}",
                resource_type='netops.config.validation_workflow',
                resource_id=result.get('id'),
                resource_name=str(data.get('device_id') or ''),
                metadata={
                    'stage': result.get('stage'),
                    'dry_run': result.get('dry_run') or {},
                    'risk_summary': result.get('risk_summary') or {},
                },
            )
            return Response(result, status=status.HTTP_201_CREATED)

        with engine_connection() as conn:
            payload = _run(
                diff_workflow_ops.list_workflows, conn, request.query_params,
            )
        return Response(payload)

    @action(detail=False, methods=['get', 'post'], url_path='reports')
    def reports(self, request):
        if request.method == 'POST':
            self._require_manage(request)
            with engine_connection() as conn:
                result = _run(
                    diff_reports.generate_report,
                    conn, request.data, actor=request.user.username,
                )
            mirror_event(
                request,
                action='netops.diff.report.create',
                title=f"生成 Diff 报告 {result.get('device_id', '')}",
                resource_type='netops.config.diff_report',
                resource_id=result.get('id', ''),
                resource_name=str(result.get('device_id') or ''),
                metadata={
                    'snapshot_a_id': result.get('snapshot_a_id'),
                    'snapshot_b_id': result.get('snapshot_b_id'),
                    'mode': result.get('mode'),
                    'high_risk_changes': result.get('high_risk_changes', 0),
                },
            )
            return Response(result, status=status.HTTP_201_CREATED)

        pagination = self.get_pagination(default_page_size=20)
        with engine_connection() as conn:
            data = _run(
                diff_reports.list_reports,
                conn, request.query_params,
                page=pagination.page, page_size=pagination.page_size,
            )
        envelope = pagination.envelope(data['items'], data['total'])
        envelope['stats'] = data.get('stats') or {}
        envelope['permissions'] = _permissions_map(request.user)
        return Response(envelope)

    @action(
        detail=False, methods=['get'],
        url_path=r'reports/(?P<report_id>[^/.]+)',
    )
    def report_detail(self, request, report_id=None):
        with engine_connection() as conn:
            result = _run(diff_reports.get_report, conn, report_id)
        return Response(result)

    @action(
        detail=False, methods=['post'],
        url_path=r'reports/(?P<report_id>[^/.]+)/approve',
    )
    def report_approve(self, request, report_id=None):
        with engine_connection() as conn:
            result = _run(
                diff_reports.approve_report,
                conn, report_id,
                actor=request.user.username,
                note=request.data.get('note') or request.data.get('approval_note') or '',
            )
        mirror_event(
            request,
            action='netops.diff.report.approve',
            title=f'审批通过 Diff 报告 {report_id}',
            resource_type='netops.config.diff_report',
            resource_id=report_id,
            metadata={'note': result.get('approval_note', '')},
        )
        return Response(result)

    @action(
        detail=False, methods=['post'],
        url_path=r'reports/(?P<report_id>[^/.]+)/reject',
    )
    def report_reject(self, request, report_id=None):
        with engine_connection() as conn:
            result = _run(
                diff_reports.reject_report,
                conn, report_id,
                actor=request.user.username,
                reason=request.data.get('reason') or request.data.get('rejected_reason') or '',
            )
        mirror_event(
            request,
            action='netops.diff.report.reject',
            title=f'驳回 Diff 报告 {report_id}',
            resource_type='netops.config.diff_report',
            resource_id=report_id,
            metadata={'reason': result.get('rejected_reason', '')},
        )
        return Response(result)

    @action(
        detail=False, methods=['get'],
        url_path=r'reports/(?P<report_id>[^/.]+)/export',
    )
    def report_export(self, request, report_id=None):
        # 不要使用 format 查询参数：DRF 会把它当成渲染器格式并提前返回 404。
        fmt = str(request.query_params.get('fmt') or 'markdown').lower()
        with engine_connection() as conn:
            content, content_type, filename = _run(
                diff_reports.export_report, conn, report_id, fmt=fmt,
            )
        mirror_event(
            request,
            action='netops.diff.report.export',
            title=f'导出 Diff 报告 {report_id}',
            resource_type='netops.config.diff_report',
            resource_id=report_id,
            metadata={'format': fmt},
        )
        response = HttpResponse(content, content_type=content_type)
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response

    @action(detail=False, methods=['get', 'post'], url_path='compliance/rules')
    def compliance_rules(self, request):
        if request.method == 'POST':
            self._require_manage(request)
            payload = request.data if isinstance(request.data, dict) else {}
            try:
                with engine_connection() as conn:
                    result = _run(
                        compliance_rule_ops.save_rule,
                        conn, payload, request.user,
                    )
            except Exception:
                mirror_failure(
                    request,
                    action='netops.config.compliance_rule.create',
                    title='新增配置合规规则',
                    error='合规规则保存失败，请检查参数。',
                    resource_type='netops.config.compliance_rule',
                    resource_id=str(payload.get('id') or ''),
                )
                raise
            mirror_event(
                request,
                action='netops.config.compliance_rule.create',
                title=f"新增配置合规规则 {result.get('name') or payload.get('name', '')}",
                summary=f"{payload.get('rule_type', '')} · {payload.get('severity', '')}",
                resource_type='netops.config.compliance_rule',
                resource_id=result.get('id'),
                resource_name=str(payload.get('name') or ''),
                metadata={
                    'rule_type': payload.get('rule_type'),
                    'severity': payload.get('severity'),
                },
            )
            return Response(result, status=status.HTTP_201_CREATED)

        with engine_connection() as conn:
            data = _run(compliance_rule_ops.list_rules, conn)
        return Response({
            **data,
            'permissions': _permissions_map(request.user),
        })

    @action(
        detail=False, methods=['put', 'delete'],
        url_path=r'compliance/rules/(?P<rule_id>[^/.]+)',
    )
    def compliance_rule(self, request, rule_id=None):
        if request.method == 'DELETE':
            with engine_connection() as conn:
                _run(compliance_rule_ops.delete_rule, conn, rule_id)
            mirror_event(
                request,
                action='netops.config.compliance_rule.delete',
                title=f'删除配置合规规则 {rule_id}',
                resource_type='netops.config.compliance_rule',
                resource_id=rule_id,
            )
            return Response(status=status.HTTP_204_NO_CONTENT)

        payload = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = _run(
                    compliance_rule_ops.save_rule,
                    conn, payload, request.user, rule_id=rule_id,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.config.compliance_rule.update',
                title='更新配置合规规则',
                error='合规规则更新失败，请检查参数。',
                resource_type='netops.config.compliance_rule',
                resource_id=str(rule_id or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.config.compliance_rule.update',
            title=f"更新配置合规规则 {payload.get('name', '')}",
            summary=f"{payload.get('rule_type', '')} · {payload.get('severity', '')}",
            resource_type='netops.config.compliance_rule',
            resource_id=result.get('id'),
            resource_name=str(payload.get('name') or ''),
            metadata={
                'rule_type': payload.get('rule_type'),
                'severity': payload.get('severity'),
            },
        )
        return Response(result)

    @action(detail=False, methods=['post'], url_path='compliance/scan')
    def compliance_scan(self, request):
        payload = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = _run(
                    compliance_scan_ops.scan, conn, payload, request.user,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.config.compliance_scan',
                title='配置合规扫描',
                error='合规扫描失败，请检查设备与快照。',
                resource_type='netops.config.compliance_scan',
                resource_id='',
            )
            raise
        mirror_event(
            request,
            action='netops.config.compliance_scan',
            title='配置合规扫描',
            summary=f"扫描 {result.get('total', 0)} 台，完成 {result.get('completed', 0)} 台",
            resource_type='netops.config.compliance_scan',
            metadata={
                'total': result.get('total', 0),
                'completed': result.get('completed', 0),
                'device_count': len(payload.get('device_ids') or []),
            },
        )
        return Response(result)


class ConfigGoldenBaselineViewSet(NetopsServiceViewSet):
    netops_module = 'config'
    rbac_permissions = {
        'list': 'netops.config.view',
        'create': 'netops.config.manage',
        'destroy': 'netops.config.manage',
    }

    def list(self, request):
        with engine_connection() as conn:
            items = _run(diff_service.list_baselines, conn)
        return Response({'items': items, 'total': len(items)})

    def create(self, request):
        with engine_connection() as conn:
            result = _run(
                diff_service.create_baseline,
                conn, request.data, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.baseline.create',
            title=f"新增黄金基线 {request.data.get('name', '')}",
            resource_type='netops.config.baseline',
            resource_id=result.get('id', ''),
            resource_name=str(request.data.get('name') or ''),
        )
        return Response(result, status=status.HTTP_201_CREATED)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            _run(diff_service.delete_baseline, conn, pk)
        mirror_event(
            request,
            action='netops.config.baseline.delete',
            title=f'删除黄金基线 {pk}',
            resource_type='netops.config.baseline',
            resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConfigDriftViewSet(NetopsServiceViewSet):
    netops_module = 'config'
    rbac_permissions = {
        'list': 'netops.config.view',
        'scan': 'netops.config.backup',
        'history': 'netops.config.view',
        'device_snapshots': 'netops.config.view',
        'device_diff': 'netops.config.view',
        'set_baseline': 'netops.config.manage',
        'rollback_preview': 'netops.config.view',
        'notification_policy': 'netops.config.view',
        'notification_log': 'netops.config.view',
    }

    def list(self, request):
        with engine_connection() as conn:
            data = _run(drift_service.scan, conn)
        return Response({
            **data,
            'permissions': _permissions_map(request.user, manage_code='netops.config.manage'),
        })

    @action(detail=False, methods=['post'])
    def scan(self, request):
        with engine_connection() as conn:
            data = _run(
                drift_service.scan, conn, force=bool(request.data.get('force', True)),
            )
        return Response(data)

    @action(detail=False, methods=['get'])
    def history(self, request):
        device_id = str(request.query_params.get('device_id') or '').strip()
        try:
            limit = max(1, min(int(request.query_params.get('limit') or 100), 500))
        except (TypeError, ValueError):
            limit = 100
        with engine_connection() as conn:
            items = _run(drift_service.history, conn, device_id=device_id, limit=limit)
        return Response({'items': items, 'total': len(items)})

    @action(
        detail=False,
        methods=['get'],
        url_path=r'devices/(?P<device_id>[^/.]+)/snapshots',
    )
    def device_snapshots(self, request, device_id=None):
        with engine_connection() as conn:
            items = _run(drift_service.device_snapshots, conn, device_id)
        return Response({'items': items, 'total': len(items)})

    @action(
        detail=False,
        methods=['get'],
        url_path=r'devices/(?P<device_id>[^/.]+)/diff',
    )
    def device_diff(self, request, device_id=None):
        params = request.query_params
        with engine_connection() as conn:
            result = _run(
                drift_service.device_diff,
                conn, device_id,
                baseline_id=str(params.get('baseline_id') or '').strip() or None,
                current_id=str(params.get('current_id') or '').strip() or None,
                mode=str(params.get('mode') or 'normalized'),
            )
        return Response(result)

    @action(detail=False, methods=['post'], url_path='rollback-preview')
    def rollback_preview(self, request):
        with engine_connection() as conn:
            payload = _run(
                rollback_preview_ops.preview, conn, request.data or {},
            )
        return Response(payload)

    @action(
        detail=False,
        methods=['put', 'delete'],
        url_path=r'devices/(?P<device_id>[^/.]+)/baseline',
    )
    def set_baseline(self, request, device_id=None):
        if request.method == 'DELETE':
            with engine_connection() as conn:
                result = _run(drift_service.clear_baseline, conn, device_id)
            return Response(result)
        snapshot_id = str(request.data.get('snapshot_id') or '').strip()
        if not snapshot_id:
            raise ValidationError('snapshot_id 不能为空。')
        with engine_connection() as conn:
            result = _run(
                drift_service.set_baseline,
                conn, device_id, snapshot_id,
                description=str(request.data.get('description') or ''),
                actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.drift.baseline',
            title=f'设置设备 {device_id} 配置基线',
            resource_type='netops.config.baseline',
            resource_id=device_id,
            metadata={'snapshot_id': snapshot_id},
        )
        return Response(result)

    @action(detail=False, methods=['get', 'put'], url_path='notification-policy')
    def notification_policy(self, request):
        if request.method == 'PUT':
            self._require_manage(request)
        with engine_connection() as conn:
            if request.method == 'PUT':
                result = _run(
                    drift_notifications.update_policy,
                    conn, request.data, actor=request.user.username,
                )
            else:
                result = _run(drift_notifications.get_policy, conn)
        if request.method == 'PUT':
            mirror_event(
                request,
                action='netops.drift.notify_policy',
                title='更新配置漂移通知策略',
                resource_type='netops.config.drift_policy',
                resource_id='default',
                metadata={
                    'enabled': result.get('enabled'),
                    'cooldown_minutes': result.get('cooldown_minutes'),
                    'notify_on_recovery': result.get('notify_on_recovery'),
                },
            )
        return Response(result)

    @action(detail=False, methods=['get'], url_path='notification-log')
    def notification_log(self, request):
        with engine_connection() as conn:
            items = _run(
                drift_notifications.list_log,
                conn, limit=request.query_params.get('limit') or 50,
            )
        return Response({'items': items, 'total': len(items)})

    def _require_manage(self, request):
        from rbac.services import user_has_permissions

        if not user_has_permissions(request.user, ['netops.config.manage']):
            raise PermissionDenied('缺少 netops.config.manage 权限。')


class ConfigTemplateViewSet(NetopsServiceViewSet):
    netops_module = 'config'
    lookup_value_regex = r'[^/]+'
    rbac_permissions = {
        'list': 'netops.config.view',
        'retrieve': 'netops.config.view',
        'create': 'netops.config.manage',
        'update': 'netops.config.manage',
        'partial_update': 'netops.config.manage',
        'destroy': 'netops.config.manage',
        'validate': 'netops.config.view',
        'validate_parameters': 'netops.config.view',
        'render': 'netops.config.manage',
        'render_per_device': 'netops.config.view',
        'render_history': 'netops.config.view',
        'render_comparison': 'netops.config.view',
        'parameter_profiles': 'netops.config.view',
        'save_parameter_profile': 'netops.config.manage',
        'parameter_profile': 'netops.config.manage',
        'export_parameter_profile': 'netops.config.view',
        'import_parameter_profile': 'netops.config.manage',
        'template_statistics': 'netops.config.view',
        'task_draft': 'netops.job.view',
        'task_draft_detail': 'netops.job.view',
        'task_draft_push': 'netops.job.manage',
        'template_tests': 'netops.config.view',
        'add_template_test': 'netops.config.manage',
        'run_template_test': 'netops.config.manage',
        'push': 'netops.config.manage',
        'push_runs': 'netops.config.view',
        'versions': 'netops.config.view',
        'version_detail': 'netops.config.view',
        'version_diff': 'netops.config.view',
        'copy': 'netops.config.manage',
        'favorite': 'netops.config.view',
        'export': 'netops.config.view',
        'import_template': 'netops.config.manage',
        'reviews': 'netops.config.view',
        'submit': 'netops.config.manage',
        'review': 'netops.config.manage',
        'publish': 'netops.config.manage',
    }

    def list(self, request):
        pagination = self.get_pagination(default_page_size=20)
        with engine_connection() as conn:
            items, total = _run(
                template_service.list_templates,
                conn, request.query_params, pagination.page, pagination.page_size,
                request.user.username,
            )
        envelope = pagination.envelope(items, total)
        envelope['permissions'] = _permissions_map(request.user)
        return Response(envelope)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            item = _run(template_service.get_template, conn, pk)
        return Response(item)

    def create(self, request):
        with engine_connection() as conn:
            result = _run(
                template_service.create_template,
                conn, request.data, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.create',
            title=f"新增配置模板 {request.data.get('name', '')}",
            resource_type='netops.config.template',
            resource_id=result.get('id', ''),
            resource_name=str(request.data.get('name') or ''),
        )
        return Response(result, status=status.HTTP_201_CREATED)

    def _update(self, request, pk):
        with engine_connection() as conn:
            result = _run(
                template_service.update_template,
                conn, pk, request.data, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.update',
            title=f'更新配置模板 {request.data.get("name") or pk}',
            resource_type='netops.config.template',
            resource_id=pk,
            resource_name=str(request.data.get('name') or ''),
        )
        return Response(result)

    def update(self, request, pk=None):
        return self._update(request, pk)

    def partial_update(self, request, pk=None):
        return self._update(request, pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            _run(template_service.delete_template, conn, pk)
        mirror_event(
            request,
            action='netops.config.template.delete',
            title=f'删除配置模板 {pk}',
            resource_type='netops.config.template',
            resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['post'])
    def validate(self, request):
        result = _run(template_service.validate_inline, request.data)
        return Response(result)

    @action(detail=True, methods=['post'], url_path='validate-parameters')
    def validate_parameters(self, request, pk=None):
        parameters = request.data.get('parameters') or request.data.get('values') or {}
        with engine_connection() as conn:
            result = _run(
                template_service.validate_parameters_service, conn, pk, parameters,
            )
        return Response(result)

    @action(detail=True, methods=['post'])
    def render(self, request, pk=None):
        parameters = request.data.get('parameters') or request.data.get('values') or {}
        options = request.data.get('options') or {}
        with engine_connection() as conn:
            result = _run(
                template_service.render,
                conn, pk, parameters=parameters, options=options,
                actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.render',
            title=f'渲染配置模板 {pk}',
            resource_type='netops.config.template',
            resource_id=pk,
        )
        return Response(result)

    @action(detail=True, methods=['post'], url_path='render-per-device')
    def render_per_device(self, request, pk=None):
        user = self.netops_user()
        with engine_connection() as conn:
            result = _run(
                template_render_ops.render_per_device,
                conn, pk, request.data or {}, user, actor=request.user.username,
            )
        return Response(result)

    @action(detail=True, methods=['get'], url_path='render-history')
    def render_history(self, request, pk=None):
        user = self.netops_user()
        can_view_all = bool(_permissions_map(request.user).get('manage'))
        with engine_connection() as conn:
            result = _run(
                template_render_ops.list_render_history,
                conn, pk, request.query_params, user, can_view_all=can_view_all,
            )
        return Response(result)

    @action(detail=False, methods=['post'], url_path='render-comparison')
    def render_comparison(self, request):
        with engine_connection() as conn:
            result = _run(
                template_render_ops.compare_templates, conn, request.data or {},
            )
        return Response(result)

    @action(detail=True, methods=['get'], url_path='parameter-profiles')
    def parameter_profiles(self, request, pk=None):
        user = self.netops_user()
        with engine_connection() as conn:
            result = _run(
                template_profile_ops.list_profiles, conn, pk, user,
            )
        return Response(result)

    @action(detail=True, methods=['post'], url_path='parameter-profiles')
    def save_parameter_profile(self, request, pk=None):
        user = self.netops_user()
        with engine_connection() as conn:
            result = _run(
                template_profile_ops.save_profile,
                conn, pk, request.data or {}, user, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.profile.save',
            title=f"保存配置模板参数方案 {request.data.get('name', '')}",
            resource_type='netops.config.template.profile',
            resource_id=result.get('id', ''),
            resource_name=str(request.data.get('name') or ''),
        )
        return Response(result, status=status.HTTP_201_CREATED if result.get('created') else status.HTTP_200_OK)

    @action(
        detail=True, methods=['put', 'delete'],
        url_path=r'parameter-profiles/(?P<profile_id>(?!import\b)[^/.]+)',
    )
    def parameter_profile(self, request, pk=None, profile_id=None):
        if request.method == 'DELETE':
            return self.delete_parameter_profile(request, pk=pk, profile_id=profile_id)
        user = self.netops_user()
        payload = {**(request.data or {}), 'id': profile_id}
        with engine_connection() as conn:
            result = _run(
                template_profile_ops.save_profile,
                conn, pk, payload, user, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.profile.update',
            title=f"更新配置模板参数方案 {payload.get('name', '')}",
            resource_type='netops.config.template.profile',
            resource_id=profile_id or '',
            resource_name=str(payload.get('name') or ''),
        )
        return Response(result)

    def delete_parameter_profile(self, request, pk=None, profile_id=None):
        user = self.netops_user()
        with engine_connection() as conn:
            result = _run(
                template_profile_ops.delete_profile, conn, pk, profile_id, user,
            )
        mirror_event(
            request,
            action='netops.config.template.profile.delete',
            title=f'删除配置模板参数方案 {profile_id}',
            resource_type='netops.config.template.profile',
            resource_id=profile_id or '',
        )
        return Response(result)

    @action(
        detail=True, methods=['get'],
        url_path=r'parameter-profiles/(?P<profile_id>[^/.]+)/export',
    )
    def export_parameter_profile(self, request, pk=None, profile_id=None):
        user = self.netops_user()
        with engine_connection() as conn:
            document = _run(
                template_profile_ops.export_profile, conn, pk, profile_id, user,
            )
        body = json.dumps(document, ensure_ascii=False, indent=2)
        safe_id = ''.join(
            ch for ch in str(profile_id or '') if ch.isalnum() or ch in '-_'
        )[:64] or 'profile'
        response = HttpResponse(body, content_type='application/json; charset=utf-8')
        response['Content-Disposition'] = (
            f'attachment; filename="template-profile-{safe_id}.json"'
        )
        return response

    @action(detail=True, methods=['post'], url_path='parameter-profiles/import')
    def import_parameter_profile(self, request, pk=None):
        user = self.netops_user()
        with engine_connection() as conn:
            result = _run(
                template_profile_ops.import_profile,
                conn, pk, request.data or {}, user, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.profile.import',
            title=f"导入配置模板参数方案 {result.get('name', '')}",
            resource_type='netops.config.template.profile',
            resource_id=result.get('id', ''),
            resource_name=str(result.get('name') or ''),
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'], url_path='statistics')
    def template_statistics(self, request, pk=None):
        user = self.netops_user()
        can_view_all = bool(_permissions_map(request.user).get('manage'))
        with engine_connection() as conn:
            result = _run(
                template_profile_ops.template_statistics,
                conn, pk, user, request.query_params, can_view_all=can_view_all,
            )
        return Response(result)

    @action(detail=True, methods=['get'], url_path='versions/diff')
    def version_diff(self, request, pk=None):
        with engine_connection() as conn:
            result = _run(
                template_version_ops.diff_versions,
                conn, pk, request.query_params,
            )
        return Response(result)

    @action(detail=True, methods=['post'])
    def copy(self, request, pk=None):
        with engine_connection() as conn:
            result = _run(
                template_version_ops.copy_template,
                conn, pk, request.data or {}, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.copy',
            title=f"复制配置模板为 {result.get('name', '')}",
            resource_type='netops.config.template',
            resource_id=result.get('id', ''),
            resource_name=str(result.get('name') or ''),
            metadata={'source_id': pk},
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['put'])
    def favorite(self, request, pk=None):
        raw = request.data.get('favorite') if isinstance(request.data, dict) else None
        if raw is None:
            raw = request.query_params.get('favorite', 'true')
        favorite = str(raw).strip().lower() not in ('0', 'false', 'no', 'off')
        with engine_connection() as conn:
            result = _run(
                template_transfer_ops.toggle_favorite,
                conn, pk, favorite, user=self.netops_user(),
            )
        mirror_event(
            request,
            action='netops.config.template.favorite',
            title=f"{'收藏' if favorite else '取消收藏'}配置模板 {pk}",
            resource_type='netops.config.template',
            resource_id=pk,
            metadata={'favorite': favorite},
        )
        return Response(result)

    @action(detail=True, methods=['get'])
    def export(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(template_transfer_ops.export_template, conn, pk)
        response = HttpResponse(
            json.dumps(payload, ensure_ascii=False, indent=2),
            content_type='application/json; charset=utf-8',
        )
        filename = f"template-{payload.get('template', {}).get('id') or pk}.json"
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response

    @action(detail=False, methods=['post'], url_path='import')
    def import_template(self, request):
        user = self.netops_user()
        with engine_connection() as conn:
            result = _run(
                template_transfer_ops.import_template,
                conn, request.data or {}, user=user, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.import',
            title=f"导入配置模板 {result.get('name', '')}",
            resource_type='netops.config.template',
            resource_id=result.get('id', ''),
            resource_name=str(result.get('name') or ''),
            metadata={'signature_status': result.get('signature_status')},
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'], url_path='tests')
    def template_tests(self, request, pk=None):
        with engine_connection() as conn:
            result = _run(template_test_ops.list_tests, conn, pk)
        return Response(result)

    @action(detail=True, methods=['post'], url_path='tests')
    def add_template_test(self, request, pk=None):
        user = self.netops_user()
        with engine_connection() as conn:
            result = _run(
                template_test_ops.create_test,
                conn, pk, request.data or {}, user, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.test.create',
            title=f"新增配置模板测试用例 {request.data.get('name', '')}",
            resource_type='netops.config.template.test',
            resource_id=result.get('id', ''),
            resource_name=str(request.data.get('name') or ''),
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(
        detail=True, methods=['post'],
        url_path=r'tests/(?P<test_id>[^/.]+)/run',
    )
    def run_template_test(self, request, pk=None, test_id=None):
        with engine_connection() as conn:
            result = _run(template_test_ops.run_test, conn, pk, test_id)
        mirror_event(
            request,
            action='netops.config.template.test.run',
            title=f"运行配置模板测试用例 {result.get('name') or test_id}",
            resource_type='netops.config.template.test',
            resource_id=test_id or '',
            metadata={'success': bool(result.get('success'))},
        )
        return Response(result)

    @action(detail=True, methods=['post'])
    def push(self, request, pk=None):
        with engine_connection() as conn:
            result = _run(
                push_service.push_template,
                conn, pk, request.data or {}, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.push',
            title=f'直接下发配置模板 {pk}',
            resource_type='netops.config.template',
            resource_id=pk,
            metadata={
                'devices': len(result.get('items') or []),
                'succeeded': result.get('succeeded') or 0,
                'failed': result.get('failed') or 0,
                'saved': bool(result.get('save')),
                'backup': bool(result.get('backup')),
                'rollback': bool(result.get('rollback')),
            },
        )
        return Response(result)

    @action(detail=True, methods=['get'], url_path='push-runs')
    def push_runs(self, request, pk=None):
        with engine_connection() as conn:
            result = _run(
                push_service.list_push_runs,
                conn, pk, request.query_params.get('limit') or 50,
            )
        return Response(result)

    @action(detail=True, methods=['get', 'post'])
    def versions(self, request, pk=None):
        if request.method == 'POST':
            self._require_manage(request)
            with engine_connection() as conn:
                result = _run(
                    template_service.create_version,
                    conn, pk, request.data, actor=request.user.username,
                )
            mirror_event(
                request,
                action='netops.config.template.version',
                title=f'创建配置模板新版本 {pk}',
                resource_type='netops.config.template',
                resource_id=pk,
                metadata={'version': result.get('version')},
            )
            return Response(result, status=status.HTTP_201_CREATED)
        with engine_connection() as conn:
            items = _run(template_service.list_versions, conn, pk)
        return Response({'items': items, 'total': len(items)})

    @action(
        detail=True, methods=['get'],
        url_path=r'versions/(?P<version>(?!diff/?$)[^/]+)',
    )
    def version_detail(self, request, pk=None, version=None):
        with engine_connection() as conn:
            result = _run(template_service.get_version, conn, pk, version)
        return Response(result)

    @action(detail=True, methods=['get'])
    def reviews(self, request, pk=None):
        with engine_connection() as conn:
            result = _run(
                template_review_ops.list_reviews,
                conn, pk, request.query_params,
            )
        return Response(result)

    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        with engine_connection() as conn:
            result = _run(
                template_service.submit_template,
                conn, pk, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.submit',
            title=f'提交配置模板审批 {pk}',
            resource_type='netops.config.template',
            resource_id=pk,
            metadata={'version': result.get('version')},
        )
        return Response(result)

    @action(detail=True, methods=['post'])
    def review(self, request, pk=None):
        with engine_connection() as conn:
            result = _run(
                template_service.review_template,
                conn, pk,
                request.data.get('action') or '',
                note=request.data.get('note') or '',
                actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.review',
            title=f"审批配置模板 {pk}（{result.get('version_status')}）",
            resource_type='netops.config.template',
            resource_id=pk,
            metadata={'version': result.get('version'), 'note': request.data.get('note') or ''},
        )
        return Response(result)

    @action(detail=True, methods=['post'])
    def publish(self, request, pk=None):
        with engine_connection() as conn:
            result = _run(
                template_service.publish_template,
                conn, pk, actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.template.publish',
            title=f'发布配置模板 {pk}',
            resource_type='netops.config.template',
            resource_id=pk,
            metadata={'version': result.get('version')},
        )
        return Response(result)

    @action(detail=False, methods=['get', 'post'], url_path='task-drafts')
    def task_draft(self, request):
        if request.method == 'GET':
            params = request.query_params
            with engine_connection() as conn:
                result = _run(
                    template_draft_ops.list_drafts,
                    conn,
                    status=params.get('status') or '',
                    template_id=params.get('template_id') or '',
                    created_by=params.get('created_by') or '',
                    page=params.get('page') or 1,
                    page_size=params.get('page_size') or 20,
                )
            return Response(result)

        self._require_job_manage(request)
        payload = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = _run(
                    template_draft_ops.create_draft,
                    conn, payload, request.user,
                    actor=request.user.username,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.config.template.task_draft',
                title='从配置模板生成任务草稿',
                error='任务草稿创建失败，请检查模板参数。',
                resource_type='netops.config.task_draft',
                resource_id=str(payload.get('template_id') or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.config.template.task_draft',
            title=f'从配置模板生成任务草稿 {payload.get("template_id", "")}',
            summary=f"草稿 {result.get('id', '')}",
            resource_type='netops.config.task_draft',
            resource_id=result.get('id', ''),
            resource_name=str(payload.get('template_id') or ''),
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(
        detail=False, methods=['get', 'delete'],
        url_path=r'task-drafts/(?P<draft_id>[^/.]+)',
    )
    def task_draft_detail(self, request, draft_id=None):
        if request.method == 'GET':
            with engine_connection() as conn:
                result = _run(template_draft_ops.get_draft, conn, draft_id)
            return Response(result)

        self._require_job_manage(request)
        try:
            with engine_connection() as conn:
                result = _run(template_draft_ops.delete_draft, conn, draft_id)
        except Exception:
            mirror_failure(
                request,
                action='netops.config.template.task_draft.delete',
                title='删除配置模板任务草稿',
                error='任务草稿删除失败。',
                resource_type='netops.config.task_draft',
                resource_id=str(draft_id or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.config.template.task_draft.delete',
            title='删除配置模板任务草稿',
            resource_type='netops.config.task_draft',
            resource_id=str(draft_id or ''),
        )
        return Response(result)

    @action(
        detail=False, methods=['post'],
        url_path=r'task-drafts/(?P<draft_id>[^/.]+)/push',
    )
    def task_draft_push(self, request, draft_id=None):
        payload = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = _run(
                    template_draft_ops.push_draft,
                    conn, draft_id, payload, actor=request.user.username,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.config.template.task_draft.push',
                title='按任务草稿下发配置',
                error='按草稿下发失败，请检查模板版本、设备与确认参数。',
                resource_type='netops.config.task_draft',
                resource_id=str(draft_id or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.config.template.task_draft.push',
            title='按任务草稿下发配置',
            summary=f"成功 {result.get('succeeded') or 0} / 失败 {result.get('failed') or 0}",
            resource_type='netops.config.task_draft',
            resource_id=str(draft_id or ''),
            resource_name=str(result.get('template_id') or ''),
            metadata={
                'devices': len(result.get('items') or []),
                'succeeded': result.get('succeeded') or 0,
                'failed': result.get('failed') or 0,
                'saved': bool(payload.get('save')),
            },
        )
        return Response(result)

    def _require_job_manage(self, request):
        from rbac.services import user_has_permissions

        if not user_has_permissions(request.user, ['netops.job.manage']):
            raise PermissionDenied('缺少 netops.job.manage 权限。')

    def _require_manage(self, request):
        from rbac.services import user_has_permissions

        if not user_has_permissions(request.user, ['netops.config.manage']):
            raise PermissionDenied('缺少 netops.config.manage 权限。')


class ConfigSearchViewSet(NetopsServiceViewSet):
    netops_module = 'config'
    rbac_permissions = {
        'query': 'netops.config.view',
        'suggestions': 'netops.config.view',
        'index_status': 'netops.config.view',
        'index_rebuild': 'netops.config.manage',
        'index_jobs': 'netops.config.manage',
        'device_matches': 'netops.config.view',
        'associations': 'netops.config.view',
        'export': 'netops.config.view',
        'compliance_rule_from_search': 'netops.config.manage',
        'recent': 'netops.config.view',
        'saved': 'netops.config.view',
        'saved_item': 'netops.config.view',
    }

    @action(detail=False, methods=['post'])
    def query(self, request):
        from rbac.services import user_has_permissions

        is_admin = bool(
            getattr(request.user, 'is_superuser', False)
            or user_has_permissions(request.user, ['netops.config.manage'])
        )
        result = _run(
            search_service.query,
            request.data,
            actor=request.user.username,
            is_admin=is_admin,
        )
        return Response(result)

    @action(detail=False, methods=['get'])
    def suggestions(self, request):
        result = _run(
            search_service.suggestions,
            str(request.query_params.get('q') or request.query_params.get('keyword') or ''),
            limit=request.query_params.get('limit') or 12,
        )
        return Response({'items': result})

    @action(detail=False, methods=['get'], url_path='index/status')
    def index_status(self, request):
        return Response(_run(search_service.status))

    @action(detail=False, methods=['post'], url_path='index/rebuild')
    def index_rebuild(self, request):
        payload = request.data
        with engine_connection() as conn:
            result = _run(
                search_service.rebuild,
                conn,
                limit=payload.get('limit') or 500,
                scope_type=str(payload.get('scope_type') or 'all'),
                scope_value=str(payload.get('scope_value') or ''),
                actor=request.user.username,
            )
        mirror_event(
            request,
            action='netops.config.search.rebuild',
            title='重建配置搜索索引',
            resource_type='netops.config.search',
            resource_id=result.get('job_id', ''),
            metadata={'indexed': result.get('indexed_snapshots', 0)},
        )
        return Response(result, status=status.HTTP_202_ACCEPTED)

    @action(detail=False, methods=['post'], url_path='export')
    def export(self, request):
        can_manage = bool(_permissions_map(request.user).get('manage'))
        result = _run(
            search_service.export_search,
            request.data or {},
            request.query_params.get('format') or 'csv',
            actor=request.user.username,
            is_admin=can_manage,
        )
        response = HttpResponse(
            result['content'], content_type=result['content_type'],
        )
        response['Content-Disposition'] = (
            f'attachment; filename="{result["filename"]}"'
        )
        return response

    @action(
        detail=False, methods=['post'], url_path='compliance-rules',
    )
    def compliance_rule_from_search(self, request):
        payload = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = _run(
                    compliance_rule_ops.create_from_search,
                    conn, payload, request.user,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.config.search.compliance_rule',
                title='从配置搜索生成合规规则',
                error='合规规则生成失败，请检查查询条件与规则参数。',
                resource_type='netops.config.compliance_rule',
                resource_id='',
            )
            raise
        mirror_event(
            request,
            action='netops.config.search.compliance_rule',
            title=f"从配置搜索生成合规规则 {payload.get('name', '')}",
            summary=f"{payload.get('rule_type', '')} · {payload.get('severity', '')}",
            resource_type='netops.config.compliance_rule',
            resource_id=result.get('id'),
            resource_name=str(payload.get('name') or ''),
            metadata={
                'rule_type': payload.get('rule_type'),
                'severity': payload.get('severity'),
                'search_type': payload.get('search_type') or 'AUTO',
            },
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'])
    def associations(self, request):
        with engine_connection() as conn:
            result = _run(
                search_service.associations, conn, request.query_params,
            )
        return Response(result)

    @action(
        detail=False, methods=['get'],
        url_path=r'devices/(?P<device_id>[^/.]+)/matches',
    )
    def device_matches(self, request, device_id=None):
        can_manage = bool(_permissions_map(request.user).get('manage'))
        result = _run(
            search_service.device_matches,
            device_id, request.query_params,
            actor=request.user.username, is_admin=can_manage,
        )
        return Response(result)

    @action(detail=False, methods=['get'], url_path='index/jobs')
    def index_jobs(self, request):
        with engine_connection() as conn:
            result = _run(
                search_service.list_index_jobs,
                conn,
                limit=request.query_params.get('limit') or 20,
            )
        return Response(result)

    @action(detail=False, methods=['get', 'delete'])
    def recent(self, request):
        with engine_connection() as conn:
            if request.method == 'DELETE':
                result = _run(
                    search_service.clear_recent, conn, request.user.username,
                )
            else:
                result = _run(
                    search_service.recent,
                    conn, request.user.username,
                    limit=request.query_params.get('limit') or 20,
                )
        return Response(result)

    @action(detail=False, methods=['get', 'post'])
    def saved(self, request):
        with engine_connection() as conn:
            if request.method == 'POST':
                result = _run(
                    search_service.create_saved,
                    conn, request.data, request.user.username,
                )
                return Response(result, status=status.HTTP_201_CREATED)
            items = _run(
                search_service.list_saved, conn, request.user.username,
            )
        return Response({'items': items, 'total': len(items)})

    @action(
        detail=False,
        methods=['put', 'delete'],
        url_path=r'saved/(?P<saved_id>[^/.]+)',
    )
    def saved_item(self, request, saved_id=None):
        with engine_connection() as conn:
            if request.method == 'DELETE':
                result = _run(
                    search_service.delete_saved,
                    conn, saved_id, request.user.username,
                )
            else:
                result = _run(
                    search_service.update_saved,
                    conn, saved_id, request.data, request.user.username,
                )
        return Response(result)


class TextfsmTemplateViewSet(NetopsServiceViewSet):
    netops_module = 'config'
    lookup_value_regex = r'[^/]+'
    rbac_permissions = {
        'list': 'netops.config.view',
        'retrieve': 'netops.config.view',
        'platforms': 'netops.config.view',
        'command_suggestions': 'netops.config.view',
        'create': 'netops.config.manage',
        'update': 'netops.config.manage',
        'partial_update': 'netops.config.manage',
        'destroy': 'netops.config.manage',
        'test': 'netops.config.manage',
        'auto_generate': 'netops.config.manage',
        'smart_parse': 'netops.config.manage',
        'action_options': 'netops.config.view',
    }

    def list(self, request):
        pagination = self.get_pagination(default_page_size=50)
        items, total = _run(
            textfsm_service.list_templates,
            request.query_params, pagination.page, pagination.page_size,
        )
        envelope = pagination.envelope(items, total)
        envelope['permissions'] = _permissions_map(request.user)
        return Response(envelope)

    def retrieve(self, request, pk=None):
        return Response(_run(textfsm_service.get_template, pk))

    def create(self, request):
        result = _run(textfsm_service.create_template, request.data)
        mirror_event(
            request,
            action='netops.config.textfsm.create',
            title=f"新增 TextFSM 模板 {request.data.get('filename', '')}",
            resource_type='netops.config.textfsm',
            resource_id=str((result.get('data') or {}).get('filename') or ''),
            resource_name=str(request.data.get('filename') or ''),
        )
        return Response(result, status=status.HTTP_201_CREATED)

    def _update(self, request, pk):
        result = _run(textfsm_service.update_template, pk, request.data)
        mirror_event(
            request,
            action='netops.config.textfsm.update',
            title=f'更新 TextFSM 模板 {pk}',
            resource_type='netops.config.textfsm',
            resource_id=pk,
            resource_name=pk,
        )
        return Response(result)

    def update(self, request, pk=None):
        return self._update(request, pk)

    def partial_update(self, request, pk=None):
        return self._update(request, pk)

    def destroy(self, request, pk=None):
        confirm = (
            request.data.get('confirm')
            or request.query_params.get('confirm')
            or ''
        )
        if str(confirm).strip() != str(pk):
            raise ValidationError(
                '删除 TextFSM 模板需要二次确认：confirm 必须与模板文件名一致。'
            )
        _run(textfsm_service.delete_template, pk)
        mirror_event(
            request,
            action='netops.config.textfsm.delete',
            title=f'删除 TextFSM 模板 {pk}',
            resource_type='netops.config.textfsm',
            resource_id=pk,
            resource_name=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['post'])
    def test(self, request):
        result = _run(
            textfsm_service.test_template,
            request.data.get('content') or '',
            request.data.get('sample_output') or request.data.get('sample') or '',
        )
        return Response(result)

    @action(detail=False, methods=['get'])
    def platforms(self, request):
        return Response({'items': _run(textfsm_service.platforms)})

    @action(detail=False, methods=['get'], url_path='command-suggestions')
    def command_suggestions(self, request):
        result = _run(
            textfsm_service.command_suggestions,
            str(request.query_params.get('platform') or ''),
            str(request.query_params.get('q') or request.query_params.get('query') or ''),
            limit=request.query_params.get('limit') or 8,
        )
        return Response({'items': result})

    @action(detail=False, methods=['post'], url_path='smart-parse')
    def smart_parse(self, request):
        return Response(_run(textfsm_service.smart_parse, request.data))

    @action(detail=False, methods=['get'], url_path='action-options')
    def action_options(self, request):
        items = _run(
            textfsm_service.action_options,
            str(request.query_params.get('platform') or ''),
        )
        return Response({'items': items})

    @action(detail=False, methods=['post'], url_path='auto-generate')
    def auto_generate(self, request):
        result = _run(
            textfsm_service.auto_generate,
            request.data.get('sample_output') or request.data.get('sample') or '',
        )
        return Response(result)