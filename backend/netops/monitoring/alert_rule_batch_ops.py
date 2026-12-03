"""告警规则批量启停与批量删除。

对齐上游 ``/alerts/rules/batch-toggle`` 与 ``/alerts/rules/batch-delete``：
逐条复用引擎 ``alert_rule_service`` 的读取、更新与删除，单条失败不影响其余；
启用前先拦截缺少告警执行器（``rule_supported`` 为假）的规则。
"""
from __future__ import annotations

MAX_RULES = 200
DEFAULT_TENANT_ID = 'tenant-default'


def _service():
    from netops.engine.services import alert_rule_service

    return alert_rule_service


def _rule_ids(value):
    if not isinstance(value, (list, tuple)):
        raise ValueError('rule_ids 必须是数组。')
    cleaned = []
    for raw in value:
        text = str(raw or '').strip()
        if text and text not in cleaned:
            cleaned.append(text)
    if not cleaned:
        raise ValueError('至少选择一条告警规则。')
    if len(cleaned) > MAX_RULES:
        raise ValueError(f'单次最多处理 {MAX_RULES} 条告警规则。')
    return cleaned


def batch_toggle(rule_ids, enabled, actor):
    ids = _rule_ids(rule_ids)
    service = _service()
    rules = []
    missing = 0
    for rule_id in ids:
        rule = service.get_rule(rule_id, DEFAULT_TENANT_ID)
        if not rule:
            missing += 1
            continue
        rules.append(rule)
    if enabled:
        unsupported = [
            rule for rule in rules if not rule.get('rule_supported', True)
        ]
        if unsupported:
            names = '、'.join(
                str(rule.get('name') or rule.get('id') or '') for rule in unsupported
            )
            raise ValueError(f'以下规则缺少可用的告警执行器，不能启用：{names}')
    updated = 0
    for rule in rules:
        if bool(rule.get('enabled')) == bool(enabled):
            continue
        service.update_rule(
            rule['id'],
            {'enabled': bool(enabled), 'updated_by': str(actor or 'system')},
            DEFAULT_TENANT_ID,
        )
        updated += 1
    return {
        'success': True,
        'updated_count': updated,
        'unchanged_count': len(rules) - updated,
        'skipped_count': missing,
    }


def batch_delete(rule_ids):
    ids = _rule_ids(rule_ids)
    service = _service()
    deleted = 0
    skipped = 0
    for rule_id in ids:
        rule = service.get_rule(rule_id, DEFAULT_TENANT_ID)
        if not rule:
            skipped += 1
            continue
        service.delete_rule(rule_id, DEFAULT_TENANT_ID)
        deleted += 1
    return {'success': True, 'deleted_count': deleted, 'skipped_count': skipped}
