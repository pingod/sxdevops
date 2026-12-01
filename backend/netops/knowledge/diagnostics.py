"""AI 诊断案例：反馈之后人工流转的故障案例。"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from netops.core.db import engine_connection

from .services import _text

STATUSES = ('open', 'investigating', 'resolved', 'archived')
TRANSITIONS = {
    'open': {'investigating', 'resolved', 'archived'},
    'investigating': {'open', 'resolved', 'archived'},
    'resolved': {'investigating', 'archived'},
    'archived': {'open'},
}
CASE_FIELDS = (
    'id', 'tenant_id', 'conversation_id', 'title', 'status', 'symptom_safe',
    'scope_json', 'plan_json', 'evidence_json', 'conclusion_json', 'handoff_json',
    'created_by', 'created_at', 'updated_at', 'created_by_opaque',
)
MAX_CASES = 10000
MAX_CASE_TEXT = 8000
MAX_JSON_BYTES = 20000


def validate_transition(current, target):
    current = str(current or 'open')
    target = str(target or '').strip().lower()
    if target not in STATUSES:
        raise ValueError('status 仅支持 ' + ' / '.join(STATUSES))
    if target != current and target not in TRANSITIONS.get(current, set()):
        raise ValueError(f'诊断案例不能从 {current} 流转到 {target}')
    return target


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _tenant(user):
    from netops.engine.core.tenant_policy import tenant_id_for_write

    return tenant_id_for_write(user=user)


def _user_id(user):
    return str(user.get('username') or user.get('id') or 'user')


def _opaque(user, tenant_id):
    from netops.engine.ai.security.tokenization import opaque_user_id

    return opaque_user_id(_user_id(user), tenant_id=tenant_id, task_id='diagnostic-case')


def _page(value, field, default, minimum, maximum):
    try:
        number = int(value if value not in (None, '') else default)
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数') from None
    if number < minimum or number > maximum:
        raise ValueError(f'{field} 必须在 {minimum}–{maximum} 之间')
    return number


def _json_value(value, field, expected):
    if value in (None, ''):
        return expected()
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            raise ValueError(f'{field} 必须是合法 JSON') from None
    if not isinstance(value, expected):
        raise ValueError(f'{field} 类型不正确')
    encoded = json.dumps(value, ensure_ascii=False)
    if len(encoded.encode('utf-8')) > MAX_JSON_BYTES:
        raise ValueError(f'{field} 不能超过 {MAX_JSON_BYTES // 1024} KB')
    if expected is list and len(value) > 50:
        raise ValueError(f'{field} 最多 50 项')
    return value


def _case(row):
    item = {key: row.get(key) for key in CASE_FIELDS if key in row}
    for key in ('scope_json', 'plan_json', 'evidence_json', 'conclusion_json', 'handoff_json'):
        try:
            item[key[:-5]] = json.loads(row.get(key) or ('{}' if key in {'scope_json', 'conclusion_json', 'handoff_json'} else '[]'))
        except (TypeError, ValueError):
            item[key[:-5]] = {} if key in {'scope_json', 'conclusion_json', 'handoff_json'} else []
        item.pop(key, None)
    return item


def _require_case(conn, case_id, tenant_id):
    row = conn.execute(
        'SELECT * FROM ai_diagnostic_cases WHERE id = ? AND tenant_id = ? LIMIT 1',
        (case_id, tenant_id),
    ).fetchone()
    if not row:
        raise LookupError('诊断案例不存在')
    return dict(row)


def list_cases(params, user):
    params = params if isinstance(params, dict) else {}
    tenant_id = _tenant(user)
    status = str(params.get('status') or 'all').strip().lower()
    if status not in {'all', *STATUSES}:
        raise ValueError('status 仅支持 ' + ' / '.join(('all', *STATUSES)))
    search = _text(params.get('search'), 'search', 200)
    page = _page(params.get('page'), 'page', 1, 1, 10000)
    page_size = _page(params.get('page_size'), 'page_size', 20, 1, 100)
    clauses = ['tenant_id = ?']
    values = [tenant_id]
    if status != 'all':
        clauses.append('status = ?')
        values.append(status)
    if search:
        clauses.append('(title LIKE ? OR symptom_safe LIKE ? OR id LIKE ?)')
        needle = f'%{search}%'
        values.extend([needle, needle, needle])
    where = ' AND '.join(clauses)
    with engine_connection() as conn:
        total = conn.execute(
            f'SELECT COUNT(*) AS total FROM ai_diagnostic_cases WHERE {where}', tuple(values)
        ).fetchone()['total']
        rows = conn.execute(
            f"""SELECT * FROM ai_diagnostic_cases WHERE {where}
                ORDER BY updated_at DESC, created_at DESC, id DESC LIMIT ? OFFSET ?""",
            (*values, page_size, (page - 1) * page_size),
        ).fetchall()
        counts = {
            str(row['status']): int(row['total'])
            for row in conn.execute(
                f'SELECT status, COUNT(*) AS total FROM ai_diagnostic_cases WHERE tenant_id = ? GROUP BY status',
                (tenant_id,),
            ).fetchall()
        }
    return {
        'items': [_case(dict(row)) for row in rows],
        'total': int(total or 0),
        'page': page,
        'page_size': page_size,
        'counts': {key: counts.get(key, 0) for key in STATUSES},
    }


def get_case(case_id, user):
    with engine_connection() as conn:
        row = _require_case(conn, case_id, _tenant(user))
    return _case(row)


def create_case(data, user):
    data = data if isinstance(data, dict) else {}
    tenant_id = _tenant(user)
    title = _text(data.get('title'), 'title', 200, required=True)
    symptom = _text(data.get('symptom'), 'symptom', MAX_CASE_TEXT)
    conversation_id = _text(data.get('conversation_id'), 'conversation_id', 128) or None
    if conversation_id:
        from .assistant import get_conversation

        try:
            get_conversation(conversation_id, user)
        except LookupError as exc:
            raise ValueError('关联对话不存在或不属于当前用户') from exc
    scope = _json_value(data.get('scope'), 'scope', dict)
    plan = _json_value(data.get('plan'), 'plan', list)
    evidence = _json_value(data.get('evidence'), 'evidence', list)
    conclusion = _json_value(data.get('conclusion'), 'conclusion', dict)
    handoff = _json_value(data.get('handoff'), 'handoff', dict)
    case_id = f'diag_{uuid.uuid4().hex[:20]}'
    now = _now()
    with engine_connection() as conn:
        count = conn.execute(
            'SELECT COUNT(*) AS total FROM ai_diagnostic_cases WHERE tenant_id = ?',
            (tenant_id,),
        ).fetchone()['total']
        if int(count or 0) >= MAX_CASES:
            raise ValueError('诊断案例数量已达上限')
        conn.execute(
            """INSERT INTO ai_diagnostic_cases
               (id, tenant_id, conversation_id, title, status, symptom_safe,
                scope_json, plan_json, evidence_json, conclusion_json, handoff_json,
                created_by, created_at, updated_at, created_by_opaque)
               VALUES (?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                case_id, tenant_id, conversation_id, title, symptom,
                json.dumps(scope, ensure_ascii=False), json.dumps(plan, ensure_ascii=False),
                json.dumps(evidence, ensure_ascii=False), json.dumps(conclusion, ensure_ascii=False),
                json.dumps(handoff, ensure_ascii=False),
                _user_id(user), now, now, _opaque(user, tenant_id),
            ),
        )
        conn.commit()
        row = _require_case(conn, case_id, tenant_id)
    return _case(row)


