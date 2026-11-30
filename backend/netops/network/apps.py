from django.apps import AppConfig


class NetopsNetworkConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.network'
    label = 'netops_network'
    verbose_name = '网络 CMDB 与 IPAM'