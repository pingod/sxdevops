"""WAN 告警处理流与探测绑定。

页面通过本模块读写 `wan_alert_events` 与 `wan_probe_bindings`：
- 告警事件支持状态/级别/链路/关键字筛选，确认与关闭走引擎
  `update_wan_alert_workflow`，并写入引擎的 WAN 告警审计表；
- 探测绑定把 WAN 链路绑定到 `outbound_probe_targets`，支持用途
  （可用性/质量/应用）、默认路由或源地址路由、优先级与启停；
- 绑定与告警接口只返回链路/目标配置字段，不返回任何凭据或密钥。
"""
from __future__ import annotations

import ipaddress
import json

from netops.core.db import engine_connection

PROBE_PURPOSES = ('availability', 'quality', 'application')
PROBE_PURPOSE_LABELS = {
    'availability': '可用性',
    'quality': '质量',
    'application': '应用',
}
ROUTE_MODES = ('default', 'source_ip')
ALERT_STATUSES = ('firing', 'acknowledged', 'resolved', 'closed')
ALERT_SEVERITIES = ('critical', 'major', 'warning', 'info')
WORKFLOW_ACTIONS = ('acknowledge', 'close')
MAX_NOTE_LENGTH = 500
MAX_KEYWORD_LENGTH = 100


def _row(value):
    return value if isinstance(value, dict) else dict(value)


def _flag(value, default=True):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _priority(value):
    if value in (None, ''):
        return 100
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError('priority 必须是 1-1000 的整数') from None
    if not 1 <= number <= 1000:
        raise ValueError('priority 必须是 1-1000 的整数')
    return number


def _purpose(value, default='availability'):
    purpose = str(value or default).strip().lower()
    if purpose not in PROBE_PURPOSES:
        raise ValueError('purpose 必须是 availability、quality 或 application')
    return purpose


def _route_mode(value):
    mode = str(value or 'default').strip().lower()
    if mode not in ROUTE_MODES:
        raise ValueError('route_mode 必须是 default 或 source_ip')
    return mode


def _binding_item(value):
    item = _row(value)
    evidence = item.pop('route_evidence_json', None)
    if 'route_evidence' not in item:
        try:
            item['route_evidence'] = json.loads(evidence or '{}')
        except (TypeError, ValueError):
            item['route_evidence'] = {}
    item['enabled'] = _flag(item.get('enabled'), True)
    item['purpose_label'] = PROBE_PURPOSE_LABELS.get(
        str(item.get('purpose') or ''), str(item.get('purpose') or ''),
    )
    return item


def _alert_item(value):
    item = _row(value)
    details = item.get('details')
    if isinstance(details, str):
        try:
            item['details'] = json.loads(details or '{}')
        except ValueError:
            item['details'] = {}
    elif not isinstance(details, dict):
        item['details'] = {}
    return item


def list_probe_targets(conn=None, keyword=''):
    """列出可用于绑定的探测目标，不触发引擎的默认目标初始化。"""
    keyword = str(keyword or '').strip().lower()
    if len(keyword) > MAX_KEYWORD_LENGTH:
        raise ValueError('keyword 过长')
    if conn is None:
        with engine_connection() as owned:
            return list_probe_targets(owned, keyword)
    rows = conn.execute(
        '''SELECT id, target_name, host, probe_type, group_name, enabled, is_active
             FROM outbound_probe_targets
            ORDER BY group_name, target_name''',
    ).fetchall()
    items = []
    for value in rows:
        item = _row(value)
        if not _flag(item.get('enabled'), False) and not _flag(item.get('is_active'), False):
            continue
        text = ' '.join(
            str(item.get(field) or '')
            for field in ('target_name', 'host', 'probe_type', 'group_name')
        ).lower()
        if keyword and keyword not in text:
            continue
        items.append({
            'id': str(item.get('id') or ''),
            'target_name': str(item.get('target_name') or ''),
            'host': str(item.get('host') or ''),
            'probe_type': str(item.get('probe_type') or ''),
            'group_name': str(item.get('group_name') or ''),
            'enabled': _flag(item.get('enabled'), False) or _flag(item.get('is_active'), False),
        })
    return {'items': items, 'total': len(items)}


