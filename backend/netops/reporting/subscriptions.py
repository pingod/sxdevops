"""运行报表订阅：计划、执行、失败重试与推送。

订阅接收人来自 Django 活跃用户，投递走引擎通知渠道（飞书/钉钉/企业微信/
邮件）。每次执行都会落一条 ``netops_report_subscription_runs``，失败记录
``next_retry_at`` 并由 ``netops_scheduler`` 的每分钟任务自动重试；页面也可
手动重试把执行记录重新置为待执行。

报表文件会尽量写入对象存储（``reports/subscriptions/<run>/<file>``），
存储不可用不阻断推送，只在执行结果里记录 ``storage_error``。
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone

from django.utils import timezone as django_timezone

from netops.core.db import engine_connection

from . import exports, services

logger = logging.getLogger(__name__)

CADENCES = ('daily', 'weekly')
CHANNELS = ('email', 'feishu', 'dingtalk', 'wechat')
DEFAULT_CHANNELS = ()
MAX_RECIPIENTS = 50
NAME_MAX = 128
DEFAULT_MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 300
DUE_BATCH_LIMIT = 20


# ── 基础工具 ────────────────────────────────────────────────────────


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    if value is None:
        return ''
    if hasattr(value, 'isoformat'):
        return value.isoformat()
    return str(value)


def _parse_json(value, default):
    if isinstance(value, (list, dict)):
        return value
    try:
        parsed = json.loads(str(value or ''))
    except (TypeError, ValueError):
        return default
    return parsed if isinstance(parsed, type(default)) else default


def _int(value, default, minimum=None, maximum=None):
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    if minimum is not None:
        number = max(minimum, number)
    if maximum is not None:
        number = min(maximum, number)
    return number


def _bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _local_now(now=None):
    moment = now or django_timezone.now()
    if django_timezone.is_aware(moment):
        return django_timezone.localtime(moment)
    return moment


def _subscription_item(row):
    item = dict(row)
    item['recipients'] = _parse_json(item.pop('recipients_json', '[]'), [])
    item['channels'] = _parse_json(item.pop('channels_json', '[]'), [])
    item['enabled'] = bool(item.get('enabled'))
    item['schedule_hour'] = int(item.get('schedule_hour') or 0)
    item['schedule_minute'] = int(item.get('schedule_minute') or 0)
    item['weekday'] = int(item.get('weekday') or 1)
    for field in ('last_run_at', 'created_at', 'updated_at'):
        item[field] = _iso(item.get(field))
    return item


def _run_item(row):
    item = dict(row)
    item['recipients'] = _parse_json(item.pop('recipients_json', '[]'), [])
    item['channels'] = _parse_json(item.pop('channels_json', '[]'), [])
    item['summary'] = _parse_json(item.pop('summary_json', '{}'), {})
    item['trigger'] = str(item.get('trigger') or 'schedule')
    item['attempts'] = int(item.get('attempts') or 0)
    item['max_attempts'] = int(item.get('max_attempts') or DEFAULT_MAX_ATTEMPTS)
    for field in (
        'scheduled_for', 'next_retry_at', 'started_at', 'finished_at', 'created_at',
    ):
        item[field] = _iso(item.get(field))
    return item


# ── 接收人 ──────────────────────────────────────────────────────────


def list_recipient_options(keyword='', limit=50):
    """从 Django 用户表列出可接收报表的活跃账号。"""
    from django.contrib.auth import get_user_model
    from django.db.models import Q

    model = get_user_model()
    queryset = model.objects.filter(is_active=True)
    keyword = str(keyword or '').strip()
    if keyword:
        queryset = queryset.filter(
            Q(username__icontains=keyword)
            | Q(first_name__icontains=keyword)
            | Q(last_name__icontains=keyword)
            | Q(email__icontains=keyword)
        )
    items = []
    for user in queryset.order_by('username')[: max(1, min(int(limit or 50), 100))]:
        display_name = (user.get_full_name() or '').strip() or user.username
        items.append({
            'id': str(user.pk),
            'username': user.get_username(),
            'display_name': display_name,
            'email': user.email or '',
        })
    return {'items': items, 'total': len(items)}


def _clean_recipients(value):
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple, set)):
        raise ValueError('接收人必须是用户名列表')
    recipients = []
    for raw in value:
        username = str(raw or '').strip()
        if username and username not in recipients:
            recipients.append(username)
    if len(recipients) > MAX_RECIPIENTS:
        raise ValueError(f'接收人不能超过 {MAX_RECIPIENTS} 个')
    if not recipients:
        raise ValueError('至少选择一个接收人')
    from django.contrib.auth import get_user_model

    usernames = set(recipients)
    existing = set(
        get_user_model().objects.filter(
            is_active=True, username__in=usernames,
        ).values_list('username', flat=True)
    )
    missing = sorted(usernames - existing)
    if missing:
        raise ValueError('接收人不存在或已停用：' + '、'.join(missing[:5]))
    return recipients


def _clean_channels(value):
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple, set)):
        raise ValueError('推送渠道必须是列表')
    channels = []
    for raw in value:
        channel = str(raw or '').strip().lower()
        if not channel:
            continue
        if channel not in CHANNELS:
            raise ValueError('推送渠道仅支持 email/feishu/dingtalk/wechat')
        if channel not in channels:
            channels.append(channel)
    return channels


def _validate(data, *, current=None):
    data = data if isinstance(data, dict) else {}
    current = current or {}

    def pick(field, default=None):
        return data[field] if field in data else current.get(field, default)

    name = str(pick('name') or '').strip()
    if not name:
        raise ValueError('订阅名称不能为空')
    if len(name) > NAME_MAX:
        raise ValueError(f'订阅名称不能超过 {NAME_MAX} 个字符')
    time_range = str(pick('range', '7d') or '7d').strip().lower()
    if time_range not in services.RANGE_DAYS:
        raise ValueError('时间范围仅支持 7d 或 30d')
    fmt = exports.normalize_format(pick('format', 'csv'))
    cadence = str(pick('cadence', 'daily') or 'daily').strip().lower()
    if cadence not in CADENCES:
        raise ValueError('推送频率仅支持 daily 或 weekly')
    hour = _int(pick('schedule_hour', 9), 9, 0, 23)
    minute = _int(pick('schedule_minute', 0), 0, 0, 59)
    weekday = _int(pick('weekday', 1), 1, 1, 7)
    recipients = _clean_recipients(pick('recipients'))
    channels = _clean_channels(pick('channels', []))
    return {
        'name': name,
        'range': time_range,
        'format': fmt,
        'cadence': cadence,
        'schedule_hour': hour,
        'schedule_minute': minute,
        'weekday': weekday,
        'recipients': recipients,
        'channels': channels,
        'enabled': _bool(pick('enabled', True), True),
    }


# ── 订阅 CRUD ───────────────────────────────────────────────────────


def list_subscriptions():
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT * FROM netops_report_subscriptions '
            'ORDER BY enabled DESC, created_at DESC'
        ).fetchall()
    items = [_subscription_item(row) for row in rows]
    return {'items': items, 'total': len(items)}


def get_subscription(subscription_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT * FROM netops_report_subscriptions WHERE id = ?',
            (str(subscription_id or ''),),
        ).fetchone()
    if not row:
        raise LookupError('报表订阅不存在')
    return _subscription_item(row)


def create_subscription(user, data):
    values = _validate(data)
    subscription_id = f'rsub_{uuid.uuid4().hex[:16]}'
    now = _iso(_now())
    with engine_connection() as conn:
        conn.execute(
            '''INSERT INTO netops_report_subscriptions
               (id, name, range, format, cadence, schedule_hour, schedule_minute,
                weekday, recipients_json, channels_json, enabled, created_by,
                created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?::timestamptz, ?::timestamptz)''',
            (
                subscription_id, values['name'], values['range'], values['format'],
                values['cadence'], values['schedule_hour'], values['schedule_minute'],
                values['weekday'], json.dumps(values['recipients'], ensure_ascii=False),
                json.dumps(values['channels'], ensure_ascii=False), values['enabled'],
                str(getattr(user, 'username', '') or ''),
                now, now,
            ),
        )
        conn.commit()
    return get_subscription(subscription_id)


def update_subscription(subscription_id, data):
    current = get_subscription(subscription_id)
    values = _validate(data, current=current)
    with engine_connection() as conn:
        conn.execute(
            '''UPDATE netops_report_subscriptions
                  SET name = ?, range = ?, format = ?, cadence = ?,
                      schedule_hour = ?, schedule_minute = ?, weekday = ?,
                      recipients_json = ?, channels_json = ?, enabled = ?,
                      updated_at = ?::timestamptz
                WHERE id = ?''',
            (
                values['name'], values['range'], values['format'], values['cadence'],
                values['schedule_hour'], values['schedule_minute'], values['weekday'],
                json.dumps(values['recipients'], ensure_ascii=False),
                json.dumps(values['channels'], ensure_ascii=False), values['enabled'],
                _iso(_now()), str(subscription_id),
            ),
        )
        conn.commit()
    return get_subscription(subscription_id)


def delete_subscription(subscription_id):
    current = get_subscription(subscription_id)
    with engine_connection() as conn:
        conn.execute(
            'DELETE FROM netops_report_subscriptions WHERE id = ?',
            (str(subscription_id),),
        )
        conn.commit()
    return {'ok': True, 'id': current['id'], 'name': current['name']}


# ── 执行记录 ────────────────────────────────────────────────────────


def list_runs(subscription_id, *, page=1, page_size=20):
    subscription_id = str(subscription_id or '')
    get_subscription(subscription_id)
    page = _int(page, 1, 1)
    page_size = _int(page_size, 20, 1, 100)
    with engine_connection() as conn:
        total = conn.execute(
            'SELECT COUNT(*) AS total FROM netops_report_subscription_runs '
            'WHERE subscription_id = ?',
            (subscription_id,),
        ).fetchone()['total']
        rows = conn.execute(
            'SELECT * FROM netops_report_subscription_runs '
            'WHERE subscription_id = ? ORDER BY scheduled_for DESC LIMIT ? OFFSET ?',
            (subscription_id, page_size, (page - 1) * page_size),
        ).fetchall()
    return {
        'items': [_run_item(row) for row in rows],
        'total': int(total or 0),
        'page': page,
        'page_size': page_size,
    }


def _run_row(run_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT * FROM netops_report_subscription_runs WHERE id = ?',
            (str(run_id),),
        ).fetchone()
    return dict(row) if row else None


def _insert_run(subscription, *, trigger, scheduled_for):
    run_id = f'rrun_{uuid.uuid4().hex[:16]}'
    with engine_connection() as conn:
        cursor = conn.execute(
            '''INSERT INTO netops_report_subscription_runs
               (id, subscription_id, subscription_name, trigger, scheduled_for,
                status, range, format, recipients_json, channels_json,
                attempts, max_attempts, created_at)
               VALUES (?, ?, ?, ?, ?::timestamptz, 'pending', ?, ?, ?, ?, 0, ?, ?::timestamptz)
               ON CONFLICT (subscription_id, scheduled_for) DO NOTHING''',
            (
                run_id, subscription['id'], subscription['name'], trigger,
                _iso(scheduled_for), subscription['range'], subscription['format'],
                json.dumps(subscription['recipients'], ensure_ascii=False),
                json.dumps(subscription['channels'], ensure_ascii=False),
                DEFAULT_MAX_ATTEMPTS, _iso(_now()),
            ),
        )
        conn.commit()
        if getattr(cursor, 'rowcount', 0) <= 0:
            return ''
    return run_id

def run_now(subscription_id, user=None):
    subscription = get_subscription(subscription_id)
    scheduled_for = _now()
    run_id = _insert_run(subscription, trigger='manual', scheduled_for=scheduled_for)
    if not run_id:
        raise ValueError('本次执行记录已存在，请稍后重试')
    _execute_run(run_id)
    return _run_item(_run_row(run_id))


def retry_run(subscription_id, run_id):
    get_subscription(subscription_id)
    row = _run_row(run_id)
    if not row or str(row['subscription_id']) != str(subscription_id):
        raise LookupError('订阅执行记录不存在')
    if str(row['status']) == 'running':
        raise ValueError('该次执行仍在进行，不能重试')
    now = _iso(_now())
    with engine_connection() as conn:
        conn.execute(
            '''UPDATE netops_report_subscription_runs
                  SET status = 'pending', attempts = 0, next_retry_at = ?::timestamptz,
                      error = '', finished_at = NULL
                WHERE id = ?''',
            (now, str(run_id)),
        )
        conn.commit()
    return _run_item(_run_row(run_id))


# ── 计划与执行 ──────────────────────────────────────────────────────


def scheduled_for(subscription, local_now):
    """返回该订阅在给定本地时间的到期时刻；未到期返回 ``None``。"""
    if not subscription.get('enabled'):
        return None
    if subscription.get('cadence') == 'weekly':
        if local_now.isoweekday() != int(subscription.get('weekday') or 1):
            return None
    scheduled = local_now.replace(
        hour=int(subscription.get('schedule_hour') or 0),
        minute=int(subscription.get('schedule_minute') or 0),
        second=0,
        microsecond=0,
    )
    if local_now < scheduled:
        return None
    return scheduled


def create_due_runs(now=None):
    local_now = _local_now(now)
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT * FROM netops_report_subscriptions WHERE enabled = TRUE'
        ).fetchall()
    created = 0
    for row in rows:
        subscription = _subscription_item(row)
        moment = scheduled_for(subscription, local_now)
        if moment is None:
            continue
        try:
            if _insert_run(subscription, trigger='schedule', scheduled_for=moment):
                created += 1
        except Exception:  # noqa: BLE001 - 单条订阅失败不阻塞其他订阅
            logger.warning('报表订阅创建执行记录失败: %s', subscription.get('id'), exc_info=True)
    return created


def dispatch_due_runs(limit=DUE_BATCH_LIMIT, now=None):
    now_iso = _iso(now or _now())
    with engine_connection() as conn:
        rows = conn.execute(
            """SELECT id FROM netops_report_subscription_runs
                WHERE status = 'pending'
                   OR (status = 'failed' AND attempts < max_attempts
                       AND (next_retry_at IS NULL OR next_retry_at <= ?::timestamptz))
                ORDER BY created_at LIMIT ?""",
            (now_iso, int(limit)),
        ).fetchall()
    dispatched = []
    for row in rows:
        run_id = str(row['id'])
        try:
            _execute_run(run_id)
            dispatched.append(run_id)
        except Exception:  # noqa: BLE001 - 已由 _execute_run 记录失败
            logger.warning('报表订阅执行失败: %s', run_id, exc_info=True)
    return dispatched


def dispatch(now=None):
    """调度器入口：先创建到期记录，再执行待执行/待重试记录。"""
    created = create_due_runs(now)
    dispatched = dispatch_due_runs(now=now)
    return {'created': created, 'dispatched': len(dispatched)}


def _claim(run_id, current_attempts):
    with engine_connection() as conn:
        cursor = conn.execute(
            """UPDATE netops_report_subscription_runs
                  SET status = 'running', attempts = ?, started_at = ?::timestamptz,
                      finished_at = NULL, error = ''
                WHERE id = ? AND status IN ('pending', 'failed')""",
            (int(current_attempts) + 1, _iso(_now()), str(run_id)),
        )
        conn.commit()
        return getattr(cursor, 'rowcount', 1) != 0


def _finish(run_id, *, status, error='', summary=None, object_key='', next_retry_at=None):
    now = _iso(_now())
    with engine_connection() as conn:
        conn.execute(
            '''UPDATE netops_report_subscription_runs
                  SET status = ?, error = ?, summary_json = ?, object_key = ?,
                      next_retry_at = ?::timestamptz, finished_at = ?::timestamptz
                WHERE id = ?''',
            (
                status, str(error or '')[:2000],
                json.dumps(summary or {}, ensure_ascii=False),
                str(object_key or '')[:1024],
                _iso(next_retry_at) if next_retry_at else None,
                now, str(run_id),
            ),
        )
        row = conn.execute(
            'SELECT subscription_id FROM netops_report_subscription_runs WHERE id = ?',
            (str(run_id),),
        ).fetchone()
        if row:
            conn.execute(
                '''UPDATE netops_report_subscriptions
                      SET last_run_at = ?::timestamptz, last_status = ?,
                          last_error = ?, updated_at = ?::timestamptz
                    WHERE id = ?''',
                (now, status, str(error or '')[:2000], now, str(row['subscription_id'])),
            )
        conn.commit()


def _store_report(run_id, filename, content, content_type):
    try:
        from netops.storage import services as storage_services

        return storage_services.upload_bytes(
            f'reports/subscriptions/{run_id}/{filename}',
            content,
            content_type=content_type,
        )
    except Exception as exc:  # noqa: BLE001 - 存储不可用不阻断推送
        logger.info('报表文件写入对象存储失败: %s', exc)
        return None


def _deliver(run):
    from django.contrib.auth import get_user_model

    from netops.core.users import sync_netops_user
    from netops.engine.services import notification_service

    recipients = [str(item or '').strip() for item in run.get('recipients') or []]
    recipients = [item for item in recipients if item]
    users = list(
        get_user_model().objects.filter(is_active=True, username__in=recipients)
    )
    if not users:
        raise ValueError('订阅接收人不存在或已停用')
    user_ids = []
    for user in users:
        try:
            user_ids.append(str(sync_netops_user(user)))
        except Exception:  # noqa: BLE001 - 单个用户同步失败不阻塞其他接收人
            logger.warning('报表订阅接收人同步失败: %s', user.get_username(), exc_info=True)
    if not user_ids:
        raise ValueError('订阅接收人无法映射到网络运维账号')
    dashboard = run['_dashboard']
    alert = {
        'severity': 'info',
        'title': f'网络运维报表 · {run.get("subscription_name") or "运行报表"}',
        'message': exports.summary_message(
            dashboard,
            subscription_name=run.get('subscription_name') or '',
            object_key=run.get('object_key') or '',
        ),
        'object_name': run.get('subscription_name') or '运行报表',
        'status': 'active',
        'link': '/netops/reports',
        'first_occurrence': _iso(_now()),
        'last_occurrence': _iso(_now()),
        'alert_count': 0,
    }
    channels = run.get('channels') or None
    # Django 桥接账号的 tenant_id 为空，公开的 dispatch_to_user_ids 会按租户
    # 过滤后找不到接收人；这里直接按显式 user_ids 投递，接收人由订阅保存时
    # 的服务端校验确定。
    results = notification_service._dispatch_to_users(
        alert,
        None,
        user_ids=user_ids,
        channels=set(channels) if channels else None,
        raise_on_error=False,
    ) or []
    successes = [item for item in results if item.get('success')]
    failures = [item for item in results if not item.get('success')]
    if not successes:
        errors = '; '.join(
            f'{item.get("platform") or "channel"}: {item.get("error") or "delivery_failed"}'
            for item in failures
        )
        raise ValueError(errors or '没有可用的通知渠道')
    return {
        'platforms': sorted({str(item.get('platform') or '') for item in successes}),
        'failures': [
            {
                'platform': item.get('platform') or '',
                'error': item.get('error') or '',
            }
            for item in failures
        ],
    }


def _execute_run(run_id):
    row = _run_row(run_id)
    if not row or str(row['status']) not in {'pending', 'failed'}:
        return None
    if not _claim(run_id, int(row.get('attempts') or 0)):
        return None
    attempts = int(row.get('attempts') or 0) + 1
    try:
        export = exports.build_export(row.get('range') or '7d', row.get('format') or 'csv')
        summary = {
            'range': export['dashboard'].get('range'),
            'format': row.get('format') or 'csv',
            'recipients': len(row.get('recipients') or []),
            'generated_at': _iso(_now()),
        }
        stored = _store_report(
            run_id, export['filename'], export['content'], export['content_type'],
        )
        object_key = str(stored.get('object_key') or '') if stored else ''
        if stored:
            summary['object_key'] = object_key
        run = _run_item(row)
        run['object_key'] = object_key
        run['_dashboard'] = export['dashboard']
        delivery = _deliver(run)
        summary.update(delivery)
        _finish(
            run_id,
            status='success',
            error='' if not delivery['failures'] else '部分渠道投递失败',
            summary=summary,
            object_key=object_key,
        )
    except Exception as exc:  # noqa: BLE001 - 失败写入执行记录并等待重试
        retry_at = None
        if attempts < DEFAULT_MAX_ATTEMPTS:
            retry_at = _now() + timedelta(seconds=RETRY_DELAY_SECONDS * attempts)
        _finish(
            run_id,
            status='failed',
            error=str(exc) or '报表订阅执行失败',
            summary={
                'range': row.get('range') or '7d',
                'format': row.get('format') or 'csv',
                'attempts': attempts,
            },
            next_retry_at=retry_at,
        )
    return _run_row(run_id)
