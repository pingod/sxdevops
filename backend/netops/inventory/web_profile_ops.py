"""服务器资产的 Web 访问入口（asset_web_access_profiles）。

引擎 ``pam_web_service.replace_asset_web_profiles`` 负责落库与密码加密，
本层只做参数校验、资源范围收敛、白名单裁剪与中文错误文案。写入只维护
``asset_web_access_profiles``，不会触发采集，也不会下发设备配置。
"""
from __future__ import annotations

MAX_PROFILES = 20
MAX_NAME_LENGTH = 100
MAX_USERNAME_LENGTH = 255
MAX_PATH_LENGTH = 200
MAX_PASSWORD_LENGTH = 512
MAX_ID_LENGTH = 128

SCHEMES = ('http', 'https')
CREDENTIAL_MODES = ('inherit_asset', 'independent')

# 返回给前端的字段白名单；密码只透出是否已设置。
PROFILE_FIELDS = (
    'id',
    'asset_id',
    'profile_name',
    'scheme',
    'port',
    'path',
    'enabled',
    'credential_mode',
    'normal_username',
    'admin_username',
    'credential_id',
    'admin_credential_id',
    'created_at',
    'updated_at',
)

_PROFILE_SQL = """
        SELECT id, asset_id, profile_name, scheme, port, path, enabled,
               credential_mode, normal_username, normal_password,
               admin_username, admin_password, credential_id, admin_credential_id,
               created_at, updated_at
          FROM asset_web_access_profiles
         WHERE asset_id = ?
         ORDER BY enabled DESC, profile_name, scheme, port
"""

_ASSET_SQL = """
        SELECT pa.id AS id, pa.site_id AS site_id,
               COALESCE(s.tenant_id, '') AS site_tenant_id
          FROM physical_assets pa
          LEFT JOIN sites s ON s.id = pa.site_id
         WHERE pa.id = ?
"""

_CREDENTIAL_ERROR_PREFIX = 'Web credential does not exist:'


def _text(value, limit=None):
    text = str(value if value is not None else '').strip()
    return text[:limit] if limit else text


def _row_get(row, key, default=''):
    if row is None:
        return default
    try:
        value = row[key]
    except (KeyError, IndexError, TypeError):
        try:
            value = getattr(row, key)
        except AttributeError:
            return default
    return default if value is None else value


def _as_bool(value, default=True):
    if value is None or value == '':
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _as_int(value, default):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def normalize_profile(data) -> dict:
    """校验并规范化单条访问入口；错误信息为中文 ``ValueError``。"""
    data = data if isinstance(data, dict) else {}

    scheme = _text(data.get('scheme')).lower() or 'https'
    if scheme not in SCHEMES:
        raise ValueError('Web 访问协议仅支持 http 或 https。')

    raw_port = data.get('port')
    default_port = 443 if scheme == 'https' else 80
    port = _as_int(raw_port, default_port) if raw_port not in (None, '') else default_port
    if not 1 <= port <= 65535:
        raise ValueError('Web 访问端口必须是 1 到 65535 之间的整数。')

    path = _text(data.get('path')) or '/'
    if (
        len(path) > MAX_PATH_LENGTH
        or not path.startswith('/')
        or path.startswith('//')
        or any(ord(char) < 0x20 or ord(char) == 0x7F for char in path)
    ):
        raise ValueError('Web 访问路径必须以 / 开头，且不能包含控制字符或双斜杠。')

    credential_mode = _text(data.get('credential_mode')).lower() or 'inherit_asset'
    if credential_mode not in CREDENTIAL_MODES:
        raise ValueError('Web 凭据模式仅支持 inherit_asset 或 independent。')

    profile_name = _text(data.get('profile_name'), MAX_NAME_LENGTH + 1) or 'Web management'
    if len(profile_name) > MAX_NAME_LENGTH:
        raise ValueError(f'访问入口名称不能超过 {MAX_NAME_LENGTH} 个字符。')

    normal_username = _text(data.get('normal_username'), MAX_USERNAME_LENGTH + 1)
    admin_username = _text(data.get('admin_username'), MAX_USERNAME_LENGTH + 1)
    if len(normal_username) > MAX_USERNAME_LENGTH or len(admin_username) > MAX_USERNAME_LENGTH:
        raise ValueError(f'账号长度不能超过 {MAX_USERNAME_LENGTH} 个字符。')

    payload = {
        'profile_name': profile_name,
        'scheme': scheme,
        'port': port,
        'path': path,
        'enabled': _as_bool(data.get('enabled'), default=True),
        'credential_mode': credential_mode,
        'normal_username': normal_username,
        'admin_username': admin_username,
        'credential_id': _text(data.get('credential_id'), MAX_ID_LENGTH),
        'admin_credential_id': _text(data.get('admin_credential_id'), MAX_ID_LENGTH),
    }
    for field in ('normal_password', 'admin_password'):
        value = data.get(field)
        if value in (None, ''):
            payload[field] = None
            continue
        text = str(value)
        if len(text) > MAX_PASSWORD_LENGTH:
            raise ValueError(f'密码长度不能超过 {MAX_PASSWORD_LENGTH} 个字符。')
        payload[field] = text
    return payload


