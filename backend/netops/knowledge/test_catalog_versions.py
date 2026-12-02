"""产品目录版本导入与回滚（CAT-015）的单元测试（不访问 nexora 数据库）。"""
import os
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import catalog_versions
from netops.knowledge.views import KnowledgeCatalogViewSet


def _model_row():
    return {
        'product_model_id': 'model-1',
        'tenant_id': 'tenant-default',
        'vendor_id': 'vendora',
        'vendor_name': 'VendorA',
        'family_code': 'fam-1',
        'family_name': '产品族',
        'series_code': 'ser-1',
        'series_name': '系列',
        'model_code': 'SW-DEMO-1',
        'display_name': '演示型号',
        'status': 'draft',
    }


def _bundle():
    return {'version': 'v-demo-1', 'models': [_model_row()], 'aliases': []}


def _version_row(**overrides):
    values = {
        'version_id': 'v-demo-1:abcdef123456',
        'version': 'v-demo-1',
        'content_hash': 'abcdef1234567890',
        'tenant_id': 'tenant-default',
        'active': False,
        'is_seed': False,
        'model_count': 1,
        'alias_count': 0,
        'created_by': 'user-1',
        'created_at': '2026-12-02T00:00:00Z',
        'models': [_model_row()],
        'aliases': [],
    }
    values.update(overrides)
    return values


def _diff():
    return {
        'counts': {
            'model': {'added': 1, 'removed': 0, 'changed': 0},
            'alias': {'added': 0, 'removed': 0, 'changed': 0},
        },
        'total_changes': 1,
        'truncated': False,
        'items': [
            {'entity': 'model', 'action': 'added', 'key': 'model-1',
             'before': None, 'after': _model_row()},
        ],
    }


def _engine():
    engine = mock.MagicMock()
    engine.CatalogVersionError = type('CatalogVersionError', (ValueError,), {})
    engine.list_catalog_versions.return_value = {
        'persistence_status': 'contract_only_ephemeral_version_registry',
        'tenant_id': 'tenant-default',
        'active_version_id': 'seed:seedhash12345',
        'versions': [_version_row()],
        'audit_events': [
            {'event_id': 'audit-1', 'created_at': '2026-12-02T00:00:00Z', 'operation': 'import',
             'actor': 'user-1', 'tenant_id': 'tenant-default',
             'before_version_id': 'seed:seedhash12345',
             'after_version_id': 'v-demo-1:abcdef123456',
             'content_hash': 'abcdef1234567890', 'total_changes': 1,
             'persistence_status': 'contract_only_ephemeral_version_registry'},
        ],
        'rollback_supported': True,
    }
    engine.preview_catalog_version.return_value = {
        'persistence_status': 'contract_only_ephemeral_version_registry',
        'tenant_id': 'tenant-default',
        'dry_run': True,
        'valid': True,
        'can_import': True,
        'baseline': _version_row(version_id='seed:seedhash12345', version='seed', is_seed=True, active=True),
        'candidate': _version_row(),
        'validation': {'errors': []},
        'diff': _diff(),
        'rollback_target_version_id': 'seed:seedhash12345',
    }
    engine.import_catalog_version.return_value = {
        'persistence_status': 'contract_only_ephemeral_version_registry',
        'tenant_id': 'tenant-default',
        'imported': True,
        'active_version_id': 'v-demo-1:abcdef123456',
        'rollback_target_version_id': 'seed:seedhash12345',
        'diff': _diff(),
        'audit_event_id': 'audit-2',
    }
    engine.rollback_catalog_version.return_value = {
        'persistence_status': 'contract_only_ephemeral_version_registry',
        'tenant_id': 'tenant-default',
        'rolled_back': True,
        'active_version_id': 'seed:seedhash12345',
        'previous_active_version_id': 'v-demo-1:abcdef123456',
        'diff': _diff(),
        'audit_event_id': 'audit-3',
    }
    return engine


class CatalogVersionRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-knowledge-catalog-versions'),
            '/api/netops/knowledge/catalog/versions/',
        )
        self.assertEqual(
            reverse('netops-knowledge-catalog-version-preview'),
            '/api/netops/knowledge/catalog/versions/preview/',
        )
        self.assertEqual(
            reverse('netops-knowledge-catalog-version-import'),
            '/api/netops/knowledge/catalog/versions/import/',
        )
        self.assertEqual(
            reverse('netops-knowledge-catalog-version-rollback', args=['v-demo-1']),
            '/api/netops/knowledge/catalog/versions/v-demo-1/rollback/',
        )

    def test_permissions_split_read_and_write(self):
        mapping = KnowledgeCatalogViewSet.rbac_permissions
        self.assertEqual(mapping['versions'], 'netops.knowledge.view')
        self.assertEqual(mapping['version_preview'], 'netops.knowledge.view')
        self.assertEqual(mapping['version_import'], 'netops.knowledge.manage')
        self.assertEqual(mapping['version_rollback'], 'netops.knowledge.manage')


class CatalogVersionListTests(SimpleTestCase):
    def test_list_projects_whitelist_and_drops_tenant(self):
        with mock.patch.object(catalog_versions, '_engine', return_value=_engine()):
            payload = catalog_versions.list_versions({'id': 'user-1'})
        version = payload['versions'][0]
        self.assertEqual(set(version), set(catalog_versions.VERSION_FIELDS))
        self.assertNotIn('tenant_id', version)
        self.assertNotIn('models', version)
        self.assertEqual(payload['active_version_id'], 'seed:seedhash12345')
        self.assertTrue(payload['rollback_supported'])
        self.assertIn('进程内注册表', payload['persistence_notice'])

    def test_audit_events_are_bounded_and_projected(self):
        engine = _engine()
        engine.list_catalog_versions.return_value = {
            **engine.list_catalog_versions.return_value,
            'audit_events': [
                {'event_id': f'audit-{index}', 'created_at': '2026-12-02T00:00:00Z',
                 'operation': 'import', 'before_version_id': 'a', 'after_version_id': 'b',
                 'total_changes': index, 'actor': 'user-1', 'tenant_id': 'tenant-default'}
                for index in range(8)
            ],
        }
        with mock.patch.object(catalog_versions, '_engine', return_value=engine):
            payload = catalog_versions.list_versions({'id': 'user-1'})
        events = payload['audit_events']
        self.assertEqual(len(events), 5)
        self.assertEqual(set(events[0]), set(catalog_versions.AUDIT_FIELDS))
        self.assertNotIn('tenant_id', events[0])
        self.assertEqual(events[-1]['event_id'], 'audit-7')


class CatalogVersionPreviewTests(SimpleTestCase):
    def test_preview_passes_bundle_and_projects_diff(self):
        engine = _engine()
        with mock.patch.object(catalog_versions, '_engine', return_value=engine):
            payload = catalog_versions.preview_version(_bundle(), {'id': 'user-1'})
        bundle = engine.preview_catalog_version.call_args.args[1]
        self.assertEqual(bundle['version'], 'v-demo-1')
        self.assertEqual(len(bundle['models']), 1)
        self.assertEqual(bundle['aliases'], [])
        self.assertTrue(payload['valid'])
        self.assertTrue(payload['can_import'])
        self.assertEqual(payload['diff']['total_changes'], 1)
        self.assertEqual(payload['diff']['items'][0]['label'], 'model-1')
        self.assertNotIn('tenant_id', payload['baseline'])

    def test_preview_requires_version(self):
        with mock.patch.object(catalog_versions, '_engine', return_value=_engine()):
            with self.assertRaises(ValueError):
                catalog_versions.preview_version({'models': [_model_row()]}, {'id': 'user-1'})

    def test_preview_translates_validation_errors(self):
        engine = _engine()
        engine.preview_catalog_version.return_value = {
            'persistence_status': 'contract_only_ephemeral_version_registry',
            'dry_run': True,
            'valid': False,
            'can_import': False,
            'validation': {'errors': [{'code': 'ALIAS_KIND_INVALID', 'message': 'engine english'}]},
            'diff': {'counts': {}, 'total_changes': 0, 'truncated': False, 'items': []},
        }
        with mock.patch.object(catalog_versions, '_engine', return_value=engine):
            payload = catalog_versions.preview_version(_bundle(), {'id': 'user-1'})
        self.assertFalse(payload['valid'])
        self.assertEqual(payload['validation']['errors'][0]['message'],
                         '别名类型仅支持 exact、canonical、prefix、trigram。')
        self.assertNotIn('engine english', payload['validation']['errors'][0]['message'])


