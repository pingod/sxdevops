"""Windows WinRM 资产清单。

WinRM 连通性、系统概览与服务的实际操作由 vendored 引擎
``windows_management_service`` 完成；这里只提供前台列表所需的资产查询，
不读取、不返回任何凭据字段。
"""
from __future__ import annotations

from netops.core.db import engine_connection

MAX_SEARCH_LENGTH = 200
DEFAULT_LIMIT = 50
MAX_LIMIT = 200


def _limit(value) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return DEFAULT_LIMIT
    return max(1, min(parsed, MAX_LIMIT))


def list_windows_assets(*, search='', limit=DEFAULT_LIMIT):
    """列出 Windows 资产及其 WinRM 配置状态（不返回凭据与指纹）。"""
    keyword = str(search or '').strip()[:MAX_SEARCH_LENGTH]
    clauses = [
        "(LOWER(COALESCE(pa.platform, '')) LIKE '%windows%'"
        " OR LOWER(COALESCE(pa.asset_type, '')) LIKE '%windows%')"
    ]
    params = []
    if keyword:
        pattern = f'%{keyword}%'
        clauses.append(
            '(pa.hostname LIKE ? OR pa.management_ip LIKE ? OR pa.business_ip LIKE ?)'
        )
        params.extend((pattern, pattern, pattern))
    where = ' AND '.join(clauses)
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT pa.id, pa.hostname, pa.asset_type, pa.platform, '
            'pa.management_ip, pa.business_ip, pa.status, '
            'pa.winrm_enabled, pa.winrm_port, pa.winrm_auth_mode, '
            'pa.winrm_tls_mode, '
            "(COALESCE(pa.winrm_cert_fingerprint, '') <> '') AS winrm_cert_pinned "
            f'FROM physical_assets pa WHERE {where} '
            'ORDER BY pa.hostname, pa.id LIMIT ?',
            tuple([*params, _limit(limit)]),
        ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item['winrm_enabled'] = bool(item.get('winrm_enabled'))
        item['winrm_cert_pinned'] = bool(item.get('winrm_cert_pinned'))
        items.append(item)
    return {'items': items, 'total': len(items)}