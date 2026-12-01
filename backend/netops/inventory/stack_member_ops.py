"""交换机堆叠成员档案：列表、导入、SNMP 对账与成员更换。

引擎 `stack_member_service` 负责冲突检测、幂等写入与 SNMP 对账；这里只做
参数校验、字段裁剪与中文错误收敛，避免把引擎内部异常直接暴露给前端。
"""
from __future__ import annotations

import re
from typing import Any

MAX_IMPORT_ROWS = 1000
MAX_MEMBER_NUMBER = 64
MAX_TEXT = 128
MAX_NOTES = 500

_FIELD_LABELS = {
    'stack_asset_tag': '堆叠资产标签',
    'member_number': '成员编号',
    'physical_asset_tag': '物理资产标签',
    'serial_number': '序列号',
    'model': '型号',
    'rack_id': '机架 ID',
    'rack_name': '机架名称',
    'u_start': '机架起始 U 位',
    'u_height': '机架 U 高',
    'notes': '备注',
}

_CONFLICT_TRANSLATIONS = (
    (re.compile(r'^Logical stack asset not found: (.*)$'),
     '未找到堆叠逻辑资产：{0}。'),
    (re.compile(r'^Rack not found: (.*)$'), '未找到机架：{0}。'),
    (re.compile(r'^Member number must be an integer >= 1$'),
     '成员编号必须是大于等于 1 的整数。'),
    (re.compile(r'^Rack U start must be an integer >= 1$'),
     '机架起始 U 位必须是大于等于 1 的整数。'),
    (re.compile(r'^Rack U height must be an integer >= 1$'),
     '机架 U 高必须是大于等于 1 的整数。'),
    (re.compile(r'^Duplicate stack member slot \((.*)\) also appears on row (\d+)$'),
     '堆叠成员槽位（{0}）与第 {1} 行重复。'),
    (re.compile(r'^Duplicate serial number (.*) in import file \(row (\d+)\)$'),
     '序列号 {0} 在导入文件的第 {1} 行重复。'),
    (re.compile(r'^Serial number (.*) is already assigned to another active stack member \((.*)\)$'),
     '序列号 {0} 已分配给其他活动堆叠成员（{1}）。'),
    (re.compile(r'^Duplicate physical asset tag (.*) in import file \(row (\d+)\)$'),
     '物理资产标签 {0} 在导入文件的第 {1} 行重复。'),
    (re.compile(r'^Physical asset tag (.*) is already assigned to another active stack member \((.*)\)$'),
     '物理资产标签 {0} 已分配给其他活动堆叠成员（{1}）。'),
    (re.compile(r'^Rack U range (.*) overlaps with row (\d+) \((.*)\)$'),
     '机架 U 位 {0} 与第 {1} 行（{2}）重叠。'),
)


def _service():
    from netops.engine.services import stack_member_service

    return stack_member_service


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _require_text(value: Any, label: str, limit: int = MAX_TEXT) -> str:
    text = _clean(value, limit)
    if not text:
        raise ValueError(f'{label}不能为空。')
    return text


def _int_value(value: Any, label: str, minimum: int, maximum: int) -> int:
    if value is None or str(value).strip() == '':
        raise ValueError(f'{label}不能为空。')
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{label}必须是整数。') from exc
    if number < minimum or number > maximum:
        raise ValueError(f'{label}必须在 {minimum} 到 {maximum} 之间。')
    return number


def _optional_int(value: Any, label: str, minimum: int, maximum: int) -> int | None:
    if value is None or str(value).strip() == '':
        return None
    return _int_value(value, label, minimum, maximum)


def _translate_conflict(entry: dict[str, Any]) -> dict[str, Any]:
    message = str(entry.get('message') or '').strip()
    for pattern, template in _CONFLICT_TRANSLATIONS:
        match = pattern.match(message)
        if match:
            message = template.format(*match.groups())
            break
    return {
        'row_number': entry.get('row_number'),
        'field': entry.get('field'),
        'field_label': _FIELD_LABELS.get(str(entry.get('field') or ''), '字段'),
        'message': message,
    }


def _normalize_rows(rows: Any) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        raise ValueError('rows 必须是数组。')
    if not rows:
        raise ValueError('请至少提供一行堆叠成员数据。')
    if len(rows) > MAX_IMPORT_ROWS:
        raise ValueError(f'单次最多导入 {MAX_IMPORT_ROWS} 行堆叠成员。')
    normalized: list[dict[str, Any]] = []
    for index, raw in enumerate(rows, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f'第 {index} 行必须是对象。')
        row_number = raw.get('row_number')
        if row_number is None or str(row_number).strip() == '':
            row_number = index
        normalized.append({
            'row_number': _int_value(row_number, f'第 {index} 行行号', 1, 1000000),
            'stack_asset_tag': _require_text(
                raw.get('stack_asset_tag') or raw.get('asset_tag'),
                f'第 {index} 行堆叠资产标签',
            ),
            'member_number': _int_value(
                raw.get('member_number'),
                f'第 {index} 行成员编号',
                1,
                MAX_MEMBER_NUMBER,
            ),
            'physical_asset_tag': _clean(raw.get('physical_asset_tag')),
            'serial_number': _clean(raw.get('serial_number') or raw.get('sn')),
            'model': _clean(raw.get('model')),
            'rack_id': _clean(raw.get('rack_id')) or None,
            'rack_name': _clean(raw.get('rack_name')),
            'u_start': _optional_int(raw.get('u_start'), f'第 {index} 行机架起始 U 位', 1, 60),
            'u_height': _optional_int(raw.get('u_height'), f'第 {index} 行机架 U 高', 1, 48) or 1,
            'notes': _clean(raw.get('notes'), MAX_NOTES),
        })
    return normalized


