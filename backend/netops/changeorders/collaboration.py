"""变更工单协作：附件、审批意见、结果复核、提醒、批量流转与导出。"""
from __future__ import annotations

import csv
import io
import os
import uuid
from datetime import datetime, timedelta, timezone

from django.conf import settings

from . import services

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
# 变更控制表只接受 PDF / Word / Excel，单文件上限 20 MiB。
MAX_CONTROL_SHEET_BYTES = 20 * 1024 * 1024
CONTROL_SHEET_EXTENSIONS = {
    'pdf': 'application/pdf',
    'doc': 'application/msword',
    'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'xls': 'application/vnd.ms-excel',
    'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
}
CONTROL_SHEET_UPLOAD_STATUSES = {'draft', 'initial_review', 'final_review', 'approved', 'implementing'}
ALLOWED_ATTACHMENT_EXTENSIONS = {
    'pdf', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'txt', 'log', 'csv',
    'xls', 'xlsx', 'doc', 'docx', 'ppt', 'pptx', 'zip',
}
PREVIEW_CONTENT_TYPES = {
    'pdf': 'application/pdf',
    'png': 'image/png',
    'jpg': 'image/jpeg',
    'jpeg': 'image/jpeg',
    'gif': 'image/gif',
    'webp': 'image/webp',
    'txt': 'text/plain; charset=utf-8',
    'log': 'text/plain; charset=utf-8',
    'csv': 'text/csv; charset=utf-8',
}
COMMENT_TYPES = ('comment', 'approval', 'rejection', 'result_review')
MAX_COMMENT_LENGTH = 4000
MAX_BULK_ORDERS = 100
# 导出改为分页流式输出，单次上限提高到 50000 行，避免一次性加载全部工单。
MAX_EXPORT_ROWS = 50000
EXPORT_PAGE_SIZE = 100
FINAL_STATUSES = {'completed', 'rolled_back', 'cancelled', 'rejected'}
RESULT_REVIEW_STATUSES = {'implementation_review', 'implementation_result_review'}


def _connection():
    from netops.engine.database.core import get_db_connection

    return get_db_connection()


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value, field, limit, *, required=False):
    text = str(value or '').strip()
    if not text:
        if required:
            raise ValueError(f'{field} 不能为空')
        return ''
    if len(text) > limit:
        raise ValueError(f'{field} 长度不能超过 {limit}')
    return text


def _root():
    root = os.path.realpath(str(settings.NETOPS_CHANGE_ATTACHMENT_ROOT))
    os.makedirs(root, exist_ok=True)
    return root


def _safe_path(path):
    root = _root()
    resolved = os.path.realpath(str(path or ''))
    try:
        if os.path.commonpath((root, resolved)) != root:
            raise ValueError('附件路径不合法')
    except ValueError as exc:
        raise ValueError('附件路径不合法') from exc
    return resolved


def _comment_row(row):
    return dict(row)


def _attachment_row(row):
    item = dict(row)
    return item


def _ensure_order(order_id, user):
    order = services.get_order(order_id, user)
    return order


def list_attachments(order_id, user):
    _ensure_order(order_id, user)
    with _connection() as conn:
        rows = conn.execute(
            '''SELECT id, order_id, file_name, file_size, created_at, uploaded_by
                 FROM change_order_control_sheet_attachments
                WHERE order_id = ? ORDER BY created_at ASC, id ASC''',
            (order_id,),
        ).fetchall()
    return [_attachment_row(row) for row in rows]


