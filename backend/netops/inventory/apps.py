from django.apps import AppConfig


class NetopsInventoryConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.inventory'
    label = 'netops_inventory'
    verbose_name = '网络资产'