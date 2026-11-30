"""Wave 5 作业中心、巡检与脚本库接口。"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception
from rbac.permissions import build_rbac_permission

from . import scripts, services


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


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
        )
        mirror_event(
            request=request,
            action='job.create',
            title=f'创建自动化作业 {payload.get("id")}',
            summary=f'{payload.get("task_name")} · {payload.get("job_type")}',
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


class InspectionViewSet(NetopsServiceViewSet):
    netops_module = 'automation'
    rbac_permissions = {
        'list': 'netops.inspection.view',
        'retrieve': 'netops.inspection.view',
        'compare': 'netops.inspection.view',
        'device_history': 'netops.inspection.view',
        'schedules': 'netops.inspection.view',
        'schedule_detail': 'netops.inspection.view',
        'items': 'netops.inspection.view',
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
