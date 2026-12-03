"""配置快照全局保留策略接口的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import retention_ops
from netops.config import views as config_views
from netops.config.views import ConfigRetentionView

RUNNER = 'netops.engine.config_backup_runner'
URL = '/api/netops/retention/'


def _request(data=None):
    return SimpleNamespace(
        method='PUT',
        data=data or {},
        query_params={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


class RouteTests(SimpleTestCase):
    def test_retention_route_reverses(self):
        self.assertEqual(reverse('netops-config-retention'), URL)


class NormalizeTests(SimpleTestCase):
    def test_defaults_fill_missing_fields(self):
        self.assertEqual(
            retention_ops.normalize({}),
            {'max_days': 90, 'max_per_device': 30},
        )

    def test_accepts_integers_strings_and_integral_floats(self):
        self.assertEqual(
            retention_ops.normalize({'max_days': '180', 'max_per_device': 45.0}),
            {'max_days': 180, 'max_per_device': 45},
        )

    def test_rejects_booleans(self):
        for field in ('max_days', 'max_per_device'):
            with self.assertRaisesMessage(ValueError, '必须是 1–'):
                retention_ops.normalize({field: True})

    def test_rejects_non_integers(self):
        for value in ('abc', 1.5, '2.5', [], {}):
            with self.assertRaisesMessage(ValueError, '必须是 1–'):
                retention_ops.normalize({'max_days': value})

    def test_rejects_out_of_range(self):
        with self.assertRaisesMessage(ValueError, '必须在 1–3650 之间'):
            retention_ops.normalize({'max_days': 0})
        with self.assertRaisesMessage(ValueError, '必须在 1–3650 之间'):
            retention_ops.normalize({'max_days': 3651})
        with self.assertRaisesMessage(ValueError, '必须在 1–5000 之间'):
            retention_ops.normalize({'max_per_device': 5001})

    def test_non_mapping_payload_uses_defaults(self):
        self.assertEqual(
            retention_ops.normalize(None),
            {'max_days': 90, 'max_per_device': 30},
        )


class RetentionOpsTests(SimpleTestCase):
    def test_get_projects_engine_payload(self):
        with mock.patch(f'{RUNNER}._get_retention_from_db', return_value={'max_days': 30, 'max_per_device': 5, 'extra': 'x'}):
            payload = retention_ops.get_retention()
        self.assertEqual(payload, {'max_days': 30, 'max_per_device': 5})

    def test_get_clamps_and_defaults(self):
        with mock.patch(f'{RUNNER}._get_retention_from_db', return_value={'max_days': 99999, 'max_per_device': 'bad'}):
            payload = retention_ops.get_retention()
        self.assertEqual(payload, {'max_days': 3650, 'max_per_device': 30})

    def test_update_saves_and_echoes(self):
        with mock.patch(f'{RUNNER}._save_retention_to_db') as save:
            payload = retention_ops.update_retention({'max_days': 120, 'max_per_device': 20})
        self.assertEqual(payload, {'max_days': 120, 'max_per_device': 20})
        save.assert_called_once_with({'max_days': 120, 'max_per_device': 20})

    def test_update_does_not_save_invalid_payload(self):
        with mock.patch(f'{RUNNER}._save_retention_to_db') as save:
            with self.assertRaises(ValueError):
                retention_ops.update_retention({'max_days': 0})
        save.assert_not_called()


class ViewTests(SimpleTestCase):
    def test_get_returns_retention(self):
        with mock.patch.object(config_views.retention_ops, 'get_retention', return_value={'max_days': 90, 'max_per_device': 30}):
            response = ConfigRetentionView().get(_request())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {'max_days': 90, 'max_per_device': 30})

    def test_put_requires_config_manage(self):
        with mock.patch('rbac.services.user_has_permissions', return_value=False):
            with self.assertRaisesMessage(PermissionDenied, '没有管理配置保留策略的权限'):
                ConfigRetentionView().put(_request({'max_days': 30}))

    def test_put_saves_and_writes_event(self):
        payload = {'max_days': 30, 'max_per_device': 10}
        with mock.patch('rbac.services.user_has_permissions', return_value=True):
            with mock.patch.object(config_views.retention_ops, 'update_retention', return_value=payload) as update:
                with mock.patch.object(config_views, 'mirror_event') as mirror:
                    response = ConfigRetentionView().put(_request({'max_days': 30, 'max_per_device': 10}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        update.assert_called_once_with({'max_days': 30, 'max_per_device': 10})
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.config.retention.update',
        )

    def test_put_maps_validation_error_to_400(self):
        with mock.patch('rbac.services.user_has_permissions', return_value=True):
            with mock.patch.object(config_views.retention_ops, 'update_retention', side_effect=ValueError('保留天数 必须在 1–3650 之间。')):
                with self.assertRaisesMessage(ValidationError, '必须在 1–3650 之间'):
                    ConfigRetentionView().put(_request({'max_days': 0}))
