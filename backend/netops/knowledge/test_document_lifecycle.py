"""知识文档版本历史与生命周期的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsConflict
from netops.knowledge import document_lifecycle_ops as ops
from netops.knowledge import views as knowledge_views
from netops.knowledge.views import KnowledgeDocumentViewSet


class _EngineError(ValueError):
    def __init__(self, code, message='engine error', status_code=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _lifecycle_service(**overrides):
    fake = mock.Mock()
    fake.get_document_lifecycle.return_value = {
        'document': {'id': 'doc-1', 'name': 'IS-IS 排障手册', 'lifecycle_status': 'published'},
        'document_version': {'id': 'ver-2', 'version_no': 2, 'lifecycle_status': 'published'},
        'events': [{'event_id': 'evt-1', 'operation': 'publish', 'from_status': 'draft', 'to_status': 'published'}],
    }
    fake.transition_document_lifecycle.return_value = {
        'document': {'id': 'doc-1', 'lifecycle_status': 'quarantined'},
        'document_version': {'id': 'ver-2', 'lifecycle_status': 'quarantined'},
        'event': {'operation': 'transition', 'to_status': 'quarantined'},
    }
    fake.rollback_document_version.return_value = {
        'document': {'id': 'doc-1', 'lifecycle_status': 'published'},
        'document_version': {'id': 'ver-1', 'lifecycle_status': 'published'},
        'event': {'operation': 'rollback'},
        'idempotent': False,
    }
    for key, value in overrides.items():
        getattr(fake, key).side_effect = value
    return fake


def _version_service(**overrides):
    fake = mock.Mock()
    fake.list_document_versions.return_value = [
        {'id': 'ver-2', 'version_no': 2, 'lifecycle_status': 'published'},
        {'id': 'ver-1', 'version_no': 1, 'lifecycle_status': 'superseded'},
    ]
    fake.compare_document_versions.return_value = {
        'document_id': 'doc-1',
        'left': {'id': 'ver-1', 'version_no': 1},
        'right': {'id': 'ver-2', 'version_no': 2},
        'changed_fields': ['content_hash'],
        'added_lines': 2,
        'removed_lines': 1,
    }
    for key, value in overrides.items():
        getattr(fake, key).side_effect = value
    return fake


class DocumentLifecycleOpsTests(SimpleTestCase):
    def _patch(self, lifecycle=None, version=None):
        return (
            mock.patch.object(ops, '_lifecycle_service', return_value=lifecycle or _lifecycle_service()),
            mock.patch.object(ops, '_version_service', return_value=version or _version_service()),
        )

    def test_lifecycle_adds_chinese_labels(self):
        lifecycle_patch, version_patch = self._patch()
        with lifecycle_patch as service, version_patch:
            payload = ops.get_lifecycle('doc-1', {'username': 'tester'})
        self.assertEqual(payload['lifecycle_status_label'], '已发布')
        self.assertEqual(payload['document']['lifecycle_status_label'], '已发布')
        service.return_value.get_document_lifecycle.assert_called_once_with('doc-1', {'username': 'tester'})

    def test_blank_and_oversized_ids_are_rejected(self):
        for value in (None, '', '   '):
            with self.assertRaisesMessage(ops.DocumentGovernanceFailure, 'document_id'):
                ops.get_lifecycle(value, {})
        with self.assertRaisesMessage(ops.DocumentGovernanceFailure, 'document_id'):
            ops.get_lifecycle('d' * (ops.MAX_ID + 1), {})

    def test_structured_errors_are_translated(self):
        cases = {
            'DOCUMENT_NOT_FOUND': (404, '知识文档不存在。'),
            'DOCUMENT_VERSION_NOT_FOUND': (404, '文档版本不存在。'),
            'DOCUMENT_LIFECYCLE_STALE': (409, '文档已被其他请求修改，请刷新后重试。'),
            'DOCUMENT_LIFECYCLE_PERMISSION_DENIED': (403, '没有执行该知识文档操作的权限。'),
        }
        for code, (status, message) in cases.items():
            lifecycle_patch, version_patch = self._patch(
                lifecycle=_lifecycle_service(get_document_lifecycle=_EngineError(code, status_code=status)),
            )
            with lifecycle_patch, version_patch:
                with self.assertRaises(ops.DocumentGovernanceFailure) as ctx:
                    ops.get_lifecycle('doc-1', {})
            self.assertEqual(ctx.exception.status_code, status)
            self.assertEqual(str(ctx.exception), message)

    def test_unknown_structured_code_uses_generic_message(self):
        lifecycle_patch, version_patch = self._patch(
            lifecycle=_lifecycle_service(get_document_lifecycle=_EngineError('WHATEVER', status_code=409)),
        )
        with lifecycle_patch, version_patch:
            with self.assertRaisesMessage(ops.DocumentGovernanceFailure, '知识文档治理操作失败'):
                ops.get_lifecycle('doc-1', {})

    def test_non_structured_exception_is_re_raised(self):
        lifecycle_patch, version_patch = self._patch(
            lifecycle=_lifecycle_service(get_document_lifecycle=RuntimeError('boom')),
        )
        with lifecycle_patch, version_patch:
            with self.assertRaises(RuntimeError):
                ops.get_lifecycle('doc-1', {})

    def test_transition_builds_engine_options(self):
        lifecycle_patch, version_patch = self._patch()
        with lifecycle_patch as service, version_patch:
            payload = ops.transition('doc-1', {
                'target_status': ' Quarantined ',
                'document_version_id': 'ver-2',
                'expected_status': 'published',
                'reason': '处置敏感内容',
                'confirm': True,
                'unknown_field': 'ignored',
            }, {'username': 'tester'})
        self.assertEqual(payload['lifecycle_status_label'], '已隔离')
        args, kwargs = service.return_value.transition_document_lifecycle.call_args
        self.assertEqual(args[:3], ('doc-1', 'quarantined', {'username': 'tester'}))
        self.assertEqual(kwargs['document_version_id'], 'ver-2')
        self.assertEqual(kwargs['expected_status'], 'published')
        self.assertEqual(kwargs['reason'], '处置敏感内容')
        self.assertNotIn('confirm', kwargs)
        self.assertNotIn('unknown_field', kwargs)

    def test_transition_requires_target_status(self):
        lifecycle_patch, version_patch = self._patch()
        with lifecycle_patch, version_patch:
            with self.assertRaisesMessage(ops.DocumentGovernanceFailure, 'target_status'):
                ops.transition('doc-1', {'reason': 'x'}, {})

    def test_versions_are_listed_with_labels(self):
        lifecycle_patch, version_patch = self._patch()
        with lifecycle_patch, version_patch:
            payload = ops.list_versions('doc-1', {})
        self.assertEqual(payload['document_id'], 'doc-1')
        self.assertEqual(payload['total'], 2)
        self.assertEqual(payload['items'][0]['lifecycle_status_label'], '已发布')
        self.assertEqual(payload['items'][1]['lifecycle_status_label'], '已被取代')

    def test_compare_requires_two_distinct_versions(self):
        lifecycle_patch, version_patch = self._patch()
        with lifecycle_patch, version_patch:
            with self.assertRaisesMessage(ops.DocumentGovernanceFailure, 'left_version_id'):
                ops.compare('doc-1', {}, {})
            with self.assertRaisesMessage(ops.DocumentGovernanceFailure, '不同的版本'):
                ops.compare('doc-1', {'left_version_id': 'v1', 'right_version_id': 'v1'}, {})

    def test_compare_passes_ids(self):
        lifecycle_patch, version_patch = self._patch()
        with lifecycle_patch, version_patch as version:
            payload = ops.compare('doc-1', {'left_version_id': 'v1', 'right_version_id': 'v2'}, {})
        self.assertEqual(payload['changed_fields'], ['content_hash'])
        version.return_value.compare_document_versions.assert_called_once_with(
            'doc-1', 'v1', 'v2', {},
        )

    def test_version_actions_require_confirmation(self):
        for action in (ops.publish, ops.supersede, ops.rollback):
            with self.assertRaisesMessage(ops.DocumentGovernanceFailure, 'confirm=true'):
                action('doc-1', 'ver-2', {}, {})

    def test_publish_passes_version(self):
        lifecycle_patch, version_patch = self._patch()
        with lifecycle_patch as service, version_patch:
            ops.publish('doc-1', 'ver-2', {'confirm': True, 'reason': '审核通过'}, {})
        args, kwargs = service.return_value.transition_document_lifecycle.call_args
        self.assertEqual(args[:2], ('doc-1', 'published'))
        self.assertEqual(kwargs['document_version_id'], 'ver-2')
        self.assertEqual(kwargs['reason'], '审核通过')

    def test_supersede_requires_replacement(self):
        lifecycle_patch, version_patch = self._patch()
        with lifecycle_patch, version_patch:
            with self.assertRaisesMessage(ops.DocumentGovernanceFailure, '替代版本'):
                ops.supersede('doc-1', 'ver-1', {'confirm': True}, {})
        lifecycle_patch, version_patch = self._patch()
        with lifecycle_patch as service, version_patch:
            ops.supersede(
                'doc-1', 'ver-1',
                {'confirm': True, 'replacement_version_id': 'ver-2'}, {},
            )
        args, kwargs = service.return_value.transition_document_lifecycle.call_args
        self.assertEqual(args[:2], ('doc-1', 'superseded'))
        self.assertEqual(kwargs['replacement_version_id'], 'ver-2')

    def test_rollback_passes_version(self):
        lifecycle_patch, version_patch = self._patch()
        with lifecycle_patch as lifecycle, version_patch:
            payload = ops.rollback('doc-1', 'ver-1', {'confirm': True}, {})
        self.assertFalse(payload['idempotent'])
        lifecycle.return_value.rollback_document_version.assert_called_once()
        args = lifecycle.return_value.rollback_document_version.call_args.args
        self.assertEqual(args[:2], ('doc-1', 'ver-1'))


class DocumentLifecycleActionTests(SimpleTestCase):
    def _request(self, data=None, query=None):
        return SimpleNamespace(
            method='POST',
            data=data or {},
            query_params=query or {},
            user=SimpleNamespace(username='tester'),
        )

    def _view(self):
        view = KnowledgeDocumentViewSet()
        view.request = self._request()
        view.netops_user = lambda: {'username': 'tester'}
        return view

    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-knowledge-document-lifecycle', kwargs={'pk': 'doc-1'}),
            '/api/netops/knowledge/documents/doc-1/lifecycle/',
        )
        self.assertEqual(
            reverse('netops-knowledge-document-versions', kwargs={'pk': 'doc-1'}),
            '/api/netops/knowledge/documents/doc-1/versions/',
        )
        self.assertEqual(
            reverse('netops-knowledge-document-versions-compare', kwargs={'pk': 'doc-1'}),
            '/api/netops/knowledge/documents/doc-1/versions/compare/',
        )
        self.assertEqual(
            reverse(
                'netops-knowledge-document-publish-version',
                kwargs={'pk': 'doc-1', 'version_id': 'ver-2'},
            ),
            '/api/netops/knowledge/documents/doc-1/versions/ver-2/publish/',
        )
        self.assertEqual(
            reverse(
                'netops-knowledge-document-supersede-version',
                kwargs={'pk': 'doc-1', 'version_id': 'ver-2'},
            ),
            '/api/netops/knowledge/documents/doc-1/versions/ver-2/supersede/',
        )
        self.assertEqual(
            reverse(
                'netops-knowledge-document-rollback-version',
                kwargs={'pk': 'doc-1', 'version_id': 'ver-2'},
            ),
            '/api/netops/knowledge/documents/doc-1/versions/ver-2/rollback/',
        )

    def test_permissions(self):
        expected = {
            'lifecycle': 'netops.knowledge.view',
            'versions': 'netops.knowledge.view',
            'versions_compare': 'netops.knowledge.view',
            'lifecycle_transition': 'netops.knowledge.manage',
            'publish_version': 'netops.knowledge.manage',
            'supersede_version': 'netops.knowledge.manage',
            'rollback_version': 'netops.knowledge.manage',
        }
        for action, permission in expected.items():
            self.assertEqual(
                KnowledgeDocumentViewSet.rbac_permissions[action], permission,
            )

    def test_lifecycle_action_returns_payload(self):
        payload = {'document': {'id': 'doc-1'}, 'lifecycle_status_label': '已发布'}
        with mock.patch.object(
            knowledge_views.document_lifecycle_ops, 'get_lifecycle',
            return_value=payload,
        ) as called:
            response = self._view().lifecycle(self._request(), pk='doc-1')
        self.assertEqual(response.data, payload)
        self.assertEqual(called.call_args.args[0], 'doc-1')

    def test_versions_action_returns_payload(self):
        payload = {'document_id': 'doc-1', 'items': [], 'total': 0}
        with mock.patch.object(
            knowledge_views.document_lifecycle_ops, 'list_versions',
            return_value=payload,
        ):
            response = self._view().versions(self._request(), pk='doc-1')
        self.assertEqual(response.data, payload)

    def test_compare_reads_query_params(self):
        payload = {'changed_fields': []}
        with mock.patch.object(
            knowledge_views.document_lifecycle_ops, 'compare',
            return_value=payload,
        ) as called:
            response = self._view().versions_compare(
                self._request(query={'left_version_id': 'v1', 'right_version_id': 'v2'}),
                pk='doc-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(called.call_args.args[1], {'left_version_id': 'v1', 'right_version_id': 'v2'})

    def test_write_actions_mirror_events(self):
        payload = {'document': {'id': 'doc-1', 'name': 'doc'}, 'event': {}}
        with mock.patch.object(
            knowledge_views.document_lifecycle_ops, 'publish', return_value=payload,
        ), mock.patch.object(knowledge_views, 'mirror_event') as mirrored:
            response = self._view().publish_version(
                self._request({'confirm': True}), pk='doc-1', version_id='ver-2',
            )
        self.assertEqual(response.data, payload)
        mirrored.assert_called_once()
        self.assertEqual(
            mirrored.call_args.kwargs['action'], 'knowledge.document.version.publish',
        )

    def test_not_found_error_becomes_404(self):
        with mock.patch.object(
            knowledge_views.document_lifecycle_ops, 'get_lifecycle',
            side_effect=ops.DocumentGovernanceFailure('知识文档不存在。', status_code=404),
        ):
            with self.assertRaises(NotFound):
                self._view().lifecycle(self._request(), pk='doc-1')

    def test_permission_error_becomes_403(self):
        with mock.patch.object(
            knowledge_views.document_lifecycle_ops, 'get_lifecycle',
            side_effect=ops.DocumentGovernanceFailure('没有权限。', status_code=403),
        ):
            with self.assertRaises(PermissionDenied):
                self._view().lifecycle(self._request(), pk='doc-1')

    def test_conflict_error_becomes_409(self):
        with mock.patch.object(
            knowledge_views.document_lifecycle_ops, 'rollback',
            side_effect=ops.DocumentGovernanceFailure('状态冲突。', status_code=409),
        ), mock.patch.object(knowledge_views, 'mirror_event'):
            with self.assertRaises(NetopsConflict):
                self._view().rollback_version(
                    self._request({'confirm': True}), pk='doc-1', version_id='ver-2',
                )

    def test_validation_error_passes_through(self):
        with mock.patch.object(
            knowledge_views.document_lifecycle_ops, 'transition',
            side_effect=ops.DocumentGovernanceFailure('target_status 不能为空。'),
        ), mock.patch.object(knowledge_views, 'mirror_event'):
            with self.assertRaises(ValidationError):
                self._view().lifecycle_transition(self._request({}), pk='doc-1')
