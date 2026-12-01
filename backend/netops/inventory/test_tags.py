"""标签目录 CRUD、统计与初始化接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import tag_ops
from netops.inventory import views as inventory_views
from netops.inventory.views import TagViewSet


@contextmanager
def _connection(conn):
    yield conn


class TagRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-tag-detail', kwargs={'pk': 'tag-1'}),
            '/api/netops/tags/tag-1/',
        )
        self.assertEqual(
            reverse('netops-tag-statistics'),
            '/api/netops/tags/statistics/',
        )
        self.assertEqual(reverse('netops-tag-seed'), '/api/netops/tags/seed/')

    def test_permissions_split_read_and_write(self):
        permissions = TagViewSet.rbac_permissions
        for action in ('list', 'retrieve', 'categories', 'statistics'):
            self.assertEqual(permissions[action], 'netops.tag.view')
        for action in ('create', 'update', 'partial_update', 'destroy',
                       'seed_tags'):
            self.assertEqual(permissions[action], 'netops.tag.manage')


class TagNormalizeCreateTests(SimpleTestCase):
    def test_minimal_payload_is_trimmed(self):
        payload = tag_ops.normalize_create({
            'category': ' environment ', 'code': ' Prod-Core ',
            'label': ' 生产核心 ', 'unknown': 'x',
        })
        self.assertEqual(payload, {
            'category': 'environment',
            'code': 'prod-core',
            'label': '生产核心',
        })

    def test_category_and_label_are_required(self):
        with self.assertRaisesMessage(ValueError, '分类不能为空'):
            tag_ops.normalize_create({'code': 'a', 'label': 'A'})
        with self.assertRaisesMessage(ValueError, '名称不能为空'):
            tag_ops.normalize_create({'category': 'environment', 'code': 'a'})

    def test_code_format_is_validated(self):
        for code in ('1abc', 'a b', 'a/b', ''):
            with self.assertRaises(ValueError):
                tag_ops.normalize_create({
                    'category': 'environment', 'code': code, 'label': 'A',
                })
        self.assertEqual(
            tag_ops.normalize_create({
                'category': 'environment', 'code': 'env.prod-1_core',
                'label': 'A',
            })['code'],
            'env.prod-1_core',
        )

    def test_text_lengths_are_bounded(self):
        with self.assertRaisesMessage(ValueError, 'label_zh'):
            tag_ops.normalize_create({
                'category': 'environment', 'code': 'a', 'label': 'A',
                'label_zh': '中' * 65,
            })
        with self.assertRaisesMessage(ValueError, 'description'):
            tag_ops.normalize_create({
                'category': 'environment', 'code': 'a', 'label': 'A',
                'description': '说' * 501,
            })

    def test_numbers_are_coerced_and_bounded(self):
        payload = tag_ops.normalize_create({
            'category': 'environment', 'code': 'a', 'label': 'A',
            'priority': '5', 'sort_order': 3, 'is_active': True,
        })
        self.assertEqual(payload['priority'], 5)
        self.assertEqual(payload['sort_order'], 3)
        self.assertNotIn('is_active', payload)
        with self.assertRaisesMessage(ValueError, '必须是整数'):
            tag_ops.normalize_create({
                'category': 'environment', 'code': 'a', 'label': 'A',
                'priority': 'high',
            })
        with self.assertRaisesMessage(ValueError, '之间'):
            tag_ops.normalize_create({
                'category': 'environment', 'code': 'a', 'label': 'A',
                'sort_order': 10001,
            })

    def test_resource_types_are_deduplicated(self):
        payload = tag_ops.normalize_create({
            'category': 'environment', 'code': 'a', 'label': 'A',
            'resource_types': ['device', ' device ', 'interface'],
        })
        self.assertEqual(payload['resource_types'], ['device', 'interface'])
        with self.assertRaisesMessage(ValueError, '非空数组'):
            tag_ops.normalize_create({
                'category': 'environment', 'code': 'a', 'label': 'A',
                'resource_types': [],
            })


class TagNormalizeUpdateTests(SimpleTestCase):
    def test_allows_partial_fields(self):
        payload = tag_ops.normalize_update({'label': ' 新名称 ', 'is_active': '0'})
        self.assertEqual(payload, {'label': '新名称', 'is_active': 0})

    def test_rejects_empty_update(self):
        with self.assertRaisesMessage(ValueError, '至少需要'):
            tag_ops.normalize_update({})

    def test_label_cannot_be_cleared(self):
        with self.assertRaisesMessage(ValueError, '名称不能为空'):
            tag_ops.normalize_update({'label': '   '})

    def test_is_active_accepts_common_values(self):
        self.assertEqual(tag_ops.normalize_update({'is_active': True})['is_active'], 1)
        self.assertEqual(tag_ops.normalize_update({'is_active': 'yes'})['is_active'], 1)
        self.assertEqual(tag_ops.normalize_update({'is_active': 'off'})['is_active'], 0)
        with self.assertRaisesMessage(ValueError, '0 或 1'):
            tag_ops.normalize_update({'is_active': 'maybe'})

    def test_code_and_category_are_not_updatable(self):
        with self.assertRaisesMessage(ValueError, '至少需要'):
            tag_ops.normalize_update({'code': 'changed'})
        with self.assertRaisesMessage(ValueError, '至少需要'):
            tag_ops.normalize_update({'category': 'changed'})


class TagFilterTests(SimpleTestCase):
    ROWS = [
        {'code': 'env-prod', 'label': 'Production', 'label_zh': '生产',
         'category': 'environment', 'category_label_zh': '环境'},
        {'code': 'role-core', 'label': 'Core', 'label_zh': '核心',
         'category': 'role', 'category_label': '角色'},
    ]

    def test_keyword_matches_code_name_and_category(self):
        self.assertEqual(len(tag_ops.filter_definitions(self.ROWS, 'prod')), 1)
        self.assertEqual(len(tag_ops.filter_definitions(self.ROWS, '核心')), 1)
        self.assertEqual(len(tag_ops.filter_definitions(self.ROWS, '环境')), 1)
        self.assertEqual(len(tag_ops.filter_definitions(self.ROWS, '')), 2)
        self.assertEqual(tag_ops.filter_definitions(self.ROWS, 'missing'), [])


class TagViewTests(SimpleTestCase):
    class View(TagViewSet):
        def netops_user(self):
            return {'id': 'u1', 'username': 'tester', 'role': 'Operator'}

    def _request(self, *, data=None, query=None):
        return SimpleNamespace(data=data or {}, query_params=query or {})

    def test_list_filters_by_keyword(self):
        view = self.View()
        rows = [
            {'code': 'env-prod', 'label': 'Production'},
            {'code': 'role-core', 'label': 'Core'},
        ]
        with mock.patch.object(
            inventory_views, 'engine_connection', lambda: _connection(object()),
        ), mock.patch.object(view, 'call_service', return_value=rows):
            response = view.list(self._request(query={'q': 'prod'}))
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(response.data['items'][0]['code'], 'env-prod')

    def test_retrieve_missing_returns_404(self):
        view = self.View()
        with mock.patch.object(
            inventory_views, 'engine_connection', lambda: _connection(object()),
        ), mock.patch.object(view, 'call_service', return_value=None):
            with self.assertRaisesMessage(NotFound, '标签不存在'):
                view.retrieve(self._request(), pk='missing')

    def test_create_normalizes_and_mirrors_event(self):
        view = self.View()
        created = {'id': 'tag-1', 'category': 'environment',
                   'code': 'env-prod', 'label': '生产'}
        with mock.patch.object(
            inventory_views, 'engine_connection', lambda: _connection(object()),
        ), mock.patch.object(
            view, 'call_service', return_value=created,
        ) as create, mock.patch.object(inventory_views, 'mirror_event') as mirror:
            response = view.create(self._request(data={
                'category': ' environment ', 'code': 'ENV-PROD',
                'label': '生产',
            }))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(create.call_args.kwargs['code'], 'env-prod')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.tag.create')

    def test_create_rejects_invalid_code_without_engine_call(self):
        view = self.View()
        with mock.patch.object(view, 'call_service') as create:
            with self.assertRaisesMessage(ValidationError, '标签编码'):
                view.create(self._request(data={
                    'category': 'environment', 'code': 'Bad Code',
                    'label': 'A',
                }))
        create.assert_not_called()

    def test_update_missing_returns_404(self):
        view = self.View()
        with mock.patch.object(
            inventory_views, 'engine_connection', lambda: _connection(object()),
        ), mock.patch.object(view, 'call_service', return_value=None):
            with self.assertRaises(NotFound):
                view.update(self._request(data={'label': '新名称'}), pk='missing')

    def test_system_tag_update_is_translated(self):
        view = self.View()
        with mock.patch.object(
            inventory_views, 'engine_connection', lambda: _connection(object()),
        ), mock.patch.object(
            view, 'call_service',
            side_effect=ValidationError('System tags cannot be edited'),
        ), mock.patch.object(inventory_views, 'mirror_event') as mirror:
            with self.assertRaises(ValidationError):
                view.update(self._request(data={'label': '新名称'}), pk='tag-1')
        mirror.assert_not_called()

    def test_delete_missing_returns_404(self):
        view = self.View()
        with mock.patch.object(
            inventory_views, 'engine_connection', lambda: _connection(object()),
        ), mock.patch.object(view, 'call_service', return_value=False):
            with self.assertRaises(NotFound):
                view.destroy(self._request(), pk='missing')

    def test_delete_mirrors_event(self):
        view = self.View()
        with mock.patch.object(
            inventory_views, 'engine_connection', lambda: _connection(object()),
        ), mock.patch.object(
            view, 'call_service', return_value=True,
        ), mock.patch.object(inventory_views, 'mirror_event') as mirror:
            response = view.destroy(self._request(), pk='tag-1')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.tag.delete')

    def test_statistics_returns_payload(self):
        view = self.View()
        payload = {'total_definitions': 3, 'used_definitions': 1}
        with mock.patch.object(
            inventory_views, 'engine_connection', lambda: _connection(object()),
        ), mock.patch.object(view, 'call_service', return_value=payload):
            response = view.statistics(self._request())
        self.assertEqual(response.data['total_definitions'], 3)

    def test_seed_returns_inserted_and_mirrors(self):
        view = self.View()
        with mock.patch.object(
            inventory_views, 'engine_connection', lambda: _connection(object()),
        ), mock.patch.object(
            view, 'call_service', return_value=2,
        ), mock.patch.object(inventory_views, 'mirror_event') as mirror:
            response = view.seed_tags(self._request())
        self.assertEqual(response.data['inserted'], 2)
        self.assertEqual(
            mirror.call_args.kwargs['metadata']['inserted'], 2,
        )