"""巡检报告导出：复用 vendored ``report_generator`` 生成 Excel/HTML/JSON/PDF。

报表模板随引擎 vendoring 放在 ``netops/engine/templates``。PDF 依赖中文字体，
按 ``NETOPS_REPORT_FONT``、常见系统字体路径依次查找；找不到字体时明确拒绝
PDF 导出，避免生成中文全是方块的报告。
"""
from __future__ import annotations

import logging
import os
import tempfile
from datetime import datetime

logger = logging.getLogger('netops.automation')

REPORT_FORMATS = {
    'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'html': 'text/html; charset=utf-8',
    'json': 'application/json; charset=utf-8',
    'pdf': 'application/pdf',
}

FONT_CANDIDATES = (
    os.environ.get('NETOPS_REPORT_FONT', '').strip(),
    '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
    '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
    '/usr/share/fonts/wenquanyi/wqy-microhei/wqy-microhei.ttc',
    '/usr/share/fonts/wenquanyi/wqy-zenhei/wqy-zenhei.ttc',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/local/share/fonts/cjk/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/truetype/arphic/uming.ttc',
    '/System/Library/Fonts/PingFang.ttc',
    'C:/Windows/Fonts/simhei.ttf',
    'C:/Windows/Fonts/msyh.ttc',
)
FONT_ALIASES = ('simhei', 'SimHei', 'STHeiti', 'SimSun')


def resolve_cjk_font():
    """返回第一个可用的中文字体路径；没有时返回空串。"""
    for path in FONT_CANDIDATES:
        if path and os.path.exists(path):
            return path
    return ''


def _register_cjk_font(report_generator):
    """把中文字体注册给 reportlab 与 xhtml2pdf；返回实际使用的字体路径。"""
    font_path = resolve_cjk_font()
    if not font_path:
        return ''
    report_generator._FONT_PATH = font_path
    try:
        import xhtml2pdf.default
        from reportlab.pdfbase import ttfonts
        from reportlab.pdfbase.pdfmetrics import registerFont

        for alias in FONT_ALIASES:
            registerFont(ttfonts.TTFont(alias, font_path))
            xhtml2pdf.default.DEFAULT_FONT[alias] = alias
    except Exception:  # noqa: BLE001 - 注册失败时仍尝试用 data URI 字体
        logger.warning('巡检报告中文字体注册失败: %s', font_path, exc_info=True)
    return font_path


def render_report(
    detail, results, fmt, output_path, *, customer_name='', engineer_name=''
):
    """按格式生成报告到 ``output_path``；纯生成逻辑，便于单测。"""
    fmt = str(fmt or '').strip().lower()
    if fmt not in REPORT_FORMATS:
        raise ValueError('不支持的导出格式')

    from netops.engine.core import report_generator

    if fmt == 'pdf' and not _register_cjk_font(report_generator):
        raise ValueError(
            'PDF 导出需要中文字体，请安装 fonts-wqy-microhei '
            '或通过 NETOPS_REPORT_FONT 指定字体文件'
        )
    if fmt == 'xlsx':
        report_generator.generate_inspection_excel(detail, results, output_path)
    elif fmt == 'html':
        report_generator.generate_inspection_html(
            detail, results, output_path, customer_name, engineer_name
        )
    elif fmt == 'json':
        report_generator.generate_inspection_json(detail, results, output_path)
    else:
        report_generator.generate_inspection_pdf(
            detail, results, output_path, customer_name, engineer_name
        )
    return output_path


def export_inspection_report(
    run_id, fmt='xlsx', *, customer_name='', engineer_name=''
):
    """读取巡检记录并生成报告，返回内容、文件名与 MIME 类型。"""
    from . import services

    fmt = str(fmt or 'xlsx').strip().lower()
    if fmt not in REPORT_FORMATS:
        raise ValueError('不支持的导出格式')

    detail = services.get_inspection_run(run_id)
    if not detail:
        raise LookupError('巡检记录不存在')
    detail = dict(detail)
    results = detail.pop('results', []) or []
    detail['report_type'] = 'inspection'
    detail['name'] = detail.get('name') or '例行网络巡检'

    suffix = f'.{fmt}'
    file_descriptor, path = tempfile.mkstemp(
        suffix=suffix, prefix='netops_inspection_report_'
    )
    os.close(file_descriptor)
    try:
        render_report(
            detail,
            results,
            fmt,
            path,
            customer_name=str(customer_name or '').strip(),
            engineer_name=str(engineer_name or '').strip(),
        )
        with open(path, 'rb') as handle:
            content = handle.read()
    finally:
        if os.path.exists(path):
            os.remove(path)

    filename = f'inspection_{run_id}_{datetime.now():%Y%m%d}{suffix}'
    return {
        'content': content,
        'filename': filename,
        'content_type': REPORT_FORMATS[fmt],
    }