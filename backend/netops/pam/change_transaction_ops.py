"""PAM 变更事务与回滚检查点。

对齐引擎 ``pam_audit_service`` 的变更事务、回滚检查点与检查点健康校验：
创建动作直接复用引擎函数（引擎负责落库与提交），本模块只做入参收敛、
租户固定、事务存在性与归属校验；列表与详情从 ``pam_change_transactions``
与 ``pam_rollback_checkpoints`` 只读查询并按白名单投影，不返回其他租户
或非展示字段。
"""
from __future__ import annotations

import json

TENANT_ID = 'tenant-default'
RISK_LEVELS = ('L1', 'L2', 'L3', 'L4')
CHECKPOINT_TYPES = ('pre_change', 'post_change', 'health_check')
HEALTH_STATES = ('UP', 'DEGRADED', 'DOWN', 'UNKNOWN')
MAX_ID = 128
MAX_TEXT = 200
MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20

TRANSACTION_FIELDS = (
    'id',
    'session_id',
    'device_id',
    'ticket_id',
    'state',
    'risk_level',
    'created_by',
    'target_type',
    'target_name',
    'config_diff_id',
    'verification_state',
    'rollback_state',
    'commit_model',
    'created_at',
    'updated_at',
)
CHECKPOINT_FIELDS = (
    'id',
    'change_transaction_id',
    'device_id',
    'checkpoint_type',
    'snapshot_id',
    'health_state',
    'verification_state',
    'rollback_state',
    'created_at',
    'updated_at',
)


def _service():
    from netops.engine.services import pam_audit_service

    return pam_audit_service


def _row(row):
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _loads(value, fallback):
    if isinstance(value, (dict, list)):
        return value
    try:
        parsed = json.loads(value or '')
    except (TypeError, ValueError):
        return fallback
    return parsed if isinstance(parsed, type(fallback)) else fallback


def _text(value, limit, label, *, required=False):
    text = str(value or '').strip()
    if required and not text:
        raise ValueError(f'{label}不能为空。')
    if len(text) > limit:
        raise ValueError(f'{label}不能超过 {limit} 个字符。')
    return text


def _object(value, label):
    if value in (None, ''):
        return {}
    if not isinstance(value, dict):
        raise ValueError(f'{label}必须是 JSON 对象。')
    return value


def _risk_level(value):
    level = str(value or 'L3').strip().upper()
    if level not in RISK_LEVELS:
        raise ValueError('风险等级只接受 L1、L2、L3 或 L4。')
    return level


def _checkpoint_type(value):
    kind = str(value or 'pre_change').strip().lower()
    if kind not in CHECKPOINT_TYPES:
        raise ValueError('检查点类型只接受 pre_change、post_change 或 health_check。')
    return kind


def _health_state(value):
    state = str(value or 'UNKNOWN').strip().upper()
    if state not in HEALTH_STATES:
        raise ValueError('健康状态只接受 UP、DEGRADED、DOWN 或 UNKNOWN。')
    return state


def _passed(value):
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _project_transaction(row, *, include_plan=False):
    item = _row(row)
    payload = {key: item.get(key) for key in TRANSACTION_FIELDS}
    payload['id'] = str(payload.get('id') or '')
    payload['risk_level'] = str(payload.get('risk_level') or 'L3')
    payload['state'] = str(payload.get('state') or 'draft')
    if include_plan:
        payload['diff'] = _loads(
            item.get('diff_json') if 'diff_json' in item else item.get('diff'), {},
        )
        payload['rollback_plan'] = _loads(
            item.get('rollback_plan_json')
            if 'rollback_plan_json' in item else item.get('rollback_plan'),
            {},
        )
    return payload


def _project_checkpoint(row):
    item = _row(row)
    payload = {key: item.get(key) for key in CHECKPOINT_FIELDS}
    payload['id'] = str(payload.get('id') or '')
    payload['details'] = _loads(
        item.get('details_json') if 'details_json' in item else item.get('details'), {},
    )
    return payload


def create_transaction(payload, username):
    """创建草稿态变更事务；返回引擎结果中的展示字段。"""
    data = payload if isinstance(payload, dict) else {}
    result = _service().create_change_transaction(
        tenant_id=TENANT_ID,
        session_id=_text(data.get('session_id'), MAX_ID, '会话 ID') or None,
        device_id=_text(data.get('device_id'), MAX_ID, '设备 ID') or None,
        created_by=_text(username, MAX_ID, '创建人', required=True),
        ticket_id=_text(data.get('ticket_id'), MAX_ID, '工单号') or None,
        risk_level=_risk_level(data.get('risk_level')),
        diff=_object(data.get('diff'), '变更说明'),
        rollback_plan=_object(data.get('rollback_plan'), '回滚计划'),
        target_type=_text(data.get('target_type'), MAX_TEXT, '目标类型') or 'device',
        target_name=_text(data.get('target_name'), MAX_TEXT, '目标名称'),
        config_diff_id=_text(data.get('config_diff_id'), MAX_ID, '配置 Diff ID') or None,
        commit_model=_text(data.get('commit_model'), 40, '提交模型') or 'direct',
    )
    return _project_transaction(result, include_plan=True)


