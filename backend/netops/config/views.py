"""配置快照、备份运行与备份策略的 DRF 接口（Wave 1）。"""
from __future__ import annotations

import re

from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, NetopsServiceViewSet, translate_engine_exception

from . import backup_stats, coverage, global_vars, retention_ops, schedule_ops, service
from .runner import cancel_backup_run, enqueue_backup_run, new_run_id

POLICY_FIELDS = (
    'name', 'description', 'enabled', 'cron_expr', 'timezone', 'priority',
    'scope', 'config_types', 'change_only', 'retention_days',
    'max_versions_per_device', 'concurrency', 'retry_count', 'timeout_seconds',
    'collect_startup_config',
)


def _policy_payload(data):
    return {key: data[key] for key in POLICY_FIELDS if key in data}


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _require_config_manage(request):
    from rbac.services import user_has_permissions

    if not user_has_permissions(request.user, ['netops.config.manage']):
        raise PermissionDenied('没有管理全局变量的权限。')


def _policy_service():
    from netops.engine.services import config_backup_policy_service

    return config_backup_policy_service


def _safe_filename(hostname, timestamp, config_type='running'):
    base = str(hostname or 'device').strip() or 'device'
    base = re.sub(r'[^A-Za-z0-9._-]+', '_', base)
    stamp = re.sub(r'[^0-9A-Za-z]+', '', str(timestamp or '')) or 'snapshot'
    return f'{base}_{stamp}_{config_type or "running"}.cfg'


