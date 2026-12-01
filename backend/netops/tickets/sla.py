"""SLA 违约扫描入口，供调度进程周期调用。"""
from __future__ import annotations


def sweep(limit=100):
    from . import services

    return services.run_sla_sweep(limit=limit)
