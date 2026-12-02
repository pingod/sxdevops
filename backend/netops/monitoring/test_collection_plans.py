"""设备采集计划与 NSOT 模板管理单元测试（不连接真实数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsConflict
from netops.monitoring import collection_plan_ops
from netops.monitoring.collection_plan_views import CollectionPlanViewSet

SERVICE = 'netops.engine.services.collection_plan_service'
PREVIEW = 'netops.engine.services.nsot_collection_preview_service'

_TEMPLATE_ROW = {
    'id': 'nsot-0123456789ab',
    'name_zh': '接入交换机模板',
    'name_en': 'Access switch template',
    'description_zh': '示例说明',
    'description_en': 'example',
    'collector_keys': ['lldp', 'mac_table', 'vlan'],
    'builtin': 0,
    'created_by': 'sx-demo',
    'created_at': '2026-12-02T00:00:00+00:00',
    'updated_at': '2026-12-02T00:00:00+00:00',
}

_DEVICE_ROW = {
    'id': 'dev-1',
    'hostname': 'edge-1',
    'ip_address': '192.0.2.10',
    'platform': 'ios',
    'role': 'switch',
    'status': 'online',
    'site': 'site-1',
    'site_id': 'site-1',
    'collection_policy_json': '{"template":"basic","collectors":{"arp":true}}',
    'tenant_id': 'tenant-secret',
}

_PLAN = {
    'profile': 'switch',
    'role': 'switch',
    'platform': 'ios',
    'template_id': 'basic',
    'template_name_zh': '基础监控',
    'template_name_en': 'Basic monitoring',
    'defaults': {'reachability': True, 'arp': False},
    'overrides': {'arp': True},
    'effective': {'reachability': True, 'arp': True},
    'ignored_overrides': ['legacy_key'],
    'metadata': {'password': 'should-not-leak'},
}


class _FakeConn:
    def __init__(self, rows=None, fetched=None, rowcount=1):
        self.calls = []
        self.rows = list(rows or [])
        self.fetched = list(fetched or [])
        self.rowcount = rowcount
        self.committed = 0
        self.rolled_back = 0

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return self

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.fetched.pop(0) if self.fetched else None

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1


@contextmanager
def _fake_connection(conn):
    yield conn


def _scope(site_ids=None, device_group_ids=None, tenant_id=None):
    return SimpleNamespace(
        tenant_id=tenant_id,
        site_ids=site_ids,
        device_group_ids=device_group_ids,
    )


class CollectionPlanRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        base = '/api/netops/collection-plans/'
        self.assertEqual(reverse('netops-collection-plan-list'), base)
        self.assertEqual(
            reverse('netops-collection-plan-catalog'), base + 'catalog/',
        )
        self.assertEqual(
            reverse('netops-collection-plan-templates'), base + 'templates/',
        )
        self.assertEqual(
            reverse(
                'netops-collection-plan-template-detail',
                kwargs={'template_id': 'nsot-1'},
            ),
            base + 'templates/nsot-1/',
        )
        self.assertEqual(
            reverse('netops-collection-plan-operation-catalog'),
            base + 'operation-catalog/',
        )
        self.assertEqual(
            reverse('netops-collection-plan-bulk-options'),
            base + 'bulk-options/',
        )
        self.assertEqual(
            reverse(
                'netops-collection-plan-by-ip', kwargs={'ip': '192.0.2.10'},
            ),
            base + 'by-ip/192.0.2.10/',
        )
        self.assertEqual(
            reverse('netops-collection-plan-bulk-preview'),
            base + 'bulk-preview/',
        )
        self.assertEqual(
            reverse('netops-collection-plan-bulk-apply'),
            base + 'bulk-apply/',
        )
        self.assertEqual(
            reverse('netops-collection-plan-device-plans'),
            base + 'device-plans/',
        )
        self.assertEqual(
            reverse(
                'netops-collection-plan-device-plan-detail',
                kwargs={'device_id': 'dev-1'},
            ),
            base + 'device-plans/dev-1/',
        )
        self.assertEqual(
            reverse(
                'netops-collection-plan-device-plan-reset',
                kwargs={'device_id': 'dev-1'},
            ),
            base + 'device-plans/dev-1/reset/',
        )

    def test_routes_resolve_to_viewset(self):
        for path in (
            '/api/netops/collection-plans/',
            '/api/netops/collection-plans/catalog/',
            '/api/netops/collection-plans/bulk-apply/',
            '/api/netops/collection-plans/device-plans/dev-1/reset/',
        ):
            self.assertIs(resolve(path).func.cls, CollectionPlanViewSet)

    def test_permissions_and_module(self):
        self.assertEqual(CollectionPlanViewSet.netops_module, 'monitoring')
        self.assertEqual(
            CollectionPlanViewSet.required_permissions,
            ('netops.monitoring.view',),
        )
        self.assertEqual(
            CollectionPlanViewSet.required_write_permissions,
            ('netops.monitoring.manage',),
        )
        mapping = CollectionPlanViewSet.rbac_permissions
        for action_name in (
            'list', 'catalog', 'templates', 'template_detail',
            'operation_catalog', 'bulk_options', 'by_ip', 'device_plans',
            'device_plan_detail',
        ):
            self.assertEqual(mapping[action_name], 'netops.monitoring.view')
        for action_name in ('bulk_preview', 'bulk_apply', 'device_plan_reset'):
            self.assertEqual(mapping[action_name], 'netops.monitoring.manage')


class CollectionPlanValidationTests(SimpleTestCase):
    def test_page_defaults_and_bounds(self):
        self.assertEqual(collection_plan_ops.page_params({}), (1, 50))
        self.assertEqual(
            collection_plan_ops.page_params({'page': '2', 'limit': '10'}),
            (2, 10),
        )
        with self.assertRaisesMessage(ValueError, 'page 必须是正整数'):
            collection_plan_ops.page_params({'page': '0'})
        with self.assertRaisesMessage(ValueError, '1 到 200'):
            collection_plan_ops.page_params({'page_size': '500'})

    def test_template_error_messages_are_localized(self):
        self.assertEqual(
            collection_plan_ops._template_error('name_zh and name_en are required'),
            '模板中英文名称均不能为空。',
        )
        self.assertEqual(
            collection_plan_ops._template_error(
                'unsupported collector keys: foo, bar',
            ),
            '不支持的采集器：foo, bar。',
        )
        self.assertEqual(
            collection_plan_ops._template_error('template payload must be an object'),
            '模板内容必须是对象。',
        )
        self.assertEqual(
            collection_plan_ops._template_error('something else'),
            '模板内容不合法。',
        )

    def test_policy_and_bulk_error_messages_are_localized(self):
        self.assertEqual(
            collection_plan_ops._policy_error(
                "unknown collection template 'weird'",
            ),
            '未知的采集模板：weird。',
        )
        self.assertEqual(
            collection_plan_ops._policy_error(
                "collector 'arp' must be enabled/disabled or boolean",
            ),
            '采集器 arp 的开关必须是布尔值或 enabled/disabled。',
        )
        self.assertEqual(
            collection_plan_ops._bulk_error(
                "operation must be 'apply' or 'reset'",
            ),
            'operation 仅支持 apply 或 reset。',
        )
        self.assertEqual(
            collection_plan_ops._bulk_error(
                'ip must be a valid IPv4 or IPv6 address',
            ),
            'IP 地址不合法，请输入有效的 IPv4 或 IPv6 地址。',
        )
        self.assertEqual(
            collection_plan_ops._bulk_error("filter 'site' must be a string"),
            '筛选字段 site 必须是字符串。',
        )

    def test_template_payload_validation_maps_engine_error(self):
        service = mock.Mock()
        service.validate_nsot_template_payload.side_effect = ValueError(
            'unsupported collector keys: nope',
        )
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ):
            with self.assertRaisesMessage(ValueError, '不支持的采集器：nope'):
                collection_plan_ops._normalized_template({'name_zh': 'a'})


class CollectionPlanCatalogTests(SimpleTestCase):
    def test_catalog_shapes_whitelist(self):
        service = mock.Mock()
        service.collection_catalog.return_value = [
            {'key': 'lldp', 'name_zh': 'LLDP 邻居', 'transport': 'snmp',
             'default_interval': '24h', 'extra': 'drop'},
        ]
        service.collection_templates.return_value = [dict(_TEMPLATE_ROW)]
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ):
            payload = collection_plan_ops.catalog(_FakeConn())
        self.assertEqual(payload['catalog'][0]['key'], 'lldp')
        self.assertNotIn('extra', payload['catalog'][0])
        template = payload['templates'][0]
        self.assertEqual(template['id'], 'nsot-0123456789ab')
        self.assertFalse(template['builtin'])
        self.assertTrue(template['editable'])
        self.assertNotIn('created_by', template)
        self.assertNotIn('sx-demo', str(template))

    def test_create_template_inserts_and_returns_managed_row(self):
        service = mock.Mock()
        service.validate_nsot_template_payload.return_value = {
            'name_zh': '接入交换机模板',
            'name_en': 'Access switch template',
            'description_zh': '示例说明',
            'description_en': 'example',
            'collector_keys': ['lldp', 'vlan'],
        }
        conn = _FakeConn()
        service.collection_templates.side_effect = lambda _conn: [
            dict(_TEMPLATE_ROW, id=conn.calls[0][1][0]),
        ]
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ):
            created = collection_plan_ops.create_template(
                conn, {'name_zh': '接入交换机模板'}, 'sx-demo',
            )
        self.assertTrue(created['id'].startswith('nsot-'))
        self.assertEqual(conn.committed, 1)
        sql, params = conn.calls[0]
        self.assertIn('INSERT INTO nsot_collection_templates', sql)
        self.assertEqual(params[1], '接入交换机模板')
        self.assertTrue(str(params[0]).startswith('nsot-'))
        self.assertEqual(params[6], 'sx-demo')

    def test_update_template_missing_raises_lookup_error(self):
        service = mock.Mock()
        service.validate_nsot_template_payload.return_value = {
            'name_zh': 'a', 'name_en': 'a', 'description_zh': '',
            'description_en': '', 'collector_keys': [],
        }
        conn = _FakeConn(fetched=[None])
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ):
            with self.assertRaisesMessage(LookupError, 'NSOT 采集模板不存在'):
                collection_plan_ops.update_template(conn, 'nsot-x', {})

    def test_delete_template_reports_builtin_flag(self):
        service = mock.Mock()
        conn = _FakeConn(fetched=[{'builtin': 1}])
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ):
            result = collection_plan_ops.delete_template(conn, 'nsot-x')
        self.assertEqual(result, {'deleted': True, 'id': 'nsot-x', 'builtin': True})
        self.assertEqual(conn.committed, 1)

    def test_operation_catalog_shapes_commands(self):
        preview = mock.Mock()
        preview.build_operation_catalog.return_value = {
            'templates': [dict(_TEMPLATE_ROW, condition='', dynamic=False)],
            'profiles': [{
                'id': 'profile-1', 'platform_code': 'ios', 'name_zh': 'Cisco IOS',
                'name_en': 'Cisco IOS', 'vendor': 'Cisco', 'parser_platform': 'ios',
                'release_number': '1.0', 'release_status': 'PUBLISHED',
                'secret': 'drop',
            }],
            'selected_profile': None,
            'operations': [{
                'collector_key': 'lldp', 'quick_ops_category': 'neighbors',
                'quick_ops_categories': ['neighbors'], 'label': 'LLDP 邻居',
                'transport': 'snmp', 'applicable_templates': ['basic'],
                'action_code': 'show_lldp', 'action_bound': True,
                'status': 'supported', 'condition': '', 'dynamic': False,
                'commands': [{
                    'action_code': 'show_lldp', 'command': 'show lldp neighbors',
                    'command_source': 'platform_registry', 'textfsm_template': 'cisco_ios_show_lldp',
                    'textfsm_source': 'builtin', 'status': 'supported',
                    'condition': None, 'extra': 'drop',
                }],
            }],
        }
        with mock.patch.object(
            collection_plan_ops, '_preview_service', return_value=preview,
        ):
            payload = collection_plan_ops.operation_catalog(
                _FakeConn(), {'id': 'sx-demo'}, {'role': 'switch'},
            )
        preview.build_operation_catalog.assert_called_once()
        kwargs = preview.build_operation_catalog.call_args.kwargs
        self.assertEqual(kwargs['role'], 'switch')
        self.assertIsNone(kwargs['platform_profile_id'])
        self.assertNotIn('secret', payload['profiles'][0])
        command = payload['operations'][0]['commands'][0]
        self.assertEqual(command['command'], 'show lldp neighbors')
        self.assertNotIn('extra', command)

    def test_operation_catalog_permission_error_propagates(self):
        preview = mock.Mock()
        preview.build_operation_catalog.side_effect = PermissionError(
            'Insufficient permission for the device scope',
        )
        with mock.patch.object(
            collection_plan_ops, '_preview_service', return_value=preview,
        ):
            with self.assertRaises(PermissionError):
                collection_plan_ops.operation_catalog(
                    _FakeConn(), {'id': 'sx-demo'}, {},
                )


class CollectionPlanBulkTests(SimpleTestCase):
    def test_bulk_options_forward_scope_and_shape(self):
        service = mock.Mock()
        service.bulk_collection_plan_options.return_value = {
            'sites': [{'value': 'site-1', 'label': '示例站点', 'count': 3}],
            'roles': [{'value': 'switch', 'count': 2}],
        }
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope',
            return_value=_scope(site_ids=('site-1',)),
        ):
            payload = collection_plan_ops.bulk_options(_FakeConn(), {})
        kwargs = service.bulk_collection_plan_options.call_args.kwargs
        self.assertEqual(kwargs['site_ids'], ('site-1',))
        self.assertEqual(payload['sites'][0]['label'], '示例站点')
        self.assertEqual(payload['roles'][0]['label'], 'switch')

    def test_plan_by_ip_multiple_devices_conflicts(self):
        service = mock.Mock()
        service.MultipleDevicesForIPAddress = type(
            'MultipleDevicesForIPAddress', (ValueError,), {},
        )
        service.collection_plan_for_ip.side_effect = service.MultipleDevicesForIPAddress(
            'multiple devices use this IP address',
        )
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            with self.assertRaisesMessage(
                collection_plan_ops.PlanConflict, '多个授权设备使用该 IP',
            ):
                collection_plan_ops.plan_by_ip(_FakeConn(), {}, '192.0.2.10')

    def test_plan_by_ip_missing_device(self):
        service = mock.Mock()
        service.MultipleDevicesForIPAddress = type(
            'MultipleDevicesForIPAddress', (ValueError,), {},
        )
        service.collection_plan_for_ip.return_value = None
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            with self.assertRaisesMessage(LookupError, '设备不存在'):
                collection_plan_ops.plan_by_ip(_FakeConn(), {}, '192.0.2.10')

    def test_plan_by_ip_invalid_address(self):
        service = mock.Mock()
        service.MultipleDevicesForIPAddress = type(
            'MultipleDevicesForIPAddress', (ValueError,), {},
        )
        service.collection_plan_for_ip.side_effect = ValueError(
            'ip must be a valid IPv4 or IPv6 address',
        )
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            with self.assertRaisesMessage(ValueError, 'IP 地址不合法'):
                collection_plan_ops.plan_by_ip(_FakeConn(), {}, 'bad')

    def test_plan_by_ip_shapes_whitelist(self):
        service = mock.Mock()
        service.MultipleDevicesForIPAddress = type(
            'MultipleDevicesForIPAddress', (ValueError,), {},
        )
        service.collection_plan_for_ip.return_value = {
            'device': dict(_DEVICE_ROW),
            'plan': dict(_PLAN),
        }
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            payload = collection_plan_ops.plan_by_ip(
                _FakeConn(), {}, '192.0.2.10',
            )
        self.assertEqual(payload['device']['hostname'], 'edge-1')
        self.assertNotIn('tenant_id', payload['device'])
        self.assertNotIn('metadata', payload['plan'])
        self.assertNotIn('should-not-leak', str(payload))
        self.assertNotIn('tenant-secret', str(payload))

    def test_bulk_scope_is_fail_closed(self):
        service = mock.Mock()
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope',
            return_value=_scope(site_ids=(), device_group_ids=()),
        ):
            with self.assertRaisesMessage(PermissionError, '没有可管理设备'):
                collection_plan_ops.bulk_preview(_FakeConn(), {}, {})
        service.preview_bulk_collection_plan.assert_not_called()

    def test_bulk_preview_forwards_and_shapes(self):
        service = mock.Mock()
        service.preview_bulk_collection_plan.return_value = {
            'matched_count': 4,
            'overridden_count': 1,
            'sample': [{
                'device_id': 'dev-1', 'hostname': 'edge-1',
                'ip_address': '192.0.2.10', 'role': 'switch',
                'site': 'site-1', 'platform': 'ios',
                'current_template': 'basic', 'tenant_id': 'tenant-secret',
            }],
            'snapshot_token': 'token-1',
            'operation': 'apply',
            'template_id': 'layer2_switch',
        }
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope',
            return_value=_scope(site_ids=('site-1',)),
        ):
            payload = collection_plan_ops.bulk_preview(
                _FakeConn(), {}, {
                    'operation': 'apply',
                    'template_id': 'layer2_switch',
                    'filters': {'site': 'site-1'},
                },
            )
        kwargs = service.preview_bulk_collection_plan.call_args.kwargs
        self.assertEqual(kwargs['operation'], 'apply')
        self.assertEqual(kwargs['filters'], {'site': 'site-1'})
        self.assertEqual(kwargs['site_ids'], ('site-1',))
        self.assertEqual(payload['matched_count'], 4)
        self.assertEqual(payload['snapshot_token'], 'token-1')
        self.assertNotIn('tenant-secret', str(payload))

    def test_bulk_apply_stale_snapshot_conflicts(self):
        service = mock.Mock()
        service.BulkSnapshotConflict = type(
            'BulkSnapshotConflict', (ValueError,), {},
        )
        service.apply_bulk_collection_plan.side_effect = (
            service.BulkSnapshotConflict('bulk preview is stale; create a new preview')
        )
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            with self.assertRaisesMessage(
                collection_plan_ops.PlanConflict, '批量预览已过期',
            ):
                collection_plan_ops.bulk_apply(
                    _FakeConn(), {}, {
                        'operation': 'apply', 'template_id': 'basic',
                        'filters': {'site': 'site-1'},
                        'snapshot_token': 'token-1',
                    },
                )

    def test_bulk_apply_target_changed_conflicts(self):
        service = mock.Mock()
        service.BulkSnapshotConflict = type(
            'BulkSnapshotConflict', (ValueError,), {},
        )
        service.apply_bulk_collection_plan.side_effect = (
            service.BulkSnapshotConflict('bulk target changed; create a new preview')
        )
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            with self.assertRaisesMessage(
                collection_plan_ops.PlanConflict, '批量目标已变化',
            ):
                collection_plan_ops.bulk_apply(_FakeConn(), {}, {})

    def test_bulk_apply_maps_engine_validation(self):
        service = mock.Mock()
        service.BulkSnapshotConflict = type(
            'BulkSnapshotConflict', (ValueError,), {},
        )
        service.apply_bulk_collection_plan.side_effect = ValueError(
            'snapshot_token is required',
        )
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            with self.assertRaisesMessage(ValueError, 'snapshot_token 不能为空'):
                collection_plan_ops.bulk_apply(_FakeConn(), {}, {})


class CollectionPlanDeviceTests(SimpleTestCase):
    def test_list_device_plans_paginates_and_filters(self):
        service = mock.Mock()
        service.resolve_collection_plan.return_value = dict(_PLAN)
        rows = [
            dict(_DEVICE_ROW),
            dict(_DEVICE_ROW, id='dev-2', hostname='core-2',
                 ip_address='198.51.100.7'),
        ]
        conn = _FakeConn(rows=rows)
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            payload = collection_plan_ops.list_device_plans(
                conn, {}, {'q': 'core', 'page_size': '1'},
            )
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['page_size'], 1)
        self.assertEqual(payload['items'][0]['device']['id'], 'dev-2')
        self.assertNotIn('tenant-secret', str(payload))

    def test_get_device_plan_missing_device(self):
        conn = _FakeConn(fetched=[None])
        with mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            with self.assertRaisesMessage(LookupError, '设备不存在'):
                collection_plan_ops.get_device_plan(conn, {}, 'dev-x')

    def test_update_device_plan_switches_template_and_clears_overrides(self):
        service = mock.Mock()
        service.validate_policy.return_value = {
            'template': 'layer2_switch', 'collectors': {}, 'ignored_keys': [],
        }
        service.parse_collection_policy.return_value = {
            'template': 'basic', 'collectors': {'arp': True},
            'monitoring': [{'module': 'ifmib'}],
        }
        service.resolve_collection_plan.side_effect = [
            dict(_PLAN),
            dict(_PLAN, template_id='layer2_switch'),
        ]
        conn = _FakeConn(
            fetched=[dict(_DEVICE_ROW), dict(
                _DEVICE_ROW,
                collection_policy_json='{"template":"layer2_switch","collectors":{},"monitoring":[{"module":"ifmib"}]}',
            )],
        )
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            payload = collection_plan_ops.update_device_plan(
                conn, {}, 'dev-1', {'policy': {'template': 'layer2_switch'}},
            )
        sql, params = conn.calls[-2]
        self.assertIn('UPDATE devices', sql)
        stored = params[0]
        self.assertIn('"template": "layer2_switch"', stored)
        self.assertIn('"collectors": {}', stored)
        self.assertIn('"monitoring"', stored)
        self.assertEqual(conn.committed, 1)
        self.assertEqual(payload['device_id'], 'dev-1')

    def test_update_device_plan_requires_object_policy(self):
        with mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            with self.assertRaisesMessage(ValueError, '采集策略必须是对象'):
                collection_plan_ops.update_device_plan(
                    _FakeConn(), {}, 'dev-1', {'policy': 'bad'},
                )

    def test_reset_device_plan_writes_role_default(self):
        service = mock.Mock()
        service.parse_collection_policy.return_value = {
            'template': 'role_default', 'collectors': {},
        }
        service.resolve_collection_plan.return_value = dict(
            _PLAN, template_id='role_default',
        )
        conn = _FakeConn(
            fetched=[dict(_DEVICE_ROW), dict(
                _DEVICE_ROW,
                collection_policy_json='{"template":"role_default","collectors":{}}',
            )],
        )
        with mock.patch.object(
            collection_plan_ops, '_service', return_value=service,
        ), mock.patch.object(
            collection_plan_ops, '_scope', return_value=_scope(),
        ):
            payload = collection_plan_ops.reset_device_plan(conn, {}, 'dev-1')
        _sql, params = conn.calls[-2]
        self.assertEqual(
            params[0], '{"template": "role_default", "collectors": {}}',
        )
        self.assertEqual(payload['plan']['template_id'], 'role_default')


class CollectionPlanViewTests(SimpleTestCase):
    def _view(self, action_name):
        view = CollectionPlanViewSet()
        view.action = action_name
        return view

    def test_catalog_view_returns_payload(self):
        payload = {'catalog': [], 'templates': []}
        view = self._view('catalog')
        with mock.patch(
            'netops.monitoring.collection_plan_views.engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn()),
        ), mock.patch(
            'netops.monitoring.collection_plan_views.collection_plan_ops',
        ) as ops, mock.patch.object(
            CollectionPlanViewSet, 'netops_user', return_value={'id': 'sx-demo'},
        ):
            ops.catalog.return_value = payload
            response = view.catalog(SimpleNamespace())
        self.assertEqual(response.data, payload)

    def test_create_template_returns_201_and_mirrors(self):
        created = {'id': 'nsot-1', 'name_zh': '模板', 'collector_keys': ['lldp']}
        view = self._view('templates')
        request = SimpleNamespace(
            method='POST', data={'name_zh': '模板'},
            user=SimpleNamespace(get_username=lambda: 'sx-demo'),
        )
        with mock.patch(
            'netops.monitoring.collection_plan_views.engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn()),
        ), mock.patch(
            'netops.monitoring.collection_plan_views.collection_plan_ops',
        ) as ops, mock.patch(
            'netops.monitoring.collection_plan_views.mirror_event',
        ) as mirror:
            ops.create_template.return_value = created
            response = view.templates(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, created)
        self.assertEqual(mirror.call_args.kwargs['action'],
                         'netops.monitoring.nsot_template.create')

    def test_template_detail_get_missing_returns_404(self):
        view = self._view('template_detail')
        request = SimpleNamespace(method='GET')
        with mock.patch(
            'netops.monitoring.collection_plan_views.engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn()),
        ), mock.patch(
            'netops.monitoring.collection_plan_views.collection_plan_ops',
        ) as ops:
            ops.list_templates.return_value = {'items': [], 'total': 0}
            with self.assertRaises(NotFound):
                view.template_detail(request, template_id='nsot-x')

    def test_bulk_preview_translates_validation_error(self):
        view = self._view('bulk_preview')
        request = SimpleNamespace(
            method='POST', data={'operation': 'bad'},
            user=SimpleNamespace(get_username=lambda: 'sx-demo'),
        )
        with mock.patch(
            'netops.monitoring.collection_plan_views.engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn()),
        ), mock.patch(
            'netops.monitoring.collection_plan_views.collection_plan_ops',
        ) as ops, mock.patch.object(
            CollectionPlanViewSet, 'netops_user', return_value={'id': 'sx-demo'},
        ), mock.patch(
            'netops.monitoring.collection_plan_views.mirror_failure',
        ):
            ops.bulk_preview.side_effect = ValueError('operation 仅支持 apply 或 reset。')
            with self.assertRaisesMessage(ValidationError, 'operation 仅支持'):
                view.bulk_preview(request)

    def test_bulk_apply_conflict_becomes_netops_conflict(self):
        view = self._view('bulk_apply')
        request = SimpleNamespace(
            method='POST', data={},
            user=SimpleNamespace(get_username=lambda: 'sx-demo'),
        )
        with mock.patch(
            'netops.monitoring.collection_plan_views.engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn()),
        ), mock.patch(
            'netops.monitoring.collection_plan_views.collection_plan_ops',
        ) as ops, mock.patch.object(
            CollectionPlanViewSet, 'netops_user', return_value={'id': 'sx-demo'},
        ), mock.patch(
            'netops.monitoring.collection_plan_views.mirror_failure',
        ):
            ops.bulk_apply.side_effect = collection_plan_ops.PlanConflict(
                '批量预览已过期，请重新预览后再应用。',
            )
            with self.assertRaises(NetopsConflict):
                view.bulk_apply(request)

    def test_operation_catalog_permission_denied(self):
        view = self._view('operation_catalog')
        request = SimpleNamespace(method='GET', query_params={})
        with mock.patch(
            'netops.monitoring.collection_plan_views.engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn()),
        ), mock.patch(
            'netops.monitoring.collection_plan_views.collection_plan_ops',
        ) as ops, mock.patch.object(
            CollectionPlanViewSet, 'netops_user', return_value={'id': 'sx-demo'},
        ):
            ops.operation_catalog.side_effect = PermissionError(
                'Insufficient permission for the device scope',
            )
            with self.assertRaises(PermissionDenied):
                view.operation_catalog(request)

    def test_device_plan_update_mirrors_event(self):
        view = self._view('device_plan_detail')
        request = SimpleNamespace(
            method='PUT', data={'policy': {'template': 'basic'}},
            user=SimpleNamespace(get_username=lambda: 'sx-demo'),
        )
        result = {
            'device_id': 'dev-1',
            'plan': {'template_id': 'basic', 'template_name_zh': '基础监控'},
            'ignored_keys': [],
        }
        with mock.patch(
            'netops.monitoring.collection_plan_views.engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn()),
        ), mock.patch(
            'netops.monitoring.collection_plan_views.collection_plan_ops',
        ) as ops, mock.patch.object(
            CollectionPlanViewSet, 'netops_user', return_value={'id': 'sx-demo'},
        ), mock.patch(
            'netops.monitoring.collection_plan_views.mirror_event',
        ) as mirror:
            ops.update_device_plan.return_value = result
            response = view.device_plan_detail(request, device_id='dev-1')
        self.assertEqual(response.data, result)
        self.assertEqual(
            mirror.call_args.kwargs['action'],
            'netops.monitoring.collection_plan.device_update',
        )
