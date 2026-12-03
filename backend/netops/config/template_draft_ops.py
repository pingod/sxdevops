"""配置模板转自动化任务草稿。

渲染与参数校验通过后才写 ``config_template_task_drafts``；草稿只保存脱敏后的
参数与渲染结果，不选择设备、不审批、不下发，也不写渲染历史。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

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
    from . import template_service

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
