"""Wave 5 作业中心、巡检与脚本库接口。"""
from __future__ import annotations

from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsConflict, NetopsServiceViewSet, translate_engine_exception
from rbac.permissions import build_rbac_permission

from . import (
    execution_history as execution_history_ops,
    inspection_report,
    job_monitor,
    playbook_runs,
    playbooks,
    scheduled_jobs,
    scripts,
    services,
)


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except scheduled_jobs.ScheduleConflict as exc:
        raise NetopsConflict(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _has_action_permission(request, code):
    return build_rbac_permission(code)().has_permission(request, None)


def _paged(request, default_size=20):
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
    return page, max(1, min(page_size, 200))


class JobViewSet(NetopsServiceViewSet):
    netops_module = 'automation'
    rbac_permissions = {
        'list': 'netops.job.view',
        'retrieve': 'netops.job.view',
        'create': 'netops.job.manage',
        'cancel': 'netops.job.manage',
        'retry': 'netops.job.manage',
        'queue': 'netops.job.view',
        'logs': 'netops.job.view',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            services.list_jobs,
            page=page,
            page_size=page_size,
            status=request.query_params.get('status') or '',
            job_type=request.query_params.get('job_type') or '',
            q=request.query_params.get('q') or '',
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        payload = _run(services.get_job, pk)
        if not payload:
            raise NotFound('作业不存在')
        return Response(payload)

    def create(self, request):
        data = request.data or {}
        payload = _run(
            services.create_job,
            job_type=data.get('job_type'),
            task_name=data.get('task_name'),
            targets=data.get('targets'),
            created_by=request.user.get_username(),
            concurrency_limit=data.get('concurrency_limit') or 5,
            retry_limit=data.get('retry_limit') or 0,
            timeout_seconds=data.get('timeout_seconds') or 300,
            scope=data.get('scope'),
            script_id=data.get('script_id') or '',
            is_config=data.get('is_config'),
        )
        mirror_event(
            request=request,
            action='job.create',
            title=f'创建自动化作业 {payload.get("id")}',
            summary=' · '.join(filter(None, [
                str(payload.get('task_name') or ''),
                str(payload.get('job_type') or ''),
                str(payload.get('script_name') or ''),
            ])),
            resource_type='netops_job',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('task_name') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        payload = _run(
            services.cancel_job, pk, requested_by=request.user.get_username()
        )
        mirror_event(
            request=request,
            action='job.cancel',
            title=f'取消自动化作业 {pk}',
            summary=f'{payload.get("task_name") or ""}',
            resource_type='netops_job',
            resource_id=pk,
            resource_name=str(payload.get('task_name') or ''),
        )
        return Response(payload)

    @action(detail=True, methods=['post'])
    def retry(self, request, pk=None):
        payload = _run(
            services.retry_job, pk, requested_by=request.user.get_username()
        )
        mirror_event(
            request=request,
            action='job.retry',
            title=f'重试自动化作业 {pk}',
            summary=f'重新入队 {payload.get("queued") or 0} 个目标',
            resource_type='netops_job',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['get'])
    def queue(self, request, pk=None):
        return Response(_run(job_monitor.job_queue_snapshot, pk))

    @action(detail=True, methods=['get'])
    def logs(self, request, pk=None):
        payload = _run(
            job_monitor.list_job_logs,
            pk,
            target_id=request.query_params.get('target_id') or '',
            after_seq=request.query_params.get('after_seq') or 0,
            limit=request.query_params.get('limit') or job_monitor.DEFAULT_LOG_LIMIT,
            tail=str(request.query_params.get('tail') or '').lower()
            in {'1', 'true', 'yes'},
        )
        return Response(payload)


class InspectionViewSet(NetopsServiceViewSet):
    netops_module = 'automation'
    rbac_permissions = {
        'list': 'netops.inspection.view',
        'retrieve': 'netops.inspection.view',
        'compare': 'netops.inspection.view',
        'trends': 'netops.inspection.view',
        'export': 'netops.inspection.view',
        'device_history': 'netops.inspection.view',
        'schedules': 'netops.inspection.view',
        'schedule_detail': 'netops.inspection.view',
        'items': 'netops.inspection.view',
        'rules': 'netops.inspection.view',
        'rule_detail': 'netops.inspection.view',
        'execution_history': 'netops.inspection.view',
        'execution_summary': 'netops.inspection.view',
    }

    def get_permissions(self):
        action_name = getattr(self, 'action', None)
        method = getattr(self.request, 'method', 'GET')
        manage_actions = {'run', 'item_detail'}
        if action_name in manage_actions:
            return [IsAuthenticated(), build_rbac_permission('netops.inspection.manage')()]
        if action_name == 'schedules' and method == 'POST':
            return [IsAuthenticated(), build_rbac_permission('netops.inspection.manage')()]
        if action_name == 'schedule_detail' and method != 'GET':
            return [IsAuthenticated(), build_rbac_permission('netops.inspection.manage')()]
        if action_name == 'items' and method == 'POST':
            return [IsAuthenticated(), build_rbac_permission('netops.inspection.manage')()]
        if action_name == 'rules' and method != 'GET':
            return [IsAuthenticated(), build_rbac_permission('netops.inspection.manage')()]
        if action_name == 'rule_detail' and method != 'GET':
            return [IsAuthenticated(), build_rbac_permission('netops.inspection.manage')()]
        return super().get_permissions()

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            services.list_inspection_runs, page=page, page_size=page_size
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        payload = _run(services.get_inspection_run, pk)
        if not payload:
            raise NotFound('巡检记录不存在')
        return Response(payload)

    @action(detail=True, methods=['get'])
    def compare(self, request, pk=None):
        other_run_id = request.query_params.get('other_run_id') or ''
        if not other_run_id:
            raise ValidationError('缺少 other_run_id')
        payload = _run(services.compare_inspection_runs, pk, other_run_id)
        return Response(payload)

    @action(detail=False, methods=['get'])
    def trends(self, request):
        payload = _run(
            services.list_inspection_trends,
            days=request.query_params.get('days') or 30,
        )
        return Response(payload)

    @action(detail=True, methods=['get'])
    def export(self, request, pk=None):
        fmt = str(request.query_params.get('format') or 'xlsx').strip().lower()
        payload = _run(
            inspection_report.export_inspection_report,
            pk,
            fmt,
            customer_name=request.query_params.get('customer_name') or '',
            engineer_name=request.query_params.get('engineer_name') or '',
        )
        response = HttpResponse(
            payload['content'], content_type=payload['content_type']
        )
        response['Content-Disposition'] = (
            f'attachment; filename="{payload["filename"]}"'
        )
        response['Cache-Control'] = 'no-store'
        return response

    @action(detail=False, methods=['get'], url_path=r'devices/(?P<device_id>[^/.]+)/history')
    def device_history(self, request, device_id=None):
        try:
            limit = int(request.query_params.get('limit') or 10)
        except (TypeError, ValueError):
            raise ValidationError('limit 必须是整数')
        payload = _run(
            services.list_device_inspection_history, device_id, limit=limit
        )
        return Response({'items': payload, 'total': len(payload)})

    def _history_scope(self, request):
        """把当前账号的权限翻译成跨来源可见范围。

        巡检记录所有持有 ``netops.inspection.view`` 的账号都可见；Playbook
        执行记录需要额外的 ``netops.playbook.view``；配置备份属于管理员
        运维面，只有网络运维管理员能看到。
        """
        include_playbooks = _has_action_permission(request, 'netops.playbook.view')
        include_backup_runs = include_playbooks and _is_netops_admin(request.user)
        return {
            'user': self.netops_user(),
            'include_playbooks': include_playbooks,
            'include_backup_runs': include_backup_runs,
        }

    @action(detail=False, methods=['get'], url_path='execution-history')
    def execution_history(self, request):
        payload = _run(
            execution_history_ops.list_execution_history,
            page=request.query_params.get('page') or 1,
            page_size=(
                request.query_params.get('page_size')
                or request.query_params.get('limit')
                or execution_history_ops.DEFAULT_PAGE_SIZE
            ),
            trigger_type=request.query_params.get('trigger_type') or 'all',
            query=request.query_params.get('query') or request.query_params.get('q') or '',
            **self._history_scope(request),
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='execution-summary')
    def execution_summary(self, request):
        payload = _run(
            execution_history_ops.execution_summary,
            window_hours=request.query_params.get('window_hours') or 24,
            **self._history_scope(request),
        )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def run(self, request):
        data = request.data or {}
        payload = _run(
            services.trigger_inspection,
            scope_type=data.get('scope_type') or 'all',
            scope_filter=data.get('scope_filter') or '',
            check_items=data.get('check_items'),
            use_admin_creds=data.get('use_admin_creds') or False,
            created_by=request.user.get_username(),
        )
        mirror_event(
            request=request,
            action='inspection.run',
            title=f'执行巡检 {payload.get("run_id")}',
            summary=(
                f'设备 {payload.get("total_devices") or 0} 台，'
                f'异常 {payload.get("critical_count") or 0} 台'
            ),
            resource_type='netops_inspection',
            resource_id=str(payload.get('run_id') or ''),
        )
        return Response({'success': True, 'data': payload, 'message': '巡检完成'})

    @action(detail=False, methods=['get', 'post'], url_path='schedules')
    def schedules(self, request):
        if request.method == 'GET':
            page, page_size = _paged(request, default_size=100)
            payload = _run(
                services.list_inspection_schedules, page=page, page_size=page_size
            )
            return Response(payload)
        payload = _run(
            services.create_inspection_schedule,
            request.data or {},
            created_by=request.user.get_username(),
        )
        mirror_event(
            request=request,
            action='inspection.schedule.create',
            title=f'创建巡检计划 {payload.get("name")}',
            summary=str(payload.get('cron_expr') or payload.get('scheduled_at') or ''),
            resource_type='netops_inspection_schedule',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('name') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(
        detail=False,
        methods=['get', 'put', 'patch', 'delete'],
        url_path=r'schedules/(?P<schedule_id>[^/.]+)',
    )
    def schedule_detail(self, request, schedule_id=None):
        if request.method == 'GET':
            payload = _run(services.get_inspection_schedule, schedule_id)
            if not payload:
                raise NotFound('巡检计划不存在')
            return Response(payload)
        if request.method == 'DELETE':
            payload = _run(services.delete_inspection_schedule, schedule_id)
        else:
            payload = _run(
                services.update_inspection_schedule, schedule_id, request.data or {}
            )
        mirror_event(
            request=request,
            action=f'inspection.schedule.{request.method.lower()}',
            title=f'更新巡检计划 {schedule_id}',
            resource_type='netops_inspection_schedule',
            resource_id=schedule_id,
            resource_name=str(payload.get('name') or ''),
        )
        return Response(payload)

    @action(detail=False, methods=['get', 'post'], url_path='items')
    def items(self, request):
        if request.method == 'GET':
            try:
                page = int(request.query_params.get('page') or 1)
            except (TypeError, ValueError):
                page = 1
            try:
                page_size = int(request.query_params.get('page_size') or 20)
            except (TypeError, ValueError):
                page_size = 20
            payload = _run(
                services.list_inspection_items,
                q=request.query_params.get('q') or '',
                category=request.query_params.get('category') or '',
                method=request.query_params.get('method') or '',
                vendor=request.query_params.get('vendor') or '',
                page=max(1, page),
                page_size=page_size,
            )
            if isinstance(payload, list):
                payload = {
                    'items': payload,
                    'total': len(payload),
                    'page': 1,
                    'page_size': len(payload),
                    'total_pages': 1,
                }
            return Response(payload)
        payload = _run(services.create_inspection_item, request.data or {})
        mirror_event(
            request=request,
            action='inspection.item.create',
            title=f'创建检查项 {payload.get("name")}',
            resource_type='netops_inspection_item',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('name') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(
        detail=False,
        methods=['put', 'patch', 'delete'],
        url_path=r'items/(?P<item_id>[^/.]+)',
    )
    def item_detail(self, request, item_id=None):
        if request.method == 'DELETE':
            payload = _run(services.delete_inspection_item, item_id)
        else:
            payload = _run(
                services.update_inspection_item, item_id, request.data or {}
            )
        mirror_event(
            request=request,
            action=f'inspection.item.{request.method.lower()}',
            title=f'更新检查项 {item_id}',
            resource_type='netops_inspection_item',
            resource_id=item_id,
            resource_name=str(payload.get('name') or ''),
        )
        return Response(payload)

    @action(detail=False, methods=['get', 'post'], url_path='rules')
    def rules(self, request):
        if request.method == 'GET':
            page, page_size = _paged(request)
            payload = _run(
                services.list_inspection_rules,
                q=request.query_params.get('q') or '',
                severity=request.query_params.get('severity') or '',
                enabled=request.query_params.get('enabled'),
                page=page,
                page_size=page_size,
            )
            return Response(payload)
        payload = _run(services.create_inspection_rule, request.data or {})
        mirror_event(
            request=request,
            action='inspection.rule.create',
            title=f'创建关联规则 {payload.get("name_zh")}',
            summary=str(payload.get('severity') or ''),
            resource_type='netops_inspection_rule',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('name_zh') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(
        detail=False,
        methods=['get', 'put', 'patch', 'delete'],
        url_path=r'rules/(?P<rule_id>[^/.]+)',
    )
    def rule_detail(self, request, rule_id=None):
        if request.method == 'GET':
            return Response(_run(services.get_inspection_rule, rule_id))
        if request.method == 'DELETE':
            payload = _run(services.delete_inspection_rule, rule_id)
        else:
            payload = _run(
                services.update_inspection_rule, rule_id, request.data or {}
            )
        action_label = {'DELETE': '删除', 'POST': '创建'}.get(request.method, '更新')
        mirror_event(
            request=request,
            action=f'inspection.rule.{request.method.lower()}',
            title=f'{action_label}关联规则 {rule_id}',
            summary=str(payload.get('name_zh') or ''),
            resource_type='netops_inspection_rule',
            resource_id=str(rule_id),
            resource_name=str(payload.get('name_zh') or ''),
        )
        return Response(payload)


def _is_netops_admin(user):
    from rbac.services import user_has_permissions

    return bool(
        getattr(user, 'is_superuser', False)
        or user_has_permissions(user, ['netops.admin'])
    )


class ScriptViewSet(NetopsServiceViewSet):
    """脚本库：草稿编辑、独立审批、发布与删除。"""

    netops_module = 'automation'
    rbac_permissions = {
        'list': 'netops.script.view',
        'retrieve': 'netops.script.view',
        'summary': 'netops.script.view',
        'validate': 'netops.script.manage',
        'approvers': 'netops.script.manage',
        'create': 'netops.script.manage',
        'update': 'netops.script.manage',
        'partial_update': 'netops.script.manage',
        'destroy': 'netops.script.manage',
        'review': 'netops.script.approve',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            scripts.list_scripts,
            q=request.query_params.get('q') or '',
            platform=request.query_params.get('platform') or '',
            category=request.query_params.get('category') or '',
            script_type=request.query_params.get('script_type') or '',
            status=request.query_params.get('status') or '',
            domain=request.query_params.get('domain') or '',
            page=page,
            page_size=page_size,
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        return Response(_run(scripts.get_script, pk))

    def create(self, request):
        actor = self.netops_user()
        payload = _run(scripts.create_script, request.data or {}, actor=actor)
        mirror_event(
            request=request,
            action='script.create',
            title=f'创建脚本 {payload.get("id")}',
            summary=str((request.data or {}).get('name') or ''),
            resource_type='netops_script',
            resource_id=str(payload.get('id') or ''),
            resource_name=str((request.data or {}).get('name') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        return self._write(request, pk, partial=False)

    def partial_update(self, request, pk=None):
        return self._write(request, pk, partial=True)

    def _write(self, request, pk, *, partial):
        actor = self.netops_user()
        payload = _run(
            scripts.update_script,
            pk,
            request.data or {},
            actor=actor,
            can_admin=_is_netops_admin(request.user),
        )
        mirror_event(
            request=request,
            action=f'script.{payload.get("action") or "update"}',
            title=f'更新脚本 {pk}',
            summary=str((request.data or {}).get('name') or ''),
            resource_type='netops_script',
            resource_id=str(pk),
            resource_name=str((request.data or {}).get('name') or ''),
        )
        return Response(payload)

    def destroy(self, request, pk=None):
        payload = _run(
            scripts.delete_script,
            pk,
            can_admin=_is_netops_admin(request.user),
        )
        mirror_event(
            request=request,
            action='script.delete',
            title=f'删除脚本 {pk}',
            resource_name=str(payload.get('name') or ''),
            resource_type='netops_script',
            resource_id=str(pk),
            severity='warning',
        )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def summary(self, request):
        return Response(_run(scripts.summary))

    @action(detail=False, methods=['post'])
    def validate(self, request):
        return Response(_run(scripts.validate_script, request.data or {}))

    @action(detail=False, methods=['get'])
    def approvers(self, request):
        return Response(_run(scripts.list_approvers))

    @action(detail=True, methods=['post'])
    def review(self, request, pk=None):
        actor = self.netops_user()
        payload = _run(
            scripts.review_script,
            pk,
            request.data or {},
            actor=actor,
            can_admin=_is_netops_admin(request.user),
        )
        action = payload.get('action') or 'review'
        mirror_event(
            request=request,
            action=f'script.{action}',
            title=f'{payload.get("status")} 脚本 {pk}',
            summary=str((request.data or {}).get('reason') or ''),
            resource_type='netops_script',
            resource_id=str(pk),
            severity='warning' if action == 'reject' else 'info',
        )
        return Response(payload)


def _ensure_action_permission(request, code):
    if not build_rbac_permission(code)().has_permission(request, None):
        raise PermissionDenied('没有执行该网络运维操作的权限。')


class PlaybookViewSet(NetopsServiceViewSet):
    """剧本族、场景模板与版本治理（不含设备执行）。"""

    netops_module = 'automation'
    rbac_permissions = {
        'list': 'netops.playbook.view',
        'platforms': 'netops.playbook.view',
        'scenarios': 'netops.playbook.view',
        'versions': 'netops.playbook.view',
        'rollback': 'netops.playbook.approve',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            playbooks.list_playbook_families,
            q=request.query_params.get('q') or '',
            page=page,
            page_size=page_size,
        )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def platforms(self, request):
        return Response(_run(playbooks.list_platforms))

    @action(detail=False, methods=['get', 'post'], url_path='scenarios')
    def scenarios(self, request):
        actor = self.netops_user()
        if request.method == 'POST':
            _ensure_action_permission(request, 'netops.playbook.manage')
            payload = _run(playbooks.create_custom_scenario, request.data or {}, user=actor)
            mirror_event(
                request=request,
                action='playbook.scenario.create',
                title=f'创建 Playbook 场景 {payload.get("name")}',
                resource_type='netops_playbook_scenario',
                resource_id=str(payload.get('id') or ''),
                resource_name=str(payload.get('name') or ''),
            )
            return Response(payload, status=status.HTTP_201_CREATED)
        return Response(_run(playbooks.list_scenarios, actor))

    @action(detail=True, methods=['get', 'post'], url_path='versions')
    def versions(self, request, pk=None):
        actor = self.netops_user()
        if request.method == 'POST':
            _ensure_action_permission(request, 'netops.playbook.manage')
            payload = _run(
                playbooks.create_version, pk, request.data or {}, user=actor
            )
            mirror_event(
                request=request,
                action='playbook.version.create',
                title=f'创建 Playbook 版本 {payload.get("name")}',
                resource_type='netops_playbook_version',
                resource_id=str(payload.get('id') or ''),
                resource_name=str(payload.get('name') or ''),
                metadata={'playbook_id': pk},
            )
            return Response(payload, status=status.HTTP_201_CREATED)
        include_snapshots = str(request.query_params.get('include_snapshots') or '').lower() in {
            '1', 'true', 'yes',
        }
        return Response(_run(
            playbooks.list_versions, pk, user=actor,
            include_snapshots=include_snapshots,
        ))

    @action(detail=True, methods=['post'])
    def rollback(self, request, pk=None):
        data = request.data or {}
        version_id = str(data.get('version_id') or '').strip()
        if not version_id:
            raise ValidationError('请选择要回滚到的版本')
        actor = self.netops_user()
        payload = _run(
            playbooks.rollback_version, pk, version_id, user=actor
        )
        mirror_event(
            request=request,
            action='playbook.version.rollback',
            title=f'回滚 Playbook 版本 {pk}',
            resource_type='netops_playbook_version',
            resource_id=version_id,
            resource_name=str(payload.get('name') or ''),
            severity='warning',
            metadata={'playbook_id': pk},
        )
        return Response(payload)


class PlaybookVersionViewSet(NetopsServiceViewSet):
    """单个 Playbook 版本的详情、草稿更新与生命周期流转。"""

    netops_module = 'automation'
    rbac_permissions = {
        'retrieve': 'netops.playbook.view',
        'update': 'netops.playbook.manage',
        'partial_update': 'netops.playbook.manage',
        'validate': 'netops.playbook.manage',
        'submit': 'netops.playbook.manage',
        'approve': 'netops.playbook.approve',
        'publish': 'netops.playbook.approve',
    }

    def retrieve(self, request, pk=None):
        return Response(_run(playbooks.get_version, pk, user=self.netops_user()))

    def update(self, request, pk=None):
        payload = _run(
            playbooks.update_version, pk, request.data or {}, user=self.netops_user()
        )
        mirror_event(
            request=request,
            action='playbook.version.update',
            title=f'更新 Playbook 版本 {pk}',
            resource_type='netops_playbook_version',
            resource_id=str(pk),
            resource_name=str(payload.get('name') or ''),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk)

    @action(detail=True, methods=['post'])
    def validate(self, request, pk=None):
        payload = _run(playbooks.validate_version, pk, user=self.netops_user())
        return Response(payload)

    def _transition(self, request, pk, action_name, method):
        payload = _run(method, pk, user=self.netops_user())
        mirror_event(
            request=request,
            action=f'playbook.version.{action_name}',
            title=f'{action_name} Playbook 版本 {pk}',
            resource_type='netops_playbook_version',
            resource_id=str(pk),
            resource_name=str(payload.get('name') or ''),
        )
        return Response(payload)

    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        return self._transition(request, pk, 'submit', playbooks.submit_version)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        return self._transition(request, pk, 'approve', playbooks.approve_version)

    @action(detail=True, methods=['post'])
    def publish(self, request, pk=None):
        return self._transition(request, pk, 'publish', playbooks.publish_version)


class PlaybookExecutionViewSet(NetopsServiceViewSet):
    """Playbook 实时执行记录、启动与取消。"""

    netops_module = 'automation'
    rbac_permissions = {
        'list': 'netops.playbook.view',
        'retrieve': 'netops.playbook.view',
        'create': 'netops.playbook.execute',
        'cancel': 'netops.playbook.execute',
        'approvals': 'netops.playbook.view',
        'approve': 'netops.playbook.approve',
        'reject': 'netops.playbook.approve',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            playbook_runs.list_executions,
            user=self.netops_user(),
            page=page,
            page_size=page_size,
            status=request.query_params.get('status') or '',
            q=request.query_params.get('q') or '',
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        payload = _run(playbook_runs.get_execution, pk, user=self.netops_user())
        if not payload:
            raise NotFound('Playbook 执行记录不存在')
        return Response(payload)

    def create(self, request):
        actor = self.netops_user()
        payload = _run(
            playbook_runs.create_execution,
            request.data or {},
            user=actor,
            request_user=request.user,
        )
        awaiting = payload.get('status') == 'awaiting_approval'
        mirror_event(
            request=request,
            action='playbook.execute.submit' if awaiting else 'playbook.execute.start',
            title=(
                f"提交 Playbook 执行审批：{payload.get('scenario_name')}"
                if awaiting else
                f"启动 Playbook：{payload.get('scenario_name')}"
            ),
            summary=f"{len(payload.get('device_ids') or [])} 台设备"
                    + ('（预演）' if payload.get('dry_run') else '')
                    + (f"，待审批 {payload.get('approval_pending') or 0} 项" if awaiting else '')
                    + (
                        f"，变更单 {payload.get('change_order_number')}"
                        if payload.get('change_order_number') else ''
                    ),
            resource_type='netops_playbook_execution',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('scenario_name') or ''),
            severity='info' if payload.get('dry_run') else 'warning',
            metadata={
                'scenario_id': payload.get('scenario_id'),
                'platform': payload.get('platform'),
                'device_count': len(payload.get('device_ids') or []),
                'dry_run': payload.get('dry_run'),
                'approval_count': payload.get('approval_total') or 0,
                'change_order_id': payload.get('change_order_id') or '',
                'change_order_number': payload.get('change_order_number') or '',
                'mfa_verified_at': payload.get('mfa_verified_at') or '',
                'command_check_checked': bool((payload.get('command_check') or {}).get('checked')),
                'command_check_matched': (payload.get('command_check') or {}).get('matched'),
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        payload = _run(playbook_runs.cancel_execution, pk, user=self.netops_user())
        mirror_event(
            request=request,
            action='playbook.execute.cancel',
            title=f"取消 Playbook 执行：{payload.get('scenario_name')}",
            resource_type='netops_playbook_execution',
            resource_id=str(payload.get('id') or pk),
            resource_name=str(payload.get('scenario_name') or ''),
            severity='warning',
        )
        return Response(payload)

    @action(detail=True, methods=['get'])
    def approvals(self, request, pk=None):
        items = _run(
            playbook_runs.list_execution_approvals, pk, user=self.netops_user()
        )
        return Response({'items': items})

    def _decide_approval(self, request, pk, approval_id, decision):
        approval_id = str(approval_id or '').strip()
        if not approval_id:
            raise ValidationError('缺少审批记录 ID。')
        reason = str((request.data or {}).get('reason') or '')
        payload = _run(
            playbook_runs.decide_execution_approval,
            pk,
            approval_id,
            decision,
            user=self.netops_user(),
            reason=reason,
        )
        approval = payload.get('approval') or {}
        verb = '批准' if decision == 'APPROVED' else '驳回'
        mirror_event(
            request=request,
            action='playbook.execute.approve' if decision == 'APPROVED'
            else 'playbook.execute.reject',
            title=f"{verb} Playbook 执行：{payload.get('scenario_name')}",
            summary=(
                f"审批门禁 {approval.get('title') or approval_id}"
                f" → {approval.get('status') or decision}"
                + (f"；执行已启动" if payload.get('execution_started') else '')
            ),
            detail=reason,
            resource_type='netops_playbook_execution',
            resource_id=str(pk),
            resource_name=str(payload.get('scenario_name') or ''),
            severity='warning',
            metadata={
                'approval_id': approval_id,
                'step_path': approval.get('step_path'),
                'decision': decision,
                'execution_status': payload.get('status'),
                'execution_started': payload.get('execution_started'),
                'execution_start_error': payload.get('execution_start_error') or '',
            },
        )
        return Response(payload)

    @action(
        detail=True,
        methods=['post'],
        url_path=r'approvals/(?P<approval_id>[^/.]+)/approve',
    )
    def approve(self, request, pk=None, approval_id=None):
        return self._decide_approval(request, pk, approval_id, 'APPROVED')

    @action(
        detail=True,
        methods=['post'],
        url_path=r'approvals/(?P<approval_id>[^/.]+)/reject',
    )
    def reject(self, request, pk=None, approval_id=None):
        return self._decide_approval(request, pk, approval_id, 'REJECTED')


class ScheduledJobViewSet(NetopsServiceViewSet):
    """定时作业：有界授权、审批、执行历史与未来排班。"""

    netops_module = 'automation'
    rbac_permissions = {
        'list': 'netops.job.view',
        'retrieve': 'netops.job.view',
        'summary': 'netops.job.view',
        'runs': 'netops.job.view',
        'cron_preview': 'netops.job.view',
        'future': 'netops.job.view',
        'create': 'netops.job.manage',
        'update': 'netops.job.manage',
        'partial_update': 'netops.job.manage',
        'destroy': 'netops.job.manage',
        'toggle': 'netops.job.manage',
        'resolve_run': 'netops.job.manage',
        'approvers': 'netops.job.manage',
        'approval_request': 'netops.job.manage',
        'approval_verify': 'netops.job.manage',
    }

    def _filters(self, request):
        enabled = request.query_params.get('enabled')
        if enabled in ('', None):
            enabled_value = None
        elif str(enabled).lower() in {'1', 'true', 'yes'}:
            enabled_value = True
        elif str(enabled).lower() in {'0', 'false', 'no'}:
            enabled_value = False
        else:
            raise ValidationError('enabled 只能是 0 或 1')
        return {
            'job_type': request.query_params.get('job_type') or '',
            'status': request.query_params.get('status') or '',
            'action_type': request.query_params.get('action_type') or '',
            'keyword': request.query_params.get('keyword') or request.query_params.get('q') or '',
            'enabled': enabled_value,
        }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            scheduled_jobs.list_jobs,
            user=self.netops_user(),
            page=page,
            page_size=page_size,
            **self._filters(request),
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        return Response(_run(scheduled_jobs.get_job, pk, self.netops_user()))

    @action(detail=False, methods=['get'])
    def summary(self, request):
        return Response(_run(scheduled_jobs.summary, user=self.netops_user()))

    @action(detail=False, methods=['get'], url_path='cron-preview')
    def cron_preview(self, request):
        expression = request.query_params.get('cron_expr') or ''
        count = request.query_params.get('count') or 10
        return Response(_run(scheduled_jobs.cron_preview, expression, count))

    @action(detail=False, methods=['get'])
    def future(self, request):
        page, page_size = _paged(request)
        return Response(_run(
            scheduled_jobs.upcoming_runs,
            user=self.netops_user(),
            time_range=request.query_params.get('time_range') or '1d',
            start_time=request.query_params.get('start_time') or '',
            end_time=request.query_params.get('end_time') or '',
            query=request.query_params.get('query') or '',
            page=page,
            page_size=page_size,
        ))

    @action(detail=False, methods=['get'])
    def approvers(self, request):
        return Response(
            {'items': _run(scheduled_jobs.approvers, self.netops_user())}
        )

    @action(detail=True, methods=['get'])
    def runs(self, request, pk=None):
        page, page_size = _paged(request)
        return Response(_run(
            scheduled_jobs.list_runs,
            pk,
            self.netops_user(),
            page=page,
            page_size=page_size,
        ))

    @action(
        detail=True,
        methods=['post'],
        url_path=r'runs/(?P<run_id>[^/.]+)/resolve',
    )
    def resolve_run(self, request, pk=None, run_id=None):
        payload = _run(
            scheduled_jobs.resolve_run,
            pk,
            run_id,
            request.data or {},
            self.netops_user(),
        )
        mirror_event(
            request=request,
            action='scheduled_job.run.resolve',
            title=f'人工核实计划作业运行 {run_id}',
            summary=str((request.data or {}).get('outcome') or ''),
            resource_type='netops_scheduled_job',
            resource_id=str(pk),
            severity='warning',
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='approval-request')
    def approval_request(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        operation = str(data.get('operation') or 'CREATE').upper()
        job_id = str(data.get('job_id') or '').strip()
        payload = _run(
            scheduled_jobs.request_approval,
            data,
            self.netops_user(),
            operation=operation,
            job_id=job_id,
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='approval-verify')
    def approval_verify(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        operation = str(data.get('operation') or 'CREATE').upper()
        job_id = str(data.get('job_id') or '').strip()
        payload = _run(
            scheduled_jobs.verify_approval,
            data,
            self.netops_user(),
            operation=operation,
            job_id=job_id,
        )
        return Response(payload)

    def create(self, request):
        payload = _run(
            scheduled_jobs.create_job, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='scheduled_job.create',
            title=f'创建计划作业 {payload.get("id")}',
            summary=str((request.data or {}).get('name') or ''),
            resource_type='netops_scheduled_job',
            resource_id=str(payload.get('id') or ''),
            resource_name=str((request.data or {}).get('name') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = _run(
            scheduled_jobs.update_job, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='scheduled_job.update',
            title=f'更新计划作业 {pk}',
            summary=str((request.data or {}).get('name') or ''),
            resource_type='netops_scheduled_job',
            resource_id=str(pk),
            resource_name=str((request.data or {}).get('name') or ''),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        data = dict(request.data or {}) if isinstance(request.data, dict) else {}
        data.setdefault('approval_token', request.query_params.get('approval_token') or '')
        data.setdefault('approval_code', request.query_params.get('approval_code') or '')
        payload = _run(
            scheduled_jobs.delete_job, pk, data, self.netops_user()
        )
        mirror_event(
            request=request,
            action='scheduled_job.delete',
            title=f'删除计划作业 {pk}',
            resource_type='netops_scheduled_job',
            resource_id=str(pk),
            severity='warning',
        )
        return Response(payload)

    @action(detail=True, methods=['post'])
    def toggle(self, request, pk=None):
        payload = _run(
            scheduled_jobs.toggle_job, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='scheduled_job.enable' if payload.get('enabled') else 'scheduled_job.disable',
            title=f'{"启用" if payload.get("enabled") else "停用"}计划作业 {pk}',
            resource_type='netops_scheduled_job',
            resource_id=str(pk),
            severity='warning',
        )
        return Response(payload)
