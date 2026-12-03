"""物理资产连通性验证的单元测试（不访问数据库，不发起真实探测）。"""
import os
import time
from collections import deque
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, Throttled, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import asset_verify_ops
from netops.inventory.asset_views import ServerAssetVerifyView

ASSET = {
    'id': 'asset-1',
    'asset_type': 'server',
    'hostname': 'edge-' + 'host',
    'management_ip': '10.0.0.5',
    'management_port': 22,
}

ICMP_OK = {'key': 'icmp', 'label': 'ICMP', 'ok': True, 'detail': 'ICMP 可达。', 'latency_ms': 1.2}
TCP_OK = {'key': 'tcp', 'label': 'TCP/22', 'ok': True, 'detail': '端口可建立连接。', 'latency_ms': 2.3}
TCP_FAIL = {'key': 'tcp', 'label': 'TCP/22', 'ok': False, 'detail': '端口不可达（errno=111）。'}


class _Result:
    def __init__(self, row=None):
        self.row = row

    def fetchone(self):
        return self.row


class _Conn:
    def __init__(self, asset=None):
        self.asset = ASSET if asset is None else asset

    def execute(self, sql, params=()):
        return _Result(self.asset)


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _request():
    return SimpleNamespace(
        method='POST', data={},
        user=SimpleNamespace(get_username=lambda: 'tester', username='tester'),
    )


def _verify(asset=None, icmp=None, tcp=None):
    with mock.patch.object(
        asset_verify_ops, 'icmp_probe', return_value=icmp,
    ) as icmp_probe, mock.patch.object(
        asset_verify_ops, 'tcp_probe', return_value=tcp or TCP_OK,
    ) as tcp_probe:
        result = asset_verify_ops.verify_asset(_Conn(asset), 'asset-1')
    return result, icmp_probe, tcp_probe


class AssetVerifyOpsTests(SimpleTestCase):
    def setUp(self):
        asset_verify_ops._rate_buckets.clear()

    def test_requires_asset_id(self):
        with self.assertRaisesMessage(ValueError, 'asset_id 不能为空'):
            asset_verify_ops.verify_asset(_Conn(), '  ')
        with self.assertRaisesMessage(ValueError, 'asset_id 长度不能超过'):
            asset_verify_ops.verify_asset(_Conn(), 'x' * 200)

    def test_missing_asset_raises_lookup(self):
        with mock.patch.object(asset_verify_ops, 'tcp_probe') as tcp_probe:
            with self.assertRaisesMessage(LookupError, '物理资产不存在'):
                asset_verify_ops.verify_asset(_Conn(asset={}), 'asset-x')
        tcp_probe.assert_not_called()

    def test_missing_management_ip_is_rejected(self):
        with mock.patch.object(asset_verify_ops, 'tcp_probe') as tcp_probe:
            with self.assertRaisesMessage(ValueError, '未配置管理 IP'):
                asset_verify_ops.verify_asset(
                    _Conn(asset={**ASSET, 'management_ip': ''}), 'asset-1',
                )
        tcp_probe.assert_not_called()

    def test_rejects_unsafe_targets(self):
        cases = {
            'switch-host': '有效的 IP 地址',
            '192.0.2.10': '不在允许的机房管理地址范围内',
            '169.254.169.254': '云元数据地址',
            '100.64.0.1': '不在允许的连通性验证范围内',
            '127.0.0.1': '环回',
            '0.0.0.0': '未指定',
            'fd00::1': '仅支持 IPv4',
        }
        for value, message in cases.items():
            with self.subTest(value=value):
                with mock.patch.object(asset_verify_ops, 'tcp_probe') as tcp_probe:
                    with self.assertRaisesMessage(ValueError, message):
                        asset_verify_ops.verify_asset(
                            _Conn(asset={**ASSET, 'management_ip': value}), 'asset-1',
                        )
                tcp_probe.assert_not_called()

    def test_rejects_invalid_port(self):
        for value in (0, 70000, 'ssh'):
            with self.subTest(port=value):
                with mock.patch.object(asset_verify_ops, 'tcp_probe') as tcp_probe:
                    with self.assertRaisesMessage(ValueError, '管理端口必须是 1 到 65535'):
                        asset_verify_ops.verify_asset(
                            _Conn(asset={**ASSET, 'management_port': value}), 'asset-1',
                        )
                tcp_probe.assert_not_called()

    def test_reports_success_when_management_port_is_reachable(self):
        result, icmp_probe, tcp_probe = _verify(icmp=None, tcp=TCP_OK)
        icmp_probe.assert_called_once_with('10.0.0.5')
        tcp_probe.assert_called_once_with('10.0.0.5', 22)
        self.assertTrue(result['success'])
        self.assertEqual(result['hostname'], 'edge-host')
        self.assertEqual(result['port'], 22)
        self.assertEqual(result['stages'], [TCP_OK])
        self.assertIn('可建立连接', result['message'])
        self.assertNotIn('credential', repr(result))
        self.assertNotIn('password', repr(result))

    def test_reports_failure_when_port_is_unreachable(self):
        result, _icmp, _tcp = _verify(icmp=ICMP_OK, tcp=TCP_FAIL)
        self.assertFalse(result['success'])
        self.assertEqual(len(result['stages']), 2)
        self.assertIn('不可达', result['message'])

    def test_uses_default_port_when_asset_has_none(self):
        _result, _icmp, tcp_probe = _verify(asset={**ASSET, 'management_port': None})
        self.assertEqual(tcp_probe.call_args.args[1], 22)

    def test_rejects_when_too_many_concurrent_probes(self):
        with mock.patch.object(
            asset_verify_ops._semaphore, 'acquire', return_value=False,
        ), mock.patch.object(asset_verify_ops, 'tcp_probe') as tcp_probe:
            with self.assertRaisesMessage(asset_verify_ops.AssetVerifyBusy, '请求过多'):
                asset_verify_ops.verify_asset(_Conn(), 'asset-1')
        tcp_probe.assert_not_called()

    def test_rejects_when_rate_limit_is_reached(self):
        asset_verify_ops._rate_buckets['asset-1'] = deque(
            [time.monotonic()] * asset_verify_ops.RATE_LIMIT,
        )
        with mock.patch.object(asset_verify_ops, 'tcp_probe') as tcp_probe:
            with self.assertRaisesMessage(asset_verify_ops.AssetVerifyBusy, '过于频繁'):
                asset_verify_ops.verify_asset(_Conn(), 'asset-1')
        tcp_probe.assert_not_called()


class AssetVerifyViewTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-server-asset-verify', args=['asset-1']),
            '/api/netops/assets/servers/asset-1/verify/',
        )

    def test_requires_device_view_permission(self):
        self.assertEqual(
            ServerAssetVerifyView.required_permissions,
            ('netops.device.view',),
        )

    def test_view_returns_result_and_mirrors_event(self):
        view = ServerAssetVerifyView()
        request = _request()
        payload = {
            'asset_id': 'asset-1', 'hostname': 'edge-host', 'success': True,
            'port': 22, 'stages': [TCP_OK], 'message': 'ok',
        }
        with mock.patch(
            'netops.inventory.asset_views.engine_connection',
            return_value=_Context(_Conn()),
        ), mock.patch.object(
            asset_verify_ops, 'verify_asset', return_value=payload,
        ), mock.patch('netops.inventory.asset_views.mirror_event') as event:
            response = view.post(request, asset_id='asset-1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['asset_id'], 'asset-1')
        self.assertEqual(event.call_args.kwargs['action'], 'netops.asset.connectivity')
        self.assertEqual(event.call_args.kwargs['metadata']['port'], 22)

    def test_view_maps_missing_asset_to_not_found(self):
        view = ServerAssetVerifyView()
        with mock.patch(
            'netops.inventory.asset_views.engine_connection',
            return_value=_Context(_Conn()),
        ), mock.patch.object(
            asset_verify_ops, 'verify_asset',
            side_effect=LookupError('物理资产不存在。'),
        ):
            with self.assertRaisesMessage(NotFound, '物理资产不存在'):
                view.post(_request(), asset_id='asset-x')

    def test_view_maps_invalid_target_and_records_failure(self):
        view = ServerAssetVerifyView()
        with mock.patch(
            'netops.inventory.asset_views.engine_connection',
            return_value=_Context(_Conn()),
        ), mock.patch.object(
            asset_verify_ops, 'verify_asset',
            side_effect=ValueError('资产未配置管理 IP，无法验证连通性。'),
        ), mock.patch('netops.inventory.asset_views.mirror_failure') as failure:
            with self.assertRaisesMessage(ValidationError, '未配置管理 IP'):
                view.post(_request(), asset_id='asset-1')
        self.assertEqual(failure.call_args.kwargs['action'], 'netops.asset.connectivity')

    def test_view_maps_busy_to_throttled(self):
        view = ServerAssetVerifyView()
        with mock.patch(
            'netops.inventory.asset_views.engine_connection',
            return_value=_Context(_Conn()),
        ), mock.patch.object(
            asset_verify_ops, 'verify_asset',
            side_effect=asset_verify_ops.AssetVerifyBusy('该资产验证过于频繁，请稍后重试。'),
        ):
            with self.assertRaisesMessage(Throttled, '过于频繁'):
                view.post(_request(), asset_id='asset-1')
