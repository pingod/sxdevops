from django.apps import AppConfig


class NetopsStorageConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.storage'
    label = 'netops_storage'
    verbose_name = '网络对象存储'