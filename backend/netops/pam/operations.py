"""PAM 批量操作与 TACACS 对账。

批量操作复用引擎的 ``pam_batch_operations``：创建时计算爆炸半径并进入
``pending_approval``，执行进度由外部执行器回写；本模块只负责登记、查询
与进度收敛。TACACS 对账把平台动作与外部审计动作比对后落
``pam_tacacs_reconciliations``。
"""
from __future__ import annotations

import json

from netops.core.db import engine_connection

from . import terminal

BATCH_STATES = ('pending_approval', 'approved', 'running', 'completed', 'stopped', 'cancelled')


def _parse_json(value, fallback):
    try:
        parsed = json.loads(value or '')
    except (TypeError, ValueError):
        return fallback
    return parsed if isinstance(parsed, type(fallback)) else fallback


def _batch_row(row):
    item = dict(row)
    item['target_ids'] = _parse_json(item.pop('target_ids_json', '[]'), [])
    item['target_count'] = len(item['target_ids'])
    item['blast_radius'] = _parse_json(item.pop('blast_radius_json', '{}'), {})
    return item


def list_batch_operations(*, tenant_id='', page=1, page_size=20, state=''):
    clauses, params = [], []
    if tenant_id:
        clauses.append('tenant_id = ?')
        params.append(str(tenant_id))
    normalized = str(state or '').strip().lower()
    if normalized:
        if normalized not in BATCH_STATES:
            raise ValueError('批量操作状态无效')
        clauses.append('state = ?')
        params.append(normalized)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    with engine_connection() as conn:
        total = int(conn.execute(
            f'SELECT COUNT(*) FROM pam_batch_operations {where}', tuple(params)
        ).fetchone()[0])
        rows = conn.execute(
            f'SELECT * FROM pam_batch_operations {where} '
            'ORDER BY created_at DESC LIMIT ? OFFSET ?',
            tuple([*params, page_size, max(0, page - 1) * page_size]),
        ).fetchall()
    return {
        'items': [_batch_row(row) for row in rows],
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
    }


def create_batch(*, tenant_id, created_by, payload):
    data = payload if isinstance(payload, dict) else {}
    targets = data.get('target_ids') if isinstance(data.get('target_ids'), list) else []
    from netops.engine.services.pam_audit_service import create_batch_operation

    result = create_batch_operation(
        tenant_id=str(tenant_id or terminal.DEFAULT_TENANT),
        created_by=str(created_by or ''),
        target_ids=[str(item) for item in targets],
        command_risk_score=int(data.get('command_risk_score') or 70),
        asset_criticality=str(data.get('asset_criticality') or 'normal'),
        topology_impact=int(data.get('topology_impact') or 0),
        concurrency=int(data.get('concurrency') or 1),
        canary_count=int(data.get('canary_count') or 1),
        failure_threshold=float(data.get('failure_threshold') or 0.1),
        change_transaction_id=data.get('change_transaction_id') or None,
        scheduled_at=data.get('scheduled_at') or None,
    )
    return result


def update_batch(*, operation_id, tenant_id, completed_count, failed_count):
    from netops.engine.services.pam_audit_service import update_batch_progress

    return update_batch_progress(
        operation_id=operation_id,
        tenant_id=str(tenant_id or terminal.DEFAULT_TENANT),
        completed_count=int(completed_count or 0),
        failed_count=int(failed_count or 0),
    )


def _tacacs_row(row):
    item = dict(row)
    item['matched'] = bool(item.get('matched'))
    item['details'] = _parse_json(item.pop('details_json', '{}'), {})
    return item


def list_tacacs(*, tenant_id='', page=1, page_size=20, matched='', session_id=''):
    clauses, params = [], []
    if tenant_id:
        clauses.append('tenant_id = ?')
        params.append(str(tenant_id))
    normalized = str(matched or '').strip().lower()
    if normalized in {'true', '1', 'matched'}:
        clauses.append('matched = 1')
    elif normalized in {'false', '0', 'mismatch'}:
        clauses.append('matched = 0')
    elif normalized:
        raise ValueError('对账结果筛选无效')
    if session_id:
        clauses.append('session_id = ?')
        params.append(str(session_id))
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    with engine_connection() as conn:
        total = int(conn.execute(
            f'SELECT COUNT(*) FROM pam_tacacs_reconciliations {where}', tuple(params)
        ).fetchone()[0])
        mismatched = int(conn.execute(
            f'SELECT COUNT(*) FROM pam_tacacs_reconciliations {where}'
            f"{' AND' if where else ' WHERE'} matched = 0",
            tuple(params),
        ).fetchone()[0])
        rows = conn.execute(
            f'SELECT * FROM pam_tacacs_reconciliations {where} '
            'ORDER BY created_at DESC LIMIT ? OFFSET ?',
            tuple([*params, page_size, max(0, page - 1) * page_size]),
        ).fetchall()
    return {
        'items': [_tacacs_row(row) for row in rows],
        'total': total,
        'mismatched': mismatched,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
    }


def reconcile_tacacs(*, tenant_id, payload):
    data = payload if isinstance(payload, dict) else {}
    nexora_action = str(data.get('nexora_action') or '').strip()
    external_action = str(data.get('external_action') or '').strip()
    if not nexora_action or not external_action:
        raise ValueError('请填写平台动作与外部审计动作')
    metadata = data.get('metadata') if isinstance(data.get('metadata'), dict) else {}
    from netops.engine.services.pam_audit_service import reconcile_tacacs_event

    return reconcile_tacacs_event(
        tenant_id=str(tenant_id or terminal.DEFAULT_TENANT),
        session_id=data.get('session_id') or None,
        command_event_id=data.get('command_event_id') or None,
        nexora_action=nexora_action,
        external_action=external_action,
        metadata=metadata,
    )
