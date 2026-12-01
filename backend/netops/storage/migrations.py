"""对象存储迁移任务：Provider 之间复制对象并记录进度与校验结果。

迁移在后台线程执行，进度写入 ``netops_storage_migrations``，页面轮询详情。
默认不覆盖同名对象；开启校验时比较复制前源文件 SHA-256 与目标写入结果或
回读内容，不一致计入 ``verification_mismatches``。
"""
from __future__ import annotations

import hashlib
import logging
import os
import tempfile
import threading
import uuid
from datetime import datetime, timezone

from netops.core.db import engine_connection

from . import services

logger = logging.getLogger(__name__)

MAX_MIGRATION_OBJECTS = 1000
LIST_PAGE_SIZE = 500
_NAME_MAX = 128
_PREFIX_MAX = 512


def _storage():
    return services._storage()


def _now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _prefix(value):
    try:
        normalized = _storage().normalize_relative_prefix(value)
    except ValueError as exc:
        raise ValueError('迁移前缀必须是安全的相对路径') from exc
    if len(normalized) > _PREFIX_MAX:
        raise ValueError(f'迁移前缀不能超过 {_PREFIX_MAX}')
    return normalized


def _bucket(value):
    text = str(value or '').strip()
    if text and not services.PROVIDER_BUCKET_RE.fullmatch(text):
        raise ValueError('Bucket 名称不合法')
    return text


def _item(row):
    item = dict(row)
    for field in ('overwrite', 'verify'):
        item[field] = bool(item.get(field))
    for field in ('total_objects', 'processed', 'copied', 'skipped', 'failed',
                  'verification_mismatches', 'total_bytes', 'copied_bytes'):
        item[field] = _int(item.get(field))
    for field in ('created_at', 'started_at', 'finished_at', 'updated_at'):
        value = item.get(field)
        item[field] = value.isoformat() if hasattr(value, 'isoformat') else str(value or '')
    return item


def _row(migration_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT * FROM netops_storage_migrations WHERE id = ?',
            (str(migration_id or ''),),
        ).fetchone()
    return dict(row) if row else None


def get_migration(migration_id):
    row = _row(migration_id)
    if not row:
        raise LookupError('对象迁移任务不存在')
    return _item(row)


def list_migrations(limit=50):
    limit = max(1, min(_int(limit, 50), 200))
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT * FROM netops_storage_migrations ORDER BY created_at DESC LIMIT ?',
            (limit,),
        ).fetchall()
    return {'items': [_item(row) for row in rows], 'total': len(rows)}


def _update(migration_id, **fields):
    if not fields:
        return
    assignments = ', '.join(f'{name} = ?' for name in fields)
    values = tuple(fields.values())
    with engine_connection() as conn:
        conn.execute(
            f'UPDATE netops_storage_migrations SET {assignments}, updated_at = now() '
            'WHERE id = ?',
            values + (str(migration_id),),
        )
        conn.commit()


def create_migration(user, data):
    data = data if isinstance(data, dict) else {}
    source_id = str(data.get('source_provider_id') or '').strip()
    target_id = str(data.get('target_provider_id') or '').strip()
    if not source_id or not target_id:
        raise ValueError('源 Provider 与目标 Provider 均为必填')
    if source_id == target_id:
        raise ValueError('源 Provider 与目标 Provider 不能相同')
    source = services._profile(source_id)
    target = services._profile(target_id)
    prefix = _prefix(data.get('prefix'))
    target_prefix = _prefix(data.get('target_prefix')) if data.get('target_prefix') else prefix
    source_bucket = _bucket(data.get('source_bucket'))
    target_bucket = _bucket(data.get('target_bucket'))
    name = str(data.get('name') or '').strip() or f'{source.name} → {target.name}'
    if len(name) > _NAME_MAX:
        raise ValueError(f'任务名称不能超过 {_NAME_MAX} 个字符')
    migration_id = f'smig_{uuid.uuid4().hex[:16]}'
    with engine_connection() as conn:
        conn.execute(
            '''INSERT INTO netops_storage_migrations
               (id, name, source_provider_id, source_provider_name, source_bucket,
                target_provider_id, target_provider_name, target_bucket, prefix, target_prefix,
                overwrite, verify, status, created_by, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, now(), now())''',
            (
                migration_id, name, source_id, source.name, source_bucket,
                target_id, target.name, target_bucket, prefix, target_prefix,
                _bool(data.get('overwrite')),
                _bool(data.get('verify'), True),
                str(getattr(user, 'username', '') or ''),
            ),
        )
        conn.commit()
    threading.Thread(
        target=_run_migration,
        args=(migration_id,),
        name=f'netops-storage-migration-{migration_id}',
        daemon=True,
    ).start()
    return get_migration(migration_id)


