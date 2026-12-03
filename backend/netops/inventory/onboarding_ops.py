"""设备口令上手状态机：待配置凭据 → 已配置 → 已验证 → 已启用。

对齐上游 ``POST /devices/{device_id}/onboard``，但口令不在设备表内联保存：
``set_credentials`` 只绑定凭据中心已存在的 SSH 凭据，``verify`` 由引擎做一次
只读 SSH 登录校验，``activate`` 把设备置为在线，``reset`` 回到待配置。
"""
from __future__ import annotations

from datetime import datetime, timezone

ACTION_TARGETS = {
    'set_credentials': 'credentials_set',
    'verify': 'verified',
    'activate': 'active',
    'reset': 'pending_credentials',
}

TRANSITIONS = {
    'pending_credentials': {'credentials_set'},
    'credentials_set': {'verified', 'pending_credentials'},
    'verified': {'active', 'pending_credentials'},
    'active': {'pending_credentials'},
}

STATUS_LABELS = {
    'pending_credentials': '待配置凭据',
    'credentials_set': '凭据已配置',
    'verified': '已验证',
    'active': '已启用',
}


class OnboardingConflict(ValueError):
    """状态机不允许的流转，映射为 409。"""

    status_code = 409


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _action(value):
    action = str(value or '').strip().lower()
    if action not in ACTION_TARGETS:
        raise ValueError('action 只接受 set_credentials、verify、activate 或 reset。')
    return action


def ensure_transition(current, target):
    allowed = TRANSITIONS.get(current, set())
    if target not in allowed:
        raise OnboardingConflict(
            f"设备当前为{STATUS_LABELS.get(current, current)}，"
            f"不能执行该入网操作。"
        )
    return allowed


def _device_row(conn, device_id):
    row = conn.execute(
        'SELECT * FROM devices WHERE id = ?', (device_id,),
    ).fetchone()
    if not row:
        raise LookupError('设备不存在。')
    return dict(row)


def _credential_exists(conn, credential_id):
    row = conn.execute(
        'SELECT id FROM credentials WHERE id = ?', (credential_id,),
    ).fetchone()
    return bool(row)


def _verify_ssh(device):
    """用绑定凭据做一次只读 SSH 登录校验，返回 (ok, error)。"""
    from netops.engine.services.vault_service import resolve_device_credentials

    credentials = resolve_device_credentials(dict(device))
    username = str(credentials.get('username') or '')
    password = str(credentials.get('password') or '')
    if not username or not password:
        return False, '设备缺少可用的 SSH 用户名或密码。'
    from netops.engine.services.automation_service import AutomationService

    info = {
        'hostname': device.get('hostname') or '',
        'ip_address': device.get('ip_address') or '',
        'username': username,
        'password': password,
        'platform': device.get('platform') or '',
        'vendor': device.get('vendor') or '',
        'device_category': device.get('device_category') or '',
        'port': device.get('management_port') or 22,
        'ssh_algorithm_profile': device.get('ssh_algorithm_profile') or '',
    }
    try:
        ok, error = AutomationService().check_connectivity(info)
    except Exception as exc:  # noqa: BLE001 - 对用户只返回摘要
        return False, str(exc) or 'SSH 认证失败。'
    if ok:
        return True, ''
    return False, (error or 'SSH 认证失败。')[:300]


def run(conn, device_id, data=None):
    """执行一次入网动作；返回前后状态，供事件墙记录。"""
    data = data if isinstance(data, dict) else {}
    action = _action(data.get('action'))
    device = _device_row(conn, device_id)
    current = str(device.get('onboarding_status') or 'active')
    target = ACTION_TARGETS[action]
    ensure_transition(current, target)
    now = _now()

    if action == 'set_credentials':
        credential_id = str(data.get('credential_id') or '').strip()
        if not credential_id:
            raise ValueError('请选择要绑定的 SSH 凭据。')
        if not _credential_exists(conn, credential_id):
            raise LookupError('凭据不存在。')
        conn.execute(
            'UPDATE devices SET credential_id = ?, onboarding_status = ?, '
            'onboarding_updated_at = ? WHERE id = ?',
            (credential_id, target, now, device_id),
        )
    elif action == 'verify':
        ok, error = _verify_ssh(device)
        if not ok:
            raise ValueError(
                f"连通性验证失败：{error or 'SSH 认证失败。'}"
            )
        conn.execute(
            'UPDATE devices SET onboarding_status = ?, onboarding_updated_at = ? '
            'WHERE id = ?',
            (target, now, device_id),
        )
    elif action == 'activate':
        conn.execute(
            "UPDATE devices SET onboarding_status = ?, onboarding_updated_at = ?, "
            "status = 'online' WHERE id = ?",
            (target, now, device_id),
        )
    else:
        conn.execute(
            'UPDATE devices SET onboarding_status = ?, onboarding_updated_at = ? '
            'WHERE id = ?',
            (target, now, device_id),
        )

    conn.commit()
    return {
        'success': True,
        'device_id': str(device_id),
        'action': action,
        'previous_status': current,
        'onboarding_status': target,
        'status': 'online' if action == 'activate' else str(device.get('status') or ''),
    }
