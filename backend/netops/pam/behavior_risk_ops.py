"""PAM 行为风险识别（适配层）。

对齐上游 ``POST /pam/behavior-risk``：按运维提交的行为指标计算风险分值与
等级，分值达到 30 时由引擎写入 ``pam_behavior_flags``（状态 ``open``），
低于阈值只返回提示结果。

- 指标只接受四项计数与两项布尔信号，计数必须为非负整数，布尔接受
  布尔值或 true/1/yes/on 文本；
- 可选会话 ID 最长 128，用户标识取调用者的用户名或 ID；
- 引擎自行打开连接写库，本层只做参数校验与白名单投影，不返回租户标识。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

COUNT_METRICS = (
    'concurrent_sessions', 'blocked_commands', 'downloads', 'write_commands',
)
FLAG_METRICS = ('off_hours', 'critical_asset')
MAX_COUNT = 1_000_000
MAX_SESSION_ID = 128
MAX_FLAG_SEARCH = 128
MAX_FLAG_ID = 128
DEFAULT_TENANT = 'tenant-default'
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
FLAG_STATES = ('open', 'informational', 'reviewed', 'closed')
RISK_LEVELS = ('L1', 'L2', 'L3', 'L4')
REVIEWABLE_STATES = ('open', 'informational')
FLAG_COLUMNS = (
    'id', 'user_id', 'session_id', 'risk_level', 'risk_score', 'signals_json',
    'state', 'created_at', 'reviewed_by', 'reviewed_at',
)
SIGNAL_LABELS = {
    'many_sessions': '多会话并发',
    'off_hours': '非工作时间访问',
    'blocked_commands': '命令多次被阻断',
    'critical_asset': '关键资产操作',
    'bulk_download': '批量下载',
    'many_writes': '大量写操作',
}


def _count(value, field: str) -> int:
    if value in (None, ''):
        return 0
    if isinstance(value, bool):
        raise ValueError(f'{field} 必须是非负整数。')
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是非负整数。') from None
    if number < 0 or number > MAX_COUNT:
        raise ValueError(f'{field} 必须在 0–{MAX_COUNT} 之间。')
    return number


def _flag(value, field: str) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ('true', '1', 'yes', 'on'):
        return True
    if text in ('false', '0', 'no', 'off', ''):
        return False
    raise ValueError(f'{field} 必须是布尔值。')


def normalize_metrics(value) -> dict:
    if value in (None, ''):
        value = {}
    if not isinstance(value, dict):
        raise ValueError('metrics 必须是 JSON 对象。')
    metrics = {}
    for field in COUNT_METRICS:
        metrics[field] = _count(value.get(field), field)
    for field in FLAG_METRICS:
        metrics[field] = _flag(value.get(field), field)
    return metrics


def normalize_session_id(value) -> str | None:
    text = str(value or '').strip()
    if len(text) > MAX_SESSION_ID:
        raise ValueError(f'session_id 不能超过 {MAX_SESSION_ID} 个字符。')
    return text or None


def _user_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('username') or actor.get('id') or 'unknown')


def _tenant_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('tenant_id') or DEFAULT_TENANT)


def _project(result) -> dict:
    payload = result if isinstance(result, dict) else {}
    raw_signals = payload.get('signals')
    signals = {}
    if isinstance(raw_signals, dict):
        signals = {
            str(key): bool(value) for key, value in raw_signals.items() if value
        }
    try:
        score = int(payload.get('risk_score') or 0)
    except (TypeError, ValueError):
        score = 0
    return {
        'id': str(payload.get('id') or ''),
        'user_id': str(payload.get('user_id') or ''),
        'session_id': str(payload.get('session_id') or ''),
        'risk_level': str(payload.get('risk_level') or 'L1'),
        'risk_score': max(0, min(100, score)),
        'signals': signals,
        'state': str(payload.get('state') or 'informational'),
        'created_at': str(payload.get('created_at') or ''),
    }


def detect(user, data) -> dict:
    """按行为指标识别风险并返回白名单结果。"""
    payload = data if isinstance(data, dict) else {}
    metrics = normalize_metrics(payload.get('metrics'))
    session_id = normalize_session_id(payload.get('session_id'))

    from netops.engine.services.pam_audit_service import detect_behavior_risk

    result = detect_behavior_risk(
        tenant_id=_tenant_id(user),
        user_id=_user_id(user),
        session_id=session_id,
        metrics=metrics,
    )
    return _project(result)


def _flag_text(value, field: str, limit: int) -> str:
    text = str(value or '').strip()
    if len(text) > limit:
        raise ValueError(f'{field} 不能超过 {limit} 个字符。')
    return text


def _flag_enum(value, field: str, allowed) -> str:
    text = str(value or '').strip().lower()
    if text and text not in allowed:
        raise ValueError(f'{field} 仅支持 {"/".join(allowed)}。')
    return text


def _paging(params) -> tuple[int, int]:
    try:
        page = int(params.get('page') or 1)
    except (TypeError, ValueError):
        raise ValueError('page 必须是整数。') from None
    try:
        page_size = int(
            params.get('page_size') or params.get('limit') or DEFAULT_PAGE_SIZE
        )
    except (TypeError, ValueError):
        raise ValueError('page_size 必须是整数。') from None
    if page < 1:
        raise ValueError('page 必须大于 0。')
    if page_size < 1 or page_size > MAX_PAGE_SIZE:
        raise ValueError(f'page_size 必须在 1–{MAX_PAGE_SIZE} 之间。')
    return page, page_size


def normalize_flag_filters(params) -> dict:
    query = params if hasattr(params, 'get') else {}
    page, page_size = _paging(query)
    risk_level = str(query.get('risk_level') or '').strip().upper()
    if risk_level and risk_level not in RISK_LEVELS:
        raise ValueError(f'risk_level 仅支持 {"/".join(RISK_LEVELS)}。')
    return {
        'page': page,
        'page_size': page_size,
        'search': _flag_text(
            query.get('search') or query.get('q'), 'search', MAX_FLAG_SEARCH,
        ),
        'state': _flag_enum(query.get('state'), 'state', FLAG_STATES),
        'risk_level': risk_level,
    }


def _row_dict(row, columns) -> dict:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        data = {key: row[key] for key in row.keys()}
    else:
        data = dict(zip(columns, row))
    return {key: data.get(key) for key in columns if key in data}


def _project_flag(row) -> dict:
    item = _row_dict(row, FLAG_COLUMNS)
    try:
        signals = json.loads(item.get('signals_json') or '{}')
    except (TypeError, ValueError):
        signals = {}
    if not isinstance(signals, dict):
        signals = {}
    try:
        score = int(item.get('risk_score') or 0)
    except (TypeError, ValueError):
        score = 0
    return {
        'id': str(item.get('id') or ''),
        'user_id': str(item.get('user_id') or ''),
        'session_id': str(item.get('session_id') or ''),
        'risk_level': str(item.get('risk_level') or 'L1'),
        'risk_score': max(0, min(100, score)),
        'signals': {
            str(key): bool(value) for key, value in signals.items() if value
        },
        'state': str(item.get('state') or 'open'),
        'created_at': str(item.get('created_at') or ''),
        'reviewed_by': str(item.get('reviewed_by') or ''),
        'reviewed_at': str(item.get('reviewed_at') or ''),
    }


def list_flags(conn, user, params) -> dict:
    """按当前账号租户分页浏览 PAM 行为风险台账。"""
    filters = normalize_flag_filters(params)
    conditions = ['tenant_id = ?']
    args = [_tenant_id(user)]
    if filters['state']:
        conditions.append('state = ?')
        args.append(filters['state'])
    if filters['risk_level']:
        conditions.append('risk_level = ?')
        args.append(filters['risk_level'])
    if filters['search']:
        needle = f"%{filters['search'].casefold()}%"
        conditions.append(
            "(LOWER(COALESCE(user_id, '')) LIKE ? OR "
            "LOWER(COALESCE(session_id, '')) LIKE ? OR "
            "LOWER(COALESCE(id, '')) LIKE ?)"
        )
        args.extend([needle, needle, needle])
    where = ' AND '.join(conditions)
    total_row = conn.execute(
        f'SELECT COUNT(*) FROM pam_behavior_flags WHERE {where}', tuple(args),
    ).fetchone()
    total = int(total_row[0] or 0) if total_row else 0
    rows = conn.execute(
        f"SELECT {', '.join(FLAG_COLUMNS)} FROM pam_behavior_flags "
        f'WHERE {where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?',
        tuple(args) + (filters['page_size'], (filters['page'] - 1) * filters['page_size']),
    ).fetchall()
    return {
        'items': [_project_flag(row) for row in (rows or [])],
        'total': total,
        'page': filters['page'],
        'page_size': filters['page_size'],
    }


def review_flag(conn, user, flag_id) -> dict | None:
    """把仍待处理的风险标记置为已复核；已复核或不存在时按现状返回。"""
    text = _flag_text(flag_id, 'flag_id', MAX_FLAG_ID)
    if not text:
        raise ValueError('flag_id 不能为空。')
    tenant_id = _tenant_id(user)
    row = conn.execute(
        f"SELECT {', '.join(FLAG_COLUMNS)} FROM pam_behavior_flags "
        'WHERE id = ? AND tenant_id = ?',
        (text, tenant_id),
    ).fetchone()
    item = _row_dict(row, FLAG_COLUMNS)
    if not item:
        return None
    if str(item.get('state') or '') not in REVIEWABLE_STATES:
        return _project_flag(row)
    reviewed_by = _user_id(user)
    reviewed_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    conn.execute(
        "UPDATE pam_behavior_flags SET state = 'reviewed', reviewed_by = ?, "
        'reviewed_at = ? WHERE id = ? AND tenant_id = ?',
        (reviewed_by, reviewed_at, text, tenant_id),
    )
    item.update({
        'state': 'reviewed',
        'reviewed_by': reviewed_by,
        'reviewed_at': reviewed_at,
    })
    return _project_flag(item)
