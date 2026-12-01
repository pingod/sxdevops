"""配置模板直接下发。

只允许已发布模板；逐台建立一次 SSH 会话，先以配置模式下发渲染结果，
再按需保存启动配置。原始输出不下发到前端，只回填状态与错误摘要。
"""
from __future__ import annotations

import difflib
import hashlib
import json
import uuid
from datetime import datetime, timezone

from . import template_service

MAX_PUSH_DEVICES = 20
MAX_PUSH_LINES = 500
MAX_ROLLBACK_LINES = 2000
MAX_ERROR_LENGTH = 500

SAVE_COMMANDS = {
    'cisco_ios': 'write memory',
    'cisco_iosxe': 'write memory',
    'cisco_xe': 'write memory',
    'cisco_nxos': 'copy running-config startup-config',
    'huawei_vrp': 'save force',
    'h3c_comware': 'save force',
    'arista_eos': 'write memory',
    'juniper_junos': 'commit',
}


class PushUnsupported(ValueError):
    """目标平台或模板状态不满足直接下发条件。"""


class PushFailed(RuntimeError):
    """单台设备下发失败，附带备份/回滚结果。"""

    def __init__(self, message, outcome=None):
        super().__init__(message)
        self.outcome = outcome or {}


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _flag(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _device_ids(data):
    raw = data.get('device_ids') or data.get('devices') or []
    if isinstance(raw, str):
        raw = [item.strip() for item in raw.split(',')]
    ids = []
    seen = set()
    for item in raw:
        value = str(item or '').strip()
        if not value or value in seen:
            continue
        seen.add(value)
        ids.append(value)
    if not ids:
        raise ValueError('device_ids 不能为空')
    if len(ids) > MAX_PUSH_DEVICES:
        raise ValueError(f'单次最多下发 {MAX_PUSH_DEVICES} 台设备')
    return ids


def _parameters(data):
    parameters = data.get('parameters') or data.get('values') or {}
    if not isinstance(parameters, dict):
        raise ValueError('parameters 必须是对象')
    return parameters


def _config_lines(rendered):
    lines = []
    for line in str(rendered or '').replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        value = line.rstrip()
        if not value.strip():
            continue
        lines.append(value)
        if len(lines) > MAX_PUSH_LINES:
            raise ValueError(f'渲染结果超过 {MAX_PUSH_LINES} 行，拒绝下发')
    if not lines:
        raise ValueError('渲染结果为空，拒绝下发')
    return lines


def _load_device(conn, device_id):
    row = conn.execute('SELECT * FROM devices WHERE id = ?', (device_id,)).fetchone()
    if not row:
        raise LookupError('设备不存在')
    return dict(row)


def _connection_info(device):
    from netops.engine.services.config_backup_command_service import (
        get_config_backup_platform,
    )
    from netops.engine.services.vault_service import resolve_device_credentials

    platform = get_config_backup_platform(
        device.get('vendor'), device.get('platform') or '',
    )
    if not platform:
        raise PushUnsupported('无法识别设备平台')
    creds = resolve_device_credentials(dict(device))
    username = creds.get('admin_username') or creds.get('username') or ''
    password = creds.get('admin_password') or creds.get('password') or ''
    if not username or not password:
        raise PushUnsupported('未配置可用登录凭证')
    return {
        'ip_address': str(device.get('ip_address') or '').strip(),
        'username': username,
        'password': password,
        'enable_password': creds.get('enable_password') or '',
        'platform': platform,
        'port': device.get('management_port') or device.get('ssh_port') or 22,
    }


def _running_config_command(platform):
    from netops.engine.builtin_scenarios import PLATFORM_SHOW_RUNNING

    return PLATFORM_SHOW_RUNNING.get(str(platform or ''), '')


def _config_text(result):
    if isinstance(result, str):
        return result
    return str(getattr(result, 'output', '') or getattr(result, 'stdout', '') or '')


def _diff_counts(original, rendered):
    added = removed = 0
    for line in difflib.unified_diff(
        str(original or '').splitlines(), str(rendered or '').splitlines(),
        lineterm='', n=0,
    ):
        if line.startswith('+') and not line.startswith('+++'):
            added += 1
        elif line.startswith('-') and not line.startswith('---'):
            removed += 1
    return added, removed


def _push_one(device, lines, *, save, backup=False, rollback=False,
              snapshot_callback=None):
    from netops.engine.drivers.factory import DriverFactory

    info = _connection_info(device)
    driver_type = 'mock' if info['ip_address'] in {'127.0.0.1', '0.0.0.0'} else 'netmiko'
    save_command = SAVE_COMMANDS.get(info['platform'], '') if save else ''
    if save and not save_command:
        raise PushUnsupported(f'平台 {info["platform"]} 不支持保存启动配置')
    outcome = {
        'platform': info['platform'], 'saved': False, 'backup_config': '',
        'backup_hash': '', 'backup_lines': 0, 'backup_snapshot_id': '',
        'diff_added': 0, 'diff_removed': 0, 'rollback_status': '',
    }
    with DriverFactory.get_driver(driver_type, info) as driver:
        original = ''
        if backup:
            command = _running_config_command(info['platform'])
            if not command:
                raise PushUnsupported(f'平台 {info["platform"]} 不支持下发前备份')
            captured = driver.send_command(command)
            if not captured.success:
                raise RuntimeError(captured.error or '下发前备份失败')
            original = _config_text(captured)
            if not original.strip():
                raise RuntimeError('下发前备份为空，拒绝继续')
            outcome['backup_config'] = original
            outcome['backup_hash'] = hashlib.sha256(original.encode('utf-8')).hexdigest()
            outcome['backup_lines'] = len(original.splitlines())
            outcome['diff_added'], outcome['diff_removed'] = _diff_counts(
                original, '\n'.join(lines),
            )
            if snapshot_callback:
                outcome['backup_snapshot_id'] = snapshot_callback(original) or ''

        def rollback_config():
            if not rollback or not original.strip():
                outcome['rollback_status'] = 'skipped'
                return
            original_lines = [
                line for line in original.replace('\r\n', '\n').split('\n')
                if line.strip()
            ]
            if len(original_lines) > MAX_ROLLBACK_LINES:
                outcome['rollback_status'] = 'skipped：备份配置超过回滚行数上限'
                return
            try:
                restored = driver.send_config(original_lines)
                if not restored.success:
                    outcome['rollback_status'] = 'failed'
                    return
                if save_command:
                    driver.send_command(save_command)
                outcome['rollback_status'] = 'success'
            except Exception:  # noqa: BLE001 - 回滚失败只记录状态
                outcome['rollback_status'] = 'failed'

        try:
            result = driver.send_config(lines)
            if not result.success:
                raise RuntimeError(result.error or '配置下发失败')
            if save_command:
                saved = driver.send_command(save_command)
                if not saved.success:
                    raise RuntimeError(saved.error or '保存启动配置失败')
        except Exception as exc:
            message = str(exc) or '配置下发失败'
            rollback_config()
            if outcome['rollback_status']:
                message = f'{message}；自动回滚：{outcome["rollback_status"]}'
            raise PushFailed(message, outcome) from exc
        outcome['saved'] = bool(save_command)
    return outcome


def _save_push_backup(conn, device, content, actor):
    """把下发前的运行配置写成正式快照，失败即拒绝继续下发。"""
    from netops.engine.config_backup_runner import (
        _config_snapshot_metadata,
        _storage_columns,
        _utc_now,
    )
    from netops.engine.services.config_snapshot_storage import put_snapshot_content
    from netops.engine.services.storage_service import build_storage_service

    metadata = _config_snapshot_metadata(content)
    if metadata['integrity_status'] != 'verified':
        raise RuntimeError(
            f'下发前备份未通过完整性校验：{metadata.get("truncation_reason") or "内容不完整"}',
        )
    ts = _utc_now()
    snapshot_id = f'snap-{uuid.uuid4().hex[:12]}'
    stored = put_snapshot_content(
        snapshot_id=snapshot_id,
        timestamp=ts,
        content=content,
        config_type='running',
        vendor=str(device.get('vendor') or ''),
        hostname=str(device.get('hostname') or ''),
        trigger='template_push',
        service=build_storage_service(purpose='config_backup'),
    )
    conn.execute(
        '''INSERT INTO config_snapshots
           (id, device_id, hostname, vendor, timestamp, trigger, author, tag,
            file_path, size, raw_hash, normalized_hash, line_count,
            section_count, integrity_status, lifecycle_status, normalizer_version,
            collected_at, task_id, storage_backend, storage_config_id,
            storage_bucket, object_key, object_version_id, object_size,
            object_sha256, content_type, storage_status, storage_error,
            storage_updated_at, storage_spool_path)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                   ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (
            snapshot_id, device.get('id'), str(device.get('hostname') or ''),
            str(device.get('vendor') or ''), ts.isoformat(), 'template_push',
            actor, '', '', len(content.encode('utf-8')), metadata['raw_hash'],
            metadata['normalized_hash'], metadata['line_count'],
            metadata['section_count'], metadata['integrity_status'],
            metadata['lifecycle_status'], metadata['normalizer_version'],
            ts.isoformat(), '', *_storage_columns(stored), '',
        ),
    )
    conn.commit()
    return snapshot_id


def _start_run(conn, *, template, device, run_id, parameters, actor):
    now = _now()
    conn.execute(
        '''
        INSERT INTO netops_config_template_push_runs (
            id, template_id, template_version, device_id, hostname,
            status, parameters_json, rendered_hash, saved, error,
            duration_ms, created_by, created_at, finished_at
        ) VALUES (?, ?, ?, ?, ?, 'running', ?, '', false, '', 0, ?, ?, '')
        ''',
        (
            run_id, template.get('id'), template.get('current_version') or '',
            device.get('id'), str(device.get('hostname') or ''), '',
            json.dumps(parameters, ensure_ascii=False), actor, now,
        ),
    )
    conn.commit()
    return now


def _finish_run(conn, run_id, *, status, rendered_hash='', saved=False,
                error='', started_at='', backup_snapshot_id='',
                rollback_status='', diff_added=0, diff_removed=0):
    now = _now()
    duration = 0
    if started_at:
        try:
            duration = int(
                (datetime.fromisoformat(now) - datetime.fromisoformat(started_at))
                .total_seconds() * 1000
            )
        except ValueError:
            duration = 0
    conn.execute(
        '''
        UPDATE netops_config_template_push_runs
           SET status = ?, rendered_hash = ?, saved = ?, error = ?,
               duration_ms = ?, backup_snapshot_id = ?, rollback_status = ?,
               diff_added = ?, diff_removed = ?, finished_at = ?
         WHERE id = ?
        ''',
        (status, rendered_hash, bool(saved), str(error or '')[:MAX_ERROR_LENGTH],
         duration, str(backup_snapshot_id or ''), str(rollback_status or '')[:MAX_ERROR_LENGTH],
         int(diff_added or 0), int(diff_removed or 0), now, run_id),
    )
    conn.commit()


def list_push_runs(conn, template_id, limit=50):
    try:
        limit = int(50 if limit in (None, '') else limit)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是整数') from None
    limit = max(1, min(limit, 200))
    rows = conn.execute(
        '''
        SELECT id, template_id, template_version, device_id, hostname,
               status, saved, error, duration_ms, backup_snapshot_id,
               rollback_status, diff_added, diff_removed, created_by,
               created_at, finished_at
          FROM netops_config_template_push_runs
         WHERE template_id = ?
         ORDER BY created_at DESC, id DESC
         LIMIT ?
        ''',
        (template_id, limit),
    ).fetchall()
    return {'items': [dict(row) for row in rows]}


def _has_secret_parameters(template):
    """渲染结果是脱敏后的文本，含敏感变量的模板不能直接下发。"""
    for field in template.get('variable_schema') or []:
        if not isinstance(field, dict):
            continue
        if field.get('is_secret') or str(field.get('type') or '').lower() in {
            'password', 'secret',
        }:
            return True
    return False


def push_template(conn, template_id, data, actor=''):
    data = data if isinstance(data, dict) else {}
    if not _flag(data.get('confirm')):
        raise ValueError('下发配置必须显式确认（confirm=true）')
    device_ids = _device_ids(data)
    parameters = _parameters(data)
    save = _flag(data.get('save'))
    backup = _flag(data.get('backup'), True)
    rollback = _flag(data.get('rollback'), True)

    template = template_service.get_template(conn, template_id)
    if (template.get('status') or 'draft') != 'published':
        raise PushUnsupported('仅已发布模板可直接下发')

    if _has_secret_parameters(template):
        raise PushUnsupported('包含敏感参数的模板不支持直接下发')
    rendered = template_service.render(
        conn, template_id, parameters=parameters, actor=actor,
    )
    if not rendered.get('success') or rendered.get('errors'):
        raise PushUnsupported('模板渲染未通过，拒绝下发')
    lines = _config_lines(rendered.get('rendered_output'))
    rendered_hash = hashlib.sha256(
        str(rendered.get('rendered_output') or '').encode('utf-8'),
    ).hexdigest()

    items = []
    succeeded = 0
    failed = 0
    for device_id in device_ids:
        run_id = str(uuid.uuid4())
        item = {
            'device_id': device_id,
            'hostname': '',
            'status': 'failed',
            'saved': False,
            'error': '',
            'duration_ms': 0,
            'backup_snapshot_id': '',
            'rollback_status': '',
            'diff_added': 0,
            'diff_removed': 0,
        }
        started_at = ''
        try:
            device = _load_device(conn, device_id)
            item['hostname'] = str(device.get('hostname') or '')
            started_at = _start_run(
                conn, template=template, device=device, run_id=run_id,
                parameters=parameters, actor=actor,
            )
            outcome = _push_one(
                device, lines, save=save, backup=backup, rollback=rollback,
                snapshot_callback=(
                    lambda content: _save_push_backup(conn, device, content, actor)
                ) if backup else None,
            )
            snapshot_id = outcome.get('backup_snapshot_id') or ''
            _finish_run(
                conn, run_id, status='success', rendered_hash=rendered_hash,
                saved=outcome.get('saved'), started_at=started_at,
                backup_snapshot_id=snapshot_id,
                diff_added=outcome.get('diff_added') or 0,
                diff_removed=outcome.get('diff_removed') or 0,
            )
            item.update(
                status='success', saved=outcome.get('saved') or False,
                backup_snapshot_id=snapshot_id,
                diff_added=outcome.get('diff_added') or 0,
                diff_removed=outcome.get('diff_removed') or 0,
            )
            succeeded += 1
        except Exception as exc:  # noqa: BLE001 - 逐台隔离设备错误
            message = str(exc) or '配置下发失败'
            outcome = getattr(exc, 'outcome', {}) if isinstance(exc, PushFailed) else {}
            item['error'] = message[:MAX_ERROR_LENGTH]
            item['rollback_status'] = outcome.get('rollback_status') or ''
            item['diff_added'] = outcome.get('diff_added') or 0
            item['diff_removed'] = outcome.get('diff_removed') or 0
            failed += 1
            if item['hostname']:
                try:
                    _finish_run(
                        conn, run_id, status='failed', rendered_hash=rendered_hash,
                        error=message, started_at=started_at,
                        rollback_status=item['rollback_status'],
                        diff_added=item['diff_added'],
                        diff_removed=item['diff_removed'],
                    )
                except Exception:  # noqa: BLE001 - 回填失败不影响结果集
                    pass
        items.append(item)

    return {
        'template_id': template_id,
        'template_version': template.get('current_version') or '',
        'rendered_hash': rendered_hash,
        'risk_level': rendered.get('risk_level') or 'none',
        'save': save,
        'backup': backup,
        'rollback': rollback,
        'items': items,
        'succeeded': succeeded,
        'failed': failed,
    }
