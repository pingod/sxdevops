"""运行报表导出：CSV / HTML / JSON。

导出内容与 ``/reports/dashboard/`` 使用同一份服务层结果，避免页面与文件
口径漂移。CSV 带 UTF-8 BOM，便于 Excel 直接打开中文；HTML 为单文件，
不引用外部静态资源；JSON 保留完整结构供二次处理。
"""
from __future__ import annotations

import csv
import html
import io
import json
from datetime import datetime, timezone

from . import services

FORMAT_META = {
    'csv': ('text/csv; charset=utf-8', 'csv', 'text/csv'),
    'html': ('text/html; charset=utf-8', 'html', 'text/html'),
    'json': ('application/json; charset=utf-8', 'json', 'application/json'),
}
MAX_EXPORT_ROWS = 5000


def normalize_format(value):
    fmt = str(value or 'csv').strip().lower()
    if fmt not in FORMAT_META:
        raise ValueError('导出格式仅支持 csv、html 或 json')
    return fmt


def normalize_range(value):
    time_range = str(value or '7d').strip().lower()
    if time_range not in services.RANGE_DAYS:
        raise ValueError('时间范围仅支持 7d 或 30d')
    return time_range


def report_filename(time_range, fmt, *, prefix='netops-report'):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    return f'{prefix}-{time_range}-{stamp}.{FORMAT_META[fmt][1]}'


def _percent(value):
    return f'{float(value or 0):.3f}%'


def _minutes(value):
    return f'{float(value or 0):.1f}'


def _summary_rows(dashboard):
    return [
        ('报表范围', '近 7 天' if dashboard.get('range') == '7d' else '近 30 天'),
        ('SLA 可用率', _percent(dashboard.get('sla_availability'))),
        ('平均 MTTR（分钟）', _minutes(dashboard.get('avg_mttr_minutes'))),
        ('平均 MTTA（分钟）', _minutes(dashboard.get('avg_mtta_minutes'))),
        (
            '近 14 天严重事件',
            str(sum(int(item.get('incidents') or 0) for item in dashboard.get('incident_trend') or [])),
        ),
    ]


