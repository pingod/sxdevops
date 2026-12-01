"""巡检关联规则：条件规则 CRUD 与校验。

规则保存在 ``inspection_correlation_rules``，巡检执行时由引擎按启用规则
匹配设备指标并写入 ``inspection_results.correlated_risks_json``。本模块只
管理规则定义，不参与采集。
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from netops.core.db import engine_connection

SEVERITIES = ('critical', 'warning', 'info')
OPERATORS = ('>', '>=', '<', '<=', '==', '!=')
RULE_ID_RE = re.compile(r'^[a-zA-Z0-9_-]{1,64}$')
MAX_CONDITIONS = 20


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _clear_engine_cache():
    """写完规则后清空引擎进程缓存，下一轮巡检立即生效。"""
    try:
        from netops.engine.services import inspection_service

        inspection_service._CORR_RULES_CACHE['rules'] = None
        inspection_service._CORR_RULES_CACHE['ts'] = 0
    except Exception:  # noqa: BLE001 - 缓存清理失败时仍按 60s TTL 生效
        pass


def _int(value, default=100):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _bool(value):
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def normalize_conditions(value):
    """接受列表或 JSON 字符串，返回规范化条件列表。"""
    if isinstance(value, str):
        try:
            value = json.loads(value or '[]')
        except (TypeError, ValueError) as exc:
            raise ValueError('条件必须是合法的 JSON 数组') from exc
    if not isinstance(value, list) or not value:
        raise ValueError('至少需要一条触发条件')
    if len(value) > MAX_CONDITIONS:
        raise ValueError(f'条件数量不能超过 {MAX_CONDITIONS} 条')
    result = []
    for index, item in enumerate(value, start=1):
        if not isinstance(item, dict):
            raise ValueError(f'第 {index} 条条件格式不正确')
        metric = str(item.get('metric') or '').strip()
        if not metric:
            raise ValueError(f'第 {index} 条条件缺少指标')
        op = str(item.get('op') or '').strip()
        if op not in OPERATORS:
            raise ValueError(f'第 {index} 条条件的运算符不支持')
        if item.get('value') in (None, ''):
            raise ValueError(f'第 {index} 条条件缺少阈值')
        result.append({'metric': metric, 'op': op, 'value': item['value']})
    return result


def validate_rule(payload, *, rule_id=''):
    """校验并规范化规则入参；返回可直接写库的字段。"""
    data = dict(payload or {})
    rule_id = str(rule_id or data.get('id') or '').strip()
    if not RULE_ID_RE.match(rule_id):
        raise ValueError('规则标识仅支持英文、数字、下划线和短横线，长度 1–64')
    name = str(data.get('name') or '').strip()
    name_zh = str(data.get('name_zh') or '').strip()
    if not name_zh:
        raise ValueError('规则中文名称不能为空')
    severity = str(data.get('severity') or 'warning').strip().lower()
    if severity not in SEVERITIES:
        raise ValueError('风险等级只支持 critical / warning / info')
    conditions = normalize_conditions(data.get('conditions', data.get('conditions_json')))
    return {
        'id': rule_id,
        'name': name or rule_id,
        'name_zh': name_zh,
        'description': str(data.get('description') or '').strip(),
        'severity': severity,
        'suggestion': str(data.get('suggestion') or '').strip(),
        'conditions': conditions,
        'enabled': 1 if _bool(data.get('enabled', True)) else 0,
        'priority': max(1, min(_int(data.get('priority'), 100), 1000)),
    }


def _row(row):
    item = dict(row)
    try:
        conditions = json.loads(item.get('conditions_json') or '[]')
    except (TypeError, ValueError):
        conditions = []
    item['conditions'] = conditions if isinstance(conditions, list) else []
    item['enabled'] = bool(item.get('enabled'))
    item['priority'] = _int(item.get('priority'), 100)
    return item


def list_rules(*, q='', severity='', enabled=None, page=1, page_size=20):
    page = max(1, _int(page, 1))
    page_size = max(1, min(_int(page_size, 20), 200))
    clauses = []
    params = []
    q = str(q or '').strip()
    if q:
        clauses.append(
            "(LOWER(id) LIKE ? OR LOWER(name) LIKE ? OR LOWER(name_zh) LIKE ? "
            "OR LOWER(COALESCE(description, '')) LIKE ?)"
        )
        fuzzy = f'%{q.lower()}%'
        params.extend([fuzzy] * 4)
    severity = str(severity or '').strip().lower()
    if severity:
        if severity not in SEVERITIES:
            raise ValueError('未知的风险等级')
        clauses.append('severity = ?')
        params.append(severity)
    if enabled not in (None, ''):
        clauses.append('enabled = ?')
        params.append(1 if _bool(enabled) else 0)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ''
    with engine_connection() as conn:
        total = conn.execute(
            f'SELECT COUNT(*) AS total FROM inspection_correlation_rules{where}',
            tuple(params),
        ).fetchone()
        rows = conn.execute(
            'SELECT * FROM inspection_correlation_rules'
            f'{where} ORDER BY priority ASC, name_zh ASC LIMIT ? OFFSET ?',
            tuple(params + [page_size, (page - 1) * page_size]),
        ).fetchall()
    total_value = int(dict(total).get('total') or 0) if total else 0
    return {
        'items': [_row(row) for row in rows],
        'total': total_value,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total_value + page_size - 1) // page_size),
    }


def get_rule(rule_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT * FROM inspection_correlation_rules WHERE id = ?',
            (str(rule_id or '').strip(),),
        ).fetchone()
    if not row:
        raise LookupError('关联规则不存在')
    return _row(row)


def create_rule(payload):
    rule = validate_rule(payload)
    now = _now()
    with engine_connection() as conn:
        exists = conn.execute(
            'SELECT 1 FROM inspection_correlation_rules WHERE id = ?', (rule['id'],)
        ).fetchone()
        if exists:
            raise ValueError('规则标识已存在')
        conn.execute(
            """INSERT INTO inspection_correlation_rules
               (id, name, name_zh, description, severity, suggestion,
                conditions_json, enabled, priority, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rule['id'], rule['name'], rule['name_zh'], rule['description'],
                rule['severity'], rule['suggestion'],
                json.dumps(rule['conditions'], ensure_ascii=False),
                rule['enabled'], rule['priority'], now, now,
            ),
        )
        conn.commit()
    _clear_engine_cache()
    return get_rule(rule['id'])