def sanitize_profile(item) -> dict:
    """裁剪单条访问入口：密码只返回是否已设置。"""
    payload = {
        field: _text(_row_get(item, field), MAX_ID_LENGTH)
        if field in {'id', 'asset_id', 'credential_id', 'admin_credential_id'}
        else _row_get(item, field)
        for field in PROFILE_FIELDS
    }
    payload['port'] = _as_int(_row_get(item, 'port'), 0)
    payload['enabled'] = _as_bool(_row_get(item, 'enabled'), default=False)
    payload['profile_name'] = _text(_row_get(item, 'profile_name'), MAX_NAME_LENGTH)
    payload['scheme'] = _text(_row_get(item, 'scheme')).lower()
    payload['path'] = _text(_row_get(item, 'path'), MAX_PATH_LENGTH) or '/'
    payload['credential_mode'] = (
        _text(_row_get(item, 'credential_mode')).lower() or 'inherit_asset'
    )
    payload['normal_username'] = _text(_row_get(item, 'normal_username'), MAX_USERNAME_LENGTH)
    payload['admin_username'] = _text(_row_get(item, 'admin_username'), MAX_USERNAME_LENGTH)
    payload['normal_password_set'] = bool(_row_get(item, 'normal_password'))
    payload['admin_password_set'] = bool(_row_get(item, 'admin_password'))
    payload['created_at'] = _text(_row_get(item, 'created_at'), 64)
    payload['updated_at'] = _text(_row_get(item, 'updated_at'), 64)
    return payload


def _credential_error(message: str) -> ValueError:
    reference = message[len(_CREDENTIAL_ERROR_PREFIX):].strip()
    return ValueError(f'Web 访问凭据不存在：{reference}。' if reference else 'Web 访问凭据不存在。')


def _service():
    from netops.engine.services import pam_web_service

    return pam_web_service


def _enforce(user, asset_row, action):
    from netops.engine.services.rack_scope_service import enforce_loaded_resource

    enforce_loaded_resource(
        user if isinstance(user, dict) else {},
        dict(asset_row),
        'asset',
        action,
    )


def load_asset(conn, user, asset_id, action='view'):
    """读取资产行并校验调用者范围；不存在返回 ``None``。"""
    normalized = _text(asset_id, MAX_ID_LENGTH)
    if not normalized:
        return None
    row = conn.execute(_ASSET_SQL, (normalized,)).fetchone()
    if not row:
        return None
    asset = {
        'id': _text(_row_get(row, 'id'), MAX_ID_LENGTH),
        'site_id': _text(_row_get(row, 'site_id'), MAX_ID_LENGTH),
        'site_tenant_id': _text(_row_get(row, 'site_tenant_id'), MAX_ID_LENGTH),
    }
    _enforce(user, asset, action)
    return asset