def _safe_cell(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@')):
        return f"'{value}"
    return value


def _csv_bytes(dashboard):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\r\n')

    def emit(*cells):
        writer.writerow([_safe_cell(cell) for cell in cells])

    emit('运行报表')
    emit('指标', '数值')
    for label, value in _summary_rows(dashboard):
        emit(label, value)
    emit()
    emit('事件趋势')
    emit('日期', '严重事件数', 'MTTR（分钟）')
    for item in (dashboard.get('incident_trend') or [])[:MAX_EXPORT_ROWS]:
        emit(
            item.get('date') or '',
            int(item.get('incidents') or 0),
            _minutes(item.get('mttr')),
        )
    emit()
    emit('告警热点设备')
    emit('设备', 'IP', '近 7 天告警数', '负责人')
    for item in (dashboard.get('top_alerting') or [])[:MAX_EXPORT_ROWS]:
        emit(
            item.get('name') or '',
            item.get('ip') or '',
            int(item.get('alerts') or 0),
            item.get('owner') or '',
        )
    emit()
    emit('资源消费 Top 5')
    emit('设备', 'IP', '指标', '数值', '单位')
    for item in (dashboard.get('top_consumers') or [])[:MAX_EXPORT_ROWS]:
        emit(
            item.get('name') or '',
            item.get('ip') or '',
            item.get('metric') or '',
            float(item.get('value') or 0),
            item.get('unit') or '',
        )
    # Excel 识别 UTF-8 需要 BOM；单元格公式前缀已在 _safe_cell 中转义。
    return ('\ufeff' + buffer.getvalue()).encode('utf-8')


def _html_table(headers, rows):
    head = ''.join(f'<th>{html.escape(str(item))}</th>' for item in headers)
    body = ''.join(
        '<tr>' + ''.join(f'<td>{html.escape(str(cell))}</td>' for cell in row) + '</tr>'
        for row in rows
    )
    return f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def _html_bytes(dashboard):
    summary = _html_table(
        ['指标', '数值'],
        [(label, value) for label, value in _summary_rows(dashboard)],
    )
    trend = _html_table(
        ['日期', '严重事件数', 'MTTR（分钟）'],
        [
            (item.get('date') or '', int(item.get('incidents') or 0), _minutes(item.get('mttr')))
            for item in (dashboard.get('incident_trend') or [])
        ],
    )
    alerting = _html_table(
        ['设备', 'IP', '近 7 天告警数', '负责人'],
        [
            (item.get('name') or '', item.get('ip') or '', int(item.get('alerts') or 0), item.get('owner') or '')
            for item in (dashboard.get('top_alerting') or [])
        ],
    )
    consumers = _html_table(
        ['设备', 'IP', '指标', '数值', '单位'],
        [
            (
                item.get('name') or '', item.get('ip') or '', item.get('metric') or '',
                float(item.get('value') or 0), item.get('unit') or '',
            )
            for item in (dashboard.get('top_consumers') or [])
        ],
    )
    generated = datetime.now(timezone.utc).astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')
    document = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>网络运维运行报表</title>
<style>
body {{ margin: 0; padding: 28px; font: 14px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; color: #1f2329; background: #f5f6f7; }}
main {{ max-width: 1080px; margin: 0 auto; background: #fff; border-radius: 12px; padding: 28px 32px; box-shadow: 0 4px 18px rgba(31, 35, 41, .08); }}
h1 {{ margin: 0 0 6px; font-size: 22px; }}
p.meta {{ margin: 0 0 22px; color: #646a73; }}
h2 {{ margin: 26px 0 10px; font-size: 16px; }}
table {{ width: 100%; border-collapse: collapse; margin-bottom: 8px; }}
th, td {{ padding: 8px 10px; border-bottom: 1px solid #e5e6eb; text-align: left; }}
th {{ background: #f2f3f5; font-weight: 600; }}
td {{ font-variant-numeric: tabular-nums; }}
</style>
</head>
<body>
<main>
<h1>网络运维运行报表</h1>
<p class="meta">统计范围 {html.escape('近 7 天' if dashboard.get('range') == '7d' else '近 30 天')} · 生成时间 {html.escape(generated)}</p>
<h2>核心指标</h2>
{summary}
<h2>事件趋势（近 14 天）</h2>
{trend}
<h2>告警热点设备（近 7 天）</h2>
{alerting}
<h2>资源消费 Top 5</h2>
{consumers}
</main>
</body>
</html>
"""
    return document.encode('utf-8')


def _json_bytes(dashboard):
    payload = {
        'generated_at': datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        **dashboard,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2).encode('utf-8')


def render_report(dashboard, fmt):
    fmt = normalize_format(fmt)
    if fmt == 'csv':
        return _csv_bytes(dashboard)
    if fmt == 'html':
        return _html_bytes(dashboard)
    return _json_bytes(dashboard)


def build_export(time_range='7d', fmt='csv'):
    """返回 ``(content, content_type, filename, dashboard)``。"""
    time_range = normalize_range(time_range)
    fmt = normalize_format(fmt)
    dashboard = services.get_reports_dashboard(time_range)
    content = render_report(dashboard, fmt)
    content_type, extension, _download_type = FORMAT_META[fmt]
    return {
        'content': content,
        'content_type': content_type,
        'filename': report_filename(time_range, fmt),
        'dashboard': dashboard,
    }


def summary_message(dashboard, *, subscription_name='', object_key=''):
    """生成订阅推送正文；只包含聚合指标，不含设备地址明细。"""
    lines = [
        f'统计范围：{"近 7 天" if dashboard.get("range") == "7d" else "近 30 天"}',
        f'SLA 可用率：{_percent(dashboard.get("sla_availability"))}',
        f'平均 MTTR：{_minutes(dashboard.get("avg_mttr_minutes"))} 分钟',
        f'平均 MTTA：{_minutes(dashboard.get("avg_mtta_minutes"))} 分钟',
        '近 14 天严重事件：'
        f'{sum(int(item.get("incidents") or 0) for item in dashboard.get("incident_trend") or [])} 起',
    ]
    top = (dashboard.get('top_alerting') or [])[:3]
    if top:
        lines.append(
            '告警最多设备：'
            + '、'.join(f'{item.get("name") or "-"}（{int(item.get("alerts") or 0)}）' for item in top)
        )
    if object_key:
        lines.append(f'报表文件：{object_key}')
    if subscription_name:
        lines.insert(0, f'订阅：{subscription_name}')
    return '\n'.join(lines)
