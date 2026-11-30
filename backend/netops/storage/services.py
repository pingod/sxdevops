"""对象存储状态与 S3 配置快照浏览。

只有只读能力：状态汇总、S3 对象分页浏览与配置文件内容读取。
存储 Provider、S3 客户端与配置快照序列化仍由 vendored NEXORA 引擎负责。
"""
from __future__ import annotations

import posixpath
import re
from datetime import datetime, timezone

from netops.core.db import engine_connection

PURPOSE = 'config_backup'
CONFIG_OBJECT_RE = re.compile(r'\.cfg(?:\.(?:gz|enc))?$', re.IGNORECASE)
PAGE_SIZE_MAX = 1000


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
        _binding, profile = service_module.resolve_storage_usage(PURPOSE)
        storage_service = service_module.build_storage_service(purpose=PURPOSE)
        backend = storage_service.name
        endpoint = profile.endpoint_url if backend == 's3' else ''
        bucket = storage_service.bucket if backend == 's3' else ''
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
        'provider': 'S3-compatible' if backend == 's3' else 'Local filesystem',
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
    if str(profile.backend or '').strip().lower() != 's3':
        raise ValueError('所选存储 Provider 不是 S3')
    return profile


def _storage_call(function, *args, **kwargs):
    module = _storage()
    try:
        return function(*args, **kwargs)
    except module.StorageNotFound as exc:
        raise LookupError('配置文件对象不存在') from exc
    except module.StorageError as exc:
        raise StorageUnavailable('对象存储不可用，请检查存储配置与凭据。') from exc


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
    module = _storage()
    service = module._service_for_profile(profile)
    page = _storage_call(
        service.list_objects_page,
        prefix=prefix,
        delimiter=delimiter,
        continuation_token=continuation_token,
        max_keys=page_size,
    )
    bucket = str(service.bucket or profile.bucket or '')
    return {
        'provider_id': profile.id or 'environment',
        'provider_name': profile.name,
        'endpoint_url': profile.endpoint_url,
        'bucket': bucket,
        'items': [
            {
                'object_key': item.object_key,
                's3_uri': f's3://{bucket}/{item.object_key}',
                'size': item.size,
                'last_modified': item.last_modified,
            }
            for item in page.items
        ],
        'folders': list(page.common_prefixes),
        'next_continuation_token': page.next_continuation_token,
        'is_truncated': page.is_truncated,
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
    module = _storage()
    service = module._service_for_profile(profile)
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