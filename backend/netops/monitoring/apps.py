from django.apps import AppConfig


class NetopsMonitoringConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.monitoring'
    label = 'netops_monitoring'
    verbose_name = '网络运维监控'