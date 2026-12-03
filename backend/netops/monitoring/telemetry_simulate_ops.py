"""Telemetry 订阅模拟推送验证。

引擎会按订阅绑定的协议档案构造官方 wire frame（华为 serviceArgs、H3C v3、
H3C v2 DialoutMsg），走完整的解码与归一化链路，并把运行态回写到订阅。
接口只返回安全摘要：不返回归一化后的原始样本行，也不返回指标库地址，
避免把内网地址与大批量数据带到前端或审计记录里。
"""
from __future__ import annotations

MAX_ID = 128
MAX_PATHS = 64
MAX_FRAMES = 32
MAX_SUMMARY_ITEMS = 20

FRAME_FIELDS = ('encoding', 'request_id', 'sensor_path', 'wire_bytes', 'sample_count')


def _text(value, limit: int = MAX_ID) -> str:
    return str(value or '').strip()[:limit]


def _int(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _float(value) -> float:
    try:
        return max(0.0, round(float(value or 0), 2))
    except (TypeError, ValueError):
        return 0.0


def _string_list(value, limit: int = MAX_PATHS) -> list[str]:
    items = value if isinstance(value, (list, tuple)) else []
    result = []
    for item in items:
        text = _text(item)
        if text:
            result.append(text)
        if len(result) >= limit:
            break
    return result


def _frames(value) -> list[dict]:
    items = value if isinstance(value, (list, tuple)) else []
    frames = []
    for item in items:
        if not isinstance(item, dict):
            continue
        frame = {}
        for field in FRAME_FIELDS:
            if field not in item:
                continue
            if field in {'wire_bytes', 'sample_count', 'request_id'}:
                frame[field] = _int(item.get(field))
            else:
                frame[field] = _text(item.get(field), 256)
        if frame:
            frames.append(frame)
        if len(frames) >= MAX_FRAMES:
            break
    return frames


def summarize(result) -> dict:
    """把引擎返回压缩成白名单摘要，丢弃原始样本行与指标库地址。"""
    result = result if isinstance(result, dict) else {}
    frames = _frames(result.get('decoded_frames'))
    runtime = result.get('runtime')
    return {
        'subscription_id': _text(result.get('subscription_id')),
        'device_id': _text(result.get('device_id')),
        'hostname': _text(result.get('hostname')),
        'vendor': _text(result.get('vendor')),
        'protocol_profile': _text(result.get('protocol_profile')),
        'wire_format': _text(result.get('wire_format'), 256),
        'simulated_paths': _string_list(result.get('simulated_paths')),
        'decoded_frames': frames,
        'frame_count': len(frames),
        'active_series': _int(result.get('active_series')),
        'sample_rate': _float(result.get('sample_rate')),
        'metrics_written_to_vm': bool(result.get('metrics_written_to_vm')),
        'runtime': runtime if isinstance(runtime, dict) else {},
        'success': True,
    }


def simulate(subscription_id, user):
    """触发一次模拟推送；返回脱敏摘要而不是引擎原始响应。"""
    subscription_id = _text(subscription_id)
    if not subscription_id:
        raise ValueError('订阅 ID 不能为空。')

    from netops.engine.services import telemetry_config_service

    result = telemetry_config_service.simulate_subscription_push(subscription_id, user)
    return summarize(result)
