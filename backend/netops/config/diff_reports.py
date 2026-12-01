"""配置 Diff 报告与审批流。

报告生成时冻结一次结构化 Diff 分析结果，存放在 ``config_diff_reports``。
报告默认 ``pending``，必须由生成人以外的拥有 manage 权限的用户审批通过后，
才可作为变更依据导出；驳回的报告需重新生成。

这里只读写已存在的报告与 ``summary_json``，不重新读取快照，保证审批与
导出看到的都是生成时的同一份分析结果。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

from . import diff_service

APPROVAL_STATUSES = ('pending', 'approved', 'rejected')
EXPORT_FORMATS = ('markdown', 'html', 'json')
DEFAULT_EXPIRES_DAYS = 30
MAX_NOTE_CHARS = 1000


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _is_expired(row, now=None):
    expires = _parse_time(row.get('expires_at'))
    if expires is None:
        return False
    return (now or datetime.now(timezone.utc)) > expires


def _parse_summary(raw):
    if isinstance(raw, dict):
        return raw
    try:
        data = json.loads(raw or '{}')
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _load_report(conn, report_id):
    report_id = str(report_id or '').strip()
    if not report_id:
        raise ValueError('report_id 不能为空')
    row = conn.execute(
        'SELECT * FROM config_diff_reports WHERE id = ?', (report_id,),
    ).fetchone()
    if not row:
        raise LookupError('Diff 报告不存在')
    return dict(row)


def _expires_at(payload):
    try:
        days = int(payload.get('expires_in_days') or DEFAULT_EXPIRES_DAYS)
    except (TypeError, ValueError):
        raise ValueError('expires_in_days 必须是整数') from None
    if days < 1 or days > 365:
        raise ValueError('expires_in_days 需在 1 到 365 之间')
    return (
        datetime.now(timezone.utc) + timedelta(days=days)
    ).replace(microsecond=0).isoformat()


def serialize_report(row, *, include_analysis=False):
    summary = _parse_summary(row.get('summary_json'))
    analysis = summary.get('analysis')
    if not isinstance(analysis, dict):
        analysis = {}
    summary_metrics = summary.get('summary')
    if not isinstance(summary_metrics, dict):
        summary_metrics = analysis.get('summary')
    if not isinstance(summary_metrics, dict):
        summary_metrics = {}
    device = summary.get('device')
    if not isinstance(device, dict):
        device = analysis.get('device') if isinstance(analysis.get('device'), dict) else {}
    compliance = summary.get('compliance')
    if not isinstance(compliance, dict):
        compliance = analysis.get('compliance') if isinstance(analysis.get('compliance'), dict) else {}
    approval_status = row.get('approval_status') or 'pending'
    item = {
        'id': row.get('id'),
        'device_id': row.get('device_id'),
        'snapshot_a_id': row.get('snapshot_a_id'),
        'snapshot_b_id': row.get('snapshot_b_id'),
        'report_type': row.get('report_type') or 'risk',
        'status': row.get('status') or 'ready',
        'mode': summary.get('mode') or 'normalized',
        'device': device,
        'snapshot_a': summary.get('snapshot_a') or analysis.get('snapshot_a') or {},
        'snapshot_b': summary.get('snapshot_b') or analysis.get('snapshot_b') or {},
        'summary': summary_metrics,
        'compliance': compliance,
        'has_changes': bool(
            summary.get('has_changes', analysis.get('has_changes', False))
        ),
        'high_risk_changes': int(summary_metrics.get('high_risk_changes') or 0),
        'generated_by': row.get('generated_by') or '',
        'generated_at': row.get('generated_at') or '',
        'expires_at': row.get('expires_at') or '',
        'expired': _is_expired(row),
        'approval_status': approval_status,
        'approval_note': row.get('approval_note') or '',
        'approved_by': row.get('approved_by') or '',
        'approved_at': row.get('approved_at') or '',
        'rejected_by': row.get('rejected_by') or '',
        'rejected_at': row.get('rejected_at') or '',
        'rejected_reason': row.get('rejected_reason') or '',
        'change_basis_eligible': approval_status == 'approved' and not _is_expired(row),
    }
    if include_analysis:
        item['analysis'] = analysis
    return item


def generate_report(conn, payload, actor=''):
    payload = payload or {}
    device_id = str(payload.get('device_id') or '').strip()
    snapshot_a_id = str(payload.get('snapshot_a_id') or '').strip()
    snapshot_b_id = str(payload.get('snapshot_b_id') or '').strip()
    if not device_id:
        raise ValueError('device_id 不能为空')
    if not snapshot_a_id or not snapshot_b_id:
        raise ValueError('A/B 快照不能为空')
    if snapshot_a_id == snapshot_b_id:
        raise ValueError('A/B 不能选择同一份快照')
    mode = str(payload.get('mode') or 'normalized')
    if mode not in {'normalized', 'raw'}:
        raise ValueError('mode 只能是 normalized 或 raw')
    report_type = str(payload.get('report_type') or 'risk').strip() or 'risk'
    expires_at = _expires_at(payload)

    result = diff_service.analyze(
        conn, device_id, snapshot_a_id, snapshot_b_id, mode=mode,
    )
    summary_json = json.dumps({
        'mode': mode,
        'device': result.get('device') or {},
        'snapshot_a': result.get('snapshot_a') or {},
        'snapshot_b': result.get('snapshot_b') or {},
        'summary': result.get('summary') or {},
        'compliance': result.get('compliance') or {},
        'has_changes': bool(result.get('has_changes')),
        'analysis': result,
    }, ensure_ascii=False)

    report_id = f'diff-report-{uuid.uuid4().hex[:16]}'
    generated_at = _now()
    conn.execute(
        '''
        INSERT INTO config_diff_reports (
            id, device_id, snapshot_a_id, snapshot_b_id, report_type,
            summary_json, status, generated_by, generated_at, expires_at,
            approval_status, approval_note, approved_by, approved_at,
            rejected_by, rejected_at, rejected_reason
        ) VALUES (?, ?, ?, ?, ?, ?, 'ready', ?, ?, ?, 'pending', '', '', '', '', '', '')
        ''',
        (
            report_id, device_id, snapshot_a_id, snapshot_b_id, report_type,
            summary_json, actor, generated_at, expires_at,
        ),
    )
    conn.commit()
    row = _load_report(conn, report_id)
    return serialize_report(row)


def list_reports(conn, params=None, page=1, page_size=20):
    params = params or {}
    clauses = []
    args = []
    device_id = str(params.get('device_id') or '').strip()
    if device_id:
        clauses.append('device_id = ?')
        args.append(device_id)
    approval_status = str(params.get('approval_status') or '').strip()
    if approval_status and approval_status not in APPROVAL_STATUSES:
        raise ValueError('approval_status 只能是 pending、approved 或 rejected')
    report_type = str(params.get('report_type') or '').strip()
    if report_type:
        clauses.append('report_type = ?')
        args.append(report_type)
    generated_by = str(params.get('generated_by') or '').strip()
    if generated_by:
        clauses.append('generated_by = ?')
        args.append(generated_by)

    # 统计不受当前审批状态筛选影响，避免切到某一状态后其他状态显示为 0。
    stats_where = f" WHERE {' AND '.join(clauses)}" if clauses else ''
    stats = {key: 0 for key in APPROVAL_STATUSES}
    stat_rows = conn.execute(
        f'''
        SELECT approval_status, COUNT(*) AS total
        FROM config_diff_reports{stats_where}
        GROUP BY approval_status
        ''',
        tuple(args),
    ).fetchall()
    for row in stat_rows:
        key = (row.get('approval_status') or 'pending')
        if key in stats:
            stats[key] = int(row.get('total') or 0)

    if approval_status:
        clauses.append('approval_status = ?')
        args.append(approval_status)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ''

    count_row = conn.execute(
        f'SELECT COUNT(*) AS total FROM config_diff_reports{where}', tuple(args),
    ).fetchone()
    total = int((count_row or {}).get('total') or 0)

    page = max(int(page or 1), 1)
    page_size = min(max(int(page_size or 20), 1), 200)
    rows = conn.execute(
        f'''
        SELECT * FROM config_diff_reports{where}
        ORDER BY generated_at DESC, id DESC
        LIMIT ? OFFSET ?
        ''',
        tuple(args) + (page_size, (page - 1) * page_size),
    ).fetchall()
    items = [serialize_report(dict(row)) for row in rows]
    return {'items': items, 'total': total, 'stats': stats}


def get_report(conn, report_id):
    return serialize_report(_load_report(conn, report_id), include_analysis=True)


def _ensure_pending(row):
    approval_status = row.get('approval_status') or 'pending'
    if approval_status == 'approved':
        raise ValueError('报告已审批通过，不能重复审批')
    if approval_status == 'rejected':
        raise ValueError('报告已驳回，请重新生成报告后再提交审批')
    if _is_expired(row):
        raise ValueError('报告已过期，请重新生成报告')


def _ensure_not_generator(row, actor):
    generator = row.get('generated_by') or ''
    if actor and generator and actor == generator:
        raise ValueError('审批人不能是报告生成人')


def approve_report(conn, report_id, actor='', note=''):
    row = _load_report(conn, report_id)
    _ensure_pending(row)
    _ensure_not_generator(row, actor)
    note = str(note or '').strip()[:MAX_NOTE_CHARS]
    approved_at = _now()
    conn.execute(
        '''
        UPDATE config_diff_reports
        SET approval_status = 'approved', approval_note = ?,
            approved_by = ?, approved_at = ?,
            rejected_by = '', rejected_at = '', rejected_reason = ''
        WHERE id = ?
        ''',
        (note, actor, approved_at, row['id']),
    )
    conn.commit()
    row.update({
        'approval_status': 'approved',
        'approval_note': note,
        'approved_by': actor,
        'approved_at': approved_at,
        'rejected_by': '',
        'rejected_at': '',
        'rejected_reason': '',
    })
    return serialize_report(row)


def reject_report(conn, report_id, actor='', reason=''):
    reason = str(reason or '').strip()
    if not reason:
        raise ValueError('驳回报告必须填写原因')
    row = _load_report(conn, report_id)
    _ensure_pending(row)
    _ensure_not_generator(row, actor)
    reason = reason[:MAX_NOTE_CHARS]
    rejected_at = _now()
    conn.execute(
        '''
        UPDATE config_diff_reports
        SET approval_status = 'rejected', rejected_reason = ?,
            rejected_by = ?, rejected_at = ?,
            approved_by = '', approved_at = '', approval_note = ''
        WHERE id = ?
        ''',
        (reason, actor, rejected_at, row['id']),
    )
    conn.commit()
    row.update({
        'approval_status': 'rejected',
        'rejected_reason': reason,
        'rejected_by': actor,
        'rejected_at': rejected_at,
        'approved_by': '',
        'approved_at': '',
        'approval_note': '',
    })
    return serialize_report(row)


def export_report(conn, report_id, fmt='markdown'):
    fmt = str(fmt or 'markdown').lower()
    if fmt not in EXPORT_FORMATS:
        raise ValueError('fmt 只能是 markdown、html 或 json')
    row = _load_report(conn, report_id)
    if row.get('approval_status') != 'approved':
        raise ValueError('报告尚未审批通过，不能作为变更依据导出')
    if _is_expired(row):
        raise ValueError('报告已过期，请重新生成报告')
    analysis = _parse_summary(row.get('summary_json')).get('analysis')
    if not isinstance(analysis, dict) or not analysis:
        raise ValueError('报告缺少分析内容，请重新生成')
    generated = _parse_time(row.get('generated_at'))
    timestamp = generated.strftime('%Y%m%d_%H%M%S') if generated else None
    return diff_service.format_report(
        analysis, fmt, timestamp=timestamp, prefix=str(row['id']),
    )
