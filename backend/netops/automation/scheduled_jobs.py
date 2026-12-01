"""Wave 5 定时作业：有界授权、工单审批与执行历史。

计划作业是高风险变更入口，本模块不提供「直接创建」路径：

1. 客户端提交完整作业草稿与有界授权条款（有效期、次数、目标数、关联工单）；
2. 服务端规范化出不可变 manifest，并向审批人发起一次性审批（默认 TOTP）；
3. 客户端回填审批令牌与动态码后，服务端再次规范化、比对摘要、验证并消费审批；
4. 只有验证通过才写 ``scheduled_jobs`` 与 ``scheduled_job_authorization_grants``。

审批与授权能力复用 vendored 引擎的 ``config_approval_service`` 与
``scheduled_job_authorization``；本模块负责 Django 侧入参校验、权限边界、
字段归一与列表查询。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from netops.core.db import engine_connection

DEFAULT_TENANT = 'tenant-default'
BEIJING = ZoneInfo('Asia/Shanghai')
JOB_TYPES = ('cron', 'once')
CRON_ACTION_TYPES = (
    'backup',
    'command',
    'inspection',
    'script_run',
    'server_check',
    'health_check',
    'bgp_neighbors',
    'ospf_neighbors',
)
ACTION_LABELS = {
    'backup': '配置备份',
    'command': '命令执行',
    'inspection': '巡检',
    'script_run': '自动化脚本',
    'server_check': '服务器检查',
    'health_check': '健康检查',
    'bgp_neighbors': 'BGP 邻居采集',
    'ospf_neighbors': 'OSPF 邻居采集',
}
STATUS_LABELS = {
    'approved': '已批准',
    'pending': '待审批',
    'disabled': '已停用',
    'deleted': '已删除',
    'reauthorization_required': '需重新授权',
}
RUN_STATUS_LABELS = {
    'queued': '排队中',
    'running': '执行中',
    'succeeded': '成功',
    'failed': '失败',
    'partial_failure': '部分失败',
    'unknown': '结果未知',
    'denied': '已拒绝',
    'skipped': '已跳过',
}


class ScheduleConflict(Exception):
    status_code = 409


def _auth():
    from netops.engine.services import scheduled_job_authorization

    return scheduled_job_authorization


def _approvals():
    from netops.engine.services import config_approval_service

    return config_approval_service


def _runs():
    from netops.engine.services import scheduled_job_run_service

    return scheduled_job_run_service


def _rbac():
    from netops.engine.core import rbac

    return rbac


def _tenant_policy():
    from netops.engine.core import tenant_policy

    return tenant_policy


def _actor_id(user):
    user = user or {}
    return str(user.get('id') or user.get('user_id') or '')


def _actor_name(user):
    return str((user or {}).get('username') or 'unknown')


def _tenant(user):
    try:
        return _tenant_policy().tenant_id_for_write(user=user) or DEFAULT_TENANT
    except Exception:  # noqa: BLE001 - 引擎未就绪时回落到默认租户
        return DEFAULT_TENANT


def _scope(user):
    try:
        return str(_tenant_policy().tenant_scope_for_user(user) or '')
    except Exception:  # noqa: BLE001
        return ''


def _now_text():
    return datetime.now().isoformat(timespec='seconds')


def _parse_moment(value):
    text = str(value or '').strip()
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=BEIJING)
    return moment


def _validate_cron(expression):
    text = ' '.join(str(expression or '').split())
    if len(text.split()) != 5:
        raise ValueError('Cron 表达式必须包含 5 个字段')
    from croniter import croniter

    try:
        croniter(text, datetime.now(BEIJING))
    except (ValueError, KeyError) as exc:
        raise ValueError('Cron 表达式无效') from exc
    return text


def cron_preview(expression, count=10):
    text = _validate_cron(expression)
    from croniter import croniter

    iterator = croniter(text, datetime.now(BEIJING))
    occurrences = []
    for _ in range(max(1, min(int(count or 10), 20))):
        occurrences.append(iterator.get_next(datetime).isoformat())
    return {'cron_expr': text, 'timezone': str(BEIJING), 'occurrences': occurrences}


def _check_items(row, commands, action):
    source = row.get('check_items')
    if action != 'inspection':
        return []
    if isinstance(source, list):
        items = [str(item).strip() for item in source if str(item).strip()]
        if items:
            return items
    return [item.strip() for item in str(commands or '').replace('\n', ',').split(',') if item.strip()]


def _format_row(row, *, conn=None):
    item = dict(row)
    action = str(item.get('action_type') or '')
    item['action_label'] = ACTION_LABELS.get(action, action)
    item['status_label'] = STATUS_LABELS.get(str(item.get('status')), item.get('status') or '')
    item['check_items'] = _check_items(item, item.get('commands'), action)
    item['enabled'] = bool(item.get('enabled'))
    if conn is not None:
        grant = None
        if str(item.get('authorization_mode') or '') != 'system':
            grant = _auth().load_job_authorization_grant(conn, item)
        if grant is not None:
            grant['allowed_actions'] = ['view'] + (['update'] if not item.get('deleted_at') else [])
        item['authorization_grant'] = grant
    return item


def _job_conditions(user):
    clauses = ['deleted_at IS NULL']
    params = []
    tenant = _scope(user)
    if tenant:
        clauses.append('tenant_id = ?')
        params.append(tenant)
    if not _rbac().is_global_administrator(user) and str((user or {}).get('role')) != 'Administrator':
        clauses.append('(created_by_id = ? OR authorization_mode = ?)')
        params.extend([_actor_id(user), 'system'])
    return clauses, params


def list_jobs(*, user, page=1, page_size=20, job_type='', status='', action_type='', keyword='', enabled=None):
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 200))
    job_type = str(job_type or '').strip()
    if job_type and job_type not in JOB_TYPES:
        raise ValueError('未知作业类型')
    status = str(status or '').strip()
    action_type = str(action_type or '').strip()
    clauses, params = _job_conditions(user)
    keyword = str(keyword or '').strip().lower()
    if keyword:
        pattern = f'%{keyword}%'
        clauses.append(
            """(
                LOWER(COALESCE(name, '')) LIKE ? OR
                LOWER(COALESCE(script_id, '')) LIKE ? OR
                LOWER(COALESCE(commands, '')) LIKE ? OR
                LOWER(COALESCE(device_filter, '')) LIKE ?
            )"""
        )
        params.extend([pattern, pattern, pattern, pattern])
    base_where = ' AND '.join(clauses)
    with engine_connection() as conn:
        counts = conn.execute(
            f'SELECT action_type, COUNT(*) AS total FROM scheduled_jobs WHERE {base_where} '
            'GROUP BY action_type',
            tuple(params),
        ).fetchall()
        action_counts = {
            str(dict(row).get('action_type') or ''): int(dict(row).get('total') or 0)
            for row in counts
        }
        if job_type:
            clauses.append('job_type = ?')
            params.append(job_type)
        if status:
            clauses.append('status = ?')
            params.append(status)
        if action_type:
            clauses.append('action_type = ?')
            params.append(action_type)
        if enabled is not None:
            clauses.append('enabled = ?')
            params.append(1 if enabled else 0)
        where = ' AND '.join(clauses)
        total_row = conn.execute(
            f'SELECT COUNT(*) AS total FROM scheduled_jobs WHERE {where}', tuple(params)
        ).fetchone()
        total = int(dict(total_row).get('total') or 0) if total_row else 0
        rows = conn.execute(
            f'SELECT * FROM scheduled_jobs WHERE {where} '
            'ORDER BY created_at DESC LIMIT ? OFFSET ?',
            tuple(params + [page_size, (page - 1) * page_size]),
        ).fetchall()
        items = [_format_row(row, conn=conn) for row in rows]
    return {
        'items': items,
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
        'action_counts': action_counts,
    }


def summary(*, user):
    clauses, params = _job_conditions(user)
    where = ' AND '.join(clauses)
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT COUNT(*) AS total, '
            'COALESCE(SUM(CASE WHEN enabled = 1 THEN 1 ELSE 0 END), 0) AS enabled, '
            'COALESCE(SUM(CASE WHEN enabled = 0 AND status = ? THEN 1 ELSE 0 END), 0) AS disabled, '
            'COALESCE(SUM(CASE WHEN last_run_status = ? THEN 1 ELSE 0 END), 0) AS failing '
            f'FROM scheduled_jobs WHERE {where}',
            tuple(['disabled', 'failed'] + params),
        ).fetchone()
        actions = conn.execute(
            f'SELECT action_type, COUNT(*) AS total FROM scheduled_jobs WHERE {where} '
            'GROUP BY action_type',
            tuple(params),
        ).fetchall()
    item = dict(row) if row else {}
    return {
        'total': int(item.get('total') or 0),
        'enabled': int(item.get('enabled') or 0),
        'disabled': int(item.get('disabled') or 0),
        'failing': int(item.get('failing') or 0),
        'action_counts': {
            str(dict(entry).get('action_type') or ''): int(dict(entry).get('total') or 0)
            for entry in actions
        },
    }


def _load_row(conn, job_id):
    text = str(job_id or '').strip()
    if not text:
        raise ValueError('计划作业 ID 不能为空')
    row = conn.execute('SELECT * FROM scheduled_jobs WHERE id = ?', (text,)).fetchone()
    if not row or dict(row).get('deleted_at'):
        raise LookupError('计划作业不存在')
    return dict(row)


def get_job(job_id, user):
    auth = _auth()
    with engine_connection() as conn:
        current = _load_row(conn, job_id)
        try:
            auth.authorize_job_resource(user, current, 'view')
        except PermissionError as exc:
            raise PermissionError(str(exc)) from exc
        return _format_row(current, conn=conn)


def list_runs(job_id, user, *, page=1, page_size=20):
    auth = _auth()
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 100))
    with engine_connection() as conn:
        current = _load_row(conn, job_id)
        try:
            auth.authorize_job_resource(user, current, 'view')
        except PermissionError as exc:
            raise PermissionError(str(exc)) from exc
        payload = _runs().list_scheduled_job_runs(
            conn, job_id=str(current.get('id')), page=page, per_page=page_size
        )
    for item in payload.get('items') or []:
        item['status_label'] = RUN_STATUS_LABELS.get(str(item.get('status')), item.get('status') or '')
    return payload


def resolve_run(job_id, run_id, payload, user):
    data = payload if isinstance(payload, dict) else {}
    outcome = str(data.get('outcome') or '').strip()
    note = str(data.get('note') or '').strip()
    if not outcome:
        raise ValueError('请选择人工核实结论')
    if not note:
        raise ValueError('请填写人工核实说明')
    auth = _auth()
    with engine_connection() as conn:
        current = _load_row(conn, job_id)
        try:
            auth.authorize_job_resource(user, current, 'update')
        except PermissionError as exc:
            raise PermissionError(str(exc)) from exc
        return _runs().resolve_unknown_scheduled_job_run(
            conn,
            job_id=str(current.get('id')),
            run_id=str(run_id or '').strip(),
            outcome=outcome,
            note=note,
            user=user,
        )


def _source_from_payload(data, operation, job_id=''):
    scope = data.get('scope')
    if not isinstance(scope, dict):
        scope = {
            'type': data.get('device_scope') or 'all',
            'filter': data.get('device_filter') or '',
        }
    source = {
        'operation': operation,
        'job_id': str(job_id or ''),
        'job_type': data.get('job_type') or 'cron',
        'name': data.get('name') or '',
        'action': data.get('action_type') or data.get('action') or 'backup',
        'cron_expr': data.get('cron_expr') or '',
        'scheduled_at': data.get('scheduled_at') or '',
        'scope': scope,
        'commands': data.get('commands') or '',
        'check_items': data.get('check_items') or [],
        'script_id': data.get('script_id') or '',
        'is_config': data.get('is_config') or 0,
        'use_admin_creds': data.get('use_admin_creds') or 0,
        'enabled': data.get('enabled', True),
        'config_reason': data.get('config_reason') or '',
    }
    if isinstance(data.get('authorization_grant'), dict):
        source['authorization_grant'] = data['authorization_grant']
    return source


def _assert_ticket_access(conn, grant, user):
    from netops.engine.services.incident_ticket_service import get_ticket_detail
    from netops.engine.services.service_request_service import get_service_request_detail

    if grant.get('ticket_source_type') == 'incident':
        get_ticket_detail(conn, grant.get('ticket_id'), user)
    else:
        get_service_request_detail(conn, grant.get('ticket_id'), user)
    change_order_id = str(grant.get('change_order_id') or '').strip()
    if not change_order_id:
        return
    from netops.engine.services.change_order_service import get_change_order

    order = get_change_order(conn, change_order_id)
    if not order:
        raise ValueError('关联变更单不存在')
    if not _rbac().is_global_administrator(user):
        order_tenant = str(order.get('tenant_id') or '').strip()
        user_tenant = str(_tenant(user) or '').strip()
        if order_tenant and user_tenant and order_tenant != user_tenant:
            raise PermissionError('关联变更单不在当前租户范围内')


def _validate_job_fields(manifest, user):
    action = manifest.get('action')
    if action in {'nsot', 'arp_sweep'}:
        raise ValueError('NSOT 事实更新与 ARP sweep 由系统内置采集管理，不接受手工计划作业')
    if manifest.get('job_type') == 'cron' and action not in CRON_ACTION_TYPES:
        raise ValueError('定时作业支持：配置备份、BGP/OSPF 邻居采集、命令执行、自动化脚本、巡检及服务器检查')
    if manifest.get('job_type') == 'once':
        scheduled = _parse_moment(manifest.get('scheduled_at'))
        if scheduled is None:
            raise ValueError('执行计划需要合法的执行时间')
    commands = manifest.get('commands') or ''
    script_id = manifest.get('script_id') or ''
    if action == 'command' and not commands and not script_id:
        raise ValueError('命令类型作业需要命令或脚本')
    if action == 'script_run' and not script_id:
        raise ValueError('自动化变更作业需要选择一个已发布的脚本')
    if action == 'command' and script_id and commands:
        raise ValueError('命令执行作业只能选择直接命令或已发布脚本其中一种')
    if action == 'script_run' and commands:
        raise ValueError('自动化脚本作业的执行内容来自已发布脚本，不能再提交单独命令')
    if script_id and action not in {'command', 'script_run'}:
        raise ValueError('脚本只能用于命令执行或自动化脚本作业')
    if manifest.get('is_config') and action not in {'command', 'script_run'}:
        raise ValueError('配置变更模式只能用于命令或脚本作业')
    if manifest.get('is_config') and not manifest.get('config_reason'):
        raise ValueError('配置变更作业必须填写变更原因')
    if manifest.get('use_admin_creds'):
        tenant = manifest.get('tenant_id') or None
        allowed = _rbac().authorize_resource(user, 'credential', 'use', tenant_id=tenant)
        if not allowed:
            raise PermissionError('当前账号没有使用管理凭据的授权')


def build_manifest(data, *, user, operation, job_id=''):
    """服务端规范化待审批清单；客户端不能自报摘要或跳过审批。"""
    data = data if isinstance(data, dict) else {}
    if data.get('skip_approval') or data.get('skip_approval_verification'):
        raise ValueError('不支持跳过计划作业审批')
    operation = str(operation or '').upper()
    if operation not in {'CREATE', 'UPDATE', 'ENABLE', 'DISABLE', 'DELETE'}:
        raise ValueError('计划作业操作类型无效')
    auth = _auth()
    tenant_id = _tenant(user)
    with engine_connection() as conn:
        current = None
        if operation != 'CREATE':
            current = _load_row(conn, job_id)
            tenant_id = str(current.get('tenant_id') or tenant_id)
            action = {
                'UPDATE': 'update',
                'ENABLE': 'enable',
                'DISABLE': 'disable',
                'DELETE': 'delete',
            }[operation]
            try:
                auth.authorize_job_resource(user, current, action)
            except PermissionError as exc:
                raise PermissionError(str(exc)) from exc

        if operation == 'CREATE':
            source = _source_from_payload(data, 'CREATE')
        elif operation == 'UPDATE':
            source = auth.merge_job_source(current, data, 'UPDATE')
            job_type = str(data.get('job_type') or '').strip()
            if job_type in JOB_TYPES:
                source['job_type'] = job_type
        elif operation in {'ENABLE', 'DISABLE'}:
            merged = {**data, 'enabled': operation == 'ENABLE'}
            source = auth.merge_job_source(current, merged, operation)
        else:
            source = auth.job_manifest_source_from_row(current, 'DELETE')

        grant = data.get('authorization_grant')
        if operation in {'CREATE', 'UPDATE', 'ENABLE'}:
            if not isinstance(grant, dict):
                raise ValueError('计划作业必须包含有界授权条款')
            source['authorization_grant'] = grant
        else:
            source.pop('authorization_grant', None)
            if current is not None:
                current_grant = auth.current_authorization_grant_input(conn, current)
                if isinstance(current_grant, dict):
                    source['authorization_grant'] = current_grant

        script_id = str(source.get('script_id') or '').strip()
        if operation == 'DELETE' and not script_id:
            script_sha = ''
        else:
            try:
                script_sha, _content = auth.script_snapshot(
                    conn, script_id, require_released=operation != 'DELETE'
                )
            except ValueError as exc:
                raise ScheduleConflict(str(exc)) from exc

        try:
            manifest = auth.normalize_job_manifest(
                source,
                operation=operation,
                requester_id=_actor_id(user),
                tenant_id=tenant_id,
                script_sha256=script_sha,
                job_id=str(job_id or ''),
            )
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

        if operation in {'CREATE', 'UPDATE', 'ENABLE'}:
            grant = manifest.get('authorization_grant')
            if not isinstance(grant, dict):
                raise ValueError('计划作业必须包含有界授权条款')
            try:
                auth.validate_authorization_grant_ticket(conn, grant, tenant_id=tenant_id)
                _assert_ticket_access(conn, grant, user)
            except PermissionError:
                raise
            except ValueError as exc:
                raise ValueError(str(exc)) from exc

    _validate_job_fields(manifest, user)
    if manifest.get('job_type') == 'cron':
        manifest['cron_expr'] = _validate_cron(manifest.get('cron_expr'))
    return manifest


def approvers(user):
    requester_id = _actor_id(user)
    if not requester_id:
        raise PermissionError('无法确认当前账号标识')
    return _approvals().list_approvers_with_methods(_tenant(user), requester_id=requester_id)


def request_approval(data, user, *, operation, job_id=''):
    data = data if isinstance(data, dict) else {}
    manifest = build_manifest(data, user=user, operation=operation, job_id=job_id)
    approval_type = _auth().scheduled_job_approval_type(manifest)
    approver_username = str(data.get('approver_username') or '').strip()
    if not approver_username:
        raise ValueError('请选择审批人')
    reason = str(data.get('reason') or data.get('config_reason') or '').strip()
    if not reason:
        raise ValueError('请填写申请原因')
    method = str(data.get('verification_method') or 'mfa').strip().lower()
    token, error = _approvals().request_approval(
        approver_username=approver_username,
        requester_username=_actor_name(user),
        requester_id=_actor_id(user),
        requester_tenant_id=_tenant(user),
        config_reason=reason[:2000],
        approval_type=approval_type,
        verification_method=method,
        operation_manifest=manifest,
        extra_fields={
            'operation': manifest.get('operation'),
            'job_name': manifest.get('name'),
            'action_type': manifest.get('action'),
        },
    )
    if error or not token:
        raise ValueError(error or '审批申请失败')
    return {
        'approval_token': token,
        'approval_type': approval_type,
        'approval_seq': _approvals().approval_sequence_number(token),
        'verification_method': method,
    }


def verify_approval(data, user, *, operation, job_id=''):
    data = data if isinstance(data, dict) else {}
    token = str(data.get('approval_token') or '').strip()
    code = str(data.get('approval_code') or data.get('code') or '').strip()
    if not token or not code:
        raise ValueError('请提供审批令牌与审批验证码')
    manifest = build_manifest(data, user=user, operation=operation, job_id=job_id)
    approval_type = _auth().scheduled_job_approval_type(manifest)
    binding = _auth().manifest_hash(manifest)
    ok, error = _approvals().verify_code(
        token,
        code,
        requester_id=_actor_id(user),
        requester_username=_actor_name(user),
        expected_approval_type=approval_type,
        expected_binding_hash=binding,
    )
    if not ok:
        raise PermissionError(error or '审批验证失败')
    return {'verified': True, 'approval_type': approval_type, 'approval_seq': _approvals().approval_sequence_number(token)}


def _consume(data, user, *, manifest, approval_type):
    token = str(data.get('approval_token') or '').strip()
    code = str(data.get('approval_code') or data.get('code') or '').strip()
    if not token or not code:
        raise ValueError('计划作业变更必须提供已验证的审批凭据')
    binding = _auth().manifest_hash(manifest)
    ok, error = _approvals().verify_code(
        token,
        code,
        requester_id=_actor_id(user),
        requester_username=_actor_name(user),
        expected_approval_type=approval_type,
        expected_binding_hash=binding,
    )
    if not ok:
        raise PermissionError(error or '审批验证失败')
    record = _approvals().consume_approval(
        token,
        requester_id=_actor_id(user),
        expected_approval_type=approval_type,
        expected_binding_hash=binding,
    )
    if not record:
        raise PermissionError('审批令牌无效、已过期或与当前作业内容不匹配')
    return record


def create_job(data, user):
    data = data if isinstance(data, dict) else {}
    manifest = build_manifest(data, user=user, operation='CREATE')
    approval_type = _auth().scheduled_job_approval_type(manifest)
    approval = _consume(data, user, manifest=manifest, approval_type=approval_type)

    job_id = str(uuid.uuid4())
    approved_execution = {**manifest, 'operation': 'EXECUTION', 'job_id': job_id, 'enabled': True}
    now = _now_text()
    persisted = {
        'id': job_id,
        'name': manifest['name'],
        'job_type': manifest['job_type'],
        'action_type': manifest['action'],
        'cron_expr': manifest['cron_expr'],
        'scheduled_at': manifest['scheduled_at'],
        'device_scope': manifest['scope']['type'],
        'device_filter': manifest['scope']['filter'],
        'commands': manifest['commands'],
        'script_id': manifest['script_id'],
        'is_config': manifest['is_config'],
        'config_reason': manifest['config_reason'],
        'use_admin_creds': manifest['use_admin_creds'],
        'enabled': 1 if manifest['enabled'] else 0,
        'created_by_id': _actor_id(user),
        'tenant_id': manifest['tenant_id'],
        'authorization_grant': manifest.get('authorization_grant'),
    }
    with engine_connection() as conn:
        execution_manifest = _auth().execution_snapshot(conn, persisted)
        execution_hash = _auth().manifest_hash(execution_manifest)
        if execution_hash != _auth().manifest_hash(approved_execution):
            raise ScheduleConflict('审批内容与计划作业执行快照不一致，请重新申请审批')
        conn.execute(
            """INSERT INTO scheduled_jobs
               (id, name, job_type, action_type, cron_expr, scheduled_at,
                device_scope, device_filter, commands, script_id,
                is_config, config_reason, use_admin_creds, enabled, status,
                approved_by, approved_at, created_by, updated_by, created_at, updated_at,
                created_by_id, tenant_id, script_sha256,
                authorization_manifest_hash, authorization_mode)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'snapshot')""",
            (
                job_id, manifest['name'], manifest['job_type'], manifest['action'],
                manifest['cron_expr'], manifest['scheduled_at'], manifest['scope']['type'],
                manifest['scope']['filter'], manifest['commands'], manifest['script_id'],
                manifest['is_config'], manifest['config_reason'], manifest['use_admin_creds'],
                1 if manifest['enabled'] else 0,
                'approved' if manifest['enabled'] else 'disabled',
                str(approval.get('approver_username') or approval.get('approver') or ''),
                now, _actor_name(user), _actor_name(user), now, now,
                _actor_id(user), manifest['tenant_id'], manifest.get('script_sha256', ''),
                execution_hash,
            ),
        )
        grant = _auth().create_authorization_grant(
            conn,
            job_id=job_id,
            owner_id=_actor_id(user),
            tenant_id=manifest['tenant_id'],
            manifest=execution_manifest,
            approved_by_id=str(approval.get('approver_id') or ''),
        )
        conn.execute(
            'UPDATE scheduled_jobs SET current_authorization_grant_id = ? WHERE id = ?',
            (grant['grant_id'], job_id),
        )
        if not manifest['enabled']:
            conn.execute(
                "UPDATE scheduled_job_authorization_grants SET status = 'revoked', revoked_at = NOW() "
                'WHERE grant_id = ?',
                (grant['grant_id'],),
            )
        conn.commit()
    return {'id': job_id, 'status': 'approved' if manifest['enabled'] else 'disabled', 'grant': grant}


def update_job(job_id, data, user):
    data = data if isinstance(data, dict) else {}
    manifest = build_manifest(data, user=user, operation='UPDATE', job_id=job_id)
    approval_type = _auth().scheduled_job_approval_type(manifest)
    approval = _consume(data, user, manifest=manifest, approval_type=approval_type)
    now = _now_text()
    updates = {
        'name': manifest['name'],
        'action_type': manifest['action'],
        'job_type': manifest['job_type'],
        'cron_expr': manifest['cron_expr'],
        'scheduled_at': manifest['scheduled_at'],
        'device_scope': manifest['scope']['type'],
        'device_filter': manifest['scope']['filter'],
        'commands': manifest['commands'],
        'script_id': manifest['script_id'],
        'is_config': manifest['is_config'],
        'config_reason': manifest['config_reason'],
        'use_admin_creds': manifest['use_admin_creds'],
        'enabled': 1 if manifest['enabled'] else 0,
        'status': 'approved' if manifest['enabled'] else 'disabled',
        'approved_by': str(approval.get('approver_username') or approval.get('approver') or ''),
        'approved_at': now,
        'script_sha256': manifest.get('script_sha256', ''),
        'authorization_mode': 'snapshot',
        'updated_by': _actor_name(user),
        'updated_at': now,
    }
    with engine_connection() as conn:
        current = _load_row(conn, job_id)
        new_row = {**current, **updates, 'authorization_grant': manifest.get('authorization_grant')}
        execution_manifest = _auth().execution_snapshot(conn, new_row)
        execution_hash = _auth().manifest_hash(execution_manifest)
        updates['authorization_manifest_hash'] = execution_hash
        set_clause = ', '.join(f'{key} = ?' for key in updates)
        conn.execute(
            f'UPDATE scheduled_jobs SET {set_clause} WHERE id = ?',
            tuple(list(updates.values()) + [job_id]),
        )
        grant = _auth().create_authorization_grant(
            conn,
            job_id=job_id,
            owner_id=str(current.get('created_by_id') or _actor_id(user)),
            tenant_id=str(current.get('tenant_id') or manifest['tenant_id']),
            manifest=execution_manifest,
            approved_by_id=str(approval.get('approver_id') or ''),
        )
        conn.execute(
            'UPDATE scheduled_jobs SET current_authorization_grant_id = ? WHERE id = ?',
            (grant['grant_id'], job_id),
        )
        conn.commit()
    return {'id': job_id, 'grant': grant}


def toggle_job(job_id, data, user):
    data = data if isinstance(data, dict) else {}
    enabled = bool(data.get('enabled', True))
    operation = 'ENABLE' if enabled else 'DISABLE'
    manifest = build_manifest(data, user=user, operation=operation, job_id=job_id)
    approval_type = _auth().scheduled_job_approval_type(manifest)
    approval = _consume(data, user, manifest=manifest, approval_type=approval_type)
    now = _now_text()
    with engine_connection() as conn:
        current = _load_row(conn, job_id)
        if enabled:
            grant = _auth().load_job_authorization_grant(conn, current)
            if not grant or grant.get('status') != 'active':
                raise ScheduleConflict('作业授权已撤销、到期或用尽，请编辑作业并重新审批')
        conn.execute(
            """UPDATE scheduled_jobs
                  SET enabled = ?, status = ?, updated_at = ?, updated_by = ?,
                      approved_by = ?, approved_at = ?
                WHERE id = ?""",
            (
                1 if enabled else 0,
                'approved' if enabled else 'disabled',
                now,
                _actor_name(user),
                str(approval.get('approver_username') or approval.get('approver') or ''),
                now,
                job_id,
            ),
        )
        if not enabled and current.get('current_authorization_grant_id'):
            conn.execute(
                "UPDATE scheduled_job_authorization_grants SET status = 'revoked', revoked_at = NOW() "
                "WHERE grant_id = ? AND status = 'active'",
                (str(current.get('current_authorization_grant_id')),),
            )
        conn.commit()
    return {'id': job_id, 'enabled': enabled, 'status': 'approved' if enabled else 'disabled'}


def delete_job(job_id, data, user):
    data = data if isinstance(data, dict) else {}
    manifest = build_manifest(data, user=user, operation='DELETE', job_id=job_id)
    approval_type = _auth().scheduled_job_approval_type(manifest)
    _consume(data, user, manifest=manifest, approval_type=approval_type)
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    with engine_connection() as conn:
        current = _load_row(conn, job_id)
        conn.execute(
            """UPDATE scheduled_jobs
                  SET enabled = 0, status = 'deleted', deleted_at = NOW(),
                      updated_at = ?, updated_by = ?
                WHERE id = ?""",
            (now, _actor_name(user), job_id),
        )
        if current.get('current_authorization_grant_id'):
            conn.execute(
                "UPDATE scheduled_job_authorization_grants SET status = 'revoked', revoked_at = NOW() "
                "WHERE grant_id = ? AND status = 'active'",
                (str(current.get('current_authorization_grant_id')),),
            )
        conn.commit()
    return {'id': job_id, 'deleted': True}


def upcoming_runs(*, user, time_range='1d', start_time='', end_time='', query='', page=1, page_size=20):
    now = datetime.now(BEIJING)
    start = _parse_moment(start_time) if start_time else None
    if start is None:
        start = now
    else:
        start = start.astimezone(BEIJING)
    ranges = {
        '1h': timedelta(hours=1),
        '4h': timedelta(hours=4),
        '12h': timedelta(hours=12),
        '1d': timedelta(days=1),
        '3d': timedelta(days=3),
    }
    if time_range == 'custom' and end_time:
        end = _parse_moment(end_time)
        if end is None:
            end = start + timedelta(days=1)
        else:
            end = end.astimezone(BEIJING)
    else:
        end = start + ranges.get(str(time_range or '1d'), timedelta(days=1))
    if end <= start:
        raise ValueError('结束时间必须晚于开始时间')

    clauses, params = _job_conditions(user)
    clauses.append('enabled = 1')
    keyword = str(query or '').strip()
    if keyword:
        clauses.append('LOWER(COALESCE(name, \'\')) LIKE ?')
        params.append(f'%{keyword.lower()}%')
    where = ' AND '.join(clauses)
    with engine_connection() as conn:
        rows = conn.execute(
            f'SELECT * FROM scheduled_jobs WHERE {where}', tuple(params)
        ).fetchall()

    runs = []
    for row in rows:
        job = _format_row(row)
        if job['job_type'] == 'once':
            moment = _parse_moment(job.get('scheduled_at'))
            if moment and start <= moment <= end:
                runs.append({**job, 'job_id': job.get('id'), 'run_at': moment.isoformat()})
            continue
        expression = str(job.get('cron_expr') or '').strip()
        if not expression:
            continue
        try:
            from croniter import croniter

            iterator = croniter(expression, start)
            for _ in range(100):
                moment = iterator.get_next(datetime)
                if moment > end:
                    break
                runs.append({**job, 'job_id': job.get('id'), 'run_at': moment.isoformat()})
        except (ValueError, KeyError):
            continue
    runs.sort(key=lambda item: (item['run_at'], str(item.get('job_id') or '')))
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 100))
    total = len(runs)
    offset = (page - 1) * page_size
    return {
        'items': runs[offset:offset + page_size],
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
        'range': {'start': start.isoformat(), 'end': end.isoformat(), 'time_range': time_range},
    }