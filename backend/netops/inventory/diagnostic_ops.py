"""只读诊断编排：按设备台账身份生成计划、执行已授权步骤、解析粘贴输出。

对齐上游 ``POST /diagnostics/plan``、``/diagnostics/run``、``/diagnostics/paste``。
引擎 ``diagnostic_orchestrator`` 自带诊断状态机与命令契约，这里只负责：

- 从 CMDB 设备记录确定厂商/平台（用户不能覆盖），无法确定时直接拒绝，不回退到其他厂商命令；
- 计划与执行都由服务端按 playbook 重建，客户端只能提交 playbook 与步骤编号，不能注入命令；
- 探测只用两类只读手段：本地 ICMP/TCP 连通性检查，以及设备当前已发布平台动作（``get_*``）；
- 结果只保留引擎裁剪后的证据，不返回原始 CLI 输出、设备地址或凭据。
"""
from __future__ import annotations

import asyncio
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

MAX_SYMPTOM = 1000
MAX_PASTE = 200000
MAX_AUTHORIZED_STEPS = 20
MAX_TEXT = 240
MAX_RUNS_PER_MINUTE = 6
MAX_CONCURRENT_RUNS = 4
RUN_WINDOW_SECONDS = 60

# playbook 中需要走 CLI 的检查项 -> 设备已发布平台动作。
PURPOSE_ACTIONS = {
    'interface_status': 'get_interface_brief',
    'interface_counters': 'get_interfaces',
    'ospf_neighbors': 'get_ospf_neighbors',
    'bgp_summary': 'get_bgp_neighbors',
    'cpu': 'get_cpu',
    'memory': 'get_memory',
}

LOCAL_PURPOSES = ('ping', 'tcp', 'ssh')

VENDOR_ALIASES = {
    'cisco': 'cisco',
    'cisco systems': 'cisco',
    'cisco_systems': 'cisco',
    'huawei': 'huawei',
    'huawei technologies': 'huawei',
    'huawei_technologies': 'huawei',
    'h3c': 'h3c',
    'new h3c': 'h3c',
    'hp': 'h3c',
    'hp_comware': 'h3c',
}

PLATFORM_TOKENS = {
    'cisco_ios': ('cisco', 'ios'),
    'cisco_ios_xe': ('cisco', 'ios_xe'),
    'cisco_xe': ('cisco', 'ios_xe'),
    'ios': ('cisco', 'ios'),
    'ios_xe': ('cisco', 'ios_xe'),
    'iosxe': ('cisco', 'ios_xe'),
    'huawei_vrp': ('huawei', 'vrp'),
    'huawei_vrp5': ('huawei', 'vrp'),
    'huawei_vrp8': ('huawei', 'vrp'),
    'vrp': ('huawei', 'vrp'),
    'h3c_comware': ('h3c', 'comware'),
    'h3c_comware_v3': ('h3c', 'comware'),
    'h3c_comware_v5': ('h3c', 'comware'),
    'h3c_comware_v7': ('h3c', 'comware'),
    'h3c_comware_v9': ('h3c', 'comware'),
    'hp_comware': ('h3c', 'comware'),
    'comware': ('h3c', 'comware'),
}

SUPPORTED_HINT = '当前仅支持 Cisco IOS/IOS-XE、华为 VRP 与 H3C Comware 的只读检查。'


class DiagnosticThrottled(RuntimeError):
    """同一设备的诊断执行超过并发或频率上限。"""


