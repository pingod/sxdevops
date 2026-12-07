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

class _FakeCursor:
    def __init__(self, rows=None, rowcount=0):
        self.rows = list(rows or [])
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class _FakeConnection:
    def __init__(self, cursors):
        self.cursors = list(cursors)
        self.calls = []
        self.committed = False

    def execute(self, sql, params=()):
        self.calls.append((sql, list(params)))
        return self.cursors.pop(0)

    def commit(self):
        self.committed = True


class NetopsNotificationServiceTests(SimpleTestCase):
    def _call(self, cursors):
        import contextlib
        from unittest import mock

        from netops.core import notifications

        conn = _FakeConnection(cursors)
        patcher = mock.patch.object(
            notifications.db, 'engine_connection',
            return_value=contextlib.nullcontext(conn),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        return conn

    def test_notify_users_skips_actor_and_duplicate_ids(self):
        from netops.core import notifications

        conn = self._call([_FakeCursor(rowcount=1)])
        inserted = notifications.notify_users(
            ['u-1', 'u-1', 'u-2', ''], exclude_user_id='u-2',
            category='change_order', title='待初审',
        )
        self.assertEqual(inserted, 1)
        self.assertEqual(len(conn.calls), 1)
        self.assertEqual(conn.calls[0][1][1], 'u-1')
        self.assertIn('ON CONFLICT DO NOTHING', conn.calls[0][0])
        self.assertTrue(conn.committed)

    def test_notify_users_requires_title(self):
        from netops.core import notifications

        self._call([])
        with self.assertRaisesMessage(ValueError, '消息标题不能为空'):
            notifications.notify_users(['u-1'], category='system')

    def test_notify_users_rejects_unknown_category(self):
        from netops.core import notifications

        self._call([])
        with self.assertRaisesMessage(ValueError, '不支持的消息分类'):
            notifications.notify_users(['u-1'], category='spam', title='T')

    def test_list_notifications_envelope(self):
        from netops.core import notifications

        created = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
        conn = self._call([
            _FakeCursor([{'total': 3}]),
            _FakeCursor([{'total': 2}]),
            _FakeCursor([{
                'id': 'n-1', 'category': 'change_order', 'title': '待初审',
                'body': '', 'link': '/netops/change-orders', 'ref_type': 'change_order',
                'ref_id': 'o-1', 'read_at': None, 'created_at': created,
            }]),
        ])
        payload = notifications.list_notifications(
            {'id': 'sx-tester'}, {'page': '2', 'page_size': '5', 'unread': '1'},
        )
        self.assertEqual(payload['total'], 3)
        self.assertEqual(payload['unread'], 2)
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['items'][0]['read'], False)
        self.assertEqual(payload['items'][0]['created_at'], '2026-12-01T08:00:00+00:00')
        self.assertIn('read_at IS NULL', conn.calls[2][0])
        self.assertEqual(conn.calls[2][1][-2:], [5, 5])

    def test_list_notifications_rejects_unknown_category(self):
        from netops.core import notifications

        self._call([])
        with self.assertRaisesMessage(ValueError, '不支持的消息分类'):
            notifications.list_notifications(
                {'id': 'sx-tester'}, {'category': 'unknown'},
            )

    def test_summary_totals_categories(self):
        from netops.core import notifications

        self._call([_FakeCursor([
            {'category': 'change_order', 'total': 3, 'unread': 2},
            {'category': 'sla', 'total': 1, 'unread': 1},
        ])])
        payload = notifications.summary({'id': 'sx-tester'})
        self.assertEqual(payload['total'], 4)
        self.assertEqual(payload['unread'], 3)
        self.assertEqual(len(payload['categories']), 2)

    def test_mark_read_scopes_to_owner(self):
        from netops.core import notifications

        read_at = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
        conn = self._call([_FakeCursor([{
            'id': 'n-1', 'category': 'playbook', 'title': '待审批', 'body': '',
            'link': '/netops/playbooks', 'ref_type': 'playbook_execution',
            'ref_id': 'e-1', 'read_at': read_at, 'created_at': read_at,
        }])])
        payload = notifications.mark_read({'id': 'sx-tester'}, 'n-1')
        self.assertTrue(payload['read'])
        self.assertEqual(conn.calls[0][1], ['n-1', 'sx-tester'])

    def test_mark_read_missing_message_raises(self):
        from netops.core import notifications

        self._call([_FakeCursor([])])
        with self.assertRaisesMessage(LookupError, '消息不存在'):
            notifications.mark_read({'id': 'sx-tester'}, 'n-404')

    def test_mark_all_read_returns_updated(self):
        from netops.core import notifications

        self._call([_FakeCursor([], rowcount=4)])
        self.assertEqual(notifications.mark_all_read({'id': 'sx-tester'}), {'updated': 4})

    def test_delete_notification_scopes_to_owner(self):
        from netops.core import notifications

        conn = self._call([_FakeCursor([], rowcount=1)])
        self.assertEqual(
            notifications.delete_notification({'id': 'sx-tester'}, 'n-1'),
            {'deleted': 1},
        )
        self.assertEqual(conn.calls[0][1], ['n-1', 'sx-tester'])

    def test_delete_missing_message_raises(self):
        from netops.core import notifications

        self._call([_FakeCursor([], rowcount=0)])
        with self.assertRaisesMessage(LookupError, '消息不存在'):
            notifications.delete_notification({'id': 'sx-tester'}, 'n-404')

    def test_clear_read_notifications_scopes_query(self):
        from netops.core import notifications

        conn = self._call([_FakeCursor([], rowcount=3)])
        payload = notifications.clear_notifications({'id': 'sx-tester'})
        self.assertEqual(payload, {'deleted': 3, 'scope': 'read'})
        self.assertIn('read_at IS NOT NULL', conn.calls[0][0])

    def test_clear_all_notifications(self):
        from netops.core import notifications

        conn = self._call([_FakeCursor([], rowcount=5)])
        payload = notifications.clear_notifications({'id': 'sx-tester'}, 'all')
        self.assertEqual(payload['deleted'], 5)
        self.assertNotIn('read_at IS NOT NULL', conn.calls[0][0])

    def test_clear_rejects_unknown_scope(self):
        from netops.core import notifications

        self._call([])
        with self.assertRaisesMessage(ValueError, '清理范围仅支持'):
            notifications.clear_notifications({'id': 'sx-tester'}, 'old')


class NetopsNotificationRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(reverse('netops-notification-list'), '/api/netops/notifications/')
        self.assertEqual(
            reverse('netops-notification-summary'), '/api/netops/notifications/summary/'
        )
        self.assertEqual(
            reverse('netops-notification-read', args=['n-1']),
            '/api/netops/notifications/n-1/read/',
        )
        self.assertEqual(
            reverse('netops-notification-read-all'),
            '/api/netops/notifications/read-all/',
        )
        self.assertEqual(
            reverse('netops-notification-clear'),
            '/api/netops/notifications/clear/',
        )
        self.assertEqual(
            reverse('netops-notification-detail', args=['n-1']),
            '/api/netops/notifications/n-1/',
        )

    def test_view_permission_mapping(self):
        from netops.core.notification_views import NetopsNotificationViewSet

        self.assertEqual(
            NetopsNotificationViewSet.rbac_permissions['list'], 'netops.view'
        )
        self.assertEqual(
            NetopsNotificationViewSet.rbac_permissions['read_all'], 'netops.view'
        )
        self.assertEqual(
            NetopsNotificationViewSet.rbac_permissions['destroy'], 'netops.view'
        )
        self.assertEqual(
            NetopsNotificationViewSet.rbac_permissions['clear'], 'netops.view'
        )


class EngineExceptionTranslationTests(SimpleTestCase):
    def test_status_429_maps_to_throttled(self):
        from rest_framework.exceptions import Throttled
        from netops.core.views import translate_engine_exception
        exc = Exception('slow down')
        exc.status_code = 429
        self.assertIsInstance(translate_engine_exception(exc), Throttled)

    def test_key_error_maps_to_validation(self):
        from rest_framework.exceptions import ValidationError
        from netops.core.views import translate_engine_exception
        self.assertIsInstance(
            translate_engine_exception(KeyError('missing')),
            ValidationError,
        )


class NetopsMigrationGraphTests(SimpleTestCase):
    def test_core_migrations_have_single_leaf(self):
        from django.db.migrations.loader import MigrationLoader

        graph = MigrationLoader(None, ignore_no_migrations=True).graph
        self.assertEqual(len(graph.leaf_nodes('netops_core')), 1)
