"""站点 CSV 导出、导入模板与批量导入的行级校验。

视图层负责权限、读取上传文件和调用引擎；本模块不依赖 Django，也不直接
建立数据库连接，便于单元测试。导入遵循 NEXORA 的预检语义：文件内的重复
站点名称、库内已存在的站点名称都会在写入前被拒绝。
"""
from __future__ import annotations

import csv
import io
import re

DEFAULT_TENANT = 'tenant-default'
CSV_ENCODING = 'utf-8-sig'
MAX_IMPORT_ROWS = 2000
MAX_IMPORT_BYTES = 5 * 1024 * 1024
STATUS_VALUES = ('active', 'planned', 'staging', 'decommissioned', 'offline')

FIELD_ORDER = (
    'site_name', 'country', 'state_province', 'city', 'district',
    'contact_name', 'contact_phone', 'contact_email', 'timezone', 'address',
    'status', 'tenant_id',
)
TEXT_LIMITS = {
    'site_name': 100,
    'country': 64,
    'state_province': 100,
    'city': 100,
    'district': 100,
    'contact_name': 100,
    'contact_phone': 64,
    'contact_email': 254,
    'timezone': 64,
    'address': 500,
    'status': 32,
    'tenant_id': 64,
}
EMAIL_PATTERN = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')

EXPORT_COLUMNS = (
    ('站点编码', 'site_code'),
    ('站点名称', 'site_name'),
    ('国家', 'country'),
    ('省份 / 州', 'state_province'),
    ('城市', 'city'),
    ('区县', 'district'),
    ('联系人', 'contact_name'),
    ('联系电话', 'contact_phone'),
    ('联系邮箱', 'contact_email'),
    ('时区', 'timezone'),
    ('详细地址', 'address'),
    ('状态', 'status'),
    ('租户', 'tenant_id'),
    ('创建时间', 'created_at'),
    ('更新时间', 'updated_at'),
)

TEMPLATE_ROW = (
    '', '示例站点', '中国', '广东省', '深圳市', '南山区', '张三',
    '示例-00000000', 'netops@example.com', 'Asia/Shanghai', '示例路 1 号',
    'active', DEFAULT_TENANT, '', '',
)

HEADER_ALIASES = {
    '站点名称': 'site_name',
    'site_name': 'site_name',
    '国家': 'country',
    'country': 'country',
    '省份 / 州': 'state_province',
    '省份': 'state_province',
    'state_province': 'state_province',
    '城市': 'city',
    'city': 'city',
    '区县': 'district',
    'district': 'district',
    '联系人': 'contact_name',
    'contact_name': 'contact_name',
    '联系电话': 'contact_phone',
    'contact_phone': 'contact_phone',
    '联系邮箱': 'contact_email',
    'contact_email': 'contact_email',
    '时区': 'timezone',
    'timezone': 'timezone',
    '详细地址': 'address',
    'address': 'address',
    '状态': 'status',
    'status': 'status',
    '租户': 'tenant_id',
    'tenant_id': 'tenant_id',
}


def _header_key(value):
    return re.sub(r'\s+', '', str(value or '')).lstrip('﻿').lower()


def _cell(value):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def decode_import_text(content, max_bytes=MAX_IMPORT_BYTES):
    """解码 UTF-8（含 BOM）导入内容，并限制文件大小。"""
    if isinstance(content, str):
        return content.lstrip('﻿')
    if not isinstance(content, (bytes, bytearray)):
        raise ValueError('导入内容格式不合法。')
    if len(content) > max_bytes:
        size_mb = max(1, round(max_bytes / (1024 * 1024)))
        raise ValueError(f'导入文件超过 {size_mb} MB 限制。')
    try:
        return bytes(content).decode(CSV_ENCODING)
    except UnicodeDecodeError as exc:
        raise ValueError('文件编码不是 UTF-8，请使用模板另存为 UTF-8 CSV。') from exc


def _row_error(row_number, site_name, field, message):
    return {
        'row': row_number,
        'site_name': site_name or '',
        'field': field,
        'message': message,
    }


