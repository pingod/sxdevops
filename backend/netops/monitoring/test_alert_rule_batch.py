"""告警规则批量启停与批量删除单元测试（不连接真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import alert_config_views, alert_rule_batch_ops
from netops.monitoring.alert_config_views import AlertConfigViewSet


def _rule(rule_id, *, enabled=True, supported=True, name=None):
    return {
        'id': rule_id,
        'name': name or f'规则 {rule_id}',
        'enabled': enabled,
        'rule_supported': supported,
        'metric_type': 'cpu' if supported else 'srv_cpu_load',
    }


def _service(rules):
    service = SimpleNamespace(
        get_rule=mock.Mock(side_effect=lambda rule_id, tenant_id: rules.get(rule_id)),
        update_rule=mock.Mock(side_effect=lambda rule_id, payload, tenant_id: {**rules[rule_id], **payload}),
        delete_rule=mock.Mock(),
    )
    return service


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        data=data or {},
        user=SimpleNamespace(username='tester'),
    )


class AlertRuleBatchRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-alert-config-batch-toggle'),
            '/api/netops/alert-config/rules/batch-toggle/',
        )
        self.assertEqual(
            reverse('netops-alert-config-batch-delete'),
            '/api/netops/alert-config/rules/batch-delete/',
        )

    def test_batch_paths_do_not_shadow_rule_detail(self):
        self.assertEqual(
            resolve('/api/netops/alert-config/rules/batch-toggle/').url_name,
            'netops-alert-config-batch-toggle',
        )
        self.assertEqual(
            resolve('/api/netops/alert-config/rules/rule-1/').url_name,
            'netops-alert-config-rule-detail',
        )


class RuleIdValidationTests(SimpleTestCase):
    def test_requires_non_empty_list(self):
        with self.assertRaisesMessage(ValueError, '必须是数组'):
            alert_rule_batch_ops._rule_ids('rule-1')
        with self.assertRaisesMessage(ValueError, '至少选择一条'):
            alert_rule_batch_ops._rule_ids(['  ', ''])

    def test_deduplicates_and_limits(self):
        self.assertEqual(
            alert_rule_batch_ops._rule_ids([' r1 ', 'r1', '', 'r2']), ['r1', 'r2'],
        )
        with self.assertRaisesMessage(ValueError, '最多处理 200'):
            alert_rule_batch_ops._rule_ids(
                [f'r{index}' for index in range(201)],
            )


class BatchToggleTests(SimpleTestCase):
    def test_only_changed_rules_are_updated(self):
        service = _service({
            'r1': _rule('r1', enabled=False),
            'r2': _rule('r2', enabled=True),
        })
        with mock.patch.object(
            alert_rule_batch_ops, '_service', return_value=service,
        ):
            result = alert_rule_batch_ops.batch_toggle(
                ['r1', 'r2', 'ghost'], True, 'tester',
            )
        self.assertEqual(result, {
            'success': True,
            'updated_count': 1,
            'unchanged_count': 1,
            'skipped_count': 1,
        })
        service.update_rule.assert_called_once_with(
            'r1', {'enabled': True, 'updated_by': 'tester'}, 'tenant-default',
        )

    def test_enable_rejects_rules_without_executor_before_writing(self):
        service = _service({
            'r1': _rule('r1', enabled=False),
            'r2': _rule('r2', enabled=False, supported=False, name='服务器规则'),
        })
        with mock.patch.object(
            alert_rule_batch_ops, '_service', return_value=service,
        ):
            with self.assertRaisesMessage(ValueError, '服务器规则'):
                alert_rule_batch_ops.batch_toggle(['r1', 'r2'], True, 'tester')
        service.update_rule.assert_not_called()

    def test_disable_allows_unsupported_rules(self):
        service = _service({'r2': _rule('r2', enabled=True, supported=False)})
        with mock.patch.object(
            alert_rule_batch_ops, '_service', return_value=service,
        ):
            result = alert_rule_batch_ops.batch_toggle(['r2'], False, 'tester')
        self.assertEqual(result['updated_count'], 1)
        service.update_rule.assert_called_once()

    def test_unknown_ids_are_skipped(self):
        service = _service({})
        with mock.patch.object(
            alert_rule_batch_ops, '_service', return_value=service,
        ):
            result = alert_rule_batch_ops.batch_toggle(['ghost'], True, 'tester')
        self.assertEqual(result['skipped_count'], 1)
        self.assertEqual(result['updated_count'], 0)
        service.update_rule.assert_not_called()


class BatchDeleteTests(SimpleTestCase):
    def test_deletes_existing_and_skips_missing(self):
        service = _service({'r1': _rule('r1')})
        with mock.patch.object(
            alert_rule_batch_ops, '_service', return_value=service,
        ):
            result = alert_rule_batch_ops.batch_delete(['r1', 'ghost'])
        self.assertEqual(result, {
            'success': True, 'deleted_count': 1, 'skipped_count': 1,
        })
        service.delete_rule.assert_called_once_with('r1', 'tenant-default')


class BatchViewTests(SimpleTestCase):
    def test_toggle_requires_boolean(self):
        request = _request({'rule_ids': ['r1'], 'enabled': 'yes'})
        with mock.patch.object(alert_config_views, '_require_manage'):
            with self.assertRaisesMessage(ValidationError, '必须是布尔值'):
                AlertConfigViewSet().batch_toggle(request)

    def test_toggle_mirrors_single_event(self):
        result = {
            'success': True, 'updated_count': 2,
            'unchanged_count': 0, 'skipped_count': 1,
        }
        with mock.patch.object(alert_config_views, '_require_manage'), mock.patch.object(
            alert_rule_batch_ops, 'batch_toggle', return_value=result,
        ) as toggle, mock.patch.object(alert_config_views, 'mirror_event') as mirrored:
            response = AlertConfigViewSet().batch_toggle(
                _request({'rule_ids': ['r1', 'r2', 'ghost'], 'enabled': True}),
            )
        self.assertEqual(response.data, result)
        toggle.assert_called_once_with(['r1', 'r2', 'ghost'], True, 'tester')
        mirrored.assert_called_once()
        self.assertEqual(
            mirrored.call_args.kwargs['action'], 'netops.alert.rule.batch_toggle',
        )

    def test_delete_mirrors_single_event(self):
        result = {'success': True, 'deleted_count': 1, 'skipped_count': 0}
        with mock.patch.object(alert_config_views, '_require_manage'), mock.patch.object(
            alert_rule_batch_ops, 'batch_delete', return_value=result,
        ) as delete, mock.patch.object(alert_config_views, 'mirror_event') as mirrored:
            response = AlertConfigViewSet().batch_delete(
                _request({'rule_ids': ['r1']}),
            )
        self.assertEqual(response.data, result)
        delete.assert_called_once_with(['r1'])
        self.assertEqual(
            mirrored.call_args.kwargs['action'], 'netops.alert.rule.batch_delete',
        )
