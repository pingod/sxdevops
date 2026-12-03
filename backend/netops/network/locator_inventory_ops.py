"""ARP 手动采集与 IP 资产明细的适配层。

引擎 ``run_arp_sweep_async`` 自带跨进程租约与逐设备结果，``get_ip_inventory``
直接读取 ``ip_inventory`` 表；这里只做编排、中文提示与字段白名单，不改变
引擎的采集语义。
"""
from __future__ import annotations

from typing import Any, Callable

_ARP_ENTRY_FIELDS = (
    'ip', 'mac', 'vlan_id', 'vrf', 'vendor', 'interface',
    'device', 'device_id', 'source', 'collection_scope',
    'cached_at', 'freshness',
)
_DEVICE_RESULT_FIELDS = (
    'device_id', 'device', 'entry_count', 'transport', 'status', 'failure_class',
)
_INVENTORY_ENTRY_FIELDS = (
    'ip', 'mask', 'device_id', 'device_name', 'interface', 'type',
    'last_seen', 'site_name',
)
_SWEEP_FIELDS = (
    'collection_run_id', 'eligible_devices', 'total_eligible_devices',
    'skipped_backoff_devices', 'batch_size', 'max_batch_size',
    'devices_with_entries', 'collected_entries', 'elapsed_seconds',
    'skipped', 'skip_reason',
)


def _pick(source: dict, fields) -> dict:
    return {field: source.get(field) for field in fields if field in source}


def _sweep_summary(sweep: dict) -> dict:
    summary = _pick(sweep, _SWEEP_FIELDS)
    results = sweep.get('device_results')
    summary['device_results'] = [
        _pick(item, _DEVICE_RESULT_FIELDS)
        for item in (results if isinstance(results, list) else [])
        if isinstance(item, dict)
    ]
    return summary


def _sweep_message(sweep: dict, table: dict) -> str:
    if sweep.get('skipped'):
        return '已有 ARP 采集正在运行或当前无法获取采集锁，本次触发已跳过；请稍后刷新或重试。'
    collected = int(sweep.get('collected_entries') or 0)
    eligible = int(sweep.get('eligible_devices') or 0)
    results = sweep.get('device_results') or []
    failed = sum(1 for item in results if item.get('status') == 'failed')
    no_data = sum(1 for item in results if item.get('status') == 'no_data')
    total = int(table.get('total') or 0)
    if collected:
        suffix = f'其中 {failed} 台失败、{no_data} 台无条目。' if failed or no_data else ''
        return f'本次从 {eligible} 台设备采集到 {collected} 条 ARP 记录，当前共 {total} 条。{suffix}'
    if eligible:
        return (
            f'已检查 {eligible} 台设备，但本次没有解析到新的 ARP 记录'
            f'（失败 {failed} 台、无条目 {no_data} 台）；当前表保留 {total} 条历史数据。'
        )
    return '当前没有配置可用于 ARP 采集的在线设备。'


def _arp_table_view(table: dict) -> dict:
    entries = []
    for item in table.get('entries') or []:
        if not isinstance(item, dict):
            continue
        row = _pick(item, _ARP_ENTRY_FIELDS)
        row['device_name'] = item.get('device') or item.get('device_name') or ''
        entries.append(row)
    return {
        'total': int(table.get('total') or len(entries)),
        'out_of_scope_total': int(table.get('out_of_scope_total') or 0),
        'ttl_seconds': int(table.get('ttl_seconds') or 0),
        'sweep_interval_seconds': int(table.get('sweep_interval_seconds') or 0),
        'entries': entries,
        'timestamp': table.get('timestamp') or '',
    }


def trigger_arp_sweep(runner: Callable[[Any], Any]) -> dict:
    """执行一次全量 ARP 采集，成功后投影终端证据并回读 ARP 表。"""
    from netops.engine.services import ip_locator_service

    sweep = runner(ip_locator_service.run_arp_sweep_async()) or {}
    if isinstance(sweep, dict) and not sweep.get('skipped'):
        ip_locator_service.project_endpoint_evidence()
    table = ip_locator_service.get_arp_table() or {}
    return {
        'success': True,
        'message': _sweep_message(sweep if isinstance(sweep, dict) else {}, table),
        'sweep': _sweep_summary(sweep if isinstance(sweep, dict) else {}),
        'data': _arp_table_view(table),
    }


def ip_inventory() -> dict:
    """读取 ``ip_inventory`` 表并汇总类型/站点分布。"""
    from netops.engine.services import ip_locator_service

    payload = ip_locator_service.get_ip_inventory() or {}
    entries = [
        _pick(item, _INVENTORY_ENTRY_FIELDS)
        for item in (payload.get('entries') or [])
        if isinstance(item, dict)
    ]
    return {
        'total': int(payload.get('total') or len(entries)),
        'type_stats': payload.get('type_stats') or {},
        'site_stats': payload.get('site_stats') or {},
        'entries': entries,
        'table_name': payload.get('table_name') or 'ip_inventory',
        'columns': list(payload.get('columns') or []),
        'generated_at': payload.get('timestamp') or '',
    }
