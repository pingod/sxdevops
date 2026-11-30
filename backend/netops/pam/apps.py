from django.apps import AppConfig


class NetopsPamConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.pam'
    label = 'netops_pam'
    verbose_name = '网络运维受控访问'