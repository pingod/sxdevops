"""网络运维后台作业注册表。

``netops_worker`` 每轮调用一次 ``drain_once``。各波次把作业处理器注册进来：
Wave 1 注册配置备份执行器，Wave 3 注册采集器，Wave 5 注册 Playbook 执行器。
处理器必须是幂等的，并自行处理数据库提交与重试。
"""
import logging

logger = logging.getLogger('netops.worker')

_handlers = {}


def register(name):
    """注册作业处理器：``@register('config_backup')``。"""

    def decorator(func):
        if name in _handlers:
            raise RuntimeError(f'网络运维作业已注册: {name}')
        _handlers[name] = func
        return func

    return decorator


def handlers():
    return dict(_handlers)


def drain_once():
    """依次执行所有已注册处理器，返回本轮处理的作业数。"""
    processed = 0
    for name, handler in sorted(_handlers.items()):
        try:
            processed += int(handler() or 0)
        except Exception:  # noqa: BLE001 - 单个处理器失败不阻塞其他作业
            logger.exception('网络运维作业执行失败: %s', name)
    return processed