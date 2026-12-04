"""AI 实验观测（适配层）。

只读汇总引擎实验运行、灰度指针与影子观测（均已脱敏）：不返回提示词、
答案、文档或分块标识；不支持 PostgreSQL 时由视图映射为 503。
"""
from __future__ import annotations

DEFAULT_LIMIT = 50
MAX_LIMIT = 100
DEFAULT_TENANT = 'tenant-default'


def observability(limit=DEFAULT_LIMIT, tenant_id=None) -> dict:
    try:
        value = int(limit)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是整数。') from None
    if value < 1 or value > MAX_LIMIT:
        raise ValueError(f'limit 必须在 1–{MAX_LIMIT} 之间。')
    tenant = str(tenant_id or DEFAULT_TENANT)[:128]
    from netops.engine.ai.services.ai_experiment_service import (
        get_experiment_observability,
    )

    return get_experiment_observability(tenant_id=tenant, limit=value)
