"""设备 SNMP 诊断：MIB-2 系统标量与 LLDP 邻居（只读）。

引擎 ``snmp_service`` 负责实际 SNMP 传输；本模块把绑定凭据归一为标准
v2c/v3 参数，逐项容错读取系统标量，并在有上限的等待时间内收集 LLDP
邻居。任何异常都不会把凭据、community 或底层堆栈返回给调用方。
"""
from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import datetime, timezone

SYS_DESCR = '1.3.6.1.2.1.1.1.0'
SYS_OBJECT_ID = '1.3.6.1.2.1.1.2.0'
SYS_UPTIME = '1.3.6.1.2.1.1.3.0'
SYS_CONTACT = '1.3.6.1.2.1.1.4.0'
SYS_NAME = '1.3.6.1.2.1.1.5.0'
SYS_LOCATION = '1.3.6.1.2.1.1.6.0'

SCALAR_FIELDS = (
    ('sys_name', SYS_NAME),
    ('sys_descr', SYS_DESCR),
    ('sys_object_id', SYS_OBJECT_ID),
    ('sys_uptime', SYS_UPTIME),
    ('sys_location', SYS_LOCATION),
    ('sys_contact', SYS_CONTACT),
)
SCALAR_TIMEOUT_SECONDS = 3.5
LLDP_COLLECT_TIMEOUT_SECONDS = 30.0
LLDP_WAIT_TIMEOUT_SECONDS = 35.0

CONFIGURATION_MESSAGES = {
    'username_missing': '设备 SNMPv3 凭据缺少用户名。',
    'security_level_invalid': '设备 SNMPv3 安全级别不合法。',
    'auth_password_missing': '设备 SNMPv3 凭据缺少认证密码。',
    'auth_protocol_unsupported': '设备 SNMPv3 认证协议不受支持。',
    'priv_password_missing': '设备 SNMPv3 凭据缺少加密密码。',
    'priv_protocol_unsupported': '设备 SNMPv3 加密协议不受支持。',
}


def _now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def empty_system_info():
    return {
        'sys_name': None,
        'sys_descr': None,
        'sys_object_id': None,
        'sys_uptime': None,
        'uptime': None,
        'uptime_seconds': None,
        'sys_location': None,
        'sys_contact': None,
    }


def empty_lldp(message=''):
    return {
        'status': 'unsupported',
        'neighbors': [],
        'truncated_oids': [],
        'message': message,
    }


def empty_result(device_row=None):
    data = device_row or {}
    return {
        'device_id': str(data.get('id') or ''),
        'hostname': str(data.get('hostname') or ''),
        'host': str(data.get('ip_address') or ''),
        'version': None,
        'status': 'failed',
        'message': '',
        'system_info': empty_system_info(),
        'lldp': empty_lldp(),
        'checked_at': _now_iso(),
    }


