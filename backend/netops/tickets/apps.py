from django.apps import AppConfig


class NetopsTicketsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'netops.tickets'
    label = 'netops_tickets'
    verbose_name = '网络工单与服务申请'