"""Wave 5 作业队列、巡检计划与检查项的服务封装。

引擎函数（``job_service`` / ``job_worker`` / ``inspection_service``）在导入期
读取 ``DATABASE_URL``，所以这里全部延迟到函数内部导入；数据库连接统一走
``engine_connection``，写操作由本模块显式提交。
"""
from __future__ import annotations

import json

from netops.core.db import engine_connection

from . import scripts

JOB_TYPES = (
    'discovery', 'interface_collection', 'script_run', 'credential_password_sync',
)
CREATABLE_JOB_TYPES = ('discovery', 'interface_collection', 'script_run')
JOB_STATUSES = (
    'queued', 'running', 'succeeded', 'partially_failed',
    'failed', 'cancelled', 'timeout',
)
SCOPE_TYPES = ('all', 'site', 'device', 'devices', 'role', 'ip', 'tags')
SCOPE_TYPES_REQUIRING_FILTER = ('site', 'device', 'devices', 'role', 'ip', 'tags')

SCHEDULE_CREATE_FIELDS = (
    'name', 'cron_expr', 'scope_type', 'scope_filter', 'scheduled_at',
    'expires_at', 'description', 'check_items',
)
SCHEDULE_UPDATE_FIELDS = SCHEDULE_CREATE_FIELDS + ('enabled',)

INSPECTION_ITEM_FIELDS = (
    'name', 'name_zh', 'category', 'check_key', 'description', 'method',
    'command', 'script_id', 'warning_threshold', 'critical_threshold',
    'parse_type', 'expected_value', 'unit', 'threshold_direction', 'vendor',
    'oid', 'use_admin_creds',
)
INSPECTION_ITEM_REQUIRED = ('name', 'name_zh', 'category', 'check_key')


def _int_value(value, default, *, minimum=1, maximum=None):
    try:
        result = int(value)
    except (TypeError, ValueError):
        return default
    result = max(minimum, result)
    if maximum is not None:
        result = min(result, maximum)
    return result


def _payload_fields(data, allowed):
    return {key: data[key] for key in allowed if key in data}


def _as_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on', 'enabled'}


# ──────────────────────────────────────────────
# 作业队列
# ──────────────────────────────────────────────

def list_jobs(*, page=1, page_size=20, status='', job_type='', q=''):
    """分页读取作业列表；只读取 jobs 表，不加载目标与事件。"""
    page = _int_value(page, 1, minimum=1)
    page_size = _int_value(page_size, 20, minimum=1, maximum=200)
    clauses = []
    params = []
    status = str(status or '').strip()
    job_type = str(job_type or '').strip()
    q = str(q or '').strip()
    if status:
        if status not in JOB_STATUSES:
            raise ValueError(f'未知作业状态: {status}')
        clauses.append('j.status = ?')
        params.append(status)
    if job_type:
        if job_type not in JOB_TYPES:
            raise ValueError(f'未知作业类型: {job_type}')
        clauses.append('j.job_type = ?')
        params.append(job_type)
    if q:
        fuzzy = f'%{q.lower()}%'
        clauses.append('(LOWER(j.id) LIKE ? OR LOWER(j.task_name) LIKE ?)')
        params.extend([fuzzy, fuzzy])
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ''
    columns = (
        'j.id, j.task_name, j.status, j.job_type, j.created_by, j.created_at, '
        'j.started_at, j.finished_at, j.progress, j.total_targets, '
        'j.success_count, j.failed_count, j.cancel_requested, j.updated_at, '
        'j.script_id, '
        '(SELECT s.name FROM scripts s WHERE s.id = j.script_id) AS script_name, '
        "(SELECT COUNT(*) FROM job_targets t WHERE t.job_id = j.id AND t.status = 'running') "
        'AS running_targets'
    )
    with engine_connection() as conn:
        total_row = conn.execute(
            f'SELECT COUNT(*) AS total FROM jobs j{where}', tuple(params)
        ).fetchone()
        total = int(dict(total_row).get('total') or 0) if total_row else 0
        rows = conn.execute(
            f'SELECT {columns} FROM jobs j{where} '
            'ORDER BY j.created_at DESC, j.id DESC LIMIT ? OFFSET ?',
            tuple(params + [page_size, (page - 1) * page_size]),
        ).fetchall()
    return {
        'items': [dict(row) for row in rows],
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
    }


