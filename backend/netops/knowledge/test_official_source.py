"""官方来源建议复核、批量 Seed 与站点告警的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsConflict
from netops.knowledge import official_source_ops as ops
from netops.knowledge import views as knowledge_views
from netops.knowledge.views import KnowledgeIngestionImportViewSet


class _EngineError(ValueError):
    def __init__(self, code, message='engine error', *, status_code=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _suggestion_row(**overrides):
    row = {
        'id': 'oss_abc123',
        'tenant_id': 'tenant-default',
        'trace_id': 'trace-1',
        'request_id': 'req-secret',
        'query_hash': 'hash-secret',
        'vendor': 'VendorA',
        'product_model': 'CoreSwitch 9000',
        'software_release': 'V200R010',
        'feature': 'IS-IS',
        'label': 'VendorA 官方配置指南',
        'suggested_url': 'https://vendor.example/docs/a',
        'reviewed_url': None,
        'source_kind': 'configuration_guide',
        'status': 'pending',
        'reviewer_id': None,
        'reviewed_at': None,
        'source_registry_id': None,
        'ingestion_job_id': None,
        'document_id': None,
        'recheck_trace_id': None,
        'recheck_status': None,
        'error_code': None,
        'created_at': '2026-12-03T00:00:00+00:00',
        'updated_at': '2026-12-03T00:00:00+00:00',
    }
    row.update(overrides)
    return row


def _seed_item(index=0, **overrides):
    item = {
        'index': index,
        'url': f'https://vendor.example/docs/{index}',
        'success': True,
        'replayed': False,
        'continuation_required': False,
        'job': {'id': f'job-{index}', 'execution_state': 'succeeded', 'phase': 'completed', 'progress_percent': 100},
        'source_id': f'src-{index}',
        'source_version_id': f'ver-{index}',
        'policy': {
            'operational_enforced': True,
            'terms_review': {'required': True, 'status': 'approved', 'reviewer_present': True},
            'robots': {'policy': 'allow', 'outcome': 'allowed', 'allowed': True, 'error_code': ''},
        },
        'error': None,
    }
    item.update(overrides)
    return item


def _alert_row(**overrides):
    row = {
        'id': 'alert-1',
        'host': 'vendor.example',
        'alert_code': 'ROBOTS_DISALLOWED',
        'severity': 'major',
        'title': 'Official source site requires attention',
        'status': 'open',
        'observed_count': 2,
        'failure_count': 2,
        'first_seen_at': '2026-12-03T00:00:00Z',
        'last_seen_at': '2026-12-03T00:05:00Z',
        'source_ids': ['src-1'],
        'resolved_at': None,
    }
    row.update(overrides)
    return row


def _supplement_engine(**overrides):
    fake = mock.Mock()
    fake.OfficialSourceSupplementError = _EngineError
    fake.list_official_source_suggestions.return_value = {
        'items': [_suggestion_row()],
        'total': 1,
        'page': 1,
        'page_size': 20,
        'total_pages': 1,
    }
    fake.review_official_source_suggestion.return_value = _suggestion_row(
        status='imported', reviewed_url='https://vendor.example/docs/a',
        reviewer_id='tester', reviewed_at='2026-12-03T00:10:00+00:00',
    )
    for key, value in overrides.items():
        getattr(fake, key).side_effect = value
    return fake


def _seed_engine(**overrides):
    fake = mock.Mock()
    fake.OfficialSeedBatchError = _EngineError
    fake.collect_official_seed_batch.return_value = {
        'batch_id': 'seed_batch_abc',
        'tenant_id': 'tenant-default',
        'item_count': 1,
        'succeeded_count': 1,
        'failed_count': 0,
        'rate_limit_per_minute': 6,
        'concurrency': 2,
        'backoff_base_seconds': 0.25,
        'elapsed_ms': 12,
        'items': [_seed_item()],
        'alerts': [],
    }
    fake.list_site_anomaly_alerts.return_value = [_alert_row()]
    for key, value in overrides.items():
        getattr(fake, key).side_effect = value
    return fake


def _seed_payload(**overrides):
    payload = {
        'items': [{
            'url': 'https://vendor.example/docs/a',
            'source_kind': 'configuration_guide',
            'vendor': 'VendorA',
            'product_family': 'CoreSwitch 9000',
            'version_scope': {'primary': 'V200R010', 'compatibility': 'V200R008'},
            'terms_review_status': 'approved',
            'feature': 'IS-IS',
        }],
        'rate_limit_per_minute': 6,
        'concurrency': 2,
        'backoff_base_seconds': 0.25,
    }
    payload.update(overrides)
    return payload


class OfficialSourceRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-knowledge-ingestion-official-source-suggestions'),
            '/api/netops/knowledge/ingestion/official-source-suggestions/',
        )
        self.assertEqual(
            reverse(
                'netops-knowledge-ingestion-official-source-suggestion-review',
                kwargs={'suggestion_id': 'oss_abc123'},
            ),
            '/api/netops/knowledge/ingestion/official-source-suggestions/oss_abc123/review/',
        )
        self.assertEqual(
            reverse('netops-knowledge-ingestion-official-seed-batch'),
            '/api/netops/knowledge/ingestion/official-seed-batch/',
        )
        self.assertEqual(
            reverse('netops-knowledge-ingestion-official-site-alerts'),
            '/api/netops/knowledge/ingestion/official-site-alerts/',
        )

    def test_permissions_split_read_and_write(self):
        mapping = KnowledgeIngestionImportViewSet.rbac_permissions
        self.assertEqual(mapping['official_source_suggestions'], 'netops.knowledge.view')
        self.assertEqual(mapping['official_site_alerts'], 'netops.knowledge.view')
        self.assertEqual(mapping['official_source_suggestion_review'], 'netops.knowledge.manage')
        self.assertEqual(mapping['official_seed_batch'], 'netops.knowledge.manage')


class OfficialSuggestionListTests(SimpleTestCase):
    def test_list_projects_whitelist_and_labels(self):
        engine = _supplement_engine()
        with mock.patch.object(ops, '_supplement_service', return_value=engine), \
                mock.patch.object(ops, '_tenant', return_value=None):
            payload = ops.list_suggestions({}, {'username': 'tester'})
        item = payload['items'][0]
        self.assertEqual(set(item) - {'status_label'}, set(ops.SUGGESTION_FIELDS))
        self.assertNotIn('tenant_id', item)
        self.assertNotIn('request_id', item)
        self.assertNotIn('query_hash', item)
        self.assertEqual(item['status_label'], '待复核')
        self.assertEqual(payload['total'], 1)

    def test_list_passes_filters_and_paging(self):
        engine = _supplement_engine()
        with mock.patch.object(ops, '_supplement_service', return_value=engine), \
                mock.patch.object(ops, '_tenant', return_value='tenant-a'):
            ops.list_suggestions(
                {'status': 'approved', 'search': 'IS-IS', 'page': '2', 'page_size': '50'},
                {'username': 'tester'},
            )
        kwargs = engine.list_official_source_suggestions.call_args.kwargs
        self.assertEqual(kwargs['tenant_id'], 'tenant-a')
        self.assertEqual(kwargs['status'], 'approved')
        self.assertEqual(kwargs['search'], 'IS-IS')
        self.assertEqual(kwargs['page'], 2)
        self.assertEqual(kwargs['page_size'], 50)

    def test_list_defaults_to_pending(self):
        engine = _supplement_engine()
        with mock.patch.object(ops, '_supplement_service', return_value=engine), \
                mock.patch.object(ops, '_tenant', return_value=None):
            ops.list_suggestions({}, {})
        self.assertEqual(
            engine.list_official_source_suggestions.call_args.kwargs['status'], 'pending',
        )

    def test_list_rejects_invalid_status_and_paging(self):
        with self.assertRaises(ops.OfficialSourceFailure):
            ops.list_suggestions({'status': 'unknown'}, {})
        with self.assertRaises(ops.OfficialSourceFailure):
            ops.list_suggestions({'page_size': 101}, {})
        with self.assertRaises(ops.OfficialSourceFailure):
            ops.list_suggestions({'page': 0}, {})
        with self.assertRaises(ops.OfficialSourceFailure):
            ops.list_suggestions({'search': 'x' * 129}, {})

    def test_engine_error_translates_to_chinese(self):
        engine = _supplement_engine(
            list_official_source_suggestions=_EngineError('BOOM', 'raw', status_code=500)
        )
        with mock.patch.object(ops, '_supplement_service', return_value=engine), \
                mock.patch.object(ops, '_tenant', return_value=None):
            with self.assertRaises(ops.OfficialSourceFailure) as ctx:
                ops.list_suggestions({}, {})
        self.assertIn('官方来源', str(ctx.exception))


class OfficialSuggestionReviewTests(SimpleTestCase):
    def test_review_approve_passes_fields(self):
        engine = _supplement_engine()
        data = {
            'decision': 'approve',
            'vendor': ' VendorA ',
            'product_model': 'CoreSwitch 9000',
            'software_release': 'V200R010',
            'feature': 'IS-IS',
            'url': 'https://vendor.example/docs/a',
            'source_kind': 'configuration_guide',
        }
        with mock.patch.object(ops, '_supplement_service', return_value=engine), \
                mock.patch.object(ops, '_tenant', return_value=None):
            payload = ops.review_suggestion('oss_abc123', data, {'username': 'tester'})
        kwargs = engine.review_official_source_suggestion.call_args.kwargs
        self.assertEqual(kwargs['decision'], 'approve')
        self.assertEqual(kwargs['fields']['vendor'], 'VendorA')
        self.assertEqual(payload['status'], 'imported')
        self.assertEqual(set(payload) - {'status_label'}, set(ops.SUGGESTION_FIELDS))

    def test_review_reject_does_not_require_scope(self):
        engine = _supplement_engine(
            review_official_source_suggestion=mock.Mock(
                return_value=_suggestion_row(status='rejected')
            )
        )
        with mock.patch.object(ops, '_supplement_service', return_value=engine), \
                mock.patch.object(ops, '_tenant', return_value=None):
            payload = ops.review_suggestion(
                'oss_abc123', {'decision': 'reject'}, {'username': 'tester'},
            )
        self.assertEqual(payload['status'], 'rejected')

    def test_review_rejects_invalid_decision(self):
        for decision in ('', 'maybe', None):
            with self.assertRaises(ops.OfficialSourceFailure):
                ops.review_suggestion('oss_abc123', {'decision': decision}, {})

    def test_review_requires_suggestion_id(self):
        with self.assertRaises(ops.OfficialSourceFailure):
            ops.review_suggestion('   ', {'decision': 'reject'}, {})

    def test_review_translates_engine_status_codes(self):
        cases = (
            (404, 'OFFICIAL_SUGGESTION_NOT_FOUND', '官方来源建议不存在'),
            (409, 'OFFICIAL_SUGGESTION_ALREADY_REVIEWED', '已完成复核'),
            (400, 'OFFICIAL_SUGGESTION_SCOPE_INCOMPLETE', '必须补齐'),
        )
        for status, code, needle in cases:
            engine = _supplement_engine(
                review_official_source_suggestion=_EngineError(code, 'raw', status_code=status)
            )
            with mock.patch.object(ops, '_supplement_service', return_value=engine), \
                    mock.patch.object(ops, '_tenant', return_value=None):
                with self.assertRaises(ops.OfficialSourceFailure) as ctx:
                    ops.review_suggestion('oss_abc123', {'decision': 'approve'}, {})
            self.assertEqual(ctx.exception.status_code, status)
            self.assertIn(needle, str(ctx.exception))

    def test_review_unknown_engine_code_is_generic_chinese(self):
        engine = _supplement_engine(
            review_official_source_suggestion=_EngineError('SOMETHING', 'raw', status_code=400)
        )
        with mock.patch.object(ops, '_supplement_service', return_value=engine), \
                mock.patch.object(ops, '_tenant', return_value=None):
            with self.assertRaises(ops.OfficialSourceFailure) as ctx:
                ops.review_suggestion('oss_abc123', {'decision': 'reject'}, {})
        self.assertIn('官方来源操作失败', str(ctx.exception))


class OfficialSeedBatchTests(SimpleTestCase):
    def test_seed_batch_projects_and_drops_tenant(self):
        engine = _seed_engine()
        with mock.patch.object(ops, '_seed_service', return_value=engine):
            payload = ops.submit_seed_batch(_seed_payload(), {'username': 'tester'})
        self.assertEqual(payload['batch_id'], 'seed_batch_abc')
        self.assertEqual(payload['item_count'], 1)
        self.assertNotIn('tenant_id', payload)
        item = payload['items'][0]
        self.assertEqual(item['job']['id'], 'job-0')
        self.assertNotIn('tenant_id', item)
        self.assertTrue(item['policy']['terms_review']['required'])
        self.assertTrue(item['policy']['robots']['allowed'])

    def test_seed_batch_passes_knobs(self):
        engine = _seed_engine()
        with mock.patch.object(ops, '_seed_service', return_value=engine):
            ops.submit_seed_batch(
                _seed_payload(rate_limit_per_minute=3, concurrency=4, backoff_base_seconds=1.5),
                {'username': 'tester'},
            )
        kwargs = engine.collect_official_seed_batch.call_args.kwargs
        self.assertEqual(kwargs['rate_limit_per_minute'], 3)
        self.assertEqual(kwargs['concurrency'], 4)
        self.assertEqual(kwargs['backoff_base_seconds'], 1.5)
        items = engine.collect_official_seed_batch.call_args.args[1]
        self.assertEqual(items[0]['version_scope']['primary'], 'V200R010')
        self.assertEqual(items[0]['terms_review_status'], 'approved')

    def test_seed_batch_rejects_bad_shapes(self):
        bad_payloads = (
            {'items': 'not-a-list'},
            {'items': []},
            {'items': [{}] * 21},
            _seed_payload(items=['not-an-object']),
            _seed_payload(items=[{'url': '', 'vendor': 'V', 'product_family': 'P',
                                  'version_scope': {'primary': 'a', 'compatibility': 'b'},
                                  'terms_review_status': 'approved'}]),
            _seed_payload(items=[{'url': 'https://vendor.example/a', 'vendor': 'V',
                                  'product_family': 'P', 'version_scope': {},
                                  'terms_review_status': 'approved'}]),
            _seed_payload(items=[{'url': 'https://vendor.example/a', 'vendor': 'V',
                                  'product_family': 'P',
                                  'version_scope': {'primary': 'a', 'compatibility': 'b'},
                                  'terms_review_status': 'pending'}]),
            _seed_payload(rate_limit_per_minute=0),
            _seed_payload(rate_limit_per_minute=31),
            _seed_payload(concurrency=0),
            _seed_payload(concurrency=5),
            _seed_payload(backoff_base_seconds=-1),
            _seed_payload(backoff_base_seconds=6),
        )
        for payload in bad_payloads:
            with self.assertRaises(ops.OfficialSourceFailure):
                ops.submit_seed_batch(payload, {})

    def test_seed_batch_translates_preflight_403(self):
        engine = _seed_engine(
            collect_official_seed_batch=_EngineError('SEED_PREFLIGHT_FAILED', 'raw', status_code=403)
        )
        with mock.patch.object(ops, '_seed_service', return_value=engine):
            with self.assertRaises(ops.OfficialSourceFailure) as ctx:
                ops.submit_seed_batch(_seed_payload(), {})
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn('白名单预检', str(ctx.exception))

    def test_seed_batch_translates_duplicate_409(self):
        engine = _seed_engine(
            collect_official_seed_batch=_EngineError('SEED_DUPLICATE_URL', 'raw', status_code=409)
        )
        with mock.patch.object(ops, '_seed_service', return_value=engine):
            with self.assertRaises(ops.OfficialSourceFailure) as ctx:
                ops.submit_seed_batch(_seed_payload(), {})
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn('不能重复', str(ctx.exception))


class OfficialSiteAlertTests(SimpleTestCase):
    def test_site_alerts_project_and_label(self):
        engine = _seed_engine()
        with mock.patch.object(ops, '_seed_service', return_value=engine):
            payload = ops.list_site_alerts({}, {'username': 'tester'})
        item = payload['items'][0]
        self.assertEqual(set(item) - {'severity_label'}, set(ops.ALERT_FIELDS))
        self.assertEqual(item['severity_label'], '严重')
        self.assertEqual(payload['total'], 1)

    def test_site_alerts_pass_filters(self):
        engine = _seed_engine()
        with mock.patch.object(ops, '_seed_service', return_value=engine):
            ops.list_site_alerts({'host': 'vendor.example', 'status': 'open', 'limit': '10'}, {})
        kwargs = engine.list_site_anomaly_alerts.call_args.kwargs
        self.assertEqual(kwargs['host'], 'vendor.example')
        self.assertEqual(kwargs['status'], 'open')
        self.assertEqual(kwargs['limit'], 10)

    def test_site_alerts_reject_bad_status_and_limit(self):
        with self.assertRaises(ops.OfficialSourceFailure):
            ops.list_site_alerts({'status': 'closed'}, {})
        with self.assertRaises(ops.OfficialSourceFailure):
            ops.list_site_alerts({'limit': 201}, {})
        with self.assertRaises(ops.OfficialSourceFailure):
            ops.list_site_alerts({'limit': 0}, {})


class OfficialSourceActionTests(SimpleTestCase):
    def _request(self, data=None, query=None):
        return SimpleNamespace(
            method='POST',
            data=data or {},
            query_params=query or {},
            user=SimpleNamespace(username='tester'),
        )

    def _view(self):
        view = KnowledgeIngestionImportViewSet()
        view.request = self._request()
        view.netops_user = lambda: {'username': 'tester'}
        return view

    def test_list_action_returns_payload(self):
        payload = {'items': [], 'total': 0}
        with mock.patch.object(
            knowledge_views.official_source_ops, 'list_suggestions', return_value=payload,
        ) as called:
            response = self._view().official_source_suggestions(self._request(query={'status': 'all'}))
        self.assertEqual(response.data, payload)
        self.assertEqual(called.call_args.args[0], {'status': 'all'})

    def test_review_action_mirrors_event(self):
        payload = {'id': 'oss_abc123', 'status': 'imported', 'vendor': 'VendorA'}
        with mock.patch.object(
            knowledge_views.official_source_ops, 'review_suggestion', return_value=payload,
        ) as called, mock.patch.object(knowledge_views, 'mirror_event') as mirror:
            response = self._view().official_source_suggestion_review(
                self._request({'decision': 'approve'}), suggestion_id='oss_abc123',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(called.call_args.args[0], 'oss_abc123')
        mirror.assert_called_once()
        self.assertEqual(
            mirror.call_args.kwargs['action'],
            'knowledge.ingestion.official_suggestion_review',
        )

    def test_seed_batch_action_returns_202(self):
        payload = {'batch_id': 'seed_batch_abc', 'item_count': 1, 'succeeded_count': 1, 'failed_count': 0}
        with mock.patch.object(
            knowledge_views.official_source_ops, 'submit_seed_batch', return_value=payload,
        ), mock.patch.object(knowledge_views, 'mirror_event') as mirror:
            response = self._view().official_seed_batch(self._request(_seed_payload()))
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data, payload)
        mirror.assert_called_once()
        self.assertEqual(
            mirror.call_args.kwargs['action'],
            'knowledge.ingestion.official_seed_batch',
        )

    def test_site_alerts_action_returns_payload(self):
        payload = {'items': [], 'total': 0}
        with mock.patch.object(
            knowledge_views.official_source_ops, 'list_site_alerts', return_value=payload,
        ):
            response = self._view().official_site_alerts(self._request(query={'limit': '5'}))
        self.assertEqual(response.data, payload)

    def test_view_translates_status_codes(self):
        cases = (
            (404, NotFound),
            (403, PermissionDenied),
            (409, NetopsConflict),
            (400, ValidationError),
        )
        for status, exception in cases:
            with mock.patch.object(
                knowledge_views.official_source_ops, 'review_suggestion',
                side_effect=ops.OfficialSourceFailure('引擎错误。', status_code=status),
            ), mock.patch.object(knowledge_views, 'mirror_event'):
                with self.assertRaises(exception):
                    self._view().official_source_suggestion_review(
                        self._request({'decision': 'approve'}), suggestion_id='oss_abc123',
                    )

    def test_view_does_not_mirror_failed_review(self):
        with mock.patch.object(
            knowledge_views.official_source_ops, 'review_suggestion',
            side_effect=ops.OfficialSourceFailure('官方来源建议不存在。', status_code=404),
        ), mock.patch.object(knowledge_views, 'mirror_event') as mirror:
            with self.assertRaises(NotFound):
                self._view().official_source_suggestion_review(
                    self._request({'decision': 'reject'}), suggestion_id='oss_missing',
                )
        mirror.assert_not_called()
