"""告警关联分析、风暴检测、投递追踪与生命周期试算的适配层。

引擎 ``alert_control_service`` 里的关联、抑制、风暴、影响面与 RCA 排序都是
纯函数，NEXORA 只在 FastAPI 路由里直接调用；本模块负责请求参数收敛、告警
字段白名单、结果中文化，以及 ``alert_correlations`` / ``alert_storms`` /
``alert_delivery_attempts`` 三张表的只读查询。

全部接口只读：不修改告警状态，也不写入事件墙。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from netops.engine.services import alert_control_service

ALERT_FIELDS = (
    'id', 'device_id', 'site_id', 'type', 'title', 'severity', 'source',
    'created_at', 'correlation_key',
)
EDGE_FIELDS = (
    'source_node_id', 'target_node_id', 'relation_type', 'status',
)
CORRELATION_LABELS = {
    'same_scope': '同范围关联',
    'shared_scope': '共享范围关联',
    'dependency': '依赖抑制',
}
STATE_LABELS = {
    'OK': '正常',
    'PENDING': '等待触发',
    'ACTIVE': '触发中',
    'RECOVERING': '恢复观察',
    'RESOLVED': '已恢复',
    'FLAPPING': '抖动',
}
HEALTH_LABELS = {
    'UP': '可达',
    'DEGRADED': '部分可达',
    'UNREACHABLE': '不可达',
    'UNKNOWN': '未知',
}
STORM_STATUSES = ('open', 'closed', 'all')
DELIVERY_LABELS = {
    'queued': '排队中',
    'sending': '发送中',
    'retrying': '重试中',
    'succeeded': '已送达',
    'failed': '失败',
    'skipped': '已跳过',
}
STORM_LABELS = {
    'open': '进行中',
    'closed': '已收敛',
}

MAX_ALERTS = 500
MAX_EDGES = 2000
MAX_TEXT = 256
MAX_LIMIT = 200
DEFAULT_LIMIT = 100
DEFAULT_STORM_THRESHOLD = 20
DEFAULT_WINDOW_SECONDS = 300
MAX_WINDOW_SECONDS = 86400


def _text(value, field, limit=MAX_TEXT, *, required=False):
    text = str(value or '').strip()
    if not text:
        if required:
            raise ValueError(f'{field} 不能为空')
        return ''
    if len(text) > limit:
        raise ValueError(f'{field} 长度不能超过 {limit} 字符')
    return text


def _flag(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {'1', 'true', 'yes', 'on'}:
        return True
    if text in {'0', 'false', 'no', 'off'}:
        return False
    raise ValueError('布尔参数只能是 true/false')


def _optional_flag(value):
    if value is None or value == '':
        return None
    return _flag(value)


def _int_param(value, field, default, minimum, maximum):
    raw = value if value not in (None, '') else default
    try:
        number = int(raw)
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数') from None
    if number < minimum or number > maximum:
        raise ValueError(f'{field} 必须在 {minimum}–{maximum} 之间')
    return number


def _iso(value, field):
    text = str(value or '').strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError(f'{field} 必须是 ISO 时间') from None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _json_value(raw, default):
    if isinstance(raw, (list, dict)):
        return raw
    try:
        return json.loads(raw or '')
    except (TypeError, ValueError):
        return default


def normalize_alerts(raw):
    """收敛分析输入的告警列表，只保留引擎纯函数用到的字段。"""
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise ValueError('alerts 必须是数组')
    if len(raw) > MAX_ALERTS:
        raise ValueError(f'单次最多分析 {MAX_ALERTS} 条告警')
    items = []
    for index, entry in enumerate(raw, start=1):
        if not isinstance(entry, dict):
            raise ValueError(f'第 {index} 条告警必须是对象')
        alert_id = _text(entry.get('id'), f'第 {index} 条告警 id', required=True)
        item = {'id': alert_id}
        for field in ALERT_FIELDS[1:]:
            value = entry.get(field)
            if value is None:
                continue
            item[field] = _text(value, f'第 {index} 条告警 {field}')
        items.append(item)
    return items


def normalize_edges(raw):
    """收敛拓扑边输入；缺端点或关系类型的边直接跳过。"""
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise ValueError('edges 必须是数组')
    if len(raw) > MAX_EDGES:
        raise ValueError(f'单次最多使用 {MAX_EDGES} 条拓扑边')
    edges = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        source = str(entry.get('source_node_id') or '').strip()
        target = str(entry.get('target_node_id') or '').strip()
        if not source or not target:
            continue
        item = {
            'source_node_id': source[:MAX_TEXT],
            'target_node_id': target[:MAX_TEXT],
            'relation_type': str(entry.get('relation_type') or 'LOGICAL').strip()[:MAX_TEXT],
            'status': str(entry.get('status') or 'active').strip()[:MAX_TEXT],
        }
        edges.append(item)
    return edges


def analyze_batch(payload):
    """批量分析：关联、依赖抑制、风暴、影响面与 RCA 候选（纯计算）。"""
    payload = payload if isinstance(payload, dict) else {}
    alerts = normalize_alerts(payload.get('alerts'))
    edges = normalize_edges(payload.get('edges'))
    window = _int_param(
        payload.get('correlation_window_seconds'), '关联时间窗',
        DEFAULT_WINDOW_SECONDS, 1, MAX_WINDOW_SECONDS,
    )
    storm_window = _int_param(
        payload.get('storm_window_seconds'), '风暴时间窗',
        DEFAULT_WINDOW_SECONDS, 1, MAX_WINDOW_SECONDS,
    )
    threshold = _int_param(
        payload.get('storm_threshold'), '风暴告警阈值',
        DEFAULT_STORM_THRESHOLD, 1, 100000,
    )

    correlations = alert_control_service.correlate_alerts(
        alerts, time_window_seconds=window,
    )
    suppressed = alert_control_service.suppress_dependency_alerts(alerts, edges)
    storm = alert_control_service.detect_storm(
        alerts, window_seconds=storm_window, count_threshold=threshold,
    )
    rca = alert_control_service.rank_rca_candidates(
        alerts, correlations, topology_edges=edges or None,
    )

    return {
        'alerts': [_project_alert(item) for item in suppressed],
        'correlations': [_project_correlation(item) for item in correlations],
        'storm': _project_storm(storm),
        'rca_candidates': rca,
        'external_calls': 0,
    }


def _project_alert(item):
    projected = {key: item.get(key) for key in ALERT_FIELDS if key in item}
    projected['is_suppressed'] = bool(item.get('is_suppressed'))
    if item.get('suppression_type'):
        projected['suppression_type'] = str(item['suppression_type'])
        projected['suppression_type_label'] = CORRELATION_LABELS.get(
            str(item['suppression_type']), str(item['suppression_type']),
        )
    if item.get('suppressed_by_alert_id'):
        projected['suppressed_by_alert_id'] = str(item['suppressed_by_alert_id'])
    if item.get('root_alert_id'):
        projected['root_alert_id'] = str(item['root_alert_id'])
    return projected


def _project_correlation(item):
    correlation_type = str(item.get('correlation_type') or '')
    return {
        'alert_id': item.get('alert_id'),
        'root_alert_id': item.get('root_alert_id'),
        'correlation_type': correlation_type,
        'correlation_label': CORRELATION_LABELS.get(correlation_type, correlation_type),
        'confidence': round(float(item.get('confidence') or 0), 3),
        'evidence': [str(value) for value in (item.get('evidence') or [])],
    }


def _project_storm(payload):
    return {
        'is_storm': bool(payload.get('is_storm')),
        'alert_count': int(payload.get('alert_count') or 0),
        'site_count': int(payload.get('site_count') or 0),
        'type_count': int(payload.get('type_count') or 0),
        'window_seconds': int(payload.get('window_seconds') or 0),
        'top_sites': [
            {'site_id': str(site), 'count': int(count)}
            for site, count in (payload.get('top_sites') or [])
        ],
        'top_types': [
            {'type': str(name), 'count': int(count)}
            for name, count in (payload.get('top_types') or [])
        ],
        'raw_alert_ids': [str(value) for value in (payload.get('raw_alert_ids') or [])],
    }


def evaluate_health(payload):
    """按 ICMP/SNMP/SSH 三项证据评估健康度与无数据判定，不探测、不落库。"""
    payload = payload if isinstance(payload, dict) else {}
    health = alert_control_service.compute_health(
        icmp=_optional_flag(payload.get('icmp')),
        snmp=_optional_flag(payload.get('snmp')),
        ssh=_optional_flag(payload.get('ssh')),
    )
    last_sample_at = _iso(payload.get('last_sample_at'), 'last_sample_at')
    threshold = _int_param(
        payload.get('no_data_seconds'), '无数据阈值',
        300, 1, MAX_WINDOW_SECONDS,
    )
    no_data = alert_control_service.check_no_data(
        last_sample_at, threshold_seconds=threshold,
    )
    return {
        'health': {
            'state': health['state'],
            'state_label': HEALTH_LABELS.get(health['state'], health['state']),
            'icmp': health.get('icmp'),
            'snmp': health.get('snmp'),
            'ssh': health.get('ssh'),
            'evidence': [str(value) for value in (health.get('evidence') or [])],
        },
        'no_data': bool(no_data),
        'no_data_seconds': threshold,
        'external_calls': 0,
    }


def dry_run(payload):
    """试算告警生命周期状态机；不写 ``alert_events``，不发通知。"""
    payload = payload if isinstance(payload, dict) else {}
    state_value = str(payload.get('state') or 'OK').strip().upper()
    if state_value not in alert_control_service.ALERT_STATES:
        raise ValueError(
            'state 只能是 ' + '/'.join(sorted(alert_control_service.ALERT_STATES))
        )
    state = alert_control_service.AlertState(state=state_value)
    transition = alert_control_service.transition_state(
        state,
        breached=_flag(payload.get('breached')),
        for_seconds=_int_param(payload.get('for_seconds'), '持续时长', 0, 0, MAX_WINDOW_SECONDS),
        recovery_threshold=_int_param(
            payload.get('recovery_threshold'), '恢复次数阈值', 1, 1, 100,
        ),
        recovery_seconds=_int_param(
            payload.get('recovery_seconds'), '恢复观察时长', 0, 0, MAX_WINDOW_SECONDS,
        ),
    )
    return {
        'state': transition.state,
        'state_label': STATE_LABELS.get(transition.state, transition.state),
        'emit': bool(transition.emit),
        'event': transition.event,
        'reason': transition.reason,
        'counters': {
            'breach_count': state.breach_count,
            'recovery_count': state.recovery_count,
        },
        'side_effects': [],
    }


def _limit(value, default=DEFAULT_LIMIT):
    return _int_param(value, 'limit', default, 1, MAX_LIMIT)


def list_correlations(conn, alert_id, limit=None):
    """读取 ``alert_correlations``；调用方需先确认告警存在。"""
    rows = conn.execute(
        '''
        SELECT id, alert_id, root_alert_id, correlation_type, confidence,
               evidence_json, created_at
        FROM alert_correlations
        WHERE alert_id = ?
        ORDER BY confidence DESC, created_at DESC
        LIMIT ?
        ''',
        (alert_id, _limit(limit)),
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        evidence = _json_value(item.pop('evidence_json', None), [])
        correlation_type = str(item.get('correlation_type') or '')
        items.append({
            'id': item.get('id'),
            'alert_id': item.get('alert_id'),
            'root_alert_id': item.get('root_alert_id'),
            'correlation_type': correlation_type,
            'correlation_label': CORRELATION_LABELS.get(correlation_type, correlation_type),
            'confidence': round(float(item.get('confidence') or 0), 3),
            'evidence': [str(value) for value in evidence] if isinstance(evidence, list) else [],
            'created_at': item.get('created_at'),
        })
    return items


def list_deliveries(conn, alert_id, limit=None):
    """读取通知投递尝试，并按渠道给出最近一次状态。"""
    rows = conn.execute(
        '''
        SELECT id, delivery_id, alert_id, channel, event_kind, attempt_no,
               status, error_code, error_summary, provider_class,
               recipient_count, started_at, finished_at, created_at
        FROM alert_delivery_attempts
        WHERE alert_id = ?
        ORDER BY created_at DESC
        LIMIT ?
        ''',
        (alert_id, _limit(limit)),
    ).fetchall()
    items = []
    summary = {}
    for row in rows:
        item = dict(row)
        channel = str(item.get('channel') or 'unknown')
        item['status'] = str(item.get('status') or '')
        item['status_label'] = DELIVERY_LABELS.get(item['status'], item['status'])
        items.append(item)
        summary.setdefault(channel, {
            'status': item['status'],
            'status_label': item['status_label'],
            'event_kind': item.get('event_kind'),
            'attempt_no': item.get('attempt_no'),
            'error_code': item.get('error_code') or '',
            'recipient_count': int(item.get('recipient_count') or 0),
            'created_at': item.get('created_at'),
        })
    return items, summary


def list_storms(conn, status=None, limit=None):
    """读取 ``alert_storms`` 快照；``status=all`` 不做过滤。"""
    status_value = str(status or 'open').strip().lower()
    if status_value not in STORM_STATUSES:
        raise ValueError('status 只能是 ' + '/'.join(STORM_STATUSES))
    sql = '''
        SELECT id, fingerprint, window_start, window_end, alert_count,
               site_count, type_count, status, metadata_json
        FROM alert_storms
    '''
    params = []
    if status_value != 'all':
        sql += ' WHERE status = ?'
        params.append(status_value)
    sql += ' ORDER BY window_start DESC LIMIT ?'
    params.append(_limit(limit, 50))
    rows = conn.execute(sql, tuple(params)).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        metadata = _json_value(item.pop('metadata_json', None), {})
        items.append({
            'id': item.get('id'),
            'fingerprint': item.get('fingerprint'),
            'window_start': item.get('window_start'),
            'window_end': item.get('window_end'),
            'alert_count': int(item.get('alert_count') or 0),
            'site_count': int(item.get('site_count') or 0),
            'type_count': int(item.get('type_count') or 0),
            'status': item.get('status'),
            'status_label': STORM_LABELS.get(item.get('status'), item.get('status')),
            'metadata': metadata if isinstance(metadata, dict) else {},
        })
    return items