def get_job(job_id, *, target_limit=200):
    from netops.engine.services.job_service import get_job as engine_get_job

    return engine_get_job(job_id, target_limit=target_limit)


def normalize_targets(targets):
    """把字符串或 ``{target_id}`` 字典归一为去重后的设备 ID 列表。"""
    if not isinstance(targets, (list, tuple)):
        raise ValueError('targets 必须是设备列表')
    seen = []
    for item in targets:
        if isinstance(item, dict):
            target_id = item.get('target_id') or item.get('device_id') or item.get('id')
        else:
            target_id = item
        target_id = str(target_id or '').strip()
        if target_id and target_id not in seen:
            seen.append(target_id)
    if not seen:
        raise ValueError('请至少选择一台设备')
    if len(seen) > 500:
        raise ValueError('单个作业最多 500 台设备')
    return seen


def build_scope(scope, *, job_type):
    """只放行作业域内已知的并发与采集范围字段。"""
    if not isinstance(scope, dict):
        return {}
    result = {}
    for key in ('site_concurrency', 'vendor_concurrency'):
        if scope.get(key) not in (None, ''):
            result[key] = _int_value(scope[key], 5, minimum=1, maximum=200)
    if job_type == 'interface_collection' and _as_bool(scope.get('cmdb_cli_only')):
        result['cmdb_cli_only'] = True
    return result


def validate_script_binding(script, device_platforms, *, is_config=False):
    """校验脚本能否绑定到本次作业的目标设备，并返回执行快照。"""
    data = dict(script or {})
    script_id = str(data.get('id') or '').strip()
    if not script_id:
        raise ValueError('脚本不存在')
    if str(data.get('status') or '').strip().lower() != 'released':
        raise ValueError('只能执行已发布脚本')
    content = str(data.get('content') or '')
    if not content.strip():
        raise ValueError('脚本内容为空，不能执行')
    script_type = str(data.get('script_type') or 'shell').strip().lower()
    if is_config and script_type != 'cli':
        raise ValueError('配置变更模式仅适用于 CLI 命令集脚本')
    platform = str(data.get('platform') or '').strip()
    mismatched = [
        str(device_id)
        for device_id, device_platform in (device_platforms or {}).items()
        if not scripts.platform_matches(platform, device_platform)
    ]
    if mismatched:
        raise ValueError(
            f'脚本平台 {platform or "通用"} 与设备 {", ".join(mismatched[:5])} 不匹配'
        )
    return {
        'script_id': script_id,
        'script_sha256': scripts.content_hash(content),
        'script_name': str(data.get('name') or ''),
        'script_type': script_type,
        'is_config': bool(is_config),
    }