def _source_keys(profile, service, prefix):
    backend = str(profile.backend or '').strip().lower()
    if backend == 'local':
        items, _folders, _token, truncated = services._local_listing(
            profile, prefix, '', None, MAX_MIGRATION_OBJECTS + 1,
        )
        if truncated or len(items) > MAX_MIGRATION_OBJECTS:
            raise ValueError(f'单次迁移最多处理 {MAX_MIGRATION_OBJECTS} 个对象，请缩小前缀')
        return [item['object_key'] for item in items]
    keys = []
    token = None
    while True:
        page = service.list_objects_page(
            prefix=prefix, delimiter='', continuation_token=token,
            max_keys=LIST_PAGE_SIZE,
        )
        keys.extend(item.object_key for item in page.items)
        if len(keys) > MAX_MIGRATION_OBJECTS:
            raise ValueError(f'单次迁移最多处理 {MAX_MIGRATION_OBJECTS} 个对象，请缩小前缀')
        if not page.is_truncated or not page.next_continuation_token:
            break
        token = page.next_continuation_token
    return keys


def _target_key(key, prefix, target_prefix):
    relative = key[len(prefix):].lstrip('/') if prefix else key
    relative = relative or key
    if target_prefix:
        return f'{target_prefix}/{relative}'
    return relative


def copy_object(source_service, target_service, source_key, target_key, *,
                overwrite=False, verify=True):
    """复制单个对象并返回进度/校验结果；调用方负责异常与计数。"""
    if not overwrite and target_service.exists(target_key):
        return {'status': 'skipped', 'size': 0, 'verified': None}
    digest = hashlib.sha256()
    size = 0
    spool = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode='w+b')
    try:
        stream = source_service.get_stream(source_key)
        try:
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                spool.write(chunk)
                digest.update(chunk)
                size += len(chunk)
        finally:
            try:
                stream.close()
            except Exception:  # noqa: BLE001 - 关闭失败不影响复制
                pass
        spool.seek(0)
        stored = target_service.put_stream(target_key, spool)
    finally:
        spool.close()
    checksum = digest.hexdigest()
    verified = None
    if verify:
        if stored.sha256:
            verified = str(stored.sha256).lower() == checksum
        else:
            try:
                target_stream = target_service.get_stream(target_key)
                target_digest = hashlib.sha256()
                try:
                    while True:
                        chunk = target_stream.read(1024 * 1024)
                        if not chunk:
                            break
                        target_digest.update(chunk)
                finally:
                    try:
                        target_stream.close()
                    except Exception:  # noqa: BLE001
                        pass
                verified = target_digest.hexdigest() == checksum
            except Exception:  # noqa: BLE001 - 校验读取失败按不一致处理
                verified = False
    return {
        'status': 'copied',
        'size': size,
        'sha256': checksum,
        'target_sha256': str(stored.sha256 or ''),
        'verified': verified,
    }


def _run_migration(migration_id):
    row = _row(migration_id)
    if not row:
        return
    try:
        source = services._profile(row['source_provider_id'])
        target = services._profile(row['target_provider_id'])
        source_service = services._service(
            source, bucket=row.get('source_bucket') or None,
        )
        target_service = services._service(
            target, bucket=row.get('target_bucket') or None,
        )
        keys = _source_keys(source, source_service, row['prefix'] or '')
        _update(migration_id, status='running', started_at=_now_iso(),
                total_objects=len(keys), error='')
        processed = copied = skipped = failed = mismatches = 0
        total_bytes = copied_bytes = 0
        last_error = ''
        for key in keys:
            target_key = _target_key(key, row['prefix'] or '', row['target_prefix'] or '')
            try:
                result = copy_object(
                    source_service, target_service, key, target_key,
                    overwrite=bool(row['overwrite']), verify=bool(row['verify']),
                )
                processed += 1
                total_bytes += int(result.get('size') or 0)
                if result['status'] == 'copied':
                    copied += 1
                    copied_bytes += int(result.get('size') or 0)
                    if result.get('verified') is False:
                        mismatches += 1
                else:
                    skipped += 1
            except Exception as exc:  # noqa: BLE001 - 单对象失败继续其他对象
                processed += 1
                failed += 1
                last_error = f'{key}: {exc}'[:1000]
                logger.warning('对象迁移失败: %s', key, exc_info=True)
            _update(
                migration_id,
                processed=processed, copied=copied, skipped=skipped, failed=failed,
                verification_mismatches=mismatches, total_bytes=total_bytes,
                copied_bytes=copied_bytes, last_object=key,
            )
        _update(
            migration_id,
            status='completed', finished_at=_now_iso(),
            processed=processed, copied=copied, skipped=skipped, failed=failed,
            verification_mismatches=mismatches, total_bytes=total_bytes,
            copied_bytes=copied_bytes, error=last_error,
        )
    except Exception as exc:  # noqa: BLE001 - 任务级失败写入状态
        logger.exception('对象迁移任务失败: %s', migration_id)
        _update(
            migration_id,
            status='failed', finished_at=_now_iso(),
            error=str(exc)[:2000],
        )
