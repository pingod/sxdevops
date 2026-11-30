"""知识来源（V1 source registry）。

只做来源登记与生命周期：创建、更新、校验、启用/停用与停用删除。
抓取、变更检测与官方目录同步仍由引擎现有任务负责，页面不直接访问外网。
"""
from __future__ import annotations

from .services import _text


def _engine():
    from netops.engine.services import knowledge_v1_source_service

    return knowledge_v1_source_service


def list_sources(params, user):
    params = params if isinstance(params, dict) else {}
    status = _text(params.get('status'), 'status', 32) or 'all'
    return _engine().list_sources(user, status=status)


def get_source(source_id, user):
    return _engine().get_source(source_id, user)


def create_source(data, user):
    return _engine().create_source(data if isinstance(data, dict) else {}, user)


def update_source(source_id, data, user):
    return _engine().update_source(
        source_id, data if isinstance(data, dict) else {}, user
    )


def validate_source(source_id, user):
    return _engine().validate_source(source_id, user)


def enable_source(source_id, user):
    return _engine().enable_source(source_id, user)


def disable_source(source_id, data, user):
    data = data if isinstance(data, dict) else {}
    return _engine().disable_source(
        source_id, user, reason=_text(data.get('reason'), 'reason', 1024)
    )


def delete_source(source_id, user):
    return _engine().disable_source(source_id, user, reason='deleted')