def list_probe_bindings(link_id='', target_id='', purpose=''):
    from netops.engine.services import wan_p2_service

    purpose_value = str(purpose or '').strip().lower()
    if purpose_value:
        purpose_value = _purpose(purpose_value)
    items = wan_p2_service.list_probe_bindings(
        str(link_id or ''), str(target_id or ''),
        tenant_id='', purpose=purpose_value,
    )
    normalized = [_binding_item(item) for item in items]
    return {'items': normalized, 'total': len(normalized)}


def save_probe_binding(data, actor, binding_id=None):
    from netops.engine.services import wan_p2_service

    data = data if isinstance(data, dict) else {}
    link_id = str(data.get('link_id') or '').strip()
    target_id = str(data.get('target_id') or '').strip()
    if not link_id or not target_id:
        raise ValueError('link_id 与 target_id 必填')
    route_mode = _route_mode(data.get('route_mode'))
    source_ip = str(data.get('source_ip') or '').strip()
    if route_mode == 'source_ip':
        if not source_ip:
            raise ValueError('使用源地址路由时必须填写 source_ip')
        try:
            ipaddress.ip_address(source_ip)
        except ValueError:
            raise ValueError('source_ip 必须是合法 IP 地址') from None
    payload = {
        'link_id': link_id,
        'target_id': target_id,
        'purpose': _purpose(data.get('purpose')),
        'route_mode': route_mode,
        'source_ip': source_ip,
        'priority': _priority(data.get('priority')),
        'enabled': _flag(data.get('enabled'), True),
    }
    result = wan_p2_service.upsert_probe_binding(payload, actor, binding_id)
    return _binding_item(result)


def delete_probe_binding(binding_id, actor):
    from netops.engine.services import wan_p2_service

    return bool(wan_p2_service.delete_probe_binding(str(binding_id), actor))


def list_alert_events(
    *,
    page=1,
    page_size=20,
    status='',
    severity='',
    site_id='',
    provider='',
    link_id='',
    keyword='',
    start_at='',
    end_at='',
):
    from netops.engine.services import wan_link_service

    status_value = str(status or '').strip().lower()
    if status_value and status_value not in ALERT_STATUSES:
        raise ValueError('status 必须是 firing、acknowledged、resolved 或 closed')
    severity_value = str(severity or '').strip().lower()
    if severity_value and severity_value not in ALERT_SEVERITIES:
        raise ValueError('severity 必须是 critical、major、warning 或 info')
    keyword = str(keyword or '').strip()
    if len(keyword) > MAX_KEYWORD_LENGTH:
        raise ValueError('keyword 过长')
    payload = wan_link_service.list_wan_alert_events(
        page=page,
        page_size=page_size,
        status=status_value,
        severity=severity_value,
        site_id=str(site_id or ''),
        provider=str(provider or ''),
        link_id=str(link_id or ''),
        keyword=keyword,
        start_at=str(start_at or ''),
        end_at=str(end_at or ''),
        tenant_id='',
    )
    items = [_alert_item(item) for item in payload.get('items') or []]
    return {**payload, 'items': items}


def update_alert_workflow(event_id, action, actor, note=''):
    from netops.engine.services import wan_p1_service

    action_value = str(action or '').strip().lower()
    if action_value not in WORKFLOW_ACTIONS:
        raise ValueError('action 必须是 acknowledge 或 close')
    note = str(note or '').strip()
    if len(note) > MAX_NOTE_LENGTH:
        raise ValueError('处理说明不能超过 500 个字符')
    scoped_actor = {**_row(actor), 'note': note}
    result = wan_p1_service.update_wan_alert_workflow(
        str(event_id), action_value, scoped_actor,
    )
    return _alert_item(result) if result else None