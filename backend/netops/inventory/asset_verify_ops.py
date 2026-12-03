"""物理资产（服务器）连通性验证。

对齐上游 ``GET /assets/{asset_id}/verify`` 的只做 ICMP + 管理端口 TCP 探测的
部分：管理地址只从资产记录读取，不接受请求体传入目标，也不读取或使用任何
凭据；因此这里不会尝试 SSH 登录，验证结论只表示「管理端口是否可达」。

安全约束：

- 只接受字面量 IP；回环、链路本地、组播、未指定、保留、云元数据地址与
  非 RFC1918/ULA 的私有地址一律拒绝。
- 目标校验发生在任何网络调用之前，避免把资产记录里的脏数据当成任意探测入口。
- 每个资产 60 秒内最多验证 10 次，进程内最多同时 4 个探测，超限返回 429。
"""
from __future__ import annotations

import ipaddress
import threading
import time
from collections import deque
from datetime import datetime, timezone

from . import asset_ops
from .device_tools import icmp_probe, tcp_probe

MAX_ASSET_ID = 128
DEFAULT_MANAGEMENT_PORT = 22
MAX_CONCURRENT = 4
RATE_LIMIT = 10
RATE_WINDOW_SECONDS = 60.0

_ALLOWED_PRIVATE_NETWORKS = (
    ipaddress.ip_network('10.0.0.0/8'),
    ipaddress.ip_network('172.16.0.0/12'),
    ipaddress.ip_network('192.168.0.0/16'),
    ipaddress.ip_network('fc00::/7'),
)
_CLOUD_METADATA_NETWORKS = (
    ipaddress.ip_network('169.254.169.254/32'),
    ipaddress.ip_network('100.100.100.200/32'),
)

_semaphore = threading.BoundedSemaphore(MAX_CONCURRENT)
_rate_lock = threading.Lock()
_rate_buckets: dict[str, deque] = {}


class AssetVerifyBusy(Exception):
    """并发或频率超限；视图层映射为 429。"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _asset_id(value) -> str:
    text = str(value or '').strip()
    if not text:
        raise ValueError('asset_id 不能为空。')
    if len(text) > MAX_ASSET_ID:
        raise ValueError(f'asset_id 长度不能超过 {MAX_ASSET_ID} 个字符。')
    return text


def validate_target(value) -> str:
    """校验资产管理地址；只接受可安全探测的字面量 IP。"""
    raw = str(value or '').strip()
    if not raw:
        raise ValueError('资产未配置管理 IP，无法验证连通性。')
    try:
        address = ipaddress.ip_address(raw)
    except ValueError as exc:
        raise ValueError('资产管理地址必须是有效的 IP 地址。') from exc
    if address.version != 4:
        raise ValueError('连通性验证目前仅支持 IPv4 管理地址。')

    mapped = getattr(address, 'ipv4_mapped', None)
    metadata_address = mapped or address
    if any(metadata_address in network for network in _CLOUD_METADATA_NETWORKS):
        raise ValueError('云元数据地址不允许进行连通性验证。')
    if (
        address.is_loopback
        or address.is_link_local
        or address.is_unspecified
        or address.is_multicast
        or address.is_reserved
    ):
        raise ValueError('环回、链路本地、组播、未指定或保留地址不允许进行连通性验证。')
    if address.is_private:
        if not any(address in network for network in _ALLOWED_PRIVATE_NETWORKS):
            raise ValueError('该私有或共享地址段不在允许的机房管理地址范围内。')
    elif not address.is_global:
        raise ValueError('该地址不在允许的连通性验证范围内。')
    return str(address)


def validate_port(value) -> int:
    try:
        port = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('管理端口必须是 1 到 65535 之间的整数。') from exc
    if not 1 <= port <= 65535:
        raise ValueError('管理端口必须是 1 到 65535 之间的整数。')
    return port


def _acquire(asset_id: str) -> None:
    if not _semaphore.acquire(blocking=False):
        raise AssetVerifyBusy('当前连通性验证请求过多，请稍后重试。')
    now = time.monotonic()
    try:
        with _rate_lock:
            bucket = _rate_buckets.setdefault(asset_id, deque())
            while bucket and now - bucket[0] > RATE_WINDOW_SECONDS:
                bucket.popleft()
            if len(bucket) >= RATE_LIMIT:
                raise AssetVerifyBusy('该资产验证过于频繁，请稍后重试。')
            bucket.append(now)
    except Exception:
        _semaphore.release()
        raise


def _release() -> None:
    _semaphore.release()


def verify_asset(conn, asset_id):
    """对单个物理资产做一次管理地址与管理端口的只读探测。"""
    asset_id = _asset_id(asset_id)
    asset = asset_ops.get_asset(conn, asset_id)
    if not asset:
        raise LookupError('物理资产不存在。')

    target = validate_target(asset.get('management_ip'))
    raw_port = asset.get('management_port')
    port = validate_port(
        DEFAULT_MANAGEMENT_PORT if raw_port in (None, '') else raw_port,
    )

    _acquire(asset_id)
    try:
        stages = [icmp_probe(target), tcp_probe(target, port)]
    finally:
        _release()

    stages = [stage for stage in stages if stage]
    tcp_stage = next((stage for stage in stages if stage.get('key') == 'tcp'), None)
    success = bool(tcp_stage and tcp_stage.get('ok'))
    message = (
        f'管理端口 {port} 可建立连接。'
        if success
        else f'管理端口 {port} 不可达，请检查地址、端口与网络策略。'
    )
    return {
        'asset_id': asset_id,
        'hostname': str(asset.get('hostname') or ''),
        'management_ip': target,
        'port': port,
        'success': success,
        'message': message,
        'stages': stages,
        'checked_at': _now(),
    }
