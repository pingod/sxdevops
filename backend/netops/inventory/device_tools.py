"""设备批量导入与连通性探测的纯逻辑部分。

视图层只负责权限、读文件和写库；本模块保持无 Django 依赖，便于单元测试。
"""
from __future__ import annotations

import csv
import io
import ipaddress
import re
import socket
import time
from datetime import datetime, timezone

CSV_COLUMNS = (
    'hostname', 'ip_address', 'platform', 'vendor', 'model', 'sn', 'role',
    'site', 'credential_id', 'admin_credential_id', 'snmp_credential_id',
    'management_port', 'snmp_port', 'status', 'lifecycle_status',
)
REQUIRED_COLUMNS = ('hostname', 'ip_address')
MAX_IMPORT_ROWS = 2000
MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_FIELD_LENGTHS = {
    'hostname': 255,
    'ip_address': 64,
    'platform': 64,
    'vendor': 64,
    'model': 128,
    'sn': 128,
    'role': 64,
    'site': 128,
    'credential_id': 64,
    'admin_credential_id': 64,
    'snmp_credential_id': 64,
    'status': 32,
    'lifecycle_status': 32,
}
DEFAULT_PORTS = {'management_port': 22, 'snmp_port': 161}
ON_DUPLICATE_CHOICES = ('skip', 'update')
CSV_ENCODING = 'utf-8-sig'


def template_csv() -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    writer.writerow([
        'sw-core-01', '192.0.2.10', 'cisco_ios', 'cisco', 'C9300', 'SN0001',
        'core', '总部机房', 'cred-ssh-core', '', 'cred-snmp-core', '22', '161',
        'online', 'production',
    ])
    return buffer.getvalue()


