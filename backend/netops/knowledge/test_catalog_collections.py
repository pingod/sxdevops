"""知识目录自定义集合（CAT-018）的单元测试（不访问 nexora 数据库）。"""
import os
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import collections
from netops.knowledge.views import KnowledgeCollectionViewSet


def _row(**overrides):
    values = {
        'id': 'custom:tenant-default:abc',
        'tenant_id': 'tenant-default',
        'code': 'sw-demo-1',
        'name': '演示集合',
        'description': '说明',
        'collection_kind': 'custom',
        'status': 'draft',
        'acl': {'allowed_roles': ['ops'], 'allowed_user_ids': [], 'allowed_site_ids': [], 'deny_roles': [], 'deny_user_ids': []},
        'catalog_model_refs': ['model-1'],
        'official': False,
        'read_only': False,
        'mutable_fields': list(collections.MUTABLE_FIELDS),
        'created_at': '2026-12-02T00:00:00.000000Z',
        'updated_at': '2026-12-02T00:00:00.000001Z',
        'created_by': 'user-1',
        'updated_by': 'user-1',
        'audit_events': [
            {'event_id': 'audit-1', 'created_at': '2026-12-02T00:00:00Z', 'operation': 'create',
             'actor': 'user-1', 'tenant_id': 'tenant-default', 'collection_id': 'custom:tenant-default:abc',
             'collection_kind': 'custom', 'before_status': '', 'after_status': 'draft',
             'persistence_status': 'contract_only_ephemeral_custom_collection_registry'},
        ],
    }
    values.update(overrides)
    return values


def _engine(rows=None, payload=None):
    engine = mock.MagicMock()
    engine.CatalogCollectionError = type('CatalogCollectionError', (ValueError,), {})
    engine.collection_boundary.return_value = {
        'persistence_status': 'contract_only_ephemeral_custom_collection_registry',
        'official_catalog': {'read_only': True, 'mutable': False},
        'custom_collection': {'read_only': False, 'tenant_scoped': True},
    }
    engine.list_custom_collections.return_value = payload or {
        'persistence_status': 'contract_only_ephemeral_custom_collection_registry',
        'tenant_id': 'tenant-default',
        'collection_kind': 'custom',
        'read_only': False,
        'items': rows if rows is not None else [_row()],
        'total': len(rows if rows is not None else [_row()]),
        'boundary': {'official_catalog': {'read_only': True}},
    }
    engine.create_custom_collection.return_value = _row()
    engine.update_custom_collection.return_value = _row(status='active')
    engine.archive_custom_collection.return_value = _row(status='archived')
    return engine


class CollectionRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-knowledge-collection-list'),
            '/api/netops/knowledge/collections/',
        )
        self.assertEqual(
            reverse('netops-knowledge-collection-boundary'),
            '/api/netops/knowledge/collections/boundary/',
        )
        self.assertEqual(
            reverse('netops-knowledge-collection-detail', args=['col-1']),
            '/api/netops/knowledge/collections/col-1/',
        )
        self.assertEqual(
            reverse('netops-knowledge-collection-archive', args=['col-1']),
            '/api/netops/knowledge/collections/col-1/archive/',
        )

    def test_permissions_split_read_and_write(self):
        mapping = KnowledgeCollectionViewSet.rbac_permissions
        self.assertEqual(mapping['list'], 'netops.knowledge.view')
        self.assertEqual(mapping['boundary'], 'netops.knowledge.view')
        self.assertEqual(mapping['create'], 'netops.knowledge.manage')
        self.assertEqual(mapping['partial_update'], 'netops.knowledge.manage')
        self.assertEqual(mapping['archive'], 'netops.knowledge.manage')


