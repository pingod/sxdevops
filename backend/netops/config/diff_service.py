"""Wave 2 配置差异分析与黄金基线。

引擎侧负责结构化解析、风险规则与缓存版本常量；这里只做请求校验、
快照读取、缓存与结果组装，避免把 NEXORA 的 FastAPI 层搬进 sxdevops。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone


def _diff_engine():
    from netops.engine.services.config_diff_analysis_service import (
        NORMALIZATION_VERSION,
        PARSER_VERSION,
        RISK_RULE_VERSION,
        cache_key,
        compare_structured_configs,
        evaluate_compliance,
        safe_json,
        validate_snapshot_content,
    )

    return {
        'NORMALIZATION_VERSION': NORMALIZATION_VERSION,
        'PARSER_VERSION': PARSER_VERSION,
        'RISK_RULE_VERSION': RISK_RULE_VERSION,
        'cache_key': cache_key,
        'compare_structured_configs': compare_structured_configs,
        'evaluate_compliance': evaluate_compliance,
        'safe_json': safe_json,
        'validate_snapshot_content': validate_snapshot_content,
    }


def _read_snapshot_content(snapshot):
    from netops.engine.services.config_snapshot_storage import read_snapshot_content

    return read_snapshot_content(snapshot)


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_pair(conn, device_id, snapshot_a_id, snapshot_b_id):
    if not device_id:
        raise ValueError('device_id 不能为空')
    if not snapshot_a_id or not snapshot_b_id:
        raise ValueError('A/B 快照不能为空')
    if snapshot_a_id == snapshot_b_id:
        raise ValueError('A/B 不能选择同一份快照')
    device_row = conn.execute(
        '''
        SELECT id, hostname, ip_address, vendor, platform, version, role, site, status
        FROM devices WHERE id = ?
        ''',
        (device_id,),
    ).fetchone()
    if not device_row:
        raise LookupError('设备不存在')
    rows = conn.execute(
        'SELECT * FROM config_snapshots WHERE device_id = ? AND id IN (?, ?)',
        (device_id, snapshot_a_id, snapshot_b_id),
    ).fetchall()
    mapped = {row['id']: dict(row) for row in rows}
    if snapshot_a_id not in mapped or snapshot_b_id not in mapped:
        raise LookupError('A/B 快照不存在或不属于该设备')
    return dict(device_row), mapped[snapshot_a_id], mapped[snapshot_b_id]


def _correlate_sources(conn, device, snapshot_a, snapshot_b, has_changes):
    diff_engine = _diff_engine()
    correlations = []
    device_id = str(device['id'])
    orders = conn.execute(
        '''
        SELECT id, order_number, title, status, requester_username, actual_start,
               actual_end, updated_at
        FROM change_orders
        WHERE target_devices_json LIKE ?
        ORDER BY updated_at DESC LIMIT 10
        ''',
        (f'%{device_id}%',),
    ).fetchall()
    executions = conn.execute(
        '''
        SELECT pe.id, pe.scenario_name, pe.status, pe.author, pe.created_at,
               pe.updated_at
        FROM playbook_executions pe
        JOIN execution_device_results edr ON edr.execution_id = pe.id
        WHERE edr.device_id = ?
        ORDER BY pe.created_at DESC LIMIT 10
        ''',
        (device_id,),
    ).fetchall()
    audits = conn.execute(
        '''
        SELECT id, event_type, summary, actor_username, created_at
        FROM audit_events WHERE device_id = ?
        ORDER BY created_at DESC LIMIT 10
        ''',
        (device_id,),
    ).fetchall()
    try:
        target_time = datetime.fromisoformat(
            str(snapshot_b.get('timestamp') or '').replace('Z', '+00:00')
        )
        if target_time.tzinfo is None:
            target_time = target_time.replace(tzinfo=timezone.utc)
    except ValueError:
        target_time = datetime.now(timezone.utc)
    window = timedelta(hours=4)

    def within(value):
        try:
            parsed = datetime.fromisoformat(str(value or '').replace('Z', '+00:00'))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return abs(parsed - target_time) <= window
        except ValueError:
            return False

    for row in orders:
        timestamp = row['actual_end'] or row['actual_start'] or row['updated_at']
        if within(timestamp):
            correlations.append({
                'source_type': 'change_order',
                'source_id': row['id'],
                'label': f"{row['order_number']} · {row['title']}",
                'status': row['status'],
                'actor': row['requester_username'],
                'timestamp': timestamp,
            })
    for row in executions:
        if within(row['updated_at'] or row['created_at']):
            correlations.append({
                'source_type': 'automation_task',
                'source_id': row['id'],
                'label': row['scenario_name'] or 'Automation',
                'status': row['status'],
                'actor': row['author'],
                'timestamp': row['updated_at'] or row['created_at'],
            })
    for row in audits:
        if within(row['created_at']):
            correlations.append({
                'source_type': 'audit_event',
                'source_id': row['id'],
                'label': row['summary'],
                'status': row['event_type'],
                'actor': row['actor_username'],
                'timestamp': row['created_at'],
            })
    manual_links = conn.execute(
        '''
        SELECT source_type, source_id, source_label, linked_by, linked_at
        FROM config_diff_source_links
        WHERE device_id = ? AND snapshot_a_id = ? AND snapshot_b_id = ?
        ORDER BY linked_at DESC
        ''',
        (device_id, snapshot_a['id'], snapshot_b['id']),
    ).fetchall()
    correlations.extend([
        {
            'source_type': row['source_type'],
            'source_id': row['source_id'],
            'label': row['source_label'],
            'status': 'manually_linked',
            'actor': row['linked_by'],
            'timestamp': row['linked_at'],
        }
        for row in manual_links
    ])
    return {
        'correlations': correlations,
        'out_of_band_suspected': bool(has_changes and not correlations),
        'message': (
            '未在四小时窗口内找到平台任务、变更工单或审计事件，疑似带外变更。'
            if has_changes and not correlations
            else '已找到可能的变更来源。' if correlations
            else 'A/B 配置无变化。'
        ),
    }


def _compliance_rules(conn):
    diff_engine = _diff_engine()
    rows = conn.execute(
        'SELECT * FROM config_compliance_rules WHERE enabled = 1 ORDER BY severity, name'
    ).fetchall()
    return [
        {**dict(row), 'scope': diff_engine['safe_json'](row['scope_json'], {})}
        for row in rows
    ]


def analyze(conn, device_id, snapshot_a_id, snapshot_b_id, mode='normalized', force_refresh=False):
    diff_engine = _diff_engine()
    if mode not in {'normalized', 'raw'}:
        raise ValueError('mode 只能是 normalized 或 raw')
    device, snapshot_a, snapshot_b = load_pair(
        conn, device_id, snapshot_a_id, snapshot_b_id,
    )
    content_a = _read_snapshot_content(snapshot_a)
    content_b = _read_snapshot_content(snapshot_b)
    if not content_a or not content_b:
        raise ValueError('无法读取 A/B 快照内容')
    validation_a = diff_engine['validate_snapshot_content'](
        content_a, vendor=snapshot_a.get('vendor') or device.get('vendor') or '',
    )
    validation_b = diff_engine['validate_snapshot_content'](
        content_b, vendor=snapshot_b.get('vendor') or device.get('vendor') or '',
    )
    hash_a = snapshot_a.get('raw_hash') or validation_a['content_hash']
    hash_b = snapshot_b.get('raw_hash') or validation_b['content_hash']
    key = diff_engine['cache_key'](device_id, hash_a, hash_b, mode)
    if not force_refresh:
        cached = conn.execute(
            'SELECT result_json FROM config_diff_cache WHERE cache_key = ?', (key,),
        ).fetchone()
        if cached:
            result = json.loads(cached['result_json'])
            result['cache'] = {'hit': True, 'key': key}
            return result

    analysis = diff_engine['compare_structured_configs'](
        content_a,
        content_b,
        vendor=snapshot_b.get('vendor') or device.get('vendor') or '',
        device=device,
        mode=mode,
    )
    compliance = diff_engine['evaluate_compliance'](
        content_b, _compliance_rules(conn), device,
    )
    source = _correlate_sources(
        conn, device, snapshot_a, snapshot_b, analysis['has_changes'],
    )
    direction_reversed = str(snapshot_a.get('timestamp') or '') > str(
        snapshot_b.get('timestamp') or ''
    )
    config_types = {
        'a': snapshot_a.get('config_type') or 'running',
        'b': snapshot_b.get('config_type') or 'running',
    }
    snapshot_fields = (
        'id', 'timestamp', 'trigger', 'author', 'size', 'integrity_status',
        'validation_status', 'config_type', 'collection_source',
        'collection_task_id', 'change_ticket_id', 'raw_hash', 'line_count',
    )
    result = {
        'device': device,
        'snapshot_a': {field: snapshot_a.get(field) for field in snapshot_fields},
        'snapshot_b': {field: snapshot_b.get(field) for field in snapshot_fields},
        'direction': 'A_TO_B',
        'direction_reversed': direction_reversed,
        'validation': {'a': validation_a, 'b': validation_b},
        'config_types': config_types,
        'running_startup_sync': (
            not analysis['has_changes']
            if set(config_types.values()) == {'running', 'startup'}
            else None
        ),
        'compliance': compliance,
        'source_correlation': source,
        **analysis,
        'cache': {'hit': False, 'key': key},
    }
    now = _now()
    conn.execute(
        '''
        INSERT INTO config_diff_cache (
            cache_key, device_id, snapshot_a_id, snapshot_b_id, diff_mode,
            normalization_version, parser_version, risk_rule_version,
            result_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
          result_json = excluded.result_json,
          updated_at = excluded.updated_at
        ''',
        (
            key, device_id, snapshot_a_id, snapshot_b_id, mode,
            diff_engine['NORMALIZATION_VERSION'],
            diff_engine['PARSER_VERSION'],
            diff_engine['RISK_RULE_VERSION'],
            json.dumps(result, ensure_ascii=False), now, now,
        ),
    )
    conn.commit()
    return result


def inline_analysis(before_content, after_content, vendor='', device=None, mode='normalized'):
    if mode not in {'normalized', 'raw'}:
        raise ValueError('mode 只能是 normalized 或 raw')
    if not str(before_content or '').strip() or not str(after_content or '').strip():
        raise ValueError('A/B 配置内容不能为空')
    return _diff_engine()['compare_structured_configs'](
        before_content,
        after_content,
        vendor=vendor or '',
        device=device or {},
        mode=mode,
    )


def _format_markdown(result):
    summary = result['summary']
    lines = [
        '# 配置差异分析报告',
        '',
        f"- 设备：{result['device'].get('hostname')} ({result['device'].get('ip_address')})",
        f"- 方向：A `{result['snapshot_a'].get('timestamp')}` → B `{result['snapshot_b'].get('timestamp')}`",
        f"- 新增行：{summary['added_lines']}",
        f"- 删除行：{summary['removed_lines']}",
        f"- 变更对象：{summary['changed_objects']}",
        f"- 高风险变更：{summary['high_risk_changes']}",
        f"- 合规率：{result['compliance']['compliance_rate']}%",
        f"- 变更来源：{result['source_correlation']['message']}",
        '',
        '## 对象级变更',
        '',
    ]
    for item in result['objects']:
        lines.extend([
            f"### {item['object_type']} · {item['object_name']}",
            '',
            f"- 变化：{item['change_type']}",
            f"- 风险：{item['risk_level']} — {item['risk_reason']}",
            f"- 潜在影响：{item['potential_impact']}",
            '',
            '```diff',
            *[f'- {line}' for line in item['before_lines']],
            *[f'+ {line}' for line in item['after_lines']],
            '```',
            '',
        ])
    lines.extend(['## 统一差异', '', '```diff', *result['unified_diff'], '```', ''])
    return '\n'.join(lines)


def format_report(result, fmt='markdown', *, timestamp=None, prefix='config-diff'):
    """把已生成的 Diff 分析结果格式化为可下载内容。"""
    timestamp = timestamp or datetime.now().strftime('%Y%m%d_%H%M%S')
    if fmt == 'json':
        return (
            json.dumps(result, ensure_ascii=False, indent=2),
            'application/json; charset=utf-8',
            f'{prefix}-{timestamp}.json',
        )
    markdown = _format_markdown(result)
    if fmt == 'html':
        import html

        body = '<br>'.join(html.escape(line) for line in markdown.splitlines())
        document = (
            '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<title>配置差异分析报告</title><style>'
            'body{font-family:system-ui;margin:40px;color:#0f172a;line-height:1.65}'
            'pre{font-family:Consolas,monospace}</style></head>'
            f'<body>{body}</body></html>'
        )
        return (document, 'text/html; charset=utf-8', f'{prefix}-{timestamp}.html')
    return (markdown, 'text/markdown; charset=utf-8', f'{prefix}-{timestamp}.md')


def export_report(conn, device_id, snapshot_a_id, snapshot_b_id, mode='normalized', fmt='markdown'):
    result = analyze(
        conn, device_id, snapshot_a_id, snapshot_b_id, mode=mode,
        force_refresh=True,
    )
    return format_report(result, fmt)


def list_baselines(conn):
    rows = conn.execute(
        'SELECT * FROM config_golden_baselines ORDER BY enabled DESC, updated_at DESC'
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        try:
            item['scope'] = json.loads(item.get('scope_json') or '{}')
        except ValueError:
            item['scope'] = {}
        items.append(item)
    return items


def create_baseline(conn, payload, actor=''):
    name = str(payload.get('name') or '').strip()
    if not name:
        raise ValueError('基线名称不能为空')
    source_type = str(payload.get('source_type') or 'snapshot')
    if source_type not in {'snapshot', 'template', 'inline'}:
        raise ValueError('source_type 只能是 snapshot、template 或 inline')
    snapshot_id = str(payload.get('snapshot_id') or '').strip()
    expected_config = str(payload.get('expected_config') or '')
    if source_type == 'snapshot':
        if not snapshot_id:
            raise ValueError('快照型基线必须指定 snapshot_id')
        if not conn.execute(
            'SELECT 1 FROM config_snapshots WHERE id = ?', (snapshot_id,),
        ).fetchone():
            raise LookupError('基线快照不存在')
    if source_type == 'inline' and not expected_config.strip():
        raise ValueError('内置文本型基线不能为空')
    scope = payload.get('scope') or {}
    if not isinstance(scope, dict):
        raise ValueError('scope 必须是对象')
    now = _now()
    baseline_id = str(payload.get('id') or f'baseline-{uuid.uuid4().hex[:16]}')
    conn.execute(
        '''
        INSERT INTO config_golden_baselines (
            id, name, description, scope_json, source_type, snapshot_id,
            template_id, expected_config, enabled, created_by, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            baseline_id, name, str(payload.get('description') or ''), json.dumps(scope, ensure_ascii=False),
            source_type, snapshot_id, str(payload.get('template_id') or ''), expected_config,
            1 if payload.get('enabled', True) else 0, actor, now, now,
        ),
    )
    conn.commit()
    return {'id': baseline_id, 'success': True}


def delete_baseline(conn, baseline_id):
    cursor = conn.execute(
        'DELETE FROM config_golden_baselines WHERE id = ?', (baseline_id,),
    )
    if not cursor.rowcount:
        raise LookupError('黄金基线不存在')
    conn.commit()
    return {'success': True}


def compute_diff(old_text, new_text, normalize=True):
    """行级 unified diff，用于漂移详情与前端左右对照。"""
    if normalize:
        from netops.engine.config_backup_runner import _normalize_config_content

        old_text = _normalize_config_content(old_text)
        new_text = _normalize_config_content(new_text)
    import difflib

    old_lines = old_text.splitlines(keepends=True)
    new_lines = new_text.splitlines(keepends=True)
    diff = list(difflib.unified_diff(
        old_lines, new_lines, fromfile='baseline', tofile='current', lineterm='',
    ))
    added = sum(1 for line in diff if line.startswith('+') and not line.startswith('+++'))
    removed = sum(1 for line in diff if line.startswith('-') and not line.startswith('---'))
    blocks = []
    current_block = None
    for line in diff:
        if line.startswith('@@'):
            if current_block:
                blocks.append(current_block)
            current_block = {'header': line.strip(), 'lines': []}
        elif current_block is not None:
            if line.startswith('+'):
                current_block['lines'].append({'type': 'add', 'content': line[1:]})
            elif line.startswith('-'):
                current_block['lines'].append({'type': 'remove', 'content': line[1:]})
            else:
                current_block['lines'].append({'type': 'context', 'content': line.lstrip(' ')})
    if current_block:
        blocks.append(current_block)
    return {
        'added': added,
        'removed': removed,
        'changed': min(added, removed),
        'blocks': blocks,
        'has_drift': added > 0 or removed > 0,
    }