def create_job(
    *, job_type, task_name, targets, created_by,
    concurrency_limit=5, retry_limit=0, timeout_seconds=300, scope=None,
    script_id='', is_config=False,
):
    from netops.engine.services.job_service import create_job as engine_create_job

    job_type = str(job_type or '').strip()
    if job_type not in CREATABLE_JOB_TYPES:
        raise ValueError('该作业类型不能手工创建')
    task_name = str(task_name or '').strip()
    if not task_name:
        raise ValueError('作业名称不能为空')
    target_ids = normalize_targets(targets)
    script_id = str(script_id or '').strip()
    if job_type != 'script_run' and script_id:
        raise ValueError('只有脚本执行作业可以绑定脚本')
    with engine_connection() as conn:
        placeholders = ','.join('?' for _ in target_ids)
        rows = conn.execute(
            f'SELECT id, platform FROM devices WHERE id IN ({placeholders})',
            tuple(target_ids),
        ).fetchall()
    device_platforms = {
        str(dict(row).get('id')): str(dict(row).get('platform') or '')
        for row in rows
    }
    missing = [target_id for target_id in target_ids if target_id not in device_platforms]
    if missing:
        raise ValueError(f'设备不存在: {", ".join(missing[:5])}')

    script_binding = None
    scope_value = build_scope(scope, job_type=job_type)
    if job_type == 'script_run':
        if not script_id:
            raise ValueError('脚本执行作业必须选择已发布脚本')
        script_binding = validate_script_binding(
            scripts.get_script(script_id),
            {target_id: device_platforms[target_id] for target_id in target_ids},
            is_config=bool(is_config),
        )
        scope_value['is_config'] = bool(is_config)

    payload = engine_create_job(
        job_type=job_type,
        task_name=task_name,
        created_by=created_by or 'system',
        targets=[
            {'target_id': target_id, 'target_type': 'device'}
            for target_id in target_ids
        ],
        concurrency_limit=_int_value(concurrency_limit, 5, minimum=1, maximum=200),
        retry_limit=_int_value(retry_limit, 0, minimum=0, maximum=10),
        timeout_seconds=_int_value(timeout_seconds, 300, minimum=10, maximum=86400),
        scope=scope_value,
    )
    if script_binding:
        with engine_connection() as conn:
            conn.execute(
                'UPDATE jobs SET script_id = ?, script_sha256 = ? WHERE id = ?',
                (
                    script_binding['script_id'],
                    script_binding['script_sha256'],
                    str(payload.get('id') or ''),
                ),
            )
            conn.commit()
        payload.update({
            'script_id': script_binding['script_id'],
            'script_sha256': script_binding['script_sha256'],
            'script_name': script_binding['script_name'],
            'is_config': script_binding['is_config'],
        })
    return payload


def cancel_job(job_id, *, requested_by):
    from netops.engine.services.job_service import request_cancel

    return request_cancel(job_id, requested_by=requested_by or 'system')


def retry_job(job_id, *, requested_by):
    from netops.engine.services.job_service import retry_failed_targets

    payload = retry_failed_targets(job_id, requested_by=requested_by or 'system')
    return payload


# ──────────────────────────────────────────────
# 巡检
# ──────────────────────────────────────────────

def list_inspection_runs(*, page=1, page_size=20):
    from netops.engine.services.inspection_service import get_inspection_runs

    page = _int_value(page, 1, minimum=1)
    page_size = _int_value(page_size, 20, minimum=1, maximum=200)
    payload = get_inspection_runs(limit=page_size, offset=(page - 1) * page_size)
    total = int(payload.get('total') or 0)
    return {
        'items': payload.get('items') or [],
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
    }


def get_inspection_run(run_id):
    from netops.engine.services.inspection_service import get_inspection_run_detail

    return get_inspection_run_detail(run_id)


def list_inspection_trends(*, days=30):
    from . import inspection_trends

    return inspection_trends.inspection_trends(days=days)


def list_inspection_rules(*, q='', severity='', enabled=None, page=1, page_size=20):
    from . import inspection_rules

    return inspection_rules.list_rules(
        q=q, severity=severity, enabled=enabled, page=page, page_size=page_size
    )


def get_inspection_rule(rule_id):
    from . import inspection_rules

    return inspection_rules.get_rule(rule_id)


def create_inspection_rule(data):
    from . import inspection_rules

    return inspection_rules.create_rule(data)


def update_inspection_rule(rule_id, data):
    from . import inspection_rules

    return inspection_rules.update_rule(rule_id, data)


def delete_inspection_rule(rule_id):
    from . import inspection_rules

    return inspection_rules.delete_rule(rule_id)


