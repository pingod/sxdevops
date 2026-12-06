"""Grafana 告警 Webhook 落库：把统一告警生命周期写入 ``alert_events``。

对齐引擎的 Grafana 接入语义：

- 支持 Grafana 统一告警的 ``alerts`` 数组，也接受单条 ``title``/``ruleName`` 载荷；
- 按 ``fingerprint``（缺失时用告警名 + 对象 + IP）生成稳定去重键；
- ``firing`` 新增或刷新未关闭告警，``resolved``/``ok`` 关闭对应告警；
- 每次状态变化写一条 ``alert_activity``，来源标记为 ``grafana_alert``；
- 只写告警与活动记录，不投递通知、不触发采集、不返回任何凭据。

该模块只负责数据库语义，鉴权与请求边界由 ``webhook_views`` 负责。
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone

MAX_ALERTS = 500
MAX_TITLE = 300
MAX_MESSAGE = 2000
MAX_OBJECT = 200
MAX_IP = 128
RESOLVED_STATES = {'resolved', 'ok'}
DEFAULT_TITLE = 'Grafana 监控告警'


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value, limit):
    return str(value or '').strip()[:limit]


def _labels(raw):
    value = raw.get('labels')
    return value if isinstance(value, dict) else {}


def _annotations(raw):
    value = raw.get('annotations')
    return value if isinstance(value, dict) else {}


def _severity(raw):
    value = str(raw or '').strip().lower()
    if value in {'critical', 'crit', 'fatal', 'p1'}:
        return 'critical'
    if value in {'warning', 'warn', 'medium', 'p3'}:
        return 'warning'
    return 'major'


def _dedupe_key(raw, labels, title, obj, ip):
    fingerprint = str(raw.get('fingerprint') or '').strip()
    if fingerprint:
        identity = fingerprint
    else:
        # 用 JSON 数组而不是 '|' 拼接，避免字段里的分隔符造成不同告警撞键。
        identity = json.dumps([str(labels.get('alertname') or title), obj, ip], ensure_ascii=False)
    digest = hashlib.sha256(identity.encode('utf-8')).hexdigest()[:32]
    return f'grafana:{digest}'


def _record(raw, payload):
    labels = _labels(raw) or (payload.get('commonLabels') if isinstance(payload.get('commonLabels'), dict) else {})
    annotations = _annotations(raw) or (
        payload.get('commonAnnotations') if isinstance(payload.get('commonAnnotations'), dict) else {}
    )
    title = _text(
        annotations.get('summary')
        or labels.get('alertname')
        or payload.get('title')
        or DEFAULT_TITLE,
        MAX_TITLE,
    )
    obj = _text(
        labels.get('hostname')
        or labels.get('instance')
        or labels.get('device')
        or labels.get('device_id')
        or '-',
        MAX_OBJECT,
    )
    instance = str(labels.get('instance') or '')
    ip = _text(
        labels.get('ip_address')
        or labels.get('ip')
        or (instance.split(':')[0] if ':' in instance else instance)
        or '-',
        MAX_IP,
    )
    message = _text(
        annotations.get('description')
        or annotations.get('message')
        or annotations.get('summary')
        or f'Grafana 告警规则触发：{title}',
        MAX_MESSAGE,
    )
    status = str(raw.get('status') or payload.get('status') or 'firing').strip().lower()
    return {
        'is_resolved': status in RESOLVED_STATES,
        'title': title,
        'severity': _severity(labels.get('severity')),
        'object_name': obj,
        'ip_address': ip,
        'message': message,
        'starts_at': _text(raw.get('startsAt') or raw.get('starts_at') or _now(), 64),
        'now_utc': _now(),
        'dedupe_key': _dedupe_key(raw, labels, title, obj, ip),
        'supplied_device_id': _text(labels.get('device_id'), 128),
        'supplied_hostname': _text(labels.get('hostname') or labels.get('device'), 255),
        'ip_lookup': ip if ip != '-' else '',
        'interface_name': _text(labels.get('ifName') or labels.get('interface'), 255),
        'labels': labels,
    }


def parse_payload(payload):
    """把请求体解析成受长度约束的告警记录列表。"""
    if not isinstance(payload, dict):
        raise ValueError('Webhook 请求体必须是 JSON 对象。')
    alerts = payload.get('alerts')
    if alerts is None:
        if any(key in payload for key in ('title', 'ruleName', 'labels', 'annotations', 'fingerprint')):
            alerts = [payload]
        else:
            alerts = []
    if not isinstance(alerts, list):
        raise ValueError('alerts 必须是数组。')
    if len(alerts) > MAX_ALERTS:
        raise ValueError(f'单次最多接收 {MAX_ALERTS} 条告警。')
    records = []
    for raw in alerts:
        if not isinstance(raw, dict):
            raise ValueError('alerts 中的每一项都必须是 JSON 对象。')
        records.append(_record(raw, payload))
    return records


def _device_maps(conn, records):
    device_ids = sorted({r['supplied_device_id'] for r in records if r['supplied_device_id']})
    hostnames = sorted({r['supplied_hostname'] for r in records if r['supplied_hostname']})
    ips = sorted({r['ip_lookup'] for r in records if r['ip_lookup']})
    conditions = []
    params = []
    for field, values in (('id', device_ids), ('hostname', hostnames), ('ip_address', ips)):
        if not values:
            continue
        conditions.append(f"{field} IN ({', '.join('?' for _ in values)})")
        params.extend(values)
    if not conditions:
        return {}, {}, {}
    rows = conn.execute(
        'SELECT id, hostname, ip_address FROM devices WHERE ' + ' OR '.join(conditions),
        tuple(params),
    ).fetchall()
    by_id = {}
    by_hostname = {}
    by_ip = {}
    for row in rows:
        item = dict(row)
        by_id.setdefault(str(item.get('id') or ''), item)
        hostname = str(item.get('hostname') or '').strip()
        if hostname:
            by_hostname.setdefault(hostname, item)
        ip_address = str(item.get('ip_address') or '').strip()
        if ip_address:
            by_ip.setdefault(ip_address, item)
    return by_id, by_hostname, by_ip


def _active_alerts(conn, records):
    keys = list(dict.fromkeys(r['dedupe_key'] for r in records))
    if not keys:
        return {}
    rows = conn.execute(
        'SELECT id, dedupe_key, created_at FROM alert_events '
        f"WHERE dedupe_key IN ({', '.join('?' for _ in keys)}) AND resolved_at IS NULL "
        'ORDER BY dedupe_key, created_at ASC, id ASC',
        tuple(keys),
    ).fetchall()
    grouped = {}
    for row in rows:
        item = dict(row)
        grouped.setdefault(str(item.get('dedupe_key') or ''), []).append(item)
    return grouped


def _insert_event(conn, event):
    conn.execute(
        'INSERT INTO alert_events '
        '(id, dedupe_key, source, severity, title, message, device_id, '
        'interface_name, created_at, resolved_at, workflow_status, note, updated_at) '
        "VALUES (?, ?, 'grafana_alert', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            event['id'],
            event['dedupe_key'],
            event['severity'],
            event['title'],
            event['message'],
            event['device_id'],
            event['interface_name'],
            event['created_at'],
            event['resolved_at'],
            event['workflow_status'],
            '',
            event['updated_at'],
        ),
    )


def _activity_row(alert_id, event_type, from_state, to_state, dedupe_key, now):
    return (
        f'aact_{uuid.uuid4().hex[:16]}',
        alert_id,
        event_type,
        from_state,
        to_state,
        json.dumps({'source': 'grafana_alert', 'dedupe_key': dedupe_key}, ensure_ascii=False),
        now,
    )


def ingest(conn, payload):
    """写入一批 Grafana 告警并返回逐条处理结果。"""
    records = parse_payload(payload)
    # 按去重键串行化整段“查询-插入”：Grafana 重投时并发请求会排队，
    # 后到的一批能看到前一批刚写入的 open 告警，不会再插一条重复记录。
    for key in sorted({record['dedupe_key'] for record in records}):
        conn.execute('SELECT pg_advisory_xact_lock(hashtext(?))', (key,))
    by_id, by_hostname, by_ip = _device_maps(conn, records)
    active = _active_alerts(conn, records)

    new_events = {}
    updates = {}
    resolutions = {}
    activity_rows = []
    processed = []

    for record in records:
        dedupe_key = record['dedupe_key']
        device = None
        if record['supplied_device_id']:
            device = by_id.get(record['supplied_device_id'])
        if device is None and record['supplied_hostname']:
            device = by_hostname.get(record['supplied_hostname'])
        if device is None and record['ip_lookup']:
            device = by_ip.get(record['ip_lookup'])
        device_id = str(device.get('id')) if device else None

        rows = active.setdefault(dedupe_key, [])
        existing = rows[0] if rows else None
        now = record['now_utc']
        lifecycle = None
        alert_id = None

        if record['is_resolved']:
            if existing:
                alert_id = str(existing['id'])
                if alert_id in new_events:
                    event = new_events[alert_id]
                    event['resolved_at'] = now
                    event['workflow_status'] = 'resolved'
                    event['updated_at'] = now
                else:
                    resolutions[alert_id] = now
                rows.pop(0)
                lifecycle = 'resolved'
        elif existing:
            alert_id = str(existing['id'])
            if alert_id in new_events:
                event = new_events[alert_id]
                event['severity'] = record['severity']
                event['title'] = record['title']
                event['message'] = record['message']
                event['updated_at'] = now
            else:
                updates[alert_id] = (
                    record['severity'], record['title'], record['message'], now, alert_id,
                )
        else:
            alert_id = str(uuid.uuid4())
            new_events[alert_id] = {
                'id': alert_id,
                'dedupe_key': dedupe_key,
                'severity': record['severity'],
                'title': record['title'],
                'message': record['message'],
                'device_id': device_id,
                'interface_name': record['interface_name'],
                'created_at': record['starts_at'],
                'resolved_at': None,
                'workflow_status': 'open',
                'updated_at': now,
            }
            rows.append({'id': alert_id, 'dedupe_key': dedupe_key, 'created_at': record['starts_at']})
            rows.sort(key=lambda row: (str(row.get('created_at') or ''), str(row.get('id') or '')))
            lifecycle = 'active'

        if lifecycle:
            activity_rows.append(_activity_row(
                alert_id,
                'OPENED' if lifecycle == 'active' else 'RESOLVED',
                None if lifecycle == 'active' else 'open',
                'open' if lifecycle == 'active' else 'resolved',
                dedupe_key,
                now,
            ))

        processed.append({
            'title': record['title'],
            'dedupe_key': dedupe_key,
            'status': 'resolved' if record['is_resolved'] else 'active',
            'alert_id': alert_id,
        })

    try:
        for event in new_events.values():
            _insert_event(conn, event)
        for severity, title, message, updated_at, alert_id in updates.values():
            conn.execute(
                'UPDATE alert_events SET severity = ?, title = ?, message = ?, updated_at = ? '
                'WHERE id = ?',
                (severity, title, message, updated_at, alert_id),
            )
        for alert_id, resolved_at in resolutions.items():
            conn.execute(
                "UPDATE alert_events SET resolved_at = ?, workflow_status = 'resolved', "
                'updated_at = ? WHERE id = ?',
                (resolved_at, resolved_at, alert_id),
            )
        for row in activity_rows:
            conn.execute(
                'INSERT INTO alert_activity '
                '(id, alert_id, event_type, from_state, to_state, metadata_json, created_at) '
                'VALUES (?, ?, ?, ?, ?, ?, ?)',
                row,
            )
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001 - 回滚失败不覆盖原始异常
            pass
        raise

    return {
        'status': 'ok',
        'received_count': len(records),
        'processed': processed,
    }


__all__ = ['MAX_ALERTS', 'ingest', 'parse_payload']
