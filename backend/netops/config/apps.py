from django.apps import AppConfig


class NetopsConfigConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.config'
    label = 'netops_config'
    verbose_name = '网络配置管理'