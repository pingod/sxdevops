"""凭据、网络设备、接口与标签的 DRF 接口（Wave 1）。"""
from __future__ import annotations

import asyncio
import ipaddress
import uuid

from django.db import IntegrityError
from django.db.models import Count, Q
from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from .device_import import (
    DEVICE_WRITE_FIELDS,
    apply_import,
    credential_ids_found,
    prepare_import,
)
from . import (
    discovery_ops, hardware_diagnostic_ops, hardware_sensor_ops, hardware_status_ops,
    interface_refresh_ops,
    librenms_probe_ops, onboarding_ops, operational_data_ops,
    parsed_command_ops, snmp_discovery_ops, snmp_diagnostics, stack_member_ops,
)
from .device_tools import (
    MAX_IMPORT_BYTES,
    build_probe_result,
    icmp_probe,
    parse_device_import_file,
    tcp_probe,
    template_csv,
    template_xlsx,
)
from .import_jobs import create_import_job, get_import_job, list_import_jobs
from .models import Device, Interface
from .rotation import (
    ROTATION_ROLES,
    get_rotation_job,
    list_rotation_jobs,
    start_rotation_job,
)
from . import tag_ops, tag_query_ops

CREDENTIAL_FIELDS = (
    'credential_name', 'credential_type', 'username', 'account_role', 'password',
    'enable_password', 'private_key', 'snmp_community', 'snmp_server',
    'snmp_security_level', 'snmp_auth_protocol', 'snmp_auth_password',
    'snmp_priv_protocol', 'snmp_priv_password', 'snmp_context_name',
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


_credential_ids_found = credential_ids_found


def _credential_ids_exist(ids):
    """校验引用的凭据存在；引擎连接不可用时直接拒绝写入。"""
    wanted = {value for value in ids if value}
    missing = wanted - _credential_ids_found(wanted)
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


def _stage(key, label, ok, detail, latency_ms=None):
    value = {'key': key, 'label': label, 'ok': bool(ok), 'detail': detail}
    if latency_ms is not None:
        value['latency_ms'] = latency_ms
    return value


def _device_row(device_id):
    with engine_connection() as conn:
        row = conn.execute('SELECT * FROM devices WHERE id = ?', (device_id,)).fetchone()
    return dict(row) if row else {}


def _resolved_credentials(device_row):
    from netops.engine.services.vault_service import resolve_device_credentials

    return resolve_device_credentials(dict(device_row))


def _ssh_stage(device, device_row):
    credentials = _resolved_credentials(device_row)
    username = credentials.get('username') or ''
    password = credentials.get('password') or ''
    if not username or not password:
        return _stage('ssh', 'SSH 登录', False, '设备缺少可用的 SSH 用户名或密码。')
    from netops.engine.services.automation_service import AutomationService

    info = {
        'hostname': device.hostname,
        'ip_address': device.ip_address,
        'username': username,
        'password': password,
        'platform': device.platform or '',
        'vendor': device.vendor or '',
        'device_category': device.device_category or '',
        'port': device.management_port or 22,
        'ssh_algorithm_profile': device_row.get('ssh_algorithm_profile') or '',
    }
    try:
        ok, error = AutomationService().check_connectivity(info)
    except Exception as exc:  # noqa: BLE001 - 对用户只返回摘要
        ok, error = False, str(exc)
    if ok:
        return _stage('ssh', 'SSH 登录', True, '认证成功并执行了只读探测命令。')
    return _stage('ssh', 'SSH 登录', False, (error or 'SSH 认证失败。')[:500])


def _snmp_stage(device, device_row):
    credentials = _resolved_credentials(device_row)
    version = str(credentials.get('snmp_credential_type') or '').lower()
    if version == 'snmpv3':
        community = {
            'username': credentials.get('snmp_username') or '',
            'auth_password': credentials.get('snmp_auth_password') or '',
            'auth_protocol': credentials.get('snmp_auth_protocol') or '',
            'priv_password': credentials.get('snmp_priv_password') or '',
            'priv_protocol': credentials.get('snmp_priv_protocol') or '',
            'context_name': credentials.get('snmp_context_name') or '',
            'security_level': credentials.get('snmp_security_level') or '',
        }
        snmp_version = '3'
        if not community['username']:
            return _stage('snmp', 'SNMP 查询', False, '设备缺少 SNMPv3 用户名。')
    else:
        community = credentials.get('snmp_community') or ''
        snmp_version = '2c'
        if not community:
            return _stage('snmp', 'SNMP 查询', False, '设备缺少可用的 SNMP 团体名或凭据。')
    from netops.engine.services.snmp_service import _snmp_get_versioned

    try:
        value = asyncio.run(_snmp_get_versioned(
            device.ip_address,
            community,
            '1.3.6.1.2.1.1.5.0',
            device.snmp_port or 161,
            snmp_version,
        ))
    except Exception as exc:  # noqa: BLE001
        value = None
        detail = str(exc)
    else:
        detail = 'SNMP sysName 返回为空或超时。'
    if value:
        return _stage('snmp', 'SNMP 查询', True, f'sysName = {value}')
    return _stage('snmp', 'SNMP 查询', False, detail[:500])


def _start_rotation_job(job_id):
    start_rotation_job(job_id)


def _validate_rotation_password(value):
    text = str(value or '')
    if len(text) < 8:
        raise ValidationError('新密码至少 8 个字符。')
    if len(text) > 128:
        raise ValidationError('新密码不能超过 128 个字符。')
    return text


class CredentialViewSet(NetopsServiceViewSet):
    netops_module = 'inventory'
    required_permissions = ('netops.credential.view',)
    rbac_permissions = {
        'list': 'netops.credential.view',
        'retrieve': 'netops.credential.view',
        'devices': 'netops.credential.view',
        'create': 'netops.credential.manage',
        'update': 'netops.credential.manage',
        'partial_update': 'netops.credential.manage',
        'destroy': 'netops.credential.manage',
        'rotate': 'netops.credential.manage',
        'retry_rotation': 'netops.credential.manage',
        'rotations': 'netops.credential.view',
        'rotation_job': 'netops.credential.view',
        'rotation_policy': 'netops.credential.view',
        'rotation_policy_impact': 'netops.credential.manage',
        'rotation_status': 'netops.credential.manage',
        'rotation_expiring': 'netops.credential.manage',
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

    def _queue_rotation(self, request, pk, *, old_password, new_password=None):
        from netops.engine.services.credential_password_sync_service import (
            create_password_sync_job,
        )

        if not old_password:
            raise ValidationError('请输入当前密码以确认轮换。')
        if new_password:
            new_password = _validate_rotation_password(new_password)
        else:
            from netops.engine.services.password_rotation_service import _generate_password

            new_password = _generate_password(20)
        with engine_connection() as conn:
            credential = self.call_service('credential_service', 'get_credential', conn, pk)
            credential_type = str(credential.get('credential_type') or '').strip().lower()
            if credential_type != 'ssh_password':
                raise ValidationError('只有 SSH 密码凭据支持自动轮换。')
            try:
                job = create_password_sync_job(
                    conn,
                    credential_id=pk,
                    new_password=new_password,
                    new_enable_password=None,
                    old_password=old_password,
                    old_enable_password=None,
                    actor_username=request.user.username,
                )
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
        if not job.get('job_id'):
            raise ValidationError('凭据尚未绑定设备，无需在线轮换；可直接编辑密码。')
        _start_rotation_job(job['job_id'])
        with engine_connection() as conn:
            detail = get_rotation_job(conn, pk, job['job_id'])
        return detail

    @action(detail=True, methods=['post'])
    def rotate(self, request, pk=None):
        detail = self._queue_rotation(
            request,
            pk,
            old_password=str(request.data.get('old_password') or ''),
            new_password=request.data.get('new_password') or '',
        )
        mirror_event(
            request,
            action='netops.credential.rotate',
            title=f'发起凭据密码轮换 {detail.get("job_id")}',
            resource_type='netops.credential',
            resource_id=pk,
            metadata={
                'job_id': detail.get('job_id'),
                'target_count': detail.get('target_count', 0),
                'generated_password': not bool(request.data.get('new_password')),
            },
        )
        return Response(detail, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=['post'], url_path=r'rotations/(?P<job_id>[^/.]+)/retry')
    def retry_rotation(self, request, pk=None, job_id=None):
        with engine_connection() as conn:
            current = get_rotation_job(conn, pk, job_id)
        if current.get('status') != 'failed' or current.get('central_commit_status') not in {
            'unchanged', 'blocked',
        }:
            raise ValidationError(
                '只有已回滚或未提交的失败轮换可以重试；人工介入的记录请先核对设备密码。'
            )
        detail = self._queue_rotation(
            request,
            pk,
            old_password=str(request.data.get('old_password') or ''),
            new_password=request.data.get('new_password') or '',
        )
        mirror_event(
            request,
            action='netops.credential.rotate_retry',
            title=f'重试凭据密码轮换 {job_id} → {detail.get("job_id")}',
            resource_type='netops.credential',
            resource_id=pk,
            metadata={'retry_of': job_id, 'job_id': detail.get('job_id')},
        )
        return Response(detail, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=['get'])
    def rotations(self, request, pk=None):
        with engine_connection() as conn:
            payload = list_rotation_jobs(
                conn,
                pk,
                page=request.query_params.get('page') or 1,
                page_size=request.query_params.get('page_size') or 20,
            )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path=r'rotations/(?P<job_id>[^/.]+)')
    def rotation_job(self, request, pk=None, job_id=None):
        with engine_connection() as conn:
            try:
                payload = get_rotation_job(conn, pk, job_id)
            except LookupError as exc:
                raise NotFound(str(exc)) from exc
        return Response(payload)

    @action(detail=False, methods=['get', 'put'], url_path='rotation-policy')
    def rotation_policy(self, request):
        from netops.engine.services.password_rotation_service import (
            get_rotation_policy as engine_get_policy,
            update_rotation_policy as engine_update_policy,
        )

        if request.method == 'GET':
            return Response(engine_get_policy())

        from rbac.services import user_has_permissions

        if not user_has_permissions(request.user, ['netops.credential.manage']):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied('没有修改凭据轮换计划的权限。')
        payload = request.data or {}
        roles = payload.get('included_roles')
        if roles is not None:
            if not isinstance(roles, list):
                raise ValidationError('included_roles 必须是数组。')
            roles = [str(role).strip().lower() for role in roles]
            invalid = [role for role in roles if role not in ROTATION_ROLES]
            if invalid:
                raise ValidationError(f'不支持的轮换角色: {", ".join(invalid)}。')
        try:
            changed = engine_update_policy(
                auto_rotate_enabled=payload.get('auto_rotate_enabled'),
                interval_days=payload.get('interval_days'),
                notify_days=payload.get('notify_days'),
                included_roles=roles,
                updated_by=request.user.username,
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        mirror_event(
            request,
            action='netops.credential.policy_update',
            title='更新凭据轮换计划',
            resource_type='netops.credential_policy',
            resource_id='default',
            metadata={'before': changed.get('before'), 'after': changed.get('after')},
        )
        return Response(changed.get('after', {}))

    @action(detail=False, methods=['get'], url_path='rotation-policy/impact')
    def rotation_policy_impact(self, request):
        from netops.engine.services.password_rotation_service import (
            preview_rotation_policy_impact,
        )

        raw = str(request.query_params.get('roles') or '').strip()
        roles = [item.strip().lower() for item in raw.split(',') if item.strip()] if raw else None
        if roles:
            invalid = [role for role in roles if role not in ROTATION_ROLES]
            if invalid:
                raise ValidationError(f'不支持的轮换角色: {", ".join(invalid)}。')
        return Response(preview_rotation_policy_impact(included_roles=roles))

    @action(detail=False, methods=['get'], url_path='rotation-status')
    def rotation_status(self, request):
        from netops.engine.services.password_rotation_service import (
            get_rotation_status as engine_rotation_status,
        )

        return Response({'items': engine_rotation_status()})

    @action(detail=False, methods=['get'], url_path='rotation-expiring')
    def rotation_expiring(self, request):
        from netops.engine.services.password_rotation_service import check_expiring

        raw = request.query_params.get('days')
        try:
            days = int(raw) if raw not in (None, '') else None
        except (TypeError, ValueError) as exc:
            raise ValidationError('days 必须是整数。') from exc
        return Response({'items': check_expiring(days_ahead=days)})


class DeviceViewSet(NetopsServiceViewSet):
    netops_module = 'inventory'
    rbac_permissions = {
        'list': 'netops.device.view',
        'retrieve': 'netops.device.view',
        'summary': 'netops.device.view',
        'interfaces': 'netops.device.view',
        'tags': 'netops.device.view',
        'connectivity': 'netops.device.view',
        'snmp_diagnostics': 'netops.device.view',
        'snmp_discovery': 'netops.device.view',
        'librenms_rule_probe': 'netops.device.view',
        'operational_data': 'netops.device.view',
        'parsed_command': 'netops.device.manage',
        'onboard': 'netops.device.manage',
        'discover': 'netops.device.manage',
        'discover_batch': 'netops.device.manage',
        'stack_members': 'netops.device.view',
        'stack_members_reconcile': 'netops.device.manage',
        'refresh_interface_inventory': 'netops.device.manage',
        'refresh_interface_status': 'netops.device.manage',
        'hardware_sensors': 'netops.device.view',
        'hardware_capabilities': 'netops.device.view',
        'hardware_discovery_runs': 'netops.device.view',
        'hardware_status': 'netops.device.view',
        'hardware_diagnostic': 'netops.device.view',
        'import_devices': 'netops.device.manage',
        'import_template': 'netops.device.view',
        'import_jobs': 'netops.device.view',
        'import_job': 'netops.device.view',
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

    @action(detail=False, methods=['get'], url_path='import/template')
    def import_template(self, request):
        fmt = str(request.query_params.get('format') or 'csv').strip().lower()
        if fmt in {'xlsx', 'excel'}:
            response = HttpResponse(
                template_xlsx(),
                content_type=(
                    'application/vnd.openxmlformats-officedocument.'
                    'spreadsheetml.sheet'
                ),
            )
            response['Content-Disposition'] = (
                'attachment; filename="netops-device-import-template.xlsx"'
            )
            return response
        if fmt not in {'csv', 'text'}:
            raise ValidationError('模板格式仅支持 csv 或 xlsx。')
        response = HttpResponse(
            template_csv().encode('utf-8-sig'),
            content_type='text/csv; charset=utf-8',
        )
        response['Content-Disposition'] = (
            'attachment; filename="netops-device-import-template.csv"'
        )
        return response

    @action(detail=False, methods=['get'], url_path='import-jobs')
    def import_jobs(self, request):
        try:
            limit = int(request.query_params.get('limit') or 20)
        except (TypeError, ValueError):
            limit = 20
        return Response(list_import_jobs(limit))

    @action(detail=False, methods=['get'], url_path=r'import-jobs/(?P<job_id>[^/]+)')
    def import_job(self, request, job_id=None):
        payload = get_import_job(job_id)
        if not payload:
            raise NotFound('导入任务不存在。')
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='import')
    def import_devices(self, request):
        upload = request.FILES.get('file')
        # 先看 size 再读，避免超大文件在解析器的 5 MB 校验前就整个进内存。
        if upload is not None and getattr(upload, 'size', 0) > MAX_IMPORT_BYTES:
            raise ValidationError('导入文件超过 5 MB 限制。')
        content = upload.read() if upload else request.data.get('content')
        if not content:
            raise ValidationError('请上传 CSV/Excel 文件或提供 content 字段。')
        filename = (
            str(getattr(upload, 'name', '') or '')
            or str(request.data.get('filename') or '')
        )
        on_duplicate = str(request.data.get('on_duplicate') or 'skip').strip().lower()
        dry_run = str(request.data.get('dry_run') or '').strip().lower() in {'1', 'true', 'yes'}
        async_mode = str(
            request.data.get('async') or request.data.get('background') or ''
        ).strip().lower() in {'1', 'true', 'yes', 'on'}
        if async_mode:
            try:
                job = create_import_job(
                    content, filename,
                    on_duplicate=on_duplicate,
                    dry_run=dry_run,
                    user=self.netops_user(),
                )
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
            mirror_event(
                request,
                action='netops.device.import.job',
                title=f'创建后台设备导入任务 {job.get("id")}',
                resource_type='netops.device_import_job',
                resource_id=job.get('id', ''),
                metadata={'filename': filename, 'dry_run': dry_run},
            )
            return Response(job, status=status.HTTP_202_ACCEPTED)
        try:
            records, errors = parse_device_import_file(content, filename)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        try:
            actions, errors = prepare_import(records, errors, on_duplicate=on_duplicate)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        result = apply_import(actions, errors, dry_run=dry_run)
        errors = result['errors']
        created = result['created']
        updated = result['updated']
        skipped = result['skipped']
        items = result['items']

        processed_rows = {action['row'] for action in actions}
        processed_rows |= {error.get('row') for error in errors if error.get('row')}
        failed_rows = len({error.get('row') for error in errors if error.get('row')})
        if not dry_run:
            mirror_event(
                request,
                action='netops.device.import',
                title=f'批量导入网络设备（新增 {created}，更新 {updated}，跳过 {skipped}）',
                resource_type='netops.device_batch',
                metadata={
                    'created': created,
                    'updated': updated,
                    'skipped': skipped,
                    'failed': failed_rows,
                    'on_duplicate': on_duplicate,
                },
            )
        return Response({
            'dry_run': dry_run,
            'total': len(processed_rows),
            'created': created,
            'updated': updated,
            'skipped': skipped,
            'failed': failed_rows,
            'errors': errors,
            'items': items,
        })

    @action(detail=True, methods=['post'])
    def connectivity(self, request, pk=None):
        mode = str(request.data.get('mode') or 'quick').strip().lower()
        if mode not in {'quick', 'deep', 'snmp'}:
            raise ValidationError('mode 只接受 quick、deep 或 snmp。')
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        try:
            ipaddress.ip_address(device.ip_address or '')
        except ValueError as exc:
            raise ValidationError('设备管理 IP 不合法，无法测试连通性。') from exc

        stages = []
        if mode in {'quick', 'deep'}:
            stages.append(icmp_probe(device.ip_address))
            stages.append(tcp_probe(device.ip_address, device.management_port or 22))
            tcp_ok = bool(stages[-1] and stages[-1].get('ok'))
            if mode == 'deep':
                if tcp_ok:
                    stages.append(_ssh_stage(device, _device_row(device.id)))
                else:
                    stages.append(_stage(
                        'ssh', 'SSH 登录', False,
                        'TCP 端口不可达，已跳过 SSH 登录校验。',
                    ))
        else:
            stages.append(_snmp_stage(device, _device_row(device.id)))

        result = build_probe_result(
            {'id': device.id, 'hostname': device.hostname, 'ip_address': device.ip_address},
            mode,
            stages,
        )
        mirror_event(
            request,
            action='netops.device.connectivity',
            title=f'连通性测试 {device.hostname or device.ip_address}（{mode}）',
            resource_type='netops.device',
            resource_id=device.id,
            resource_name=device.hostname,
            metadata={
                'mode': mode,
                'success': result['success'],
                'stages': [
                    {'key': stage['key'], 'ok': stage['ok']}
                    for stage in result['stages']
                ],
            },
        )
        return Response(result)

    @action(detail=True, methods=['post'], url_path='snmp-diagnostics')
    def snmp_diagnostics(self, request, pk=None):
        """只读读取 MIB-2 系统标量与 LLDP 邻居。"""
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        row = _device_row(device.id)
        if not row:
            raise NotFound('设备不存在。')
        result = snmp_diagnostics.probe(row)
        status = str(result.get('status') or 'failed')
        mirror_event(
            request,
            action='netops.device.snmp_diagnostics',
            title=f'SNMP 诊断 {device.hostname or device.ip_address}',
            summary=result.get('message') or f'诊断状态：{status}',
            result='failure' if status == 'failed' else 'success',
            severity='warning' if status in {'failed', 'unsupported'} else 'info',
            resource_type='netops.device',
            resource_id=device.id,
            resource_name=device.hostname,
            metadata={
                'status': status,
                'version': result.get('version'),
                'lldp_status': (result.get('lldp') or {}).get('status'),
                'neighbor_count': len((result.get('lldp') or {}).get('neighbors') or []),
            },
        )
        return Response(result)

    @action(detail=True, methods=['get'], url_path='snmp-discovery')
    def snmp_discovery(self, request, pk=None):
        """只读返回硬件发现的交接状态与设备身份，不触发采集或外部请求。"""
        try:
            payload = snmp_discovery_ops.discover(pk)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='librenms-rule-probe')
    def librenms_rule_probe(self, request, pk=None):
        """按固定 LibreNMS 规则对单台设备做一次只读探测。"""
        with engine_connection() as conn:
            try:
                result = librenms_probe_ops.probe_rules(conn, pk)
            except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
                mirror_failure(
                    request,
                    action='netops.device.librenms_rule_probe',
                    title='LibreNMS 固定规则探测',
                    error='LibreNMS 固定规则探测失败。',
                    resource_type='netops.device',
                    resource_id=str(pk or ''),
                )
                raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.device.librenms_rule_probe',
            title=f"LibreNMS 规则探测 {result.get('hostname') or ''}".strip(),
            summary=f"状态 {result.get('status')}，发现 {result.get('sensor_count') or 0} 个传感器",
            result='failure' if not result.get('success') else 'success',
            severity='info' if result.get('success') else 'warning',
            resource_type='netops.device',
            resource_id=str(pk or ''),
            metadata={
                'status': result.get('status'),
                'sensor_count': result.get('sensor_count') or 0,
                'rule_source_commit': (result.get('rule') or {}).get('source_commit') or '',
            },
        )
        return Response(result)

    def _hardware_read(self, function, pk, *args):
        """执行只读硬件浏览函数，统一收敛引擎异常。"""
        with engine_connection() as conn:
            try:
                return function(conn, pk, *args)
            except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
                raise translate_engine_exception(exc) from exc

    @action(detail=True, methods=['get'], url_path='hardware-sensors')
    def hardware_sensors(self, request, pk=None):
        """按设备浏览 SNMP 硬件传感器（CPU/内存/温度/风扇/电源/光模块）。"""
        if not Device.objects.filter(pk=pk).exists():
            raise NotFound('设备不存在。')
        payload = self._hardware_read(
            hardware_sensor_ops.list_sensors, pk, request.query_params,
        )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='hardware-capabilities')
    def hardware_capabilities(self, request, pk=None):
        """按设备浏览各来源/部件类别的硬件采集覆盖状态。"""
        if not Device.objects.filter(pk=pk).exists():
            raise NotFound('设备不存在。')
        payload = self._hardware_read(hardware_sensor_ops.list_capabilities, pk)
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='hardware-discovery-runs')
    def hardware_discovery_runs(self, request, pk=None):
        """按设备浏览最近的硬件发现尝试。"""
        if not Device.objects.filter(pk=pk).exists():
            raise NotFound('设备不存在。')
        payload = self._hardware_read(
            hardware_sensor_ops.list_discovery_runs, pk, request.query_params,
        )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='hardware-status')
    def hardware_status(self, request, pk=None):
        """按设备汇总风扇/电源的新鲜可信状态（不推断缺失样本）。"""
        if not Device.objects.filter(pk=pk).exists():
            raise NotFound('设备不存在。')
        payload = self._hardware_read(hardware_status_ops.get_status, pk)
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='hardware-diagnostic')
    def hardware_diagnostic(self, request, pk=None):
        """按设备诊断已保存的 SNMP 硬件库存状态（只读，不触发采集）。"""
        if not Device.objects.filter(pk=pk).exists():
            raise NotFound('设备不存在。')
        payload = self._hardware_read(hardware_diagnostic_ops.diagnose, pk)
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='interfaces/refresh-inventory')
    def refresh_interface_inventory(self, request, pk=None):
        """按设备刷新 IF-MIB 接口名称与索引（只读 SNMP，不执行 CLI）。"""
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        try:
            payload = interface_refresh_ops.refresh_inventory(pk)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            mirror_failure(
                request,
                action='netops.device.interface_inventory_refresh',
                title=f'刷新接口清单 {device.hostname or device.ip_address}',
                error='刷新接口清单失败，请检查 SNMP 凭据、采集开关与网络可达性。',
                resource_type='netops.device',
                resource_id=device.id,
                resource_name=device.hostname,
            )
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.device.interface_inventory_refresh',
            title=f'刷新接口清单 {device.hostname or device.ip_address}',
            summary=(
                f"接口 {payload.get('interface_count', 0)} 个，"
                f"更新 {payload.get('updated_count', 0)} 条"
            ),
            resource_type='netops.device',
            resource_id=device.id,
            resource_name=device.hostname,
            metadata={
                'interface_count': payload.get('interface_count', 0),
                'updated_count': payload.get('updated_count', 0),
            },
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='interfaces/refresh-status')
    def refresh_interface_status(self, request, pk=None):
        """按设备刷新 IF-MIB 接口状态、MAC 与 MTU（只读 SNMP，不执行 CLI）。"""
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        try:
            payload = interface_refresh_ops.refresh_status(pk)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            mirror_failure(
                request,
                action='netops.device.interface_status_refresh',
                title=f'刷新接口状态 {device.hostname or device.ip_address}',
                error='刷新接口状态失败，请检查 SNMP 凭据、采集开关与网络可达性。',
                resource_type='netops.device',
                resource_id=device.id,
                resource_name=device.hostname,
            )
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.device.interface_status_refresh',
            title=f'刷新接口状态 {device.hostname or device.ip_address}',
            summary=(
                f"接口 {payload.get('interface_count', 0)} 个，"
                f"更新 {payload.get('updated_count', 0)} 条，"
                f"MAC {payload.get('mac_count', 0)} 个"
            ),
            resource_type='netops.device',
            resource_id=device.id,
            resource_name=device.hostname,
            metadata={
                'interface_count': payload.get('interface_count', 0),
                'updated_count': payload.get('updated_count', 0),
                'mac_count': payload.get('mac_count', 0),
                'mac_complete': payload.get('mac_complete'),
                'skipped_count': len(payload.get('skipped_interfaces') or []),
            },
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='operational-data')
    def operational_data(self, request, pk=None):
        """按分类采集接口、邻居、路由与设备环境等只读运营数据。"""
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        try:
            payload = operational_data_ops.collect(device, request.data)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            mirror_failure(
                request,
                action='netops.device.operational_data',
                title=f'运营数据采集 {device.hostname or device.ip_address}',
                error='运营数据采集失败，请检查设备凭据、平台类型与采集策略。',
                resource_type='netops.device',
                resource_id=device.id,
                resource_name=device.hostname,
            )
            raise translate_engine_exception(exc) from exc
        summary = payload['summary']
        mirror_event(
            request,
            action='netops.device.operational_data',
            title=f'运营数据采集 {device.hostname or device.ip_address}',
            summary=(
                f"分类 {summary['category_count']} 个，成功 {summary['successful_categories']}，"
                f"失败 {summary['failed_categories']}，记录 {summary['total_records']} 条"
            ),
            severity='warning' if summary['failed_categories'] else 'info',
            resource_type='netops.device',
            resource_id=device.id,
            resource_name=device.hostname,
            metadata={
                'categories': summary['requested_categories'],
                'successful_categories': summary['successful_categories'],
                'failed_categories': summary['failed_categories'],
                'total_records': summary['total_records'],
                'auth_role': payload['auth_role'],
                'include_raw': payload['include_raw'],
            },
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='parsed-command')
    def parsed_command(self, request, pk=None):
        """按已发布平台动作执行自定义只读命令，返回解析记录与原始输出。"""
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        payload = request.data if isinstance(request.data, dict) else {}
        try:
            result = parsed_command_ops.run(
                device.id, payload, self.netops_user(),
            )
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            mirror_failure(
                request,
                action='netops.device.parsed_command',
                title=f'自定义查询 {device.hostname or device.ip_address}',
                error='自定义查询失败，请检查命令是否绑定已发布平台动作与设备连通性。',
                resource_type='netops.device',
                resource_id=device.id,
                resource_name=device.hostname,
            )
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.device.parsed_command',
            title=f'自定义查询 {device.hostname or device.ip_address}',
            summary=(
                f"命令 {len(result['commands'])} 条，"
                f"记录 {result['count']} 条，"
                f"{'成功' if result['success'] else '部分失败'}"
            ),
            severity='info' if result['success'] else 'warning',
            resource_type='netops.device',
            resource_id=device.id,
            resource_name=device.hostname,
            metadata={
                'command_count': len(result['commands']),
                'action_codes': result['action_codes'],
                'record_count': result['count'],
                'success': result['success'],
                'auth_role': result['auth_role'],
            },
        )
        return Response(result)

    @action(detail=True, methods=['post'])
    def onboard(self, request, pk=None):
        """推进设备口令上手状态机：绑定凭据、验证、启用或重置。"""
        payload = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = onboarding_ops.run(conn, pk, payload)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            mirror_failure(
                request,
                action='netops.device.onboard',
                title=f'设备入网 {pk}',
                error='设备入网操作失败，请检查凭据与当前入网状态。',
                resource_type='netops.device',
                resource_id=str(pk or ''),
            )
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.device.onboard',
            title=f"设备入网 {result.get('device_id')}",
            summary=(
                f"{result.get('previous_status')} → {result.get('onboarding_status')}"
            ),
            resource_type='netops.device',
            resource_id=str(result.get('device_id') or ''),
            metadata={
                'action': result.get('action'),
                'previous_status': result.get('previous_status'),
                'onboarding_status': result.get('onboarding_status'),
            },
        )
        return Response(result)

    @action(detail=True, methods=['post'])
    def discover(self, request, pk=None):
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        try:
            payload = discovery_ops.discover_device(
                device.id,
                request.user.get_username(),
                self.netops_user(),
            )
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.device.discover',
            title=f'主动发现 {device.hostname or device.id}',
            summary=(
                f"观察 {payload.get('observations') or 0} 条，"
                f"差异 {payload.get('findings') or 0} 条"
            ),
            result='success' if payload.get('success') else 'failed',
            severity='info' if payload.get('success') else 'warning',
            resource_type='netops.device',
            resource_id=device.id,
            resource_name=device.hostname,
            metadata={
                'success': payload.get('success'),
                'discovery_run_id': payload.get('discovery_run_id'),
                'reconciliation_run_id': payload.get('reconciliation_run_id'),
                'observations': payload.get('observations'),
                'findings': payload.get('findings'),
            },
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='discover-batch')
    def discover_batch(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            payload = discovery_ops.start_discovery(
                data.get('device_ids'),
                request.user.get_username(),
            )
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.device.discover_batch',
            title=f"批量主动发现 {payload.get('device_count') or 0} 台设备",
            summary=f"作业 {payload.get('job_id') or '-'}",
            resource_type='netops_job',
            resource_id=str(payload.get('job_id') or ''),
            metadata={
                'device_ids': payload.get('device_ids') or [],
                'device_count': payload.get('device_count'),
                'status': payload.get('status'),
            },
        )
        return Response(payload, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=['get'], url_path='stack-members')
    def stack_members(self, request, pk=None):
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        include_history = str(
            request.query_params.get('include_history') or ''
        ).strip().lower() in {'1', 'true', 'yes'}
        try:
            payload = stack_member_ops.list_members(
                getattr(device, 'asset_id', None),
                include_history=include_history,
            )
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)

    @action(
        detail=True, methods=['post'],
        url_path='stack-members/reconcile',
    )
    def stack_members_reconcile(self, request, pk=None):
        device = Device.objects.filter(pk=pk).first()
        if not device:
            raise NotFound('设备不存在。')
        try:
            payload = stack_member_ops.reconcile(getattr(device, 'asset_id', None))
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.device.stack_members_reconcile',
            title=f'堆叠成员 SNMP 对账 {device.hostname or device.id}',
            summary=(
                f"匹配 {payload.get('matched_count') or 0}，"
                f"缺失 {payload.get('missing_count') or 0}，"
                f"不一致 {payload.get('mismatch_count') or 0}"
            ),
            resource_type='netops.device',
            resource_id=device.id,
            resource_name=device.hostname,
            metadata={
                'asset_id': payload.get('asset_id'),
                'matched_count': payload.get('matched_count'),
                'missing_count': payload.get('missing_count'),
                'mismatch_count': payload.get('mismatch_count'),
                'unregistered_count': payload.get('unregistered_count'),
            },
        )
        return Response(payload)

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


