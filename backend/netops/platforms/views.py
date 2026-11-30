"""平台注册与版本接口。"""
from __future__ import annotations

from rest_framework.decorators import action
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import services


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _summary_text(payload, *keys):
    payload = payload if isinstance(payload, dict) else {}
    for key in keys:
        value = payload.get(key)
        if value:
            return str(value)
    return ''


class PlatformRegistryViewSet(NetopsServiceViewSet):
    """注册表级只读接口与动作预览。"""

    netops_module = 'platforms'
    rbac_permissions = {
        'capabilities': 'netops.platform.view',
        'migration_preview': 'netops.platform.view',
        'identification_conflicts': 'netops.platform.view',
        'action_preview': 'netops.platform.manage',
    }

    @action(detail=False, methods=['get'])
    def capabilities(self, request):
        return Response(_run(services.capabilities))

    @action(detail=False, methods=['get'], url_path='migration-preview')
    def migration_preview(self, request):
        return Response(
            _run(services.preview_platform_migration, self.netops_user())
        )

    @action(detail=False, methods=['get'], url_path='identification-conflicts')
    def identification_conflicts(self, request):
        status = _run(services.conflict_status, request.query_params.get('status'))
        limit = _run(services.conflict_limit, request.query_params.get('limit'))
        payload = _run(
            services.list_identification_conflicts,
            self.netops_user(),
            status,
            limit,
        )
        return Response({'items': payload, 'total': len(payload)})

    @action(detail=False, methods=['post'], url_path='actions/preview')
    def action_preview(self, request):
        payload = _run(
            services.preview_platform_action, request.data or {}, self.netops_user()
        )
        return Response(payload)


class PlatformProfileViewSet(NetopsServiceViewSet):
    netops_module = 'platforms'
    rbac_permissions = {
        'list': 'netops.platform.view',
        'retrieve': 'netops.platform.view',
        'create': 'netops.platform.manage',
        'update': 'netops.platform.manage',
        'partial_update': 'netops.platform.manage',
        'destroy': 'netops.platform.manage',
        'actions': 'netops.platform.view',
        'health': 'netops.platform.view',
        'releases': 'netops.platform.manage',
        'rollback': 'netops.platform.publish',
    }

    def list(self, request):
        payload = _run(services.list_profiles, self.netops_user())
        return Response({'items': payload, 'total': len(payload)})

    def retrieve(self, request, pk=None):
        return Response(_run(services.get_profile, pk, self.netops_user()))

    def create(self, request):
        payload = _run(services.create_profile, request.data or {}, self.netops_user())
        mirror_event(
            request=request,
            action='platform.profile.create',
            title=f'创建平台档案 {_summary_text(payload, "platform_code", "id")}',
            summary=_summary_text(payload, 'name_zh', 'name_en'),
            resource_type='netops_platform_profile',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'platform_code'),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        payload = _run(
            services.update_profile, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='platform.profile.update',
            title=f'更新平台档案 {_summary_text(payload, "platform_code", "id")}',
            summary=_summary_text(payload, 'name_zh', 'name_en'),
            resource_type='netops_platform_profile',
            resource_id=pk,
            resource_name=_summary_text(payload, 'platform_code'),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        payload = _run(services.delete_profile, pk, self.netops_user())
        mirror_event(
            request=request,
            action='platform.profile.archive',
            title=f'归档平台档案 {pk}',
            summary='平台档案已归档',
            resource_type='netops_platform_profile',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='health')
    def health(self, request, pk=None):
        hours = _run(services.range_hours, request.query_params.get('range_hours'))
        return Response(_run(services.get_profile_health, pk, self.netops_user(), hours))

    @action(detail=True, methods=['get'], url_path='actions')
    def actions(self, request, pk=None):
        payload = _run(
            services.list_release_actions,
            pk,
            self.netops_user(),
            request.query_params.get('release_id'),
        )
        return Response({'items': payload, 'total': len(payload)})

    @action(detail=True, methods=['post'], url_path='releases')
    def releases(self, request, pk=None):
        payload = _run(
            services.create_release, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='platform.release.create',
            title=f'平台 {pk} 创建草稿版本',
            summary=f'版本号 {_summary_text(payload, "release_number")}',
            resource_type='netops_platform_release',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'release_number'),
        )
        return Response(payload, status=201)

    @action(detail=True, methods=['post'], url_path='rollback')
    def rollback(self, request, pk=None):
        release_id = str((request.data or {}).get('release_id') or '').strip()
        payload = _run(
            services.rollback_profile, pk, release_id, self.netops_user()
        )
        mirror_event(
            request=request,
            action='platform.release.rollback',
            title=f'平台 {pk} 回滚版本',
            summary=f'目标版本 {_summary_text(payload, "release_number", "id")}',
            resource_type='netops_platform_release',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'release_number'),
        )
        return Response(payload)


