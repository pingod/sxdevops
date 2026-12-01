"""对账动作列表与忽略规则的 Django 侧持久化。

引擎已有发现、动作申请/审批与拒绝流程；本模块补充动作查询分页，以及
``reconciliation_ignore_rules`` 表的 CRUD 与发现匹配。忽略规则只影响展示
标注，不修改引擎发现本身的生成与状态。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

RULE_STATUSES = ('active', 'disabled')
RULE_CREATE_FIELDS = (
    'finding_type', 'target_type', 'target_id', 'site_id', 'tenant_id', 'reason',
)
RULE_UPDATE_FIELDS = ('reason', 'status')
MAX_PAGE_SIZE = 200


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _load(value) -> dict:
    try:
        parsed = json.loads(value or '{}')
        return parsed if isinstance(parsed, dict) else {'value': parsed}
    except Exception:  # noqa: BLE001 - 历史数据可能不是 JSON
        return {}


def _int_param(value, default, minimum, maximum):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(parsed, maximum))


def _page_params(page, page_size):
    return (
        _int_param(page, 1, 1, 1_000_000),
        _int_param(page_size, 50, 1, MAX_PAGE_SIZE),
    )


def list_actions(conn, *, status='all', finding_id='', page=1, page_size=50):
    page, page_size = _page_params(page, page_size)
    clauses, params = [], []
    if status and status != 'all':
        clauses.append('a.status = ?')
        params.append(status)
    if finding_id:
        clauses.append('a.finding_id = ?')
        params.append(finding_id)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    total_row = conn.execute(
        f'SELECT COUNT(*) AS total FROM reconciliation_actions a {where}',
        tuple(params),
    ).fetchone()
    total = int(total_row['total'] or 0) if total_row else 0
    rows = conn.execute(
        f'''SELECT a.*, f.finding_type, f.risk_level, f.target_type, f.target_id,
                   f.status AS finding_status
              FROM reconciliation_actions a
              LEFT JOIN reconciliation_findings f ON f.id = a.finding_id
              {where}
             ORDER BY a.created_at DESC, a.id DESC
             LIMIT ? OFFSET ?''',
        tuple([*params, page_size, (page - 1) * page_size]),
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item['payload'] = _load(item.pop('payload_json', '{}'))
        item['result'] = _load(item.pop('result_json', '{}'))
        items.append(item)
    return {'items': items, 'total': total, 'page': page, 'page_size': page_size}


def get_action(conn, action_id):
    row = conn.execute(
        'SELECT * FROM reconciliation_actions WHERE id = ?', (action_id,),
    ).fetchone()
    return dict(row) if row else None


def list_ignore_rules(conn, *, status='all', q=''):
    clauses, params = [], []
    if status and status != 'all':
        clauses.append('status = ?')
        params.append(status)
    keyword = str(q or '').strip().lower()
    if keyword:
        clauses.append(
            "(lower(finding_type) LIKE ? OR lower(target_type) LIKE ? "
            "OR lower(target_id) LIKE ? OR lower(site_id) LIKE ? OR lower(reason) LIKE ?)"
        )
        pattern = f'%{keyword}%'
        params.extend([pattern] * 5)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    rows = conn.execute(
        f'''SELECT * FROM reconciliation_ignore_rules {where}
             ORDER BY created_at DESC, id DESC LIMIT 500''',
        tuple(params),
    ).fetchall()
    return [dict(row) for row in rows]


def create_ignore_rule(conn, *, created_by='', **fields):
    values = {
        key: str(fields.get(key) or '').strip()
        for key in RULE_CREATE_FIELDS
    }
    if not values['finding_type']:
        raise ValueError('finding_type 不能为空')
    values['tenant_id'] = values['tenant_id'] or 'tenant-default'
    rule_id = f'ignore-{uuid.uuid4().hex[:12]}'
    now = _now()
    conn.execute(
        '''INSERT INTO reconciliation_ignore_rules
               (id, finding_type, target_type, target_id, site_id, tenant_id,
                reason, status, created_by, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)''',
        (
            rule_id, values['finding_type'], values['target_type'],
            values['target_id'], values['site_id'], values['tenant_id'],
            values['reason'], str(created_by or ''), now, now,
        ),
    )
    conn.commit()
    row = conn.execute(
        'SELECT * FROM reconciliation_ignore_rules WHERE id = ?', (rule_id,),
    ).fetchone()
    return dict(row) if row else {}


def update_ignore_rule(conn, rule_id, **fields):
    values = {}
    for key in RULE_UPDATE_FIELDS:
        if key not in fields:
            continue
        value = str(fields.get(key) or '').strip()
        if key == 'status' and value not in RULE_STATUSES:
            raise ValueError('status 必须为 active 或 disabled')
        values[key] = value
    if not values:
        raise ValueError('没有可更新的字段')
    assignments = ', '.join(f'{key} = ?' for key in values)
    updated = conn.execute(
        f'UPDATE reconciliation_ignore_rules SET {assignments}, updated_at = ? WHERE id = ?',
        (*values.values(), _now(), rule_id),
    )
    if int(getattr(updated, 'rowcount', 0) or 0) != 1:
        raise LookupError('忽略规则不存在')
    conn.commit()
    row = conn.execute(
        'SELECT * FROM reconciliation_ignore_rules WHERE id = ?', (rule_id,),
    ).fetchone()
    return dict(row) if row else {}


def delete_ignore_rule(conn, rule_id):
    deleted = conn.execute(
        'DELETE FROM reconciliation_ignore_rules WHERE id = ?', (rule_id,),
    )
    if int(getattr(deleted, 'rowcount', 0) or 0) != 1:
        raise LookupError('忽略规则不存在')
    conn.commit()
    return {'id': rule_id, 'deleted': True}


def _rule_matches(finding, rule):
    if str(rule.get('status') or '') != 'active':
        return False
    if str(rule.get('finding_type') or '') != str(finding.get('finding_type') or ''):
        return False
    for field in ('target_type', 'target_id', 'site_id'):
        expected = str(rule.get(field) or '')
        if expected and expected != str(finding.get(field) or ''):
            return False
    rule_tenant = str(rule.get('tenant_id') or '')
    finding_tenant = str(finding.get('tenant_id') or '')
    if rule_tenant and finding_tenant and rule_tenant != finding_tenant:
        return False
    return True


def annotate_findings(conn, findings):
    rules = list_ignore_rules(conn, status='active')
    for finding in findings:
        matched = next((rule for rule in rules if _rule_matches(finding, rule)), None)
        finding['rule_ignored'] = bool(matched)
        if matched:
            finding['ignore_rule_id'] = matched['id']
            finding['ignore_reason'] = matched.get('reason') or ''
            finding['ignore_rule_scope'] = {
                'finding_type': matched.get('finding_type'),
                'target_type': matched.get('target_type'),
                'target_id': matched.get('target_id'),
                'site_id': matched.get('site_id'),
            }
    return findings


def create_rule_from_action(conn, action_id, *, created_by=''):
    """把已审批的 ``ignore_rule`` 动作落成忽略规则；重复签名返回已有规则。"""
    action = get_action(conn, action_id)
    if not action or action.get('action_type') != 'ignore_rule':
        return None
    finding = conn.execute(
        'SELECT * FROM reconciliation_findings WHERE id = ?',
        (action.get('finding_id'),),
    ).fetchone()
    if not finding:
        return None
    finding = dict(finding)
    existing = conn.execute(
        '''SELECT * FROM reconciliation_ignore_rules
            WHERE finding_type = ? AND target_type = ? AND target_id = ?
              AND site_id = ? AND status = 'active'
            ORDER BY created_at DESC LIMIT 1''',
        (
            str(finding.get('finding_type') or ''),
            str(finding.get('target_type') or ''),
            str(finding.get('target_id') or ''),
            str(finding.get('site_id') or ''),
        ),
    ).fetchone()
    if existing:
        return dict(existing)
    payload = _load(action.get('payload_json'))
    return create_ignore_rule(
        conn,
        created_by=created_by,
        finding_type=finding.get('finding_type'),
        target_type=finding.get('target_type'),
        target_id=finding.get('target_id'),
        site_id=finding.get('site_id'),
        tenant_id=finding.get('tenant_id') or 'tenant-default',
        reason=str(payload.get('reason') or '由“忽略此类”动作创建'),
    )
