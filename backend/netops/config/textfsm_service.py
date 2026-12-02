"""Wave 2 TextFSM 模板管理：文件型模板的浏览、编辑、沙箱测试与自动生成。"""
from __future__ import annotations

import re

# 华三具体平台与解析平台族的动作命令目录对照，沿用上游口径。
_H3C_ACTION_PROFILE_ALIASES = {
    'h3c_comware_v3': 'h3c_comware_v3',
    'h3c_comware_v5': 'hp_comware',
    'h3c_comware_v7': 'h3c_comware',
    'h3c_comware_v9': 'h3c_comware9',
}

# 动作编码到中英文分组的人工归类；未登记的动作统一归入「其他查询」。
_TEXTFSM_ACTION_GROUPS = {
    'get_interface_brief': ('基础网络查询', 'Basic network queries'),
    'get_interfaces': ('基础网络查询', 'Basic network queries'),
    'get_ip_interfaces': ('基础网络查询', 'Basic network queries'),
    'get_arp_table': ('基础网络查询', 'Basic network queries'),
    'get_mac_table': ('基础网络查询', 'Basic network queries'),
    'get_vlan_table': ('基础网络查询', 'Basic network queries'),
    'get_lldp_neighbors': ('基础网络查询', 'Basic network queries'),
    'get_transceivers': ('基础网络查询', 'Basic network queries'),
    'get_link_aggregation': ('基础网络查询', 'Basic network queries'),
    'get_route_table': ('路由协议分析', 'Routing protocol analysis'),
    'get_bgp_neighbors': ('路由协议分析', 'Routing protocol analysis'),
    'get_ospf_neighbors': ('路由协议分析', 'Routing protocol analysis'),
    'get_isis_neighbors': ('路由协议分析', 'Routing protocol analysis'),
    'get_stp': ('路由协议分析', 'Routing protocol analysis'),
    'get_bfd_sessions': ('路由协议分析', 'Routing protocol analysis'),
    'get_ntp_status': ('路由协议分析', 'Routing protocol analysis'),
    'get_bgp_routes': ('路由协议分析', 'Routing protocol analysis'),
    'get_version': ('系统状态监控', 'System status monitoring'),
    'get_temperature': ('系统状态监控', 'System status monitoring'),
    'get_fans': ('系统状态监控', 'System status monitoring'),
    'get_power': ('系统状态监控', 'System status monitoring'),
    'get_logbuffer': ('系统状态监控', 'System status monitoring'),
    'get_interface_description': ('系统状态监控', 'System status monitoring'),
    'get_uptime': ('系统状态监控', 'System status monitoring'),
    'get_irf': ('系统状态监控', 'System status monitoring'),
    'get_cpu': ('系统状态监控', 'System status monitoring'),
    'get_memory': ('系统状态监控', 'System status monitoring'),
}

# 这两个动作返回的是整段配置文本，没有可供结构化解析的表格字段。
_TEXTFSM_EXCLUDED_ACTION_CODES = frozenset({
    'get_running_config',
    'get_startup_config',
})


def _textfsm():
    from netops.engine.core import textfsm

    return textfsm


def _action_catalog():
    from netops.engine.services import platform_registry_service

    return platform_registry_service


def action_options(platform):
    """返回平台可关联的解析动作清单，供模板编写时选择动作编码。"""
    textfsm = _textfsm()
    catalog = _action_catalog()
    normalized_platform = str(platform or '').strip().lower()
    profile_code = _H3C_ACTION_PROFILE_ALIASES.get(normalized_platform, normalized_platform)
    parser_platform = textfsm.resolve_textfsm_platform(normalized_platform) or normalized_platform
    # VRP8 沿用与华为 VRP 相同的命令目录。
    if parser_platform == 'huawei_vrpv8':
        parser_platform = 'huawei_vrp'
    try:
        commands = catalog.get_profile_action_commands({
            'platform_code': profile_code,
            'parser_platform': parser_platform,
        })
    except Exception:  # noqa: BLE001 - 平台目录缺失时只返回不可用动作
        commands = {}
    items = []
    for definition in catalog.iter_action_definitions():
        action_code = str(definition.get('action_code') or '')
        if action_code in _TEXTFSM_EXCLUDED_ACTION_CODES:
            continue
        group_zh, group_en = _TEXTFSM_ACTION_GROUPS.get(
            action_code, ('其他查询', 'Other queries'),
        )
        command = commands.get(action_code)
        items.append({
            'action_code': action_code,
            'name_zh': definition.get('name_zh') or action_code,
            'name_en': definition.get('name_en') or action_code,
            'purpose': definition.get('purpose') or '',
            'risk': definition.get('risk') or 'low',
            'command': command,
            'group_zh': group_zh,
            'group_en': group_en,
            'available': bool(command),
        })
    return items


def _optional_text(payload, key):
    value = payload.get(key)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _record_list(records):
    if not isinstance(records, list):
        return []
    return [record for record in records if isinstance(record, dict)]


def smart_parse(payload):
    """按命令回显自动选择解析通道，返回结构化记录。"""
    textfsm = _textfsm()
    output = str(payload.get('output') or '')
    command = str(payload.get('command') or '')
    if not output.strip():
        raise ValueError('设备输出内容不能为空')
    if not command.strip():
        raise ValueError('查询命令不能为空')
    result = textfsm.smart_parse_cli(
        output=output,
        command=command.strip(),
        platform=_optional_text(payload, 'platform'),
        version=_optional_text(payload, 'version'),
        model=_optional_text(payload, 'model'),
    ) or {}
    try:
        confidence = round(float(result.get('confidence') or 0.0), 4)
    except (TypeError, ValueError):
        confidence = 0.0
    records = _record_list(result.get('data'))
    success = bool(result.get('success'))
    return {
        'success': success,
        'platform': result.get('platform') or _optional_text(payload, 'platform'),
        'command': result.get('command') or command.strip(),
        'template': result.get('template'),
        'template_source': result.get('template_source'),
        'confidence': confidence,
        'candidate_rows': int(result.get('candidate_rows') or 0),
        'matched_rows': int(result.get('matched_rows') or len(records)),
        'data': records,
        'message': result.get('message') or (
            '解析成功' if records else '未找到匹配的解析模板，且未匹配到任何原生解析通道'
        ),
    }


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