def save_attachment(order_id, upload, user):
    order = _ensure_order(order_id, user)
    status = str(order.get('status') or '')
    if status in FINAL_STATUSES:
        raise ValueError('终态工单不能更改附件')
    if status in RESULT_REVIEW_STATUSES:
        raise ValueError('实施结果审核中，不能修改工单或附件')
    detail = order.get('result_detail')
    detail = detail if isinstance(detail, dict) else {}
    if status in {'implementing', 'executing'} and str(detail.get('execution_started_at') or '').strip():
        raise ValueError('设备操作已经开始，不能更改附件')
    if upload is None:
        raise ValueError('请选择要上传的附件')
    original_name = os.path.basename(str(getattr(upload, 'name', '') or ''))
    if not original_name:
        raise ValueError('附件文件名不能为空')
    extension = original_name.rsplit('.', 1)[-1].lower() if '.' in original_name else ''
    if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
        raise ValueError(
            '不支持的附件类型；允许: '
            + ', '.join(sorted(ALLOWED_ATTACHMENT_EXTENSIONS))
        )
    size = int(getattr(upload, 'size', 0) or 0)
    if size <= 0:
        raise ValueError('附件内容为空')
    if size > MAX_ATTACHMENT_BYTES:
        raise ValueError('附件不能超过 10 MB')
    root = _root()
    stored_name = f'{order_id}-{uuid.uuid4().hex}{"." + extension if extension else ""}'
    path = os.path.realpath(os.path.join(root, stored_name))
    if os.path.commonpath((root, path)) != root:
        raise ValueError('附件路径不合法')
    with open(path, 'wb') as handle:
        for chunk in upload.chunks():
            handle.write(chunk)
    attachment_id = f'att-{uuid.uuid4().hex[:12]}'
    now = _now()
    try:
        with _connection() as conn:
            conn.execute(
                '''INSERT INTO change_order_control_sheet_attachments
                       (id, order_id, file_path, file_name, file_size, created_at, uploaded_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?)''',
                (
                    attachment_id, order_id, path, original_name, size, now,
                    str(user.get('username') or ''),
                ),
            )
            _reopen_after_scope_change(
                conn, order, user,
                reason=f'工单附件已变更: {attachment_id}',
                occurred_at=now,
            )
            conn.commit()
    except Exception:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise
    return {
        'id': attachment_id, 'order_id': order_id, 'file_name': original_name,
        'file_size': size, 'created_at': now,
        'uploaded_by': str(user.get('username') or ''),
    }


def upload_control_sheet(order_id, upload, user, note=''):
    """上传变更控制表：仅申请人或管理员，且审批后上传会让原审批失效。"""
    from . import snapshot

    order = _ensure_order(order_id, user)
    status = str(order.get('status') or '')
    if status in FINAL_STATUSES:
        raise ValueError('终态工单不能更改控制表附件')
    if status not in CONTROL_SHEET_UPLOAD_STATUSES:
        raise ValueError(
            f'当前工单状态 {status} 不允许上传变更控制表附件；'
            f'允许的状态：{", ".join(sorted(CONTROL_SHEET_UPLOAD_STATUSES))}'
        )
    detail = order.get('result_detail')
    detail = detail if isinstance(detail, dict) else {}
    if status in {'implementing', 'executing'} and str(detail.get('execution_started_at') or '').strip():
        raise ValueError('设备操作已经开始，不能更改控制表附件')
    is_admin = _is_admin(user)
    if str(order.get('requester_id') or '') != str(user.get('id') or '') and not is_admin:
        raise PermissionError('只有工单申请人或管理员才能上传变更控制表附件')
    if upload is None:
        raise ValueError('请选择要上传的控制表文件')
    original_name = os.path.basename(str(getattr(upload, 'name', '') or ''))
    extension = original_name.rsplit('.', 1)[-1].lower() if '.' in original_name else ''
    content_type = CONTROL_SHEET_EXTENSIONS.get(extension)
    if not content_type:
        raise ValueError('仅允许上传 PDF、Word（.doc/.docx）、Excel（.xls/.xlsx）文件')
    size = int(getattr(upload, 'size', 0) or 0)
    if size <= 0:
        raise ValueError('上传的文件不能为空')
    if size > MAX_CONTROL_SHEET_BYTES:
        raise ValueError('控制表不能超过 20 MB')

    root = _root()
    attachment_id = f'cs-{uuid.uuid4().hex[:12]}'
    stored_name = f'{attachment_id}.{extension}'
    path = os.path.realpath(os.path.join(root, stored_name))
    if os.path.commonpath((root, path)) != root:
        raise ValueError('附件路径不合法')
    with open(path, 'wb') as handle:
        for chunk in upload.chunks():
            handle.write(chunk)

    now = _now()
    note = _text(note, 'note', 4000)
    try:
        with _connection() as conn:
            conn.execute(
                '''INSERT INTO change_order_control_sheet_attachments
                       (id, order_id, file_path, file_name, file_size, created_at, uploaded_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?)''',
                (
                    attachment_id, order_id, path, original_name, size, now,
                    str(user.get('username') or ''),
                ),
            )
            _reopen_after_scope_change(
                conn, order, user,
                reason=f'控制表附件已变更: {attachment_id}' + (f'（{note}）' if note else ''),
                occurred_at=now,
            )
            conn.commit()
    except Exception:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise
    return {
        'id': attachment_id,
        'order_id': order_id,
        'file_name': original_name,
        'file_size': size,
        'content_type': content_type,
        'created_at': now,
        'note': note,
        'uploaded_by': str(user.get('username') or ''),
    }


