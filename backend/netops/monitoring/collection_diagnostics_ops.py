"""设备采集诊断：DNS、SSH TCP 与 SNMP 探测的参数校验与结果收敛。

引擎 ``collection_diagnostics_service.diagnose_device_collection`` 会解析设备
采集凭据并在有限超时内探测 DNS、管理端口与 SNMP，同时把结果写入
``device_collection_status`` 的 ``diagnostics`` 采集记录。这里只做参数校验、
结果裁剪与异常收敛。
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any

DEFAULT_TIMEOUT = 2.0
MIN_TIMEOUT = 0.5
MAX_TIMEOUT = 10.0
MAX_ERROR = 200
CHECK_KEYS = ('dns', 'ssh_tcp', 'snmp_udp')
CHECK_FIELDS = ('transport_status', 'port', 'duration_ms', 'credential_configured')


def _service():
    from netops.engine.services import collection_diagnostics_service

    return collection_diagnostics_service


def _timeout(value):
    if value is None or str(value).strip() == '':
        return DEFAULT_TIMEOUT
    try:
        timeout = float(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError('timeout_seconds 必须是数字。') from exc
    if timeout < MIN_TIMEOUT or timeout > MAX_TIMEOUT:
        raise ValueError(f'timeout_seconds 必须在 {MIN_TIMEOUT} 到 {MAX_TIMEOUT} 之间。')
    return timeout


def _run_async(coroutine):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    # 同步视图通常没有事件循环；若被异步上下文调用，转到独立线程执行。
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coroutine).result()


def _text(value, limit=MAX_ERROR):
    return str(value or '').strip()[:limit]


def _check_payload(item):
    if not isinstance(item, dict):
        return None
    payload = {
        'status': _text(item.get('status') or 'unknown', 32),
        'code': _text(item.get('code'), 80),
    }
    for field in CHECK_FIELDS:
        value = item.get(field)
        if value is not None and value != '':
            payload[field] = value
    addresses = item.get('addresses')
    if isinstance(addresses, list) and addresses:
        payload['addresses'] = [_text(address, 64) for address in addresses[:10]]
    if item.get('error'):
        payload['error'] = _text(item.get('error'))
    return payload


def _payload(result: dict[str, Any]) -> dict[str, Any]:
    checks = result.get('checks')
    checks = checks if isinstance(checks, dict) else {}
    cleaned = {}
    for key in CHECK_KEYS:
        payload = _check_payload(checks.get(key))
        if payload:
            cleaned[key] = payload
    failed = [key for key, item in cleaned.items() if item['status'] == 'failed']
    status = _text(result.get('status') or ('failed' if failed else 'success'), 32)
    return {
        'device_id': _text(result.get('device_id'), 64),
        'hostname': _text(result.get('hostname'), 128),
        'ip_address': _text(result.get('ip_address'), 64),
        'status': status,
        'checks': cleaned,
        'failed_checks': failed,
    }


def diagnose(data=None):
    """诊断单台设备的采集链路；设备不存在抛 LookupError。"""
    data = data if isinstance(data, dict) else {}
    device_id = _text(data.get('device_id'), 128)
    if not device_id:
        raise ValueError('device_id 不能为空。')
    timeout = _timeout(data.get('timeout_seconds'))
    result = _run_async(
        _service().diagnose_device_collection(device_id, timeout_seconds=timeout),
    )
    if not result:
        raise LookupError('设备不存在。')
    if not isinstance(result, dict):
        raise RuntimeError('采集诊断返回格式异常。')
    return _payload(result)