def _sanitize_preview(payload: dict[str, Any]) -> dict[str, Any]:
    summary = payload.get('summary') or {}
    items = []
    for item in payload.get('items') or []:
        if not isinstance(item, dict):
            continue
        items.append({
            'row_number': item.get('row_number'),
            'action': item.get('action'),
            'asset_id': item.get('asset_id'),
            'stack_asset_tag': item.get('stack_asset_tag'),
            'member_number': item.get('member_number'),
            'existing_member_id': item.get('existing_member_id'),
            'physical_asset_tag': item.get('physical_asset_tag'),
            'serial_number': item.get('serial_number'),
            'model': item.get('model'),
            'rack_id': item.get('rack_id'),
            'rack_name': item.get('rack_name'),
            'u_start': item.get('u_start'),
            'u_height': item.get('u_height'),
            'notes': item.get('notes'),
            'conflicts': [
                _translate_conflict(entry)
                for entry in (item.get('conflicts') or [])
                if isinstance(entry, dict)
            ],
        })
    return {
        'summary': {
            'total': int(summary.get('total') or 0),
            'create': int(summary.get('create') or 0),
            'update': int(summary.get('update') or 0),
            'existing': int(summary.get('existing') or 0),
            'conflict': int(summary.get('conflict') or 0),
        },
        'items': items,
        'conflicts': [
            _translate_conflict(entry)
            for entry in (payload.get('conflicts') or [])
            if isinstance(entry, dict)
        ],
        'can_commit': bool(payload.get('can_commit')),
    }


def list_members(asset_id: str | None, *, include_history: bool = False) -> dict[str, Any]:
    """返回设备的堆叠成员；设备未关联物理资产时返回空列表而不是报错。"""
    normalized_id = _clean(asset_id, 64)
    if not normalized_id:
        return {'asset_id': '', 'linked': False, 'items': []}
    items = _service().list_stack_members(normalized_id, include_history=include_history)
    return {
        'asset_id': normalized_id,
        'linked': True,
        'items': [row for row in (items or []) if isinstance(row, dict)],
    }


def preview(rows: Any) -> dict[str, Any]:
    payload = _service().preview_stack_member_import(
        _normalize_rows(rows),
        tenant_id='tenant-default',
    )
    return payload if not isinstance(payload, dict) else _sanitize_preview(payload)


def commit(rows: Any, actor: str, user: dict[str, Any] | None = None) -> dict[str, Any]:
    normalized = _normalize_rows(rows)
    try:
        payload = _service().commit_stack_member_import(
            normalized,
            tenant_id='tenant-default',
            audit_context={
                'actor_username': actor,
                'actor_role': (user or {}).get('role') or '',
            },
        )
    except ValueError as exc:
        raise FileExistsError('堆叠成员导入存在冲突，请先预览并修正冲突行后再提交。') from exc
    if not isinstance(payload, dict):
        payload = {}
    return {
        'ok': bool(payload.get('ok')),
        'created': int(payload.get('created') or 0),
        'updated': int(payload.get('updated') or 0),
        'unchanged': int(payload.get('unchanged') or 0),
        'created_ids': list(payload.get('created_ids') or []),
        'updated_ids': list(payload.get('updated_ids') or []),
    }


def reconcile(asset_id: str | None) -> dict[str, Any]:
    normalized_id = _clean(asset_id, 64)
    if not normalized_id:
        raise ValueError('设备未关联物理资产，无法进行堆叠 SNMP 对账。')
    payload = _service().reconcile_stack_members_with_snmp(normalized_id) or {}
    matched = list(payload.get('matched_members') or [])
    missing = list(payload.get('missing_members') or [])
    mismatched = list(payload.get('mismatched_members') or [])
    unregistered = list(payload.get('unregistered_chassis') or [])
    return {
        'asset_id': payload.get('asset_id') or normalized_id,
        'reconciled_at': payload.get('reconciled_at'),
        'matched_count': len(matched),
        'missing_count': len(missing),
        'mismatch_count': len(mismatched),
        'unregistered_count': len(unregistered),
        'matched_members': matched,
        'missing_members': missing,
        'mismatched_members': mismatched,
        'unregistered_chassis': unregistered,
    }


def replace(
    member_id: str,
    data: dict[str, Any] | None,
    actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    normalized_id = _clean(member_id, 64)
    if not normalized_id:
        raise ValueError('堆叠成员 ID 不能为空。')
    data = data if isinstance(data, dict) else {}
    new_serial_number = _require_text(data.get('new_serial_number'), '新序列号')
    try:
        payload = _service().replace_stack_member(
            normalized_id,
            new_serial_number=new_serial_number,
            new_physical_asset_tag=_clean(data.get('new_physical_asset_tag')),
            new_model=_clean(data.get('new_model')),
            notes=_clean(data.get('notes'), MAX_NOTES),
            audit_context={
                'actor_username': actor,
                'actor_role': (user or {}).get('role') or '',
            },
        )
    except ValueError as exc:
        raise FileExistsError(
            '成员更换失败：请确认新序列号与旧序列号不同，且未被其他活动成员占用。'
        ) from exc
    payload = payload if isinstance(payload, dict) else {}
    return {
        'retired_member': payload.get('retired_member') or {},
        'new_member': payload.get('new_member') or {},
    }