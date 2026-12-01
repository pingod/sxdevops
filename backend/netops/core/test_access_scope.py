"""账号资源范围接口与字段校验的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core import access_scope_ops
from netops.core import access_scope_views
from netops.core.access_scope_views import AccessScopeViewSet


TARGET = SimpleNamespace(
    username='tester',
    email='tester@example.com',
    get_username=lambda: 'tester',
    get_full_name=lambda: '测试账号',
)

SCOPE = {
    'id': 'scope-1', 'resource_type': 'asset', 'scope_type': 'site',
    'scope_id': 'site-1', 'actions': ['view'],
}


class AccessScopeRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-access-scope-list'),
            '/api/netops/access-scopes/',
        )
        self.assertEqual(
            reverse('netops-access-scope-detail', kwargs={'pk': 'tester'}),
            '/api/netops/access-scopes/tester/',
        )

    def test_permissions_require_netops_admin(self):
        self.assertEqual(AccessScopeViewSet.netops_module, 'core')
        for action in ('list', 'retrieve', 'update'):
            self.assertEqual(
                AccessScopeViewSet.rbac_permissions[action], 'netops.admin',
            )


class AccessScopeNormalizeTests(SimpleTestCase):
    def test_accepts_rows_and_trims_actions(self):
        scopes = access_scope_ops.normalize_scopes([
            {
                'resource_type': ' asset ', 'scope_type': 'site',
                'scope_id': ' site-1 ', 'actions': ['view', ' view ', 'execute'],
            },
        ])
        self.assertEqual(scopes, [{
            'resource_type': 'asset', 'scope_type': 'site',
            'scope_id': 'site-1', 'actions': ['view', 'execute'],
        }])

    def test_global_scope_drops_scope_id(self):
        scopes = access_scope_ops.normalize_scopes([{
            'resource_type': '*', 'scope_type': 'global',
            'scope_id': 'ignored', 'actions': ['*'],
        }])
        self.assertEqual(scopes[0]['scope_id'], '')

    def test_non_global_scope_requires_id(self):
        with self.assertRaisesMessage(ValueError, '必须填写范围 ID'):
            access_scope_ops.normalize_scopes([{
                'resource_type': 'asset', 'scope_type': 'site', 'actions': ['view'],
            }])

    def test_scope_type_is_limited(self):
        with self.assertRaisesMessage(ValueError, '范围类型'):
            access_scope_ops.normalize_scopes([{
                'resource_type': 'asset', 'scope_type': 'cluster',
                'scope_id': 'c1', 'actions': ['view'],
            }])

    def test_actions_are_required(self):
        with self.assertRaisesMessage(ValueError, '至少选择一个动作'):
            access_scope_ops.normalize_scopes([{
                'resource_type': 'asset', 'scope_type': 'global', 'actions': [],
            }])
        with self.assertRaisesMessage(ValueError, '动作必须是数组'):
            access_scope_ops.normalize_scopes([{
                'resource_type': 'asset', 'scope_type': 'global', 'actions': 'view',
            }])

    def test_resource_type_is_required(self):
        with self.assertRaisesMessage(ValueError, '缺少资源类型'):
            access_scope_ops.normalize_scopes([{
                'scope_type': 'global', 'actions': ['view'],
            }])

    def test_length_limits(self):
        with self.assertRaisesMessage(ValueError, '范围 ID'):
            access_scope_ops.normalize_scopes([{
                'resource_type': 'asset', 'scope_type': 'site',
                'scope_id': 'x' * 129, 'actions': ['view'],
            }])
        with self.assertRaisesMessage(ValueError, '不能超过'):
            access_scope_ops.normalize_scopes([{}] * 201)
        with self.assertRaisesMessage(ValueError, '必须是数组'):
            access_scope_ops.normalize_scopes('not-a-list')

    def test_limit_message(self):
        with self.assertRaisesMessage(ValueError, '不能超过 200 条'):
            access_scope_ops.normalize_scopes([{}] * 201)


class AccessScopeViewTests(SimpleTestCase):
    class View(AccessScopeViewSet):
        def netops_user(self):
            return {'id': 'sx-admin', 'username': 'admin', 'role': 'Administrator'}

    def _request(self, *, data=None, params=None):
        return SimpleNamespace(
            data=data or {},
            query_params=params or {},
            user=SimpleNamespace(username='admin', get_username=lambda: 'admin'),
        )

    def test_list_passes_pagination_and_keyword(self):
        view = self.View()
        listing = {
            'items': [{'username': 'tester', 'scope_count': 1}],
            'total': 1, 'page': 2, 'page_size': 20,
        }
        with mock.patch.object(
            access_scope_ops, 'list_candidates', return_value=listing,
        ) as candidates:
            response = view.list(self._request(params={
                'q': ' test ', 'page': '2', 'page_size': '20',
            }))
        candidates.assert_called_once_with(q=' test ', page=2, page_size=20)
        self.assertEqual(response.data['total'], 1)

    def test_list_rejects_long_keyword(self):
        view = self.View()
        with mock.patch.object(
            access_scope_ops, 'list_candidates',
            side_effect=ValueError('搜索关键词不能超过 100 个字符'),
        ):
            with self.assertRaisesMessage(ValidationError, '不能超过'):
                view.list(self._request(params={'q': 'x' * 101}))

    def test_retrieve_missing_user_returns_404(self):
        view = self.View()
        with mock.patch.object(access_scope_ops, 'get_target_user', return_value=None):
            with self.assertRaisesMessage(NotFound, '用户不存在'):
                view.retrieve(self._request(), 'missing')

    def test_retrieve_returns_items_and_catalog(self):
        view = self.View()
        with mock.patch.object(
            access_scope_ops, 'get_target_user', return_value=TARGET,
        ), mock.patch.object(
            access_scope_views, 'sync_netops_user', return_value='sx-tester',
        ), mock.patch.object(
            access_scope_ops, 'describe_target', return_value={'username': 'tester'},
        ), mock.patch.object(
            access_scope_ops, 'scope_catalog', return_value={'resources': []},
        ), mock.patch(
            'netops.engine.services.access_scope_service.list_user_scopes',
            return_value=[SCOPE],
        ) as listing:
            response = view.retrieve(self._request(), 'tester')
        listing.assert_called_once_with(
            'sx-tester', actor={'id': 'sx-admin', 'username': 'admin', 'role': 'Administrator'},
        )
        self.assertEqual(response.data['items'], [SCOPE])
        self.assertEqual(response.data['user']['username'], 'tester')

    def test_update_requires_valid_scopes(self):
        view = self.View()
        with mock.patch.object(
            access_scope_ops, 'get_target_user', return_value=TARGET,
        ), mock.patch(
            'netops.engine.services.access_scope_service.replace_user_scopes',
        ) as replace:
            with self.assertRaisesMessage(ValidationError, '范围类型'):
                view.update(self._request(data={'scopes': [{
                    'resource_type': 'asset', 'scope_type': 'cluster',
                    'scope_id': 'c1', 'actions': ['view'],
                }]}), 'tester')
        replace.assert_not_called()

    def test_update_calls_engine_and_writes_event(self):
        view = self.View()
        stored = [{**SCOPE}]
        with mock.patch.object(
            access_scope_ops, 'get_target_user', return_value=TARGET,
        ), mock.patch.object(
            access_scope_views, 'sync_netops_user', return_value='sx-tester',
        ), mock.patch.object(
            access_scope_ops, 'describe_target', return_value={'username': 'tester'},
        ), mock.patch.object(
            access_scope_ops, 'scope_catalog', return_value={'resources': []},
        ), mock.patch(
            'netops.engine.services.access_scope_service.replace_user_scopes',
            return_value=stored,
        ) as replace, mock.patch.object(access_scope_views, 'mirror_event') as mirror:
            response = view.update(self._request(data={'scopes': [{
                'resource_type': ' asset ', 'scope_type': 'site',
                'scope_id': 'site-1', 'actions': ['view'],
            }]}), 'tester')
        replace.assert_called_once_with(
            'sx-tester',
            [{'resource_type': 'asset', 'scope_type': 'site',
              'scope_id': 'site-1', 'actions': ['view']}],
            changed_by='admin',
            actor={'id': 'sx-admin', 'username': 'admin', 'role': 'Administrator'},
        )
        self.assertEqual(response.data['items'], stored)
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.rbac.scope.replace',
        )
        self.assertEqual(mirror.call_args.kwargs['severity'], 'warning')
        self.assertEqual(mirror.call_args.kwargs['metadata']['scope_count'], 1)

    def test_update_accepts_empty_scope_list(self):
        view = self.View()
        with mock.patch.object(
            access_scope_ops, 'get_target_user', return_value=TARGET,
        ), mock.patch.object(
            access_scope_views, 'sync_netops_user', return_value='sx-tester',
        ), mock.patch.object(
            access_scope_ops, 'describe_target', return_value={'username': 'tester'},
        ), mock.patch.object(
            access_scope_ops, 'scope_catalog', return_value={'resources': []},
        ), mock.patch(
            'netops.engine.services.access_scope_service.replace_user_scopes',
            return_value=[],
        ) as replace, mock.patch.object(access_scope_views, 'mirror_event'):
            response = view.update(self._request(data={'scopes': []}), 'tester')
        self.assertEqual(replace.call_args.args[1], [])
        self.assertEqual(response.data['items'], [])


class AccessScopeDirectoryTests(SimpleTestCase):
    def test_catalog_exposes_scope_types_and_all_resources(self):
        catalog = access_scope_ops.scope_catalog()
        self.assertEqual(
            [item['value'] for item in catalog['scope_types']],
            ['global', 'tenant', 'site', 'device_group'],
        )
        resources = {item['resource_type']: item['actions'] for item in catalog['resources']}
        self.assertIn('asset', resources)
        self.assertIn('*', resources)
        self.assertIn('*', resources['*'])