class CollectionBoundaryTests(SimpleTestCase):
    def test_boundary_keeps_read_only_flags(self):
        with mock.patch.object(collections, '_engine', return_value=_engine()):
            payload = collections.boundary()
        self.assertTrue(payload['official_catalog']['read_only'])
        self.assertFalse(payload['custom_collection']['read_only'])
        self.assertEqual(
            payload['persistence_status'],
            'contract_only_ephemeral_custom_collection_registry',
        )
        self.assertIn('进程内注册表', payload['persistence_notice'])


class CollectionListTests(SimpleTestCase):
    def test_list_projects_whitelist_and_drops_tenant(self):
        with mock.patch.object(collections, '_engine', return_value=_engine()):
            payload = collections.list_collections({}, {'id': 'user-1'})
        item = payload['items'][0]
        self.assertNotIn('tenant_id', item)
        self.assertEqual(set(item), set(collections.COLLECTION_FIELDS))
        self.assertEqual(item['code'], 'sw-demo-1')
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['status'], 'all')

    def test_list_filters_status(self):
        engine = _engine(rows=[])
        with mock.patch.object(collections, '_engine', return_value=engine):
            payload = collections.list_collections({'status': 'ACTIVE'}, {'id': 'user-1'})
        engine.list_custom_collections.assert_called_once_with({'id': 'user-1'}, status='active')
        self.assertEqual(payload['total'], 0)

    def test_list_rejects_unknown_status(self):
        with self.assertRaises(ValueError):
            collections.list_collections({'status': 'retired'}, {'id': 'user-1'})

    def test_audit_events_are_bounded(self):
        row = _row(audit_events=[
            {'event_id': f'audit-{index}', 'created_at': '2026-12-02T00:00:00Z',
             'operation': 'update', 'before_status': 'draft', 'after_status': 'active',
             'tenant_id': 'tenant-default', 'actor': 'user-1'}
            for index in range(9)
        ])
        with mock.patch.object(collections, '_engine', return_value=_engine(rows=[row])):
            payload = collections.list_collections({}, {'id': 'user-1'})
        events = payload['items'][0]['audit_events']
        self.assertEqual(len(events), 5)
        self.assertEqual(set(events[0]), set(collections.AUDIT_FIELDS))
        self.assertNotIn('tenant_id', events[0])
        self.assertEqual(events[-1]['event_id'], 'audit-8')


class CollectionCreateTests(SimpleTestCase):
    def test_create_normalizes_payload(self):
        engine = _engine()
        with mock.patch.object(collections, '_engine', return_value=engine):
            payload = collections.create_collection(
                {'code': 'sw-demo-1', 'name': '演示集合', 'description': '说明',
                 'acl': {'allowed_roles': ['ops']}, 'catalog_model_refs': ['model-1']},
                {'id': 'user-1'},
            )
        args = engine.create_custom_collection.call_args
        self.assertEqual(args.args[1]['code'], 'sw-demo-1')
        self.assertEqual(args.args[1]['name'], '演示集合')
        self.assertEqual(payload['code'], 'sw-demo-1')
        self.assertNotIn('tenant_id', payload)

    def test_create_requires_code_and_name(self):
        with mock.patch.object(collections, '_engine', return_value=_engine()):
            with self.assertRaises(ValueError):
                collections.create_collection({'name': 'x'}, {'id': 'user-1'})
            with self.assertRaises(ValueError):
                collections.create_collection({'code': 'abc'}, {'id': 'user-1'})

    def test_create_rejects_overlong_name(self):
        with mock.patch.object(collections, '_engine', return_value=_engine()):
            with self.assertRaises(ValueError):
                collections.create_collection(
                    {'code': 'abc', 'name': 'x' * 129}, {'id': 'user-1'}
                )

    def test_create_does_not_pass_server_authority_fields(self):
        engine = _engine()
        with mock.patch.object(collections, '_engine', return_value=engine):
            collections.create_collection(
                {'code': 'abc', 'name': 'x', 'collection_kind': 'official',
                 'official': True},
                {'id': 'user-1'},
            )
        payload = engine.create_custom_collection.call_args.args[1]
        self.assertNotIn('collection_kind', payload)
        self.assertNotIn('official', payload)