class _RunLimiter:
    """进程内并发与频率限制，避免诊断执行打满设备连接。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._active = 0
        self._runs: dict[str, list[float]] = {}

    def acquire(self, device_id):
        now = time.monotonic()
        with self._lock:
            if self._active >= MAX_CONCURRENT_RUNS:
                raise DiagnosticThrottled('诊断执行并发已达上限，请稍后重试。')
            history = [
                stamp for stamp in self._runs.get(device_id, [])
                if now - stamp < RUN_WINDOW_SECONDS
            ]
            if len(history) >= MAX_RUNS_PER_MINUTE:
                self._runs[device_id] = history
                raise DiagnosticThrottled('该设备诊断执行过于频繁，请稍后重试。')
            history.append(now)
            self._runs[device_id] = history
            self._active += 1

    def release(self):
        with self._lock:
            self._active = max(0, self._active - 1)


_limiter = _RunLimiter()


def _run_async(coroutine):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coroutine).result()


def _engine():
    from netops.engine.services import diagnostic_orchestrator as module

    return module


def _text(value, limit=MAX_TEXT):
    return str(value or '').strip()[:limit]


def _normalize_platform_value(value):
    text = str(value or '').strip().lower().replace('-', '_').replace(' ', '_')
    return re.sub(r'_+', '_', text)


def _canonical_vendor(value):
    text = str(value or '').strip().lower()
    if not text:
        return ''
    return VENDOR_ALIASES.get(text, text)


def _platform_token(*values):
    for value in values:
        key = _normalize_platform_value(value)
        if not key:
            continue
        token = PLATFORM_TOKENS.get(key)
        if token:
            return token
        stripped = re.sub(r'_v\d+$', '', key)
        token = PLATFORM_TOKENS.get(stripped)
        if token:
            return token
    return None


def resolve_identity(device):
    """从设备台账确定引擎命令契约需要的厂商与平台。

    只使用台账字段（设备厂商/平台与已绑定平台档案），不从型号猜测；无法确定时
    抛出 ``ValueError``，由调用方转成 400。
    """
    device = device or {}
    token = _platform_token(
        device.get('platform'),
        device.get('platform_code'),
        device.get('parser_platform'),
    )
    vendor = _canonical_vendor(
        device.get('vendor') or device.get('profile_vendor') or ''
    )
    if token:
        token_vendor, platform = token
        if vendor and vendor != token_vendor:
            raise ValueError(
                f'设备厂商与平台不一致，无法确定命令契约。{SUPPORTED_HINT}'
            )
        return {
            'vendor': token_vendor,
            'platform': platform,
            'source': 'cmdb',
            'device_platform': _text(device.get('platform'), 64),
        }
    if vendor in {'cisco', 'huawei', 'h3c'}:
        raise ValueError(
            f'设备缺少可识别的平台，无法确定只读命令契约。{SUPPORTED_HINT}'
        )
    if vendor:
        raise ValueError(
            f'设备厂商不在只读诊断支持范围内（厂商 {vendor}）。{SUPPORTED_HINT}'
        )
    raise ValueError(f'无法从设备台账确定厂商与平台。{SUPPORTED_HINT}')


def load_device(conn, device_id):
    """读取诊断所需的设备台账字段；不存在时抛 ``LookupError``。"""
    key = str(device_id or '').strip()
    if not key:
        raise LookupError('设备不存在。')
    row = conn.execute(
        """SELECT d.id, d.hostname, d.ip_address, d.platform, d.vendor,
                  d.management_port, d.platform_profile_id,
                  p.platform_code, p.parser_platform, p.vendor AS profile_vendor
             FROM devices d
             LEFT JOIN platform_profiles p ON p.id = d.platform_profile_id
            WHERE d.id = ?""",
        (key,),
    ).fetchone()
    if not row:
        raise LookupError('设备不存在。')
    return dict(row)


def _playbooks():
    return _engine().PLAYBOOKS


def options():
    """可用的诊断剧本、检查项与本地命令契约摘要。"""
    purposes = sorted({
        purpose for group in _playbooks().values() for purpose in group
    })
    return {
        'playbooks': [
            {'code': code, 'purposes': list(group)}
            for code, group in _playbooks().items()
        ],
        'purposes': purposes,
        'local_purposes': list(LOCAL_PURPOSES),
        'cli_purposes': sorted(PURPOSE_ACTIONS),
        'max_authorized_steps': MAX_AUTHORIZED_STEPS,
        'read_only': True,
        'write_operations_enabled': False,
    }


def _clean_symptom(data):
    symptom = str(data.get('symptom') or '').strip()
    if not symptom:
        raise ValueError('请填写故障现象。')
    if len(symptom) > MAX_SYMPTOM:
        raise ValueError(f'故障现象最多 {MAX_SYMPTOM} 个字符。')
    return symptom


def _clean_playbook(data):
    playbook = str(data.get('playbook') or 'unreachable').strip().lower()
    if playbook not in _playbooks():
        raise ValueError('不支持的诊断剧本。')
    return playbook


def _plan_target(device, data):
    target = str(data.get('target') or '').strip()
    if len(target) > 160:
        raise ValueError('诊断目标最多 160 个字符。')
    return target or _text(device.get('hostname'), 120) or 'device'


def playbook_support(identity):
    """按厂商/平台列出剧本可用性；缺少只读命令的剧本不进入可选列表。"""
    commands = _engine().COMMANDS
    key = (identity['vendor'], identity['platform'])
    support = []
    for code, purposes in _playbooks().items():
        missing = [
            purpose for purpose in purposes
            if purpose not in LOCAL_PURPOSES
            and (key[0], key[1], purpose) not in commands
        ]
        support.append({
            'code': code,
            'purposes': list(purposes),
            'supported': not missing,
            'unsupported_purposes': missing,
        })
    return support


def _build_plan(device, data):
    symptom = _clean_symptom(data)
    playbook = _clean_playbook(data)
    target = _plan_target(device, data)
    identity = resolve_identity(device)
    support = playbook_support(identity)
    entry = next((item for item in support if item['code'] == playbook), None)
    if entry and not entry['supported']:
        missing = '、'.join(entry['unsupported_purposes'])
        raise ValueError(
            f'当前平台缺少该诊断剧本所需的只读命令（{missing}），无法生成计划。'
        )
    plan = _engine().diagnostic_orchestrator.build_plan(
        symptom=symptom,
        playbook=playbook,
        vendor=identity['vendor'],
        platform=identity['platform'],
        target=target,
        device_id=str(device.get('id') or ''),
    )
    plan['identity'] = identity
    plan['playbooks'] = support
    return plan


def _device_summary(device):
    return {
        'id': str(device.get('id') or ''),
        'hostname': _text(device.get('hostname'), 120),
    }


def build_plan(conn, device_id, data):
    device = load_device(conn, device_id)
    plan = _build_plan(device, data if isinstance(data, dict) else {})
    return {'device': _device_summary(device), 'plan': plan}


def _authorized_steps(value, step_count):
    if value in (None, ''):
        return []
    if not isinstance(value, (list, tuple)):
        raise ValueError('authorized_steps 必须是步骤编号数组。')
    steps = []
    for item in value:
        if isinstance(item, bool):
            raise ValueError('authorized_steps 只接受整数步骤编号。')
        try:
            number = int(item)
        except (TypeError, ValueError):
            raise ValueError('authorized_steps 只接受整数步骤编号。') from None
        if number < 1 or number > step_count:
            raise ValueError('授权步骤编号超出计划范围。')
        if number not in steps:
            steps.append(number)
    if len(steps) > MAX_AUTHORIZED_STEPS:
        raise ValueError(f'一次最多授权 {MAX_AUTHORIZED_STEPS} 个步骤。')
    return steps


def _probe_stage(check, ok, detail, latency_ms=None):
    return {
        'check': check,
        'ok': bool(ok),
        'detail': _text(detail),
        'latency_ms': latency_ms,
    }


def _local_probe(device, purpose):
    from .device_tools import icmp_probe, tcp_probe

    address = str(device.get('ip_address') or '').strip()
    if not address:
        raise ValueError('设备未配置管理地址，无法执行连通性检查。')
    if purpose == 'ping':
        stage = icmp_probe(address)
        if stage is None:
            return _probe_stage('icmp', True, '未安装 ICMP 探测依赖，已跳过该步骤。')
        return _probe_stage('icmp', stage.get('ok'), stage.get('detail'), stage.get('latency_ms'))
    port = device.get('management_port')
    try:
        port = int(port) if port not in (None, '') else 22
    except (TypeError, ValueError):
        port = 22
    stage = tcp_probe(address, port)
    return _probe_stage(f'tcp/{port}', stage.get('ok'), stage.get('detail'), stage.get('latency_ms'))


def _registry_error(result):
    """把平台动作失败结果转换成引擎可识别的异常语义。"""
    module = _engine()
    code = str(result.get('error_code') or '').upper()
    if code in {
        'PLATFORM_VENDOR_MISMATCH', 'PLATFORM_PROFILE_MISMATCH',
        'NO_PUBLISHED_RELEASE', 'UNSUPPORTED_ACTION', 'UNSAFE_COMMAND',
        'INVALID_ACTION_CODE',
    }:
        raise module.DiagnosticOrchestrationError(module.DiagnosticErrorCode.UNSUPPORTED)
    if code in {'SENSITIVE_ACTION_FORBIDDEN'}:
        raise PermissionError('当前账号无权执行该只读动作。')
    raise module.DiagnosticOrchestrationError(module.DiagnosticErrorCode.UNREACHABLE)


def _probe_factory(device, user):
    async def probe(spec, context):
        purpose = str(spec.purpose or '')
        if purpose in LOCAL_PURPOSES:
            return await asyncio.to_thread(_local_probe, device, purpose)
        action_code = PURPOSE_ACTIONS.get(purpose)
        if not action_code:
            module = _engine()
            raise module.DiagnosticOrchestrationError(module.DiagnosticErrorCode.UNSUPPORTED)

        def _execute():
            from netops.engine.services import platform_registry_service

            return platform_registry_service.execute_platform_action(
                str(device.get('id') or ''),
                action_code,
                user=user or {},
                include_raw_output=True,
            )

        result = await asyncio.to_thread(_execute)
        result = result if isinstance(result, dict) else {}
        if not result.get('success'):
            _registry_error(result)
        return str(result.get('raw_output') or '')

    return probe


def _sanitize_result(result):
    """只保留引擎裁剪后的字段，并保证只读标记始终存在。"""
    result = dict(result or {})
    result['read_only'] = True
    result['write_operations_enabled'] = False
    result.pop('persisted', None)
    return result


def run_plan(conn, device_id, data, user=None):
    data = data if isinstance(data, dict) else {}
    device = load_device(conn, device_id)
    plan = _build_plan(device, data)
    steps = plan.get('steps') or []
    authorized = _authorized_steps(data.get('authorized_steps'), len(steps))
    _limiter.acquire(str(device.get('id') or ''))
    try:
        orchestrator = _engine().DiagnosticOrchestrator(
            probe=_probe_factory(device, user or {}),
        )
        result = _run_async(
            orchestrator.run(
                plan=plan,
                authorized_steps=authorized,
                context={
                    'device_id': str(device.get('id') or ''),
                    'vendor': plan.get('vendor'),
                    'platform': plan.get('platform'),
                },
            )
        )
    finally:
        _limiter.release()
    payload = _sanitize_result(result)
    payload['device'] = _device_summary(device)
    payload['playbook'] = plan.get('playbook')
    payload['authorized_steps'] = authorized
    payload['identity'] = plan.get('identity')
    return payload


def parse_pasted(conn, device_id, data):
    data = data if isinstance(data, dict) else {}
    device = load_device(conn, device_id)
    identity = resolve_identity(device)
    output = str(data.get('output') or '')
    if not output.strip():
        raise ValueError('请粘贴需要解析的命令输出。')
    if len(output) > MAX_PASTE:
        raise ValueError(f'命令输出最多 {MAX_PASTE} 个字符。')
    purpose = str(data.get('purpose') or 'interface_status').strip().lower()
    purposes = {item for group in _playbooks().values() for item in group}
    if purpose not in purposes:
        raise ValueError('不支持的检查项。')
    module = _engine()
    try:
        evidence = module.parse_cli_output(
            output,
            vendor=identity['vendor'],
            platform=identity['platform'],
            purpose=purpose,
        )
    except module.DiagnosticOrchestrationError as exc:
        return {
            'status': 'failed',
            'error_code': exc.code.value,
            'user_message': exc.user_message,
            'evidence': [],
            'read_only': True,
            'external_call': False,
            'identity': identity,
        }
    return {
        'status': 'parsed',
        'evidence': evidence,
        'read_only': True,
        'external_call': False,
        'identity': identity,
    }