class ConfigSnapshotViewSet(NetopsServiceViewSet):
    netops_module = 'config'
    rbac_permissions = {
        'list': 'netops.config.view',
        'retrieve': 'netops.config.view',
        'content': 'netops.config.view',
        'download': 'netops.config.view',
        'destroy': 'netops.config.manage',
    }

    def list(self, request):
        pagination = self.get_pagination(default_page_size=20)
        with engine_connection() as conn:
            items, total = service.list_snapshots(
                conn, request.query_params, pagination.limit, pagination.offset,
            )
        return pagination.response(items, total)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            snapshot = service.get_snapshot(conn, pk)
        if not snapshot:
            raise NotFound('配置快照不存在。')
        snapshot.pop('content', None)
        return Response(snapshot)

    def _content(self, pk):
        with engine_connection() as conn:
            snapshot = service.get_snapshot(conn, pk)
            if not snapshot:
                raise NotFound('配置快照不存在。')
            try:
                content = service.snapshot_content(snapshot)
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        return snapshot, content

    @action(detail=True, methods=['get'])
    def content(self, request, pk=None):
        snapshot, content = self._content(pk)
        return Response({
            'id': snapshot['id'],
            'hostname': snapshot.get('hostname') or '',
            'config_type': snapshot.get('config_type') or 'running',
            'timestamp': snapshot.get('timestamp') or '',
            'content': content,
        })

    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        snapshot, content = self._content(pk)
        response = HttpResponse(
            content, content_type='text/plain; charset=utf-8',
        )
        filename = _safe_filename(
            snapshot.get('hostname'), snapshot.get('timestamp'),
            snapshot.get('config_type'),
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            deleted = service.delete_snapshot(conn, pk)
        if not deleted:
            raise NotFound('配置快照不存在。')
        mirror_event(
            request,
            action='netops.config.snapshot.delete',
            title=f'删除配置快照 {pk}',
            resource_type='netops.config.snapshot',
            resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConfigBackupRunViewSet(NetopsServiceViewSet):
    netops_module = 'config'
    rbac_permissions = {
        'list': 'netops.config.view',
        'retrieve': 'netops.config.view',
        'cancel': 'netops.config.backup',
    }

    def list(self, request):
        pagination = self.get_pagination(default_page_size=20)
        with engine_connection() as conn:
            items, total = service.list_runs(
                conn, request.query_params, pagination.limit, pagination.offset,
            )
        return pagination.response(items, total)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            run = service.get_run(conn, pk)
        if not run:
            raise NotFound('备份运行记录不存在。')
        return Response(run)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        try:
            with engine_connection() as conn:
                result = cancel_backup_run(conn, pk, actor=request.user.username)
        except Exception as exc:  # noqa: BLE001 - 统一映射为 DRF 异常
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.config.backup.cancel',
            title=f'取消配置备份 {pk}',
            resource_type='netops.config.run',
            resource_id=pk,
            metadata={'status': result.get('status')},
        )
        return Response(result)


class ConfigBackupPolicyViewSet(NetopsServiceViewSet):
    netops_module = 'config'
    rbac_permissions = {
        'list': 'netops.config.view',
        'retrieve': 'netops.config.view',
        'preview': 'netops.config.view',
        'preview_draft': 'netops.config.view',
        'create': 'netops.config.manage',
        'update': 'netops.config.manage',
        'partial_update': 'netops.config.manage',
        'destroy': 'netops.config.manage',
        'run': 'netops.config.backup',
    }

    def list(self, request):
        pagination = self.get_pagination(default_page_size=20)
        with engine_connection() as conn:
            try:
                data = _policy_service().list_policies(
                    conn,
                    search=str(request.query_params.get('search') or ''),
                    page=pagination.page,
                    page_size=pagination.page_size,
                )
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        return Response(data)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            policy = _policy_service().get_policy(conn, pk)
        if not policy:
            raise NotFound('备份策略不存在。')
        return Response(policy)

    def create(self, request):
        payload = _policy_payload(request.data)
        if not str(payload.get('name') or '').strip():
            raise ValidationError('策略名称不能为空。')
        with engine_connection() as conn:
            try:
                policy = _policy_service().create_policy(
                    conn, payload, actor=request.user.username,
                )
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.config.policy.create',
            title=f'新增备份策略 {policy.get("name")}',
            resource_type='netops.config.policy',
            resource_id=policy.get('id', ''),
            resource_name=policy.get('name', ''),
        )
        return Response(policy, status=status.HTTP_201_CREATED)

    def _update(self, request, pk):
        payload = _policy_payload(request.data)
        with engine_connection() as conn:
            try:
                policy = _policy_service().update_policy(
                    conn, pk, payload, actor=request.user.username,
                )
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        if not policy:
            raise NotFound('备份策略不存在。')
        mirror_event(
            request,
            action='netops.config.policy.update',
            title=f'更新备份策略 {policy.get("name")}',
            resource_type='netops.config.policy',
            resource_id=pk,
            resource_name=policy.get('name', ''),
        )
        return Response(policy)

    def update(self, request, pk=None):
        return self._update(request, pk)

    def partial_update(self, request, pk=None):
        return self._update(request, pk)

    def destroy(self, request, pk=None):
        if pk == 'backup-policy-default':
            raise ValidationError('默认备份策略不能删除，可停用或修改调度。')
        with engine_connection() as conn:
            try:
                deleted = _policy_service().delete_policy(conn, pk)
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        if not deleted:
            raise NotFound('备份策略不存在。')
        mirror_event(
            request,
            action='netops.config.policy.delete',
            title=f'删除备份策略 {pk}',
            resource_type='netops.config.policy',
            resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _preview(self, policy, request):
        pagination = self.get_pagination(default_page_size=20)
        with engine_connection() as conn:
            try:
                data = _policy_service().preview_policy(
                    conn,
                    policy,
                    search=str(request.query_params.get('search') or ''),
                    page=pagination.page,
                    page_size=pagination.page_size,
                )
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        return Response(data)

    @action(detail=True, methods=['get'])
    def preview(self, request, pk=None):
        with engine_connection() as conn:
            policy = _policy_service().get_policy(conn, pk)
        if not policy:
            raise NotFound('备份策略不存在。')
        return self._preview(policy, request)

    @action(detail=False, methods=['post'], url_path='preview-draft')
    def preview_draft(self, request):
        payload = _policy_payload(request.data)
        payload.setdefault('name', 'draft')
        return self._preview({**payload, 'scope': payload.get('scope') or {}}, request)

    @action(detail=True, methods=['post'])
    def run(self, request, pk=None):
        with engine_connection() as conn:
            policy = _policy_service().get_policy(conn, pk)
        if not policy:
            raise NotFound('备份策略不存在。')
        run_id = new_run_id()
        enqueue_backup_run(run_id, policy_id=pk, author=request.user.username)
        mirror_event(
            request,
            action='netops.config.backup.run',
            title=f'手动触发备份策略 {policy.get("name")}',
            resource_type='netops.config.policy',
            resource_id=pk,
            resource_name=policy.get('name', ''),
            metadata={'run_id': run_id},
        )
        return Response(
            {'status': 'queued', 'run_id': run_id, 'policy_id': pk},
            status=status.HTTP_202_ACCEPTED,
        )


def _bounded_query_int(params, key, default, minimum, maximum, label):
    raw = params.get(key)
    if raw in (None, ''):
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValidationError(f'{label} 必须是整数。') from None
    if value < minimum or value > maximum:
        raise ValidationError(f'{label} 必须在 {minimum}–{maximum} 之间。')
    return value


class ConfigBackupStatsView(NetopsAPIView):
    """备份统计概览：今日口径、近 N 日趋势、设备覆盖与最近快照。"""

    required_permissions = ('netops.config.view',)
    netops_module = 'config'

    def get(self, request):
        params = request.query_params
        history_days = _bounded_query_int(
            params, 'history_days', backup_stats.DEFAULT_HISTORY_DAYS,
            1, backup_stats.MAX_HISTORY_DAYS, 'history_days',
        )
        recent_limit = _bounded_query_int(
            params, 'recent_limit', backup_stats.DEFAULT_RECENT_LIMIT,
            1, backup_stats.MAX_RECENT_LIMIT, 'recent_limit',
        )
        device_limit = _bounded_query_int(
            params, 'device_limit', backup_stats.DEFAULT_DEVICE_LIMIT,
            1, backup_stats.MAX_DEVICE_LIMIT, 'device_limit',
        )
        device_offset = _bounded_query_int(
            params, 'device_offset', 0, 0, 1_000_000, 'device_offset',
        )
        with engine_connection() as conn:
            try:
                payload = backup_stats.build_backup_stats(
                    conn,
                    history_days=history_days,
                    recent_limit=recent_limit,
                    device_limit=device_limit,
                    device_offset=device_offset,
                )
            except Exception as exc:  # noqa: BLE001 - 统一映射为 DRF 异常
                raise translate_engine_exception(exc) from exc
        return Response(payload)


class ConfigBackupCoverageView(NetopsAPIView):
    """备份覆盖：可备份设备清单、未备份提示与站点/类型/类别/角色树。"""

    required_permissions = ('netops.config.view',)
    netops_module = 'config'

    def get(self, request):
        params = request.query_params
        page = _bounded_query_int(params, 'page', 1, 1, coverage.MAX_PAGE, 'page')
        page_size = _bounded_query_int(
            params, 'page_size', 20, 1, coverage.MAX_PAGE_SIZE, 'page_size',
        )
        with engine_connection() as conn:
            try:
                payload = coverage.build_coverage(
                    conn, params, page=page, page_size=page_size,
                )
            except Exception as exc:  # noqa: BLE001 - 统一映射为 DRF 异常
                raise translate_engine_exception(exc) from exc
        return Response(payload)


class ConfigRetentionView(NetopsAPIView):
    """配置快照全局保留策略：按天数与每设备份数清理过期快照。"""

    required_permissions = ('netops.config.view',)
    netops_module = 'config'

    def get(self, request):
        try:
            payload = retention_ops.get_retention()
        except Exception as exc:  # noqa: BLE001 - 统一映射为 DRF 异常
            raise translate_engine_exception(exc) from exc
        return Response(payload)

    def put(self, request):
        from rbac.services import user_has_permissions

        if not user_has_permissions(request.user, ['netops.config.manage']):
            raise PermissionDenied('没有管理配置保留策略的权限。')
        data = request.data if isinstance(request.data, dict) else {}
        try:
            payload = retention_ops.update_retention(data)
        except Exception as exc:  # noqa: BLE001 - 统一映射为 DRF 异常
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.config.retention.update',
            title='更新配置快照保留策略',
            summary=f"保留 {payload.get('max_days')} 天 / 每设备 {payload.get('max_per_device')} 份",
            resource_type='config_retention',
            metadata=payload,
        )
        return Response(payload)


