"""账号资源范围管理接口（Administrator 专用）。"""
from __future__ import annotations

from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from . import access_scope_ops
from .audit import mirror_event
from .pagination import NetopsPagination
from .users import sync_netops_user
from .views import NetopsServiceViewSet


class AccessScopeViewSet(NetopsServiceViewSet):
    """列出持有网络运维权限的账号，并替换其资源范围。

    引擎 ``access_scope_service`` 负责最终的资源类型/动作校验与落库；
    这里只做请求整理、404 映射与事件墙镜像。
    """

    netops_module = 'core'
    rbac_permissions = {
        'list': 'netops.admin',
        'retrieve': 'netops.admin',
        'update': 'netops.admin',
    }

    def list(self, request):
        paginator = NetopsPagination(request, default_page_size=20, max_page_size=100)
        try:
            payload = access_scope_ops.list_candidates(
                q=(
                    request.query_params.get('q')
                    or request.query_params.get('keyword')
                    or ''
                ),
                page=paginator.page,
                page_size=paginator.page_size,
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        return Response(payload)

    def _target(self, pk):
        try:
            user = access_scope_ops.get_target_user(pk)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        if user is None:
            raise NotFound('用户不存在')
        return user

    def _payload(self, user, nexora_user_id, items):
        return {
            'user': access_scope_ops.describe_target(user, nexora_user_id, items),
            'items': items,
            'catalog': access_scope_ops.scope_catalog(),
        }

    def retrieve(self, request, pk=None):
        user = self._target(pk)
        nexora_user_id = sync_netops_user(user)
        items = self.call_service(
            'access_scope_service', 'list_user_scopes', nexora_user_id,
            actor=self.netops_user(),
        )
        return Response(self._payload(user, nexora_user_id, items))

    def update(self, request, pk=None):
        user = self._target(pk)
        try:
            scopes = access_scope_ops.normalize_scopes(request.data.get('scopes'))
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        actor = self.netops_user()
        nexora_user_id = sync_netops_user(user)
        items = self.call_service(
            'access_scope_service', 'replace_user_scopes',
            nexora_user_id, scopes,
            changed_by=request.user.get_username(), actor=actor,
        )
        mirror_event(
            request, action='netops.rbac.scope.replace', title='更新账号资源范围',
            summary=f'{user.get_username()} · {len(items)} 条',
            severity='warning', resource_type='netops_user',
            resource_id=user.get_username(),
            resource_name=user.get_username(),
            metadata={
                'scope_count': len(items),
                'changed_by': request.user.get_username(),
            },
        )
        return Response(self._payload(user, nexora_user_id, items))