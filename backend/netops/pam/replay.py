"""PAM 会话录像的浏览器内回放数据。

回放接口只返回服务端解析后的时间线，不把录像原文交给浏览器；输出与输入
统一做敏感信息脱敏，避免回放成为绕过下载审计的原文出口。

支持格式：

- ``.cast``：asciicast v2，首行为 JSON 头，后续每行 ``[time, code, data]``。
- ``.guac``：Guacamole 协议指令流（``len.value,len.value;``），提取
  ``sync``/``key``/``mouse``/``clipboard``/``blob`` 等指令组成时间线。
  图像帧只保留指令与字节数，不在服务端解码，浏览器按时间线回放文本指令。
"""
from __future__ import annotations

import json
from pathlib import Path

from . import services

MAX_REPLAY_BYTES = 8 * 1024 * 1024
MAX_REPLAY_EVENTS = 20000
MAX_EVENT_TEXT = 4000
GUAC_OPS = {
    'sync', 'key', 'mouse', 'clipboard', 'blob', 'img', 'nest', 'size',
    'cursor', 'rect', 'cfill', 'cstroke', 'copy', 'dispose',
}


def _read_bytes(session_id):
    payload = services.read_recording(session_id)
    limit = MAX_REPLAY_BYTES
    if payload.get('path'):
        path = Path(payload['path'])
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise LookupError('录像文件不存在') from exc
        with path.open('rb') as handle:
            data = handle.read(limit + 1)
        return data, size, payload
    stream = payload['stream']
    chunks = []
    total = 0
    try:
        while total <= limit:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        try:
            stream.close()
        except Exception:  # noqa: BLE001 - 关闭失败不影响解析
            pass
    data = b''.join(chunks)
    return data, len(data), payload


def _safe_text(value):
    from netops.engine.services.pam_audit_service import redact_output

    text = str(value or '')
    safe, _categories = redact_output(text)
    if len(safe) > MAX_EVENT_TEXT:
        safe = safe[:MAX_EVENT_TEXT] + '…'
    return safe


def _float(value, default=0.0):
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return default


def _parse_cast(raw):
    lines = raw.splitlines()
    header = {}
    events = []
    truncated = False
    index = 0
    if lines:
        try:
            parsed = json.loads(lines[0])
            if isinstance(parsed, dict):
                header = {
                    'version': parsed.get('version'),
                    'width': parsed.get('width'),
                    'height': parsed.get('height'),
                    'timestamp': parsed.get('timestamp'),
                    'title': parsed.get('title') or '',
                }
                index = 1
        except ValueError:
            header = {}
    codes = {'o': 'output', 'i': 'input', 'r': 'resize', 'm': 'marker'}
    for line in lines[index:]:
        if len(events) >= MAX_REPLAY_EVENTS:
            truncated = True
            break
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, list) or len(entry) < 3:
            continue
        kind = codes.get(str(entry[1]))
        if not kind:
            continue
        data = entry[2]
        if kind == 'resize':
            data = _safe_text(data)
        else:
            data = _safe_text(data)
        events.append({
            'time': round(_float(entry[0]), 3),
            'type': kind,
            'data': data,
        })
    return 'asciicast', header, events, truncated


def _decode_guac(raw):
    """解析 Guacamole 指令流；非法片段跳过，不抛异常。"""
    text = raw.decode('latin-1', errors='replace')
    length = len(text)
    index = 0
    while index < length:
        args = []
        while True:
            dot = text.find('.', index)
            if dot < 0 or dot == index:
                return
            try:
                size = int(text[index:dot])
            except ValueError:
                return
            start = dot + 1
            end = start + size
            if size < 0 or end > length:
                return
            args.append(text[start:end])
            index = end
            if index >= length:
                return
            separator = text[index]
            index += 1
            if separator == ';':
                break
            if separator != ',':
                return
        yield args


def _parse_guac(raw):
    header = {}
    events = []
    truncated = False
    current_time = 0.0
    for args in _decode_guac(raw):
        if not args:
            continue
        opcode = args[0]
        if opcode == 'size' and len(args) >= 3:
            header = {'width': args[1], 'height': args[2]}
            continue
        if opcode not in GUAC_OPS:
            continue
        if len(events) >= MAX_REPLAY_EVENTS:
            truncated = True
            break
        params = args[1:]
        if opcode == 'sync' and params:
            current_time = _float(params[0], 0.0) / 1000.0
            events.append({'time': round(current_time, 3), 'type': 'sync', 'data': ''})
            continue
        if opcode == 'blob':
            events.append({
                'time': round(current_time, 3),
                'type': 'image',
                'data': f'图像块 {len(params[1]) if len(params) > 1 else 0} 字节',
            })
            continue
        joined = ' '.join(str(item)[:200] for item in params[:4])
        events.append({
            'time': round(current_time, 3),
            'type': 'input' if opcode in {'key', 'mouse', 'clipboard'} else opcode,
            'data': _safe_text(joined),
        })
    return 'guacamole', header, events, truncated


def build_replay(session_id):
    """返回回放时间线；不返回录像原文。"""
    data, size, payload = _read_bytes(session_id)
    truncated_bytes = size > MAX_REPLAY_BYTES or len(data) > MAX_REPLAY_BYTES
    if len(data) > MAX_REPLAY_BYTES:
        data = data[:MAX_REPLAY_BYTES]
    suffix = Path(payload.get('filename') or '').suffix.lower()
    stripped = data.lstrip()
    if stripped.startswith(b'{') or stripped.startswith(b'['):
        fmt, header, events, truncated_events = _parse_cast(
            data.decode('utf-8-sig', errors='replace')
        )
    else:
        fmt, header, events, truncated_events = _parse_guac(data)
    if fmt == 'asciicast' and not events and not header:
        # 部分录像以 BOM/空白开头，再尝试把文本当 Guacamole 指令解析。
        fmt, header, events, truncated_events = _parse_guac(data)
    duration = events[-1]['time'] if events else 0.0
    return {
        'session_id': str(session_id),
        'format': fmt,
        'header': header,
        'duration': duration,
        'event_count': len(events),
        'truncated': bool(truncated_bytes or truncated_events),
        'max_events': MAX_REPLAY_EVENTS,
        'events': events,
        'filename': payload.get('filename') or '',
        'size_bytes': int(size or 0),
    }
