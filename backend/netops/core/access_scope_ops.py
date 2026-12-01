"""账号资源范围的列表、目录与字段校验。

最终的范围合法性（资源类型、动作、站点归属）由引擎
``access_scope_service`` 校验并落库；本模块只负责把 Django 账号与
nexora 用户行对齐、汇总范围信息，并把请求数据整理成引擎可接受的结构。
"""
from __future__ import annotations

from django.contrib.auth import get_user_model

from rbac.services import get_user_effective_permissions

from .db import engine_connection
from .users import netops_role

SCOPE_TYPES = ('global', 'tenant', 'site', 'device_group')
SCOPE_TYPE_LABELS = {
    'global': '全局',
    'tenant': '租户',
    'site': '站点',
    'device_group': '设备组',
}

MAX_SCOPES = 200
MAX_ACTIONS_PER_SCOPE = 64
MAX_RESOURCE_TYPE_LENGTH = 64
MAX_ACTION_LENGTH = 64
MAX_SCOPE_ID_LENGTH = 128
MAX_QUERY_LENGTH = 100
MAX_PAGE_SIZE = 100


def get_target_user(username):
    """按用户名解析 Django 账号；不存在返回 None。"""
    username = str(username or '').strip()
    if not username:
        raise ValueError('用户名不能为空')
    return get_user_model().objects.filter(
        username=username, is_active=True,
    ).first()


def user_has_netops_access(user):
    """是否持有任意网络运维权限（超管视为持有）。"""
    return any(
        code.startswith('netops.')
        for code in get_user_effective_permissions(user)
    )


def _usernames(users):
    return [user.get_username() for user in users]


def _nexora_profiles(usernames):
    """一次查询取 nexora 用户行与范围条数，按用户名索引。"""
    if not usernames:
        return {}
    placeholders = ','.join('?' for _ in usernames)
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT id, username, scope_mode FROM users '
            f'WHERE username IN ({placeholders})',
            tuple(usernames),
        ).fetchall()
        profiles = {}
        for row in rows:
            profiles[str(row['username'])] = {
                'nexora_user_id': str(row['id']),
                'scope_mode': str(row['scope_mode'] or ''),
            }
        ids = [profile['nexora_user_id'] for profile in profiles.values()]
        if ids:
            id_placeholders = ','.join('?' for _ in ids)
            counts = conn.execute(
                'SELECT user_id, COUNT(*) AS total FROM user_resource_scopes '
                f'WHERE user_id IN ({id_placeholders}) GROUP BY user_id',
                tuple(ids),
            ).fetchall()
            by_id = {str(row['user_id']): int(row['total']) for row in counts}
            for profile in profiles.values():
                profile['scope_count'] = by_id.get(profile['nexora_user_id'], 0)
    return profiles


def _scope_mode(profile):
    if not profile:
        return 'default'
    return 'restricted' if profile.get('scope_mode') == 'restricted' else 'default'


def describe_user(user, *, profile=None, scope_count=None):
    profile = profile or {}
    display_name = (user.get_full_name() or '').strip()
    return {
        'username': user.get_username(),
        'display_name': display_name,
        'email': user.email or '',
        'role': netops_role(user),
        'nexora_user_id': profile.get('nexora_user_id') or '',
        'scope_mode': _scope_mode(profile),
        'scope_count': (
            int(scope_count)
            if scope_count is not None
            else int(profile.get('scope_count') or 0)
        ),
    }


def list_candidates(*, q='', page=1, page_size=20):
    """列出持有网络运维权限的活跃账号及其范围概况。"""
    q = str(q or '').strip()
    if len(q) > MAX_QUERY_LENGTH:
        raise ValueError(f'搜索关键词不能超过 {MAX_QUERY_LENGTH} 个字符')
    page = max(1, int(page or 1))
    page_size = min(max(1, int(page_size or 20)), MAX_PAGE_SIZE)
    keyword = q.lower()

    matched = []
    for user in get_user_model().objects.filter(is_active=True).order_by('username'):
        if not user_has_netops_access(user):
            continue
        display_name = (user.get_full_name() or '').strip()
        if keyword and keyword not in user.get_username().lower() \
                and keyword not in display_name.lower():
            continue
        matched.append(user)

    profiles = _nexora_profiles(_usernames(matched))
    start = (page - 1) * page_size
    items = [
        describe_user(user, profile=profiles.get(user.get_username()))
        for user in matched[start:start + page_size]
    ]
    return {
        'items': items,
        'total': len(matched),
        'page': page,
        'page_size': page_size,
    }