def _read_profiles(conn, asset_id):
    rows = conn.execute(_PROFILE_SQL, (asset_id,)).fetchall()
    return [sanitize_profile(row) for row in rows or []]


def list_profiles(conn, user, asset_id):
    """列出资产的全部访问入口（密码不外泄）。"""
    asset = load_asset(conn, user, asset_id, 'view')
    if not asset:
        return None
    items = _read_profiles(conn, asset['id'])
    return {'items': items, 'total': len(items), 'max_profiles': MAX_PROFILES}


def _duplicate(payload, existing, skip_id=''):
    key = (payload['scheme'], payload['port'], payload['path'])
    for item in existing:
        if skip_id and str(item.get('id')) == str(skip_id):
            continue
        if (item.get('scheme'), _as_int(item.get('port'), 0), item.get('path')) == key:
            return True
    return False


def create_profile(conn, user, asset_id, data):
    """新增一条访问入口；返回创建后的白名单对象。"""
    asset = load_asset(conn, user, asset_id, 'update')
    if not asset:
        return None
    payload = normalize_profile(data)
    existing = _read_profiles(conn, asset['id'])
    if len(existing) >= MAX_PROFILES:
        raise ValueError(f'单个资产最多维护 {MAX_PROFILES} 个 Web 访问入口。')
    if _duplicate(payload, existing):
        raise ValueError('同一资产下已存在相同协议、端口与路径的访问入口。')
    try:
        created = _service().replace_asset_web_profiles(
            conn, asset['id'], [*existing, payload],
        )
    except ValueError as exc:
        message = str(exc)
        if message.startswith(_CREDENTIAL_ERROR_PREFIX):
            raise _credential_error(message) from exc
        raise ValueError('Web 访问入口内容不合法。') from exc
    conn.commit()
    return sanitize_profile(created[-1])


def update_profile(conn, user, asset_id, profile_id, data):
    """整体替换一条访问入口；不存在返回 ``None``。"""
    asset = load_asset(conn, user, asset_id, 'update')
    if not asset:
        return None
    target_id = _text(profile_id, MAX_ID_LENGTH)
    existing = _read_profiles(conn, asset['id'])
    if not any(str(item.get('id')) == target_id for item in existing):
        return None
    payload = normalize_profile(data)
    if _duplicate(payload, existing, skip_id=target_id):
        raise ValueError('同一资产下已存在相同协议、端口与路径的访问入口。')
    replacement = [
        {**payload, 'id': target_id} if str(item.get('id')) == target_id else item
        for item in existing
    ]
    try:
        profiles = _service().replace_asset_web_profiles(
            conn, asset['id'], replacement,
        )
    except ValueError as exc:
        message = str(exc)
        if message.startswith(_CREDENTIAL_ERROR_PREFIX):
            raise _credential_error(message) from exc
        raise ValueError('Web 访问入口内容不合法。') from exc
    conn.commit()
    for item in profiles:
        if str(item.get('id')) == target_id:
            return sanitize_profile(item)
    return None


def delete_profile(conn, user, asset_id, profile_id):
    """删除一条访问入口；不存在返回 ``False``。"""
    asset = load_asset(conn, user, asset_id, 'update')
    if not asset:
        return None
    target_id = _text(profile_id, MAX_ID_LENGTH)
    row = conn.execute(
        'SELECT id FROM asset_web_access_profiles WHERE id = ? AND asset_id = ?',
        (target_id, asset['id']),
    ).fetchone()
    if not row:
        return False
    conn.execute(
        'DELETE FROM asset_web_access_profiles WHERE id = ? AND asset_id = ?',
        (target_id, asset['id']),
    )
    conn.commit()
    return True
