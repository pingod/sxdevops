"""对象存储状态、Provider 管理与对象浏览/上传。

支持 S3 兼容后端与本地文件系统后端。存储 Provider 的读取与 S3 客户端由
vendored NEXORA 引擎负责；本地 Provider 以 ``endpoint_url`` 作为根目录，
对象列表由适配层遍历目录生成，凭据仍沿用引擎的 AES-GCM 加密。
"""
from __future__ import annotations

import io
import os
import posixpath
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from netops.core.db import engine_connection

PURPOSE = 'config_backup'
CONFIG_OBJECT_RE = re.compile(r'\.cfg(?:\.(?:gz|enc))?$', re.IGNORECASE)
PAGE_SIZE_MAX = 1000
PROVIDER_BACKEND = 's3'
PROVIDER_BACKENDS = ('s3', 'local')
LOCAL_PROVIDER_BUCKET = 'local'
PROVIDER_NAME_MAX = 128
PROVIDER_ENDPOINT_MAX = 2048
PROVIDER_BUCKET_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{1,253}[A-Za-z0-9]')
PROVIDER_CREDENTIAL_MAX = 4096
PROVIDER_NOTES_MAX = 2000
UPLOAD_MAX_BYTES = 100 * 1024 * 1024
BUILTIN_PROVIDER_ID = 'environment'
REFERENCED_OBJECT_TABLES = ('config_snapshots', 'pam_sessions')


class StorageUnavailable(RuntimeError):
    """存储 Provider 不可用或未配置。"""


def _storage():
    from netops.engine.services import storage_service

    return storage_service


def _config_storage():
    from netops.engine.services import config_snapshot_storage

    return config_snapshot_storage


def _count(conn, table, where):
    try:
        row = conn.execute(
            f'SELECT COUNT(*) AS count FROM {table} WHERE {where}'
        ).fetchone()
        return int(row['count'] or 0) if row else 0
    except Exception:  # noqa: BLE001 - 旧库缺列时按 0 处理
        return 0


def storage_counts(conn):
    ready = pending = error = legacy = spool = 0
    for table in ('config_snapshots', 'pam_sessions'):
        ready += _count(conn, table, "COALESCE(storage_status, 'LEGACY') = 'READY'")
        pending += _count(
            conn, table,
            "COALESCE(storage_status, 'LEGACY') IN ('PENDING', 'UPLOADING')",
        )
        error += _count(conn, table, "COALESCE(storage_status, 'LEGACY') = 'ERROR'")
        legacy += _count(conn, table, "COALESCE(storage_status, 'LEGACY') = 'LEGACY'")
    spool += _count(
        conn, 'config_snapshots', "COALESCE(storage_spool_path, '') <> ''"
    )
    spool += _count(
        conn, 'pam_sessions', "COALESCE(recording_spool_path, '') <> ''"
    )
    return {
        'ready': ready,
        'pending': pending,
        'error': error,
        'legacy': legacy,
        'spool': spool,
    }


