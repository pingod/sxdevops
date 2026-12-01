"""SNMP 采集模块、采集计划与采集器的控制面写操作。

采集计划的保存只负责控制面配置与校验；实际生成 SNMP exporter 配置并下发
仍由引擎的编译/发布流程负责。计划预览会按当前在线设备计算覆盖范围，
让保存后的采集计划在调度前即可核对。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

MODULE_FIELDS = (
    'display_name', 'vendor', 'cli_platform', 'feature_domain',
    'description', 'metric_group', 'walk_fingerprint', 'enabled',
)
VARIANT_LIST_FIELDS = (
    'supported_models', 'supported_version_scope', 'verified_models',
    'verified_versions', 'supported_platforms',
)
VARIANT_FIELDS = (
    'display_name', 'status', 'enabled', 'max_repetitions', 'retries',
    'request_timeout_ms', 'scrape_timeout_ms', 'mib_bundle_id', 'mib_hash',
    'oid_config_json', *VARIANT_LIST_FIELDS,
)
VARIANT_STATUSES = ('DRAFT', 'TESTED', 'PUBLISHED')
COLLECTOR_FIELDS = (
    'name', 'code', 'site_id', 'collector_type', 'management_address',
    'remote_write_endpoint', 'max_concurrency', 'queue_disk_limit_mb', 'enabled',
)
CANONICAL_PLAN_ID = 'plan-generic-ifmib'
CANONICAL_PLAN_NAMES = {'SNMP 基线采集计划', 'Generic IF-MIB baseline'}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _json_value(value, default):
    if isinstance(value, (dict, list)):
        return value
    try:
        parsed = json.loads(value or '')
    except (TypeError, ValueError):
        return default
    return parsed if isinstance(parsed, type(default)) else default


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def is_canonical_plan(plan) -> bool:
    return (
        str(plan.get('id') or '') == CANONICAL_PLAN_ID
        or str(plan.get('name') or '') in CANONICAL_PLAN_NAMES
    )


def _module_map(modules):
    return {str(row.get('module_key') or ''): row for row in modules if row.get('module_key')}


def _variant_map(variants):
    return {str(row.get('variant_key') or ''): row for row in variants if row.get('variant_key')}


def validate_plan_config(config, modules, variants):
    """校验采集计划模块选择，返回规范化后的 config。

    规则：至少一个模块；模块必须存在且启用；变体必须存在并属于该模块；
    interval/scrape_timeout 必须为正整数秒且 timeout 小于 interval。
    """
    from netops.engine.services.monitoring_compiler import CompileError, duration_seconds

    if not isinstance(config, dict):
        raise ValueError('采集计划配置必须是对象。')
    entries = config.get('modules')
    if not isinstance(entries, list) or not entries:
        raise ValueError('采集计划至少选择一个采集模块。')
    module_map = _module_map(modules)
    variant_map = _variant_map(variants)
    cleaned = []
    for index, raw in enumerate(entries, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f'第 {index} 个采集模块配置不合法。')
        module_key = str(raw.get('module') or raw.get('module_key') or '').strip()
        if not module_key:
            raise ValueError(f'第 {index} 个采集模块缺少 module。')
        module = module_map.get(module_key)
        if not module:
            raise ValueError(f'采集模块不存在：{module_key}')
        if not bool(module.get('enabled')):
            raise ValueError(f'采集模块未启用：{module_key}')
        variant_key = str(raw.get('variant') or raw.get('variant_key') or '').strip()
        if variant_key:
            variant = variant_map.get(variant_key)
            if not variant:
                raise ValueError(f'采集变体不存在：{variant_key}')
            if str(variant.get('module_id') or '') != str(module.get('id') or ''):
                raise ValueError(f'采集变体 {variant_key} 不属于模块 {module_key}')
        try:
            interval = duration_seconds(raw.get('interval', 60), field='interval')
            timeout = duration_seconds(raw.get('scrape_timeout', 20), field='scrape_timeout')
        except CompileError as exc:
            raise ValueError(f'采集周期不合法：{exc}') from exc
        if timeout >= interval:
            raise ValueError(f'采集超时（{timeout}s）必须小于采集间隔（{interval}s）：{module_key}')
        item = dict(raw)
        item['module'] = module_key
        if variant_key:
            item['variant'] = variant_key
        item['enabled'] = raw.get('enabled', True) is not False
        cleaned.append(item)
    normalized = dict(config)
    normalized['modules'] = cleaned
    return normalized


def normalize_plan_payload(payload, modules, variants):
    name = str(payload.get('name') or '').strip()
    if not name:
        raise ValueError('采集计划名称不能为空。')
    config = payload.get('config')
    if config is None:
        config = {}
    normalized = validate_plan_config(config, modules, variants)
    return {
        'name': name[:160],
        'cli_platform': str(payload.get('cli_platform') or '')[:120],
        'description': str(payload.get('description') or ''),
        'config': normalized,
        'enabled': payload.get('enabled', True) is not False,
    }


def build_plan_preview(plan, devices, modules, variants):
    """按在线设备计算采集计划覆盖范围（只读，不建立连接）。"""
    from netops.engine.services.monitoring_compiler import (
        plan_entry_match_reason,
        plan_entry_matches_device,
        plan_target_matches_device,
        variant_match_reason,
        variant_matches_device,
    )

    entries = plan.get('modules') if isinstance(plan, dict) else []
    if not isinstance(entries, list):
        entries = []
    module_map = _module_map(modules)
    variant_map = _variant_map(variants)
    matched_devices = []
    matched_variants = {}
    for raw_device in devices:
        device = dict(raw_device)
        if not plan_target_matches_device(device, plan):
            continue
        selected = []
        for raw_entry in entries:
            if not isinstance(raw_entry, dict) or raw_entry.get('enabled', True) is False:
                continue
            if not plan_entry_matches_device(raw_entry, device):
                continue
            variant_key = str(raw_entry.get('variant') or raw_entry.get('variant_key') or '')
            module_key = str(raw_entry.get('module') or raw_entry.get('module_key') or '')
            variant = variant_map.get(variant_key) or {}
            module = module_map.get(module_key) or {}
            if variant and not variant_matches_device(variant, device, module):
                continue
            selected.append(raw_entry)
        if not selected:
            continue
        reasons = set()
        for entry in selected:
            variant_key = str(entry.get('variant') or entry.get('variant_key') or '')
            module_key = str(entry.get('module') or entry.get('module_key') or '')
            variant = variant_map.get(variant_key) or {}
            module = module_map.get(module_key) or {}
            if variant_key:
                matched_variants[variant_key] = matched_variants.get(variant_key, 0) + 1
            reason = plan_entry_match_reason(entry, device)
            variant_reason = variant_match_reason(variant, device, module)
            reasons.add(
                reason if variant_reason == 'variant scope unrestricted'
                else f'{reason}; {variant_reason}'
            )
        matched_devices.append({
            'id': device.get('id'),
            'hostname': device.get('hostname') or device.get('id'),
            'vendor': device.get('vendor') or '',
            'platform': device.get('platform') or device.get('cli_platform') or '',
            'variants': sorted({
                str(entry.get('variant') or entry.get('variant_key') or '')
                for entry in selected
                if entry.get('variant') or entry.get('variant_key')
            }),
            'match_reasons': sorted(reasons),
        })
    coverage = {
        'target_count': len(matched_devices),
        'variant_hits': matched_variants,
        'online_devices': len(devices),
        'unmatched_online_devices': max(len(devices) - len(matched_devices), 0),
    }
    return {
        'plan': {**plan, 'coverage': coverage},
        'devices': matched_devices,
        'coverage': coverage,
    }


def serialize_plan(row):
    item = dict(row)
    item['config'] = _json_value(item.pop('config_json', '{}'), {})
    item['enabled'] = bool(item.get('enabled'))
    item['is_canonical'] = is_canonical_plan(item)
    item['module_count'] = len(item['config'].get('modules') or []) if isinstance(item['config'], dict) else 0
    return item


def list_modules(conn, search='', enabled=None):
    clauses = []
    values = []
    keyword = str(search or '').strip()
    if keyword:
        clauses.append('(module_key ILIKE ? OR display_name ILIKE ? OR vendor ILIKE ?)')
        values.extend([f'%{keyword}%'] * 3)
    if enabled is not None:
        clauses.append('enabled = ?')
        values.append(1 if enabled else 0)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    rows = conn.execute(
        f'SELECT * FROM snmp_modules {where} ORDER BY module_key', tuple(values),
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item['enabled'] = bool(item.get('enabled'))
        item['built_in'] = bool(item.get('built_in'))
        items.append(item)
    return {'items': items, 'total': len(items)}


def get_module(conn, module_id):
    row = conn.execute('SELECT * FROM snmp_modules WHERE id = ?', (module_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item['enabled'] = bool(item.get('enabled'))
    item['built_in'] = bool(item.get('built_in'))
    return item


def create_module(conn, payload):
    module_key = str(payload.get('module_key') or '').strip()
    display_name = str(payload.get('display_name') or '').strip()
    if not module_key:
        raise ValueError('模块键不能为空。')
    if not display_name:
        raise ValueError('模块名称不能为空。')
    now = _now()
    module_id = f'module-{uuid.uuid4().hex[:16]}'
    try:
        conn.execute(
            """INSERT INTO snmp_modules
               (id, module_key, display_name, vendor, cli_platform, feature_domain,
                description, metric_group, walk_fingerprint, enabled, built_in,
                created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)""",
            (module_id, module_key[:160], display_name[:200],
             str(payload.get('vendor') or ''), str(payload.get('cli_platform') or ''),
             str(payload.get('feature_domain') or ''), str(payload.get('description') or ''),
             str(payload.get('metric_group') or ''), str(payload.get('walk_fingerprint') or ''),
             1 if payload.get('enabled', True) is not False else 0, now, now),
        )
        conn.commit()
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        if 'unique' in str(exc).casefold() or 'duplicate' in str(exc).casefold():
            raise ValueError(f'采集模块 {module_key} 已存在。') from exc
        raise
    return get_module(conn, module_id)


def update_module(conn, module_id, payload):
    current = get_module(conn, module_id)
    if not current:
        raise LookupError('采集模块不存在。')
    updates = {}
    for field in MODULE_FIELDS:
        if field not in payload:
            continue
        if field == 'enabled':
            updates[field] = 1 if payload.get(field) is not False else 0
        else:
            updates[field] = payload.get(field)
    if not updates:
        raise ValueError('没有可更新的模块字段。')
    updates['updated_at'] = _now()
    assignments = ', '.join(f'{field} = ?' for field in updates)
    conn.execute(
        f'UPDATE snmp_modules SET {assignments} WHERE id = ?',
        tuple(updates.values()) + (module_id,),
    )
    conn.commit()
    return get_module(conn, module_id)


def list_plans_referencing_module(conn, module_key):
    names = []
    for row in conn.execute(
        'SELECT id, name, config_json FROM monitoring_collection_plans',
    ).fetchall():
        item = dict(row)
        config = _json_value(item.get('config_json'), {})
        entries = config.get('modules') if isinstance(config, dict) else []
        if any(
            str(entry.get('module') or entry.get('module_key') or '') == str(module_key)
            for entry in entries if isinstance(entry, dict)
        ):
            names.append(str(item.get('name') or item.get('id') or ''))
    return names


def delete_module(conn, module_id):
    current = get_module(conn, module_id)
    if not current:
        raise LookupError('采集模块不存在。')
    if current.get('built_in'):
        raise PermissionError('内置采集模块不能删除，可停用。')
    references = list_plans_referencing_module(conn, current.get('module_key'))
    if references:
        raise ValueError(f"采集模块仍被采集计划引用：{', '.join(references[:5])}")
    conn.execute('DELETE FROM snmp_modules WHERE id = ?', (module_id,))
    conn.commit()
    return {'id': module_id, 'deleted': True}


def list_variants(conn, module_id=None):
    if module_id:
        rows = conn.execute(
            'SELECT * FROM snmp_module_variants WHERE module_id = ? ORDER BY variant_key',
            (module_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            'SELECT * FROM snmp_module_variants ORDER BY variant_key',
        ).fetchall()
    return {'items': [serialize_variant(row) for row in rows], 'total': len(rows)}


def _variant_oid_config(payload):
    value = payload.get('oid_config')
    if value is None:
        value = payload.get('oid_config_json')
    if value in (None, ''):
        return {}
    if isinstance(value, str):
        value = _json_value(value, {})
    if not isinstance(value, dict):
        raise ValueError('OID 配置必须是对象。')
    return value


def _variant_list(value, field):
    if value in (None, ''):
        return []
    if isinstance(value, str):
        value = value.replace('，', ',').split(',')
    if not isinstance(value, (list, tuple)):
        raise ValueError(f'{field}必须是列表。')
    items = []
    for entry in value:
        text = str(entry or '').strip()
        if text and text not in items:
            items.append(text[:200])
    return items


def _variant_int(value, field, default, minimum):
    if value in (None, ''):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{field}必须是整数。') from exc
    if number < minimum:
        raise ValueError(f'{field}不能小于 {minimum}。')
    return number


def _variant_status(value):
    status = str(value or 'DRAFT').strip().upper()
    if status not in VARIANT_STATUSES:
        raise ValueError('变体状态仅支持 DRAFT、TESTED、PUBLISHED。')
    return status


def serialize_variant(row, include_config=False):
    item = dict(row)
    for field in VARIANT_LIST_FIELDS:
        item[field] = _json_value(item.get(field), [])
    item['enabled'] = bool(item.get('enabled'))
    raw_config = item.pop('oid_config_json', '{}')
    if include_config:
        item['oid_config'] = _json_value(raw_config, {})
    return item


def get_variant(conn, variant_id):
    row = conn.execute(
        'SELECT * FROM snmp_module_variants WHERE id = ?', (variant_id,),
    ).fetchone()
    if not row:
        return None
    return serialize_variant(row, include_config=True)


def create_variant(conn, payload):
    module_id = str(payload.get('module_id') or '').strip()
    variant_key = str(payload.get('variant_key') or '').strip()
    display_name = str(payload.get('display_name') or '').strip()
    if not module_id:
        raise ValueError('采集模块不能为空。')
    if not variant_key:
        raise ValueError('变体键不能为空。')
    if not display_name:
        raise ValueError('变体名称不能为空。')
    if not get_module(conn, module_id):
        raise LookupError('采集模块不存在。')
    status = _variant_status(payload.get('status'))
    now = _now()
    variant_id = f'variant-{uuid.uuid4().hex[:16]}'
    values = {
        'module_id': module_id,
        'variant_key': variant_key[:160],
        'display_name': display_name[:200],
        'status': status,
        'enabled': 1 if payload.get('enabled', True) is not False else 0,
        'max_repetitions': _variant_int(payload.get('max_repetitions'), '最大重复次数', 25, 1),
        'retries': _variant_int(payload.get('retries'), '重试次数', 2, 0),
        'request_timeout_ms': _variant_int(payload.get('request_timeout_ms'), '请求超时', 3000, 100),
        'scrape_timeout_ms': _variant_int(payload.get('scrape_timeout_ms'), '采集超时', 20000, 100),
        'mib_bundle_id': str(payload.get('mib_bundle_id') or '')[:160],
        'mib_hash': str(payload.get('mib_hash') or '')[:128],
        'oid_config_json': json.dumps(_variant_oid_config(payload), ensure_ascii=False, sort_keys=True),
    }
    if values['scrape_timeout_ms'] <= values['request_timeout_ms']:
        raise ValueError('采集超时必须大于请求超时。')
    for field in VARIANT_LIST_FIELDS:
        values[field] = json.dumps(
            _variant_list(payload.get(field), field), ensure_ascii=False,
        )
    columns = ('id', *values, 'created_at', 'updated_at')
    try:
        conn.execute(
            f"INSERT INTO snmp_module_variants ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' for _ in columns)})",
            (variant_id, *values.values(), now, now),
        )
        conn.commit()
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        if 'unique' in str(exc).casefold() or 'duplicate' in str(exc).casefold():
            raise ValueError(f'采集变体 {variant_key} 已存在。') from exc
        raise
    return get_variant(conn, variant_id)


def update_variant(conn, variant_id, payload):
    current = get_variant(conn, variant_id)
    if not current:
        raise LookupError('采集变体不存在。')
    updates = {}
    if 'module_id' in payload:
        module_id = str(payload.get('module_id') or '').strip()
        if not module_id:
            raise ValueError('采集模块不能为空。')
        if not get_module(conn, module_id):
            raise LookupError('采集模块不存在。')
        updates['module_id'] = module_id
    if 'display_name' in payload:
        display_name = str(payload.get('display_name') or '').strip()
        if not display_name:
            raise ValueError('变体名称不能为空。')
        updates['display_name'] = display_name[:200]
    if 'status' in payload:
        updates['status'] = _variant_status(payload.get('status'))
    if 'enabled' in payload:
        updates['enabled'] = 1 if payload.get('enabled') is not False else 0
    int_fields = (
        ('max_repetitions', '最大重复次数', 1),
        ('retries', '重试次数', 0),
        ('request_timeout_ms', '请求超时', 100),
        ('scrape_timeout_ms', '采集超时', 100),
    )
    for field, label, minimum in int_fields:
        if field in payload:
            updates[field] = _variant_int(
                payload.get(field), label, current.get(field), minimum,
            )
    if 'mib_bundle_id' in payload:
        updates['mib_bundle_id'] = str(payload.get('mib_bundle_id') or '')[:160]
    if 'mib_hash' in payload:
        updates['mib_hash'] = str(payload.get('mib_hash') or '')[:128]
    if 'oid_config' in payload or 'oid_config_json' in payload:
        updates['oid_config_json'] = json.dumps(
            _variant_oid_config(payload), ensure_ascii=False, sort_keys=True,
        )
    for field in VARIANT_LIST_FIELDS:
        if field in payload:
            updates[field] = json.dumps(
                _variant_list(payload.get(field), field), ensure_ascii=False,
            )
    if not updates:
        raise ValueError('没有可更新的变体字段。')
    request_timeout = updates.get('request_timeout_ms', current.get('request_timeout_ms'))
    scrape_timeout = updates.get('scrape_timeout_ms', current.get('scrape_timeout_ms'))
    if _int(scrape_timeout) <= _int(request_timeout):
        raise ValueError('采集超时必须大于请求超时。')
    updates['updated_at'] = _now()
    assignments = ', '.join(f'{field} = ?' for field in updates)
    conn.execute(
        f'UPDATE snmp_module_variants SET {assignments} WHERE id = ?',
        tuple(updates.values()) + (variant_id,),
    )
    conn.commit()
    return get_variant(conn, variant_id)


def list_plans_referencing_variant(conn, variant_key):
    names = []
    for row in conn.execute(
        'SELECT id, name, config_json FROM monitoring_collection_plans',
    ).fetchall():
        item = dict(row)
        config = _json_value(item.get('config_json'), {})
        entries = config.get('modules') if isinstance(config, dict) else []
        if any(
            str(entry.get('variant') or entry.get('variant_key') or '') == str(variant_key)
            for entry in entries if isinstance(entry, dict)
        ):
            names.append(str(item.get('name') or item.get('id') or ''))
    return names


def count_variant_assignments(conn, variant_id):
    row = conn.execute(
        'SELECT COUNT(*) AS total FROM monitoring_collection_assignments '
        'WHERE module_variant_id = ?',
        (variant_id,),
    ).fetchone()
    return _int(dict(row).get('total') if row else 0)


def delete_variant(conn, variant_id):
    current = get_variant(conn, variant_id)
    if not current:
        raise LookupError('采集变体不存在。')
    references = list_plans_referencing_variant(conn, current.get('variant_key'))
    if references:
        raise ValueError(f"采集变体仍被采集计划引用：{', '.join(references[:5])}")
    assignments = count_variant_assignments(conn, variant_id)
    if assignments:
        raise ValueError(f'采集变体仍被 {assignments} 条采集分配引用，请先重新编译采集计划。')
    conn.execute('DELETE FROM snmp_module_variants WHERE id = ?', (variant_id,))
    conn.commit()
    return {'id': variant_id, 'deleted': True}


def list_plans(conn, search=''):
    keyword = str(search or '').strip()
    if keyword:
        rows = conn.execute(
            'SELECT * FROM monitoring_collection_plans '
            'WHERE name ILIKE ? OR cli_platform ILIKE ? ORDER BY name',
            (f'%{keyword}%', f'%{keyword}%'),
        ).fetchall()
    else:
        rows = conn.execute(
            'SELECT * FROM monitoring_collection_plans ORDER BY name',
        ).fetchall()
    return [serialize_plan(row) for row in rows]


def get_plan(conn, plan_id):
    row = conn.execute(
        'SELECT * FROM monitoring_collection_plans WHERE id = ?', (plan_id,),
    ).fetchone()
    if not row:
        return None
    return serialize_plan(row)


def _load_plan_inputs(conn):
    modules = [dict(row) for row in conn.execute('SELECT * FROM snmp_modules').fetchall()]
    variants = [dict(row) for row in conn.execute('SELECT * FROM snmp_module_variants').fetchall()]
    return modules, variants


def create_plan(conn, payload):
    modules, variants = _load_plan_inputs(conn)
    normalized = normalize_plan_payload(payload, modules, variants)
    plan_id = f'plan-{uuid.uuid4().hex[:16]}'
    now = _now()
    try:
        conn.execute(
            """INSERT INTO monitoring_collection_plans
               (id, name, cli_platform, description, config_json, enabled,
                created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (plan_id, normalized['name'], normalized['cli_platform'],
             normalized['description'], json.dumps(normalized['config'], ensure_ascii=False),
             1 if normalized['enabled'] else 0, now, now),
        )
        conn.commit()
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        if 'unique' in str(exc).casefold() or 'duplicate' in str(exc).casefold():
            raise ValueError(f"采集计划名称已存在：{normalized['name']}") from exc
        raise
    return get_plan(conn, plan_id)