def describe_target(user, nexora_user_id, items):
    """组装单个账号的范围详情（含保存后的模式）。"""
    profile = {'nexora_user_id': nexora_user_id, 'scope_count': len(items)}
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT scope_mode FROM users WHERE id = ?', (nexora_user_id,),
        ).fetchone()
    if row is not None:
        profile['scope_mode'] = str(row['scope_mode'] or '')
    return describe_user(user, profile=profile, scope_count=len(items))


def scope_catalog():
    """资源类型与可用动作目录；前端据此生成选择器。"""
    from netops.engine.core.rbac import RESOURCE_ACTION_CATALOG

    resources = [
        {'resource_type': key, 'actions': sorted(actions)}
        for key, actions in sorted(RESOURCE_ACTION_CATALOG.items())
    ]
    all_actions = sorted(
        {'*'} | {action for actions in RESOURCE_ACTION_CATALOG.values() for action in actions}
    )
    resources.append({'resource_type': '*', 'actions': all_actions})
    return {
        'scope_types': [
            {'value': value, 'label': SCOPE_TYPE_LABELS[value]}
            for value in SCOPE_TYPES
        ],
        'resources': resources,
    }


def normalize_scopes(raw):
    """校验并规范化 PUT 提交的范围条目。"""
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ValueError('scopes 必须是数组')
    if len(raw) > MAX_SCOPES:
        raise ValueError(f'范围条目不能超过 {MAX_SCOPES} 条')

    scopes = []
    for index, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise ValueError(f'第 {index} 条范围格式不正确')
        resource_type = str(item.get('resource_type') or '').strip()
        if not resource_type:
            raise ValueError(f'第 {index} 条缺少资源类型')
        if len(resource_type) > MAX_RESOURCE_TYPE_LENGTH:
            raise ValueError(f'第 {index} 条资源类型过长')
        scope_type = str(item.get('scope_type') or '').strip()
        if scope_type not in SCOPE_TYPES:
            raise ValueError(
                f'第 {index} 条范围类型仅支持 global、tenant、site 或 device_group'
            )
        scope_id = str(item.get('scope_id') or '').strip()
        if len(scope_id) > MAX_SCOPE_ID_LENGTH:
            raise ValueError(f'第 {index} 条范围 ID 不能超过 {MAX_SCOPE_ID_LENGTH} 个字符')
        if scope_type == 'global':
            scope_id = ''
        elif not scope_id:
            raise ValueError(f'第 {index} 条 {SCOPE_TYPE_LABELS[scope_type]}范围必须填写范围 ID')

        raw_actions = item.get('actions')
        if not isinstance(raw_actions, list):
            raise ValueError(f'第 {index} 条动作必须是数组')
        actions = []
        for action in raw_actions:
            text = str(action or '').strip()
            if not text:
                continue
            if len(text) > MAX_ACTION_LENGTH:
                raise ValueError(f'第 {index} 条动作名称不能超过 {MAX_ACTION_LENGTH} 个字符')
            if text not in actions:
                actions.append(text)
        if not actions:
            raise ValueError(f'第 {index} 条至少选择一个动作')
        if len(actions) > MAX_ACTIONS_PER_SCOPE:
            raise ValueError(f'第 {index} 条动作不能超过 {MAX_ACTIONS_PER_SCOPE} 个')

        scopes.append({
            'resource_type': resource_type,
            'scope_type': scope_type,
            'scope_id': scope_id,
            'actions': actions,
        })
    return scopes