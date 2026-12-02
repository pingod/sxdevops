"""故障影响面与只读处置建议的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import incident_views
from netops.monitoring.incident_views import IncidentViewSet


def _request(params=None, method='GET'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


class _FakeConn:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class IncidentImpactRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-incident-impact', kwargs={'pk': 'i1'}),
            '/api/netops/incidents/i1/impact/',
        )
        self.assertEqual(
            reverse('netops-incident-playbooks', kwargs={'pk': 'i1'}),
            '/api/netops/incidents/i1/playbooks/',
        )

    def test_actions_use_incident_view_permission(self):
        self.assertEqual(IncidentViewSet.rbac_permissions['impact'], 'netops.incident.view')
        self.assertEqual(IncidentViewSet.rbac_permissions['playbooks'], 'netops.incident.view')


class IncidentImpactTests(SimpleTestCase):
    def test_impact_returns_payload(self):
        payload = {'incident': {'id': 'i1'}, 'nodes': [], 'links': [], 'neighbors': []}
        with mock.patch.object(incident_views, 'engine_connection', return_value=_FakeConn()), \
                mock.patch(
                    'netops.engine.services.monitoring_incident_service.get_incident_impact',
                    return_value=payload,
                ) as fetched:
            response = IncidentViewSet().impact(_request(), pk='i1')
        self.assertEqual(response.data, payload)
        self.assertEqual(fetched.call_args.args[1], 'i1')
        self.assertFalse(fetched.call_args.kwargs['sync'])

    def test_impact_sync_flag_is_forwarded(self):
        with mock.patch.object(incident_views, 'engine_connection', return_value=_FakeConn()), \
                mock.patch(
                    'netops.engine.services.monitoring_incident_service.get_incident_impact',
                    return_value={'incident': {}},
                ) as fetched:
            IncidentViewSet().impact(_request({'sync': 'true'}), pk='i1')
        self.assertTrue(fetched.call_args.kwargs['sync'])

    def test_impact_missing_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch.object(incident_views, 'engine_connection', return_value=_FakeConn()), \
                mock.patch(
                    'netops.engine.services.monitoring_incident_service.get_incident_impact',
                    return_value=None,
                ):
            with self.assertRaises(NotFound):
                IncidentViewSet().impact(_request(), pk='missing')

    def test_playbooks_returns_payload(self):
        payload = {
            'incident_id': 'i1',
            'items': [{'scenario_id': 's1', 'read_only': True}],
            'policy': {'read_only_only': True, 'automatic_execution': True},
        }
        with mock.patch.object(incident_views, 'engine_connection', return_value=_FakeConn()), \
                mock.patch(
                    'netops.engine.services.monitoring_incident_service.recommend_incident_playbooks',
                    return_value=payload,
                ):
            response = IncidentViewSet().playbooks(_request(), pk='i1')
        self.assertEqual(response.data['items'], payload['items'])
        self.assertFalse(response.data['policy']['automatic_execution'])

    def test_playbooks_missing_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch.object(incident_views, 'engine_connection', return_value=_FakeConn()), \
                mock.patch(
                    'netops.engine.services.monitoring_incident_service.recommend_incident_playbooks',
                    return_value=None,
                ):
            with self.assertRaises(NotFound):
                IncidentViewSet().playbooks(_request(), pk='missing')