def parse_import(content, *, max_rows=MAX_IMPORT_ROWS,
                 max_bytes=MAX_IMPORT_BYTES):
    """解析 CSV，返回 (合法记录, 错误列表)；不访问数据库。"""
    text = decode_import_text(content, max_bytes)
    if not text.strip():
        raise ValueError('导入文件为空。')
    reader = csv.DictReader(io.StringIO(text))
    raw_headers = reader.fieldnames or []
    mapping = {}
    for raw in raw_headers:
        field = HEADER_ALIASES.get(_header_key(raw))
        if field:
            mapping[raw] = field
    if 'site_name' not in mapping.values():
        raise ValueError('导入文件缺少必需列: 站点名称。')

    records = []
    errors = []
    seen = {}
    for index, raw_row in enumerate(reader, start=2):
        values = {field: _cell(raw_row.get(raw)) for raw, field in mapping.items()}
        if not any(values.values()):
            continue
        if index - 1 > max_rows:
            raise ValueError(f'单次最多导入 {max_rows} 行。')

        site_name = values.get('site_name', '')
        row_errors = []
        record = {'row': index}
        if not site_name:
            row_errors.append(_row_error(index, '', 'site_name', '站点名称不能为空。'))
        elif len(site_name) > TEXT_LIMITS['site_name']:
            row_errors.append(_row_error(
                index, site_name, 'site_name',
                f'站点名称超过 {TEXT_LIMITS["site_name"]} 字符。',
            ))
        else:
            record['site_name'] = site_name

        for field in FIELD_ORDER:
            if field == 'site_name':
                continue
            value = values.get(field, '')
            if not value:
                continue
            limit = TEXT_LIMITS[field]
            if len(value) > limit:
                row_errors.append(_row_error(
                    index, site_name, field, f'{field} 超过 {limit} 字符。',
                ))
                continue
            record[field] = value

        status = record.get('status', '')
        if status and status not in STATUS_VALUES:
            row_errors.append(_row_error(
                index, site_name, 'status',
                f'状态必须是 {"/".join(STATUS_VALUES)} 之一。',
            ))
            record.pop('status', None)

        email = record.get('contact_email', '')
        if email and not EMAIL_PATTERN.match(email):
            row_errors.append(_row_error(
                index, site_name, 'contact_email', '联系邮箱格式不合法。',
            ))

        if site_name:
            tenant = (record.get('tenant_id') or DEFAULT_TENANT).lower()
            key = (tenant, site_name.casefold())
            if key in seen:
                row_errors.append(_row_error(
                    index, site_name, 'site_name',
                    f'站点名称在文件内重复（首次出现于第 {seen[key]} 行）。',
                ))
            else:
                seen[key] = index

        if row_errors:
            errors.extend(row_errors)
        else:
            records.append(record)
    return records, errors


def _row_value(row, key, index):
    try:
        return row[key]
    except (TypeError, IndexError, KeyError):
        return row[index]


def load_existing_names(conn):
    """读取现有站点名称，按租户分组为小写集合。"""
    existing: dict[str, set[str]] = {}
    rows = conn.execute('SELECT tenant_id, site_name FROM sites').fetchall()
    for row in rows:
        tenant = str(_row_value(row, 'tenant_id', 0) or DEFAULT_TENANT).strip().lower()
        name = str(_row_value(row, 'site_name', 1) or '').strip().casefold()
        if name:
            existing.setdefault(tenant, set()).add(name)
    return existing


def merge_conflicts(records, errors, existing):
    """把库内重名记录移出待写入列表，并追加行级错误。"""
    merged_errors = list(errors)
    kept = []
    for record in records:
        tenant = str(record.get('tenant_id') or DEFAULT_TENANT).strip().lower()
        name = str(record.get('site_name') or '').strip().casefold()
        if name and name in existing.get(tenant, ()):
            merged_errors.append(_row_error(
                record.get('row', 0), record.get('site_name', ''), 'site_name',
                f'站点名称已存在：{record.get("site_name")}',
            ))
            continue
        kept.append(record)
    return kept, merged_errors


def export_csv(rows):
    """把站点列表渲染为与模板同列的 CSV 文本（不含 BOM）。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow([label for label, _field in EXPORT_COLUMNS])
    for row in rows or []:
        writer.writerow([_cell(row.get(field)) for _label, field in EXPORT_COLUMNS])
    return buffer.getvalue()


def template_csv():
    """生成可直接回填的站点导入模板（不含 BOM）。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow([label for label, _field in EXPORT_COLUMNS])
    writer.writerow(TEMPLATE_ROW)
    return buffer.getvalue()