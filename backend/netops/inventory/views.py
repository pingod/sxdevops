"""凭据、网络设备、接口与标签的 DRF 接口（Wave 1）。"""
from __future__ import annotations

import ipaddress
import uuid

from django.db import IntegrityError
from django.db.models import Count, Q
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet

from .models import Device, Interface

CREDENTIAL_FIELDS = (
    'credential_name', 'credential_type', 'username', 'account_role', 'password',
    'enable_password', 'private_key', 'snmp_community', 'snmp_server',
    'snmp_security_level', 'snmp_auth_protocol', 'snmp_auth_password',
    'snmp_priv_protocol', 'snmp_priv_password', 'snmp_context_name',
)
DEVICE_WRITE_FIELDS = (
    'hostname', 'ip_address', 'platform', 'vendor', 'model', 'sn', 'serial_number',
    'status', 'role', 'site', 'site_id', 'rack_id', 'device_type_id',
    'device_category', 'function', 'zone', 'lifecycle_status', 'criticality',
    'management_port', 'snmp_port', 'credential_id', 'admin_credential_id',
    'snmp_credential_id', 'monitoring_enabled', 'config_backup_enabled',
    'onboarding_status',
)
DEVICE_ORDERING = {
    'hostname', 'ip_address', 'platform', 'status', 'site', 'vendor',
    'lifecycle_status', 'criticality', 'last_discovered',
}
INTERFACE_FIELDS = (
    'id', 'interface_name', 'description', 'admin_status', 'oper_status',
    'mac_address', 'mtu', 'speed', 'interface_type', 'primary_ip', 'ip_address',
    'vlan_mode', 'access_vlan', 'last_seen',
)


def _payload_fields(data, allowed):
    return {key: data[key] for key in allowed if key in data}


def _credential_ids_exist(ids):
    """校验引用的凭据存在；引擎连接不可用时直接拒绝写入。"""
    wanted = {value for value in ids if value}
    if not wanted:
        return
    placeholders = ', '.join('?' for _ in wanted)
    with engine_connection() as conn:
        rows = conn.execute(
            f'SELECT id FROM credentials WHERE id IN ({placeholders})',
            tuple(sorted(wanted)),
        ).fetchall()
    found = {row['id'] if hasattr(row, 'keys') else row[0] for row in rows}
    missing = wanted - found
    if missing:
        raise ValidationError(f'凭据不存在: {", ".join(sorted(missing))}')


def _device_payload(device, include_tags=False):
    payload = {
        'id': device.id,
        'hostname': device.hostname,
        'ip_address': device.ip_address,
        'platform': device.platform,
        'platform_profile_id': device.platform_profile_id or '',
        'vendor': device.vendor,
        'model': device.model,
        'sn': device.sn,
        'serial_number': device.serial_number,
        'status': device.status,
        'role': device.role,
        'site': device.site,
        'site_id': device.site_id,
        'rack_id': device.rack_id,
        'device_type_id': device.device_type_id,
        'device_category': device.device_category,
        'function': device.function,
        'zone': device.zone,
        'lifecycle_status': device.lifecycle_status,
        'criticality': device.criticality,
        'management_port': device.management_port,
        'snmp_port': device.snmp_port,
        'credential_id': device.credential_id or '',
        'admin_credential_id': device.admin_credential_id,
        'snmp_credential_id': device.snmp_credential_id,
        'monitoring_enabled': bool(device.monitoring_enabled),
        'config_backup_enabled': bool(device.config_backup_enabled),
        'last_discovered': device.last_discovered,
        'source_type': device.source_type,
        'onboarding_status': device.onboarding_status,
    }
    if include_tags:
        payload['tags'] = _device_tags(device.id)
    return payload


def _device_tags(device_id):
    try:
        with engine_connection() as conn:
            from netops.engine.services import tag_service

            return tag_service.get_device_tags(conn, device_id)
    except Exception:  # noqa: BLE001 - 标签失败不影响设备详情
        return []


