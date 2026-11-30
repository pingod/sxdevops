from django.apps import AppConfig


class NetopsCoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.core'
    label = 'netops_core'
    verbose_name = '网络运维底座'