"""全局通知渠道（飞书、钉钉、企业微信）配置。

Webhook 地址本身包含令牌，接口只返回脱敏预览；Secret 永不回传。
"""
from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import urlsplit

from netops.core.db import engine_connection

CHANNELS = {
    'feishu': '飞书 Webhook',
    'dingtalk': '钉钉 Webhook',
    'wechat': '企业微信 Webhook',
}
MAX_URL_LENGTH = 2000
MAX_SECRET_LENGTH = 512


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _flag(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _webhook(value):
    text = str(value or '').strip()
    if not text:
        return ''
    if len(text) > MAX_URL_LENGTH:
        raise ValueError('Webhook 地址过长')
    parts = urlsplit(text)
    if parts.scheme not in {'http', 'https'} or not parts.netloc:
        raise ValueError('Webhook 地址必须是以 http:// 或 https:// 开头的完整地址')
    if parts.username or parts.password:
        raise ValueError('Webhook 地址不能包含账号密码')
    return text


def _preview(value):
    text = str(value or '').strip()
    if not text:
        return ''
    parts = urlsplit(text)
    if not parts.netloc:
        return '***'
    return f'{parts.scheme}://{parts.netloc}/***'


def _item(platform, row=None):
    row = row or {}
    return {
        'platform': platform,
        'label': CHANNELS[platform],
        'enabled': bool(row.get('enabled')),
        'webhook_configured': bool(str(row.get('webhook_url') or '').strip()),
        'webhook_preview': _preview(row.get('webhook_url')),
        'has_secret': bool(str(row.get('secret') or '').strip()),
        'updated_by': str(row.get('creator_username') or ''),
        'updated_at': str(row.get('updated_at') or ''),
    }


def list_channels(conn=None):
    if conn is None:
        with engine_connection() as owned:
            return list_channels(owned)
    rows = conn.execute(
        'SELECT platform, webhook_url, enabled, secret, creator_username, updated_at '
        'FROM global_notification_channels',
    ).fetchall()
    by_platform = {
        str(row['platform'] or '').strip().lower(): dict(row) for row in rows
    }
    return {
        'items': [_item(platform, by_platform.get(platform)) for platform in CHANNELS],
    }


def get_channel(platform, conn=None):
    platform = _platform(platform)
    if conn is None:
        with engine_connection() as owned:
            return get_channel(platform, owned)
    row = conn.execute(
        'SELECT platform, webhook_url, enabled, secret, creator_username, updated_at '
        'FROM global_notification_channels WHERE platform = ?',
        (platform,),
    ).fetchone()
    return _item(platform, dict(row) if row else None)


def _platform(value):
    platform = str(value or '').strip().lower()
    if platform not in CHANNELS:
        raise ValueError('不支持的通知渠道')
    return platform


def save_channel(platform, data, user=None, conn=None):
    platform = _platform(platform)
    data = data if isinstance(data, dict) else {}
    if conn is None:
        with engine_connection() as owned:
            return save_channel(platform, data, user, owned)
    existing_row = conn.execute(
        'SELECT webhook_url, enabled, secret FROM global_notification_channels '
        'WHERE platform = ?',
        (platform,),
    ).fetchone()
    existing = dict(existing_row) if existing_row else {}
    webhook = data.get('webhook_url')
    if webhook is None or str(webhook).strip() == '':
        webhook = str(existing.get('webhook_url') or '')
    else:
        webhook = _webhook(webhook)
    secret = str(data.get('secret') or '').strip()
    if data.get('clear_secret'):
        secret = ''
    elif not secret:
        secret = str(existing.get('secret') or '')
    if len(secret) > MAX_SECRET_LENGTH:
        raise ValueError('Secret 过长')
    enabled = _flag(data.get('enabled'), bool(existing.get('enabled')))
    if enabled and not webhook:
        raise ValueError('启用通知渠道前必须配置 Webhook 地址')
    username = str((user or {}).get('username') or '')
    conn.execute(
        '''INSERT INTO global_notification_channels
               (platform, webhook_url, enabled, secret, creator_username, updated_at)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT (platform) DO UPDATE
               SET webhook_url = EXCLUDED.webhook_url,
                   enabled = EXCLUDED.enabled,
                   secret = EXCLUDED.secret,
                   creator_username = EXCLUDED.creator_username,
                   updated_at = EXCLUDED.updated_at''',
        (platform, webhook, 1 if enabled else 0, secret, username, _now()),
    )
    conn.commit()
    return get_channel(platform, conn)


def delete_channel(platform, conn=None):
    platform = _platform(platform)
    if conn is None:
        with engine_connection() as owned:
            return delete_channel(platform, owned)
    conn.execute(
        'DELETE FROM global_notification_channels WHERE platform = ?', (platform,),
    )
    conn.commit()
    return {'platform': platform, 'deleted': True}
