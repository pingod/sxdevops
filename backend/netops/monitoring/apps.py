from django.apps import AppConfig


class NetopsMonitoringConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.monitoring'
    label = 'netops_monitoring'
    verbose_name = '网络运维监控'

    def ready(self):
        # 注册 Telemetry 接收器配置发布作业；worker 统一调度。
        from . import jobs  # noqa: F401