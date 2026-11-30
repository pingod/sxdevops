"""网络运维吸收底座的单元测试（不依赖 nexora 数据库）。"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from netops import features
from netops.core import mfa
from netops.core.pagination import NetopsPagination
from netops.core.router import NetopsDatabaseRouter


class NetopsFeatureGateTests(SimpleTestCase):
    def test_wave1_permissions_hidden_until_module_enabled(self):
        with override_settings(NETOPS_MODULES=['core']):
            self.assertTrue(features.permission_enabled('netops.view'))
            self.assertFalse(features.permission_enabled('netops.device.view'))
            self.assertFalse(features.permission_enabled('netops.config.backup'))

    def test_inventory_permissions_follow_module_switch(self):
        with override_settings(NETOPS_MODULES=['core', 'inventory']):
            self.assertTrue(features.permission_enabled('netops.device.view'))
            self.assertFalse(features.permission_enabled('netops.config.backup'))

    def test_non_netops_permission_is_not_gated(self):
        with override_settings(NETOPS_MODULES=['core']):
            self.assertTrue(features.permission_enabled('cmdb.host.view'))

    def test_enabled_modules_normalizes_string_setting(self):
        with override_settings(NETOPS_MODULES=' Core , inventory ,, '):
            self.assertEqual(features.enabled_modules(), ('core', 'inventory'))


class NetopsDatabaseRouterTests(SimpleTestCase):
    def setUp(self):
        self.router = NetopsDatabaseRouter()

    def _model(self, app_label):
        return SimpleNamespace(_meta=SimpleNamespace(app_label=app_label))

    def test_netops_models_are_routed_to_netops_alias(self):
        model = self._model('netops_core')
        self.assertEqual(self.router.db_for_read(model), 'netops')
        self.assertEqual(self.router.db_for_write(model), 'netops')

    def test_platform_models_stay_on_default_alias(self):
        model = self._model('rbac')
        self.assertIsNone(self.router.db_for_read(model))
        self.assertIsNone(self.router.db_for_write(model))

    def test_migrations_are_split_between_databases(self):
        self.assertTrue(self.router.allow_migrate('netops', 'netops_core'))
        self.assertFalse(self.router.allow_migrate('default', 'netops_core'))
        self.assertTrue(self.router.allow_migrate('default', 'rbac'))
        self.assertFalse(self.router.allow_migrate('netops', 'rbac'))


class NetopsPaginationTests(SimpleTestCase):
    def _request(self, **params):
        return SimpleNamespace(query_params=params)

    def test_page_and_page_size_are_translated_to_limit_offset(self):
        pagination = NetopsPagination(self._request(page='3', page_size='10'))
        self.assertEqual(pagination.params(), {'limit': 10, 'offset': 20})
        self.assertEqual(pagination.envelope([], 0)['page'], 3)

    def test_limit_offset_are_accepted_for_engine_style_clients(self):
        pagination = NetopsPagination(self._request(limit='50', offset='100'))
        self.assertEqual(pagination.params(), {'limit': 50, 'offset': 100})
        self.assertEqual(pagination.page, 3)

    def test_page_size_is_clamped_to_maximum(self):
        pagination = NetopsPagination(self._request(page_size='9999'))
        self.assertEqual(pagination.limit, 200)


class NetopsSchemaSnapshotTests(SimpleTestCase):
    """基线快照必须能在 PG16 上由单个连接执行。"""

    def setUp(self):
        self.sql = (Path(settings.BASE_DIR) / 'netops' / 'schema'
                    / 'nexora_schema.sql').read_text(encoding='utf-8')

    def test_snapshot_creates_expected_table_count(self):
        self.assertEqual(self.sql.count('CREATE TABLE '), 405)

    def test_snapshot_does_not_clear_session_search_path(self):
        self.assertNotIn("set_config('search_path'", self.sql)
        self.assertTrue(self.sql.rstrip().endswith('SET search_path = public, pg_catalog;'))

    def test_snapshot_declares_required_extensions(self):
        self.assertIn('CREATE EXTENSION IF NOT EXISTS vector;', self.sql)
        self.assertIn('CREATE EXTENSION IF NOT EXISTS pg_trgm;', self.sql)


class NetopsMfaTotpTests(SimpleTestCase):
    """TOTP 纯函数测试：不建立数据库连接。"""

    moment = datetime(2026, 1, 1, 8, 0, 0, tzinfo=timezone.utc)

    def test_generated_secret_is_base32_and_unpadded(self):
        secret = mfa.generate_secret()
        self.assertGreaterEqual(len(secret), 32)
        self.assertNotIn('=', secret)
        self.assertEqual(secret, secret.upper())

    def test_totp_round_trip_matches_current_step(self):
        secret = mfa.generate_secret()
        code = mfa.totp(secret, at=self.moment)
        self.assertRegex(code, r'^\d{6}$')
        self.assertTrue(mfa.verify_code(secret, code, at=self.moment))
        self.assertEqual(
            mfa.matching_step(secret, code, at=self.moment),
            int(self.moment.timestamp() // 30),
        )

    def test_previous_step_is_accepted_inside_window(self):
        secret = mfa.generate_secret()
        previous = mfa.totp(secret, at=self.moment - timedelta(seconds=30))
        self.assertTrue(mfa.verify_code(secret, previous, at=self.moment, window=1))
        self.assertFalse(mfa.verify_code(secret, previous, at=self.moment, window=0))

    def test_invalid_codes_are_rejected(self):
        secret = mfa.generate_secret()
        self.assertIsNone(mfa.matching_step(secret, '12345', at=self.moment))
        self.assertIsNone(mfa.matching_step(secret, 'abcdef', at=self.moment))
        self.assertFalse(mfa.verify_code('not-a-base32-secret!!', '123456'))
        other = mfa.generate_secret()
        self.assertFalse(
            mfa.verify_code(other, mfa.totp(secret, at=self.moment), at=self.moment)
        )

    def test_otpauth_uri_contains_secret_and_issuer(self):
        uri = mfa.otpauth_uri('netops@example.com', 'ABC234')
        self.assertTrue(uri.startswith('otpauth://totp/'))
        self.assertIn('secret=ABC234', uri)
        self.assertIn('issuer=sxdevops', uri)
        self.assertIn('period=30', uri)


class NetopsMfaRouteTests(SimpleTestCase):
    def test_mfa_routes_are_reversible(self):
        self.assertEqual(reverse('netops-mfa-status'), '/api/netops/security/mfa/')
        self.assertEqual(
            reverse('netops-mfa-enroll'), '/api/netops/security/mfa/enroll/'
        )
        self.assertEqual(
            reverse('netops-mfa-enable'), '/api/netops/security/mfa/enable/'
        )
        self.assertEqual(
            reverse('netops-mfa-verify'), '/api/netops/security/mfa/verify/'
        )
        self.assertEqual(
            reverse('netops-mfa-disable'), '/api/netops/security/mfa/disable/'
        )