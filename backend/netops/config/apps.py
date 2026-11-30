from django.apps import AppConfig


class NetopsConfigConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.config'
    label = 'netops_config'
    verbose_name = '网络配置管理'

    def ready(self):
        # 注册定时备份作业；worker 通过 netops.core.jobs 统一调度。
        from . import jobs  # noqa: F401