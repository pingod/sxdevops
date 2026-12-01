"""Windows WinRM 资产管理接口的单元测试（不连接任何真实主机）。"""
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

from netops.pam import windows, windows_views
from netops.pam.urls import router
from netops.pam.windows_views import PamWindowsViewSet


@contextmanager
def _connection(conn):
    try:
        yield conn
    finally:
        conn.close()


class FakeConn:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []
        self.closed = False

    def execute(self, sql, params=()):
        self.calls.append((' '.join(sql.split()), params))
        return SimpleNamespace(fetchall=lambda: self.rows)

    def close(self):
        self.closed = True


class WindowsRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        prefixes = {prefix for prefix, _view, _base in router.registry}
        self.assertIn('pam/windows', prefixes)
        self.assertEqual(
            reverse('netops-pam-windows-list'), '/api/netops/pam/windows/'
        )
        self.assertEqual(
            reverse('netops-pam-windows-test', kwargs={'pk': 'a1'}),
            '/api/netops/pam/windows/a1/test/',
        )
        self.assertEqual(
            reverse('netops-pam-windows-summary', kwargs={'pk': 'a1'}),
            '/api/netops/pam/windows/a1/summary/',
        )
        self.assertEqual(
            reverse('netops-pam-windows-services', kwargs={'pk': 'a1'}),
            '/api/netops/pam/windows/a1/services/',
        )
        self.assertEqual(
            reverse(
                'netops-pam-windows-service-action',
                kwargs={'pk': 'a1', 'service_name': 'wuauserv'},
            ),
            '/api/netops/pam/windows/a1/services/wuauserv/actions/',
        )

    def test_permissions_split_read_and_operate(self):
        self.assertEqual(PamWindowsViewSet.netops_module, 'pam')
        self.assertEqual(
            PamWindowsViewSet.rbac_permissions['list'], 'netops.pam.view'
        )
        self.assertEqual(
            PamWindowsViewSet.rbac_permissions['services'], 'netops.pam.view'
        )
        self.assertEqual(
            PamWindowsViewSet.rbac_permissions['test'], 'netops.pam.operate'
        )
        self.assertEqual(
            PamWindowsViewSet.rbac_permissions['service_action'],
            'netops.pam.operate',
        )


class WindowsAssetListTests(SimpleTestCase):
    def test_filters_windows_assets_and_normalises_flags(self):
        conn = FakeConn([
            {
                'id': 'a1', 'hostname': 'win01', 'platform': 'windows',
                'management_ip': '198.51.100.10', 'winrm_enabled': 1,
                'winrm_port': 5986, 'winrm_cert_pinned': 1,
            },
            {
                'id': 'a2', 'hostname': 'win02', 'platform': 'windows',
                'management_ip': '198.51.100.11', 'winrm_enabled': 0,
                'winrm_port': 5986, 'winrm_cert_pinned': 0,
            },
        ])
        with mock.patch.object(
            windows, 'engine_connection', lambda: _connection(conn)
        ):
            payload = windows.list_windows_assets(search='win', limit=999)
        self.assertTrue(conn.closed)
        self.assertEqual(payload['total'], 2)
        self.assertIs(payload['items'][0]['winrm_enabled'], True)
        self.assertIs(payload['items'][1]['winrm_enabled'], False)
        self.assertIs(payload['items'][1]['winrm_cert_pinned'], False)
        sql, params = conn.calls[0]
        self.assertIn("LIKE '%windows%'", sql)
        self.assertIn('pa.hostname LIKE ?', sql)
        # 搜索词使用三处占位，limit 收敛到上限 200。
        self.assertEqual(params, ('%win%', '%win%', '%win%', 200))

    def test_limit_defaults_when_invalid(self):
        conn = FakeConn([])
        with mock.patch.object(
            windows, 'engine_connection', lambda: _connection(conn)
        ):
            windows.list_windows_assets(limit='abc')
        self.assertEqual(conn.calls[0][1], (50,))

    def test_view_passes_search_and_mirrors_nothing(self):
        view = PamWindowsViewSet()
        request = SimpleNamespace(query_params={'search': ' win01 ', 'limit': '10'})
        with mock.patch.object(
            windows, 'list_windows_assets', return_value={'items': [], 'total': 0}
        ) as list_assets:
            response = view.list(request)
        self.assertEqual(response.data, {'items': [], 'total': 0})
        list_assets.assert_called_once_with(search='win01', limit='10')