def _reopen_after_scope_change(conn, order, user, *, reason, occurred_at):
    """审批后附件变化：作废一次性授权，并把工单退回初审。"""
    from . import snapshot

    status = str(order.get('status') or '')
    detail = order.get('result_detail')
    detail = dict(detail) if isinstance(detail, dict) else {}
    requires_review = (
        status in {'approved', 'implementing', 'executing', 'failed', 'final_review'}
        or bool(detail.get('approval_snapshot_hash'))
    )
    snapshot.archive_authorization(
        detail,
        actor={'id': str(user.get('id') or ''), 'username': str(user.get('username') or '')},
        reason=reason,
        at=occurred_at,
    )
    events = detail.get('lifecycle_events')
    events = events if isinstance(events, list) else []
    events.append({
        'event_id': f'attachment-{uuid.uuid4().hex}',
        'status': 'approval_invalidated' if requires_review else 'attachment_changed',
        'summary': reason,
        'actor': {
            'id': str(user.get('id') or ''),
            'username': str(user.get('username') or ''),
        },
        'occurred_at': occurred_at,
    })
    detail['lifecycle_events'] = events
    updates = {'result_detail': detail}
    if requires_review:
        updates.update({
            'status': 'initial_review',
            'initial_reviewer_id': '',
            'initial_reviewer_username': '',
            'assigned_final_approver_id': '',
            'assigned_final_approver_username': '',
            'final_approver_id': '',
            'final_approver_username': '',
            'approver_id': '',
            'approver_username': '',
            'actual_start': '',
            'actual_end': '',
            'result_summary': '',
        })
    from netops.engine.services import change_order_service

    change_order_service.update_change_order(
        conn, str(order.get('id') or ''), updates, commit=False,
    )


def get_attachment_file(order_id, attachment_id, user):
    _ensure_order(order_id, user)
    with _connection() as conn:
        row = conn.execute(
            '''SELECT * FROM change_order_control_sheet_attachments
                WHERE id = ? AND order_id = ?''',
            (attachment_id, order_id),
        ).fetchone()
    if not row:
        raise LookupError('附件不存在')
    item = dict(row)
    path = _safe_path(item.get('file_path'))
    if not os.path.isfile(path):
        raise LookupError('附件文件不存在')
    return path, item.get('file_name') or 'attachment'


def get_attachment_preview(order_id, attachment_id, user):
    """返回可内联预览的附件路径与内容类型；Office/压缩包仍走下载。"""
    path, file_name = get_attachment_file(order_id, attachment_id, user)
    extension = file_name.rsplit('.', 1)[-1].lower() if '.' in file_name else ''
    content_type = PREVIEW_CONTENT_TYPES.get(extension)
    if not content_type:
        raise ValueError('该附件类型不支持在线预览，请下载后查看')
    return path, file_name, content_type


def delete_attachment(order_id, attachment_id, user):
    order = _ensure_order(order_id, user)
    status = str(order.get('status') or '')
    if status in FINAL_STATUSES:
        raise ValueError('终态工单不能更改附件')
    detail = order.get('result_detail')
    detail = detail if isinstance(detail, dict) else {}
    if status in {'implementing', 'executing'} and str(detail.get('execution_started_at') or '').strip():
        raise ValueError('设备操作已经开始，不能更改附件')
    with _connection() as conn:
        row = conn.execute(
            '''SELECT * FROM change_order_control_sheet_attachments
                WHERE id = ? AND order_id = ?''',
            (attachment_id, order_id),
        ).fetchone()
        if not row:
            raise LookupError('附件不存在')
        conn.execute(
            'DELETE FROM change_order_control_sheet_attachments WHERE id = ?',
            (attachment_id,),
        )
        _reopen_after_scope_change(
            conn, order, user,
            reason=f'工单附件已删除: {attachment_id}',
            occurred_at=_now(),
        )
        conn.commit()
    try:
        os.unlink(_safe_path(dict(row).get('file_path')))
    except (OSError, ValueError):
        pass
    return {'id': attachment_id, 'deleted': True}


def list_comments(order_id, user, limit=200):
    _ensure_order(order_id, user)
    with _connection() as conn:
        rows = conn.execute(
            '''SELECT * FROM change_order_comments WHERE order_id = ?
                ORDER BY created_at ASC, id ASC LIMIT ?''',
            (order_id, max(1, min(int(limit or 200), 500))),
        ).fetchall()
    return [_comment_row(row) for row in rows]


