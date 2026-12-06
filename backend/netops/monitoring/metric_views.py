"""原生指标查询接口：可用性、最新值、区间与白名单查询。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet, translate_engine_exception


class MetricProviderUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = '指标后端不可用，请检查 MONITORING_METRIC_BACKEND 与 VictoriaMetrics 配置。'
    default_code = 'metric_provider_unavailable'


def _provider():
    from netops.engine.services import metric_provider

    try:
        return metric_provider.provider_from_environment(
            connection_factory=engine_connection,
        )
    except Exception as exc:  # noqa: BLE001 - provider 构造失败统一 503
        raise MetricProviderUnavailable() from exc


_SHADOW_METRICS = (
    'cpu_usage_percent',
    'memory_usage_percent',
    'interface_oper_status',
    'interface_rx_bps',
    'interface_in_errors_rate',
)


def _shadow_provider():
    from netops.engine.services import metric_provider

    try:
        return metric_provider.ShadowMetricProvider(
            metric_provider.NativeMetricProvider(engine_connection),
            metric_provider.VictoriaMetricsMetricProvider(),
            sink=None,
        )
    except Exception as exc:  # noqa: BLE001 - provider 构造失败统一 503
        raise MetricProviderUnavailable() from exc


def _allowed_metrics():
    from netops.engine.services.metric_provider import ALLOWED_METRICS

    return ALLOWED_METRICS


def _require_metric(value):
    metric = str(value or '').strip()
    if not metric:
        raise ValidationError('metric_key 不能为空')
    allowed = _allowed_metrics()
    if metric not in allowed:
        raise ValidationError(f'不支持的指标：{metric}')
    return metric


def _parse_time(value, label):
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (TypeError, ValueError) as exc:
        raise ValidationError(f'{label} 必须是 ISO 8601 时间') from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class MetricViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)
    rbac_permissions = {
        'list': 'netops.monitoring.view',
        'availability': 'netops.monitoring.view',
        'latest': 'netops.monitoring.view',
        'range': 'netops.monitoring.view',
        'shadow_compare': 'netops.monitoring.view',
    }

    def list(self, request):
        """白名单查询：未指定 metric_key 时返回可用指标清单。"""
        params = request.query_params
        metric_key = str(params.get('metric_key') or '').strip()
        if not metric_key:
            return Response({
                'provider': _provider().name,
                'metrics': sorted(_allowed_metrics()),
            })
        metric = _require_metric(metric_key)
        asset_id = str(params.get('asset_id') or '').strip()
        if not asset_id:
            raise ValidationError('asset_id 不能为空')
        provider = _provider()
        payload = _run(provider.latest, asset_id=asset_id, metric_key=metric)
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='availability')
    def availability(self, request):
        params = request.query_params
        asset_id = str(params.get('asset_id') or '').strip()
        if not asset_id:
            raise ValidationError('asset_id 不能为空')
        metric = _require_metric(params.get('metric_key'))
        try:
            window_seconds = int(params.get('window_seconds') or 300)
        except (TypeError, ValueError):
            raise ValidationError('window_seconds 必须是整数')
        window_seconds = max(60, min(window_seconds, 86400))
        payload = _run(
            _provider().availability,
            asset_id=asset_id, metric_key=metric, window_seconds=window_seconds,
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='latest')
    def latest(self, request):
        params = request.query_params
        asset_id = str(params.get('asset_id') or '').strip()
        if not asset_id:
            raise ValidationError('asset_id 不能为空')
        raw_keys = params.get('metric_keys') or params.get('metric_key') or ''
        keys = [item.strip() for item in str(raw_keys).split(',') if item.strip()]
        if not keys:
            raise ValidationError('metric_keys 不能为空')
        metrics = [_require_metric(key) for key in keys]
        provider = _provider()
        items = _run(
            provider.batch_instant,
            [(metric, asset_id, metric) for metric in metrics],
        )
        return Response({'asset_id': asset_id, 'provider': provider.name, 'items': items})

    @action(detail=False, methods=['get'], url_path='range')
    def range(self, request):
        params = request.query_params
        asset_id = str(params.get('asset_id') or '').strip()
        if not asset_id:
            raise ValidationError('asset_id 不能为空')
        metric = _require_metric(params.get('metric_key'))
        start_raw = params.get('start')
        end_raw = params.get('end')
        if start_raw and end_raw:
            start = _parse_time(start_raw, 'start')
            end = _parse_time(end_raw, 'end')
        else:
            try:
                hours = int(params.get('hours') or 6)
            except (TypeError, ValueError):
                raise ValidationError('hours 必须是整数')
            end = datetime.now(timezone.utc)
            start = end - timedelta(hours=max(1, min(hours, 168)))
        if end <= start:
            raise ValidationError('end 必须晚于 start')
        if end - start > timedelta(days=7):
            raise ValidationError('查询区间不能超过 7 天')
        try:
            step_seconds = int(params.get('step_seconds') or 60)
        except (TypeError, ValueError):
            raise ValidationError('step_seconds 必须是整数')
        step_seconds = max(10, min(step_seconds, 3600))
        payload = _run(
            _provider().range,
            query=metric,
            start=start,
            end=end,
            step_seconds=step_seconds,
            asset_id=asset_id,
            metric_key=metric,
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='shadow-compare')
    def shadow_compare(self, request):
        """只读对比同一指标的 native 与 VictoriaMetrics 采样，不写任何观测行。"""
        params = request.query_params
        asset_id = str(params.get('asset_id') or '').strip()
        if not asset_id:
            raise ValidationError('asset_id 不能为空')
        raw_keys = params.get('metric_keys') or ','.join(_SHADOW_METRICS)
        metrics = [_require_metric(key.strip()) for key in str(raw_keys).split(',') if key.strip()]
        if not metrics:
            raise ValidationError('metric_keys 不能为空')
        shadow = _shadow_provider()
        items = []
        unavailable = []
        for metric in metrics:
            try:
                result = shadow.instant(query=metric, asset_id=asset_id, metric_key=metric)
            except Exception:  # noqa: BLE001 - 单个指标失败不影响其余对比
                unavailable.append({'metric_key': metric, 'reason': '指标后端查询失败'})
                continue
            comparison = result.get('shadow') if isinstance(result, dict) else None
            if not comparison:
                unavailable.append({'metric_key': metric, 'reason': '该指标没有原生对照来源'})
            elif comparison.get('vm_value') is None:
                unavailable.append({'metric_key': metric, 'reason': 'VictoriaMetrics 暂无可比数据'})
            elif comparison.get('native_value') is None:
                unavailable.append({'metric_key': metric, 'reason': '原生指标暂无可比数据'})
            else:
                items.append(comparison)
        if not items:
            raise MetricProviderUnavailable('Shadow 对比需要可用的原生指标与 VictoriaMetrics 数据。')
        matched = sum(1 for item in items if item.get('status') == 'MATCH')
        return Response({
            'asset_id': asset_id,
            'provider': 'shadow',
            'requested_count': len(metrics),
            'compared_count': len(items),
            'match_count': matched,
            'mismatch_count': len(items) - matched,
            'coverage': round(len(items) / len(metrics), 4),
            'tolerance': getattr(shadow, 'tolerance', 0.05),
            'items': items,
            'unavailable': unavailable,
            'redacted': True,
        })
