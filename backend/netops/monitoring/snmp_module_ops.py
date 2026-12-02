"""SNMP 采集模块与变体的校验、测试与发布。

校验只读取已保存的 OID 配置并调用引擎编译器，不连接设备；测试在本地
复用同一套校验结果，发布则要求校验通过后才写入启用状态。
"""
from __future__ import annotations

from datetime import datetime, timezone

MAX_ERRORS = 10
MODULE_NO_VARIANT = 'MODULE_HAS_NO_ENABLED_VARIANT'
VARIANT_INVALID = 'VARIANT_OID_CONFIG_INVALID'


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _service():
    from . import snmp_service

    return snmp_service


def _compiler():
    from netops.engine.services import monitoring_compiler

    return monitoring_compiler


def _error_code(exc) -> str:
    text = str(exc) or 'OID_CONFIG_INVALID'
    code = text.split(':', 1)[0].strip()
    return code[:64] or 'OID_CONFIG_INVALID'


def _retries(value) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _raw_config(row):
    value = row.get('oid_config_json')
    if value in (None, ''):
        value = row.get('oid_config')
    return value if value not in (None, '') else {}


def _variant_rows(conn, module_id):
    rows = conn.execute(
        'SELECT * FROM snmp_module_variants WHERE module_id = ? ORDER BY variant_key',
        (module_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def validate_module(conn, module_id):
    """校验模块下所有启用变体，返回可展示的汇总结果。"""
    module_id = str(module_id or '').strip()
    if not module_id:
        raise ValueError('module_id 不能为空。')
    module = _service().get_module(conn, module_id)
    if not module:
        raise LookupError('SNMP 采集模块不存在。')

    enabled_rows = [
        row for row in _variant_rows(conn, module_id) if bool(row.get('enabled'))
    ]
    errors = []
    metric_count = 0
    for row in enabled_rows:
        key = str(row.get('variant_key') or row.get('id') or '')
        try:
            parsed = _compiler().validate_oid_config(_raw_config(row))
        except ValueError as exc:
            errors.append(f'{VARIANT_INVALID}:{key}:{_error_code(exc)}')
            continue
        metric_count += len(parsed.get('metrics') or [])
    if not enabled_rows:
        errors.insert(0, MODULE_NO_VARIANT)

    return {
        'module_id': module_id,
        'module_key': str(module.get('module_key') or ''),
        'valid': not errors,
        'variant_count': len(enabled_rows),
        'metric_count': metric_count,
        'errors': errors[:MAX_ERRORS],
    }


def test_module(conn, module_id):
    """在本地校验模块配置；结果结构与引擎测试接口保持一致。"""
    validation = validate_module(conn, module_id)
    error_code = None
    if not validation['valid']:
        if MODULE_NO_VARIANT in validation['errors']:
            error_code = MODULE_NO_VARIANT
        else:
            error_code = VARIANT_INVALID
    return {
        'module_id': validation['module_id'],
        'module_key': validation['module_key'],
        'status': 'SUCCESS' if validation['valid'] else 'FAILED',
        'variant_count': validation['variant_count'],
        'metric_count': validation['metric_count'],
        'samples': 0,
        'duration_seconds': 0,
        'error_code': error_code,
        'errors': validation['errors'],
    }


def publish_module(conn, module_id):
    """校验通过后启用模块，供采集计划引用。"""
    validation = validate_module(conn, module_id)
    if not validation['valid']:
        detail = '；'.join(validation['errors'][:3]) or '模块配置未通过校验。'
        raise ValueError(f'采集模块未通过校验：{detail}')
    conn.execute(
        'UPDATE snmp_modules SET enabled = 1, updated_at = ? WHERE id = ?',
        (_now(), validation['module_id']),
    )
    conn.commit()
    return {
        'status': 'PUBLISHED',
        'module_id': validation['module_id'],
        'module_key': validation['module_key'],
    }


def test_variant(conn, variant_id):
    """只校验变体自身的 OID 配置，不发起设备采集。"""
    variant = _service().get_variant(conn, variant_id)
    if not variant:
        raise LookupError('SNMP 采集变体不存在。')
    variant_key = str(variant.get('variant_key') or '')
    payload = {
        'variant_id': str(variant.get('id') or variant_id),
        'variant_key': variant_key,
        'status': 'SUCCESS',
        'samples': 0,
        'duration_seconds': 0,
        'snmp_retries': _retries(variant.get('retries')),
        'oid_metric_count': 0,
        'error_code': None,
    }
    try:
        parsed = _compiler().validate_oid_config(variant.get('oid_config') or {})
    except ValueError as exc:
        payload['status'] = 'FAILED'
        payload['error_code'] = _error_code(exc)
        return payload
    payload['oid_metric_count'] = len(parsed.get('metrics') or [])
    return payload


def publish_variant(conn, variant_id):
    """校验通过后把变体标记为已发布并启用。"""
    variant = _service().get_variant(conn, variant_id)
    if not variant:
        raise LookupError('SNMP 采集变体不存在。')
    variant_key = str(variant.get('variant_key') or '')
    try:
        _compiler().validate_oid_config(variant.get('oid_config') or {})
    except ValueError as exc:
        raise ValueError(
            f'采集变体 {variant_key} 的 OID 配置未通过校验：{_error_code(exc)}'
        ) from exc
    conn.execute(
        """UPDATE snmp_module_variants
           SET status = 'PUBLISHED', enabled = 1, updated_at = ?
           WHERE id = ?""",
        (_now(), str(variant.get('id') or variant_id)),
    )
    conn.commit()
    return {
        'status': 'PUBLISHED',
        'variant_id': str(variant.get('id') or variant_id),
        'variant_key': variant_key,
    }