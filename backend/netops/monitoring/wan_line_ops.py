"""WAN 线路探测证据与证据优先 SLA。

引擎 ``wan_line_probe_service`` 按「链路 + 目标 + 上下文」执行线路级探测，
把每次采样写入 ``wan_line_probe_samples``，再按分钟聚合成
``wan_line_quality_slots``，最后由 ``get_wan_line_sla`` 计算可用率上下界与
覆盖率。本适配层只负责：

- 校验窗口、分页与链路标识；
- 把引擎返回的 SLA 结果裁剪为白名单字段；
- 只读查询质量槽与探测样本，并做字段白名单；
- 手动执行一次探测并返回执行摘要。

不返回路由证据原文、结果 JSON、执行器标识或任何凭据。
"""
from __future__ import annotations

import re

MIN_PAGE_SIZE = 10
MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50
MAX_PAGE = 100000
MAX_ID = 128
MAX_WINDOW = 16

_WINDOW_PATTERN = re.compile(r'^(?:[1-9]\d{0,2}[hd]|month|current_month|mtd)$')

_SLA_FIELDS = (
    'link_id', 'window', 'window_start', 'window_end', 'status', 'reason_code',
    'reason', 'observed', 'lower', 'upper', 'observed_availability',
    'lower_bound', 'upper_bound', 'coverage', 'coverage_percent', 'slots',
    'policy_version', 'configuration_version', 'configuration_versions',
    'policy_versions', 'version_segments',
)

_SLOT_FIELDS = (
    'id', 'link_id', 'slot_start', 'slot_end', 'status', 'reason_code', 'reason',
    'configuration_version', 'policy_version', 'sample_count',
    'eligible_sample_count', 'sent_count', 'received_count',
    'coverage_percent', 'algorithm_version',
)

_SAMPLE_FIELDS = (
    'id', 'link_id', 'target_id', 'target_name', 'target_host', 'purpose',
    'protocol', 'route_mode', 'source_ip', 'path_status', 'scheduled_at',
    'started_at', 'finished_at', 'execution_status', 'success', 'sla_eligible',
    'latency_ms', 'sent_count', 'received_count', 'packet_loss_percent',
    'rtt_jitter_ms', 'error_type', 'error_message', 'resolved_ip',
    'configuration_version', 'policy_version',
)


def _service():
    from netops.engine.services import wan_line_probe_service

    return wan_line_probe_service


def _row_get(row, key):
    if row is None:
        return None
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return None


def _pick(item, fields):
    source = item if isinstance(item, dict) else {}
    return {field: source.get(field) for field in fields}


def _link_id(value):
    text = str(value or '').strip()
    if not text:
        raise ValueError('链路标识不能为空。')
    if len(text) > MAX_ID:
        raise ValueError(f'链路标识长度不能超过 {MAX_ID} 个字符。')
    return text


def normalize_window(value, default='24h'):
    """把窗口归一化为引擎接受的写法，并拒绝非法取值。"""
    raw = str(value or '').strip().lower()
    if not raw:
        return default
    if len(raw) > MAX_WINDOW or not _WINDOW_PATTERN.match(raw):
        raise ValueError('window 只支持形如 24h、7d 或 month 的写法。')
    return raw


def page_params(page=None, page_size=None):
    try:
        page_number = max(1, int(page or 1))
    except (TypeError, ValueError):
        raise ValueError('page 必须是正整数。') from None
    try:
        size = int(page_size or DEFAULT_PAGE_SIZE)
    except (TypeError, ValueError):
        raise ValueError('page_size 必须是正整数。') from None
    size = max(1, min(size, MAX_PAGE_SIZE))
    page_number = min(page_number, MAX_PAGE)
    return page_number, size


def _sla_item(payload):
    if not isinstance(payload, dict):
        return {}
    item = _pick(payload, _SLA_FIELDS)
    slot_stats = payload.get('slot_stats')
    if isinstance(slot_stats, dict):
        item['slot_stats'] = {
            key: slot_stats.get(key)
            for key in (
                'up', 'down', 'unknown', 'up_seconds', 'down_seconds',
                'unknown_seconds', 'eligible_seconds', 'observed_seconds',
                'observed_slots', 'expected_slots', 'missing_slots',
                'fully_excluded_slots', 'maintenance_excluded_seconds',
                'maintenance_exclusion_count', 'effective_start',
            )
        }
    evidence = payload.get('evidence')
    if isinstance(evidence, dict):
        item['evidence'] = {
            key: evidence.get(key)
            for key in ('source', 'path_proven', 'verified_sample_count')
        }
        item['evidence']['evidence_ref_count'] = len(
            evidence.get('evidence_refs') or [],
        )
    policy = payload.get('policy')
    item['policy'] = policy if isinstance(policy, dict) else None
    return item


