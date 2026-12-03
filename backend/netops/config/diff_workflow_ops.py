"""配置 Diff 人工确认、来源关联与变更验证工作流。

数据落在引擎库 ``config_diff_confirmations``、``config_diff_source_links``
与 ``config_change_validation_workflows``（NEXORA 基线 schema，无需本仓库
迁移）。本层只做参数收敛、设备/快照对存在性校验、白名单投影与提交；
差异预演复用 ``diff_service.analyze``，不重复实现 Diff 规则。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

MAX_ID = 120
MAX_NOTE = 2000
MAX_LABEL = 240
MIN_LIMIT = 1
MAX_LIMIT = 200
DEFAULT_LIMIT = 50

STAGES = (
    'precheck', 'dry_run', 'approval', 'executing',
    'postcheck', 'rollback', 'closed',
)
CONFIRM_STATUSES = ('confirmed', 'expected', 'accepted_risk', 'false_positive')
SOURCE_TYPES = ('change_order', 'automation_task', 'audit_event', 'external_ticket')
WORKFLOW_FIELDS = (
    'id',
    'change_order_id',
    'device_id',
    'before_snapshot_id',
    'expected_snapshot_id',
    'after_snapshot_id',
    'stage',
    'requires_mfa',
    'approved_by',
    'executed_by',
    'status',
    'created_at',
    'updated_at',
)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _row(row) -> dict[str, Any]:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _text(value: Any, limit: int) -> str:
    return str(value or '').strip()[:limit]


def _require(value: Any, label: str, limit: int = MAX_ID) -> str:
    text = _text(value, limit)
    if not text:
        raise ValueError(f'{label}不能为空。')
    return text


def _choice(value: Any, label: str, choices, default: str) -> str:
    text = _text(value, 40).lower() or default
    if text not in choices:
        raise ValueError(f'{label}只接受 ' + '、'.join(choices) + '。')
    return text


def _loads(value: Any, fallback):
    if isinstance(value, (dict, list)):
        return value
    try:
        parsed = json.loads(value or '')
    except (TypeError, ValueError):
        return fallback
    return parsed if isinstance(parsed, type(fallback)) else fallback


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _assert_device(conn, device_id: str) -> None:
    row = conn.execute(
        'SELECT id FROM devices WHERE id = ?', (device_id,),
    ).fetchone()
    if not row:
        raise LookupError('设备不存在。')


def _assert_pair(conn, device_id: str, snapshot_a_id: str, snapshot_b_id: str) -> None:
    if snapshot_a_id == snapshot_b_id:
        raise ValueError('A/B 不能选择同一份快照。')
    rows = conn.execute(
        'SELECT id FROM config_snapshots WHERE device_id = ? AND id IN (?, ?)',
        (device_id, snapshot_a_id, snapshot_b_id),
    ).fetchall()
    ids = {_row(item).get('id') or (item[0] if not hasattr(item, 'keys') else None)
           for item in rows or []}
    if snapshot_a_id not in ids or snapshot_b_id not in ids:
        raise LookupError('A/B 快照不存在或不属于该设备。')


def _workflow(row) -> dict[str, Any]:
    item = _row(row)
    payload = {key: item.get(key) for key in WORKFLOW_FIELDS}
    payload['id'] = _text(payload.get('id'), MAX_ID)
    payload['requires_mfa'] = bool(payload.get('requires_mfa'))
    payload['dry_run'] = _loads(item.get('dry_run_result_json'), {})
    payload['risk_summary'] = _loads(item.get('risk_summary_json'), {})
    payload['precheck_result'] = _loads(item.get('precheck_result_json'), {})
    payload['postcheck_result'] = _loads(item.get('postcheck_result_json'), {})
    payload['rollback_plan'] = _loads(item.get('rollback_plan_json'), {})
    return payload


def list_workflows(conn, params=None) -> dict[str, Any]:
    """变更验证工作流列表；可按设备过滤并按更新时间倒序。"""
    params = params if hasattr(params, 'get') else {}
    device_id = _text(params.get('device_id'), MAX_ID)
    try:
        limit = int(params.get('limit') or DEFAULT_LIMIT)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是整数。') from None
    limit = max(MIN_LIMIT, min(limit, MAX_LIMIT))
    if device_id:
        rows = conn.execute(
            'SELECT * FROM config_change_validation_workflows '
            'WHERE device_id = ? ORDER BY updated_at DESC LIMIT ?',
            (device_id, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            'SELECT * FROM config_change_validation_workflows '
            'ORDER BY updated_at DESC LIMIT ?',
            (limit,),
        ).fetchall()
    items = [_workflow(row) for row in rows or []]
    return {'items': items, 'total': len(items)}


def create_workflow(conn, payload=None, actor='') -> dict[str, Any]:
    """创建变更验证工作流；可选先做一次 A/B 差异预演。"""
    data = payload if isinstance(payload, dict) else {}
    device_id = _require(data.get('device_id'), '设备 ID')
    stage = _choice(data.get('stage'), '阶段', STAGES, 'precheck')
    change_order_id = _text(data.get('change_order_id'), MAX_ID)
    before_id = _text(data.get('before_snapshot_id'), MAX_ID)
    expected_id = _text(data.get('expected_snapshot_id'), MAX_ID)
    after_id = _text(data.get('after_snapshot_id'), MAX_ID)
    note = _text(data.get('note'), MAX_NOTE)
    dry_run = _bool(data.get('dry_run', True))
    _assert_device(conn, device_id)

    dry_run_result: dict[str, Any] = {}
    risk_summary: dict[str, Any] = {}
    if dry_run and before_id and expected_id:
        from . import diff_service

        analysis = diff_service.analyze(
            conn, device_id, before_id, expected_id, mode='normalized',
            force_refresh=False,
        )
        summary = analysis.get('summary') or {}
        dry_run_result = {
            'has_changes': bool(analysis.get('has_changes')),
            'changed_objects': int(summary.get('changed_objects') or 0),
            'unified_diff_lines': len(analysis.get('unified_diff') or []),
            'requires_mfa': bool(analysis.get('requires_mfa')),
        }
        risk_summary = summary.get('risk_counts') or {}

    workflow_id = str(uuid.uuid4())
    now = _now()
    conn.execute(
        '''
        INSERT INTO config_change_validation_workflows (
            id, change_order_id, device_id, before_snapshot_id,
            expected_snapshot_id, after_snapshot_id, stage,
            dry_run_result_json, risk_summary_json, precheck_result_json,
            postcheck_result_json, rollback_plan_json, requires_mfa,
            approved_by, executed_by, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', '{}', 1, '', ?, ?, ?, ?)
        ''',
        (
            workflow_id, change_order_id, device_id, before_id,
            expected_id, after_id, stage,
            json.dumps(dry_run_result, ensure_ascii=False),
            json.dumps(risk_summary, ensure_ascii=False),
            json.dumps({'note': note}, ensure_ascii=False),
            _text(actor, MAX_ID), stage, now, now,
        ),
    )
    conn.commit()
    return {
        'id': workflow_id,
        'success': True,
        'stage': stage,
        'dry_run': dry_run_result,
        'risk_summary': risk_summary,
    }


def confirm(conn, payload=None, actor='') -> dict[str, Any]:
    """记录一次人工差异确认（确认 / 预期内 / 接受风险 / 误报）。"""
    data = payload if isinstance(payload, dict) else {}
    device_id = _require(data.get('device_id'), '设备 ID')
    snapshot_a_id = _require(data.get('snapshot_a_id'), 'A 快照 ID')
    snapshot_b_id = _require(data.get('snapshot_b_id'), 'B 快照 ID')
    status = _choice(data.get('status'), '确认状态', CONFIRM_STATUSES, 'confirmed')
    note = _text(data.get('note'), MAX_NOTE)
    _assert_device(conn, device_id)
    _assert_pair(conn, device_id, snapshot_a_id, snapshot_b_id)
    confirmation_id = str(uuid.uuid4())
    now = _now()
    conn.execute(
        '''
        INSERT INTO config_diff_confirmations (
            id, device_id, snapshot_a_id, snapshot_b_id, status, note,
            confirmed_by, confirmed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            confirmation_id, device_id, snapshot_a_id, snapshot_b_id,
            status, note, _text(actor, MAX_ID), now,
        ),
    )
    conn.commit()
    return {
        'id': confirmation_id,
        'success': True,
        'status': status,
        'confirmed_at': now,
    }


def link_source(conn, payload=None, actor='') -> dict[str, Any]:
    """把差异关联到工单/自动化任务/审计事件，并清除该对的 Diff 缓存。"""
    data = payload if isinstance(payload, dict) else {}
    device_id = _require(data.get('device_id'), '设备 ID')
    snapshot_a_id = _require(data.get('snapshot_a_id'), 'A 快照 ID')
    snapshot_b_id = _require(data.get('snapshot_b_id'), 'B 快照 ID')
    source_type = _choice(
        data.get('source_type'), '来源类型', SOURCE_TYPES, 'external_ticket',
    )
    source_id = _require(data.get('source_id'), '来源 ID')
    source_label = _text(data.get('source_label'), MAX_LABEL)
    _assert_device(conn, device_id)
    _assert_pair(conn, device_id, snapshot_a_id, snapshot_b_id)
    link_id = str(uuid.uuid4())
    now = _now()
    conn.execute(
        '''
        INSERT INTO config_diff_source_links (
            id, device_id, snapshot_a_id, snapshot_b_id, source_type,
            source_id, source_label, linked_by, linked_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            link_id, device_id, snapshot_a_id, snapshot_b_id, source_type,
            source_id, source_label, _text(actor, MAX_ID), now,
        ),
    )
    conn.execute(
        'DELETE FROM config_diff_cache '
        'WHERE device_id = ? AND snapshot_a_id = ? AND snapshot_b_id = ?',
        (device_id, snapshot_a_id, snapshot_b_id),
    )
    conn.commit()
    return {'id': link_id, 'success': True, 'source_type': source_type}
