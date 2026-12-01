"""TACACS+ 记账日志自动采集与对账。

- 读取 tac_plus 记账日志（``NETOPS_TACACS_ACCOUNTING_FILE``）的新增部分，
  按文件偏移增量解析，逐行去重后落 ``pam_tacacs_accounting_records``。
- 对每条带 ``cmd=`` 的记账记录，在 ±10 分钟窗口内匹配 ``pam_command_events``；
  命中时调用引擎 ``reconcile_tacacs_event`` 写 ``pam_tacacs_reconciliations``，
  未命中保留为 ``unmatched`` 供人工排查。
- 采集只读本地日志，不主动连接 TACACS 服务；接口不返回日志绝对路径。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from netops.core.db import engine_connection

from . import terminal

MAX_LINES_PER_RUN = 5000
MAX_READ_BYTES = 8 * 1024 * 1024
MATCH_WINDOW_MINUTES = 10
STATES = ('matched', 'mismatch', 'unmatched')

_MONTHS = {
    'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
    'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12,
}
_LINE_RE = re.compile(
    r'^(?P<mon>[A-Za-z]{3})\s+(?P<day>\d{1,2})\s+(?P<clock>\d{1,2}:\d{2}:\d{2})'
    r'(?:\s+(?P<year>\d{4}))?\s+(?P<host>\S+)\s+(?P<user>\S+)\s+(?P<tty>\S+)\s+'
    r'(?P<kind>start|stop|update)\s*(?P<rest>.*)$',
    re.IGNORECASE,
)
_ATTR_RE = re.compile(r'(?:^|\s)([A-Za-z_][\w.-]*)=("[^"]*"|\S+)')
_CMD_RE = re.compile(r'(?:^|\s)cmd=(?P<cmd>.*)$', re.IGNORECASE)


def _now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def configured_source():
    from django.conf import settings

    return str(getattr(settings, 'NETOPS_TACACS_ACCOUNTING_FILE', '') or '').strip()


def _normalize(text):
    return re.sub(r'\s+', ' ', str(text or '').strip()).casefold()


def _safe_text(text, limit=500):
    value = str(text or '')
    try:
        from netops.engine.services.pam_audit_service import redact_output

        value, _categories = redact_output(value)
    except Exception:  # noqa: BLE001 - 脱敏失败不应阻断采集
        pass
    return value[:limit]


def parse_accounting_line(line):
    """解析一行 tac_plus 记账记录；无法识别时返回 ``None``。"""
    text = str(line or '').strip()
    if not text:
        return None
    match = _LINE_RE.match(text)
    if not match:
        return None
    month = _MONTHS.get(str(match.group('mon') or '').lower())
    if not month:
        return None
    year = int(match.group('year') or datetime.now(timezone.utc).year)
    try:
        clock = [int(part) for part in str(match.group('clock')).split(':')]
        occurred = datetime(year, month, int(match.group('day')), *clock, tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None

    rest = str(match.group('rest') or '')
    action = ''
    prefix = rest
    cmd_match = _CMD_RE.search(rest)
    if cmd_match:
        action = cmd_match.group('cmd').strip()
        if len(action) >= 2 and action[0] == action[-1] == '"':
            action = action[1:-1]
        prefix = rest[:cmd_match.start()]
    attrs = {}
    for key, value in _ATTR_RE.findall(prefix):
        if len(value) >= 2 and value[0] == value[-1] == '"':
            value = value[1:-1]
        attrs[key.lower()] = value
    return {
        'occurred_at': occurred.isoformat(),
        'host': str(match.group('host') or ''),
        'username': str(match.group('user') or ''),
        'tty': str(match.group('tty') or ''),
        'record_type': str(match.group('kind') or '').lower(),
        'action': action,
        'task_id': attrs.get('task_id', ''),
        'service': attrs.get('service', ''),
        'privilege': attrs.get('priv-lvl', '') or attrs.get('priv_lvl', ''),
    }


def _load_state(conn, source):
    row = conn.execute(
        'SELECT source, offset_bytes, lines_read, last_run_at FROM pam_tacacs_collector_state '
        'WHERE source = ?',
        (source,),
    ).fetchone()
    if not row:
        return {'source': source, 'offset_bytes': 0, 'lines_read': 0, 'last_run_at': ''}
    return dict(row)


def _save_state(conn, source, offset, lines_read, result):
    now = _now_iso()
    payload = json.dumps(result, ensure_ascii=False)
    existing = conn.execute(
        'SELECT source FROM pam_tacacs_collector_state WHERE source = ?', (source,)
    ).fetchone()
    if existing:
        conn.execute(
            'UPDATE pam_tacacs_collector_state SET offset_bytes = ?, lines_read = ?, '
            'last_run_at = ?, last_result_json = ? WHERE source = ?',
            (int(offset), int(lines_read), now, payload, source),
        )
    else:
        conn.execute(
            'INSERT INTO pam_tacacs_collector_state '
            '(source, offset_bytes, lines_read, last_run_at, last_result_json) '
            'VALUES (?, ?, ?, ?, ?)',
            (source, int(offset), int(lines_read), now, payload),
        )
    conn.commit()


def _read_segment(path, offset):
    """读取新增字节；只消费到最后一个完整行，避免半个行被推进偏移。"""
    with open(path, 'rb') as handle:
        handle.seek(int(offset))
        data = handle.read(MAX_READ_BYTES + 1)
    if len(data) > MAX_READ_BYTES:
        data = data[:MAX_READ_BYTES]
    if data and not data.endswith(b'\n'):
        cut = data.rfind(b'\n')
        data = data[:cut + 1] if cut >= 0 else b''
    lines = data.split(b'\n')
    if lines and lines[-1] == b'':
        lines.pop()
    return lines, len(data)


def _candidate_events(conn, tenant_id, occurred_at):
    try:
        moment = datetime.fromisoformat(str(occurred_at))
    except (TypeError, ValueError):
        return []
    start = (moment - timedelta(minutes=MATCH_WINDOW_MINUTES)).isoformat()
    end = (moment + timedelta(minutes=MATCH_WINDOW_MINUTES)).isoformat()
    rows = conn.execute(
        'SELECT e.id, e.session_id, e.command_safe, '
        "COALESCE(s.target_ip, '') AS target_ip, "
        "COALESCE(s.target_hostname, '') AS target_hostname, "
        "COALESCE(s.tenant_id, '') AS session_tenant "
        'FROM pam_command_events e LEFT JOIN pam_sessions s ON s.id = e.session_id '
        'WHERE e.created_at >= ? AND e.created_at <= ? ORDER BY e.created_at',
        (start, end),
    ).fetchall()
    events = []
    for row in rows:
        item = dict(row)
        if tenant_id and item.get('session_tenant') and item['session_tenant'] != tenant_id:
            continue
        events.append(item)
    return events


def _score(record, event):
    action = _normalize(record.get('action'))
    command = _normalize(event.get('command_safe'))
    if not action or not command:
        return 0
    if action == command:
        score = 2
    elif action.startswith(command) or command.startswith(action):
        score = 1
    else:
        return 0
    host = str(record.get('host') or '').strip().lower()
    if host and host in {
        str(event.get('target_ip') or '').strip().lower(),
        str(event.get('target_hostname') or '').strip().lower(),
    }:
        score += 2
    return score


def _best_match(events, record):
    best, best_score = None, 0
    for event in events:
        score = _score(record, event)
        if score > best_score:
            best, best_score = event, score
    return best


def _insert_record(conn, record, *, tenant_id, source):
    record_id = f'tacr_{uuid.uuid4().hex[:16]}'
    details = {
        'collector': 'tacacs_accounting',
        'host': record.get('host', ''),
        'username': record.get('username', ''),
        'task_id': record.get('task_id', ''),
        'service': record.get('service', ''),
        'privilege': record.get('privilege', ''),
        'source': source,
    }
    conn.execute(
        'INSERT INTO pam_tacacs_accounting_records '
        '(id, tenant_id, source, line_hash, occurred_at, host, username, tty, record_type, '
        'action, task_id, state, command_event_id, reconciliation_id, details_json, raw_safe, '
        'created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (
            record_id, str(tenant_id), source, record['line_hash'], record['occurred_at'],
            record['host'], record['username'], record['tty'], record['record_type'],
            _safe_text(record['action'], 300), record['task_id'], record['state'],
            record.get('command_event_id', ''), record.get('reconciliation_id', ''),
            json.dumps(details, ensure_ascii=False), record['raw_safe'], _now_iso(),
        ),
    )
    conn.commit()
    return record_id


def _reconcile(record, event, *, tenant_id, source):
    from netops.engine.services.pam_audit_service import reconcile_tacacs_event

    return reconcile_tacacs_event(
        tenant_id=tenant_id,
        session_id=str(event.get('session_id') or '') or None,
        command_event_id=str(event.get('id') or '') or None,
        nexora_action=str(event.get('command_safe') or ''),
        external_action=str(record.get('action') or ''),
        metadata={
            'collector': 'tacacs_accounting',
            'source': source,
            'host': record.get('host', ''),
            'username': record.get('username', ''),
            'task_id': record.get('task_id', ''),
        },
    )


def collect(path=None, *, tenant_id='', limit=MAX_LINES_PER_RUN, dry_run=False):
    """增量采集记账日志；返回本次读取、导入与对账统计。"""
    source_path = str(path or configured_source()).strip()
    if not source_path:
        raise ValueError('未配置 TACACS 记账日志路径（NETOPS_TACACS_ACCOUNTING_FILE）')
    if not os.path.isfile(source_path):
        raise ValueError('TACACS 记账日志不存在或不可读')
    limit = max(1, min(int(limit or MAX_LINES_PER_RUN), MAX_LINES_PER_RUN))
    source = os.path.basename(source_path)
    tenant = str(tenant_id or terminal.DEFAULT_TENANT)

    summary = {
        'source': source,
        'dry_run': bool(dry_run),
        'read': 0,
        'imported': 0,
        'matched': 0,
        'mismatch': 0,
        'unmatched': 0,
        'duplicates': 0,
        'skipped': 0,
        'offset': 0,
        'items': [],
    }
    with engine_connection() as conn:
        state = _load_state(conn, source)
        offset = int(state.get('offset_bytes') or 0)
        try:
            if offset and os.path.getsize(source_path) < offset:
                offset = 0
        except OSError:
            offset = 0
        lines, _consumed = _read_segment(source_path, offset)
        processed_bytes = 0
        for raw in lines:
            if summary['read'] >= limit:
                break
            summary['read'] += 1
            processed_bytes += len(raw) + 1
            parsed = parse_accounting_line(raw.decode('utf-8', errors='replace'))
            if not parsed or not parsed['action']:
                summary['skipped'] += 1
                continue
            line_hash = hashlib.sha256(raw).hexdigest()
            existing = conn.execute(
                'SELECT id FROM pam_tacacs_accounting_records WHERE line_hash = ?',
                (line_hash,),
            ).fetchone()
            if existing:
                summary['duplicates'] += 1
                continue
            events = _candidate_events(conn, tenant, parsed['occurred_at'])
            event = _best_match(events, parsed)
            record = dict(parsed)
            record['line_hash'] = line_hash
            record['raw_safe'] = _safe_text(raw.decode('utf-8', errors='replace'))
            record['state'] = 'unmatched'
            record['command_event_id'] = str(event.get('id') or '') if event else ''
            if event:
                record['state'] = 'matched'
            if dry_run:
                summary['imported'] += 1
                summary[record['state']] += 1
                if len(summary['items']) < 20:
                    summary['items'].append({
                        'occurred_at': record['occurred_at'],
                        'host': record['host'],
                        'username': record['username'],
                        'action': _safe_text(record['action'], 120),
                        'state': record['state'],
                    })
                continue
            record_id = _insert_record(conn, record, tenant_id=tenant, source=source)
            summary['imported'] += 1
            if event:
                try:
                    reconciliation = _reconcile(record, event, tenant_id=tenant, source=source)
                except Exception as exc:  # noqa: BLE001 - 单条对账失败保留未匹配记录
                    conn.execute(
                        'UPDATE pam_tacacs_accounting_records SET details_json = ? WHERE id = ?',
                        (json.dumps({'collector': 'tacacs_accounting', 'error': str(exc)[:200]},
                                    ensure_ascii=False), record_id),
                    )
                    conn.commit()
                    summary['unmatched'] += 1
                    continue
                matched = bool(reconciliation.get('matched'))
                record_state = 'matched' if matched else 'mismatch'
                conn.execute(
                    'UPDATE pam_tacacs_accounting_records SET state = ?, reconciliation_id = ? '
                    'WHERE id = ?',
                    (record_state, str(reconciliation.get('id') or ''), record_id),
                )
                conn.commit()
                summary[record_state] += 1
                continue
            summary['unmatched'] += 1
        summary['offset'] = offset + processed_bytes
        if not dry_run:
            _save_state(
                conn, source, summary['offset'],
                int(state.get('lines_read') or 0) + summary['read'],
                {key: summary[key] for key in
                 ('read', 'imported', 'matched', 'mismatch', 'unmatched', 'duplicates', 'skipped')},
            )
    return summary


def list_records(*, tenant_id='', page=1, page_size=20, state=''):
    normalized = str(state or '').strip().lower()
    if normalized and normalized not in STATES:
        raise ValueError('采集状态筛选无效')
    clauses, params = [], []
    if tenant_id:
        clauses.append('tenant_id = ?')
        params.append(str(tenant_id))
    if normalized:
        clauses.append('state = ?')
        params.append(normalized)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 200))
    with engine_connection() as conn:
        total = int(conn.execute(
            f'SELECT COUNT(*) FROM pam_tacacs_accounting_records {where}', tuple(params)
        ).fetchone()[0])
        mismatched = int(conn.execute(
            f"SELECT COUNT(*) FROM pam_tacacs_accounting_records {where}"
            f"{' AND' if where else ' WHERE'} state != 'matched'",
            tuple(params),
        ).fetchone()[0])
        rows = conn.execute(
            f'SELECT * FROM pam_tacacs_accounting_records {where} '
            'ORDER BY occurred_at DESC LIMIT ? OFFSET ?',
            tuple([*params, page_size, (page - 1) * page_size]),
        ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        try:
            item['details'] = json.loads(item.pop('details_json', '{}') or '{}')
        except (TypeError, ValueError):
            item['details'] = {}
        items.append(item)
    return {
        'items': items,
        'total': total,
        'mismatched': mismatched,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
    }


def collector_status():
    source_path = configured_source()
    if not source_path:
        return {'configured': False, 'source': '', 'offset_bytes': 0,
                'lines_read': 0, 'last_run_at': '', 'last_result': {}}
    source = os.path.basename(source_path)
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT source, offset_bytes, lines_read, last_run_at, last_result_json '
            'FROM pam_tacacs_collector_state WHERE source = ?',
            (source,),
        ).fetchone()
    if not row:
        return {'configured': True, 'source': source, 'offset_bytes': 0,
                'lines_read': 0, 'last_run_at': '', 'last_result': {}}
    item = dict(row)
    try:
        item['last_result'] = json.loads(item.pop('last_result_json', '{}') or '{}')
    except (TypeError, ValueError):
        item['last_result'] = {}
    item['configured'] = True
    item['source'] = source
    return item


def scheduled_collect():
    """调度入口：未配置日志路径时静默跳过，采集失败不抛给调度器。"""
    if not configured_source():
        return {'enabled': False, 'reason': 'not_configured'}
    try:
        return {'enabled': True, **collect()}
    except Exception as exc:  # noqa: BLE001 - 定时任务记录错误后等待下一轮
        return {'enabled': True, 'error': str(exc)[:200]}