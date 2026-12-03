"""SNMP 内置指标目录浏览（只读）。

引擎 ``monitoring_oid_catalog`` 内置了基线（通用接口/系统）与各厂商模块变体的
OID 指标定义，编译采集配置时只使用基线变体。运维在新建模块/变体或核对 OID 时
需要看到这份目录，并判断某个内置模块是否已导入本地目录。本模块只读内置目录，
用本地 ``snmp_modules``/``snmp_module_variants`` 标注导入状态；不写库、不连接
设备、不调用采集器。
"""
from __future__ import annotations

from typing import Any, Mapping

MAX_KEY_TEXT = 160
MAX_NAME_TEXT = 200
MAX_TEXT = 300
MAX_OID_TEXT = 120
MAX_SEARCH_TEXT = 64
MAX_METRICS = 200
MAX_LIST_ITEMS = 60
MAX_ENUM_VALUES = 20
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MAX_PAGE_NUMBER = 10000

LOCAL_STATES = ('imported', 'missing')


def _text(value, limit=MAX_TEXT) -> str:
    return ' '.join(str(value or '').split())[:limit]


def _int(value, default=0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _text_list(value, limit=MAX_LIST_ITEMS) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    items = [_text(item, MAX_NAME_TEXT) for item in value]
    return [item for item in items if item][:limit]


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


def _catalog() -> list[dict[str, Any]]:
    from netops.engine.services import monitoring_oid_catalog

    return monitoring_oid_catalog.iter_builtin_catalog()


def _catalog_version() -> str:
    from netops.engine.services import monitoring_oid_catalog

    return _text(monitoring_oid_catalog.OID_CATALOG_VERSION, 32)


def _local_snapshot(conn) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """读取本地模块/变体的键与启用状态，用于标注内置目录导入情况。"""
    modules: dict[str, dict[str, Any]] = {}
    variants: dict[str, dict[str, Any]] = {}
    if conn is None:
        return modules, variants
    for row in conn.execute('SELECT module_key, enabled FROM snmp_modules').fetchall():
        item = _row_dict(row)
        key = _text(item.get('module_key'))
        if key:
            modules[key] = {'enabled': bool(item.get('enabled'))}
    rows = conn.execute(
        'SELECT variant_key, enabled, status FROM snmp_module_variants',
    ).fetchall()
    for row in rows:
        item = _row_dict(row)
        key = _text(item.get('variant_key'))
        if key:
            variants[key] = {
                'enabled': bool(item.get('enabled')),
                'status': _text(item.get('status'), 32).upper(),
            }
    return modules, variants


def _local_state(module_key, variant_key, local_modules, local_variants) -> dict[str, Any]:
    module = local_modules.get(module_key) or {}
    variant = local_variants.get(variant_key) or {}
    return {
        'module_exists': bool(module),
        'module_enabled': bool(module.get('enabled')),
        'variant_exists': bool(variant),
        'variant_enabled': bool(variant.get('enabled')),
        'variant_status': str(variant.get('status') or ''),
        'imported': bool(module) or bool(variant),
    }


def _variant_config(variant) -> dict[str, Any]:
    config = variant.get('oid_config') if isinstance(variant, Mapping) else None
    return config if isinstance(config, Mapping) else {}


def _metrics(config) -> list[Mapping]:
    metrics = config.get('metrics') if isinstance(config, Mapping) else None
    if not isinstance(metrics, list):
        return []
    return [item for item in metrics if isinstance(item, Mapping)]


def _variant_summary(variant) -> dict[str, Any]:
    variant = variant if isinstance(variant, Mapping) else {}
    config = _variant_config(variant)
    walk = config.get('walk') if isinstance(config.get('walk'), list) else []
    get = config.get('get') if isinstance(config.get('get'), list) else []
    return {
        'variant_key': _text(variant.get('variant_key'), MAX_KEY_TEXT),
        'display_name': _text(variant.get('display_name'), MAX_NAME_TEXT),
        'status': _text(variant.get('status') or 'DRAFT', 32).upper(),
        'enabled': variant.get('enabled') is not False,
        'mib_bundle_id': _text(variant.get('mib_bundle_id'), MAX_KEY_TEXT),
        'supported_platforms': _text_list(variant.get('supported_platforms')),
        'supported_models': _text_list(variant.get('supported_models')),
        'supported_version_scope': _text_list(variant.get('supported_version_scope')),
        'max_repetitions': _int(variant.get('max_repetitions')),
        'retries': _int(variant.get('retries')),
        'request_timeout_ms': _int(variant.get('request_timeout_ms')),
        'scrape_timeout_ms': _int(variant.get('scrape_timeout_ms')),
        'metric_count': len(_metrics(config)),
        'walk_count': len(walk),
        'get_count': len(get),
    }


def _module_summary(module) -> dict[str, Any]:
    module = module if isinstance(module, Mapping) else {}
    return {
        'id': _text(module.get('id'), MAX_KEY_TEXT),
        'module_key': _text(module.get('module_key'), MAX_KEY_TEXT),
        'display_name': _text(module.get('display_name'), MAX_NAME_TEXT),
        'vendor': _text(module.get('vendor'), 64),
        'cli_platform': _text(module.get('cli_platform'), 64),
        'feature_domain': _text(module.get('feature_domain'), 64),
        'metric_group': _text(module.get('metric_group'), 64),
        'description': _text(module.get('description'), MAX_TEXT),
        'walk_fingerprint': _text(module.get('walk_fingerprint'), MAX_KEY_TEXT),
        'enabled': module.get('enabled') is not False,
        'variant': _variant_summary(module.get('variant')),
    }


def _search_haystack(module, variant) -> str:
    """把模块、变体与指标名/OID 拼成小写搜索串，支持按指标检索模块。"""
    module = module if isinstance(module, Mapping) else {}
    variant = variant if isinstance(variant, Mapping) else {}
    parts = [
        module.get('module_key'), module.get('display_name'), module.get('vendor'),
        module.get('cli_platform'), module.get('feature_domain'),
        module.get('metric_group'), module.get('description'),
        variant.get('variant_key'), variant.get('display_name'),
        variant.get('mib_bundle_id'),
    ]
    for metric in _metrics(_variant_config(variant)):
        parts.append(metric.get('name'))
        parts.append(metric.get('oid'))
    return ' '.join(str(item or '') for item in parts).casefold()


def _matches(module, variant, keyword, vendor, feature_domain) -> bool:
    module = module if isinstance(module, Mapping) else {}
    if vendor and _text(module.get('vendor'), 64).casefold() != vendor:
        return False
    if feature_domain and _text(module.get('feature_domain'), 64).casefold() != feature_domain:
        return False
    if keyword and keyword not in _search_haystack(module, variant):
        return False
    return True


def _page_number(value, default, maximum) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    if number < 1:
        return default
    return min(number, maximum)


def _summary(catalog, local_modules, local_variants) -> dict[str, Any]:
    variants = [
        module.get('variant')
        for module in catalog
        if isinstance(module.get('variant'), Mapping)
    ]
    summaries = [_variant_summary(variant) for variant in variants]
    return {
        'catalog_version': _catalog_version(),
        'module_count': len(catalog),
        'variant_count': len(variants),
        'enabled_variant_count': sum(1 for item in summaries if item['enabled']),
        'vendor_count': len({
            _text(module.get('vendor'), 64) for module in catalog
            if _text(module.get('vendor'), 64)
        }),
        'metric_count': sum(item['metric_count'] for item in summaries),
        'local_module_count': len(local_modules),
        'local_variant_count': len(local_variants),
        'imported_module_count': sum(
            1 for module in catalog
            if _text(module.get('module_key')) in local_modules
        ),
        'imported_variant_count': sum(
            1 for summary in summaries
            if summary['variant_key'] in local_variants
        ),
    }


def list_catalog(conn, search='', vendor='', feature_domain='', local_state='',
                 page=1, page_size=DEFAULT_PAGE_SIZE) -> dict[str, Any]:
    """按搜索词、厂商、指标域与本地状态过滤内置目录并分页。"""
    keyword = _text(search, MAX_SEARCH_TEXT).casefold()
    vendor_key = _text(vendor, 64).casefold()
    domain_key = _text(feature_domain, 64).casefold()
    state = _text(local_state, 32).casefold()
    if state and state not in LOCAL_STATES:
        raise ValueError('local_state 仅支持 imported 或 missing。')
    page = _page_number(page, 1, MAX_PAGE_NUMBER)
    page_size = _page_number(page_size, DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE)

    catalog = _catalog()
    local_modules, local_variants = _local_snapshot(conn)

    items = []
    for module in catalog:
        if not isinstance(module, Mapping):
            continue
        variant = module.get('variant')
        if not _matches(module, variant, keyword, vendor_key, domain_key):
            continue
        summary = _module_summary(module)
        summary['local'] = _local_state(
            summary['module_key'], summary['variant']['variant_key'],
            local_modules, local_variants,
        )
        if state == 'imported' and not summary['local']['imported']:
            continue
        if state == 'missing' and summary['local']['imported']:
            continue
        items.append(summary)

    total = len(items)
    start = (page - 1) * page_size
    return {
        'items': items[start:start + page_size],
        'total': total,
        'page': page,
        'page_size': page_size,
        'catalog_version': _catalog_version(),
        'summary': _summary(catalog, local_modules, local_variants),
        'vendors': sorted({
            _text(module.get('vendor'), 64) for module in catalog
            if _text(module.get('vendor'), 64)
        }),
        'feature_domains': sorted({
            _text(module.get('feature_domain'), 64) for module in catalog
            if _text(module.get('feature_domain'), 64)
        }),
    }


def _metric_item(metric) -> dict[str, Any]:
    item = {
        'name': _text(metric.get('name'), MAX_KEY_TEXT),
        'oid': _text(metric.get('oid'), MAX_OID_TEXT),
        'type': _text(metric.get('type'), 32),
        'help': _text(metric.get('help'), MAX_TEXT),
    }
    if metric.get('unit'):
        item['unit'] = _text(metric.get('unit'), 32)
    if metric.get('source_name'):
        item['source_name'] = _text(metric.get('source_name'), MAX_KEY_TEXT)
    indexes = metric.get('indexes')
    labels = []
    if isinstance(indexes, list):
        for index in indexes:
            if isinstance(index, Mapping) and index.get('labelname'):
                labels.append(_text(index.get('labelname'), 64))
    if labels:
        item['indexes'] = labels[:MAX_LIST_ITEMS]
    lookups = metric.get('lookups')
    if isinstance(lookups, list) and lookups:
        item['lookup_count'] = len(lookups)
    enum_values = metric.get('enum_values')
    if isinstance(enum_values, Mapping) and enum_values:
        item['enum_values'] = {
            str(key): _text(value, 64)
            for key, value in list(enum_values.items())[:MAX_ENUM_VALUES]
        }
    return item


def get_catalog_entry(conn, module_key) -> dict[str, Any]:
    """返回单个内置模块的变体配置、指标清单与本地导入状态。"""
    key = _text(module_key, MAX_KEY_TEXT)
    if not key:
        raise ValueError('module_key 不能为空。')

    module = None
    for item in _catalog():
        if isinstance(item, Mapping) and _text(item.get('module_key')) == key:
            module = item
            break
    if module is None:
        raise LookupError('内置指标目录中不存在该模块。')

    local_modules, local_variants = _local_snapshot(conn)
    summary = _module_summary(module)
    summary['local'] = _local_state(
        summary['module_key'], summary['variant']['variant_key'],
        local_modules, local_variants,
    )

    config = _variant_config(module.get('variant'))
    metrics = [_metric_item(metric) for metric in _metrics(config)]
    walk = config.get('walk') if isinstance(config.get('walk'), list) else []
    get = config.get('get') if isinstance(config.get('get'), list) else []
    summary['oid_config'] = {
        'schema_version': _text(config.get('schema_version'), 16),
        'mib_sources': _text_list(config.get('mib_sources')),
        'walk': _text_list(walk),
        'get': _text_list(get),
        'metrics': metrics[:MAX_METRICS],
        'metrics_truncated': len(metrics) > MAX_METRICS,
    }
    return summary
