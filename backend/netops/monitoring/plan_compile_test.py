"""SNMP 采集计划编译自检（只读）。

采集计划保存时会校验模块/变体与采集周期，但目录后续可能被改动：模块被停用、
变体退回 DRAFT、或变体 OID 定义被删除。此时计划仍能打开，只是编译阶段才失败。
本模块对齐上游 ``POST /collection-plans/{plan_id}/compile-test``：按当前启用
目录对已保存计划做一次静态编译检查，一次性列出全部问题，不写库、不连接设备，
也不触发生成或下发。设备覆盖范围仍由计划预览负责。
"""
from __future__ import annotations

from typing import Any, Mapping

from . import snmp_service

MAX_PLAN_ID = 128
MAX_CHECKS = 50
MAX_ERRORS = 100
MAX_KEY_TEXT = 160
MAX_MESSAGE_TEXT = 300

PUBLISHED_VARIANT_STATUSES = ('TESTED', 'PUBLISHED')


def _text(value, limit=MAX_KEY_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _plan_id(value) -> str:
    text = str(value or '').strip()
    if not text:
        raise ValueError('plan_id 不能为空。')
    if len(text) > MAX_PLAN_ID:
        raise ValueError(f'plan_id 长度不能超过 {MAX_PLAN_ID} 个字符。')
    return text


def _row_dict(row) -> dict[str, Any]:
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _seconds(value, field, default):
    from netops.engine.services.monitoring_compiler import CompileError, duration_seconds

    try:
        return duration_seconds(value if value is not None else default, field=field), ''
    except CompileError as exc:
        return None, str(exc)


def _enabled_catalog(conn):
    modules = [
        _row_dict(row) for row in conn.execute(
            'SELECT * FROM snmp_modules WHERE enabled = 1',
        ).fetchall()
    ]
    variants = [
        _row_dict(row) for row in conn.execute(
            'SELECT * FROM snmp_module_variants WHERE enabled = 1',
        ).fetchall()
    ]
    return modules, variants


def _error(code, message, module_key='', variant_key=''):
    return {
        'code': code,
        'message': _text(message, MAX_MESSAGE_TEXT),
        'module_key': _text(module_key),
        'variant_key': _text(variant_key),
    }


def _check_entry(entry, module_map, variant_map):
    """校验单个模块条目，返回 (检查结果, 错误列表)。"""
    if not isinstance(entry, Mapping):
        return None, [_error('MODULE_ENTRY_INVALID', '采集模块配置不是对象。')]

    module_key = _text(entry.get('module') or entry.get('module_key'))
    variant_key = _text(entry.get('variant') or entry.get('variant_key'))
    module = module_map.get(module_key) or {}
    variant = variant_map.get(variant_key) or {} if variant_key else {}
    errors = []

    if not module:
        errors.append(_error(
            'MODULE_NOT_FOUND',
            f'采集模块不存在或未启用：{module_key or "未填写"}',
            module_key=module_key,
        ))
    if variant_key and not variant:
        errors.append(_error(
            'MODULE_VARIANT_NOT_FOUND',
            f'采集变体不存在或未启用：{variant_key}',
            module_key=module_key, variant_key=variant_key,
        ))

    variant_status = _text(variant.get('status') or 'DRAFT', 32).upper() if variant else ''
    if variant and variant_status not in PUBLISHED_VARIANT_STATUSES:
        errors.append(_error(
            'MODULE_VARIANT_NOT_PUBLISHED',
            f'采集变体未处于 TESTED/PUBLISHED 状态：{variant_key}（当前 {variant_status}）',
            module_key=module_key, variant_key=variant_key,
        ))

    interval, interval_error = _seconds(entry.get('interval'), 'interval', 60)
    timeout, timeout_error = _seconds(entry.get('scrape_timeout'), 'scrape_timeout', 20)
    if interval_error:
        errors.append(_error(
            'INTERVAL_INVALID',
            f'采集周期不合法：{module_key or variant_key}（{interval_error}）',
            module_key=module_key, variant_key=variant_key,
        ))
    elif timeout_error:
        errors.append(_error(
            'SCRAPE_TIMEOUT_INVALID',
            f'采集超时不合法：{module_key or variant_key}（{timeout_error}）',
            module_key=module_key, variant_key=variant_key,
        ))
    elif timeout >= interval:
        errors.append(_error(
            'TIMEOUT_INVALID',
            f'采集超时（{timeout}s）必须小于采集间隔（{interval}s）：{module_key or variant_key}',
            module_key=module_key, variant_key=variant_key,
        ))

    check = {
        'module_key': module_key,
        'variant_key': variant_key,
        'module_found': bool(module),
        'variant_found': bool(variant),
        'variant_status': variant_status,
        'interval': interval,
        'scrape_timeout': timeout,
        'ok': not errors,
    }
    return check, errors


def _render_errors(entries, modules, variants):
    """调用引擎编译器，返回 (已渲染变体键列表, 错误列表)。"""
    from netops.engine.services.monitoring_compiler import CompileError, render_exporter_modules

    assignments = []
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        assignments.append({
            'variant_key': _text(entry.get('variant') or entry.get('variant_key')),
            'enabled': entry.get('enabled', True) is not False,
        })
    try:
        rendered = render_exporter_modules(
            assignments, modules=modules, variants=variants,
        )
    except CompileError as exc:
        return [], [_error('COMPILE_ERROR', f'编译校验未通过：{exc}')]
    return sorted(str(key) for key in rendered.keys()), []


def _dedupe(errors):
    seen = set()
    unique = []
    for item in errors:
        key = (item.get('code'), item.get('message'))
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def compile_test_plan(conn, plan_id):
    """对已保存的采集计划做一次静态编译自检。"""
    plan_id = _plan_id(plan_id)
    plan = snmp_service.get_plan(conn, plan_id)
    if not plan:
        raise LookupError('SNMP 采集计划不存在。')

    config = plan.get('config') if isinstance(plan, Mapping) else {}
    config = config if isinstance(config, Mapping) else {}
    entries = config.get('modules') if isinstance(config.get('modules'), list) else []

    modules, variants = _enabled_catalog(conn)
    module_map = {
        _text(item.get('module_key')): item for item in modules if item.get('module_key')
    }
    variant_map = {
        _text(item.get('variant_key')): item for item in variants if item.get('variant_key')
    }

    errors = []
    if not entries:
        errors.append(_error('PLAN_HAS_NO_MODULES', '采集计划未配置任何采集模块。'))

    checks = []
    for entry in entries[:MAX_CHECKS]:
        check, entry_errors = _check_entry(entry, module_map, variant_map)
        if check:
            checks.append(check)
        errors.extend(entry_errors)

    exported_variants, render_problems = _render_errors(entries, modules, variants) if entries else ([], [])
    errors.extend(render_problems)
    errors = _dedupe(errors)

    return {
        'plan_id': plan_id,
        'plan_name': _text(plan.get('name'), 200),
        'plan_enabled': bool(plan.get('enabled')),
        'valid': not errors,
        'errors': errors[:MAX_ERRORS],
        'error_count': len(errors),
        'truncated': len(errors) > MAX_ERRORS,
        'checks': checks,
        'module_count': len(entries),
        'exported_module_count': len(exported_variants),
        'enabled_module_count': len(modules),
        'enabled_variant_count': len(variants),
    }
