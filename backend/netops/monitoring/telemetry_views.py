"""Telemetry 只读接口：订阅、模板、采集器、协议档案与设备配置。"""
from __future__ import annotations

from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from netops.core.views import NetopsServiceViewSet, translate_engine_exception


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _page(request, default_size=20):
    try:
        page = max(1, int(request.query_params.get('page') or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(
            request.query_params.get('page_size')
            or request.query_params.get('limit')
            or default_size
        )
    except (TypeError, ValueError):
        page_size = default_size
    return page, max(1, min(page_size, 100))


class TelemetryViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def _service(self):
        from netops.engine.services import telemetry_config_service

        return telemetry_config_service

    def list(self, request):
        page, page_size = _page(request)
        service = self._service()
        payload = _run(
            service.list_subscriptions, self.netops_user(), page, page_size,
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        service = self._service()
        payload = _run(
            service.list_subscriptions, self.netops_user(), 1, 1,
            subscription_id=pk,
        )
        items = payload.get('items') or []
        if not items:
            raise NotFound('Telemetry 订阅不存在')
        item = items[0]
        return Response({
            'subscription': item,
            'runtime': item.get('runtime') or {},
        })

    @action(detail=False, methods=['get'])
    def profiles(self, request):
        payload = _run(self._service().list_profiles)
        return Response(payload)

    @action(detail=False, methods=['get'])
    def collectors(self, request):
        payload = _run(self._service().list_telemetry_collectors, self.netops_user())
        return Response(payload)

    @action(detail=False, methods=['get'])
    def templates(self, request):
        page, page_size = _page(request, 50)
        payload = _run(
            self._service().list_templates, self.netops_user(), page, page_size,
        )
        return Response(payload)

    @action(
        detail=False, methods=['get'],
        url_path=r'templates/(?P<template_id>[^/.]+)',
    )
    def template_detail(self, request, template_id=None):
        payload = _run(
            self._service().get_template, template_id, self.netops_user(),
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='tls-profiles')
    def tls_profiles(self, request):
        payload = _run(
            self._service().list_tls_profiles, self.netops_user(),
        )
        return Response(payload)

    @action(
        detail=False, methods=['get'],
        url_path=r'devices/(?P<device_id>[^/.]+)/config',
    )
    def device_config(self, request, device_id=None):
        payload = _run(
            self._service().get_device_config, device_id, self.netops_user(),
        )
        if payload is None:
            raise NotFound('该设备尚未配置 Telemetry')
        return Response(payload)

    @action(
        detail=False, methods=['get'],
        url_path=r'collectors/(?P<collector_id>[^/.]+)/capacity',
    )
    def collector_capacity(self, request, collector_id=None):
        payload = _run(
            self._service().collector_capacity, collector_id, self.netops_user(),
        )
        return Response(payload)