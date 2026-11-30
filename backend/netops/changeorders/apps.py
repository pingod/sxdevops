from django.apps import AppConfig


class NetopsChangeOrdersConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.changeorders'
    label = 'netops_changeorders'
    verbose_name = '网络变更工单'