def template_xlsx() -> bytes:
    """生成带样例行与表头样式的 Excel 导入模板。"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = '设备导入'
    sheet.append(list(CSV_COLUMNS))
    sheet.append([
        'sw-core-01', '192.0.2.10', 'cisco_ios', 'cisco', 'C9300', 'SN0001',
        'core', '总部机房', 'cred-ssh-core', '', 'cred-snmp-core', '22', '161',
        'online', 'production',
    ])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill('solid', fgColor='DDEBF7')
    for index, column in enumerate(CSV_COLUMNS, start=1):
        width = 24 if column in {'hostname', 'ip_address'} else 18
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = 'A2'
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _check_size(content, max_bytes=MAX_IMPORT_BYTES):
    if len(content) > max_bytes:
        size_mb = max(1, round(max_bytes / (1024 * 1024)))
        raise ValueError(f'导入文件超过 {size_mb} MB 限制。')


def decode_import_text(content, max_bytes=MAX_IMPORT_BYTES) -> str:
    if isinstance(content, str):
        return content.lstrip('\ufeff')
    if not isinstance(content, (bytes, bytearray)):
        raise ValueError('导入内容格式不合法。')
    _check_size(content, max_bytes)
    try:
        return bytes(content).decode(CSV_ENCODING)
    except UnicodeDecodeError as exc:
        raise ValueError('文件编码不是 UTF-8，请使用模板另存为 UTF-8 CSV 或改用 .xlsx 模板。') from exc


def _clean_row(row):
    return {
        str(key or '').strip().lower(): str(value or '').strip()
        for key, value in row.items()
        if key is not None
    }


def _cell_text(value):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _require_columns(fieldnames):
    missing = [name for name in REQUIRED_COLUMNS if name not in fieldnames]
    if missing:
        raise ValueError(f'导入文件缺少必需列: {", ".join(missing)}。')


def _row_error(row_number, record, field, message):
    return {
        'row': row_number,
        'field': field,
        'message': message,
        'hostname': record.get('hostname', ''),
        'ip_address': record.get('ip_address', ''),
    }


def _csv_row_iter(text):
    reader = csv.DictReader(io.StringIO(text))
    fieldnames = [str(name or '').strip().lower() for name in (reader.fieldnames or [])]
    _require_columns(fieldnames)
    for index, raw_row in enumerate(reader, start=2):
        yield index, _clean_row(raw_row)


def _xlsx_row_iter(content, max_bytes=MAX_IMPORT_BYTES):
    from openpyxl import load_workbook

    if isinstance(content, str):
        raise ValueError('Excel 导入必须上传二进制 .xlsx 文件。')
    _check_size(content, max_bytes)
    try:
        workbook = load_workbook(
            io.BytesIO(bytes(content)), read_only=True, data_only=True,
        )
    except Exception as exc:  # noqa: BLE001 - 文件损坏或非 xlsx
        raise ValueError('Excel 文件无法解析，请使用导出的 .xlsx 模板。') from exc
    try:
        sheet = workbook.active
        rows = sheet.iter_rows(values_only=True)
        header = next(rows, None)
        if header is None:
            raise ValueError('导入文件为空。')
        fieldnames = [_cell_text(value).lower() for value in header]
        _require_columns(fieldnames)
        for index, values in enumerate(rows, start=2):
            row = {}
            for name, value in zip(fieldnames, values):
                if name:
                    row[name] = _cell_text(value)
            yield index, row
    finally:
        workbook.close()


def _parse_rows(rows, max_rows=MAX_IMPORT_ROWS):
    records: list[dict] = []
    errors: list[dict] = []
    seen_hostnames: dict[str, int] = {}
    seen_ips: dict[str, int] = {}
    for index, row in rows:
        if not any(row.values()):
            continue
        if len(records) + len(errors) >= max_rows:
            errors.append(_row_error(index, row, '', f'单次最多导入 {max_rows} 行。'))
            break

        record = {key: row.get(key, '') for key in CSV_COLUMNS if key in row}
        hostname = record.get('hostname', '')
        ip_address = record.get('ip_address', '')
        row_errors = []

        if not hostname:
            row_errors.append(_row_error(index, record, 'hostname', '主机名不能为空。'))
        elif len(hostname) > MAX_FIELD_LENGTHS['hostname']:
            row_errors.append(_row_error(index, record, 'hostname', '主机名超过 255 字符。'))
        if not ip_address:
            row_errors.append(_row_error(index, record, 'ip_address', '管理 IP 不能为空。'))
        else:
            try:
                ipaddress.ip_address(ip_address)
            except ValueError:
                row_errors.append(_row_error(index, record, 'ip_address', f'管理 IP 格式不合法: {ip_address}。'))

        for field, limit in MAX_FIELD_LENGTHS.items():
            if field in {'hostname', 'ip_address'}:
                continue
            if len(record.get(field, '')) > limit:
                row_errors.append(_row_error(index, record, field, f'{field} 超过 {limit} 字符。'))

        for field, default in DEFAULT_PORTS.items():
            value = record.get(field, '')
            if value == '':
                record[field] = default
                continue
            try:
                port = int(value)
            except (TypeError, ValueError):
                row_errors.append(_row_error(index, record, field, f'{field} 必须是整数端口。'))
                continue
            if not 1 <= port <= 65535:
                row_errors.append(_row_error(index, record, field, f'{field} 超出 1–65535。'))
            else:
                record[field] = port

        if hostname:
            key = hostname.lower()
            if key in seen_hostnames:
                row_errors.append(_row_error(
                    index, record, 'hostname',
                    f'文件内主机名重复（首次出现于第 {seen_hostnames[key]} 行）。',
                ))
            else:
                seen_hostnames[key] = index
        if ip_address:
            if ip_address in seen_ips:
                row_errors.append(_row_error(
                    index, record, 'ip_address',
                    f'文件内管理 IP 重复（首次出现于第 {seen_ips[ip_address]} 行）。',
                ))
            else:
                seen_ips[ip_address] = index

        record['row'] = index
        record['status'] = record.get('status') or 'pending'
        record['lifecycle_status'] = record.get('lifecycle_status') or 'staging'
        if row_errors:
            errors.extend(row_errors)
        else:
            records.append(record)
    return records, errors


def parse_device_import(content, *, max_rows=MAX_IMPORT_ROWS,
                        max_bytes=MAX_IMPORT_BYTES) -> tuple[list[dict], list[dict]]:
    """解析 CSV，返回 (合法记录, 错误列表)；不访问数据库。"""
    text = decode_import_text(content, max_bytes)
    if not text.strip():
        raise ValueError('导入文件为空。')
    return _parse_rows(_csv_row_iter(text), max_rows)


def parse_device_import_file(content, filename='', *, max_rows=MAX_IMPORT_ROWS,
                             max_bytes=MAX_IMPORT_BYTES) -> tuple[list[dict], list[dict]]:
    """按文件扩展名或 xlsx 文件头解析 CSV / Excel，返回 (合法记录, 错误列表)。"""
    name = str(filename or '').strip().lower()
    is_xlsx = name.endswith(('.xlsx', '.xlsm'))
    if not name and isinstance(content, (bytes, bytearray)):
        is_xlsx = bytes(content[:4]) == b'PK\x03\x04'
    if is_xlsx:
        return _parse_rows(_xlsx_row_iter(content, max_bytes), max_rows)
    return parse_device_import(content, max_rows=max_rows, max_bytes=max_bytes)


def plan_import(records, existing_by_hostname, existing_by_ip, *, on_duplicate='skip'):
    """为合法记录决定 create/update/skip，并返回设备冲突错误。"""
    if on_duplicate not in ON_DUPLICATE_CHOICES:
        raise ValueError(f'on_duplicate 只接受 {"/".join(ON_DUPLICATE_CHOICES)}。')
    actions: list[dict] = []
    errors: list[dict] = []
    for record in records:
        hostname_key = str(record.get('hostname') or '').lower()
        ip_address = str(record.get('ip_address') or '')
        host_match = existing_by_hostname.get(hostname_key)
        ip_match = existing_by_ip.get(ip_address)
        if host_match and ip_match and host_match != ip_match:
            errors.append(_row_error(
                record.get('row', 0), record, 'hostname',
                '主机名与另一个设备的管理 IP 分别命中不同记录，请先核对台账。',
            ))
            continue
        matched_id = host_match or ip_match
        if matched_id:
            action = 'update' if on_duplicate == 'update' else 'skip'
        else:
            action = 'create'
        actions.append({
            'row': record.get('row', 0),
            'action': action,
            'device_id': matched_id or '',
            'hostname': record.get('hostname', ''),
            'ip_address': ip_address,
            'record': record,
        })
    return actions, errors


def _iso_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _stage(key, label, ok, detail, latency_ms=None):
    value = {'key': key, 'label': label, 'ok': bool(ok), 'detail': detail}
    if latency_ms is not None:
        value['latency_ms'] = latency_ms
    return value


def tcp_probe(ip_address, port, timeout=2.5):
    start = time.monotonic()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            code = sock.connect_ex((ip_address, int(port)))
        latency = round((time.monotonic() - start) * 1000, 1)
        if code == 0:
            return _stage('tcp', f'TCP/{port}', True, '端口可建立连接。', latency)
        return _stage('tcp', f'TCP/{port}', False, f'端口不可达（errno={code}）。', latency)
    except socket.timeout:
        return _stage('tcp', f'TCP/{port}', False, 'TCP 连接超时。')
    except OSError as exc:
        return _stage('tcp', f'TCP/{port}', False, str(exc))


def icmp_probe(ip_address, timeout=1.5):
    try:
        from ping3 import ping
    except ImportError:  # 可选依赖缺失时只做 TCP 探测
        return None
    try:
        result = ping(ip_address, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - ICMP 失败不应中断探测
        return _stage('icmp', 'ICMP', False, str(exc))
    if result in (None, False):
        return _stage('icmp', 'ICMP', False, '无 ICMP 响应，可能被过滤。')
    return _stage('icmp', 'ICMP', True, 'ICMP 可达。', round(float(result) * 1000, 1))


def summary_from_stages(stages, *, mode, success):
    failed = [stage for stage in stages if not stage.get('ok')]
    if success:
        message = f'连通性测试通过（{mode}）。'
    elif failed:
        message = '连通性测试未通过：' + '；'.join(
            f'{stage["label"]} {stage["detail"]}' for stage in failed[:3]
        )
    else:
        message = '连通性测试未通过。'
    return message


def build_probe_result(device, mode, stages):
    required = [stage for stage in stages if stage and stage.get('key') in {'icmp', 'tcp'}]
    success = bool(required) and all(stage.get('ok') for stage in required)
    if mode == 'deep':
        ssh = next((stage for stage in stages if stage and stage.get('key') == 'ssh'), None)
        success = success and bool(ssh and ssh.get('ok'))
    if mode == 'snmp':
        snmp = next((stage for stage in stages if stage and stage.get('key') == 'snmp'), None)
        success = bool(snmp and snmp.get('ok'))
    return {
        'device_id': device.get('id', ''),
        'hostname': device.get('hostname', ''),
        'ip_address': device.get('ip_address', ''),
        'mode': mode,
        'success': success,
        'message': summary_from_stages([stage for stage in stages if stage], mode=mode, success=success),
        'stages': [stage for stage in stages if stage],
        'checked_at': _iso_now(),
    }
