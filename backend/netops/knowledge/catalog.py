"""产品目录浏览、别名解析与租户自定义型号维护。

目录数据来自引擎自带的官方产品目录与租户自定义模型；官方目录只读，
自定义型号支持新增、修改与归档（软删除）。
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


CREATE_FIELDS = (
    ('vendor_code', 64),
    ('vendor_name', 256),
    ('family_code', 64),
    ('family_name', 256),
    ('series_code', 64),
    ('series_name', 256),
    ('model_code', 128),
    ('display_name', 256),
)
CREATE_OPTIONAL_TEXT = (('status', 32), ('description', 4000))
JSON_FIELDS = ('software_scope', 'platform_binding_advisory')


def _custom_payload(data, fields, optional_text=(), json_fields=()):
    data = data if isinstance(data, dict) else {}
    payload = {}
    for field, limit in fields:
        payload[field] = _text(data.get(field), field, limit)
    for field, limit in optional_text:
        if field in data and data.get(field) is not None:
            payload[field] = _text(data.get(field), field, limit)
    for field in json_fields:
        if field in data and data.get(field) is not None:
            value = data.get(field)
            if not isinstance(value, dict):
                raise ValueError(f'{field} 必须是对象')
            payload[field] = value
    if 'source_refs' in data and data.get('source_refs') is not None:
        value = data.get('source_refs')
        if not isinstance(value, list) or len(value) > 32:
            raise ValueError('source_refs 必须是最多 32 项的数组')
        payload['source_refs'] = [str(item)[:512] for item in value]
    return payload


def create_custom_model(data, user):
    payload = _custom_payload(data, CREATE_FIELDS, CREATE_OPTIONAL_TEXT, JSON_FIELDS)
    for field, _limit in CREATE_FIELDS:
        if not payload.get(field):
            raise ValueError(f'{field} 必填')
    return _engine().create_custom_product_model(user, payload)


def update_custom_model(model_id, data, user):
    data = data if isinstance(data, dict) else {}
    payload = _custom_payload(
        data,
        (),
        (('display_name', 256), ('description', 4000), ('status', 32), ('change_reason', 500), ('expected_updated_at', 80)),
        JSON_FIELDS,
    )
    if not payload:
        raise ValueError('没有可更新的字段')
    return _engine().update_custom_product_model(user, model_id, payload)


def delete_custom_model(model_id, params, user):
    params = params if isinstance(params, dict) else {}
    reason = _text(params.get('reason'), 'reason', 500)
    return _engine().delete_custom_product_model(
        user, model_id, reason=reason or 'Catalog model archived'
    )