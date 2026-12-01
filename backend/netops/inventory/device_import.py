"""设备批量导入的凭据校验、重复判定与逐行落库。"""
from __future__ import annotations

import uuid

from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import Q

from netops.core.db import engine_connection

from .device_tools import plan_import
from .models import Device

DEVICE_WRITE_FIELDS = (
    'hostname', 'ip_address', 'platform', 'vendor', 'model', 'sn', 'serial_number',
    'status', 'role', 'site', 'site_id', 'rack_id', 'device_type_id',
    'device_category', 'function', 'zone', 'lifecycle_status', 'criticality',
    'management_port', 'snmp_port', 'credential_id', 'admin_credential_id',
    'snmp_credential_id', 'monitoring_enabled', 'config_backup_enabled',
    'onboarding_status',
)
CREDENTIAL_FIELDS = ('credential_id', 'admin_credential_id', 'snmp_credential_id')


def credential_ids_found(ids):
    wanted = {str(value) for value in ids if value}
    if not wanted:
        return set()
    placeholders = ', '.join('?' for _ in wanted)
    with engine_connection() as conn:
        rows = conn.execute(
            f'SELECT id FROM credentials WHERE id IN ({placeholders})',
            tuple(sorted(wanted)),
        ).fetchall()
    return {row['id'] if hasattr(row, 'keys') else row[0] for row in rows}


def prepare_import(records, errors, *, on_duplicate='skip'):
    """校验凭据引用并对合法记录生成 create/update/skip 动作。"""
    errors = list(errors or [])
    wanted_credentials = {
        str(record.get(field) or '')
        for record in records
        for field in CREDENTIAL_FIELDS
        if record.get(field)
    }
    found_credentials = credential_ids_found(wanted_credentials)
    valid_records = []
    for record in records:
        missing = [
            field for field in CREDENTIAL_FIELDS
            if record.get(field) and record[field] not in found_credentials
        ]
        if missing:
            errors.append({
                'row': record['row'],
                'field': missing[0],
                'message': f'引用的凭据不存在: {", ".join(record[field] for field in missing)}。',
                'hostname': record.get('hostname', ''),
                'ip_address': record.get('ip_address', ''),
            })
        else:
            valid_records.append(record)

    addresses = [record['ip_address'] for record in valid_records]
    existing = Device.objects.using('netops').filter(
        Q(hostname__in=[record['hostname'] for record in valid_records])
        | Q(ip_address__in=addresses)
    ).values('id', 'hostname', 'ip_address')
    existing_by_hostname = {}
    existing_by_ip = {}
    for row in existing:
        existing_by_hostname[str(row['hostname'] or '').lower()] = row['id']
        existing_by_ip[str(row['ip_address'] or '')] = row['id']

    actions, plan_errors = plan_import(
        valid_records,
        existing_by_hostname,
        existing_by_ip,
        on_duplicate=on_duplicate,
    )
    errors.extend(plan_errors)
    return actions, errors


def apply_import(actions, errors, *, dry_run=False):
    """按动作逐行写入；每条记录独立事务，失败行不影响其他行。"""
    errors = list(errors or [])
    created = updated = skipped = 0
    items = []
    for action in actions:
        record = action['record']
        fields = {
            key: value for key, value in record.items()
            if key in DEVICE_WRITE_FIELDS
        }
        device_id = action['device_id']
        try:
            if action['action'] == 'create':
                if not dry_run:
                    device = Device(id=f'dev-{uuid.uuid4().hex[:12]}', **fields)
                    device.save(using='netops', force_insert=True)
                    device_id = device.id
                created += 1
            elif action['action'] == 'update':
                if not dry_run:
                    with transaction.atomic(using='netops'):
                        Device.objects.using('netops').filter(pk=device_id).update(**fields)
                updated += 1
            else:
                skipped += 1
        except (IntegrityError, DatabaseError) as exc:
            errors.append({
                'row': record['row'],
                'field': '',
                'message': f'保存失败: {str(exc)[:300]}',
                'hostname': record.get('hostname', ''),
                'ip_address': record.get('ip_address', ''),
            })
            continue
        items.append({
            'row': record['row'],
            'action': action['action'],
            'device_id': device_id,
            'hostname': record.get('hostname', ''),
            'ip_address': record.get('ip_address', ''),
        })
    return {
        'created': created,
        'updated': updated,
        'skipped': skipped,
        'items': items,
        'errors': errors,
    }
