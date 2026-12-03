"""配置模板任务草稿下发接口的单元测试（不访问数据库，不连接设备）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import push_service, template_draft_ops, template_service, wave2_views
from netops.config.wave2_views import ConfigTemplateViewSet

DRAFT = {
    'id': 'draft-1',
    'template_id': 'tpl-1',
    'template_name': 'VLAN 下发',
    'template_version': '2.1',
    'parameters': {'vlan_id': 100, 'description': 'uplink'},
    'rendered_output': 'vlan 100\n description uplink',
}

TEMPLATE = {'id': 'tpl-1', 'current_version': '2.1', 'status': 'published'}

PUSH_RESULT = {
    'items': [{'device_id': 'device-1', 'hostname': 'edge-sw', 'status': 'success', 'saved': True}],
    'succeeded': 1,
    'failed': 0,
}


class _Conn:
    def __init__(self):
        self.commits = 0

    def commit(self):
        self.commits += 1


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _user(username='tester'):
    return SimpleNamespace(username=username, get_username=lambda: username)


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        query_params={},
        data=data or {},
        user=_user(),
    )


class PushDraftOpsTests(SimpleTestCase):
    def _push(self, payload=None, draft=None, template=None, push=None):
        conn = _Conn()
        with mock.patch.object(
            template_draft_ops, 'get_draft', return_value=draft or DRAFT,
        ), mock.patch.object(
            template_service, 'get_template', return_value=template or TEMPLATE,
        ), mock.patch.object(
            push_service, 'push_template', return_value=push or PUSH_RESULT,
        ) as pushed:
            result = template_draft_ops.push_draft(
                conn,
                'draft-1',
                payload if payload is not None else {
                    'device_ids': ['device-1'], 'save': True, 'confirm': True,
                },
                actor='tester',
            )
        return result, pushed, conn

    def test_pushes_with_draft_parameters(self):
        result, pushed, _conn = self._push()
        pushed.assert_called_once_with(
            mock.ANY,
            'tpl-1',
            {'device_ids': ['device-1'], 'save': True, 'confirm': True,
             'parameters': {'vlan_id': 100, 'description': 'uplink'}},
            actor='tester',
        )
        self.assertEqual(result['draft_id'], 'draft-1')
        self.assertEqual(result['template_id'], 'tpl-1')
        self.assertEqual(result['template_version'], '2.1')
        self.assertEqual(result['succeeded'], 1)

    def test_request_parameters_cannot_override_draft_parameters(self):
        _result, pushed, _conn = self._push({
            'device_ids': ['device-1'],
            'parameters': {'vlan_id': 999},
        })
        self.assertEqual(
            pushed.call_args.args[2]['parameters'],
            {'vlan_id': 100, 'description': 'uplink'},
        )

    def test_template_version_mismatch_is_rejected(self):
        conn = _Conn()
        with mock.patch.object(
            template_draft_ops, 'get_draft', return_value=DRAFT,
        ), mock.patch.object(
            template_service, 'get_template',
            return_value={**TEMPLATE, 'current_version': '2.2'},
        ), mock.patch.object(push_service, 'push_template') as pushed:
            with self.assertRaisesMessage(ValueError, '模板已更新到新版本'):
                template_draft_ops.push_draft(
                    conn, 'draft-1', {'device_ids': ['device-1']}, actor='tester',
                )
        pushed.assert_not_called()

    def test_missing_draft_raises_lookup(self):
        with mock.patch.object(
            template_draft_ops, 'get_draft',
            side_effect=LookupError('任务草稿不存在。'),
        ), mock.patch.object(push_service, 'push_template') as pushed:
            with self.assertRaisesMessage(LookupError, '任务草稿不存在'):
                template_draft_ops.push_draft(
                    _Conn(), 'draft-x', {'device_ids': ['device-1']}, actor='tester',
                )
        pushed.assert_not_called()

    def test_push_errors_propagate(self):
        with mock.patch.object(
            template_draft_ops, 'get_draft', return_value=DRAFT,
        ), mock.patch.object(
            template_service, 'get_template', return_value=TEMPLATE,
        ), mock.patch.object(
            push_service, 'push_template',
            side_effect=push_service.PushUnsupported('仅已发布模板可直接下发'),
        ):
            with self.assertRaisesMessage(ValueError, '仅已发布模板可直接下发'):
                template_draft_ops.push_draft(
                    _Conn(), 'draft-1', {'device_ids': ['device-1']}, actor='tester',
                )


class PushDraftViewTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse(
                'netops-config-template-task-draft-push',
                kwargs={'draft_id': 'draft-1'},
            ),
            '/api/netops/config-templates/task-drafts/draft-1/push/',
        )

    def test_requires_job_manage_permission(self):
        self.assertEqual(
            ConfigTemplateViewSet.rbac_permissions['task_draft_push'],
            'netops.job.manage',
        )

    def test_view_returns_result_and_mirrors_event(self):
        view = ConfigTemplateViewSet()
        request = _request({'device_ids': ['device-1'], 'save': True})
        view.request = request
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(
            template_draft_ops, 'push_draft', return_value={**PUSH_RESULT, 'draft_id': 'draft-1'},
        ) as pushed, mock.patch.object(wave2_views, 'mirror_event') as event:
            response = view.task_draft_push(request, draft_id='draft-1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['succeeded'], 1)
        self.assertEqual(pushed.call_args.kwargs['actor'], 'tester')
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.config.template.task_draft.push',
        )
        self.assertEqual(event.call_args.kwargs['resource_id'], 'draft-1')
        self.assertEqual(event.call_args.kwargs['metadata']['succeeded'], 1)

    def test_view_maps_conflict_and_records_failure(self):
        view = ConfigTemplateViewSet()
        request = _request({'device_ids': ['device-1']})
        view.request = request
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(
            template_draft_ops, 'push_draft',
            side_effect=ValueError('模板已更新到新版本，请重新生成任务草稿后再下发。'),
        ), mock.patch.object(wave2_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(ValidationError, '模板已更新到新版本'):
                view.task_draft_push(request, draft_id='draft-1')
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.config.template.task_draft.push',
        )

    def test_view_maps_missing_draft_to_not_found(self):
        view = ConfigTemplateViewSet()
        request = _request({'device_ids': ['device-1']})
        view.request = request
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(
            template_draft_ops, 'push_draft',
            side_effect=LookupError('任务草稿不存在。'),
        ), mock.patch.object(wave2_views, 'mirror_failure'):
            with self.assertRaisesMessage(NotFound, '任务草稿不存在'):
                view.task_draft_push(request, draft_id='draft-x')