class ConfigScheduleView(NetopsAPIView):
    """配置备份全局调度策略：启停、cron 与默认策略同步。"""

    required_permissions = ('netops.config.view',)
    netops_module = 'config'

    def get(self, request):
        try:
            payload = schedule_ops.get_schedule()
        except Exception as exc:  # noqa: BLE001 - 统一映射为 DRF 异常
            raise translate_engine_exception(exc) from exc
        return Response(payload)

    def put(self, request):
        from rbac.services import user_has_permissions

        if not user_has_permissions(request.user, ['netops.config.manage']):
            raise PermissionDenied('没有管理备份调度策略的权限。')
        data = request.data if isinstance(request.data, dict) else {}
        try:
            payload = schedule_ops.update_schedule(data)
        except Exception as exc:  # noqa: BLE001 - 统一映射为 DRF 异常
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.config.schedule.update',
            title='更新配置备份调度策略',
            summary=('启用' if payload.get('enabled') else '停用') + f" / {payload.get('cron')}",
            resource_type='config_schedule',
            metadata=payload,
        )
        return Response(payload)


class ConfigSchedulePreviewView(NetopsAPIView):
    """按当前调度策略预览未来执行时间与候选设备。"""

    required_permissions = ('netops.config.view',)
    netops_module = 'config'

    def get(self, request):
        try:
            payload = schedule_ops.get_preview(request.query_params.get('n'))
        except Exception as exc:  # noqa: BLE001 - 统一映射为 DRF 异常
            raise translate_engine_exception(exc) from exc
        return Response(payload)