class CollectionErrorMappingTests(SimpleTestCase):
    def _error(self, code, status_code):
        engine = _engine()
        error_type = engine.CatalogCollectionError

        def factory(*args, **kwargs):
            exc = error_type('engine detail')
            exc.code = code
            exc.status_code = status_code
            raise exc

        engine.create_custom_collection.side_effect = factory
        return engine

    def test_conflict_maps_to_chinese_409(self):
        with mock.patch.object(collections, '_engine', return_value=self._error('COLLECTION_CODE_CONFLICT', 409)):
            with self.assertRaises(collections.CollectionError) as ctx:
                collections.create_collection({'code': 'abc', 'name': 'x'}, {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.code, 'COLLECTION_CODE_CONFLICT')
        self.assertIn('已存在', str(ctx.exception))

    def test_not_found_maps_to_chinese_404(self):
        engine = _engine()
        error_type = engine.CatalogCollectionError
        exc = error_type('engine detail')
        exc.code = 'COLLECTION_NOT_FOUND'
        exc.status_code = 404
        engine.update_custom_collection.side_effect = exc
        with mock.patch.object(collections, '_engine', return_value=engine):
            with self.assertRaises(collections.CollectionError) as ctx:
                collections.update_collection('missing', {'name': 'x'}, {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(str(ctx.exception), '自定义集合不存在。')

    def test_unknown_code_falls_back_to_generic_message(self):
        with mock.patch.object(collections, '_engine', return_value=self._error('COLLECTION_SOMETHING', 400)):
            with self.assertRaises(collections.CollectionError) as ctx:
                collections.create_collection({'code': 'abc', 'name': 'x'}, {'id': 'user-1'})
        self.assertEqual(str(ctx.exception), '自定义集合操作失败。')


class CollectionUpdateTests(SimpleTestCase):
    def test_update_requires_a_field(self):
        with mock.patch.object(collections, '_engine', return_value=_engine()):
            with self.assertRaises(ValueError):
                collections.update_collection('col-1', {'expected_updated_at': 'x'}, {'id': 'user-1'})

    def test_update_passes_expected_updated_at(self):
        engine = _engine()
        with mock.patch.object(collections, '_engine', return_value=engine):
            collections.update_collection(
                'col-1', {'name': '新名字', 'expected_updated_at': '2026-12-02T00:00:00.000001Z'},
                {'id': 'user-1'},
            )
        kwargs = engine.update_custom_collection.call_args.kwargs
        self.assertEqual(kwargs['expected_updated_at'], '2026-12-02T00:00:00.000001Z')
        self.assertEqual(engine.update_custom_collection.call_args.args[2], {'name': '新名字'})

    def test_update_rejects_unknown_status(self):
        with mock.patch.object(collections, '_engine', return_value=_engine()):
            with self.assertRaises(ValueError):
                collections.update_collection('col-1', {'status': 'x' * 40}, {'id': 'user-1'})


class CollectionArchiveTests(SimpleTestCase):
    def test_archive_requires_confirm(self):
        with mock.patch.object(collections, '_engine', return_value=_engine()):
            with self.assertRaises(ValueError):
                collections.archive_collection('col-1', {}, {'id': 'user-1'})
            with self.assertRaises(ValueError):
                collections.archive_collection('col-1', {'confirm': False}, {'id': 'user-1'})

    def test_archive_accepts_confirm_string(self):
        engine = _engine()
        with mock.patch.object(collections, '_engine', return_value=engine):
            payload = collections.archive_collection(
                'col-1', {'confirm': 'true', 'expected_updated_at': '2026-12-02T00:00:00.000001Z'},
                {'id': 'user-1'},
            )
        engine.archive_custom_collection.assert_called_once()
        self.assertEqual(payload['status'], 'archived')
        self.assertNotIn('tenant_id', payload)
