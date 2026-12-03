"""IPAM 路由上下文映射与候选确认的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsConflict
from netops.network import routing_context_ops, routing_context_views
from netops.network.routing_context_views import IpamRoutingContextViewSet

SERVICE = 'netops.engine.services.ipam_routing_context_service'
ENFORCE = 'netops.engine.core.rbac.enforce_resource_scope'
AUTHORIZE = 'netops.engine.core.rbac.authorize_resource'

USER = {'id': 'user-1', 'username': 'tester', 'role': 'Operator'}


def _mapping(**overrides):
    payload = {
        'id': 'ctx-1',
        'device_id': 'device-1',
        'device_name': 'edge-sw',
        'context_source': 'cli',
        'context_type': 'vrf',
        'local_context_key': 'VRF-A',
        'local_context_name': '业务 A',
        'address_space_id': 'space-1',
        'address_space_name': '默认空间',
        'address_space_kind': 'vrf',
        'vrf_id': 'vrf-1',
        'status': 'active',
        'revision': 2,
        'last_verified_at': None,
        'created_at': '2026-12-03T00:00:00+00:00',
        'updated_at': '2026-12-03T00:00:00+00:00',
        '_security_tenant_id': 'tenant-default',
        '_site_id': 'site-1',
        '_address_space_tenant_id': 'tenant-default',
    }
    payload.update(overrides)
    return payload


def _candidate(**overrides):
    payload = {
        'device_id': 'device-1',
        'device_name': 'edge-sw',
        'context_source': 'snmp',
        'context_type': 'global',
        'local_context_key': 'default',
        'local_context_name': '默认路由表',
        'sources': ['arp', 'interface_inventory'],
        'observation_count': 12,
        'last_observed_at': '2026-12-03T00:00:00+00:00',
        'coverage_status': 'complete',
        'can_confirm': True,
        'mapping_status': 'pending',
        'mapping_id': None,
        'mapping_revision': None,
        'address_space_id': None,
        'address_space_name': None,
        'address_space_kind': None,
    }
    payload.update(overrides)
    return payload


def _request(data=None, params=None, method='POST'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


def _view(request):
    view = IpamRoutingContextViewSet()
    view.request = request
    return view


class RouteAndPermissionTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-ipam-routing-context-list'),
            '/api/netops/ipam-routing-contexts/',
        )
        self.assertEqual(
            reverse('netops-ipam-routing-context-candidates'),
            '/api/netops/ipam-routing-contexts/candidates/',
        )
        self.assertEqual(
            reverse('netops-ipam-routing-context-detail', args=['ctx-1']),
            '/api/netops/ipam-routing-contexts/ctx-1/',
        )

    def test_permissions_split_view_and_manage(self):
        self.assertEqual(
            IpamRoutingContextViewSet.rbac_permissions['list'],
            'netops.ipam.view',
        )
        self.assertEqual(
            IpamRoutingContextViewSet.rbac_permissions['candidates'],
            'netops.ipam.view',
        )
        for action in ('create', 'update', 'partial_update'):
            self.assertEqual(
                IpamRoutingContextViewSet.rbac_permissions[action],
                'netops.ipam.manage',
            )


class ListTests(SimpleTestCase):
    def test_filters_invisible_rows_and_projects_whitelist(self):
        rows = [_mapping(), _mapping(id='ctx-2', _site_id='site-9')]
        with mock.patch(
            f'{SERVICE}.list_device_routing_contexts', return_value=rows,
        ) as listed, mock.patch(
            AUTHORIZE, side_effect=[True, False],
        ) as authorize:
            payload = routing_context_ops.list_contexts(USER, {})
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['id'], 'ctx-1')
        self.assertNotIn('_site_id', payload['items'][0])
        self.assertNotIn('_security_tenant_id', payload['items'][0])
        self.assertEqual(listed.call_args.kwargs['security_tenant_id'], 'tenant-default')
        self.assertEqual(authorize.call_count, 2)

    def test_device_filter_enforces_scope(self):
        with mock.patch(
            f'{SERVICE}.get_routing_context_device_scope',
            return_value={'tenant_id': 'tenant-default', 'site_id': 'site-1'},
        ), mock.patch(
            f'{SERVICE}.list_device_routing_contexts', return_value=[],
        ), mock.patch(AUTHORIZE, return_value=True), mock.patch(
            ENFORCE,
        ) as enforce:
            routing_context_ops.list_contexts(USER, {'device_id': 'device-1'})
        self.assertEqual(enforce.call_args.args[1:3], ('prefix', 'view'))
        self.assertEqual(enforce.call_args.kwargs['site_id'], 'site-1')


class CandidateTests(SimpleTestCase):
    def test_requires_device_id(self):
        with self.assertRaisesMessage(ValueError, '设备 ID不能为空'):
            routing_context_ops.candidates(USER, {})

    def test_missing_device_raises_lookup(self):
        with mock.patch(
            f'{SERVICE}.get_routing_context_device_scope', return_value=None,
        ):
            with self.assertRaisesMessage(LookupError, '设备不存在'):
                routing_context_ops.candidates(USER, {'device_id': 'device-x'})

    def test_projects_candidates(self):
        with mock.patch(
            f'{SERVICE}.get_routing_context_device_scope',
            return_value={'tenant_id': 'tenant-default', 'site_id': 'site-1'},
        ), mock.patch(ENFORCE) as enforce, mock.patch(
            f'{SERVICE}.list_device_routing_context_candidates',
            return_value=[_candidate()],
        ) as listed:
            payload = routing_context_ops.candidates(
                USER, {'device_id': 'device-1'},
            )
        item = payload['items'][0]
        self.assertTrue(item['can_confirm'])
        self.assertEqual(item['mapping_status'], 'pending')
        self.assertEqual(item['sources'], ['arp', 'interface_inventory'])
        self.assertEqual(listed.call_args.kwargs['security_tenant_id'], 'tenant-default')
        self.assertEqual(enforce.call_args.args[2], 'view')


class CreateTests(SimpleTestCase):
    def test_validates_source_type_and_required_fields(self):
        with self.assertRaisesMessage(ValueError, '上下文来源'):
            routing_context_ops.create(USER, {
                'device_id': 'device-1', 'context_source': 'netconf',
                'local_context_key': 'VRF-A', 'address_space_id': 'space-1',
            })
        with self.assertRaisesMessage(ValueError, '上下文类型'):
            routing_context_ops.create(USER, {
                'device_id': 'device-1', 'context_type': 'l3vpn',
                'local_context_key': 'VRF-A', 'address_space_id': 'space-1',
            })
        with self.assertRaisesMessage(ValueError, '本地上下文不能为空'):
            routing_context_ops.create(USER, {'device_id': 'device-1'})

    def test_create_success_normalizes_and_projects(self):
        with mock.patch(
            f'{SERVICE}.get_routing_context_device_scope',
            return_value={'tenant_id': 'tenant-default', 'site_id': 'site-1'},
        ), mock.patch(ENFORCE), mock.patch(
            f'{SERVICE}.create_device_routing_context',
            return_value=_mapping(revision=1),
        ) as created:
            payload = routing_context_ops.create(USER, {
                'device_id': 'device-1',
                'context_source': 'CLI',
                'context_type': 'VRF',
                'local_context_key': 'VRF-A',
                'local_context_name': '业务 A',
                'address_space_id': 'space-1',
            })
        kwargs = created.call_args.kwargs
        self.assertEqual(kwargs['context_source'], 'cli')
        self.assertEqual(kwargs['context_type'], 'vrf')
        self.assertEqual(kwargs['security_tenant_id'], 'tenant-default')
        self.assertEqual(payload['revision'], 1)
        self.assertNotIn('_site_id', payload)

    def test_duplicate_mapping_becomes_conflict(self):
        with mock.patch(
            f'{SERVICE}.get_routing_context_device_scope',
            return_value={'tenant_id': 'tenant-default', 'site_id': 'site-1'},
        ), mock.patch(ENFORCE), mock.patch(
            f'{SERVICE}.create_device_routing_context',
            side_effect=ValueError(
                'A mapping already exists for this device-local context'
            ),
        ):
            with self.assertRaisesMessage(NetopsConflict, '已有映射'):
                routing_context_ops.create(USER, {
                    'device_id': 'device-1',
                    'local_context_key': 'VRF-A',
                    'address_space_id': 'space-1',
                })


class UpdateTests(SimpleTestCase):
    def test_requires_positive_revision_and_a_field(self):
        with self.assertRaisesMessage(ValueError, 'expected_revision'):
            routing_context_ops.update(USER, 'ctx-1', {})
        with self.assertRaisesMessage(ValueError, 'expected_revision'):
            routing_context_ops.update(
                USER, 'ctx-1', {'expected_revision': 0, 'status': 'active'},
            )
        with self.assertRaisesMessage(ValueError, '至少需要提交一个可更新字段'):
            routing_context_ops.update(USER, 'ctx-1', {'expected_revision': 2})

    def test_merge_conflict_is_409(self):
        with mock.patch(
            f'{SERVICE}.get_routing_context_scope',
            return_value={'tenant_id': 'tenant-default', 'site_id': 'site-1'},
        ), mock.patch(ENFORCE), mock.patch(
            f'{SERVICE}.update_device_routing_context',
            side_effect=ValueError(
                'Routing-context revision is stale; refresh and retry'
            ),
        ):
            with self.assertRaisesMessage(NetopsConflict, '版本已变化'):
                routing_context_ops.update(USER, 'ctx-1', {
                    'expected_revision': 1, 'status': 'disabled',
                })

    def test_update_success_passes_flags(self):
        with mock.patch(
            f'{SERVICE}.get_routing_context_scope',
            return_value={'tenant_id': 'tenant-default', 'site_id': 'site-1'},
        ), mock.patch(ENFORCE), mock.patch(
            f'{SERVICE}.update_device_routing_context',
            return_value=_mapping(status='disabled', revision=3),
        ) as updated:
            payload = routing_context_ops.update(USER, 'ctx-1', {
                'expected_revision': 2,
                'local_context_name': '停用',
                'status': 'disabled',
            })
        kwargs = updated.call_args.kwargs
        self.assertTrue(kwargs['update_local_context_name'])
        self.assertTrue(kwargs['update_status'])
        self.assertIsNone(kwargs['address_space_id'])
        self.assertEqual(payload['revision'], 3)

    def test_missing_mapping_raises_lookup(self):
        with mock.patch(
            f'{SERVICE}.get_routing_context_scope', return_value=None,
        ):
            with self.assertRaisesMessage(LookupError, '路由上下文映射不存在'):
                routing_context_ops.update(
                    USER, 'ctx-x', {'expected_revision': 1, 'status': 'active'},
                )


class ViewTests(SimpleTestCase):
    def test_create_mirrors_event(self):
        request = _request({
            'device_id': 'device-1',
            'local_context_key': 'VRF-A',
            'address_space_id': 'space-1',
        })
        with mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ), mock.patch.object(
            routing_context_views, 'routing_context_ops',
        ) as ops, mock.patch.object(
            routing_context_views, 'mirror_event',
        ) as event:
            ops.create.return_value = _mapping(revision=1)
            response = _view(request).create(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.ipam.routing_context.create',
        )

    def test_create_failure_mirrors_and_translates(self):
        request = _request({'device_id': 'device-1', 'context_source': 'netconf'})
        with mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ), mock.patch.object(
            routing_context_views, 'routing_context_ops',
        ) as ops, mock.patch.object(
            routing_context_views, 'mirror_failure',
        ) as failure:
            ops.create.side_effect = ValueError('上下文来源只接受 cli、snmp。')
            with self.assertRaisesMessage(ValidationError, '上下文来源'):
                _view(request).create(request)
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.ipam.routing_context.create',
        )

    def test_update_mirrors_event(self):
        request = _request({'expected_revision': 2, 'status': 'disabled'})
        with mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ), mock.patch.object(
            routing_context_views, 'routing_context_ops',
        ) as ops, mock.patch.object(
            routing_context_views, 'mirror_event',
        ) as event:
            ops.update.return_value = _mapping(status='disabled', revision=3)
            response = _view(request).update(request, pk='ctx-1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['revision'], 3)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.ipam.routing_context.update',
        )