class WindowsViewTests(SimpleTestCase):
    class View(PamWindowsViewSet):
        def __init__(self):
            super().__init__()
            self.request = SimpleNamespace(data={}, query_params={})

        def netops_user(self):
            return {'id': 'u1', 'username': 'tester', 'role': 'Operator'}

        def get_pagination(self, default_page_size=20, max_page_size=200):
            return SimpleNamespace(page=3, page_size=50)

    def test_test_connection_writes_event(self):
        service = mock.MagicMock()
        service.test_connection.return_value = {
            'asset_id': 'a1', 'hostname': 'win01', 'reachable': True,
            'caption': 'Windows Server 2022', 'version': '10.0',
        }
        view = self.View()
        with mock.patch.object(
            windows_views, '_service', return_value=service
        ), mock.patch.object(windows_views, 'mirror_event') as mirror:
            response = view.test(view.request, 'a1')
        self.assertTrue(response.data['reachable'])
        service.test_connection.assert_called_once_with('a1', view.netops_user())
        self.assertEqual(mirror.call_args.kwargs['action'], 'windows.asset.test')
        self.assertEqual(mirror.call_args.kwargs['resource_id'], 'a1')

    def test_summary_passes_engine(self):
        service = mock.MagicMock()
        service.get_summary.return_value = {'asset_id': 'a1', 'summary': {}}
        view = self.View()
        with mock.patch.object(windows_views, '_service', return_value=service):
            response = view.summary(view.request, 'a1')
        self.assertEqual(response.data['asset_id'], 'a1')
        service.get_summary.assert_called_once_with('a1', view.netops_user())

    def test_services_passes_filters_and_pagination(self):
        service = mock.MagicMock()
        service.list_services.return_value = {
            'items': [{'Name': 'spooler'}], 'total': 1, 'page': 3, 'page_size': 50,
        }
        view = self.View()
        view.request = SimpleNamespace(query_params={
            'search': 'print', 'status': 'Running',
        })
        with mock.patch.object(windows_views, '_service', return_value=service):
            response = view.services(view.request, 'a1')
        self.assertEqual(response.data['total'], 1)
        service.list_services.assert_called_once_with(
            'a1', view.netops_user(), page=3, page_size=50,
            search='print', status='Running',
        )

    def test_service_action_rejects_unknown_action(self):
        view = self.View()
        view.request = SimpleNamespace(data={
            'action': 'disable', 'confirm': True, 'reason': 'x',
        })
        with self.assertRaisesMessage(ValidationError, '仅支持'):
            view.service_action(view.request, 'a1', 'spooler')

    def test_service_action_requires_confirmation_and_reason(self):
        view = self.View()
        view.request = SimpleNamespace(data={'action': 'restart', 'reason': 'x'})
        with self.assertRaisesMessage(ValidationError, '显式确认'):
            view.service_action(view.request, 'a1', 'spooler')
        view.request = SimpleNamespace(data={'action': 'restart', 'confirm': True})
        with self.assertRaisesMessage(ValidationError, '变更原因'):
            view.service_action(view.request, 'a1', 'spooler')
        view.request = SimpleNamespace(data={
            'action': 'restart', 'confirm': True, 'reason': 'x' * 501,
        })
        with self.assertRaisesMessage(ValidationError, '不能超过'):
            view.service_action(view.request, 'a1', 'spooler')

    def test_service_action_calls_engine_and_writes_event(self):
        service = mock.MagicMock()
        service.action_service.return_value = {
            'asset_id': 'a1', 'service_name': 'spooler', 'action': 'restart',
            'before': {'State': 'Running'}, 'after': {'State': 'Running'},
        }
        view = self.View()
        view.request = SimpleNamespace(data={
            'action': 'RESTART', 'confirm': True, 'reason': ' 重启打印服务 ',
        })
        with mock.patch.object(
            windows_views, '_service', return_value=service
        ), mock.patch.object(windows_views, 'mirror_event') as mirror:
            response = view.service_action(view.request, 'a1', 'spooler')
        self.assertEqual(response.data['action'], 'restart')
        service.action_service.assert_called_once_with(
            'a1', 'spooler', 'restart', confirm=True,
            reason='重启打印服务', user=view.netops_user(),
        )
        kwargs = mirror.call_args.kwargs
        self.assertEqual(kwargs['action'], 'windows.service.action')
        self.assertEqual(kwargs['severity'], 'warning')
        self.assertEqual(kwargs['metadata']['reason'], '重启打印服务')
        self.assertEqual(kwargs['metadata']['before_state'], 'Running')