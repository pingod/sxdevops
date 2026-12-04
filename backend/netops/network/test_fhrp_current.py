"""FHRP 组当前观测状态的单元测试（不访问数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import fhrp_current_ops, views
from netops.network.views import FhrpGroupViewSet

GROUP = {
    'id': 'group-1',
    'protocol': 'hsrp',
    'group_id': '10',
    'address_family': 4,
    'members': [
        {
            'device_id': 'dev-1',
            'device_name': 'core-1',
            'interface_name': 'Vlan100',
            'normalized_interface_name': 'vlan100',
        },
        {
            'device_id': 'dev-2',
            'device_name': 'core-2',
            'interface_name': 'Vlan100',
        },
    ],
}

OBSERVATION = {
    'id': 'obs-1',
    'source_device_id': 'dev-1',
    'device_id': 'dev-1',
    'device_name': 'core-1',
    'hostname': 'core-1',
    'tenant_id': 'tenant-secret',
    'vrf_id': 'vrf-secret',
    'site_name': '机房 A',
    'address_space_id': 'space-1',
    'address_space_name': '默认空间',
    'scope_status': 'resolved',
    'scope_reason': '',
    'protocol': 'hsrp',
    'group_id': 10,
    'address_family': 4,
    'interface_name': 'Vlan100',
    'normalized_interface_name': 'vlan100',
    'priority': 120,
    'state': 'active',
    'master_address': '192.0.2.2',
    'virtual_ip': '192.0.2.1',
    'virtual_mac': '0000.0c07.ac0a',
    'generation': 7,
    'observed_at': '2026-12-04T00:00:00+00:00',
    'last_success_at': '2026-12-04T00:00:00+00:00',
    'collection_status': 'complete',
    'coverage_complete': True,
    'evidence_status': 'current_fhrp_observation',
    'internal_trace': 'trace-1',
}

STATE = {
    'device_id': 'dev-1',
    'protocol': 'hsrp',
    'latest_status': 'complete',
    'latest_attempt_generation': 7,
    'last_success_generation': 7,
    'last_attempt_at': '2026-12-04T00:00:00+00:00',
    'last_completed_at': '2026-12-04T00:00:00+00:00',
    'last_success_at': '2026-12-04T00:00:00+00:00',
    'current_row_count': 3,
    'last_error_code': '',
    'last_run_id': 'run-secret',
    'updated_at': '2026-12-04T00:00:00+00:00',
}


class _Context:
    def __init__(self, conn=None):
        self.conn = conn or object()

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _request():
    return SimpleNamespace(
        method='GET',
        query_params={},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _view(request):
    view = FhrpGroupViewSet()
    view.request = request
    return view


class RouteTests(SimpleTestCase):
    def test_current_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-ipam-fhrp-group-current', kwargs={'pk': 'group-1'}),
            '/api/netops/ipam-fhrp-groups/group-1/current/',
        )

    def test_current_requires_ipam_view(self):
        self.assertEqual(
            FhrpGroupViewSet.rbac_permissions['current'], 'netops.ipam.view',
        )


class CurrentGroupTests(SimpleTestCase):
    def test_missing_group_raises_lookup(self):
        with mock.patch.object(
            fhrp_current_ops.fhrp_ops, 'get_group', side_effect=LookupError('冗余组不存在。'),
        ):
            with self.assertRaises(LookupError):
                fhrp_current_ops.current_group(object(), 'missing')

    def test_anycast_returns_empty_without_engine_calls(self):
        group = dict(GROUP, protocol='anycast')
        with mock.patch.object(
            fhrp_current_ops.fhrp_ops, 'get_group', return_value=group,
        ), mock.patch(
            'netops.engine.services.ipam_current_fhrp_projection_service.'
            'list_current_fhrp_observation_projection',
        ) as projection, mock.patch(
            'netops.engine.services.ipam_current_fhrp_observation_service.'
            'get_current_fhrp_collection_states',
        ) as states:
            payload = fhrp_current_ops.current_group(object(), 'group-1')
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['collection_states'], [])
        self.assertEqual(payload['member_count'], 2)
        projection.assert_not_called()
        states.assert_not_called()

    def test_no_members_returns_empty_without_engine_calls(self):
        group = dict(GROUP, members=[])
        with mock.patch.object(
            fhrp_current_ops.fhrp_ops, 'get_group', return_value=group,
        ), mock.patch(
            'netops.engine.services.ipam_current_fhrp_projection_service.'
            'list_current_fhrp_observation_projection',
        ) as projection:
            payload = fhrp_current_ops.current_group(object(), 'group-1')
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['member_count'], 0)
        projection.assert_not_called()

    def test_filters_and_projects_observations(self):
        other_group = dict(OBSERVATION, id='obs-2', group_id=20)
        other_family = dict(OBSERVATION, id='obs-3', address_family=6)
        other_device = dict(OBSERVATION, id='obs-4', source_device_id='dev-9')
        other_protocol = dict(OBSERVATION, id='obs-5', protocol='vrrp')
        with mock.patch.object(
            fhrp_current_ops.fhrp_ops, 'get_group', return_value=GROUP,
        ), mock.patch(
            'netops.engine.services.ipam_current_fhrp_projection_service.'
            'list_current_fhrp_observation_projection',
            return_value=[
                OBSERVATION, other_group, other_family, other_device, other_protocol,
            ],
        ), mock.patch(
            'netops.engine.services.ipam_current_fhrp_observation_service.'
            'get_current_fhrp_collection_states',
            return_value=[STATE],
        ):
            payload = fhrp_current_ops.current_group(object(), 'group-1')
        self.assertEqual(len(payload['items']), 1)
        item = payload['items'][0]
        self.assertEqual(item['device_id'], 'dev-1')
        self.assertEqual(item['group_id'], 10)
        self.assertEqual(item['virtual_ip'], '192.0.2.1')
        self.assertTrue(item['coverage_complete'])
        self.assertNotIn('tenant_id', item)
        self.assertNotIn('vrf_id', item)
        self.assertNotIn('internal_trace', item)

    def test_identity_falls_back_to_interface_name(self):
        observation = dict(
            OBSERVATION,
            source_device_id='dev-2',
            device_id='dev-2',
            device_name='core-2',
            normalized_interface_name='',
            interface_name='Vlan100',
        )
        with mock.patch.object(
            fhrp_current_ops.fhrp_ops, 'get_group', return_value=GROUP,
        ), mock.patch(
            'netops.engine.services.ipam_current_fhrp_projection_service.'
            'list_current_fhrp_observation_projection',
            return_value=[observation],
        ), mock.patch(
            'netops.engine.services.ipam_current_fhrp_observation_service.'
            'get_current_fhrp_collection_states',
            return_value=[],
        ):
            payload = fhrp_current_ops.current_group(object(), 'group-1')
        self.assertEqual(len(payload['items']), 1)
        self.assertEqual(payload['items'][0]['device_id'], 'dev-2')

    def test_caps_items(self):
        rows = [dict(OBSERVATION, id=f'obs-{index}') for index in range(3)]
        with mock.patch.object(
            fhrp_current_ops.fhrp_ops, 'get_group', return_value=GROUP,
        ), mock.patch(
            'netops.engine.services.ipam_current_fhrp_projection_service.'
            'list_current_fhrp_observation_projection',
            return_value=rows,
        ), mock.patch(
            'netops.engine.services.ipam_current_fhrp_observation_service.'
            'get_current_fhrp_collection_states',
            return_value=[],
        ), mock.patch.object(fhrp_current_ops, 'MAX_ITEMS', 2):
            payload = fhrp_current_ops.current_group(object(), 'group-1')
        self.assertEqual(len(payload['items']), 2)

    def test_collection_states_filtered_and_named(self):
        other_state = dict(STATE, device_id='dev-9')
        with mock.patch.object(
            fhrp_current_ops.fhrp_ops, 'get_group', return_value=GROUP,
        ), mock.patch(
            'netops.engine.services.ipam_current_fhrp_projection_service.'
            'list_current_fhrp_observation_projection',
            return_value=[],
        ), mock.patch(
            'netops.engine.services.ipam_current_fhrp_observation_service.'
            'get_current_fhrp_collection_states',
            return_value=[STATE, other_state],
        ):
            payload = fhrp_current_ops.current_group(object(), 'group-1')
        self.assertEqual(len(payload['collection_states']), 1)
        state = payload['collection_states'][0]
        self.assertEqual(state['device_name'], 'core-1')
        self.assertEqual(state['latest_status'], 'complete')
        self.assertEqual(state['current_row_count'], 3)
        self.assertNotIn('last_run_id', state)


class ViewTests(SimpleTestCase):
    def test_current_returns_payload(self):
        request = _request()
        payload = {'id': 'group-1', 'items': [], 'collection_states': []}
        with mock.patch.object(
            views, 'engine_connection', return_value=_Context(),
        ), mock.patch.object(
            views.fhrp_current_ops, 'current_group', return_value=payload,
        ) as current:
            response = _view(request).current(request, pk='group-1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['id'], 'group-1')
        current.assert_called_once()
