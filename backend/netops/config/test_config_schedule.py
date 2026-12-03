"""配置备份全局调度策略接口的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import schedule_ops
from netops.config import views as config_views
from netops.config.views import ConfigSchedulePreviewView, ConfigScheduleView

RUNNER = 'netops.engine.config_backup_runner'
SCHEDULE_URL = '/api/netops/schedule/'
PREVIEW_URL = '/api/netops/schedule/preview/'


def _request(data=None, params=None):
    return SimpleNamespace(
        method='PUT',
        data=data or {},
        query_params=params or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


class RouteTests(SimpleTestCase):
    def test_schedule_route_reverses(self):
        self.assertEqual(reverse('netops-config-schedule'), SCHEDULE_URL)

    def test_schedule_preview_route_reverses(self):
        self.assertEqual(reverse('netops-config-schedule-preview'), PREVIEW_URL)


class NormalizeTests(SimpleTestCase):
    def test_enabled_accepts_bool_and_strings(self):
        for value in (True, 'true', '1', 'yes', 'on', ' TRUE '):
            self.assertTrue(schedule_ops.normalize_enabled(value))
        for value in (False, 'false', '0', 'no', 'off', ' False '):
            self.assertFalse(schedule_ops.normalize_enabled(value))

    def test_enabled_rejects_other_values(self):
        for value in ('maybe', 2, None, [], {}):
            with self.assertRaisesMessage(ValueError, 'enabled 必须是布尔值'):
                schedule_ops.normalize_enabled(value)

    def test_cron_must_be_present_and_valid(self):
        self.assertEqual(schedule_ops.normalize_cron(' 0 2 * * * '), '0 2 * * *')
        with self.assertRaisesMessage(ValueError, 'cron 表达式不能为空'):
            schedule_ops.normalize_cron(' ')
        with self.assertRaisesMessage(ValueError, 'cron 表达式无效'):
            schedule_ops.normalize_cron('not a cron')

    def test_cron_length_is_bounded(self):
        with self.assertRaisesMessage(ValueError, '不能超过 100 个字符'):
            schedule_ops.normalize_cron('0 ' * 60)

    def test_preview_count_is_bounded(self):
        self.assertEqual(schedule_ops.normalize_preview_count(None), 10)
        self.assertEqual(schedule_ops.normalize_preview_count('5'), 5)
        for value in (0, 51, 'abc', True, 2.5):
            with self.assertRaisesMessage(ValueError, 'n 必须'):
                schedule_ops.normalize_preview_count(value)


class ScheduleOpsTests(SimpleTestCase):
    def test_get_projects_legacy_hour_minute(self):
        with mock.patch(f'{RUNNER}.get_schedule', return_value={'enabled': False, 'hour': 3, 'minute': 15}):
            payload = schedule_ops.get_schedule()
        self.assertEqual(payload, {'enabled': False, 'cron': '15 3 * * *'})

    def test_get_keeps_existing_cron(self):
        with mock.patch(f'{RUNNER}.get_schedule', return_value={'enabled': True, 'cron': '*/30 * * * *'}):
            payload = schedule_ops.get_schedule()
        self.assertEqual(payload, {'enabled': True, 'cron': '*/30 * * * *'})

    def test_update_saves_and_reschedules(self):
        with mock.patch(f'{RUNNER}._save_schedule_to_db') as save:
            with mock.patch(f'{RUNNER}.reschedule_backup') as reschedule:
                payload = schedule_ops.update_schedule({'enabled': 'false', 'cron': '0 4 * * *'})
        self.assertEqual(payload, {'enabled': False, 'cron': '0 4 * * *'})
        save.assert_called_once_with({'enabled': False, 'cron': '0 4 * * *'})
        reschedule.assert_called_once_with({'enabled': False, 'cron': '0 4 * * *'})

    def test_update_rejects_invalid_cron_without_saving(self):
        with mock.patch(f'{RUNNER}._save_schedule_to_db') as save:
            with self.assertRaisesMessage(ValueError, 'cron 表达式无效'):
                schedule_ops.update_schedule({'enabled': True, 'cron': 'bad'})
        save.assert_not_called()

    def test_preview_projects_devices_and_counts(self):
        engine_result = {
            'enabled': True,
            'cron': '0 2 * * *',
            'upcoming': ['2026-12-04T02:00:00+00:00'],
            'device_count': 2,
            'devices': [
                {'id': 'd1', 'hostname': 'sw1', 'ip_address': '10.0.0.1', 'platform': 'ios', 'status': 'online', 'extra': 'x'},
                {'id': 'd2', 'hostname': 'sw2', 'ip_address': '', 'platform': 'nxos', 'status': 'online'},
            ],
        }
        with mock.patch(f'{RUNNER}.preview_schedule', return_value=engine_result) as preview:
            payload = schedule_ops.get_preview('5')
        preview.assert_called_once_with(5)
        self.assertEqual(payload['upcoming'], ['2026-12-04T02:00:00+00:00'])
        self.assertEqual(payload['device_count'], 2)
        self.assertEqual(payload['devices'][0], {
            'id': 'd1', 'hostname': 'sw1', 'ip_address': '10.0.0.1',
            'platform': 'ios', 'status': 'online',
        })
        self.assertNotIn('extra', payload['devices'][0])

    def test_preview_falls_back_to_device_length(self):
        with mock.patch(f'{RUNNER}.preview_schedule', return_value={'devices': [{'id': 'd1'}]}):
            payload = schedule_ops.get_preview(None)
        self.assertEqual(payload['device_count'], 1)


class ViewTests(SimpleTestCase):
    def test_schedule_get_returns_payload(self):
        with mock.patch.object(config_views.schedule_ops, 'get_schedule', return_value={'enabled': True, 'cron': '0 2 * * *'}):
            response = ConfigScheduleView().get(_request())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {'enabled': True, 'cron': '0 2 * * *'})

    def test_schedule_put_requires_config_manage(self):
        with mock.patch('rbac.services.user_has_permissions', return_value=False):
            with self.assertRaisesMessage(PermissionDenied, '没有管理备份调度策略的权限'):
                ConfigScheduleView().put(_request({'enabled': True, 'cron': '0 2 * * *'}))

    def test_schedule_put_saves_and_writes_event(self):
        payload = {'enabled': True, 'cron': '0 3 * * *'}
        with mock.patch('rbac.services.user_has_permissions', return_value=True):
            with mock.patch.object(config_views.schedule_ops, 'update_schedule', return_value=payload) as update:
                with mock.patch.object(config_views, 'mirror_event') as mirror:
                    response = ConfigScheduleView().put(_request(payload))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        update.assert_called_once_with(payload)
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.config.schedule.update',
        )

    def test_schedule_put_maps_validation_error_to_400(self):
        with mock.patch('rbac.services.user_has_permissions', return_value=True):
            with mock.patch.object(config_views.schedule_ops, 'update_schedule', side_effect=ValueError('cron 表达式无效，请使用标准 5 段格式。')):
                with self.assertRaisesMessage(ValidationError, 'cron 表达式无效'):
                    ConfigScheduleView().put(_request({'enabled': True, 'cron': 'bad'}))

    def test_preview_passes_n_and_returns_payload(self):
        payload = {'enabled': True, 'cron': '0 2 * * *', 'upcoming': [], 'devices': [], 'device_count': 0}
        with mock.patch.object(config_views.schedule_ops, 'get_preview', return_value=payload) as getter:
            response = ConfigSchedulePreviewView().get(_request(params={'n': '5'}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        getter.assert_called_once_with('5')

    def test_preview_maps_validation_error_to_400(self):
        with mock.patch.object(config_views.schedule_ops, 'get_preview', side_effect=ValueError('n 必须在 1–50 之间。')):
            with self.assertRaisesMessage(ValidationError, 'n 必须在 1–50 之间'):
                ConfigSchedulePreviewView().get(_request(params={'n': '99'}))
