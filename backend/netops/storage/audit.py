"""存储用途历史对象盘点：只读核查对象存储与数据库引用是否一致。

用途路由切换后，迁移任务只保证被复制对象的逐对象校验，并不检查存储里
是否还留有数据库无引用的对象、数据库引用的对象是否真的存在于新路由。
本模块按用途解析当前路由，列出该路由下的对象并与业务表引用（配置快照、
PAM 录像会话）对账，输出孤儿对象、缺失对象、体积/摘要不一致以及仍指向
旧 Provider/Bucket/前缀的记录。盘点只读，不修改存储或数据库。
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

from netops.core.db import engine_connection

from . import services

MAX_AUDIT_OBJECTS = 5000
MAX_AUDIT_REFERENCES = 5000
MAX_AUDIT_ISSUES = 200
MAX_VERIFY_OBJECTS = 200
MAX_VERIFY_BYTES = 64 * 1024 * 1024
LIST_PAGE_SIZE = 500
READ_CHUNK_BYTES = 1024 * 1024

CONFIG_BACKUP_SOURCE = {
    'table': 'config_snapshots',
    'label': '配置快照',
    'pattern': services.CONFIG_OBJECT_RE,
}
PAM_RECORDING_SOURCE = {
    'table': 'pam_sessions',
    'label': 'PAM 录像',
    'pattern': re.compile(
        r'\.(?:cast|gif|apng|mp4|zip|guac)$', re.IGNORECASE,
    ),
}
PURPOSE_SOURCES = {
    'config_backup': CONFIG_BACKUP_SOURCE,
    'pam_recording': PAM_RECORDING_SOURCE,
}
SCOPE_LABELS = {
    'provider': 'Provider',
    'bucket': 'Bucket',
    'prefix': '前缀',
}


def _now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _flag(value):
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _listing_prefix(key_prefix):
    return f'{key_prefix}/' if key_prefix else ''


def _list_route_objects(profile, service, key_prefix):
    """返回 (对象列表, 是否被截断)；只列出当前路由前缀下的对象。"""
    prefix = _listing_prefix(key_prefix)
    backend = str(profile.backend or '').strip().lower()
    if backend == 'local':
        items, _folders, _token, _truncated = services._local_listing(
            profile, prefix, '', None, MAX_AUDIT_OBJECTS + 1,
        )
        truncated = len(items) > MAX_AUDIT_OBJECTS
        return items[:MAX_AUDIT_OBJECTS], truncated
    items = []
    token = None
    while True:
        page = services._storage_call(
            service.list_objects_page,
            prefix=prefix,
            delimiter='',
            continuation_token=token,
            max_keys=LIST_PAGE_SIZE,
        )
        items.extend(
            {
                'object_key': item.object_key,
                'size': _int(getattr(item, 'size', 0)),
                'last_modified': getattr(item, 'last_modified', None),
            }
            for item in page.items
        )
        if len(items) > MAX_AUDIT_OBJECTS:
            return items[:MAX_AUDIT_OBJECTS], True
        if not page.is_truncated or not page.next_continuation_token:
            return items, False
        token = page.next_continuation_token


def _load_references(purpose):
    source = PURPOSE_SOURCES[purpose]
    with engine_connection() as conn:
        rows = conn.execute(
            f"""SELECT id, object_key, object_size, object_sha256,
                       storage_bucket, storage_config_id
                  FROM {source['table']}
                 WHERE object_key <> ''
                 LIMIT ?""",
            (MAX_AUDIT_REFERENCES + 1,),
        ).fetchall()
    truncated = len(rows) > MAX_AUDIT_REFERENCES
    return [dict(row) for row in rows[:MAX_AUDIT_REFERENCES]], truncated


def _route_scope(row, provider_id, bucket, key_prefix):
    """判断引用是否属于当前路由；返回 '' 或 provider/bucket/prefix。"""
    row_provider = str(row.get('storage_config_id') or '')
    if row_provider != str(provider_id or ''):
        return 'provider'
    if str(row.get('storage_bucket') or '') != str(bucket or ''):
        return 'bucket'
    key = str(row.get('object_key') or '')
    prefix = _listing_prefix(key_prefix)
    if prefix and key != key_prefix and not key.startswith(prefix):
        return 'prefix'
    return ''


def _sha256_stream(service, object_key, size):
    if size and size > MAX_VERIFY_BYTES:
        return None
    stream = service.get_stream(object_key)
    digest = hashlib.sha256()
    read = 0
    try:
        while True:
            chunk = stream.read(READ_CHUNK_BYTES)
            if not chunk:
                break
            read += len(chunk)
            if read > MAX_VERIFY_BYTES:
                return None
            digest.update(chunk)
    finally:
        try:
            stream.close()
        except Exception:  # noqa: BLE001 - 关闭失败不影响盘点
            pass
    return digest.hexdigest()


def _issue(kind, object_key, *, size=None, detail='', reference_id=None):
    issue = {'kind': kind, 'object_key': object_key, 'detail': detail}
    if size is not None:
        issue['size'] = _int(size)
    if reference_id:
        issue['reference_id'] = str(reference_id)
    return issue


def _route_defaults(module, purpose):
    """当前绑定作为盘点默认值；请求体只覆盖显式给出的字段。"""
    purpose = str(purpose or '').strip()
    if purpose not in module.USAGE_PURPOSES:
        raise LookupError('不支持的存储用途')
    try:
        binding, _profile = module.resolve_storage_usage(purpose)
    except module.StorageError as exc:
        raise services.StorageUnavailable('存储用途配置不可用') from exc
    return {
        'provider_mode': binding.provider_mode,
        'provider_id': binding.provider_id,
        'bucket_override': binding.bucket_override,
        'key_prefix': binding.key_prefix,
    }


def audit_usage(purpose, data=None):
    """盘点一个存储用途的历史对象；data 可覆盖路由并控制 SHA-256 复核。"""
    module = services._storage()
    data = data if isinstance(data, dict) else {}
    defaults = _route_defaults(module, purpose)
    overrides = {
        key: value for key, value in data.items()
        if key in defaults and value is not None
    }
    purpose, values = services._usage_values(module, purpose, {**defaults, **overrides})
    profile = services._usage_profile(
        module, values['provider_mode'], values['provider_id'],
    )
    service = services._service(
        profile,
        bucket=values['bucket_override'],
        key_prefix=values['key_prefix'],
        purpose=purpose,
    )
    bucket = str(service.bucket or '')
    key_prefix = values['key_prefix']
    verify_sha256 = _flag(data.get('verify_sha256'))
    source = PURPOSE_SOURCES[purpose]

    objects, objects_truncated = _list_route_objects(profile, service, key_prefix)
    references, references_truncated = _load_references(purpose)
    listed = {item['object_key']: item for item in objects}
    referenced = {}
    for row in references:
        referenced.setdefault(str(row.get('object_key') or ''), row)

    summary = {
        'objects': len(objects),
        'references': len(references),
        'matched': 0,
        'orphan': 0,
        'missing': 0,
        'stale_route': 0,
        'size_mismatch': 0,
        'sha256_mismatch': 0,
        'read_error': 0,
        'verify_skipped': 0,
        'ignored': 0,
        'issue_count': 0,
    }
    issues = []

    def add(issue):
        summary['issue_count'] += 1
        if len(issues) < MAX_AUDIT_ISSUES:
            issues.append(issue)

    verified = 0
    for item in objects:
        key = item['object_key']
        row = referenced.get(key)
        if row is None:
            if not source['pattern'].search(key):
                summary['ignored'] += 1
                continue
            summary['orphan'] += 1
            add(_issue('orphan', key, size=item.get('size'),
                       detail='对象存储中有对象，业务表无引用'))
            continue
        summary['matched'] += 1
        expected_size = _int(row.get('object_size'))
        actual_size = _int(item.get('size'))
        if expected_size and expected_size != actual_size:
            summary['size_mismatch'] += 1
            add(_issue(
                'size_mismatch', key, size=actual_size,
                detail=f'数据库记录 {expected_size} 字节，存储为 {actual_size} 字节',
                reference_id=row.get('id'),
            ))
            continue
        if not verify_sha256:
            continue
        expected_sha = str(row.get('object_sha256') or '').strip().lower()
        if not expected_sha:
            continue
        if verified >= MAX_VERIFY_OBJECTS:
            summary['verify_skipped'] += 1
            continue
        try:
            actual_sha = _sha256_stream(service, key, actual_size)
        except Exception:  # noqa: BLE001 - 单个对象读取失败继续盘点
            summary['read_error'] += 1
            add(_issue('read_error', key, size=actual_size,
                       detail='读取对象失败，无法校验摘要',
                       reference_id=row.get('id')))
            continue
        if actual_sha is None:
            summary['verify_skipped'] += 1
            continue
        verified += 1
        if actual_sha != expected_sha:
            summary['sha256_mismatch'] += 1
            add(_issue('sha256_mismatch', key, size=actual_size,
                       detail='对象 SHA-256 与数据库记录不一致',
                       reference_id=row.get('id')))

    for key, row in referenced.items():
        if key in listed:
            continue
        scope = _route_scope(row, profile.id, bucket, key_prefix)
        if scope:
            summary['stale_route'] += 1
            add(_issue(
                'stale_route', key,
                detail=f'引用仍指向旧{SCOPE_LABELS.get(scope, scope)}，未随用途切换迁移',
                reference_id=row.get('id'),
            ))
        else:
            summary['missing'] += 1
            add(_issue(
                'missing', key,
                detail='数据库有引用，当前路由对象存储中不存在',
                reference_id=row.get('id'),
            ))

    return {
        'purpose': purpose,
        'label': services.USAGE_LABELS.get(purpose, purpose),
        'source_label': source['label'],
        'route': {
            'provider_mode': values['provider_mode'],
            'provider_id': values['provider_id'],
            'provider_name': profile.name,
            'effective_provider_id': profile.id or (
                services.BUILTIN_PROVIDER_ID
                if profile.source == 'environment' else None
            ),
            'effective_source': profile.source,
            'backend': str(profile.backend or '').strip().lower(),
            'bucket': bucket,
            'key_prefix': key_prefix,
        },
        'checked_at': _now_iso(),
        'verify_sha256': verify_sha256,
        'objects_truncated': objects_truncated,
        'references_truncated': references_truncated,
        'summary': summary,
        'issues': issues,
    }