"""SLA 违约报表导出：CSV / HTML / JSON。

导出与服务层使用同一份筛选结果；CSV 带 UTF-8 BOM，HTML 为单文件内联样式，
JSON 保留完整结构。明细按页读取，单次最多导出 50000 条，超出时在文件内标注截断。
"""
from __future__ import annotations

import csv
import html
import io
import json
from datetime import datetime, timezone

FORMAT_META = {
    'csv': ('text/csv; charset=utf-8', 'csv'),
    'html': ('text/html; charset=utf-8', 'html'),
    'json': ('application/json; charset=utf-8', 'json'),
}
MAX_EXPORT_ROWS = 50000
EXPORT_PAGE_SIZE = 1000
SOURCE_LABELS = {'incident': '故障工单', 'service_request': '服务申请'}
KIND_LABELS = {'response': '响应', 'restore': '恢复', 'fulfillment': '履约'}
STATUS_LABELS = {
    'running': '计时中',
    'paused': '已暂停',
    'met': '已达标',
    'breached': '已违约',
    'stopped': '已停止',
}


def normalize_format(value):
    fmt = str(value or 'csv').strip().lower()
    if fmt not in FORMAT_META:
        raise ValueError('导出格式仅支持 csv、html 或 json')
    return fmt


def filename(fmt):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    return f'sla-breaches-{stamp}.{FORMAT_META[fmt][1]}'


def _safe_cell(value):
    text = str(value if value is not None else '')
    if text[:1] in {'=', '+', '-', '@'}:
        return f"'{text}"
    return text


def _detail_headers():
    return [
        '工单号', '标题', '来源', '责任组', '时钟类型', '状态',
        '开始时间', '截止时间', '完成时间', '预警时间', '策略', '优先级',
    ]


def _detail_row(item):
    return [
        item.get('source_number') or '',
        item.get('source_title') or '',
        SOURCE_LABELS.get(str(item.get('source_type') or ''), item.get('source_type') or ''),
        item.get('assignment_group_name') or '未分组',
        KIND_LABELS.get(str(item.get('kind') or ''), item.get('kind') or ''),
        STATUS_LABELS.get(str(item.get('status') or ''), item.get('status') or ''),
        item.get('started_at') or '',
        item.get('deadline_at') or '',
        item.get('completed_at') or '',
        item.get('warning_sent_at') or '',
        item.get('policy_id') or '',
        item.get('priority') or '',
    ]


def _group_headers():
    return ['责任组', '总数', '已违约', '计时中', '已达标', '已暂停', '已停止']


def _group_row(item):
    return [
        item.get('assignment_group_name') or '未分组',
        item.get('total', 0),
        item.get('breached', 0),
        item.get('running', 0),
        item.get('met', 0),
        item.get('paused', 0),
        item.get('stopped', 0),
    ]


def _csv_bytes(report):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\r\n')
    writer.writerow(['SLA 违约报表'])
    writer.writerow(['导出时间', report.get('exported_at') or ''])
    writer.writerow(['明细数量', report.get('total', 0)])
    if report.get('truncated'):
        writer.writerow(['提示', f'超过 {MAX_EXPORT_ROWS} 条，仅导出前 {MAX_EXPORT_ROWS} 条'])
    writer.writerow([])
    writer.writerow(['责任组统计'])
    writer.writerow(_group_headers())
    for item in report.get('groups') or []:
        writer.writerow([_safe_cell(value) for value in _group_row(item)])
    writer.writerow([])
    writer.writerow(['违约明细'])
    writer.writerow(_detail_headers())
    for item in report.get('items') or []:
        writer.writerow([_safe_cell(value) for value in _detail_row(item)])
    return ('\ufeff' + buffer.getvalue()).encode('utf-8')


def _html_table(headers, rows):
    head = ''.join(f'<th>{html.escape(str(value))}</th>' for value in headers)
    body = ''.join(
        '<tr>' + ''.join(f'<td>{html.escape(str(value))}</td>' for value in row) + '</tr>'
        for row in rows
    )
    return f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def _html_bytes(report):
    title = 'SLA 违约报表'
    note = ''
    if report.get('truncated'):
        note = (
            f'<p class="note">超过 {MAX_EXPORT_ROWS} 条，仅导出前 {MAX_EXPORT_ROWS} 条。</p>'
        )
    groups = _html_table(
        _group_headers(),
        [_group_row(item) for item in report.get('groups') or []],
    )
    details = _html_table(
        _detail_headers(),
        [_detail_row(item) for item in report.get('items') or []],
    )
    document = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
body {{ font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; margin: 24px; color: #1f2329; }}
h1 {{ font-size: 20px; margin: 0 0 8px; }}
h2 {{ font-size: 15px; margin: 24px 0 8px; }}
p {{ margin: 4px 0; color: #646a73; }}
.note {{ color: #b54708; }}
table {{ border-collapse: collapse; width: 100%; font-size: 12px; }}
th, td {{ border: 1px solid #dee0e3; padding: 6px 8px; text-align: left; }}
th {{ background: #f5f6f7; }}
</style>
</head>
<body>
<h1>{title}</h1>
<p>导出时间：{html.escape(str(report.get("exported_at") or ""))}</p>
<p>明细数量：{int(report.get("total") or 0)}</p>
{note}
<h2>责任组统计</h2>
{groups}
<h2>违约明细</h2>
{details}
</body>
</html>
'''
    return document.encode('utf-8')


def _json_bytes(report):
    return json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True).encode('utf-8')


def render(report, fmt):
    fmt = normalize_format(fmt)
    if fmt == 'csv':
        return _csv_bytes(report)
    if fmt == 'html':
        return _html_bytes(report)
    return _json_bytes(report)