def update_case(case_id, data, user):
    data = data if isinstance(data, dict) else {}
    tenant_id = _tenant(user)
    with engine_connection() as conn:
        row = _require_case(conn, case_id, tenant_id)
        updates = {}
        if 'title' in data:
            updates['title'] = _text(data.get('title'), 'title', 200, required=True)
        if 'symptom' in data:
            updates['symptom_safe'] = _text(data.get('symptom'), 'symptom', MAX_CASE_TEXT)
        for field in ('scope', 'conclusion', 'handoff'):
            if field in data:
                updates[f'{field}_json'] = json.dumps(
                    _json_value(data.get(field), field, dict), ensure_ascii=False
                )
        for field in ('plan', 'evidence'):
            if field in data:
                updates[f'{field}_json'] = json.dumps(
                    _json_value(data.get(field), field, list), ensure_ascii=False
                )
        if 'status' in data:
            updates['status'] = validate_transition(row.get('status'), data.get('status'))
        if not updates:
            raise ValueError('没有可更新的字段')
        updates['updated_at'] = _now()
        assignments = ', '.join(f'{key} = ?' for key in updates)
        conn.execute(
            f'UPDATE ai_diagnostic_cases SET {assignments} WHERE id = ? AND tenant_id = ?',
            (*updates.values(), case_id, tenant_id),
        )
        conn.commit()
        row = _require_case(conn, case_id, tenant_id)
    return _case(row)
