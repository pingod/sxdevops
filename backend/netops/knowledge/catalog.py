"""产品目录浏览与别名解析（只读）。

目录数据来自引擎自带的官方产品目录与租户自定义模型；页面只读展示，
新增/修改自定义模型留给后续版本。
"""
from __future__ import annotations

from .services import _text


def _engine():
    from netops.engine.services import product_catalog_service

    return product_catalog_service


def list_catalog(params, user):
    params = params if isinstance(params, dict) else {}

    def value(field, limit):
        return _text(params.get(field), field, limit)

    return _engine().list_product_catalog(
        user,
        vendor_id=value('vendor_id', 64),
        family_code=value('family_code', 64),
        series_code=value('series_code', 64),
        model=value('model', 128),
        software_version=value('software_version', 128),
        status=value('status', 32) or 'all',
        search=value('search', 256),
    )


def list_aliases(params, user):
    params = params if isinstance(params, dict) else {}
    return _engine().list_product_aliases(
        user,
        alias=_text(params.get('alias'), 'alias', 256),
        alias_kind=_text(params.get('alias_kind'), 'alias_kind', 32),
        conflict_status=_text(params.get('conflict_status'), 'conflict_status', 64)
        or 'all',
    )


def resolve_alias(params, user):
    params = params if isinstance(params, dict) else {}
    query = _text(params.get('query'), 'query', 256, required=True)
    try:
        limit = int(params.get('limit') or 10)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是整数') from None
    if limit < 1 or limit > 50:
        raise ValueError('limit 必须在 1–50 之间')
    return _engine().resolve_product_alias_dry_run(user, query, limit=limit)