def recent_errors(conn, limit=5):
    errors = []
    for table, kind in (('config_snapshots', 'config'), ('pam_sessions', 'pam')):
        try:
            rows = conn.execute(
                f"""SELECT id, storage_error, storage_updated_at
                    FROM {table}
                    WHERE COALESCE(storage_status, 'LEGACY') = 'ERROR'
                    ORDER BY storage_updated_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        except Exception:  # noqa: BLE001 - 旧库缺列时跳过
            continue
        for row in rows:
            errors.append({
                'kind': kind,
                'id': str(row['id'] or ''),
                'message': str(row['storage_error'] or '存储上传失败'),
                'updated_at': str(row['storage_updated_at'] or ''),
            })
    errors.sort(key=lambda item: item.get('updated_at', ''), reverse=True)
    return errors[:limit]


def get_storage_status():
    service_module = _storage()
    profile = None
    storage_service = None
    backend = 'unknown'
    endpoint = ''
    bucket = ''
    configuration_source = 'unavailable'
    effective_default_id = None
    health_ok = False
    health_message = '存储 Provider 未配置'
    try:
        binding, profile = service_module.resolve_storage_usage(PURPOSE)
        storage_service = _service(
            profile,
            bucket=binding.bucket_override,
            key_prefix=binding.key_prefix,
            purpose=PURPOSE,
        )
        backend = storage_service.name
        endpoint = profile.endpoint_url if backend in PROVIDER_BACKENDS else ''
        bucket = storage_service.bucket if backend in PROVIDER_BACKENDS else ''
        configuration_source = profile.source
        effective_default_id = profile.id or (
            'environment' if profile.source == 'environment' else None
        )
        health_ok, health_message = storage_service.health_check()
    except service_module.StorageError:
        health_message = '存储用途配置不可用'
    except Exception as exc:  # noqa: BLE001 - 状态接口不暴露内部细节
        health_message = f'存储检查失败：{type(exc).__name__}'

    with engine_connection() as conn:
        counts = storage_counts(conn)
        errors = recent_errors(conn)

    degraded = not health_ok or counts['pending'] > 0 or counts['error'] > 0
    return {
        'backend': backend,
        'provider': 'S3-compatible' if backend == 's3' else 'Local filesystem' if backend == 'local' else backend,
        'endpoint': endpoint,
        'bucket': bucket,
        'status': 'degraded' if degraded else 'ready',
        'health_ok': health_ok,
        'health_message': health_message,
        'counts': counts,
        'recent_errors': errors,
        'configuration_source': configuration_source,
        'effective_default_id': effective_default_id,
        'checked_at': datetime.now(timezone.utc).isoformat(),
        'purpose': PURPOSE,
    }


def _profile(provider_id):
    module = _storage()
    if provider_id:
        profile = module.get_storage_provider_config(provider_id)
    else:
        profile = module.effective_storage_provider()
    if str(profile.backend or '').strip().lower() not in PROVIDER_BACKENDS:
        raise ValueError('所选存储 Provider 后端不受支持')
    return profile


def _local_root(profile):
    if profile.source == 'database' and profile.endpoint_url:
        return profile.endpoint_url
    from netops.engine.core.config import settings as engine_settings

    return engine_settings.STORAGE_LOCAL_ROOT


def _service(profile, *, bucket=None, key_prefix='', purpose=None):
    """按 Provider 后端构建服务；本地 Provider 的根目录取自 endpoint_url。"""
    module = _storage()
    if str(profile.backend or '').strip().lower() == 'local':
        backend = module.LocalStorageBackend(
            _local_root(profile), bucket=bucket or profile.bucket or None,
        )
        return module.StorageService(
            backend,
            storage_config_id=profile.id,
            key_prefix=key_prefix,
            purpose=purpose,
        )
    return module._service_for_profile(
        profile, bucket=bucket, key_prefix=key_prefix, purpose=purpose,
    )


# ── 存储 Provider 管理 ──

def _now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _mask_access_key(value):
    value = str(value or '')
    if not value:
        return ''
    if len(value) <= 8:
        return '••••••••'
    return f'{value[:4]}••••{value[-4:]}'


def _provider_item(profile):
    return {
        'id': profile.id or (
            BUILTIN_PROVIDER_ID if profile.source == 'environment' else None
        ),
        'name': profile.name,
        'backend': profile.backend,
        'backend_family': 'local' if str(profile.backend).lower() == 'local' else 's3',
        'endpoint_url': profile.endpoint_url,
        'bucket': profile.bucket,
        'region': profile.region,
        'force_path_style': bool(profile.force_path_style),
        'verify_tls': bool(profile.verify_tls),
        'is_default': bool(profile.is_default),
        'notes': profile.notes,
        'source': profile.source,
        'access_key_id_masked': _mask_access_key(profile.access_key_id),
        'has_access_key': bool(profile.access_key_id),
        'has_secret_key': bool(profile.secret_access_key),
        'created_at': profile.created_at,
        'updated_at': profile.updated_at,
    }


def _credential_encryptor():
    try:
        from netops.engine.core.crypto import encrypt_credential
    except Exception as exc:  # noqa: BLE001 - 引擎导入失败按配置错误处理
        raise ValueError('网络凭据加密组件不可用') from exc
    try:
        encrypt_credential('probe')
    except RuntimeError as exc:
        raise ValueError(
            '未配置 NETOPS_CREDENTIAL_ENCRYPTION_KEY，无法保存存储 Provider'
        ) from exc
    return encrypt_credential


def _provider_text(data, field, limit, *, required=False):
    value = data.get(field)
    if value is None:
        if required:
            raise ValueError(f'{field} 必填')
        return ''
    if not isinstance(value, str):
        raise ValueError(f'{field} 必须是字符串')
    value = value.strip()
    if required and not value:
        raise ValueError(f'{field} 必填')
    if len(value) > limit:
        raise ValueError(f'{field} 长度不能超过 {limit}')
    return value


def _provider_bool(data, field, default):
    if field not in data or data.get(field) is None:
        return default
    value = data.get(field)
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in {'1', 'true', 'yes', 'on'}:
        return True
    if isinstance(value, str) and value.strip().lower() in {'0', 'false', 'no', 'off'}:
        return False
    raise ValueError(f'{field} 必须是布尔值')


def _validate_local_root(value):
    text = str(value or '').strip()
    if not text or '\x00' in text:
        raise ValueError('本地存储根目录必填')
    if len(text) > PROVIDER_ENDPOINT_MAX:
        raise ValueError(f'本地存储根目录不能超过 {PROVIDER_ENDPOINT_MAX}')
    if not os.path.isabs(text):
        raise ValueError('本地存储根目录必须是绝对路径')
    normalized = os.path.normpath(text)
    if normalized in {'/', '\\'}:
        raise ValueError('本地存储根目录不能是文件系统根')
    return normalized


def _validate_endpoint(value):
    parsed = urlparse(value)
    if (
        parsed.scheme not in {'http', 'https'}
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or any(char.isspace() for char in value)
    ):
        raise ValueError('endpoint_url 必须是 http(s) 地址且不能包含凭据')


def _validate_provider(payload):
    name = str(payload.get('name') or '').strip()
    if not name:
        raise ValueError('name 必填')
    if len(name) > PROVIDER_NAME_MAX:
        raise ValueError(f'name 长度不能超过 {PROVIDER_NAME_MAX}')
    backend = str(payload.get('backend') or PROVIDER_BACKEND).strip().lower()
    if backend not in PROVIDER_BACKENDS:
        raise ValueError('存储 Provider 后端仅支持 s3 或 local')
    endpoint = str(payload.get('endpoint_url') or '').strip()
    if not endpoint:
        raise ValueError('本地存储根目录必填' if backend == 'local' else 'endpoint_url 必填')
    if len(endpoint) > PROVIDER_ENDPOINT_MAX:
        raise ValueError(f'endpoint_url 长度不能超过 {PROVIDER_ENDPOINT_MAX}')
    if backend == 'local':
        endpoint = _validate_local_root(endpoint)
        bucket = str(payload.get('bucket') or '').strip() or LOCAL_PROVIDER_BUCKET
        if not PROVIDER_BUCKET_RE.fullmatch(bucket):
            raise ValueError('bucket 名称不合法')
        region = 'local'
    else:
        _validate_endpoint(endpoint)
        bucket = str(payload.get('bucket') or '').strip()
        if not bucket or not PROVIDER_BUCKET_RE.fullmatch(bucket):
            raise ValueError('bucket 名称不合法')
        region = str(payload.get('region') or 'us-east-1').strip() or 'us-east-1'
        if len(region) > 128:
            raise ValueError('region 长度不能超过 128')
    notes = str(payload.get('notes') or '').strip()
    if len(notes) > PROVIDER_NOTES_MAX:
        raise ValueError(f'notes 长度不能超过 {PROVIDER_NOTES_MAX}')
    return {
        'name': name,
        'backend': backend,
        'endpoint_url': endpoint,
        'bucket': bucket,
        'region': region,
        'notes': notes,
        'force_path_style': _provider_bool(payload, 'force_path_style', True),
        'verify_tls': _provider_bool(payload, 'verify_tls', True),
        'is_default': _provider_bool(payload, 'is_default', False),
    }


def _provider_row(conn, provider_id):
    return conn.execute(
        'SELECT * FROM storage_provider_configs WHERE id = ?', (provider_id,)
    ).fetchone()


def _ensure_unique_name(conn, name, provider_id=None):
    row = conn.execute(
        'SELECT id FROM storage_provider_configs WHERE name = ?', (name,)
    ).fetchone()
    if row and str(row['id']) != str(provider_id or ''):
        raise ValueError('存储 Provider 名称已存在')


def _set_default(conn, provider_id):
    conn.execute(
        'UPDATE storage_provider_configs SET is_default = ?, updated_at = ?',
        (False, _now_iso()),
    )
    if provider_id:
        conn.execute(
            'UPDATE storage_provider_configs SET is_default = ?, updated_at = ? WHERE id = ?',
            (True, _now_iso(), provider_id),
        )


def list_providers():
    module = _storage()
    try:
        profiles = module.list_storage_provider_configs()
        effective = module.effective_storage_provider()
    except module.StorageError as exc:
        raise StorageUnavailable('存储 Provider 配置不可用') from exc
    return {
        'items': [_provider_item(profile) for profile in profiles],
        'effective_default_id': effective.id or (
            BUILTIN_PROVIDER_ID if effective.source == 'environment' else None
        ),
        'default_source': effective.source,
    }


def get_provider(provider_id):
    provider_id = str(provider_id or '').strip()
    if provider_id == BUILTIN_PROVIDER_ID:
        module = _storage()
        try:
            profile = module.effective_storage_provider()
        except module.StorageError as exc:
            raise StorageUnavailable('存储 Provider 配置不可用') from exc
        return _provider_item(profile)
    module = _storage()
    try:
        profile = module.get_storage_provider_config(provider_id)
    except module.StorageError as exc:
        if 'not found' in str(exc).lower():
            raise LookupError('存储 Provider 不存在') from exc
        raise StorageUnavailable('存储 Provider 配置不可用') from exc
    return _provider_item(profile)


def create_provider(data):
    data = data if isinstance(data, dict) else {}
    values = _validate_provider(data)
    access_key = _provider_text(data, 'access_key_id', 512)
    secret_key = _provider_text(data, 'secret_access_key', PROVIDER_CREDENTIAL_MAX)
    encrypted_access = encrypted_secret = ''
    if values['backend'] == 's3':
        if not access_key or not secret_key:
            raise ValueError('S3 Access Key 与 Secret Key 均为必填')
        encrypt = _credential_encryptor()
        encrypted_access = encrypt(access_key)
        encrypted_secret = encrypt(secret_key)
    provider_id = str(uuid.uuid4())
    now = _now_iso()
    with engine_connection() as conn:
        _ensure_unique_name(conn, values['name'])
        if values['is_default']:
            _set_default(conn, None)
        try:
            conn.execute(
                '''INSERT INTO storage_provider_configs
                   (id, name, backend, endpoint_url, bucket, region,
                    access_key_id_encrypted, secret_access_key_encrypted,
                    force_path_style, verify_tls, is_default, notes, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (
                    provider_id, values['name'], values['backend'],
                    values['endpoint_url'], values['bucket'], values['region'],
                    encrypted_access, encrypted_secret,
                    values['force_path_style'], values['verify_tls'],
                    values['is_default'], values['notes'], now, now,
                ),
            )
            conn.commit()
        except Exception as exc:  # noqa: BLE001 - 交由上层做错误映射
            conn.rollback()
            raise ValueError('存储 Provider 保存失败') from exc
    return _provider_item(_storage().get_storage_provider_config(provider_id))


def update_provider(provider_id, data):
    provider_id = str(provider_id or '').strip()
    if provider_id == BUILTIN_PROVIDER_ID:
        raise ValueError('内置环境 Provider 不能修改')
    data = data if isinstance(data, dict) else {}
    module = _storage()
    try:
        current = module.get_storage_provider_config(provider_id)
    except module.StorageError as exc:
        raise LookupError('存储 Provider 不存在') from exc
    merged = {
        'name': data.get('name', current.name),
        'backend': data.get('backend', current.backend),
        'endpoint_url': data.get('endpoint_url', current.endpoint_url),
        'bucket': data.get('bucket', current.bucket),
        'region': data.get('region', current.region),
        'notes': data.get('notes', current.notes),
        'force_path_style': data.get('force_path_style', current.force_path_style),
        'verify_tls': data.get('verify_tls', current.verify_tls),
        'is_default': data.get('is_default', current.is_default),
    }
    values = _validate_provider(merged)
    access_key = _provider_text(data, 'access_key_id', 512) or current.access_key_id
    secret_key = (
        _provider_text(data, 'secret_access_key', PROVIDER_CREDENTIAL_MAX)
        or current.secret_access_key
    )
    if values['backend'] == 's3' and (not access_key or not secret_key):
        raise ValueError('S3 Access Key 与 Secret Key 均为必填')
    if values['backend'] == 'local':
        access_key = secret_key = ''
    connection_changed = any((
        values['backend'] != current.backend,
        values['endpoint_url'] != current.endpoint_url,
        values['bucket'] != current.bucket,
        values['region'] != current.region,
        bool(values['force_path_style']) != bool(current.force_path_style),
        bool(values['verify_tls']) != bool(current.verify_tls),
        access_key != current.access_key_id,
        secret_key != current.secret_access_key,
    ))
    encrypt = _credential_encryptor() if values['backend'] == 's3' else (lambda value: '')
    with engine_connection() as conn:
        if not _provider_row(conn, provider_id):
            raise LookupError('存储 Provider 不存在')
        _ensure_unique_name(conn, values['name'], provider_id)
        if connection_changed:
            for table in REFERENCED_OBJECT_TABLES:
                try:
                    row = conn.execute(
                        f'SELECT 1 FROM {table} WHERE storage_config_id = ? LIMIT 1',
                        (provider_id,),
                    ).fetchone()
                except Exception:  # noqa: BLE001 - 旧库缺列时视为未引用
                    row = None
                if row:
                    raise ValueError(
                        '已有对象绑定该 Provider，请先新建 Provider 再切换连接参数'
                    )
        if values['is_default']:
            _set_default(conn, None)
        try:
            conn.execute(
                '''UPDATE storage_provider_configs
                   SET name=?, backend=?, endpoint_url=?, bucket=?, region=?,
                       access_key_id_encrypted=?, secret_access_key_encrypted=?,
                       force_path_style=?, verify_tls=?, is_default=?, notes=?, updated_at=?
                   WHERE id=?''',
                (
                    values['name'], values['backend'], values['endpoint_url'], values['bucket'],
                    values['region'], encrypt(access_key), encrypt(secret_key),
                    values['force_path_style'], values['verify_tls'],
                    values['is_default'], values['notes'], _now_iso(), provider_id,
                ),
            )
            conn.commit()
        except Exception as exc:  # noqa: BLE001 - 交由上层做错误映射
            conn.rollback()
            raise ValueError('存储 Provider 更新失败') from exc
    return _provider_item(_storage().get_storage_provider_config(provider_id))


def delete_provider(provider_id):
    provider_id = str(provider_id or '').strip()
    if provider_id == BUILTIN_PROVIDER_ID:
        raise ValueError('内置环境 Provider 不能删除')
    with engine_connection() as conn:
        row = _provider_row(conn, provider_id)
        if not row:
            raise LookupError('存储 Provider 不存在')
        for table in REFERENCED_OBJECT_TABLES:
            try:
                referenced = conn.execute(
                    f'SELECT 1 FROM {table} WHERE storage_config_id = ? LIMIT 1',
                    (provider_id,),
                ).fetchone()
            except Exception:  # noqa: BLE001 - 旧库缺列时视为未引用
                referenced = None
            if referenced:
                raise ValueError('存储 Provider 已被对象引用，不能删除')
        binding = conn.execute(
            """SELECT 1 FROM storage_usage_bindings
               WHERE provider_mode = 'profile' AND provider_id = ? LIMIT 1""",
            (provider_id,),
        ).fetchone()
        if binding:
            raise ValueError('存储 Provider 已被用途绑定引用，不能删除')
        try:
            conn.execute(
                'DELETE FROM storage_provider_configs WHERE id = ?', (provider_id,)
            )
            conn.commit()
        except Exception as exc:  # noqa: BLE001 - 交由上层做错误映射
            conn.rollback()
            raise ValueError('存储 Provider 删除失败') from exc
    return {'ok': True, 'id': provider_id, 'was_default': bool(row['is_default'])}


def test_provider(data):
    data = data if isinstance(data, dict) else {}
    values = _validate_provider(data)
    access_key = _provider_text(data, 'access_key_id', 512)
    secret_key = _provider_text(data, 'secret_access_key', PROVIDER_CREDENTIAL_MAX)
    if values['backend'] == 's3' and (not access_key or not secret_key):
        raise ValueError('S3 Access Key 与 Secret Key 均为必填')
    if values['backend'] == 'local':
        access_key = secret_key = ''
    module = _storage()
    profile = module.StorageProviderConfig(
        id=None,
        name='unsaved',
        backend=values['backend'],
        endpoint_url=values['endpoint_url'],
        bucket=values['bucket'],
        region=values['region'],
        access_key_id=access_key,
        secret_access_key=secret_key,
        force_path_style=values['force_path_style'],
        verify_tls=values['verify_tls'],
    )
    return _provider_health(module, profile)


def test_saved_provider(provider_id):
    module = _storage()
    try:
        profile = module.get_storage_provider_config(str(provider_id or '').strip())
    except module.StorageError as exc:
        raise LookupError('存储 Provider 不存在') from exc
    return _provider_health(module, profile)


def _provider_health(module, profile):
    try:
        ok, message = _service(profile).health_check()
    except Exception as exc:  # noqa: BLE001 - 只返回安全摘要
        return {'ok': False, 'success': False, 'message': f'存储检查失败：{type(exc).__name__}'}
    return {'ok': bool(ok), 'success': bool(ok), 'message': str(message or '')}


# ── 用途路由绑定 ──

USAGE_LABELS = {
    'config_backup': '配置备份',
    'pam_recording': 'PAM 录像',
}


def _usage_item(module, purpose):
    binding, profile = module.resolve_storage_usage(purpose)
    return {
        'purpose': binding.purpose,
        'label': USAGE_LABELS.get(binding.purpose, binding.purpose),
        'provider_mode': binding.provider_mode,
        'provider_id': binding.provider_id,
        'bucket_override': binding.bucket_override,
        'key_prefix': binding.key_prefix,
        'effective_provider_id': profile.id or (
            BUILTIN_PROVIDER_ID if profile.source == 'environment' else None
        ),
        'effective_provider_name': profile.name,
        'effective_source': profile.source,
        'effective_bucket': binding.bucket_override or profile.bucket,
        'effective_endpoint_url': profile.endpoint_url,
    }


def list_usages():
    module = _storage()
    try:
        bindings = module.list_storage_usage_bindings()
        return {'items': [_usage_item(module, binding.purpose) for binding in bindings]}
    except module.StorageError as exc:
        raise StorageUnavailable('存储用途配置不可用') from exc


def _usage_values(module, purpose, data):
    purpose = str(purpose or '').strip()
    if purpose not in module.USAGE_PURPOSES:
        raise LookupError('不支持的存储用途')
    data = data if isinstance(data, dict) else {}
    mode = str(data.get('provider_mode') or 'default').strip().lower()
    if mode not in {'default', 'environment', 'profile'}:
        raise ValueError('provider_mode 只能是 default/environment/profile')
    provider_id = str(data.get('provider_id') or '').strip() or None
    if mode == 'profile':
        if not provider_id or provider_id == BUILTIN_PROVIDER_ID:
            raise ValueError('profile 模式必须选择数据库 Provider')
        try:
            module.get_storage_provider_config(provider_id)
        except module.StorageError as exc:
            raise ValueError('存储 Provider 不存在或不可用') from exc
    else:
        provider_id = None
    bucket = str(data.get('bucket_override') or '').strip() or None
    if bucket and not PROVIDER_BUCKET_RE.fullmatch(bucket):
        raise ValueError('bucket_override 名称不合法')
    try:
        key_prefix = module.normalize_relative_prefix(data.get('key_prefix'))
    except ValueError as exc:
        raise ValueError('key_prefix 必须是安全的相对前缀') from exc
    return purpose, {
        'provider_mode': mode,
        'provider_id': provider_id,
        'bucket_override': bucket,
        'key_prefix': key_prefix,
    }


def _usage_profile(module, mode, provider_id):
    if mode == 'profile':
        return module.get_storage_provider_config(provider_id)
    if mode == 'environment':
        return module.get_storage_provider_config(BUILTIN_PROVIDER_ID)
    return module.effective_storage_provider()


def save_usage(purpose, data):
    module = _storage()
    purpose, values = _usage_values(module, purpose, data)
    with engine_connection() as conn:
        result = conn.execute(
            """UPDATE storage_usage_bindings
                  SET provider_mode = ?, provider_id = ?, bucket_override = ?,
                      key_prefix = ?, updated_at = ?
                WHERE purpose = ?""",
            (
                values['provider_mode'], values['provider_id'],
                values['bucket_override'], values['key_prefix'], _now_iso(), purpose,
            ),
        )
        if result.rowcount == 0:
            conn.rollback()
            raise LookupError('存储用途不存在')
        try:
            conn.commit()
        except Exception as exc:  # noqa: BLE001 - 外键或约束失败
            conn.rollback()
            raise ValueError('存储用途配置保存失败') from exc
    try:
        return _usage_item(module, purpose)
    except module.StorageError as exc:
        raise StorageUnavailable('存储用途配置不可用') from exc


def _flag(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _bulk_entries(module, data):
    data = data if isinstance(data, dict) else {}
    common = {
        'provider_mode': data.get('provider_mode'),
        'provider_id': data.get('provider_id'),
        'bucket_override': data.get('bucket_override'),
        'key_prefix': data.get('key_prefix'),
    }
    raw_items = data.get('items')
    entries = []
    if raw_items is not None:
        if not isinstance(raw_items, list) or not raw_items:
            raise ValueError('items 必须是非空数组')
        for entry in raw_items:
            if not isinstance(entry, dict):
                raise ValueError('items 的每一项必须是对象')
            purpose = entry.get('purpose')
            entries.append(_usage_values(module, purpose, {**common, **entry}))
    else:
        purposes = data.get('purposes')
        if not isinstance(purposes, list) or not purposes:
            raise ValueError('purposes 必须是非空数组')
        for purpose in purposes:
            entries.append(_usage_values(module, purpose, common))
    if len(entries) > 10:
        raise ValueError('单次最多切换 10 个用途')
    seen = set()
    for purpose, _values in entries:
        if purpose in seen:
            raise ValueError(f'用途重复：{purpose}')
        seen.add(purpose)
    return entries


def bulk_save_usages(data, user=None):
    """批量切换用途路由；可选在切换后按用途创建对象迁移任务。"""
    from . import migrations

    module = _storage()
    data = data if isinstance(data, dict) else {}
    entries = _bulk_entries(module, data)
    with_migration = _flag(data.get('migrate'))
    overwrite = _flag(data.get('overwrite'))
    verify = _flag(data.get('verify'), True)

    previous = {}
    if with_migration:
        for purpose, _values in entries:
            try:
                binding, profile = module.resolve_storage_usage(purpose)
                old_id = profile.id or (
                    BUILTIN_PROVIDER_ID if profile.source == 'environment' else ''
                )
                previous[purpose] = {
                    'provider_id': old_id,
                    'bucket': binding.bucket_override or profile.bucket,
                    'key_prefix': binding.key_prefix,
                }
            except Exception:  # noqa: BLE001 - 旧路由不可解析时不阻断切换
                previous[purpose] = None

    with engine_connection() as conn:
        try:
            for purpose, values in entries:
                result = conn.execute(
                    """UPDATE storage_usage_bindings
                          SET provider_mode = ?, provider_id = ?, bucket_override = ?,
                              key_prefix = ?, updated_at = ?
                        WHERE purpose = ?""",
                    (
                        values['provider_mode'], values['provider_id'],
                        values['bucket_override'], values['key_prefix'],
                        _now_iso(), purpose,
                    ),
                )
                if result.rowcount == 0:
                    raise LookupError(f'存储用途不存在：{purpose}')
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    items = []
    created = 0
    for purpose, values in entries:
        item = {
            'purpose': purpose,
            'usage': _usage_item(module, purpose),
            'migration': None,
            'error': '',
        }
        if with_migration:
            try:
                new_profile = _usage_profile(
                    module, values['provider_mode'], values['provider_id'],
                )
                old = previous.get(purpose)
                new_id = new_profile.id or (
                    BUILTIN_PROVIDER_ID if new_profile.source == 'environment' else ''
                )
                if not old:
                    item['skipped_reason'] = '旧路由不可解析，未创建迁移任务'
                elif not old['provider_id'] or not new_id or old['provider_id'] == new_id:
                    item['skipped_reason'] = '新旧 Provider 相同，无需迁移'
                else:
                    item['migration'] = migrations.create_migration(user, {
                        'name': f"用途迁移 · {USAGE_LABELS.get(purpose, purpose)}",
                        'source_provider_id': old['provider_id'],
                        'target_provider_id': new_id,
                        'source_bucket': old['bucket'],
                        'target_bucket': values['bucket_override'] or new_profile.bucket,
                        'prefix': old['key_prefix'],
                        'target_prefix': values['key_prefix'],
                        'overwrite': overwrite,
                        'verify': verify,
                    })
                    created += 1
            except Exception as exc:  # noqa: BLE001 - 切换成功但迁移任务创建失败
                item['error'] = str(exc) or '创建迁移任务失败'
        items.append(item)
    return {
        'items': items,
        'updated': len(entries),
        'migrations_created': created,
    }


def test_usage(purpose, data):
    module = _storage()
    purpose, values = _usage_values(module, purpose, data)
    try:
        profile = _usage_profile(module, values['provider_mode'], values['provider_id'])
        service = _service(
            profile,
            bucket=values['bucket_override'],
            key_prefix=values['key_prefix'],
            purpose=purpose,
        )
        ok, message = service.health_check()
    except Exception as exc:  # noqa: BLE001 - 只返回安全摘要
        return {
            'ok': False,
            'success': False,
            'message': f'存储用途检查失败：{type(exc).__name__}',
        }
    return {
        'ok': bool(ok),
        'success': bool(ok),
        'message': str(message or '') if ok else '存储用途健康检查未通过',
    }


# ── 对象上传与删除 ──

def _object_key(provider_id, upload, object_key=''):
    module = _storage()
    raw = str(object_key or '').strip()
    if not raw:
        raw = str(getattr(upload, 'name', '') or '')
        raw = posixpath.basename(raw.replace('\\', '/')).strip()
    if not raw:
        raise ValueError('无法从文件得到对象键')
    try:
        return module.normalize_object_key(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError('对象键不合法') from exc


def upload_object(provider_id, upload, content_type='', object_key=''):
    if upload is None:
        raise ValueError('请选择要上传的文件')
    size = int(getattr(upload, 'size', 0) or 0)
    if size <= 0:
        raise ValueError('文件为空')
    if size > UPLOAD_MAX_BYTES:
        raise ValueError('文件不能超过 100 MB')
    key = _object_key(provider_id, upload, object_key)
    profile = _profile(provider_id)
    service = _service(profile)
    existed = False
    try:
        existed = bool(service.exists(key))
    except Exception:  # noqa: BLE001 - 存在性检查失败不阻止上传
        existed = False
    stored = _storage_call(
        service.put_stream,
        key,
        upload,
        content_type=str(content_type or getattr(upload, 'content_type', '') or '')[:255] or None,
    )
    bucket = str(service.bucket or profile.bucket or '')
    backend = str(profile.backend or '').strip().lower()
    return {
        'provider_id': profile.id or BUILTIN_PROVIDER_ID,
        'backend': backend,
        'object_key': stored.object_key,
        'uri': _object_uri(backend, bucket, stored.object_key),
        's3_uri': f's3://{bucket}/{stored.object_key}' if backend == 's3' else '',
        'size': stored.size,
        'content_type': stored.content_type or '',
        'etag': stored.etag or '',
        'sha256': stored.sha256 or '',
        'overwritten': existed,
    }


def upload_bytes(object_key, content, content_type='', provider_id=None):
    """按对象键写入字节内容（供报表订阅等内部任务使用）。"""
    module = _storage()
    try:
        key = module.normalize_object_key(str(object_key or ''))
    except (TypeError, ValueError) as exc:
        raise ValueError('object_key 不合法') from exc
    if not key:
        raise ValueError('object_key 必填')
    data = bytes(content or b'')
    if not data:
        raise ValueError('内容为空')
    profile = _profile(provider_id)
    service = _service(profile)
    stored = _storage_call(
        service.put_stream, key, io.BytesIO(data), content_type=str(content_type or '')[:255] or None,
    )
    bucket = str(service.bucket or profile.bucket or '')
    backend = str(profile.backend or '').strip().lower()
    return {
        'provider_id': profile.id or BUILTIN_PROVIDER_ID,
        'backend': backend,
        'object_key': stored.object_key,
        'uri': _object_uri(backend, bucket, stored.object_key),
        's3_uri': f's3://{bucket}/{stored.object_key}' if backend == 's3' else '',
        'size': stored.size,
        'sha256': stored.sha256 or '',
        'etag': stored.etag or '',
    }


def _object_uri(backend, bucket, key):
    scheme = 'local' if str(backend or '').lower() == 'local' else 's3'
    return f'{scheme}://{bucket}/{key}'


def delete_object(provider_id, object_key=''):
    module = _storage()
    try:
        key = module.normalize_object_key(str(object_key or ''))
    except (TypeError, ValueError) as exc:
        raise ValueError('object_key 不合法') from exc
    if not key:
        raise ValueError('object_key 必填')
    profile = _profile(provider_id)
    service = _service(profile)
    try:
        if not service.exists(key):
            raise LookupError('对象不存在')
    except LookupError:
        raise
    except Exception:  # noqa: BLE001 - 存在性检查失败时仍尝试删除
        pass
    _storage_call(service.delete, key)
    return {'ok': True, 'object_key': key}


def _storage_call(function, *args, **kwargs):
    module = _storage()
    try:
        return function(*args, **kwargs)
    except module.StorageNotFound as exc:
        raise LookupError('配置文件对象不存在') from exc
    except module.StorageError as exc:
        raise StorageUnavailable('对象存储不可用，请检查存储配置与凭据。') from exc


def _local_listing(profile, prefix, delimiter, continuation_token, page_size):
    root = Path(_local_root(profile)).expanduser().resolve()
    prefix = str(prefix or '').lstrip('/')
    keys = []
    if root.is_dir():
        for dirpath, _dirnames, filenames in os.walk(root):
            relative = os.path.relpath(dirpath, root)
            relative = '' if relative == '.' else relative.replace(os.sep, '/')
            for name in filenames:
                key = f'{relative}/{name}' if relative else name
                if key.startswith(prefix):
                    keys.append(key)
    keys.sort()
    folders = []
    if delimiter == '/':
        direct = []
        for key in keys:
            rest = key[len(prefix):]
            if '/' in rest:
                folders.append(prefix + rest.split('/', 1)[0] + '/')
            else:
                direct.append(key)
        folders = sorted(set(folders))
    else:
        direct = keys
    token = str(continuation_token or '').strip()
    try:
        offset = int(token) if token else 0
    except (TypeError, ValueError):
        raise ValueError('continuation_token 不合法') from None
    if offset < 0:
        raise ValueError('continuation_token 不合法')
    page_keys = direct[offset:offset + page_size]
    items = []
    for key in page_keys:
        path = root / Path(*key.split('/'))
        try:
            stat = path.stat()
            size = int(stat.st_size)
            modified = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
        except OSError:
            size = 0
            modified = None
        items.append({
            'object_key': key,
            'size': size,
            'last_modified': modified,
        })
    next_token = str(offset + page_size) if offset + page_size < len(direct) else None
    return items, folders, next_token, bool(next_token)


def list_objects(provider_id=None, prefix='', delimiter='/', continuation_token=None,
                 page_size=100):
    prefix = str(prefix or '')
    if '\x00' in prefix:
        raise ValueError('prefix 不合法')
    if len(prefix) > 512:
        raise ValueError('prefix 长度不能超过 512')
    delimiter = str(delimiter or '')
    if delimiter not in {'', '/'}:
        raise ValueError('delimiter 仅支持 "/" 或空')
    continuation_token = str(continuation_token or '').strip() or None
    if continuation_token and len(continuation_token) > 4096:
        raise ValueError('continuation_token 过长')
    try:
        page_size = int(page_size or 100)
    except (TypeError, ValueError):
        raise ValueError('page_size 必须是整数') from None
    if page_size < 1 or page_size > PAGE_SIZE_MAX:
        raise ValueError(f'page_size 必须在 1–{PAGE_SIZE_MAX} 之间')

    profile = _profile(provider_id)
    service = _service(profile)
    backend = str(profile.backend or '').strip().lower()
    bucket = str(service.bucket or profile.bucket or '')
    if backend == 'local':
        items, folders, next_token, truncated = _local_listing(
            profile, prefix, delimiter, continuation_token, page_size,
        )
    else:
        page = _storage_call(
            service.list_objects_page,
            prefix=prefix,
            delimiter=delimiter,
            continuation_token=continuation_token,
            max_keys=page_size,
        )
        items = [
            {
                'object_key': item.object_key,
                'size': item.size,
                'last_modified': item.last_modified,
            }
            for item in page.items
        ]
        folders = list(page.common_prefixes)
        next_token = page.next_continuation_token
        truncated = page.is_truncated
    return {
        'provider_id': profile.id or 'environment',
        'provider_name': profile.name,
        'backend': backend,
        'endpoint_url': profile.endpoint_url,
        'bucket': bucket,
        'items': [
            {
                **item,
                'uri': _object_uri(backend, bucket, item['object_key']),
                's3_uri': (
                    f's3://{bucket}/{item["object_key"]}' if backend == 's3' else ''
                ),
            }
            for item in items
        ],
        'folders': folders,
        'next_continuation_token': next_token,
        'is_truncated': truncated,
    }


def _config_object_key(value):
    module = _storage()
    try:
        normalized = module.normalize_object_key(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('object_key 不合法') from exc
    if not CONFIG_OBJECT_RE.search(posixpath.basename(normalized)):
        raise ValueError('只能读取配置文件对象（.cfg/.cfg.gz/.cfg.enc）')
    return normalized


def _download_filename(object_key):
    basename = posixpath.basename(object_key)
    basename = re.sub(r'\.(?:gz|enc)$', '', basename, flags=re.IGNORECASE)
    basename = re.sub(r'[^A-Za-z0-9._-]+', '_', basename).strip('._-')
    if not basename:
        basename = 'config_snapshot'
    if not basename.lower().endswith('.cfg'):
        basename = f'{basename}.cfg'
    if len(basename) > 180:
        basename = f'{basename[:176].rstrip("._-")}.cfg'
    return basename


def read_object(provider_id=None, object_key=''):
    key = _config_object_key(object_key)
    profile = _profile(provider_id)
    service = _service(profile)
    stream = _storage_call(service.get_stream, key)
    try:
        payload = stream.read()
    finally:
        try:
            stream.close()
        except Exception:  # noqa: BLE001 - 关闭失败不影响内容
            pass
    try:
        content = _config_storage().deserialize_config_bytes(payload)
    except Exception as exc:  # noqa: BLE001 - 解密/解压失败按格式错误处理
        raise ValueError('配置文件内容无法解析') from exc
    return {
        'object_key': key,
        'content': content,
        'filename': _download_filename(key),
    }