class PlatformReleaseViewSet(NetopsServiceViewSet):
    netops_module = 'platforms'
    rbac_permissions = {
        'destroy': 'netops.platform.manage',
        'validate': 'netops.platform.manage',
        'submit': 'netops.platform.manage',
        'withdraw': 'netops.platform.manage',
        'approve': 'netops.platform.publish',
        'reject': 'netops.platform.publish',
        'publish': 'netops.platform.publish',
        'update_action': 'netops.platform.manage',
    }

    def _mirror(self, request, action_code, title, payload):
        mirror_event(
            request=request,
            action=f'platform.release.{action_code}',
            title=title,
            summary=f'版本 {_summary_text(payload, "release_number", "id")}',
            resource_type='netops_platform_release',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'release_number'),
        )

    def destroy(self, request, pk=None):
        payload = _run(services.delete_release, pk, self.netops_user())
        self._mirror(request, 'delete', f'删除平台版本 {pk}', payload)
        return Response(payload)

    @action(detail=True, methods=['post'])
    def validate(self, request, pk=None):
        payload = _run(services.validate_release, pk, self.netops_user())
        mirror_event(
            request=request,
            action='platform.release.validate',
            title=f'校验平台版本 {pk}',
            summary='校验通过' if payload.get('valid') else '校验未通过',
            result='success' if payload.get('valid') else 'failure',
            resource_type='netops_platform_release',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        payload = _run(
            services.transition_release, pk, 'submit', self.netops_user()
        )
        self._mirror(request, 'submit', f'提交平台版本 {pk}', payload)
        return Response(payload)

    @action(detail=True, methods=['post'])
    def withdraw(self, request, pk=None):
        payload = _run(
            services.transition_release, pk, 'withdraw', self.netops_user()
        )
        self._mirror(request, 'withdraw', f'撤回平台版本 {pk}', payload)
        return Response(payload)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        payload = _run(
            services.transition_release, pk, 'approve', self.netops_user()
        )
        self._mirror(request, 'approve', f'批准平台版本 {pk}', payload)
        return Response(payload)

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        reason = _run(services.reject_reason, request.data or {})
        payload = _run(
            services.transition_release, pk, 'reject', self.netops_user(), reason
        )
        self._mirror(request, 'reject', f'驳回平台版本 {pk}', payload)
        return Response(payload)

    @action(detail=True, methods=['post'])
    def publish(self, request, pk=None):
        payload = _run(
            services.transition_release, pk, 'publish', self.netops_user()
        )
        self._mirror(request, 'publish', f'发布平台版本 {pk}', payload)
        return Response(payload)

    @action(
        detail=True,
        methods=['put'],
        url_path=r'actions/(?P<action_code>[^/.]+)',
    )
    def update_action(self, request, pk=None, action_code=None):
        payload = _run(
            services.update_release_action,
            pk,
            action_code,
            request.data or {},
            self.netops_user(),
        )
        mirror_event(
            request=request,
            action='platform.release.action.update',
            title=f'平台版本 {pk} 更新动作 {action_code}',
            summary=_summary_text(payload, 'command'),
            resource_type='netops_platform_release',
            resource_id=pk,
            resource_name=action_code,
        )
        return Response(payload)