def format_uptime(seconds):
    """把秒数格式化为中文可读的 uptime；无法解析时返回 None。"""
    if seconds is None:
        return None
    try:
        whole = int(seconds)
    except (TypeError, ValueError):
        return None
    if whole < 0:
        return None
    days, remainder = divmod(whole, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, secs = divmod(remainder, 60)
    return f'{days} 天 {hours} 小时 {minutes} 分 {secs} 秒'


def build_target(device_row):
    """从设备行解析 SNMP 目标；配置不完整时抛出中文 ValueError。"""
    from netops.engine.services.vault_service import resolve_collector_credentials

    row = dict(device_row or {})
    profile = (resolve_collector_credentials(row) or {}).get('snmp') or {}
    if not profile.get('configured'):
        error_code = str(profile.get('configuration_error') or '')
        raise ValueError(
            CONFIGURATION_MESSAGES.get(error_code) or '设备未绑定可用的 SNMP 凭据。'
        )
    host = str(profile.get('server') or row.get('ip_address') or '').strip()
    if not host:
        raise ValueError('设备缺少 SNMP 目标地址。')
    version = str(profile.get('version') or '2c').strip().lower()
    if version in {'3', 'v3', 'snmpv3'}:
        version = '3'
        transport = {
            'username': str(profile.get('username') or ''),
            'auth_password': str(profile.get('auth_password') or ''),
            'auth_protocol': str(profile.get('auth_protocol') or ''),
            'priv_password': str(profile.get('priv_password') or ''),
            'priv_protocol': str(profile.get('priv_protocol') or ''),
            'context_name': str(profile.get('context_name') or ''),
            'security_level': str(profile.get('security_level') or ''),
        }
    else:
        version = '2c'
        transport = str(profile.get('community') or '')
    try:
        port = int(profile.get('port') or row.get('snmp_port') or 161)
    except (TypeError, ValueError):
        port = 161
    return {'host': host, 'port': port, 'version': version, 'transport': transport}


async def collect_system_and_lldp(host, transport, version, port):
    """读取 MIB-2 系统标量与 LLDP 邻居，返回诊断结果片段。"""
    from netops.engine.services.snmp_service import (
        _snmp_get_versioned,
        collect_snmp_lldp_neighbors,
        parse_snmp_uptime_seconds,
    )

    system_info = empty_system_info()

    async def read_scalar(field, oid):
        try:
            value = await asyncio.wait_for(
                _snmp_get_versioned(host, transport, oid, port, version),
                timeout=SCALAR_TIMEOUT_SECONDS,
            )
        except Exception:  # noqa: BLE001 - 单项失败不影响其他标量
            return field, None
        text = str(value).strip() if value is not None else ''
        return field, text or None

    results = await asyncio.gather(
        *(read_scalar(field, oid) for field, oid in SCALAR_FIELDS)
    )
    system_info.update(dict(results))

    raw_uptime = system_info.get('sys_uptime')
    if raw_uptime:
        uptime_seconds = parse_snmp_uptime_seconds(raw_uptime)
        system_info['uptime_seconds'] = uptime_seconds
        system_info['uptime'] = format_uptime(uptime_seconds) or raw_uptime

    lldp = empty_lldp('未返回 LLDP 邻居。')
    try:
        neighbor_result = await asyncio.wait_for(
            collect_snmp_lldp_neighbors(
                host,
                transport,
                port=port,
                version=version,
                timeout=LLDP_COLLECT_TIMEOUT_SECONDS,
                max_rows=None,
            ),
            timeout=LLDP_WAIT_TIMEOUT_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001 - LLDP 失败只记录状态
        timed_out = (
            isinstance(exc, (asyncio.TimeoutError, TimeoutError))
            or 'timeout' in str(exc).casefold()
            or 'timed out' in str(exc).casefold()
        )
        lldp = {
            'status': 'failed',
            'neighbors': [],
            'truncated_oids': [],
            'message': 'LLDP 采集超时。' if timed_out else 'LLDP 采集失败。',
        }
    else:
        neighbors = [
            dict(item) for item in (neighbor_result or [])
            if isinstance(item, Mapping)
        ]
        status = str(getattr(neighbor_result, 'collection_status', 'success') or 'success')
        if status not in {'success', 'partial', 'unsupported', 'failed'}:
            status = 'success'
        if status == 'partial':
            message = '部分 LLDP 表读取失败或超时，邻居可能不完整。'
        elif status == 'failed':
            message = 'LLDP 采集失败。'
        elif status == 'unsupported':
            message = '设备不支持 LLDP-MIB。'
        elif not neighbors:
            message = '未发现 LLDP 邻居。'
        else:
            message = ''
        lldp = {
            'status': status,
            'neighbors': neighbors,
            'truncated_oids': list(getattr(neighbor_result, 'truncated_oids', []) or []),
            'message': message,
        }

    system_values = [
        system_info.get(field) for field in ('sys_name', 'sys_descr', 'sys_object_id')
    ]
    if all(value is not None for value in system_values):
        system_status = 'success'
    elif any(value is not None for value in system_values):
        system_status = 'partial'
    else:
        system_status = 'failed'

    if system_status == 'success' and lldp['status'] == 'success':
        status = 'success'
    elif system_status in {'success', 'partial'} or lldp['status'] in {'success', 'partial'}:
        status = 'partial'
    else:
        status = 'failed'

    return {
        'status': status,
        'system_info': system_info,
        'lldp': lldp,
    }


def probe(device_row):
    """执行一次设备 SNMP 诊断，永不抛出底层凭据或传输异常。"""
    data = empty_result(device_row)
    try:
        target = build_target(device_row)
    except ValueError as exc:
        message = str(exc)
        data['status'] = 'unsupported'
        data['message'] = message
        data['lldp'] = empty_lldp(message)
        return data
    except Exception:  # noqa: BLE001 - 凭据解析失败不暴露内部细节
        message = '设备 SNMP 凭据解析失败。'
        data['status'] = 'failed'
        data['message'] = message
        data['lldp'] = empty_lldp(message)
        return data

    data['host'] = target['host']
    data['version'] = target['version']
    try:
        result = asyncio.run(collect_system_and_lldp(
            target['host'], target['transport'], target['version'], target['port'],
        ))
    except Exception:  # noqa: BLE001 - 统一失败契约
        message = 'SNMP 诊断执行失败。'
        data['status'] = 'failed'
        data['message'] = message
        data['lldp'] = empty_lldp(message)
        return data

    data.update(result)
    data['checked_at'] = _now_iso()
    return data