def record_comment(conn, order_id, content, user, comment_type='comment'):
    text = _text(content, 'content', MAX_COMMENT_LENGTH, required=True)
    comment_type = comment_type if comment_type in COMMENT_TYPES else 'comment'
    comment_id = f'cmt-{uuid.uuid4().hex[:12]}'
    now = _now()
    conn.execute(
        '''INSERT INTO change_order_comments
               (id, order_id, author_id, author_username, comment_type, content, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (
            comment_id, order_id, str(user.get('id') or ''),
            str(user.get('username') or ''), comment_type, text, now,
        ),
    )
    return {
        'id': comment_id, 'order_id': order_id,
        'author_id': str(user.get('id') or ''),
        'author_username': str(user.get('username') or ''),
        'comment_type': comment_type, 'content': text, 'created_at': now,
    }


def add_comment(order_id, data, user):
    _ensure_order(order_id, user)
    data = data if isinstance(data, dict) else {}
    content = _text(data.get('content'), 'content', MAX_COMMENT_LENGTH, required=True)
    with _connection() as conn:
        comment = record_comment(conn, order_id, content, user, 'comment')
        conn.commit()
    return comment


def _is_admin(user):
    return user.get('role') == 'Administrator'


def _can_result_review(order, user):
    if _is_admin(user):
        return True
    user_id = str(user.get('id') or '')
    username = str(user.get('username') or '')
    if user_id and user_id in {
        str(order.get('assigned_final_approver_id') or ''),
        str(order.get('final_approver_id') or ''),
    }:
        return True
    if username and username in {
        str(order.get('assigned_final_approver_username') or ''),
        str(order.get('final_approver_username') or ''),
    }:
        return True
    from netops.engine.services.change_order_service import control_sheet_result_reviewer

    reviewer = control_sheet_result_reviewer(order.get('control_sheet') or {})
    return bool(
        (user_id and user_id == str(reviewer.get('id') or ''))
        or (username and username == str(reviewer.get('username') or ''))
    )


def result_review(order_id, data, user):
    data = data if isinstance(data, dict) else {}
    order = _ensure_order(order_id, user)
    status = str(order.get('status') or '')
    if status not in RESULT_REVIEW_STATUSES:
        raise ValueError('当前状态不在实施复核阶段')
    if not _can_result_review(order, user):
        raise PermissionError('只有指定复核人或管理员可以提交实施复核')
    decision = _text(data.get('decision'), 'decision', 16, required=True).lower()
    if decision not in {'pass', 'fail'}:
        raise ValueError('decision 必须为 pass 或 fail')
    summary = _text(data.get('summary'), 'summary', 4000, required=True)
    detail = data.get('detail')
    if detail is not None and not isinstance(detail, dict):
        raise ValueError('detail 必须是对象')
    comment = _text(data.get('comment'), 'comment', MAX_COMMENT_LENGTH)
    next_status = 'failed' if decision == 'fail' else (
        'implementation_result_review' if status == 'implementation_review' else 'completed'
    )
    existing_detail = order.get('result_detail')
    existing_detail = existing_detail if isinstance(existing_detail, dict) else {}
    merged = {
        **existing_detail,
        'review_decision': decision,
        'review_summary': summary,
        'review_comment': comment,
        'reviewed_by': str(user.get('username') or ''),
        'reviewed_at': _now(),
    }
    if detail:
        merged['review_detail'] = detail
    updates = {
        'status': next_status,
        'result_summary': summary,
        'result_detail': merged,
    }
    if next_status in {'completed', 'failed'}:
        updates['actual_end'] = _now()
    from netops.engine.services import change_order_service

    with _connection() as conn:
        updated = change_order_service.update_change_order(conn, order_id, updates)
        record_comment(
            conn, order_id,
            f"实施复核{'通过' if decision == 'pass' else '不通过'}：{summary}"
            + (f"\n{comment}" if comment else ''),
            user, 'result_review',
        )
        conn.commit()
    if not updated:
        raise LookupError('变更工单不存在')
    return updated


def _parse_time(value):
    text = str(value or '').strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def reminders(user):
    summary = services.get_summary(user)
    bookmarks = set(services.list_bookmarks(user))
    rows = services.list_orders(
        {'page': 1, 'page_size': 100, 'status': ''}, user,
    ).get('items') or []
    now = datetime.now(timezone.utc)
    upcoming, review_pending = [], []
    for row in rows:
        status = str(row.get('status') or '')
        if status in RESULT_REVIEW_STATUSES:
            review_pending.append({
                'id': row.get('id'),
                'order_number': row.get('order_number'),
                'title': row.get('title'),
                'status': status,
                'reason': '待实施复核',
            })
            continue
        if status in FINAL_STATUSES or str(row.get('id')) not in bookmarks:
            continue
        scheduled = _parse_time(row.get('scheduled_start'))
        if scheduled and now <= scheduled <= now + timedelta(hours=24):
            upcoming.append({
                'id': row.get('id'),
                'order_number': row.get('order_number'),
                'title': row.get('title'),
                'status': status,
                'scheduled_start': row.get('scheduled_start'),
                'reason': '24 小时内开始',
            })
    return {
        'my_todo_count': int(summary.get('my_todo_count') or 0),
        'group_todo_count': int(summary.get('group_todo_count') or 0),
        'bookmark_count': len(bookmarks),
        'upcoming': upcoming[:10],
        'result_review_pending': review_pending[:10],
    }


def bulk_transition(ids, status, user):
    if not isinstance(ids, list) or not ids:
        raise ValueError('ids 必须是非空数组')
    values = []
    for value in ids:
        text = str(value or '').strip()
        if text and text not in values:
            values.append(text)
    if not values:
        raise ValueError('ids 必须是非空数组')
    if len(values) > MAX_BULK_ORDERS:
        raise ValueError(f'单次最多处理 {MAX_BULK_ORDERS} 条工单')
    status = _text(status, 'status', 32, required=True).lower()
    items = []
    for order_id in values:
        try:
            order = services.transition_order(order_id, {'status': status}, user)
            items.append({
                'id': order_id, 'ok': True,
                'status': order.get('status'),
                'order_number': order.get('order_number'),
            })
        except Exception as exc:  # noqa: BLE001 - 逐条失败不影响其余工单
            items.append({'id': order_id, 'ok': False, 'message': str(exc) or '流转失败'})
    return {
        'items': items,
        'succeeded': sum(1 for item in items if item['ok']),
        'failed': sum(1 for item in items if not item['ok']),
    }


def _export_filters(params):
    params = params if isinstance(params, dict) else {}
    return {
        'status': str(params.get('status') or ''),
        'priority': str(params.get('priority') or ''),
        'search': str(params.get('search') or ''),
        'order_type': str(params.get('order_type') or ''),
    }


def export_plan(params, user, *, limit=MAX_EXPORT_ROWS):
    """返回 (逐行迭代器, 总数, 是否截断)，按页读取，避免一次性加载。

    第一页立即查询以取得总数与截断标记；后续页在迭代时按需查询，
    供视图用 ``StreamingHttpResponse`` 边取边写。
    """
    base = _export_filters(params)
    page_size = EXPORT_PAGE_SIZE
    first = services.list_orders({**base, 'page': 1, 'page_size': page_size}, user)
    first_items = list(first.get('items') or [])
    total = int(first.get('total') or 0)
    capped = max(0, min(total, int(limit or 0)))

    def rows():
        yielded = 0
        page_items, page = first_items, 1
        while page_items and yielded < capped:
            for item in page_items:
                if yielded >= capped:
                    return
                yielded += 1
                yield item
            if yielded >= total:
                return
            page += 1
            payload = services.list_orders(
                {**base, 'page': page, 'page_size': page_size}, user,
            )
            page_items = list(payload.get('items') or [])

    return rows(), total, total > capped


def export_rows(params, user, *, limit=MAX_EXPORT_ROWS):
    rows, _total, _truncated = export_plan(params, user, limit=limit)
    return list(rows)


EXPORT_COLUMNS = (
    ('order_number', '工单号'),
    ('title', '标题'),
    ('order_type', '类型'),
    ('priority', '优先级'),
    ('risk_level', '风险等级'),
    ('status', '状态'),
    ('requester_username', '申请人'),
    ('assigned_initial_reviewer_username', '初审人'),
    ('assigned_final_approver_username', '终审人'),
    ('scheduled_start', '计划开始'),
    ('scheduled_end', '计划结束'),
    ('created_at', '创建时间'),
    ('updated_at', '更新时间'),
)


def _csv_cell(value):
    text = '' if value is None else str(value)
    if text.startswith(('=', '+', '-', '@')):
        return f"'{text}"
    return text


def export_csv_header():
    buffer = io.StringIO()
    csv.writer(buffer).writerow([label for _key, label in EXPORT_COLUMNS])
    return buffer.getvalue()


def export_csv_row(row):
    buffer = io.StringIO()
    csv.writer(buffer).writerow([
        _csv_cell(row.get(key)) for key, _label in EXPORT_COLUMNS
    ])
    return buffer.getvalue()


def export_csv(rows):
    return export_csv_header() + ''.join(export_csv_row(row) for row in rows)