def update_rule(rule_id, payload):
    current = get_rule(rule_id)
    merged = {**current, **dict(payload or {}), 'id': current['id']}
    if 'conditions' not in merged:
        merged['conditions'] = current['conditions']
    rule = validate_rule(merged, rule_id=current['id'])
    with engine_connection() as conn:
        conn.execute(
            """UPDATE inspection_correlation_rules SET
               name = ?, name_zh = ?, description = ?, severity = ?,
               suggestion = ?, conditions_json = ?, enabled = ?, priority = ?,
               updated_at = ?
               WHERE id = ?""",
            (
                rule['name'], rule['name_zh'], rule['description'],
                rule['severity'], rule['suggestion'],
                json.dumps(rule['conditions'], ensure_ascii=False),
                rule['enabled'], rule['priority'], _now(), rule['id'],
            ),
        )
        conn.commit()
    _clear_engine_cache()
    return get_rule(rule['id'])


def delete_rule(rule_id):
    with engine_connection() as conn:
        cursor = conn.execute(
            'DELETE FROM inspection_correlation_rules WHERE id = ?',
            (str(rule_id or '').strip(),),
        )
        conn.commit()
    if not cursor.rowcount:
        raise LookupError('关联规则不存在')
    _clear_engine_cache()
    return {'id': rule_id, 'deleted': True}