def compare_inspection_runs(run_id, other_run_id):
    from netops.engine.services.inspection_service import compare_runs

    return compare_runs(run_id, other_run_id)


def list_device_inspection_history(device_id, *, limit=10):
    from netops.engine.services.inspection_service import get_device_inspection_history

    return get_device_inspection_history(
        device_id, limit=_int_value(limit, 10, minimum=1, maximum=100)
    )


def trigger_inspection(
    *, scope_type='all', scope_filter='', check_items=None,
    use_admin_creds=False, created_by='system',
):
    from netops.engine.services.inspection_service import run_inspection

    scope_type = str(scope_type or 'all').strip() or 'all'
    if scope_type not in SCOPE_TYPES:
        raise ValueError(f'未知巡检范围: {scope_type}')
    scope_filter = str(scope_filter or '').strip()
    if scope_type in SCOPE_TYPES_REQUIRING_FILTER and not scope_filter:
        raise ValueError('该巡检范围需要填写范围值')
    items = _normalize_check_items(check_items)
    result = run_inspection(
        scope_type=scope_type,
        scope_filter=scope_filter,
        trigger_type='manual',
        created_by=created_by or 'system',
        check_items=items or None,
        use_admin_creds=bool(use_admin_creds),
    )
    if not result.get('success'):
        raise ValueError(result.get('message') or '巡检执行失败')
    return result


def list_inspection_schedules(*, page=1, page_size=100):
    from netops.engine.services.inspection_service import list_schedules

    page = _int_value(page, 1, minimum=1)
    page_size = _int_value(page_size, 100, minimum=1, maximum=200)
    payload = list_schedules(limit=page_size, offset=(page - 1) * page_size)
    total = int(payload.get('total') or 0)
    return {
        'items': payload.get('items') or [],
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
    }


def get_inspection_schedule(schedule_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT * FROM inspection_schedules WHERE id = ?', (schedule_id,)
        ).fetchone()
    return dict(row) if row else None


def create_inspection_schedule(data, *, created_by):
    from netops.engine.services.inspection_service import create_schedule

    payload = _payload_fields(data or {}, SCHEDULE_CREATE_FIELDS)
    name = str(payload.get('name') or '').strip()
    if not name:
        raise ValueError('计划名称不能为空')
    payload['name'] = name
    payload['scope_type'] = _normalize_scope_type(payload.get('scope_type'))
    payload['scope_filter'] = str(payload.get('scope_filter') or '').strip()
    payload['cron_expr'] = str(payload.get('cron_expr') or '').strip()
    payload['scheduled_at'] = str(payload.get('scheduled_at') or '').strip()
    if not payload['cron_expr'] and not payload['scheduled_at']:
        raise ValueError('请填写 cron 表达式或一次性执行时间')
    payload['check_items'] = _normalize_check_items(payload.get('check_items')) or []
    payload['created_by'] = created_by or 'system'
    return create_schedule(**payload)


def update_inspection_schedule(schedule_id, data):
    from netops.engine.services.inspection_service import update_schedule

    payload = _payload_fields(data or {}, SCHEDULE_UPDATE_FIELDS)
    if not payload:
        raise ValueError('没有可更新的字段')
    existing = get_inspection_schedule(schedule_id)
    if existing is None:
        raise LookupError('巡检计划不存在')
    if 'enabled' in payload:
        payload['enabled'] = 1 if _as_bool(payload['enabled'], True) else 0
    if 'scope_type' in payload:
        payload['scope_type'] = _normalize_scope_type(payload['scope_type'])
    if 'check_items' in payload:
        payload['check_items'] = _normalize_check_items(payload['check_items']) or []
    merged = {**existing, **payload}
    if not str(merged.get('cron_expr') or '').strip() and not str(
        merged.get('scheduled_at') or ''
    ).strip():
        raise ValueError('请填写 cron 表达式或一次性执行时间')
    scope_type = _normalize_scope_type(merged.get('scope_type'))
    if scope_type in SCOPE_TYPES_REQUIRING_FILTER and not str(
        merged.get('scope_filter') or ''
    ).strip():
        raise ValueError('该巡检范围需要填写范围值')
    updated = update_schedule(schedule_id, payload)
    if updated is None:
        raise LookupError('巡检计划不存在')
    # 引擎返回的 check_items 仍是 JSON 字符串，与列表接口保持一致。
    return updated