def line_sla(link_id, *, window='24h', persist_snapshot=False):
    """读取证据优先 SLA；链路不存在返回 ``None``。"""
    target = _link_id(link_id)
    normalized = normalize_window(window)
    payload = _service().get_wan_line_sla(
        target, tenant_id=None, window=normalized,
        persist_snapshot=bool(persist_snapshot),
    )
    if payload is None:
        return None
    return _sla_item(payload)


def _read_rows(conn, sql, params):
    rows = conn.execute(sql, tuple(params)).fetchall() or []
    return [dict(row) if not isinstance(row, dict) else row for row in rows]


def _count(conn, sql, params):
    row = conn.execute(sql, tuple(params)).fetchone()
    value = _row_get(row, 'count')
    if value is None:
        value = _row_get(row, 0)
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _link_exists(conn, link_id):
    row = conn.execute(
        'SELECT id FROM wan_links WHERE id = ?', (link_id,),
    ).fetchone()
    return row is not None


def quality_slots(conn, link_id, *, page=1, page_size=DEFAULT_PAGE_SIZE):
    """按时间倒序分页读取质量槽。"""
    target = _link_id(link_id)
    if not _link_exists(conn, target):
        return None
    page_number, size = page_params(page, page_size)
    total = _count(
        conn, 'SELECT COUNT(*) AS count FROM wan_line_quality_slots WHERE link_id = ?',
        (target,),
    )
    rows = _read_rows(
        conn,
        '''SELECT id, link_id, slot_start, slot_end, status, reason_code, reason,
                  configuration_version, policy_version, sample_count,
                  eligible_sample_count, sent_count, received_count,
                  coverage_percent, algorithm_version
             FROM wan_line_quality_slots
            WHERE link_id = ?
            ORDER BY slot_start DESC
            LIMIT ? OFFSET ?''',
        (target, size, (page_number - 1) * size),
    )
    items = [_pick(row, _SLOT_FIELDS) for row in rows]
    return {
        'items': items,
        'total': total,
        'page': page_number,
        'page_size': size,
        'pages': max(1, (total + size - 1) // size) if total else 1,
    }


def probe_samples(conn, link_id, *, page=1, page_size=DEFAULT_PAGE_SIZE):
    """按时间倒序分页读取探测样本，字段白名单裁剪。"""
    target = _link_id(link_id)
    if not _link_exists(conn, target):
        return None
    page_number, size = page_params(page, page_size)
    total = _count(
        conn, 'SELECT COUNT(*) AS count FROM wan_line_probe_samples WHERE link_id = ?',
        (target,),
    )
    rows = _read_rows(
        conn,
        '''SELECT id, link_id, target_id, target_name, target_host, purpose,
                  protocol, route_mode, source_ip, path_status, scheduled_at,
                  started_at, finished_at, execution_status, success,
                  sla_eligible, latency_ms, sent_count, received_count,
                  packet_loss_percent, rtt_jitter_ms, error_type, error_message,
                  resolved_ip, configuration_version, policy_version
             FROM wan_line_probe_samples
            WHERE link_id = ?
            ORDER BY scheduled_at DESC
            LIMIT ? OFFSET ?''',
        (target, size, (page_number - 1) * size),
    )
    items = [_pick(row, _SAMPLE_FIELDS) for row in rows]
    return {
        'items': items,
        'total': total,
        'page': page_number,
        'page_size': size,
        'pages': max(1, (total + size - 1) // size) if total else 1,
    }


def run_probe(link_id):
    """手动执行一次线路探测并返回执行摘要。"""
    target = _link_id(link_id)
    payload = _service().run_wan_line_probe_once(link_id=target, tenant_id='')
    if not isinstance(payload, dict):
        return {}
    summary = {
        key: payload.get(key)
        for key in ('status', 'reason_code', 'scheduled_at', 'contexts', 'samples', 'links', 'up')
    }
    sla = payload.get('sla')
    if isinstance(sla, dict):
        summary['sla'] = {
            link: _sla_item(value) for link, value in sla.items()
            if isinstance(value, dict)
        }
    return summary
