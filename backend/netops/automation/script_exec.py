"""作业中心脚本执行。

脚本执行作业绑定 ``scripts`` 中已发布的脚本，创建作业时记录内容
SHA-256；每个目标执行前复核脚本仍为发布状态且内容未被替换。执行方式与
计划作业保持一致：

- ``shell``：服务器走驱动脚本模式；网络设备用 base64 写入临时文件后执行。
- ``python``：仅服务器，包装为 ``python3 - <<'PY'`` 后按脚本执行。
- ``cli``：逐行命令下发；可选配置变更模式（仅网络设备）。
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import uuid

from netops.core.db import engine_connection

from . import scripts

logger = logging.getLogger('netops.automation')

SERVER_PLATFORMS = ('linux', 'ubuntu', 'centos', 'debian', 'redhat', 'windows')
SENTINEL_BEGIN = '---NETOPS_BEGIN---'
SENTINEL_END = '---NETOPS_END---'


class ScriptExecutionError(RuntimeError):
    """脚本执行失败；保留已采集输出供作业日志展示。"""

    def __init__(self, message, *, output='', stderr=''):
        super().__init__(message)
        self.output = output or ''
        self.stderr = stderr or ''


def is_server_platform(platform, category=''):
    text = str(platform or '').strip().lower()
    if text in SERVER_PLATFORMS:
        return True
    return 'server' in text or 'server' in str(category or '').strip().lower()


def script_commands(content):
    """CLI 脚本按行拆分，忽略空行与注释行。"""
    return [
        line.strip()
        for line in str(content or '').splitlines()
        if line.strip() and not line.strip().startswith('#')
    ]


def parse_wrapped_output(text):
    """提取网络设备 base64 包装脚本的 sentinel 之间的输出。"""
    raw = str(text or '')
    if SENTINEL_BEGIN in raw and SENTINEL_END in raw:
        return raw.split(SENTINEL_BEGIN)[-1].split(SENTINEL_END)[0].strip(), True
    if SENTINEL_BEGIN in raw:
        return raw.split(SENTINEL_BEGIN)[-1].strip() + '\n[执行可能不完整]', False
    return raw.strip(), False


def load_script(script_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT id, name, content, script_type, platform, status, content_sha256 '
            'FROM scripts WHERE id = ?',
            (str(script_id or '').strip(),),
        ).fetchone()
    return dict(row) if row else None


def load_device(device_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT * FROM devices WHERE id = ?', (str(device_id or '').strip(),)
        ).fetchone()
    return dict(row) if row else None


def _scope(job):
    value = job.get('scope_json')
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(value or '{}')
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _credentialed_device(device):
    from netops.engine.services.vault_service import resolve_device_credentials

    value = dict(device)
    credentials = resolve_device_credentials(value)
    value['username'] = credentials.get('normal_username') or value.get('username') or ''
    value['password'] = credentials.get('normal_password') or value.get('password') or ''
    value['enable_password'] = credentials.get('enable_password') or ''
    return value


def _result_output(result):
    result = result if isinstance(result, dict) else {}
    stdout = str(result.get('output') or result.get('stdout') or '')
    stderr = str(result.get('error') or result.get('stderr') or '')
    if stdout and stderr:
        return f'{stdout}\n[stderr]\n{stderr}'
    return stdout or stderr


def _run_server(service, device, content, *, wrapper=None):
    device = dict(device)
    device['asset_type'] = 'server'
    payload = content if wrapper is None else wrapper(content)
    raw = service.orchestrator.execute_single(device, 'script', payload)
    raw = raw if isinstance(raw, dict) else {}
    stdout = str(raw.get('stdout') or raw.get('output') or '')
    stderr = str(raw.get('stderr') or raw.get('error') or '')
    return stdout, stderr, bool(raw.get('success'))


def _run_network_shell(service, device, content):
    tmp_file = f'/tmp/netops_{uuid.uuid4().hex}.sh'
    result_file = f'{tmp_file}.log'
    encoded = base64.b64encode(content.encode('utf-8')).decode()
    wrapped = (
        f"echo '{encoded}' | base64 -d > {tmp_file}; "
        f"printf '\\n{SENTINEL_BEGIN}\\n'; "
        f"/bin/bash {tmp_file} > {result_file} 2>&1; "
        f'sleep 1; cat {result_file}; '
        f"printf '\\n{SENTINEL_END}\\n'; "
        f'rm -f {tmp_file} {result_file}'
    )
    results = service.execute_commands(device, [wrapped], is_config=False)
    raw = _result_output(results[0] if results else {})
    output, complete = parse_wrapped_output(raw)
    success = bool(results) and all(
        bool(item.get('success')) for item in results
    ) and complete
    return output, '' if success else raw.strip(), success


def _run_cli(service, device, content, *, is_config, server):
    commands = script_commands(content)
    if not commands:
        raise ScriptExecutionError('CLI 脚本没有可执行命令')
    results = service.execute_commands(
        device, commands, is_config=bool(is_config) and not server
    )
    lines = []
    success = True
    for command, result in zip(commands, results):
        output = _result_output(result)
        lines.append(f'# {command}')
        if output:
            lines.append(output)
        success = success and bool((result or {}).get('success'))
    return '\n'.join(lines), '' if success else '部分命令执行失败', success


def execute_script_target(job, target):
    """执行单个目标的已发布脚本；失败时抛出带输出的 ``ScriptExecutionError``。"""
    from netops.engine.services.automation_service import AutomationService

    job = dict(job or {})
    target = dict(target or {})
    script_id = str(job.get('script_id') or '').strip()
    if not script_id:
        raise ScriptExecutionError('作业未绑定脚本')
    script = load_script(script_id)
    if not script:
        raise ScriptExecutionError(f'脚本不存在: {script_id}')
    if str(script.get('status') or '').strip().lower() != 'released':
        raise ScriptExecutionError('脚本已不是发布状态，停止执行')
    content = str(script.get('content') or '')
    expected_hash = str(job.get('script_sha256') or '').strip()
    actual_hash = hashlib.sha256(content.encode('utf-8')).hexdigest()
    if expected_hash and actual_hash != expected_hash:
        raise ScriptExecutionError('脚本内容与作业绑定的快照不一致，请重新创建作业')

    target_id = str(target.get('target_id') or '').strip()
    device = load_device(target_id)
    if not device:
        raise ScriptExecutionError(f'设备不存在: {target_id}')
    if not scripts.platform_matches(script.get('platform'), device.get('platform')):
        raise ScriptExecutionError(
            f'脚本平台 {script.get("platform")} 不适用于设备 '
            f'{device.get("hostname") or target_id}'
        )

    device = _credentialed_device(device)
    if not device.get('username') or not device.get('password'):
        raise ScriptExecutionError(
            f'设备 {device.get("hostname") or target_id} 缺少可用登录凭据'
        )
    service = AutomationService(driver_type='netmiko')
    script_type = str(script.get('script_type') or 'shell').strip().lower()
    server = is_server_platform(device.get('platform'), device.get('device_category'))
    is_config = bool(_scope(job).get('is_config'))

    if script_type == 'shell':
        if server:
            stdout, stderr, success = _run_server(service, device, content)
        else:
            stdout, stderr, success = _run_network_shell(service, device, content)
    elif script_type == 'python':
        if not server:
            raise ScriptExecutionError('Python 脚本只能用于服务器/主机设备')
        stdout, stderr, success = _run_server(
            service,
            device,
            content,
            wrapper=lambda value: "python3 - <<'PY'\n" + value.rstrip() + '\nPY\n',
        )
    else:
        stdout, stderr, success = _run_cli(
            service, device, content, is_config=is_config, server=server
        )

    output = stdout.strip()
    if stderr.strip():
        output = f'{output}\n[stderr]\n{stderr.strip()}'.strip()
    result = {
        'success': success,
        'script_id': script_id,
        'script_name': str(script.get('name') or ''),
        'script_type': script_type,
        'device': device.get('hostname') or device.get('ip_address') or target_id,
        'stdout': stdout,
        'stderr': stderr,
        'output': output,
    }
    if not success:
        raise ScriptExecutionError(
            stderr.strip() or '脚本执行失败', output=output, stderr=stderr
        )
    return result