def update_plan(conn, plan_id, payload):
    if not get_plan(conn, plan_id):
        raise LookupError('采集计划不存在。')
    modules, variants = _load_plan_inputs(conn)
    normalized = normalize_plan_payload(payload, modules, variants)
    try:
        conn.execute(
            """UPDATE monitoring_collection_plans
                  SET name = ?, cli_platform = ?, description = ?, config_json = ?,
                      enabled = ?, updated_at = ?
                WHERE id = ?""",
            (normalized['name'], normalized['cli_platform'], normalized['description'],
             json.dumps(normalized['config'], ensure_ascii=False),
             1 if normalized['enabled'] else 0, _now(), plan_id),
        )
        conn.commit()
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        if 'unique' in str(exc).casefold() or 'duplicate' in str(exc).casefold():
            raise ValueError(f"采集计划名称已存在：{normalized['name']}") from exc
        raise
    return get_plan(conn, plan_id)


def delete_plan(conn, plan_id):
    current = get_plan(conn, plan_id)
    if not current:
        raise LookupError('采集计划不存在。')
    if current.get('is_canonical'):
        raise PermissionError('基线采集计划不能删除，可停用或修改模块。')
    removed = 0
    try:
        cursor = conn.execute(
            'DELETE FROM monitoring_collection_assignments '
            'WHERE source_type = ? AND source_plan_id = ?',
            ('PLAN', plan_id),
        )
        removed = getattr(cursor, 'rowcount', 0) or 0
        conn.execute('DELETE FROM monitoring_collection_plans WHERE id = ?', (plan_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {'id': plan_id, 'deleted': True, 'removed_assignment_count': removed}


def preview_plan(conn, plan_id):
    plan = get_plan(conn, plan_id)
    if not plan:
        raise LookupError('采集计划不存在。')
    modules, variants = _load_plan_inputs(conn)
    devices = [
        dict(row) for row in conn.execute(
            """SELECT d.*,
                      COALESCE(NULLIF(s.site_name, ''), NULLIF(s.site_code, ''),
                               CASE WHEN SUBSTR(COALESCE(d.site, ''), 1, 5) = 'site-'
                                    THEN '' ELSE COALESCE(d.site, '') END, '') AS site_name
                 FROM devices d
                 LEFT JOIN sites s ON (s.id = d.site_id OR s.id = d.site
                                       OR s.site_code = d.site OR s.site_name = d.site)
                WHERE (d.status IS NULL OR LOWER(d.status) = 'online')
                ORDER BY d.hostname
                LIMIT 5000""",
        ).fetchall()
    ]
    preview = build_plan_preview(plan['config'], devices, modules, variants)
    enabled_collectors = conn.execute(
        'SELECT COUNT(*) FROM monitoring_collectors WHERE enabled = 1',
    ).fetchone()[0]
    preview['collectors_enabled'] = int(enabled_collectors or 0)
    preview['plan'] = {**plan, **preview['plan']}
    return preview


def list_collectors_raw(conn):
    rows = conn.execute('SELECT * FROM monitoring_collectors ORDER BY code').fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item['enabled'] = bool(item.get('enabled'))
        items.append(item)
    return items


def get_collector(conn, collector_id):
    row = conn.execute(
        'SELECT * FROM monitoring_collectors WHERE id = ?', (collector_id,),
    ).fetchone()
    if not row:
        return None
    item = dict(row)
    item['enabled'] = bool(item.get('enabled'))
    return item


def create_collector(conn, payload):
    name = str(payload.get('name') or '').strip()
    code = str(payload.get('code') or '').strip()
    if not name or not code:
        raise ValueError('采集器名称与编码不能为空。')
    collector_id = f'collector-{uuid.uuid4().hex[:16]}'
    now = _now()
    try:
        conn.execute(
            """INSERT INTO monitoring_collectors
               (id, name, code, site_id, collector_type, status, enabled,
                management_address, remote_write_endpoint, max_concurrency,
                queue_disk_limit_mb, last_config_status, software_version,
                vmagent_version, snmp_exporter_version, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 'UNKNOWN', ?, ?, ?, ?, ?, '', '', '', '', ?, ?)""",
            (collector_id, name[:160], code[:160], str(payload.get('site_id') or ''),
             str(payload.get('collector_type') or 'LOCAL'), 1 if payload.get('enabled', True) is not False else 0,
             str(payload.get('management_address') or ''),
             str(payload.get('remote_write_endpoint') or ''),
             max(1, min(_int(payload.get('max_concurrency'), 8), 1024)),
             max(128, min(_int(payload.get('queue_disk_limit_mb'), 2048), 1048576)),
             now, now),
        )
        conn.commit()
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        if 'unique' in str(exc).casefold() or 'duplicate' in str(exc).casefold():
            raise ValueError(f'采集器编码已存在：{code}') from exc
        raise
    return get_collector(conn, collector_id)


def update_collector(conn, collector_id, payload):
    if not get_collector(conn, collector_id):
        raise LookupError('采集器不存在。')
    updates = {}
    for field in COLLECTOR_FIELDS:
        if field not in payload:
            continue
        if field == 'enabled':
            updates[field] = 1 if payload.get(field) is not False else 0
        elif field == 'max_concurrency':
            updates[field] = max(1, min(_int(payload.get(field), 8), 1024))
        elif field == 'queue_disk_limit_mb':
            updates[field] = max(128, min(_int(payload.get(field), 2048), 1048576))
        else:
            updates[field] = payload.get(field)
    if not updates:
        raise ValueError('没有可更新的采集器字段。')
    updates['updated_at'] = _now()
    assignments = ', '.join(f'{field} = ?' for field in updates)
    conn.execute(
        f'UPDATE monitoring_collectors SET {assignments} WHERE id = ?',
        tuple(updates.values()) + (collector_id,),
    )
    conn.commit()
    return get_collector(conn, collector_id)


def delete_collector(conn, collector_id):
    current = get_collector(conn, collector_id)
    if not current:
        raise LookupError('采集器不存在。')
    if collector_id == 'telemetry-collector-local':
        raise PermissionError('Telemetry 本地采集器不能删除。')
    references = conn.execute(
        'SELECT COUNT(*) FROM telemetry_device_configs WHERE collector_id = ?',
        (collector_id,),
    ).fetchone()[0]
    if references:
        raise ValueError(f'采集器仍被 {int(references)} 个 Telemetry 设备配置引用。')
    conn.execute('DELETE FROM monitoring_collectors WHERE id = ?', (collector_id,))
    conn.commit()
    return {'id': collector_id, 'deleted': True}
