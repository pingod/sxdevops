"""巡检关联规则：增加优先级并写入默认规则。

引擎运行时不再调用 ``init_db``，默认规则改由迁移写入；已存在同 id 的规则
不会被覆盖，删除过的默认规则也不会在升级时重新出现。
"""
from django.db import migrations


FORWARD_SQL = """
ALTER TABLE inspection_correlation_rules
    ADD COLUMN IF NOT EXISTS priority integer DEFAULT 100 NOT NULL;

INSERT INTO inspection_correlation_rules
    (id, name, name_zh, description, severity, suggestion,
     conditions_json, enabled, priority, created_at, updated_at)
VALUES
    ('rule_l2_loop', 'l2_loop_risk', '二层环路风险',
     'CPU 高负载 + 接口错误激增 + 接口抖动，疑似二层环路或广播风暴。',
     'critical',
     '立即检查 STP 状态，执行 show spanning-tree 排查环路；检查最近的拓扑变更和广播流量。',
     '[{"metric": "cpu_util", "op": ">", "value": 80}, {"metric": "intf_errors", "op": ">", "value": 100}, {"metric": "intf_flapping", "op": ">", "value": 3}]',
     1, 10, '2026-12-01T00:00:00+08:00', '2026-12-01T00:00:00+08:00'),
    ('rule_routing_unstable', 'routing_protocol_unstable', '路由协议不稳定',
     'BGP 与 OSPF 邻居同时出现 Down 状态，路由协议不稳定。',
     'critical',
     '检查路由协议配置与上联链路质量，确认是否存在批量邻居中断。',
     '[{"metric": "bgp_neighbor_down", "op": ">", "value": 0}, {"metric": "ospf_neighbor_down", "op": ">", "value": 0}]',
     1, 20, '2026-12-01T00:00:00+08:00', '2026-12-01T00:00:00+08:00'),
    ('rule_mem_leak', 'memory_leak_risk', '内存泄漏风险',
     '内存利用率超阈值且较上次巡检明显增长，可能存在内存泄漏。',
     'warning',
     '检查内存占用进程，关注关键服务的内存增长趋势，必要时计划重启。',
     '[{"metric": "mem_util", "op": ">", "value": 85}, {"metric": "mem_util_change_pct", "op": ">", "value": 10}]',
     1, 30, '2026-12-01T00:00:00+08:00', '2026-12-01T00:00:00+08:00'),
    ('rule_uplink_degrade', 'uplink_degradation', '上行链路劣化风险',
     '上行接口利用率高且错误率上升，链路质量可能劣化。',
     'warning',
     '检查上行链路光衰、CRC 错误，考虑扩容或切换备份链路。',
     '[{"metric": "uplink_util", "op": ">", "value": 70}, {"metric": "uplink_error_rate", "op": ">", "value": 0.1}]',
     1, 40, '2026-12-01T00:00:00+08:00', '2026-12-01T00:00:00+08:00'),
    ('rule_overheat', 'device_overheat_risk', '设备过热风险',
     '设备温度偏高且 CPU 持续高负载，存在过热风险。',
     'warning',
     '检查机房空调、设备散热风扇运行状态，必要时进行物理巡检。',
     '[{"metric": "temperature", "op": ">", "value": 60}, {"metric": "cpu_util", "op": ">", "value": 70}]',
     1, 50, '2026-12-01T00:00:00+08:00', '2026-12-01T00:00:00+08:00')
ON CONFLICT (id) DO NOTHING;
"""

REVERSE_SQL = """
ALTER TABLE inspection_correlation_rules DROP COLUMN IF EXISTS priority;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('netops_core', '0005_job_script_binding'),
    ]

    operations = [
        migrations.RunSQL(
            sql=FORWARD_SQL,
            reverse_sql=REVERSE_SQL,
            state_operations=[],
        ),
    ]
