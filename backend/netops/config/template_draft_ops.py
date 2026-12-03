"""配置模板转自动化任务草稿。

渲染与参数校验通过后才写 ``config_template_task_drafts``；草稿只保存脱敏后的
参数与渲染结果，不选择设备、不审批、不下发，也不写渲染历史。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from . import push_service, template_service

MAX_ID = 128


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value, limit: int = MAX_ID) -> str:
    return str(value or '').strip()[:limit]


def _object(value, field: str) -> dict[str, Any]:
    if value in (None, ''):
        return {}
    if not isinstance(value, dict):
        raise ValueError(f'{field} 必须是对象。')
    return value


def create_draft(conn, payload, user, actor=''):
    """按模板与参数生成任务草稿；渲染失败不写库。"""

    payload = payload if isinstance(payload, dict) else {}
    template_id = _text(payload.get('template_id') or payload.get('id'))
    if not template_id:
        raise ValueError('template_id 不能为空。')
    parameters = _object(
        payload.get('parameters') if payload.get('parameters') is not None
        else payload.get('values'),
        'parameters',
    )
    options = _object(payload.get('options'), 'options')

    template = template_service.get_template(conn, template_id)
    schema = template_service._schema_for(template)
    center = template_service._center()
    result = center['render_template_center'](
        content=template.get('content') or '',
        rollback=template.get('rollback') or '',
        schema=schema,
        values=parameters,
        vendor=template.get('vendor') or '',
        platform=template.get('platform_family') or '',
        software_version=template.get('software_version') or '',
        options=options,
    )
    if not result.get('success'):
        messages = []
        for error in result.get('errors') or []:
            message = error.get('message') if isinstance(error, dict) else str(error)
            if message:
                messages.append(str(message))
        raise ValueError(
            '模板渲染或参数校验未通过：' + '；'.join(messages[:5])
            if messages else '模板渲染或参数校验未通过，不能创建任务草稿。'
        )

    draft_id = str(uuid.uuid4())
    now = _now()
    username = str(getattr(user, 'username', '') or '')
    conn.execute(
        'INSERT INTO config_template_task_drafts ('
        'id, template_id, template_version, parameter_profile_id, '
        'parameters_json, rendered_output, render_summary_json, risk_level, '
        'validation_result_json, status, created_by, created_at, updated_at'
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?, ?, ?)",
        (
            draft_id,
            template_id,
            template.get('current_version') or '1.0',
            _text(payload.get('parameter_profile_id')),
            json.dumps(
                center['redact_parameter_values'](schema, parameters),
                ensure_ascii=False,
            ),
            center['redact_output'](result.get('rendered_output') or ''),
            json.dumps(
                {
                    'line_count': int(result.get('line_count') or 0),
                    'command_count': int(result.get('command_count') or 0),
                    'used_variables': list(result.get('used_variables') or []),
                    'defaulted_variables': list(result.get('defaulted_variables') or []),
                },
                ensure_ascii=False,
            ),
            str(result.get('risk_level') or 'none'),
            json.dumps(
                {
                    'warnings': list(result.get('warnings') or []),
                    'errors': list(result.get('errors') or []),
                    'risk_items': list(result.get('risk_items') or []),
                },
                ensure_ascii=False,
            ),
            username or _text(actor),
            now,
            now,
        ),
    )
    conn.commit()
    return {
        'id': draft_id,
        'status': 'draft',
        'success': True,
        'redirect_path': f'/automation/tasks?template_draft={draft_id}',
        'message': '任务草稿已创建；尚未选择设备、审批或执行。',
    }


MAX_LIST_PAGE_SIZE = 100
MAX_FILTER = 128

LIST_COLUMNS = (
    'd.id, d.template_id, d.template_version, d.parameter_profile_id, '
    'd.render_summary_json, d.risk_level, d.validation_result_json, d.status, '
    'd.created_by, d.created_at, d.updated_at, '
    't.name AS template_name, t.vendor AS vendor'
)


def _row_dict(row) -> dict[str, Any]:
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _json_dict(raw) -> dict[str, Any]:
    try:
        value = json.loads(raw or '{}')
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _redirect(draft_id: str) -> str:
    return f'/automation/tasks?template_draft={draft_id}'


def _summary(row) -> dict[str, Any]:
    summary = _json_dict(row.get('render_summary_json'))
    validation = _json_dict(row.get('validation_result_json'))
    warnings = validation.get('warnings')
    errors = validation.get('errors')
    return {
        'line_count': int(summary.get('line_count') or 0),
        'command_count': int(summary.get('command_count') or 0),
        'used_variables': list(summary.get('used_variables') or []),
        'defaulted_variables': list(summary.get('defaulted_variables') or []),
        'warning_count': len(warnings) if isinstance(warnings, list) else 0,
        'error_count': len(errors) if isinstance(errors, list) else 0,
    }


def _serialize_item(row) -> dict[str, Any]:
    row = _row_dict(row)
    draft_id = str(row.get('id') or '')
    return {
        'id': draft_id,
        'template_id': row.get('template_id') or '',
        'template_name': row.get('template_name') or '',
        'vendor': row.get('vendor') or '',
        'template_version': row.get('template_version') or '',
        'parameter_profile_id': row.get('parameter_profile_id') or '',
        'risk_level': row.get('risk_level') or 'none',
        'status': row.get('status') or 'draft',
        'created_by': row.get('created_by') or '',
        'created_at': row.get('created_at') or '',
        'updated_at': row.get('updated_at') or '',
        'summary': _summary(row),
        'redirect_path': _redirect(draft_id) if draft_id else '',
    }


def _page_args(page, page_size) -> tuple[int, int]:
    try:
        page = max(1, int(page or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(page_size or 20)
    except (TypeError, ValueError):
        page_size = 20
    return page, max(1, min(page_size, MAX_LIST_PAGE_SIZE))


def list_drafts(conn, status='', template_id='', created_by='', page=1, page_size=20):
    """分页列出任务草稿；只投影摘要，不返回参数与渲染正文。"""
    page, page_size = _page_args(page, page_size)
    clauses = []
    params: list[Any] = []
    for column, value in (
        ('d.status', _text(status, MAX_FILTER)),
        ('d.template_id', _text(template_id, MAX_FILTER)),
        ('d.created_by', _text(created_by, MAX_FILTER)),
    ):
        if value:
            clauses.append(f'{column} = ?')
            params.append(value)
    where = (' WHERE ' + ' AND '.join(clauses)) if clauses else ''

    count_row = conn.execute(
        f'SELECT COUNT(*) AS cnt FROM config_template_task_drafts d{where}',
        tuple(params),
    ).fetchone()
    total = int(_row_dict(count_row).get('cnt') or 0)

    rows = conn.execute(
        f'SELECT {LIST_COLUMNS} FROM config_template_task_drafts d '
        'LEFT JOIN templates t ON t.id = d.template_id'
        f'{where} ORDER BY d.created_at DESC, d.id DESC LIMIT ? OFFSET ?',
        tuple(params) + (page_size, (page - 1) * page_size),
    ).fetchall()
    return {
        'items': [_serialize_item(row) for row in rows or []],
        'total': total,
        'page': page,
        'page_size': page_size,
    }


def get_draft(conn, draft_id):
    """读取单条草稿详情；参数与渲染结果在写入时已脱敏。"""
    draft_id = _text(draft_id, MAX_ID)
    if not draft_id:
        raise LookupError('任务草稿不存在。')
    row = conn.execute(
        f'SELECT {LIST_COLUMNS}, d.parameters_json, d.rendered_output '
        'FROM config_template_task_drafts d '
        'LEFT JOIN templates t ON t.id = d.template_id WHERE d.id = ?',
        (draft_id,),
    ).fetchone()
    if not row:
        raise LookupError('任务草稿不存在。')
    data = _row_dict(row)
    item = _serialize_item(data)
    item['parameters'] = _json_dict(data.get('parameters_json'))
    item['rendered_output'] = data.get('rendered_output') or ''
    validation = _json_dict(data.get('validation_result_json'))
    item['validation'] = {
        'warnings': list(validation.get('warnings') or []),
        'errors': list(validation.get('errors') or []),
        'risk_items': list(validation.get('risk_items') or []),
    }
    return item


def delete_draft(conn, draft_id, actor=''):
    """删除草稿；只允许删除仍处于 ``draft`` 状态的任务草稿。"""
    draft_id = _text(draft_id, MAX_ID)
    if not draft_id:
        raise LookupError('任务草稿不存在。')
    row = conn.execute(
        'SELECT status FROM config_template_task_drafts WHERE id = ?',
        (draft_id,),
    ).fetchone()
    if not row:
        raise LookupError('任务草稿不存在。')
    status_value = _text(_row_dict(row).get('status') or 'draft', 32)
    if status_value != 'draft':
        raise ValueError('只有草稿状态的任务草稿可以删除。')
    conn.execute('DELETE FROM config_template_task_drafts WHERE id = ?', (draft_id,))
    conn.commit()
    return {'id': draft_id, 'deleted': True, 'status': status_value}


def push_draft(conn, draft_id, payload, actor=''):
    """按草稿固化的参数下发：模板版本必须仍是草稿生成时的版本。"""
    draft = get_draft(conn, draft_id)
    template_id = draft.get('template_id') or ''
    template = template_service.get_template(conn, template_id)
    draft_version = str(draft.get('template_version') or '')
    current_version = str(template.get('current_version') or '')
    if draft_version != current_version:
        raise ValueError('模板已更新到新版本，请重新生成任务草稿后再下发。')

    data = payload if isinstance(payload, dict) else {}
    request_data = dict(data)
    request_data['parameters'] = dict(draft.get('parameters') or {})
    result = push_service.push_template(conn, template_id, request_data, actor=actor)
    return {
        'draft_id': draft.get('id') or '',
        'template_id': template_id,
        'template_version': draft_version,
        **result,
    }