class ConfigRunNowView(NetopsAPIView):
    """不依赖策略的一次性备份触发；不带 policy_id 时备份全部在线设备。"""

    required_permissions = ('netops.config.backup',)
    netops_module = 'config'

    def post(self, request):
        policy_id = str(
            request.data.get('policy_id') or request.query_params.get('policy_id') or ''
        ).strip() or None
        if policy_id:
            with engine_connection() as conn:
                policy = _policy_service().get_policy(conn, policy_id)
            if not policy:
                raise NotFound('备份策略不存在。')
        run_id = new_run_id()
        enqueue_backup_run(run_id, policy_id=policy_id, author=request.user.username)
        mirror_event(
            request,
            action='netops.config.backup.run_now',
            title='手动触发配置备份',
            resource_type='netops.config.run',
            resource_id=run_id,
            metadata={'policy_id': policy_id or ''},
        )
        return Response(
            {'status': 'queued', 'run_id': run_id, 'policy_id': policy_id or ''},
            status=status.HTTP_202_ACCEPTED,
        )

class GlobalVarViewSet(NetopsServiceViewSet):
    """配置模板全局变量库：列表、详情与增删改。"""

    netops_module = 'config'
    rbac_permissions = {
        'list': 'netops.config.view',
        'retrieve': 'netops.config.view',
        'create': 'netops.config.manage',
        'update': 'netops.config.manage',
        'partial_update': 'netops.config.manage',
        'destroy': 'netops.config.manage',
    }

    def list(self, request):
        keyword = (
            request.query_params.get('keyword')
            or request.query_params.get('q')
            or ''
        )
        with engine_connection() as conn:
            payload = _run(global_vars.list_vars, conn, keyword)
        return Response(payload)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(global_vars.get_var, conn, pk)
        return Response(payload)

    def create(self, request):
        _require_config_manage(request)
        data = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                payload = _run(global_vars.create_var, conn, data)
        except Exception:
            mirror_failure(
                request,
                action='netops.config.global_var.create',
                title='新增配置模板全局变量',
                error='全局变量保存失败，请检查变量名与变量值。',
                resource_type='netops.config.global_var',
                resource_id=str(data.get('id') or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.config.global_var.create',
            title=f"新增全局变量 {payload.get('key') or ''}",
            resource_type='netops.config.global_var',
            resource_id=payload.get('id'),
            resource_name=str(payload.get('key') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        _require_config_manage(request)
        data = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                payload = _run(global_vars.update_var, conn, pk, data)
        except Exception:
            mirror_failure(
                request,
                action='netops.config.global_var.update',
                title='更新配置模板全局变量',
                error='全局变量更新失败，请检查变量名与变量值。',
                resource_type='netops.config.global_var',
                resource_id=str(pk or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.config.global_var.update',
            title=f"更新全局变量 {payload.get('key') or ''}",
            resource_type='netops.config.global_var',
            resource_id=payload.get('id'),
            resource_name=str(payload.get('key') or ''),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        _require_config_manage(request)
        try:
            with engine_connection() as conn:
                payload = _run(global_vars.delete_var, conn, pk)
        except Exception:
            mirror_failure(
                request,
                action='netops.config.global_var.delete',
                title='删除配置模板全局变量',
                error='全局变量删除失败。',
                resource_type='netops.config.global_var',
                resource_id=str(pk or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.config.global_var.delete',
            title=f"删除全局变量 {payload.get('key') or pk}",
            resource_type='netops.config.global_var',
            resource_id=str(pk or ''),
            resource_name=str(payload.get('key') or ''),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
