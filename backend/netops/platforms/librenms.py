"""LibreNMS 原生实例、无线控制器与设备绑定。

实例 CRUD、健康检查与设备验证复用引擎的 LibreNMS 运行时客户端；绑定写入
沿用上游 `librenms_device_bindings` 表，并在启用前要求实例健康。无线控制器
按引擎无线 OS 规则同步到本地缓存，绑定支持逐条与批量操作，实例删除要求
显式处理既有绑定。
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone

from asgiref.sync import async_to_sync

from netops.core.db import engine_connection

INSTANCE_NAME_MAX = 128
INSTANCE_URL_MAX = 512
INSTANCE_TOKEN_MAX = 128
DESIRED_STATES = {'enabled', 'disabled'}
SYNC_STATUSES = {'pending', 'synced', 'failed', 'disabled'}
WIRELESS_SYNC_STATUSES = {'idle', 'syncing', 'synced', 'failed'}
MAX_BULK_BINDINGS = 50
# 这些 OS 既可能承载无线控制器，也可能是普通路由交换设备；只有型号/硬件
# 命中无线特征时才计入控制器，避免把整个 iOS/Comware 设备池当成无线控制器。
_GENERIC_WIRELESS_OS = frozenset({'ios', 'iosxe', 'comware', 'vrp'})
_WIRELESS_MODEL_TOKENS = (
    'air-', 'wlc', 'c9800', 'ewc', 'wireless', 'wlan',
    'ac6005', 'ac6605', 'ruckus', 'wavence',
)
_WIRELESS_OS_KEYS = None


class LibreNMSUnavailable(RuntimeError):
    """LibreNMS 实例不可达或客户端不可用。"""


def _runtime():
    from netops.engine.services import librenms_runtime_client

    return librenms_runtime_client


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value, field, limit, *, required=False):
    text = str(value or '').strip()
    if required and not text:
        raise ValueError(f'{field} 必填')
    if len(text) > limit:
        raise ValueError(f'{field} 长度不能超过 {limit}')
    return text


def _bool(value, field, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in {'1', 'true', 'yes', 'on'}:
        return True
    if isinstance(value, str) and value.strip().lower() in {'0', 'false', 'no', 'off'}:
        return False
    raise ValueError(f'{field} 必须是布尔值')


def _safe_instance(row):
    data = dict(row) if row is not None else {}
    return {
        'id': data.get('id'),
        'display_name': data.get('display_name') or '',
        'base_url': data.get('base_url') or '',
        'token_credential_id': data.get('token_credential_id') or '',
        'has_token': bool(data.get('has_token')),
        'engine_version': data.get('engine_version') or '',
        'engine_commit': data.get('engine_commit') or '',
        'enabled': bool(data.get('enabled')),
        'health_state': data.get('health_state') or 'unknown',
        'health_checked_at': data.get('health_checked_at') or '',
        'health_error_code': data.get('health_error_code') or '',
        'wireless_sync_status': data.get('wireless_sync_status') or 'idle',
        'wireless_sync_error_code': data.get('wireless_sync_error_code') or '',
        'wireless_sync_error_text': data.get('wireless_sync_error_text') or '',
        'wireless_last_synced_at': data.get('wireless_last_synced_at') or '',
        'wireless_controller_count': int(data.get('wireless_controller_count') or 0),
        'created_at': data.get('created_at') or '',
        'updated_at': data.get('updated_at') or '',
    }


def _instance_select():
    return """SELECT i.*,
                     (c.encrypted_password IS NOT NULL AND c.encrypted_password <> '') AS has_token
                FROM librenms_instances i
                LEFT JOIN credentials c ON c.id = i.token_credential_id"""


def _load_instance(conn, instance_id):
    row = conn.execute(
        f'{_instance_select()} WHERE i.id = ? LIMIT 1', (instance_id,)
    ).fetchone()
    return dict(row) if row else None


def _require_instance(conn, instance_id):
    instance = _load_instance(conn, instance_id)
    if not instance:
        raise LookupError('LibreNMS 实例不存在')
    return instance


def _require_api_token(conn, credential_id):
    credential_id = str(credential_id or '').strip()
    if not credential_id:
        raise ValueError('token_credential_id 必填')
    row = conn.execute(
        'SELECT id, credential_type, encrypted_password FROM credentials WHERE id = ? LIMIT 1',
        (credential_id,),
    ).fetchone()
    if not row:
        raise ValueError('LibreNMS API Token 凭据不存在')
    if str(row['credential_type'] or '').casefold() != 'api_token':
        raise ValueError('凭据类型必须是 API Token')
    if not str(row['encrypted_password'] or '').strip():
        raise ValueError('API Token 凭据没有密钥')
    return dict(row)


def _instance_token(conn, instance):
    row = conn.execute(
        """SELECT c.credential_type, c.encrypted_password
             FROM librenms_instances i
             JOIN credentials c ON c.id = i.token_credential_id
            WHERE i.id = ? LIMIT 1""",
        (instance['id'],),
    ).fetchone()
    if not row or str(row['credential_type'] or '').casefold() != 'api_token':
        raise ValueError('LibreNMS API Token 凭据不可用')
    try:
        from netops.engine.core.crypto import decrypt_credential

        token = decrypt_credential(str(row['encrypted_password'] or '')) or ''
    except Exception as exc:  # noqa: BLE001 - 不泄露密文细节
        raise ValueError('LibreNMS API Token 无法解密，请检查主密钥') from exc
    if not token:
        raise ValueError('LibreNMS API Token 为空')
    return token


def _normalize_url(value):
    runtime = _runtime()
    try:
        return runtime.normalize_librenms_base_url(str(value or ''))
    except runtime.LibreNMSAPIError as exc:
        raise ValueError('LibreNMS 地址不合法或不在允许的主机白名单内') from exc


def _call(base_url, token, method):
    runtime = _runtime()

    async def run():
        async with runtime.LibreNMSRuntimeClient(base_url, token) as client:
            return await method(client)

    try:
        return async_to_sync(run)()
    except runtime.LibreNMSAPIError as exc:
        if getattr(exc, 'http_status', None) == 404:
            raise LookupError('LibreNMS 对象不存在') from exc
        raise LibreNMSUnavailable(f'LibreNMS 调用失败：{getattr(exc, "code", "api_error")}') from exc
    except Exception as exc:  # noqa: BLE001 - 统一转换为存储层可映射异常
        raise LibreNMSUnavailable('LibreNMS 实例不可达') from exc


def list_instances():
    with engine_connection() as conn:
        rows = conn.execute(
            f'{_instance_select()} ORDER BY i.display_name, i.id'
        ).fetchall()
    return {'items': [_safe_instance(row) for row in rows]}


def get_instance(instance_id):
    with engine_connection() as conn:
        return _safe_instance(_require_instance(conn, instance_id))


def create_instance(data):
    data = data if isinstance(data, dict) else {}
    display_name = _text(data.get('display_name'), 'display_name', INSTANCE_NAME_MAX, required=True)
    base_url = _normalize_url(data.get('base_url'))
    token_credential_id = _text(
        data.get('token_credential_id'), 'token_credential_id', INSTANCE_TOKEN_MAX, required=True
    )
    if _bool(data.get('enabled'), 'enabled'):
        raise ValueError('新建实例必须先通过健康检查后才能启用')
    instance_id = f'lnms-{uuid.uuid4().hex[:16]}'
    now = _now()
    with engine_connection() as conn:
        _require_api_token(conn, token_credential_id)
        try:
            conn.execute(
                """INSERT INTO librenms_instances
                   (id, display_name, base_url, token_credential_id, enabled,
                    health_state, created_at, updated_at)
                   VALUES (?, ?, ?, ?, FALSE, 'unknown', ?, ?)""",
                (instance_id, display_name, base_url, token_credential_id, now, now),
            )
            conn.commit()
        except Exception as exc:  # noqa: BLE001 - 名称冲突等统一为参数错误
            conn.rollback()
            raise ValueError('LibreNMS 实例保存失败') from exc
        return _safe_instance(_load_instance(conn, instance_id))


def update_instance(instance_id, data):
    data = data if isinstance(data, dict) else {}
    fields = {}
    if 'display_name' in data:
        fields['display_name'] = _text(
            data.get('display_name'), 'display_name', INSTANCE_NAME_MAX, required=True
        )
    if 'base_url' in data:
        fields['base_url'] = _normalize_url(data.get('base_url'))
    if 'token_credential_id' in data:
        fields['token_credential_id'] = _text(
            data.get('token_credential_id'), 'token_credential_id', INSTANCE_TOKEN_MAX, required=True
        )
    if 'enabled' in data:
        fields['enabled'] = _bool(data.get('enabled'), 'enabled')
    if not fields:
        raise ValueError('没有可更新的字段')
    connection_changed = any(
        key in fields for key in ('base_url', 'token_credential_id')
    )
    with engine_connection() as conn:
        current = _require_instance(conn, instance_id)
        if fields.get('token_credential_id'):
            _require_api_token(conn, fields['token_credential_id'])
        if fields.get('enabled') is True and str(current.get('health_state') or 'unknown') != 'healthy':
            raise ValueError('实例健康检查通过后才能启用')
        if connection_changed and fields.get('enabled') is True:
            raise ValueError('修改连接参数前请先停用实例')
        assignments = [f'{key} = ?' for key in fields]
        values = list(fields.values())
        if connection_changed:
            assignments.extend(
                ["health_state = 'unknown'", "health_error_code = ''", 'enabled = FALSE']
            )
        assignments.append('updated_at = ?')
        values.append(_now())
        values.append(instance_id)
        try:
            conn.execute(
                f"UPDATE librenms_instances SET {', '.join(assignments)} WHERE id = ?",
                tuple(values),
            )
            conn.commit()
        except Exception as exc:  # noqa: BLE001 - 统一为参数错误
            conn.rollback()
            raise ValueError('LibreNMS 实例更新失败') from exc
        return _safe_instance(_load_instance(conn, instance_id))


def check_instance_health(instance_id):
    with engine_connection() as conn:
        instance = _require_instance(conn, instance_id)
    state, code, version, commit = 'healthy', '', '', ''
    try:
        with engine_connection() as conn:
            token = _instance_token(conn, _require_instance(conn, instance_id))
        system = _call(
            instance['base_url'], token, lambda client: client.get_system_info()
        )
        version = str((system or {}).get('local_ver') or '')
        commit = str((system or {}).get('local_sha') or '')
    except LookupError:
        state, code = 'unavailable', 'not_found'
    except ValueError:
        state, code = 'error', 'credential_unavailable'
    except LibreNMSUnavailable:
        state, code = 'unavailable', 'unreachable'
    now = _now()
    with engine_connection() as conn:
        conn.execute(
            """UPDATE librenms_instances
                  SET health_state = ?, health_checked_at = ?, health_error_code = ?,
                      engine_version = ?, engine_commit = ?, updated_at = ?,
                      enabled = CASE WHEN ? = 'healthy' THEN enabled ELSE FALSE END
                WHERE id = ?""",
            (state, now, code, version, commit, now, state, instance_id),
        )
        conn.commit()
        return {
            'ok': state == 'healthy',
            'state': state,
            'message': '健康检查通过' if state == 'healthy' else 'LibreNMS 实例不可用',
            'instance': _safe_instance(_load_instance(conn, instance_id)),
        }


def list_native_devices(instance_id, params=None):
    params = params if isinstance(params, dict) else {}
    with engine_connection() as conn:
        instance = _require_instance(conn, instance_id)
        token = _instance_token(conn, instance)
    query = _text(params.get('query'), 'query', 256)
    device_type = _text(params.get('device_type'), 'device_type', 32) or 'all'
    devices = _call(
        instance['base_url'],
        token,
        lambda client: client.get_devices(query=query, device_type=device_type),
    )
    return {'items': devices if isinstance(devices, list) else []}


def _target_for_binding(conn, device_id):
    row = conn.execute(
        """SELECT d.id, d.asset_id, d.tenant_id, d.site_id, d.hostname,
                  pa.site_id AS asset_site_id, s.tenant_id AS site_tenant_id
             FROM devices d
             LEFT JOIN physical_assets pa ON pa.id = d.asset_id
             LEFT JOIN sites s ON s.id = COALESCE(NULLIF(pa.site_id, ''), NULLIF(d.site_id, ''))
            WHERE d.id = ? LIMIT 1""",
        (device_id,),
    ).fetchone()
    if not row or not str(row['asset_id'] or '').strip():
        raise LookupError('网络设备资产不存在')
    target = dict(row)
    target['tenant_id'] = str(
        target.get('tenant_id') or target.get('site_tenant_id') or 'tenant-default'
    ).strip() or 'tenant-default'
    return target


def list_bindings(params=None):
    params = params if isinstance(params, dict) else {}
    clauses = []
    values = []
    instance_id = _text(params.get('instance_id'), 'instance_id', INSTANCE_TOKEN_MAX)
    if instance_id:
        clauses.append('b.instance_id = ?')
        values.append(instance_id)
    desired_state = _text(params.get('desired_state'), 'desired_state', 32)
    if desired_state:
        if desired_state not in DESIRED_STATES:
            raise ValueError('desired_state 不合法')
        clauses.append('b.desired_state = ?')
        values.append(desired_state)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    with engine_connection() as conn:
        rows = conn.execute(
            f"""SELECT b.id, b.tenant_id, b.asset_id, b.device_id, b.instance_id,
                       b.librenms_device_id, b.librenms_hostname, b.collector_id,
                       b.poller_group, b.desired_state, b.sync_status, b.last_sync_at,
                       b.last_discovery_at, b.last_poll_at, b.last_error_code,
                       i.display_name AS instance_name, d.hostname
                  FROM librenms_device_bindings b
                  JOIN librenms_instances i ON i.id = b.instance_id
                  JOIN devices d ON d.id = b.device_id
                  {where}
                 ORDER BY b.updated_at DESC, b.id""",
            tuple(values),
        ).fetchall()
    return {'items': [dict(row) for row in rows]}


def upsert_binding(device_id, data):
    data = data if isinstance(data, dict) else {}
    instance_id = _text(data.get('instance_id'), 'instance_id', INSTANCE_TOKEN_MAX, required=True)
    native_device_id = _text(
        data.get('native_device_id'), 'native_device_id', INSTANCE_TOKEN_MAX, required=True
    )
    desired_state = _text(data.get('desired_state'), 'desired_state', 16) or 'enabled'
    desired_state = desired_state.casefold()
    if desired_state not in DESIRED_STATES:
        raise ValueError('desired_state 只能是 enabled 或 disabled')
    native_hostname = _text(data.get('native_hostname'), 'native_hostname', 255)
    collector_id = _text(data.get('collector_id'), 'collector_id', 128)
    poller_group = _text(data.get('poller_group'), 'poller_group', 128)

    with engine_connection() as conn:
        target = _target_for_binding(conn, device_id)
        instance = _require_instance(conn, instance_id)
        if not bool(instance.get('enabled')) or str(
            instance.get('health_state') or 'unknown'
        ) != 'healthy':
            raise ValueError('需要先启用并通过健康检查的 LibreNMS 实例')
        token = _instance_token(conn, instance)

    native_device = _call(
        instance['base_url'], token, lambda client: client.get_device(native_device_id)
    )
    if not native_device:
        raise LookupError('LibreNMS 设备不存在')
    returned_id = str((native_device or {}).get('device_id') or '').strip()
    if returned_id and returned_id != native_device_id:
        raise ValueError('LibreNMS 返回了不同的设备 ID')
    native_hostname = native_hostname or str((native_device or {}).get('hostname') or '')
    sync_status = 'pending' if desired_state == 'enabled' else 'disabled'
    binding_id = f'lnmb-{uuid.uuid4().hex[:16]}'
    now = _now()
    with engine_connection() as conn:
        try:
            conn.execute(
                """INSERT INTO librenms_device_bindings
                   (id, tenant_id, asset_id, device_id, instance_id, librenms_device_id,
                    librenms_hostname, collector_id, poller_group, desired_state, sync_status,
                    last_sync_at, last_error_code, last_error_text, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, '', '', ?, ?)
                   ON CONFLICT (device_id) DO UPDATE SET
                     tenant_id = excluded.tenant_id,
                     asset_id = excluded.asset_id,
                     instance_id = excluded.instance_id,
                     librenms_device_id = excluded.librenms_device_id,
                     librenms_hostname = excluded.librenms_hostname,
                     collector_id = excluded.collector_id,
                     poller_group = excluded.poller_group,
                     desired_state = excluded.desired_state,
                     sync_status = excluded.sync_status,
                     last_sync_at = NULL,
                     last_discovery_at = NULL,
                     last_poll_at = NULL,
                     last_error_code = '',
                     last_error_text = '',
                     updated_at = excluded.updated_at""",
                (
                    binding_id, target['tenant_id'], target['asset_id'], device_id,
                    instance_id, returned_id or native_device_id, native_hostname,
                    collector_id, poller_group, desired_state, sync_status, now, now,
                ),
            )
            row = conn.execute(
                """SELECT id, tenant_id, asset_id, device_id, instance_id,
                          librenms_device_id, librenms_hostname, collector_id,
                          poller_group, desired_state, sync_status, last_sync_at,
                          last_error_code, created_at, updated_at
                     FROM librenms_device_bindings WHERE device_id = ? LIMIT 1""",
                (device_id,),
            ).fetchone()
            conn.commit()
        except LookupError:
            conn.rollback()
            raise
        except Exception as exc:  # noqa: BLE001 - 统一为参数错误
            conn.rollback()
            raise ValueError('LibreNMS 设备绑定保存失败') from exc
    return dict(row)


def disable_binding(device_id):
    with engine_connection() as conn:
        _target_for_binding(conn, device_id)
        result = conn.execute(
            """UPDATE librenms_device_bindings
                  SET desired_state = 'disabled', sync_status = 'disabled', updated_at = ?
                WHERE device_id = ?""",
            (_now(), device_id),
        )
        if result.rowcount == 0:
            raise LookupError('LibreNMS 设备绑定不存在')
        conn.commit()
    return {'device_id': device_id, 'desired_state': 'disabled'}


# ──────────────────────────────────────────────
# 绑定批量操作、实例删除与无线控制器同步
# ──────────────────────────────────────────────

def _wireless_os_keys():
    global _WIRELESS_OS_KEYS
    if _WIRELESS_OS_KEYS is None:
        from netops.engine.services.librenms_wireless_rule_service import (
            WIRELESS_RULE_OS_KEYS,
        )

        _WIRELESS_OS_KEYS = frozenset(
            str(key).strip().casefold() for key in WIRELESS_RULE_OS_KEYS
        )
    return _WIRELESS_OS_KEYS


def _wireless_model_matches(device):
    haystack = ' '.join(
        str(device.get(field) or '')
        for field in ('hardware', 'display', 'hostname', 'sysObjectID')
    ).casefold()
    return any(token in haystack for token in _WIRELESS_MODEL_TOKENS)


def is_wireless_controller(device):
    """按引擎内置无线规则集判断 LibreNMS 设备是否为无线控制器。"""
    device = device if isinstance(device, dict) else {}
    os_key = str(device.get('os') or '').strip().casefold()
    if not os_key or os_key not in _wireless_os_keys():
        return False
    if os_key in _GENERIC_WIRELESS_OS:
        return _wireless_model_matches(device)
    return True


def _wireless_candidate(instance_id, device, now):
    native_id = str(device.get('device_id') or '').strip()
    if not native_id:
        return None
    return {
        'instance_id': instance_id,
        'native_device_id': native_id,
        'hostname': str(device.get('hostname') or device.get('display') or native_id)[:255],
        'os_key': str(device.get('os') or '').strip().casefold()[:64],
        'hardware': str(device.get('hardware') or '')[:255],
        'version': str(device.get('version') or '')[:128],
        'native_status': str(device.get('status') or '')[:32],
        'last_polled_at': str(device.get('last_polled') or '')[:64],
        'updated_at': now,
    }


def plan_wireless_merge(existing_rows, candidates, now, id_factory=None):
    """纯函数：返回要写入的控制器行与需要清理的原生设备 ID。

    以 `(instance_id, native_device_id)` 为幂等键；已有行沿用原 ID，
    因此同一批候选重复执行不会新增记录，第二次的 `removed` 也为空。
    """
    id_factory = id_factory or (lambda: f'lnmw-{uuid.uuid4().hex[:16]}')
    existing = {
        str(row.get('native_device_id') or ''): dict(row)
        for row in (existing_rows or [])
        if str(row.get('native_device_id') or '')
    }
    incoming = {
        str(candidate.get('native_device_id') or ''): dict(candidate)
        for candidate in (candidates or [])
        if str(candidate.get('native_device_id') or '')
    }
    upserts = []
    for native_id in sorted(incoming):
        candidate = incoming[native_id]
        current = existing.get(native_id) or {}
        upserts.append({
            **candidate,
            'id': current.get('id') or id_factory(),
            'created_at': current.get('created_at') or now,
        })
    removed = sorted(native_id for native_id in existing if native_id not in incoming)
    return upserts, removed


def _wireless_sync_error(exc):
    if isinstance(exc, LibreNMSUnavailable):
        return 'unreachable'
    if isinstance(exc, LookupError):
        return 'not_found'
    return 'credential_unavailable'


def _record_wireless_sync(instance_id, *, status, now, error_code='', error_text='', count=None):
    assignments = [
        'wireless_sync_status = ?',
        'wireless_sync_error_code = ?',
        'wireless_sync_error_text = ?',
        'updated_at = ?',
    ]
    values = [status, error_code[:64], error_text[:500], now]
    if count is not None:
        assignments.insert(3, 'wireless_controller_count = ?')
        values.insert(3, int(count))
    if status == 'synced':
        assignments.insert(3, 'wireless_last_synced_at = ?')
        values.insert(3, now)
    values.append(instance_id)
    with engine_connection() as conn:
        conn.execute(
            f"UPDATE librenms_instances SET {', '.join(assignments)} WHERE id = ?",
            tuple(values),
        )
        conn.commit()


def delete_instance(instance_id, *, force=False):
    """删除实例；仍有设备绑定时必须显式 force。"""
    force = _bool(force, 'force')
    with engine_connection() as conn:
        _require_instance(conn, instance_id)
        binding_count = int(conn.execute(
            'SELECT COUNT(*) AS total FROM librenms_device_bindings WHERE instance_id = ?',
            (instance_id,),
        ).fetchone()['total'] or 0)
        if binding_count and not force:
            raise ValueError(
                f'实例仍关联 {binding_count} 个设备绑定，需确认后强制删除'
            )
        deleted_bindings = 0
        if binding_count:
            deleted_bindings = int(conn.execute(
                'DELETE FROM librenms_device_bindings WHERE instance_id = ?',
                (instance_id,),
            ).rowcount or 0)
        conn.execute(
            'DELETE FROM librenms_wireless_controllers WHERE instance_id = ?',
            (instance_id,),
        )
        conn.execute('DELETE FROM librenms_instances WHERE id = ?', (instance_id,))
        conn.commit()
    return {
        'id': instance_id,
        'deleted': True,
        'bindings_deleted': deleted_bindings,
    }


def sync_wireless_controllers(instance_id):
    """从 LibreNMS 设备列表同步无线控制器；失败写状态，重新调用即重试。"""
    with engine_connection() as conn:
        instance = _require_instance(conn, instance_id)
        if not bool(instance.get('enabled')) or str(
            instance.get('health_state') or 'unknown'
        ) != 'healthy':
            raise ValueError('需要先启用并通过健康检查的 LibreNMS 实例')
        token = _instance_token(conn, instance)
    now = _now()
    _record_wireless_sync(instance_id, status='syncing', now=now)
    try:
        devices = _call(
            instance['base_url'],
            token,
            lambda client: client.get_devices(device_type='all'),
        )
    except Exception as exc:  # noqa: BLE001 - 失败状态落库后原样抛出
        _record_wireless_sync(
            instance_id,
            status='failed',
            now=now,
            error_code=_wireless_sync_error(exc),
            error_text=str(exc),
        )
        raise
    candidates = []
    for device in devices if isinstance(devices, list) else []:
        if not is_wireless_controller(device):
            continue
        candidate = _wireless_candidate(instance_id, device, now)
        if candidate:
            candidates.append(candidate)
    with engine_connection() as conn:
        existing = [
            dict(row) for row in conn.execute(
                """SELECT id, native_device_id, created_at
                     FROM librenms_wireless_controllers
                    WHERE instance_id = ?""",
                (instance_id,),
            ).fetchall()
        ]
        existing_ids = {
            str(row.get('native_device_id') or '') for row in existing
        }
        upserts, removed = plan_wireless_merge(existing, candidates, now)
        for item in upserts:
            conn.execute(
                """INSERT INTO librenms_wireless_controllers
                   (id, instance_id, native_device_id, hostname, os_key, hardware,
                    version, native_status, last_polled_at, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (instance_id, native_device_id) DO UPDATE SET
                     hostname = excluded.hostname,
                     os_key = excluded.os_key,
                     hardware = excluded.hardware,
                     version = excluded.version,
                     native_status = excluded.native_status,
                     last_polled_at = excluded.last_polled_at,
                     updated_at = excluded.updated_at""",
                (
                    item['id'], item['instance_id'], item['native_device_id'],
                    item['hostname'], item['os_key'], item['hardware'],
                    item['version'], item['native_status'], item['last_polled_at'],
                    item['created_at'], item['updated_at'],
                ),
            )
        if removed:
            placeholders = ','.join('?' for _ in removed)
            conn.execute(
                f"""DELETE FROM librenms_wireless_controllers
                     WHERE instance_id = ? AND native_device_id IN ({placeholders})""",
                (instance_id, *removed),
            )
        conn.commit()
    created = sum(
        1 for item in upserts if item['native_device_id'] not in existing_ids
    )
    _record_wireless_sync(
        instance_id,
        status='synced',
        now=now,
        count=len(upserts),
    )
    return {
        'instance_id': instance_id,
        'display_name': str(instance.get('display_name') or ''),
        'status': 'synced',
        'controllers': len(upserts),
        'created': created,
        'updated': len(upserts) - created,
        'removed': len(removed),
        'synced_at': now,
    }


def list_wireless_controllers(instance_id, params=None):
    params = params if isinstance(params, dict) else {}
    page = max(1, int(params.get('page') or 1))
    page_size = max(1, min(int(params.get('page_size') or 50), 200))
    keyword = _text(params.get('search') or params.get('q'), 'search', 128).casefold()
    clauses = ['w.instance_id = ?']
    values = [instance_id]
    if keyword:
        clauses.append(
            '(LOWER(w.hostname) LIKE ? OR LOWER(w.os_key) LIKE ? OR LOWER(w.hardware) LIKE ?)'
        )
        values.extend([f'%{keyword}%'] * 3)
    where = ' AND '.join(clauses)
    with engine_connection() as conn:
        instance = _require_instance(conn, instance_id)
        total = int(conn.execute(
            f'SELECT COUNT(*) AS total FROM librenms_wireless_controllers w WHERE {where}',
            tuple(values),
        ).fetchone()['total'] or 0)
        rows = conn.execute(
            f"""SELECT w.id, w.instance_id, w.native_device_id, w.hostname, w.os_key,
                       w.hardware, w.version, w.native_status, w.last_polled_at,
                       w.created_at, w.updated_at,
                       b.device_id AS bound_device_id, d.hostname AS bound_hostname
                  FROM librenms_wireless_controllers w
                  LEFT JOIN librenms_device_bindings b
                         ON b.instance_id = w.instance_id
                        AND b.librenms_device_id = w.native_device_id
                  LEFT JOIN devices d ON d.id = b.device_id
                 WHERE {where}
                 ORDER BY w.hostname, w.native_device_id
                 LIMIT ? OFFSET ?""",
            tuple([*values, page_size, (page - 1) * page_size]),
        ).fetchall()
    return {
        'items': [dict(row) for row in rows],
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
        'sync_status': str(instance.get('wireless_sync_status') or 'idle'),
        'sync_error_code': str(instance.get('wireless_sync_error_code') or ''),
        'last_synced_at': str(instance.get('wireless_last_synced_at') or ''),
        'controller_count': int(instance.get('wireless_controller_count') or 0),
    }


def _bulk_payload(data, key='items'):
    data = data if isinstance(data, dict) else {}
    items = data.get(key)
    if not isinstance(items, list) or not items:
        raise ValueError(f'{key} 必须是非空数组')
    if len(items) > MAX_BULK_BINDINGS:
        raise ValueError(f'单次最多处理 {MAX_BULK_BINDINGS} 条')
    return items


def bulk_upsert_bindings(data):
    """逐条绑定；单条失败不影响其他条目，返回可重试的失败清单。"""
    items = _bulk_payload(data)
    results = []
    succeeded = 0
    for raw in items:
        item = raw if isinstance(raw, dict) else {}
        device_id = str(item.get('device_id') or '').strip()
        if not device_id:
            results.append({'device_id': '', 'status': 'error', 'error': 'device_id 必填'})
            continue
        try:
            binding = upsert_binding(device_id, item)
        except Exception as exc:  # noqa: BLE001 - 批量逐条收集错误
            results.append({
                'device_id': device_id,
                'status': 'error',
                'error': str(exc) or exc.__class__.__name__,
            })
            continue
        succeeded += 1
        results.append({'device_id': device_id, 'status': 'ok', 'binding': binding})
    return {
        'total': len(items),
        'succeeded': succeeded,
        'failed': len(items) - succeeded,
        'items': results,
    }


def bulk_disable_bindings(data):
    items = _bulk_payload(data, key='device_ids')
    results = []
    succeeded = 0
    for raw in items:
        device_id = str(raw or '').strip()
        if not device_id:
            results.append({'device_id': '', 'status': 'error', 'error': 'device_id 必填'})
            continue
        try:
            payload = disable_binding(device_id)
        except Exception as exc:  # noqa: BLE001 - 批量逐条收集错误
            results.append({
                'device_id': device_id,
                'status': 'error',
                'error': str(exc) or exc.__class__.__name__,
            })
            continue
        succeeded += 1
        results.append({'device_id': device_id, 'status': 'ok', 'binding': payload})
    return {
        'total': len(items),
        'succeeded': succeeded,
        'failed': len(items) - succeeded,
        'items': results,
    }

# ──────────────────────────────────────────────
# 规则同步与告警归集
# ──────────────────────────────────────────────

RULE_STATUSES = {'active', 'identity_only', 'inactive'}
_ALERT_SEVERITY_MAP = {
    'critical': 'critical',
    'major': 'major',
    'warning': 'warning',
    'minor': 'warning',
    'info': 'info',
    'ok': 'info',
    'unknown': 'major',
    '': 'major',
}


def _alert_id(instance_id, native_alert_id):
    digest = hashlib.sha1(
        f'{instance_id}:{native_alert_id}'.encode('utf-8')
    ).hexdigest()[:24]
    return f'alert-lnms-{digest}'


def _alert_source(instance_id):
    return f'librenms:{instance_id}'


def _alert_severity(row):
    value = str(row.get('severity') or '').strip().casefold()
    if value.isdigit():
        value = {'0': 'ok', '1': 'warning', '2': 'critical'}.get(value, '')
    return _ALERT_SEVERITY_MAP.get(value, 'major')


def _alert_title(row):
    rule = row.get('rule')
    if isinstance(rule, dict):
        name = rule.get('name') or rule.get('display') or ''
    else:
        name = row.get('name') or rule or ''
    return str(name or 'LibreNMS alert')[:200]


def _alert_message(row):
    message = row.get('message') or row.get('alerted')
    if isinstance(message, dict):
        message = message.get('message') or message.get('msg') or ''
    return str(message or _alert_title(row))[:2000]


def _alert_timestamp(row):
    raw = str(row.get('timestamp') or row.get('open') or '').strip()
    if not raw or raw == '-':
        return _now()
    try:
        moment = datetime.fromisoformat(raw.replace('Z', '+00:00'))
    except ValueError:
        return _now()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _native_device_id(row):
    device = row.get('device')
    if isinstance(device, dict):
        value = device.get('device_id') or device.get('id')
        if value not in (None, ''):
            return str(value)
    value = row.get('device_id')
    return '' if value in (None, '') else str(value)


def list_rules(*, page=1, page_size=20, search='', status='', vendor=''):
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 200))
    status = str(status or '').strip()
    if status and status not in RULE_STATUSES:
        raise ValueError('规则状态无效')
    clauses = []
    params = []
    keyword = str(search or '').strip().lower()
    if keyword:
        clauses.append(
            "(LOWER(os_key) LIKE ? OR LOWER(platform) LIKE ? OR "
            "LOWER(display_name) LIKE ? OR LOWER(vendor) LIKE ?)"
        )
        params.extend([f'%{keyword}%'] * 4)
    if status:
        clauses.append('rule_status = ?')
        params.append(status)
    vendor_name = str(vendor or '').strip()
    if vendor_name:
        clauses.append('vendor = ?')
        params.append(vendor_name)
    where = ' AND '.join(clauses) if clauses else '1 = 1'
    with engine_connection() as conn:
        total = conn.execute(
            f'SELECT COUNT(*) AS total FROM snmp_librenms_rules WHERE {where}',
            tuple(params),
        ).fetchone()['total']
        rows = conn.execute(
            f"""SELECT id, os_key, vendor, platform, display_name, source_path,
                       source_commit, rule_status, generated_at, updated_at
                  FROM snmp_librenms_rules
                 WHERE {where}
                 ORDER BY vendor, platform, os_key
                 LIMIT ? OFFSET ?""",
            tuple([*params, page_size, (page - 1) * page_size]),
        ).fetchall()
    return {
        'items': [dict(row) for row in rows],
        'total': int(total or 0),
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (int(total or 0) + page_size - 1) // page_size),
    }


def rules_status():
    with engine_connection() as conn:
        row = conn.execute(
            """SELECT COUNT(*) AS total,
                      COUNT(*) FILTER (WHERE rule_status = 'active') AS active,
                      COUNT(*) FILTER (WHERE rule_status = 'identity_only') AS identity_only,
                      COUNT(*) FILTER (WHERE rule_status = 'inactive') AS inactive,
                      COUNT(DISTINCT vendor) AS vendors,
                      MAX(generated_at) AS generated_at
                 FROM snmp_librenms_rules"""
        ).fetchone()
        latest = conn.execute(
            """SELECT source_commit FROM snmp_librenms_rules
                ORDER BY generated_at DESC LIMIT 1"""
        ).fetchone()
    data = dict(row) if row else {}
    latest_data = dict(latest) if latest else {}
    return {
        'total': int(data.get('total') or 0),
        'active': int(data.get('active') or 0),
        'identity_only': int(data.get('identity_only') or 0),
        'inactive': int(data.get('inactive') or 0),
        'vendors': int(data.get('vendors') or 0),
        'generated_at': data.get('generated_at') or '',
        'source_commit': str(latest_data.get('source_commit') or ''),
    }


def sync_rules():
    from netops.engine.services.librenms_rule_service import (
        source_root,
        sync_rules_from_repository,
    )

    root = source_root()
    if not (root / 'resources' / 'definitions' / 'os_detection').is_dir():
        raise ValueError(
            '未找到 LibreNMS 规则源，请确认镜像包含 resources/definitions 或设置 LIBRENMS_REPO_PATH'
        )
    result = sync_rules_from_repository()
    imported = int(result.get('imported') or 0)
    if not imported:
        raise ValueError('LibreNMS 规则源未包含可导入的定义')
    return {
        'imported': imported,
        'candidates': int(result.get('candidates') or 0),
        'diagnostics': int(result.get('diagnostics') or 0),
        'source_commit': str(result.get('source_commit') or ''),
        'compatibility': result.get('compatibility') or {},
    }


def list_instance_alerts(instance_id, *, page=1, page_size=20, status=''):
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 200))
    source = _alert_source(instance_id)
    clauses = ['source = ?']
    params = [source]
    status = str(status or '').strip()
    if status == 'open':
        clauses.append("COALESCE(resolved_at, '') = ''")
    elif status == 'resolved':
        clauses.append("COALESCE(resolved_at, '') <> ''")
    elif status:
        raise ValueError('告警状态筛选无效')
    where = ' AND '.join(clauses)
    with engine_connection() as conn:
        total = conn.execute(
            f'SELECT COUNT(*) AS total FROM alert_events WHERE {where}', tuple(params)
        ).fetchone()['total']
        rows = conn.execute(
            f"""SELECT id, dedupe_key, source, severity, title, message, device_id,
                       created_at, resolved_at, workflow_status, updated_at
                  FROM alert_events
                 WHERE {where}
                 ORDER BY created_at DESC
                 LIMIT ? OFFSET ?""",
            tuple([*params, page_size, (page - 1) * page_size]),
        ).fetchall()
    return {
        'items': [dict(row) for row in rows],
        'total': int(total or 0),
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (int(total or 0) + page_size - 1) // page_size),
    }


def sync_alerts(instance_id, user=None):
    """把 LibreNMS 活动告警归集到告警中心，并在源端清除时标记恢复。"""
    with engine_connection() as conn:
        instance = _require_instance(conn, instance_id)
        if not instance.get('enabled'):
            raise ValueError('LibreNMS 实例未启用，不能同步告警')
        token = _instance_token(conn, instance)
        binding_rows = conn.execute(
            'SELECT device_id, librenms_device_id FROM librenms_device_bindings '
            'WHERE instance_id = ?',
            (instance_id,),
        ).fetchall()
        bindings = {
            str(dict(row).get('librenms_device_id') or ''): str(dict(row).get('device_id') or '')
            for row in binding_rows
        }
        base_url = str(instance.get('base_url') or '')
        display_name = str(instance.get('display_name') or instance_id)

    runtime = _runtime()

    async def fetch():
        async with runtime.LibreNMSRuntimeClient(base_url, token) as client:
            return await client.get_alerts(state=1)

    try:
        alerts = async_to_sync(fetch)()
    except runtime.LibreNMSAPIError as exc:
        raise LibreNMSUnavailable(
            f'LibreNMS 告警同步失败：{getattr(exc, "code", "api_error")}'
        ) from exc
    except Exception as exc:  # noqa: BLE001 - 统一转换为不可用
        raise LibreNMSUnavailable('LibreNMS 实例不可达') from exc

    now = _now()
    source = _alert_source(instance_id)
    seen_ids = []
    created = updated = 0
    with engine_connection() as conn:
        for row in alerts:
            native_id = row.get('id')
            if native_id in (None, ''):
                continue
            native_alert = str(native_id)
            seen_ids.append(_alert_id(instance_id, native_alert))
            device_id = bindings.get(_native_device_id(row)) or ''
            payload = (
                _alert_severity(row),
                _alert_title(row),
                _alert_message(row),
                device_id,
                now,
            )
            existing = conn.execute(
                'SELECT id, resolved_at FROM alert_events WHERE id = ?',
                (seen_ids[-1],),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """INSERT INTO alert_events
                       (id, dedupe_key, source, severity, title, message, device_id,
                        created_at, workflow_status, updated_at, resolved_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, NULL)""",
                    (
                        seen_ids[-1],
                        f'{source}:{native_alert}',
                        source,
                        *payload,
                        _alert_timestamp(row),
                    ),
                )
                created += 1
            else:
                was_resolved = bool(dict(existing).get('resolved_at'))
                conn.execute(
                    """UPDATE alert_events
                          SET severity = ?, title = ?, message = ?, device_id = ?,
                              updated_at = ?,
                              resolved_at = NULL,
                              workflow_status = CASE
                                  WHEN COALESCE(resolved_at, '') <> '' THEN 'open'
                                  ELSE workflow_status
                              END
                        WHERE id = ?""",
                    (*payload, seen_ids[-1]),
                )
                if was_resolved:
                    created += 1
                else:
                    updated += 1

        placeholders = ','.join('?' for _ in seen_ids)
        stale_clause = "COALESCE(resolved_at, '') = ''"
        params = [now, source]
        if seen_ids:
            stale_clause += f' AND id NOT IN ({placeholders})'
            params.extend(seen_ids)
        resolved = conn.execute(
            f"""UPDATE alert_events
                   SET resolved_at = ?, resolve_type = 'source_cleared', updated_at = ?
                 WHERE {stale_clause} AND source = ?""",
            (now, now, *params[1:]),
        ).rowcount
        conn.commit()

    return {
        'instance_id': instance_id,
        'display_name': display_name,
        'active': len(alerts),
        'created': created,
        'updated': updated,
        'resolved': int(resolved or 0),
        'synced_at': now,
    }