class CredentialViewSet(NetopsServiceViewSet):
    netops_module = 'inventory'
    rbac_permissions = {
        'list': 'netops.credential.view',
        'retrieve': 'netops.credential.view',
        'devices': 'netops.credential.view',
        'create': 'netops.credential.manage',
        'update': 'netops.credential.manage',
        'partial_update': 'netops.credential.manage',
        'destroy': 'netops.credential.manage',
    }

    def list(self, request):
        with engine_connection() as conn:
            rows = self.call_service('credential_service', 'list_credentials', conn)
        search = str(request.query_params.get('search') or '').strip().lower()
        credential_type = str(request.query_params.get('credential_type') or '').strip()
        if search:
            rows = [
                row for row in rows
                if search in str(row.get('credential_name') or '').lower()
                or search in str(row.get('username') or '').lower()
            ]
        if credential_type:
            rows = [row for row in rows if row.get('credential_type') == credential_type]
        pagination = self.get_pagination(default_page_size=20)
        items = rows[pagination.offset:pagination.offset + pagination.limit]
        return pagination.response(items, len(rows))

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            return Response(self.call_service('credential_service', 'get_credential', conn, pk))

    def create(self, request):
        fields = _payload_fields(request.data, CREDENTIAL_FIELDS)
        if not str(fields.get('credential_name') or '').strip():
            raise ValidationError('凭据名称不能为空。')
        with engine_connection() as conn:
            credential = self.call_service(
                'credential_service', 'create_credential', conn, **fields
            )
        mirror_event(
            request,
            action='netops.credential.create',
            title=f'新增网络凭据 {credential.get("credential_name")}',
            resource_type='netops.credential',
            resource_id=credential.get('id', ''),
            resource_name=credential.get('credential_name', ''),
        )
        return Response(credential, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        fields = _payload_fields(request.data, CREDENTIAL_FIELDS)
        with engine_connection() as conn:
            credential = self.call_service(
                'credential_service', 'update_credential', conn, pk, **fields
            )
        mirror_event(
            request,
            action='netops.credential.update',
            title=f'更新网络凭据 {credential.get("credential_name")}',
            resource_type='netops.credential',
            resource_id=pk,
            resource_name=credential.get('credential_name', ''),
        )
        return Response(credential)

    def partial_update(self, request, pk=None):
        return self.update(request, pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            credential = self.call_service(
                'credential_service', 'get_credential', conn, pk
            )
            in_use = self.call_service(
                'credential_service', 'count_devices_using', conn, pk
            )
            if in_use:
                raise ValidationError(
                    f'凭据仍被 {in_use} 台设备引用，请先解绑或更换凭据。'
                )
            self.call_service('credential_service', 'delete_credential', conn, pk)
        mirror_event(
            request,
            action='netops.credential.delete',
            title=f'删除网络凭据 {credential.get("credential_name")}',
            resource_type='netops.credential',
            resource_id=pk,
            resource_name=credential.get('credential_name', ''),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['get'])
    def devices(self, request, pk=None):
        with engine_connection() as conn:
            rows = self.call_service(
                'credential_service', 'list_devices_using', conn, pk
            )
        return Response({'items': rows, 'total': len(rows)})


class DeviceViewSet(NetopsServiceViewSet):
    netops_module = 'inventory'
    rbac_permissions = {
        'list': 'netops.device.view',
        'retrieve': 'netops.device.view',
        'summary': 'netops.device.view',
        'interfaces': 'netops.device.view',
        'tags': 'netops.device.view',
        'create': 'netops.device.manage',
        'update': 'netops.device.manage',
        'partial_update': 'netops.device.manage',
        'destroy': 'netops.device.manage',
    }

    def _queryset(self):
        queryset = Device.objects.all()
        params = self.request.query_params
        search = str(params.get('search') or '').strip()
        if search:
            queryset = queryset.filter(
                Q(hostname__icontains=search)
                | Q(ip_address__icontains=search)
                | Q(sn__icontains=search)
                | Q(serial_number__icontains=search)
                | Q(model__icontains=search)
                | Q(vendor__icontains=search)
                | Q(site__icontains=search)
            )
        for field in ('platform', 'status', 'site', 'vendor', 'device_category',
                      'lifecycle_status', 'credential_id', 'role'):
            value = str(params.get(field) or '').strip()
            if value:
                queryset = queryset.filter(**{field: value})
        return queryset

    def _ordering(self):
        params = self.request.query_params
        key = str(params.get('sort_key') or 'hostname')
        direction = str(params.get('sort_direction') or 'asc').lower()
        if key not in DEVICE_ORDERING:
            key = 'hostname'
        prefix = '-' if direction == 'desc' else ''
        return f'{prefix}{key}', f'{prefix}id'

    def list(self, request):
        queryset = self._queryset()
        total = queryset.count()
        order = self._ordering()
        pagination = self.get_pagination(default_page_size=20)
        rows = queryset.order_by(*order)[
            pagination.offset:pagination.offset + pagination.limit
        ]
        items = [_device_payload(row) for row in rows]
        return pagination.response(items, total)

    def retrieve(self, request, pk=None):
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        payload = _device_payload(device, include_tags=True)
        payload['interface_count'] = Interface.objects.filter(device_id=device.id).count()
        return Response(payload)

    def create(self, request):
        fields = _payload_fields(request.data, DEVICE_WRITE_FIELDS)
        hostname = str(fields.get('hostname') or '').strip()
        ip_address = str(fields.get('ip_address') or '').strip()
        if not hostname:
            raise ValidationError('主机名不能为空。')
        if not ip_address:
            raise ValidationError('管理 IP 不能为空。')
        try:
            ipaddress.ip_address(ip_address)
        except ValueError as exc:
            raise ValidationError('管理 IP 格式不合法。') from exc
        _credential_ids_exist([
            fields.get('credential_id'),
            fields.get('admin_credential_id'),
            fields.get('snmp_credential_id'),
        ])
        device = Device(
            id=f'dev-{uuid.uuid4().hex[:12]}',
            hostname=hostname,
            ip_address=ip_address,
            **{key: value for key, value in fields.items()
               if key not in {'hostname', 'ip_address'}},
        )
        device.save(force_insert=True)
        mirror_event(
            request,
            action='netops.device.create',
            title=f'新增网络设备 {hostname}',
            resource_type='netops.device',
            resource_id=device.id,
            resource_name=hostname,
        )
        return Response(_device_payload(device), status=status.HTTP_201_CREATED)

    def _update_device(self, request, pk, partial):
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        fields = _payload_fields(request.data, DEVICE_WRITE_FIELDS)
        if 'hostname' in fields and not str(fields['hostname'] or '').strip():
            raise ValidationError('主机名不能为空。')
        if 'ip_address' in fields:
            try:
                ipaddress.ip_address(str(fields['ip_address'] or '').strip())
            except ValueError as exc:
                raise ValidationError('管理 IP 格式不合法。') from exc
        _credential_ids_exist([
            fields.get('credential_id'),
            fields.get('admin_credential_id'),
            fields.get('snmp_credential_id'),
        ])
        for key, value in fields.items():
            if key == 'ip_address':
                value = str(value or '').strip()
            setattr(device, key, value)
        device.save()
        mirror_event(
            request,
            action='netops.device.update',
            title=f'更新网络设备 {device.hostname}',
            resource_type='netops.device',
            resource_id=device.id,
            resource_name=device.hostname,
        )
        return Response(_device_payload(device))

    def update(self, request, pk=None):
        return self._update_device(request, pk, partial=False)

    def partial_update(self, request, pk=None):
        return self._update_device(request, pk, partial=True)

    def destroy(self, request, pk=None):
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        hostname = device.hostname
        try:
            device.delete()
        except IntegrityError as exc:
            mirror_failure(
                request,
                action='netops.device.delete',
                title=f'删除网络设备 {hostname}',
                error=str(exc),
                resource_type='netops.device',
                resource_id=pk,
            )
            raise ValidationError(
                '设备仍被配置快照、容量或合规记录引用，请先清理关联数据。'
            ) from exc
        mirror_event(
            request,
            action='netops.device.delete',
            title=f'删除网络设备 {hostname}',
            resource_type='netops.device',
            resource_id=pk,
            resource_name=hostname,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['get'])
    def summary(self, request):
        queryset = self._queryset()
        total = queryset.count()
        online = queryset.filter(status__iexact='online').count()
        platforms = list(
            queryset.values('platform')
            .annotate(count=Count('id'))
            .order_by('-count')[:8]
        )
        return Response({
            'total': total,
            'online': online,
            'offline': total - online,
            'platforms': platforms,
        })

    @action(detail=True, methods=['get'])
    def interfaces(self, request, pk=None):
        if not Device.objects.filter(pk=pk).exists():
            raise NotFound('设备不存在。')
        rows = Interface.objects.filter(device_id=pk)
        pagination = self.get_pagination(default_page_size=50, max_page_size=500)
        total = rows.count()
        items = [
            {field: getattr(row, field) for field in INTERFACE_FIELDS}
            for row in rows[pagination.offset:pagination.offset + pagination.limit]
        ]
        return pagination.response(items, total)

    @action(detail=True, methods=['get', 'put'])
    def tags(self, request, pk=None):
        if not Device.objects.filter(pk=pk).exists():
            raise NotFound('设备不存在。')
        if request.method == 'PUT':
            from rbac.services import user_has_permissions

            if not user_has_permissions(request.user, ['netops.tag.manage']):
                from rest_framework.exceptions import PermissionDenied

                raise PermissionDenied('没有管理设备标签的权限。')
            tag_ids = request.data.get('tag_ids') or []
            if not isinstance(tag_ids, list):
                raise ValidationError('tag_ids 必须是数组。')
            try:
                with engine_connection() as conn:
                    from netops.engine.services import tag_service

                    tag_service.set_device_tags(
                        conn, pk, [str(item) for item in tag_ids],
                        created_by=self.request.user.username,
                    )
                    conn.commit()
                    payload = tag_service.get_device_tags(conn, pk)
            except Exception as exc:  # noqa: BLE001
                from netops.core.views import translate_engine_exception

                raise translate_engine_exception(exc) from exc
            mirror_event(
                request,
                action='netops.device.tags',
                title=f'设置设备标签 {pk}',
                resource_type='netops.device',
                resource_id=pk,
                metadata={'tag_ids': tag_ids},
            )
            return Response({'items': payload, 'total': len(payload)})
        return Response({'items': _device_tags(pk)})


class TagViewSet(NetopsServiceViewSet):
    netops_module = 'inventory'
    rbac_permissions = {
        'list': 'netops.tag.view',
        'categories': 'netops.tag.view',
    }

    def list(self, request):
        category = request.query_params.get('category') or None
        with engine_connection() as conn:
            from netops.engine.services import tag_service

            try:
                rows = tag_service.list_tag_definitions(conn, category=category)
            except Exception as exc:  # noqa: BLE001
                from netops.core.views import translate_engine_exception

                raise translate_engine_exception(exc) from exc
        return Response({'items': rows, 'total': len(rows)})

    @action(detail=False, methods=['get'])
    def categories(self, request):
        with engine_connection() as conn:
            from netops.engine.services import tag_service

            try:
                rows = tag_service.list_tag_categories(conn)
            except Exception as exc:  # noqa: BLE001
                from netops.core.views import translate_engine_exception

                raise translate_engine_exception(exc) from exc
        return Response({'items': rows, 'total': len(rows)})