def delete_inspection_schedule(schedule_id):
    from netops.engine.services.inspection_service import delete_schedule

    if not delete_schedule(schedule_id):
        raise LookupError('巡检计划不存在')
    return {'id': schedule_id, 'deleted': True}


def validate_inspection_script(script_id):
    """巡检检查项只能绑定已发布的 Shell 脚本。"""
    from . import scripts as script_service

    script_id = str(script_id or '').strip()
    if not script_id:
        return ''
    try:
        script = script_service.get_script(script_id)
    except LookupError as exc:
        raise ValueError('绑定的采集脚本不存在') from exc
    if str(script.get('status') or '') != 'released':
        raise ValueError('检查项只能绑定已发布脚本')
    if str(script.get('script_type') or '') != 'shell':
        raise ValueError('巡检采集脚本仅支持 Shell 类型')
    return script_id


def list_inspection_items(*, q='', category='', method='', vendor='', page=None, page_size=20):
    from netops.engine.services.inspection_service import list_inspection_items as engine_list

    return engine_list(
        q=str(q or ''), category=str(category or ''), method=str(method or ''),
        vendor=str(vendor or ''), page=page,
        page_size=_int_value(page_size, 20, minimum=1, maximum=100),
    )


def create_inspection_item(data):
    from netops.engine.services.inspection_service import create_inspection_item as engine_create

    payload = _payload_fields(data or {}, INSPECTION_ITEM_FIELDS)
    missing = [key for key in INSPECTION_ITEM_REQUIRED if not str(payload.get(key) or '').strip()]
    if missing:
        raise ValueError(f'缺少必填字段: {", ".join(missing)}')
    for key in INSPECTION_ITEM_REQUIRED:
        payload[key] = str(payload[key]).strip()
    if 'script_id' in payload:
        payload['script_id'] = validate_inspection_script(payload['script_id'])
    if 'use_admin_creds' in payload:
        payload['use_admin_creds'] = _as_bool(payload['use_admin_creds'])
    return engine_create(payload)


def update_inspection_item(item_id, data):
    from netops.engine.services.inspection_service import update_inspection_item as engine_update

    payload = _payload_fields(data or {}, INSPECTION_ITEM_FIELDS)
    if not payload:
        raise ValueError('没有可更新的字段')
    if 'script_id' in payload:
        payload['script_id'] = validate_inspection_script(payload['script_id'])
    if 'use_admin_creds' in payload:
        payload['use_admin_creds'] = _as_bool(payload['use_admin_creds'])
    updated = engine_update(item_id, payload)
    if updated is None:
        raise LookupError('检查项不存在')
    return updated


def delete_inspection_item(item_id):
    from netops.engine.services.inspection_service import delete_inspection_item as engine_delete

    if not engine_delete(item_id):
        raise LookupError('检查项不存在')
    return {'id': item_id, 'deleted': True}


def _normalize_scope_type(value):
    scope_type = str(value or 'all').strip() or 'all'
    if scope_type not in SCOPE_TYPES:
        raise ValueError(f'未知巡检范围: {scope_type}')
    return scope_type


def _normalize_check_items(value):
    if value in (None, ''):
        return []
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            parsed = [item.strip() for item in value.split(',') if item.strip()]
        value = parsed
    if not isinstance(value, (list, tuple)):
        raise ValueError('check_items 必须是检查项列表')
    return [str(item).strip() for item in value if str(item).strip()]