def load_transaction(conn, transaction_id):
    """事务详情：展示字段 + 检查点列表；不存在抛 ``LookupError``。"""
    transaction_id = str(transaction_id or '').strip()
    row = conn.execute(
        'SELECT * FROM pam_change_transactions WHERE id = ? AND tenant_id = ?',
        (transaction_id, TENANT_ID),
    ).fetchone()
    if not row:
        raise LookupError('变更事务不存在。')
    payload = _project_transaction(row, include_plan=True)
    checkpoints = conn.execute(
        'SELECT * FROM pam_rollback_checkpoints '
        'WHERE change_transaction_id = ? AND tenant_id = ? ORDER BY created_at ASC',
        (transaction_id, TENANT_ID),
    ).fetchall()
    payload['checkpoints'] = [_project_checkpoint(item) for item in checkpoints or []]
    return payload


def list_transactions(conn, params):
    """变更事务分页列表；按创建时间倒序，支持状态/设备/会话/关键词。"""
    params = params if hasattr(params, 'get') else {}
    try:
        page = max(1, int(params.get('page') or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(params.get('page_size') or DEFAULT_PAGE_SIZE)
    except (TypeError, ValueError):
        page_size = DEFAULT_PAGE_SIZE
    page_size = max(1, min(page_size, MAX_PAGE_SIZE))

    clauses = ['tenant_id = ?']
    args = [TENANT_ID]
    for key in ('state', 'device_id', 'session_id'):
        value = _text(params.get(key), MAX_ID, key)
        if value:
            clauses.append(f'{key} = ?')
            args.append(value)
    keyword = _text(params.get('keyword') or params.get('q'), MAX_TEXT, '关键词')
    if keyword:
        clauses.append(
            '(LOWER(ticket_id) LIKE ? OR LOWER(target_name) LIKE ? OR LOWER(created_by) LIKE ?)'
        )
        pattern = f'%{keyword.lower()}%'
        args.extend([pattern, pattern, pattern])
    where = ' AND '.join(clauses)
    total = conn.execute(
        f'SELECT COUNT(*) AS cnt FROM pam_change_transactions WHERE {where}',
        tuple(args),
    ).fetchone()
    total_value = _row(total).get('cnt') if total is not None else 0
    try:
        total_value = int(total_value or 0)
    except (TypeError, ValueError):
        total_value = 0
    rows = conn.execute(
        'SELECT * FROM pam_change_transactions '
        f'WHERE {where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?',
        tuple(args) + (page_size, (page - 1) * page_size),
    ).fetchall()
    return {
        'items': [_project_transaction(item) for item in rows or []],
        'total': total_value,
        'page': page,
        'page_size': page_size,
    }


def create_checkpoint(conn, transaction_id, payload):
    """为事务新增回滚检查点；事务不存在抛 ``LookupError``。"""
    transaction_id = str(transaction_id or '').strip()
    exists = conn.execute(
        'SELECT id FROM pam_change_transactions WHERE id = ? AND tenant_id = ?',
        (transaction_id, TENANT_ID),
    ).fetchone()
    if not exists:
        raise LookupError('变更事务不存在。')
    data = payload if isinstance(payload, dict) else {}
    return _project_checkpoint(_service().create_rollback_checkpoint(
        tenant_id=TENANT_ID,
        change_transaction_id=transaction_id,
        device_id=_text(data.get('device_id'), MAX_ID, '设备 ID') or None,
        checkpoint_type=_checkpoint_type(data.get('checkpoint_type')),
        snapshot_id=_text(data.get('snapshot_id'), MAX_ID, '快照 ID') or None,
        details=_object(data.get('details'), '检查点说明'),
    ))


def verify_checkpoint(conn, transaction_id, checkpoint_id, payload):
    """校验检查点健康状态；检查点不属于该事务时抛 ``LookupError``。"""
    transaction_id = str(transaction_id or '').strip()
    checkpoint_id = str(checkpoint_id or '').strip()
    row = conn.execute(
        'SELECT id FROM pam_rollback_checkpoints '
        'WHERE id = ? AND change_transaction_id = ? AND tenant_id = ?',
        (checkpoint_id, transaction_id, TENANT_ID),
    ).fetchone()
    if not row:
        raise LookupError('回滚检查点不存在或不属于该变更事务。')
    data = payload if isinstance(payload, dict) else {}
    return _service().verify_rollback_checkpoint(
        checkpoint_id=checkpoint_id,
        tenant_id=TENANT_ID,
        health_state=_health_state(data.get('health_state')),
        passed=_passed(data.get('passed')),
        details=_object(data.get('details'), '校验说明'),
    )