class CatalogVersionImportTests(SimpleTestCase):
    def test_import_requires_confirm(self):
        with mock.patch.object(catalog_versions, '_engine', return_value=_engine()):
            with self.assertRaises(ValueError):
                catalog_versions.import_version(_bundle(), {'id': 'user-1'})
            with self.assertRaises(ValueError):
                catalog_versions.import_version({**_bundle(), 'confirm': False}, {'id': 'user-1'})

    def test_import_passes_expected_active_version(self):
        engine = _engine()
        with mock.patch.object(catalog_versions, '_engine', return_value=engine):
            payload = catalog_versions.import_version(
                {**_bundle(), 'confirm': True, 'expected_active_version_id': 'seed:seedhash12345'},
                {'id': 'user-1'},
            )
        kwargs = engine.import_catalog_version.call_args.kwargs
        self.assertTrue(kwargs['confirm'])
        self.assertEqual(kwargs['expected_active_version_id'], 'seed:seedhash12345')
        self.assertTrue(payload['imported'])
        self.assertNotIn('tenant_id', payload)
        self.assertEqual(payload['audit_event_id'], 'audit-2')

    def test_import_rejects_non_list_models(self):
        with mock.patch.object(catalog_versions, '_engine', return_value=_engine()):
            with self.assertRaises(ValueError):
                catalog_versions.import_version(
                    {'version': 'v1', 'models': {'a': 1}, 'aliases': [], 'confirm': True},
                    {'id': 'user-1'},
                )


class CatalogVersionRollbackTests(SimpleTestCase):
    def test_rollback_requires_confirm(self):
        with mock.patch.object(catalog_versions, '_engine', return_value=_engine()):
            with self.assertRaises(ValueError):
                catalog_versions.rollback_version('v-demo-1', {}, {'id': 'user-1'})

    def test_rollback_passes_target_and_expected(self):
        engine = _engine()
        with mock.patch.object(catalog_versions, '_engine', return_value=engine):
            payload = catalog_versions.rollback_version(
                'v-demo-1', {'confirm': True, 'expected_active_version_id': 'v-demo-1:abcdef123456'},
                {'id': 'user-1'},
            )
        args = engine.rollback_catalog_version.call_args.args
        self.assertEqual(args[1], 'v-demo-1')
        self.assertEqual(engine.rollback_catalog_version.call_args.kwargs['expected_active_version_id'],
                         'v-demo-1:abcdef123456')
        self.assertTrue(payload['rolled_back'])
        self.assertEqual(payload['previous_active_version_id'], 'v-demo-1:abcdef123456')


class CatalogVersionErrorMappingTests(SimpleTestCase):
    def _error(self, code, status_code):
        engine = _engine()
        error_type = engine.CatalogVersionError

        def factory(*args, **kwargs):
            exc = error_type('engine detail')
            exc.code = code
            exc.status_code = status_code
            raise exc

        engine.import_catalog_version.side_effect = factory
        engine.rollback_catalog_version.side_effect = factory
        return engine

    def test_stale_version_maps_to_chinese_409(self):
        with mock.patch.object(catalog_versions, '_engine',
                               return_value=self._error('STALE_ACTIVE_VERSION', 409)):
            with self.assertRaises(catalog_versions.CatalogVersionError) as ctx:
                catalog_versions.import_version({**_bundle(), 'confirm': True}, {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.code, 'STALE_ACTIVE_VERSION')
        self.assertIn('已变化', str(ctx.exception))
        self.assertNotIn('engine detail', str(ctx.exception))

    def test_rollback_not_found_maps_to_404(self):
        with mock.patch.object(catalog_versions, '_engine',
                               return_value=self._error('CATALOG_VERSION_NOT_FOUND', 404)):
            with self.assertRaises(catalog_versions.CatalogVersionError) as ctx:
                catalog_versions.rollback_version('missing', {'confirm': True}, {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(str(ctx.exception), '目标目录版本不存在。')

    def test_unknown_code_falls_back_to_generic_message(self):
        with mock.patch.object(catalog_versions, '_engine',
                               return_value=self._error('CATALOG_VERSION_SOMETHING', 400)):
            with self.assertRaises(catalog_versions.CatalogVersionError) as ctx:
                catalog_versions.import_version({**_bundle(), 'confirm': True}, {'id': 'user-1'})
        self.assertEqual(str(ctx.exception), '目录版本操作失败。')