class StackMemberViewSet(NetopsServiceViewSet):
    """堆叠成员导入与更换；成员列表与对账挂在设备详情下。"""

    netops_module = 'inventory'
    rbac_permissions = {
        'import_preview': 'netops.device.manage',
        'import_commit': 'netops.device.manage',
        'replace': 'netops.device.manage',
    }

    @action(detail=False, methods=['post'], url_path='import/preview')
    def import_preview(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            payload = stack_member_ops.preview(data.get('rows'))
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.stack_member.import_preview',
            title=f"堆叠成员导入预览 {payload['summary']['total']} 行",
            summary=(
                f"冲突 {payload['summary']['conflict']} 行，"
                f"可提交：{'是' if payload['can_commit'] else '否'}"
            ),
            resource_type='netops_stack_member_import',
            metadata={
                'summary': payload['summary'],
                'can_commit': payload['can_commit'],
            },
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='import')
    def import_commit(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            payload = stack_member_ops.commit(
                data.get('rows'),
                request.user.get_username(),
                self.netops_user(),
            )
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.stack_member.import_commit',
            title=(
                f"堆叠成员导入 新增 {payload['created']}、"
                f"更新 {payload['updated']}、不变 {payload['unchanged']}"
            ),
            resource_type='netops_stack_member_import',
            metadata={
                'created': payload['created'],
                'updated': payload['updated'],
                'unchanged': payload['unchanged'],
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def replace(self, request, pk=None):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            payload = stack_member_ops.replace(
                pk,
                data,
                request.user.get_username(),
                self.netops_user(),
            )
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        new_member = payload.get('new_member') or {}
        mirror_event(
            request,
            action='netops.stack_member.replace',
            title=f"更换堆叠成员 {new_member.get('serial_number') or pk}",
            resource_type='netops_stack_member',
            resource_id=str(new_member.get('id') or pk),
            metadata={
                'asset_id': new_member.get('asset_id'),
                'member_number': new_member.get('member_number'),
                'status': new_member.get('status'),
            },
        )
        return Response(payload)


class TagViewSet(NetopsServiceViewSet):
    netops_module = 'inventory'
    rbac_permissions = {
        'list': 'netops.tag.view',
        'retrieve': 'netops.tag.view',
        'categories': 'netops.tag.view',
        'statistics': 'netops.tag.view',
        'query': 'netops.tag.view',
        'resolve_devices': 'netops.tag.view',
        'create': 'netops.tag.manage',
        'update': 'netops.tag.manage',
        'partial_update': 'netops.tag.manage',
        'destroy': 'netops.tag.manage',
        'seed_tags': 'netops.tag.manage',
        'batch_devices': 'netops.tag.manage',
    }

    def list(self, request):
        category = str(request.query_params.get('category') or '').strip() or None
        keyword = str(request.query_params.get('q') or '').strip()
        with engine_connection() as conn:
            rows = self.call_service(
                'tag_service', 'list_tag_definitions', conn, category=category,
            )
        rows = tag_ops.filter_definitions(rows, keyword)
        return Response({'items': rows, 'total': len(rows)})

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            tag = self.call_service('tag_service', 'get_tag_definition', conn, pk)
        if not tag:
            raise NotFound('标签不存在。')
        return Response(tag)

    def create(self, request):
        try:
            payload = tag_ops.normalize_create(request.data or {})
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        with engine_connection() as conn:
            tag = self.call_service(
                'tag_service', 'create_tag_definition', conn, **payload,
            )
        mirror_event(
            request,
            action='netops.tag.create',
            title='创建设备标签',
            summary=f"{tag.get('category')}/{tag.get('code')}",
            resource_type='tag',
            resource_id=str(tag.get('id') or ''),
            resource_name=str(tag.get('label') or ''),
            metadata={'category': tag.get('category'), 'code': tag.get('code')},
        )
        return Response(tag, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        try:
            payload = tag_ops.normalize_update(request.data or {})
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        with engine_connection() as conn:
            tag = self.call_service(
                'tag_service', 'update_tag_definition', conn, pk, **payload,
            )
        if not tag:
            raise NotFound('标签不存在。')
        mirror_event(
            request,
            action='netops.tag.update',
            title='更新设备标签',
            summary=f"{tag.get('category')}/{tag.get('code')}",
            resource_type='tag',
            resource_id=pk,
            resource_name=str(tag.get('label') or ''),
            metadata={'fields': sorted(payload)},
        )
        return Response(tag)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            removed = self.call_service(
                'tag_service', 'delete_tag_definition', conn, pk,
            )
        if not removed:
            raise NotFound('标签不存在。')
        mirror_event(
            request,
            action='netops.tag.delete',
            title='删除设备标签',
            resource_type='tag',
            resource_id=pk,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['get'])
    def categories(self, request):
        with engine_connection() as conn:
            rows = self.call_service('tag_service', 'list_tag_categories', conn)
        return Response({'items': rows, 'total': len(rows)})

    @action(detail=False, methods=['get'])
    def statistics(self, request):
        with engine_connection() as conn:
            payload = self.call_service('tag_service', 'get_tag_statistics', conn)
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='query')
    def query(self, request):
        try:
            with engine_connection() as conn:
                payload = tag_query_ops.query_devices(conn, request.query_params)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='resolve-devices')
    def resolve_devices(self, request):
        payload = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = tag_query_ops.resolve_devices(conn, payload)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(result)

    @action(detail=False, methods=['post'], url_path='devices/batch')
    def batch_devices(self, request):
        try:
            with engine_connection() as conn:
                result = tag_ops.batch_tag_devices(
                    conn, request.data or {}, self.netops_user().get('username', ''),
                )
        except Exception as exc:
            mirror_failure(
                request,
                action='netops.tag.batch_assign',
                title='批量设置设备标签失败',
                error='批量设置设备标签失败，请检查设备与标签是否有效。',
                resource_type='tag',
            )
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.tag.batch_assign',
            title='批量设置设备标签',
            summary=(
                f"{result.get('device_count')} 台设备 × "
                f"{result.get('tag_count')} 个标签，新增 {result.get('assigned')} 个绑定"
            ),
            resource_type='tag',
            metadata=result,
        )
        return Response(result)

    @action(detail=False, methods=['post'], url_path='seed', url_name='seed')
    def seed_tags(self, request):
        with engine_connection() as conn:
            inserted = self.call_service(
                'tag_service', 'seed_builtin_tags', conn,
            )
        mirror_event(
            request,
            action='netops.tag.seed',
            title='初始化内置标签',
            summary=f'新增 {inserted or 0} 个内置标签',
            resource_type='tag',
            metadata={'inserted': inserted or 0},
        )
        return Response({'inserted': inserted or 0})