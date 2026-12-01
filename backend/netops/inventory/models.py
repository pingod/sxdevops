"""NEXORA 设备与接口的只读模型骨架（Wave 1）。

表结构由 ``netops_core.0001_nexora_schema`` 的 RunSQL 基线创建，这里只声明
平台用到的列，``managed = False``；后续波次再逐步改成受管模型。
"""
from django.db import models


class Device(models.Model):
    id = models.CharField(primary_key=True, max_length=64)
    hostname = models.CharField(max_length=255, blank=True, default='')
    ip_address = models.CharField(max_length=64, blank=True, default='')
    platform = models.CharField(max_length=64, blank=True, default='')
    platform_profile_id = models.CharField(max_length=64, null=True, blank=True)
    vendor = models.CharField(max_length=64, blank=True, default='')
    model = models.CharField(max_length=128, blank=True, default='')
    sn = models.CharField(max_length=128, blank=True, default='')
    serial_number = models.CharField(max_length=128, blank=True, default='')
    status = models.CharField(max_length=32, blank=True, default='')
    role = models.CharField(max_length=64, blank=True, default='')
    site = models.CharField(max_length=128, blank=True, default='')
    site_id = models.CharField(max_length=64, blank=True, default='')
    asset_id = models.CharField(max_length=64, null=True, blank=True)
    rack_id = models.CharField(max_length=64, blank=True, default='')
    device_type_id = models.CharField(max_length=64, blank=True, default='')
    device_category = models.CharField(max_length=32, blank=True, default='')
    function = models.CharField(max_length=64, blank=True, default='')
    zone = models.CharField(max_length=64, blank=True, default='Unknown')
    lifecycle_status = models.CharField(max_length=32, blank=True, default='staging')
    criticality = models.CharField(max_length=8, blank=True, default='P3')
    management_port = models.IntegerField(default=22)
    snmp_port = models.IntegerField(default=161)
    credential_id = models.CharField(max_length=64, null=True, blank=True)
    admin_credential_id = models.CharField(max_length=64, blank=True, default='')
    snmp_credential_id = models.CharField(max_length=64, blank=True, default='')
    monitoring_enabled = models.IntegerField(default=1)
    config_backup_enabled = models.IntegerField(default=1)
    last_discovered = models.CharField(max_length=64, blank=True, default='')
    source_type = models.CharField(max_length=32, blank=True, default='manual')
    onboarding_status = models.CharField(max_length=32, blank=True, default='active')
    tenant_id = models.CharField(max_length=64, blank=True, default='tenant-default')

    class Meta:
        managed = False
        db_table = 'devices'
        ordering = ('hostname', 'id')


class Interface(models.Model):
    id = models.CharField(primary_key=True, max_length=64)
    device_id = models.CharField(max_length=64)
    interface_name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default='')
    admin_status = models.CharField(max_length=16, blank=True, default='down')
    oper_status = models.CharField(max_length=16, blank=True, default='down')
    mac_address = models.CharField(max_length=32, blank=True, default='')
    mtu = models.IntegerField(default=1500)
    speed = models.FloatField(default=0.0)
    interface_type = models.CharField(max_length=32, blank=True, default='physical')
    primary_ip = models.CharField(max_length=64, blank=True, default='')
    ip_address = models.CharField(max_length=64, blank=True, default='')
    vlan_mode = models.CharField(max_length=16, blank=True, default='access')
    access_vlan = models.IntegerField(null=True, blank=True)
    last_seen = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        managed = False
        db_table = 'interfaces'
        ordering = ('interface_name', 'id')