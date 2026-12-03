"""配置 Diff 合规扫描。

按设备取最新有效运行配置快照，用启用中的 ``config_compliance_rules``
规则做合规评估，并把汇总与命中明细写入 ``config_compliance_scan_results``。
只回传汇总与命中描述，不返回配置原文或原始异常。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from . import compliance_rule_ops

MAX_DEVICES = 500
_DEVICE_COLUMNS = 'id, hostname, vendor, platform, role, site'


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _engine():
    from netops.engine.services.config_diff_analysis_service import evaluate_compliance
    from netops.engine.services.config_snapshot_storage import read_snapshot_content

    return {
        'evaluate_compliance': evaluate_compliance,
        'read_snapshot_content': read_snapshot_content,
    }


def _device_ids(payload):
    raw = payload.get('device_ids')
    if raw in (None, ''):
        return []
    if not isinstance(raw, (list, tuple)):
        raise ValueError('device_ids 必须是数组。')
    ids = []
    seen = set()
    for item in raw:
        value = str(item or '').strip()
        if not value or value in seen:
            continue
        seen.add(value)
        ids.append(value)
    if len(ids) > MAX_DEVICES:
        raise ValueError(f'单次最多扫描 {MAX_DEVICES} 台设备。')
    return ids


def scan(conn, payload, user):
    """扫描指定设备或全部设备，返回逐台合规结果并写入扫描记录。"""
    payload = payload if isinstance(payload, dict) else {}
    device_ids = _device_ids(payload)
    if device_ids:
        placeholders = ', '.join('?' for _ in device_ids)
        rows = conn.execute(
            f'SELECT {_DEVICE_COLUMNS} FROM devices '
            f'WHERE id IN ({placeholders}) ORDER BY hostname',
            tuple(device_ids),
        ).fetchall()
    else:
        rows = conn.execute(
            f'SELECT {_DEVICE_COLUMNS} FROM devices ORDER BY hostname LIMIT {MAX_DEVICES}',
        ).fetchall()

    rules = [
        rule for rule in compliance_rule_ops.list_rules(conn)['items']
        if rule.get('enabled')
    ]
    engine = _engine()
    username = str(getattr(user, 'username', '') or '')
    now = _now()
    items = []
    completed = 0
    for raw_device in rows or []:
        device = compliance_rule_ops._row_dict(raw_device)
        device_id = str(device.get('id') or '')
        hostname = str(device.get('hostname') or '')
        snapshot = conn.execute(
            'SELECT * FROM config_snapshots '
            'WHERE device_id = ? '
            "AND COALESCE(config_type, 'running') = 'running' "
            "AND COALESCE(integrity_status, 'unknown') NOT IN ('invalid', 'corrupt') "
            'ORDER BY timestamp DESC LIMIT 1',
            (device_id,),
        ).fetchone()
        if not snapshot:
            items.append({
                'device_id': device_id,
                'hostname': hostname,
                'status': 'no_valid_snapshot',
            })
            continue
        try:
            content = engine['read_snapshot_content'](snapshot)
            result = engine['evaluate_compliance'](content, rules, device)
        except Exception:  # noqa: BLE001 - 单台失败不影响其他设备
            items.append({
                'device_id': device_id,
                'hostname': hostname,
                'status': 'error',
                'message': '配置快照读取或解析失败。',
            })
            continue

        scan_id = str(uuid.uuid4())
        snapshot_row = compliance_rule_ops._row_dict(snapshot)
        findings = result.get('findings') or []
        conn.execute(
            'INSERT INTO config_compliance_scan_results ('
            'id, device_id, snapshot_id, compliant_count, noncompliant_count, '
            'compliance_rate, findings_json, status, created_by, created_at'
            ") VALUES (?, ?, ?, ?, ?, ?, ?, 'completed', ?, ?)",
            (
                scan_id,
                device_id,
                str(snapshot_row.get('id') or ''),
                int(result.get('compliant_count') or 0),
                int(result.get('noncompliant_count') or 0),
                result.get('compliance_rate') or 0,
                json.dumps(findings, ensure_ascii=False),
                username,
                now,
            ),
        )
        completed += 1
        items.append({
            'id': scan_id,
            'device_id': device_id,
            'hostname': hostname,
            'status': 'completed',
            'compliant_count': int(result.get('compliant_count') or 0),
            'noncompliant_count': int(result.get('noncompliant_count') or 0),
            'compliance_rate': result.get('compliance_rate') or 0,
            'findings': findings,
        })

    conn.commit()
    return {
        'items': items,
        'total': len(items),
        'completed': completed,
    }
