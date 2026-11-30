"""Wave 2 TextFSM 模板管理：文件型模板的浏览、编辑、沙箱测试与自动生成。"""
from __future__ import annotations

import re


def _textfsm():
    from netops.engine.core import textfsm

    return textfsm


def list_templates(params, page, page_size):
    textfsm = _textfsm()
    items = textfsm.list_templates(
        platform_filter=str(params.get('platform') or ''),
        search=str(params.get('search') or ''),
        exact_platform=str(params.get('exact_platform') or '').lower() in {'1', 'true', 'yes'},
        vendor_filter=str(params.get('vendor') or ''),
        platform_family_filter=str(params.get('platform_family') or ''),
        version_filter=str(params.get('version') or ''),
    )
    source = str(params.get('source') or '').strip()
    if source:
        items = [item for item in items if item.get('source') == source]
    total = len(items)
    start = (page - 1) * page_size
    return items[start:start + page_size], total


def platforms():
    return _textfsm().get_supported_platforms()


def command_suggestions(platform, query, limit=8):
    return _textfsm().list_template_suggestions(
        str(platform or ''), str(query or ''), max(1, min(int(limit or 8), 20)),
    )


def get_template(filename):
    textfsm = _textfsm()
    content, source = textfsm.get_template_content(filename)
    display_filename = textfsm.canonical_template_filename(filename)
    return {
        'filename': display_filename,
        'content': content,
        'source': source,
        'editable': source == 'custom',
        'default_sample': textfsm.TEMPLATE_DEFAULT_SAMPLES.get(display_filename, ''),
        'action_code': textfsm.template_action_code(content),
        'content_hash': textfsm.template_content_hash(content),
    }


def _filename_from_payload(payload):
    textfsm = _textfsm()
    filename = str(payload.get('filename') or '').strip()
    if filename:
        return filename
    platform = str(payload.get('platform') or '').strip().lower()
    platform_family = str(payload.get('platform_family') or '').strip().lower()
    version = str(payload.get('version') or '').strip().lower()
    command = str(payload.get('command') or '').strip().lower()
    platform = textfsm.resolve_textfsm_template_namespace(
        platform, platform_family=platform_family, version=version,
    )
    if not platform or not command:
        raise ValueError('必须提供 filename 或 (platform + command)')
    command_part = re.sub(r'[^a-zA-Z0-9]+', '_', command).strip('_')
    return f'{platform}_{command_part}.textfsm'


def create_template(payload):
    textfsm = _textfsm()
    content = str(payload.get('content') or '')
    if not content.strip():
        raise ValueError('模板内容不能为空')
    filename = _filename_from_payload(payload)
    if not filename.endswith('.textfsm'):
        filename = f'{filename}.textfsm'
    try:
        result = textfsm.save_custom_template(
            filename, content,
            action_code=payload.get('action_code'),
            create_only=True,
        )
    except textfsm.TemplateConflictError as exc:
        raise FileExistsError(str(exc)) from exc
    return {'success': True, 'data': result, 'message': '模板已保存'}


def update_template(filename, payload):
    textfsm = _textfsm()
    content = str(payload.get('content') or '')
    if not content.strip():
        raise ValueError('模板内容不能为空')
    expected_hash = payload.get('expected_hash')
    if expected_hash is not None and not str(expected_hash).strip():
        raise ValueError('expected_hash 必须是 SHA-256 十六进制值')
    expected_source = payload.get('expected_source')
    try:
        if 'action_code' not in payload:
            existing_content, _source = textfsm.get_template_content(filename)
            action_code = textfsm.template_action_code(existing_content)
        else:
            action_code = str(payload.get('action_code') or '').strip()
        result = textfsm.save_custom_template(
            filename, content,
            action_code=action_code,
            expected_hash=str(expected_hash).strip() if expected_hash is not None else None,
            expected_source=expected_source,
        )
    except textfsm.TemplateConflictError as exc:
        raise FileExistsError(str(exc)) from exc
    return {'success': True, 'data': result, 'message': '模板已更新'}


def delete_template(filename):
    textfsm = _textfsm()
    try:
        _content, source = textfsm.get_template_content(filename)
        if source == 'builtin':
            raise PermissionError('内置模板不可删除，只能通过上传同名自定义模板进行覆盖')
    except FileNotFoundError:
        pass
    if not textfsm.delete_custom_template(filename):
        raise LookupError(f'自定义模板不存在: {filename}')
    return {'success': True, 'message': '模板已删除'}


def test_template(content, sample_output):
    from netops.engine.services.textfsm_sandbox_service import (
        TextFSMSandboxError,
        parse_template_in_sandbox,
    )

    if not str(content or '').strip():
        raise ValueError('模板内容不能为空')
    if not str(sample_output or '').strip():
        raise ValueError('样本输出不能为空')
    try:
        records = parse_template_in_sandbox(
            content, sample_output,
            timeout_seconds=30,
            max_template_bytes=256_000,
            max_output_bytes=2_000_000,
            max_records=1_000,
            max_fields=128,
        )
    except TextFSMSandboxError as exc:
        return {
            'success': False,
            'data': None,
            'error_code': exc.code,
            'message': exc.message,
        }
    return {
        'success': True,
        'data': {
            'records': records,
            'count': len(records),
            'fields': list(records[0].keys()) if records else [],
        },
        'message': '解析成功' if records else '模板匹配为空，请检查模板规则是否与样本匹配',
    }


def auto_generate(sample_output):
    from netops.engine.services.textfsm_builder_service import auto_generate_template

    if not str(sample_output or '').strip():
        raise ValueError('样本输出内容不能为空')
    result = auto_generate_template(sample_output)
    return {
        'success': True,
        'data': {'content': result['template'], **result},
        'message': '模板生成成功',
    }