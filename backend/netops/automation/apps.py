from django.apps import AppConfig


class NetopsAutomationConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.automation'
    label = 'netops_automation'
    verbose_name = '网络自动化与巡检'

    def ready(self):
        # 注册作业队列执行器；worker 通过 netops.core.jobs 统一调度。
        from . import jobs  # noqa: F401