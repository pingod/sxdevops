"""WAN 链路手动采集触发：全局范围校验、进程内频率/并发限制与结果投影。"""
from __future__ import annotations

import threading
import time
from typing import Any

from netops.engine.services.rack_scope_service import allowed_resource_scope

COOLDOWN_SECONDS = 30
MAX_CONCURRENT_RUNS = 1


class WanCollectionThrottled(RuntimeError):
    """同一账号在冷却窗口内重复触发。"""

    def __init__(self, message: str, retry_after: int = COOLDOWN_SECONDS):
        super().__init__(message)
        self.retry_after = int(retry_after)


class WanCollectionBusy(RuntimeError):
    """已有一次全局 WAN 采集在执行。"""


class _RunGate:
    """进程内并发与频率限制，避免手动触发把 WAN 采集打满。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._active = 0
        self._last_trigger: dict[str, float] = {}

    def begin(self, actor: str) -> None:
        now = time.monotonic()
        with self._lock:
            if self._active >= MAX_CONCURRENT_RUNS:
                raise WanCollectionBusy('已有 WAN 采集正在运行，请稍后重试。')
            last = self._last_trigger.get(actor)
            if last is not None and now - last < COOLDOWN_SECONDS:
                retry_after = max(1, int(COOLDOWN_SECONDS - (now - last)))
                raise WanCollectionThrottled(
                    f'WAN 采集触发过于频繁，请 {retry_after} 秒后再试。',
                    retry_after,
                )
            self._active += 1
            self._last_trigger[actor] = now

    def end(self) -> None:
        with self._lock:
            self._active = max(0, self._active - 1)

    def reset(self) -> None:
        with self._lock:
            self._active = 0
            self._last_trigger.clear()


_GATE = _RunGate()


def reset_for_tests() -> None:
    """清空进程内限流状态，供单元测试隔离。"""
    _GATE.reset()


def _actor(user) -> str:
    if not isinstance(user, dict):
        return ''
    return str(user.get('username') or user.get('id') or '').strip()


def _assert_global_scope(conn, user) -> None:
    scope = allowed_resource_scope(conn, user, 'wan_link', 'test')
    if (
        getattr(scope, 'site_ids', None) is not None
        or getattr(scope, 'device_group_ids', None) is not None
    ):
        raise PermissionError(
            '当前账号只被授予部分站点或设备组的 WAN 范围，无法触发全局 WAN 采集。',
        )


def _project(result: Any) -> dict:
    payload = result if isinstance(result, dict) else {}
    rows = payload.get('results') if isinstance(payload.get('results'), list) else []
    items = []
    counts: dict[str, int] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        status_text = str(row.get('collection_status') or 'unknown')
        counts[status_text] = counts.get(status_text, 0) + 1
        item = {
            'link_id': str(row.get('link_id') or ''),
            'collection_status': status_text,
            'health_status': str(row.get('health_status') or ''),
        }
        if row.get('error_code'):
            item['error_code'] = str(row.get('error_code'))
        if row.get('error_message'):
            item['error_message'] = str(row.get('error_message'))
        items.append(item)
    total = payload.get('total')
    if not isinstance(total, int) or total < 0:
        total = len(items)
    return {
        'ok': bool(payload.get('success', True)),
        'total': total,
        'counts': counts,
        'results': items,
    }


def trigger(conn, user) -> dict:
    """立即执行一次全局 WAN 链路采集并返回按链路汇总的结果。"""
    actor = _actor(user)
    if not actor:
        raise PermissionError('无法识别当前操作人，不能触发 WAN 采集。')
    _assert_global_scope(conn, user)
    _GATE.begin(actor)
    try:
        from netops.engine.services import wan_link_service

        result = wan_link_service.run_wan_collection_once()
    finally:
        _GATE.end()
    return _project(result)
