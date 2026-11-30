from django.apps import AppConfig


class NetopsReportingConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.reporting'
    label = 'netops_reporting'
    verbose_name = '网络运维报表'