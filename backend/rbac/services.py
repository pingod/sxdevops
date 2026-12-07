import os
import sys

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Q

from sxdevops.features import filter_feature_permissions, permission_feature_enabled

from .models import PermissionDefinition, Role, SystemModuleSetting, UserGroup
from .registry import BUILTIN_ROLES, PERMISSION_DEFINITIONS
from .preview import is_preview_read_permission, is_preview_user


User = get_user_model()
DEFAULT_ADMIN_USERNAME = 'admin'
DEFAULT_ADMIN_PASSWORD_ENV = 'SXDEVOPS_ADMIN_INITIAL_PASSWORD'
DEFAULT_ADMIN_EMAIL = 'admin@example.com'
SYSTEM_MODULE_CATALOG = [
    {'code': 'dashboard', 'title': '系统态势', 'required': False, 'description': '平台首页与核心概览入口。', 'sort_order': 10, 'level': 1},
    {'code': 'cmdb', 'title': 'CMDB', 'required': False, 'description': '统一资源台账、模型、同步与治理入口。', 'sort_order': 20, 'level': 1},
    {'code': 'cmdb.group.assets', 'title': '资产视图', 'required': False, 'description': '资产总览、台账、模型、拓扑与治理入口。', 'sort_order': 21, 'parent_code': 'cmdb', 'level': 2},
    {'code': 'cmdb.group.network', 'title': '网络资产', 'required': False, 'description': '网络设备、服务器、SNMP 设备与站点参考数据。', 'sort_order': 22, 'parent_code': 'cmdb', 'level': 2},
    {'code': 'cmdb.group.ipam', 'title': 'IP 地址', 'required': False, 'description': 'IPAM、冗余组、虚拟 IP、对账与定位。', 'sort_order': 23, 'parent_code': 'cmdb', 'level': 2},
    {'code': 'cmdb.group.config', 'title': '配置管理', 'required': False, 'description': '配置备份、策略、差异、模板、搜索与合规。', 'sort_order': 24, 'parent_code': 'cmdb', 'level': 2},
    {'code': 'cmdb.group.platform', 'title': '平台设置', 'required': False, 'description': '资产采集、分类配置与容量策略。', 'sort_order': 25, 'parent_code': 'cmdb', 'level': 2},
    {'code': 'cmdb.overview', 'title': '概览', 'required': False, 'description': 'CMDB 资源概览。', 'sort_order': 211, 'parent_code': 'cmdb.group.assets', 'level': 3},
    {'code': 'cmdb.ledger', 'title': '资产台账', 'required': False, 'description': '资产统一台账。', 'sort_order': 212, 'parent_code': 'cmdb.group.assets', 'level': 3},
    {'code': 'cmdb.model', 'title': '分类视图', 'required': False, 'description': '资产模型分类视图。', 'sort_order': 213, 'parent_code': 'cmdb.group.assets', 'level': 3},
    {'code': 'cmdb.topology', 'title': '资产拓扑', 'required': False, 'description': '按资产树筛选分类关系拓扑。', 'sort_order': 214, 'parent_code': 'cmdb.group.assets', 'level': 3},
    {'code': 'cmdb.governance', 'title': '资产治理', 'required': False, 'description': '资产质量与治理入口。', 'sort_order': 216, 'parent_code': 'cmdb.group.assets', 'level': 3},
    {'code': 'cmdb.cost', 'title': '成本管理', 'required': False, 'description': '资源成本管理入口。', 'sort_order': 217, 'parent_code': 'cmdb.group.assets', 'level': 3},
    {'code': 'cmdb.platform-config', 'title': '平台配置', 'required': False, 'description': '资产采集、分类配置与 IP 管理。', 'sort_order': 251, 'parent_code': 'cmdb.group.platform', 'level': 3},
    {'code': 'cmdb.requests', 'title': '资源运营', 'required': False, 'description': '资源申请、成本与授权入口。', 'sort_order': 218, 'parent_code': 'cmdb.group.assets', 'level': 3, 'incomplete': True},
    {'code': 'cmdb.thresholds', 'title': '容量策略', 'required': False, 'description': 'CMDB 平台设置与审计入口。', 'sort_order': 252, 'parent_code': 'cmdb.group.platform', 'level': 3, 'incomplete': True},
    {'code': 'cmdb.views', 'title': '视图展示', 'required': False, 'description': '资产视图展示。', 'sort_order': 215, 'parent_code': 'cmdb.group.assets', 'level': 3, 'incomplete': True},
    {'code': 'observability.network-devices', 'title': 'SNMP 设备', 'required': False, 'description': 'SNMP 设备纳管、凭据与接口流量台账，入口位于 CMDB。', 'sort_order': 223, 'parent_code': 'cmdb.group.network', 'level': 3},
    {'code': 'netops.devices', 'title': '网络设备', 'required': False, 'description': '网络设备台账、接口与标签。', 'sort_order': 221, 'parent_code': 'cmdb.group.network', 'level': 3},
    {'code': 'netops.backup', 'title': '配置备份', 'required': False, 'description': '配置快照、备份运行记录与下载。', 'sort_order': 241, 'parent_code': 'cmdb.group.config', 'level': 3},
    {'code': 'netops.policies', 'title': '备份策略', 'required': False, 'description': '配置备份范围、cron 与保留策略。', 'sort_order': 242, 'parent_code': 'cmdb.group.config', 'level': 3},
    {'code': 'netops.diff', 'title': '配置 Diff', 'required': False, 'description': 'A/B 快照差异、对象级变更与黄金基线。', 'sort_order': 243, 'parent_code': 'cmdb.group.config', 'level': 3},
    {'code': 'netops.drift', 'title': '配置漂移', 'required': False, 'description': '设备基线漂移扫描与差异详情。', 'sort_order': 244, 'parent_code': 'cmdb.group.config', 'level': 3},
    {'code': 'netops.templates', 'title': '配置模板', 'required': False, 'description': '配置模板中心、参数校验与渲染预览。', 'sort_order': 245, 'parent_code': 'cmdb.group.config', 'level': 3},
    {'code': 'netops.search', 'title': '配置搜索', 'required': False, 'description': '跨设备配置全文搜索、索引与保存条件。', 'sort_order': 246, 'parent_code': 'cmdb.group.config', 'level': 3},
    {'code': 'netops.textfsm', 'title': 'TextFSM 模板', 'required': False, 'description': 'TextFSM 模板浏览、编辑、沙箱测试与生成。', 'sort_order': 247, 'parent_code': 'cmdb.group.config', 'level': 3},
    {'code': 'netops.compliance', 'title': '配置合规', 'required': False, 'description': '配置合规基线与审计发现跟进。', 'sort_order': 248, 'parent_code': 'cmdb.group.config', 'level': 3},
    {'code': 'netops.topology', 'title': '网络拓扑', 'required': False, 'description': '拓扑节点、链路与个人布局。', 'sort_order': 226, 'parent_code': 'cmdb.group.network', 'level': 3},
    {'code': 'netops.cmdb', 'title': '网络 CMDB', 'required': False, 'description': '站点、机架、VLAN 与 VRF 参考数据。', 'sort_order': 224, 'parent_code': 'cmdb.group.network', 'level': 3},
    {'code': 'netops.ipam', 'title': 'IPAM', 'required': False, 'description': '地址空间、前缀、IP 地址与分配。', 'sort_order': 231, 'parent_code': 'cmdb.group.ipam', 'level': 3},
    {'code': 'netops.fhrp', 'title': '冗余组', 'required': False, 'description': 'HSRP、VRRP 与 Anycast 冗余组、成员和虚拟 IP 关联。', 'sort_order': 232, 'parent_code': 'cmdb.group.ipam', 'level': 3},
    {'code': 'netops.vips', 'title': '虚拟 IP', 'required': False, 'description': '虚拟 IP 的前缀归属、主备设备与真实服务器维护。', 'sort_order': 233, 'parent_code': 'cmdb.group.ipam', 'level': 3},
    {'code': 'netops.reconcile', 'title': 'IP 对账', 'required': False, 'description': '对账运行、差异发现与处理动作。', 'sort_order': 234, 'parent_code': 'cmdb.group.ipam', 'level': 3},
    {'code': 'netops.locator', 'title': 'IP 定位', 'required': False, 'description': 'IP/MAC 定位、网络终端与 ARP 事实。', 'sort_order': 235, 'parent_code': 'cmdb.group.ipam', 'level': 3},
    {'code': 'netops.servers', 'title': '服务器资产', 'required': False, 'description': '物理服务器资产台账与检索。', 'sort_order': 222, 'parent_code': 'cmdb.group.network', 'level': 3},
    {'code': 'netops.tags', 'title': '标签目录', 'required': False, 'description': '网络设备与资产标签目录。', 'sort_order': 225, 'parent_code': 'cmdb.group.network', 'level': 3},
    {'code': 'datacenter', 'title': '数据中心', 'required': False, 'description': '机房规划、上架布线与数字孪生入口。', 'sort_order': 35, 'level': 1},
    {'code': 'datacenter.group.room', 'title': '机房与机柜', 'required': False, 'description': '机房规划、机柜布设与 ODF 光配。', 'sort_order': 36, 'parent_code': 'datacenter', 'level': 2},
    {'code': 'datacenter.group.twin', 'title': '数字孪生', 'required': False, 'description': '三维机房场景与设计器。', 'sort_order': 37, 'parent_code': 'datacenter', 'level': 2},
    {'code': 'datacenter.planning', 'title': 'IDC 上架布线', 'required': False, 'description': '机房平面与机柜 U 位、接线设计、布线表与项目版本入口。', 'sort_order': 361, 'parent_code': 'datacenter.group.room', 'level': 3},
    {'code': 'datacenter.twin', 'title': '数字孪生', 'required': False, 'description': '三维机房场景与 SNMP 实时运行状态叠加入口。', 'sort_order': 371, 'parent_code': 'datacenter.group.twin', 'level': 3},
    {'code': 'datacenter.twin-design', 'title': '三维机房设计', 'required': False, 'description': '三维机房设计器：建模、布局与保存到数字孪生项目库。', 'sort_order': 372, 'parent_code': 'datacenter.group.twin', 'level': 3},
    {'code': 'datacenter.rack', 'title': '机柜布设', 'required': False, 'description': '单机柜设备布局：目录拖放、U 位混排、布设表与布局图导出。', 'sort_order': 362, 'parent_code': 'datacenter.group.room', 'level': 3},
    {'code': 'netops.odf', 'title': 'ODF 光配', 'required': False, 'description': 'ODF 配线架、熔配盘与端子占用。', 'sort_order': 363, 'parent_code': 'datacenter.group.room', 'level': 3},
    {'code': 'aiops', 'title': 'AIOps', 'required': False, 'description': '智能助手、知识图谱与配置入口。', 'sort_order': 40, 'level': 1},
    {'code': 'aiops.group.assistant', 'title': '智能与知识', 'required': False, 'description': '智能助手、知识图谱、知识库与 Prompt。', 'sort_order': 41, 'parent_code': 'aiops', 'level': 2},
    {'code': 'aiops.group.settings', 'title': '智能体配置', 'required': False, 'description': '智能体配置、审计与悬浮入口。', 'sort_order': 42, 'parent_code': 'aiops', 'level': 2},
    {'code': 'aiops.chat', 'title': '智能助手', 'required': False, 'description': '智能助手入口。', 'sort_order': 411, 'parent_code': 'aiops.group.assistant', 'level': 3},
    {'code': 'aiops.knowledge', 'title': '知识图谱', 'required': False, 'description': '知识图谱入口。', 'sort_order': 412, 'parent_code': 'aiops.group.assistant', 'level': 3},
    {'code': 'aiops.config', 'title': '智能体配置', 'required': False, 'description': '智能体配置入口。', 'sort_order': 421, 'parent_code': 'aiops.group.settings', 'level': 3},
    {'code': 'aiops.audit', 'title': '智能体审计', 'required': False, 'description': '智能体审计入口。', 'sort_order': 422, 'parent_code': 'aiops.group.settings', 'level': 3},
    {'code': 'aiops.widget', 'title': '右下角智能助手', 'required': False, 'description': '控制页面右下角智能助手悬浮入口的显示与隐藏。', 'sort_order': 423, 'parent_code': 'aiops.group.settings', 'level': 3, 'config_type': 'floating_entry'},
    {'code': 'netops.knowledge-graph', 'title': '网络知识图谱', 'required': False, 'description': '设备、接口、IP、VLAN 与路由关系的跨层图谱浏览。', 'sort_order': 413, 'parent_code': 'aiops.group.assistant', 'level': 3},
    {'code': 'netops.knowledge', 'title': '网络知识库', 'required': False, 'description': '知识库、目录、文档与分块治理。', 'sort_order': 414, 'parent_code': 'aiops.group.assistant', 'level': 3},
    {'code': 'netops.prompts', 'title': 'Prompt 中心', 'required': False, 'description': 'AI Prompt 模板、版本与发布。', 'sort_order': 415, 'parent_code': 'aiops.group.assistant', 'level': 3},
    {'code': 'containers', 'title': '容器管理', 'required': False, 'description': 'K8s 与 Docker 管理入口。', 'sort_order': 46, 'level': 1},
    {'code': 'containers.k8s', 'title': 'K8s 集群', 'required': False, 'description': 'K8s 集群入口。', 'sort_order': 47, 'parent_code': 'containers', 'level': 2},
    {'code': 'containers.docker', 'title': 'Docker 环境', 'required': False, 'description': 'Docker 环境入口。', 'sort_order': 48, 'parent_code': 'containers', 'level': 2},
    {'code': 'observability', 'title': '可观测性', 'required': False, 'description': '监控、日志、链路与告警入口。', 'sort_order': 50, 'level': 1},
    {'code': 'observability.group.query', 'title': '可观测查询', 'required': False, 'description': '仪表盘、指标、RUM、日志与链路。', 'sort_order': 52, 'parent_code': 'observability', 'level': 2},
    {'code': 'observability.group.monitor', 'title': '网络监控', 'required': False, 'description': 'NOC、监控总览、设备健康与运行报表。', 'sort_order': 54, 'parent_code': 'observability', 'level': 2},
    {'code': 'observability.group.collect', 'title': '采集与探测', 'required': False, 'description': 'SNMP、采集计划、Telemetry 与出向探测。', 'sort_order': 55, 'parent_code': 'observability', 'level': 2},
    {'code': 'observability.group.link', 'title': '容量与链路', 'required': False, 'description': 'WAN 链路与容量规划。', 'sort_order': 56, 'parent_code': 'observability', 'level': 2},
    {'code': 'observability.system-posture', 'title': '系统态势', 'required': False, 'description': '系统 SLO 与态势历史入口。', 'sort_order': 521, 'parent_code': 'observability.group.query', 'level': 3},
    {'code': 'observability.boards', 'title': '仪表盘', 'required': False, 'description': 'Grafana 仪表盘入口。', 'sort_order': 522, 'parent_code': 'observability.group.query', 'level': 3},
    {'code': 'observability.metrics', 'title': '指标查询', 'required': False, 'description': '指标查询入口。', 'sort_order': 523, 'parent_code': 'observability.group.query', 'level': 3},
    {'code': 'observability.rum', 'title': 'RUM', 'required': False, 'description': '真实用户监控入口。', 'sort_order': 524, 'parent_code': 'observability.group.query', 'level': 3, 'incomplete': True},
    {'code': 'observability.logs', 'title': '日志中心', 'required': False, 'description': '日志查询入口。', 'sort_order': 525, 'parent_code': 'observability.group.query', 'level': 3},
    {'code': 'observability.tracing', 'title': '链路追踪', 'required': False, 'description': '链路追踪入口。', 'sort_order': 526, 'parent_code': 'observability.group.query', 'level': 3},
    {'code': 'observability.datasources', 'title': '数据源', 'required': False, 'description': '可观测性数据源入口。', 'sort_order': 53, 'parent_code': 'observability', 'level': 2},
    {'code': 'observability.alerts', 'title': '告警中心', 'required': False, 'description': '告警管理入口。', 'sort_order': 57, 'parent_code': 'observability', 'level': 2},
    {'code': 'observability.network', 'title': '网络监控', 'required': False, 'description': 'SNMP 网络设备 NOC 监控总览入口。', 'sort_order': 541, 'parent_code': 'observability.group.monitor', 'level': 3},
    {'code': 'observability.network-alerts', 'title': '网络告警', 'required': False, 'description': '网络阈值告警规则、活动告警与历史告警入口。', 'sort_order': 571, 'parent_code': 'observability', 'level': 2},
    {'code': 'netops.monitoring', 'title': '监控总览', 'required': False, 'description': '设备健康、接口利用率与采集状态。', 'sort_order': 542, 'parent_code': 'observability.group.monitor', 'level': 3},
    {'code': 'netops.alerts', 'title': '网络告警处理', 'required': False, 'description': '网络告警列表、摘要与处理流水。', 'sort_order': 572, 'parent_code': 'observability', 'level': 2},
    {'code': 'netops.alert-config', 'title': '告警配置', 'required': False, 'description': '告警规则、通知静默与维护窗口。', 'sort_order': 574, 'parent_code': 'observability', 'level': 2},
    {'code': 'netops.incidents', 'title': '故障事件', 'required': False, 'description': '告警归并事件、处理时间线与故障工单关联。', 'sort_order': 573, 'parent_code': 'observability', 'level': 2},
    {'code': 'netops.wan', 'title': 'WAN 链路', 'required': False, 'description': 'WAN 链路质量、历史趋势与维护窗口。', 'sort_order': 561, 'parent_code': 'observability.group.link', 'level': 3},
    {'code': 'netops.capacity', 'title': '容量规划', 'required': False, 'description': '接口容量热点与 30 天趋势预测。', 'sort_order': 562, 'parent_code': 'observability.group.link', 'level': 3},
    {'code': 'netops.telemetry', 'title': 'Telemetry', 'required': False, 'description': 'Telemetry 订阅、模板、采集器与协议档案。', 'sort_order': 553, 'parent_code': 'observability.group.collect', 'level': 3},
    {'code': 'netops.snmp', 'title': 'SNMP 采集', 'required': False, 'description': 'SNMP 采集模块、变体与采集计划。', 'sort_order': 551, 'parent_code': 'observability.group.collect', 'level': 3},
    {'code': 'netops.reports', 'title': '运行报表', 'required': False, 'description': 'SLA 可用率、MTTR/MTTA、事件趋势与资源热点。', 'sort_order': 544, 'parent_code': 'observability.group.monitor', 'level': 3},
    {'code': 'netops.collection-plans', 'title': '设备采集计划', 'required': False, 'description': '网络设备采集计划与执行。', 'sort_order': 552, 'parent_code': 'observability.group.collect', 'level': 3},
    {'code': 'netops.outbound', 'title': '出向探测', 'required': False, 'description': '出向探测目标、状态与历史。', 'sort_order': 554, 'parent_code': 'observability.group.collect', 'level': 3},
    {'code': 'events', 'title': '事件中心', 'required': False, 'description': '事件流、事件源与分析入口。', 'sort_order': 60, 'level': 1},
    {'code': 'events.wall', 'title': '事件中心', 'required': False, 'description': '事件中心入口。', 'sort_order': 61, 'parent_code': 'events', 'level': 2},
    {'code': 'events.environments', 'title': '事件环境', 'required': False, 'description': '事件环境配置。', 'sort_order': 62, 'parent_code': 'events', 'level': 2},
    {'code': 'events.sources', 'title': '事件源', 'required': False, 'description': '事件源配置。', 'sort_order': 63, 'parent_code': 'events', 'level': 2},
    {'code': 'tasks', 'title': '任务中心', 'required': False, 'description': '资源、工作台与定时任务入口。', 'sort_order': 70, 'level': 1},
    {'code': 'tasks.group.execution', 'title': '任务执行', 'required': False, 'description': '任务工作台与资源底座。', 'sort_order': 71, 'parent_code': 'tasks', 'level': 2},
    {'code': 'tasks.group.netops', 'title': '网络作业', 'required': False, 'description': '作业、巡检、定时作业、脚本与 Playbook。', 'sort_order': 72, 'parent_code': 'tasks', 'level': 2},
    {'code': 'netops.jobs', 'title': '作业中心', 'required': False, 'description': '设备发现、接口采集作业与目标执行结果。', 'sort_order': 721, 'parent_code': 'tasks.group.netops', 'level': 3},
    {'code': 'netops.inspection', 'title': '巡检中心', 'required': False, 'description': '巡检记录、巡检计划与检查项目录。', 'sort_order': 722, 'parent_code': 'tasks.group.netops', 'level': 3},
    {'code': 'netops.scripts', 'title': '脚本库', 'required': False, 'description': '脚本草稿、独立审批、语法校验与风险扫描。', 'sort_order': 724, 'parent_code': 'tasks.group.netops', 'level': 3},
    {'code': 'netops.playbooks', 'title': 'Playbook 版本', 'required': False, 'description': '剧本版本、场景模板、校验与发布审批。', 'sort_order': 725, 'parent_code': 'tasks.group.netops', 'level': 3},
    {'code': 'netops.schedules', 'title': '定时作业', 'required': False, 'description': '定时作业、有界授权、审批与未来排班。', 'sort_order': 723, 'parent_code': 'tasks.group.netops', 'level': 3},
    {'code': 'tasks.workbench', 'title': '任务工作台', 'required': False, 'description': '任务工作台入口。', 'sort_order': 711, 'parent_code': 'tasks.group.execution', 'level': 3},
    {'code': 'tasks.resources', 'title': '资源底座', 'required': False, 'description': '任务资源底座入口。', 'sort_order': 712, 'parent_code': 'tasks.group.execution', 'level': 3},
    {'code': 'workorders', 'title': '工单系统', 'required': False, 'description': '发布、SQL 审计与事务工单入口。', 'sort_order': 80, 'level': 1},
    {'code': 'workorders.group.release', 'title': '发布与审批', 'required': False, 'description': '应用发布、审批流、事务工单与 SQL 审计。', 'sort_order': 81, 'parent_code': 'workorders', 'level': 2},
    {'code': 'workorders.group.network', 'title': '网络服务', 'required': False, 'description': '网络工单、变更、服务目录、SLA 与消息。', 'sort_order': 82, 'parent_code': 'workorders', 'level': 2},
    {'code': 'netops.notifications', 'title': '站内消息', 'required': False, 'description': '变更工单、Playbook 审批与 SLA 违约的站内消息。', 'sort_order': 825, 'parent_code': 'workorders.group.network', 'level': 3},
    {'code': 'netops.tickets', 'title': '网络工单', 'required': False, 'description': '统一工单、故障工单与责任组。', 'sort_order': 821, 'parent_code': 'workorders.group.network', 'level': 3},
    {'code': 'netops.service', 'title': '服务目录', 'required': False, 'description': '服务目录、服务申请与服务流转。', 'sort_order': 823, 'parent_code': 'workorders.group.network', 'level': 3},
    {'code': 'netops.sla', 'title': 'SLA 配置', 'required': False, 'description': '工作日历与 SLA 策略。', 'sort_order': 824, 'parent_code': 'workorders.group.network', 'level': 3},
    {'code': 'netops.changeorders', 'title': '变更工单', 'required': False, 'description': '网络变更申请、审批、实施与模板。', 'sort_order': 822, 'parent_code': 'workorders.group.network', 'level': 3},
    {'code': 'workorders.releases', 'title': '应用发布', 'required': False, 'description': '应用发布入口。', 'sort_order': 811, 'parent_code': 'workorders.group.release', 'level': 3},
    {'code': 'workorders.sql', 'title': 'SQL 审计', 'required': False, 'description': 'SQL 审计入口。', 'sort_order': 814, 'parent_code': 'workorders.group.release', 'level': 3},
    {'code': 'workorders.transactions', 'title': '事务工单', 'required': False, 'description': '事务工单入口。', 'sort_order': 813, 'parent_code': 'workorders.group.release', 'level': 3},
    {'code': 'workorders.approval-flows', 'title': '审批流', 'required': False, 'description': '审批流入口。', 'sort_order': 812, 'parent_code': 'workorders.group.release', 'level': 3},
    {'code': 'cloudsecurity', 'title': '安全中心', 'required': False, 'description': '统一查看边界防护与内部平台安全态势。', 'sort_order': 90, 'level': 1},
    {'code': 'cloudsecurity.group.platform', 'title': '平台安全', 'required': False, 'description': 'WAF、内部平台安全与 WebShell 防护。', 'sort_order': 91, 'parent_code': 'cloudsecurity', 'level': 2},
    {'code': 'cloudsecurity.group.network', 'title': '网络访问安全', 'required': False, 'description': '凭据、会话审计、网络审计与账号安全。', 'sort_order': 92, 'parent_code': 'cloudsecurity', 'level': 2},
    {'code': 'netops.credentials', 'title': '网络凭据', 'required': False, 'description': '网络设备凭据、账号角色与绑定设备。', 'sort_order': 921, 'parent_code': 'cloudsecurity.group.network', 'level': 3},
    {'code': 'netops.pam', 'title': '会话审计', 'required': False, 'description': 'PAM 受控会话、命令流水与访问申请。', 'sort_order': 922, 'parent_code': 'cloudsecurity.group.network', 'level': 3},
    {'code': 'netops.security', 'title': '账号安全', 'required': False, 'description': '当前账号的 MFA 绑定、动态码验证与最近验证窗口。', 'sort_order': 924, 'parent_code': 'cloudsecurity.group.network', 'level': 3},
    {'code': 'netops.audit', 'title': '网络审计', 'required': False, 'description': '网络运维审计事件检索、详情、统计与导出。', 'sort_order': 923, 'parent_code': 'cloudsecurity.group.network', 'level': 3},
    {'code': 'cloudsecurity.waf', 'title': 'WAF 防火墙', 'required': False, 'description': '阿里云 WAF 3.0 防护态势入口。', 'sort_order': 911, 'parent_code': 'cloudsecurity.group.platform', 'level': 3},
    {'code': 'cloudsecurity.internal-platform', 'title': '内部平台安全', 'required': False, 'description': '内部平台账号、权限、审计与变更安全态势入口。', 'sort_order': 912, 'parent_code': 'cloudsecurity.group.platform', 'level': 3},
    {'code': 'cloudsecurity.webshell', 'title': 'WebShell 防护', 'required': False, 'description': 'WebShell 高危命令拦截规则与防护审计入口。', 'sort_order': 913, 'parent_code': 'cloudsecurity.group.platform', 'level': 3},
    {'code': 'system', 'title': '系统管理', 'required': True, 'description': '系统管理保持固定显示。', 'sort_order': 100, 'level': 1},
    {'code': 'system.group.users', 'title': '用户与权限', 'required': True, 'description': '用户管理与操作审计。', 'sort_order': 101, 'parent_code': 'system', 'level': 2},
    {'code': 'system.group.platform', 'title': '平台配置', 'required': True, 'description': '系统设置、网络运维概览与平台注册。', 'sort_order': 102, 'parent_code': 'system', 'level': 2},
    {'code': 'netops.overview', 'title': '网络运维概览', 'required': False, 'description': '网络运维模块开关、数据库与吸收进度。', 'sort_order': 1022, 'parent_code': 'system.group.platform', 'level': 3},
    {'code': 'netops.platforms', 'title': '平台注册', 'required': False, 'description': '平台档案、版本发布、健康度与识别冲突。', 'sort_order': 1024, 'parent_code': 'system.group.platform', 'level': 3},
    {'code': 'netops.librenms', 'title': 'LibreNMS 兼容', 'required': False, 'description': 'LibreNMS 原生实例、健康检查与设备绑定。', 'sort_order': 1025, 'parent_code': 'system.group.platform', 'level': 3},
    {'code': 'netops.storage', 'title': '对象存储', 'required': False, 'description': '存储 Provider 状态与 S3 配置快照浏览。', 'sort_order': 1026, 'parent_code': 'system.group.platform', 'level': 3},
    {'code': 'netops.access-scopes', 'title': '资源范围', 'required': False, 'description': '网络运维账号的资源访问范围。', 'sort_order': 1023, 'parent_code': 'system.group.platform', 'level': 3},
    {'code': 'system.users', 'title': '用户管理', 'required': True, 'description': '用户与权限管理入口。', 'sort_order': 1011, 'parent_code': 'system.group.users', 'level': 3},
    {'code': 'system.audit', 'title': '操作审计', 'required': True, 'description': '操作审计入口。', 'sort_order': 1012, 'parent_code': 'system.group.users', 'level': 3},
    {'code': 'system.modules', 'title': '系统设置', 'required': True, 'description': '网站基础信息与菜单配置入口。', 'sort_order': 1021, 'parent_code': 'system.group.platform', 'level': 3},
]
DEFAULT_SYSTEM_MODULE_CODE = 'dashboard'
SYSTEM_MODULE_PATHS = {
    'dashboard': '/dashboard',
    'cmdb.overview': '/cmdb/overview',
    'cmdb.ledger': '/cmdb/ledger',
    'cmdb.model': '/cmdb/model',
    'cmdb.topology': '/cmdb/topology',
    'cmdb.governance': '/cmdb/governance',
    'cmdb.cost': '/cmdb/cost',
    'cmdb.platform-config': '/cmdb/platform-config',
    'cmdb.requests': '/cmdb/requests',
    'cmdb.thresholds': '/cmdb/thresholds',
    'cmdb.views': '/cmdb/views',
    'datacenter.planning': '/datacenter/planning',
    'datacenter.twin': '/datacenter/twin',
    'datacenter.twin-design': '/datacenter/twin-design',
    'datacenter.rack': '/datacenter/rack',
    'aiops.chat': '/aiops/chat',
    'aiops.knowledge': '/aiops/knowledge',
    'aiops.config': '/aiops/config',
    'aiops.audit': '/aiops/audit',
    'observability.system-posture': '/observability/system-posture',
    'observability.boards': '/observability/grafana',
    'observability.metrics': '/observability/metrics',
    'observability.rum': '/observability/rum',
    'observability.logs': '/logs/query',
    'observability.tracing': '/observability/tracing',
    'observability.datasources': '/observability/datasources',
    'observability.alerts': '/alerts',
    'observability.network': '/network/noc',
    'observability.network-devices': '/cmdb/snmp-devices',
    'observability.network-alerts': '/alerts?tab=network',
    'netops.overview': '/netops/overview',
    'netops.notifications': '/netops/notifications',
    'netops.credentials': '/netops/credentials',
    'netops.devices': '/cmdb/network-devices',
    'netops.servers': '/cmdb/servers',
    'netops.backup': '/netops/config/backup',
    'netops.policies': '/netops/config/policies',
    'netops.diff': '/netops/config/diff',
    'netops.drift': '/netops/config/drift',
    'netops.templates': '/netops/config/templates',
    'netops.search': '/netops/config/search',
    'netops.textfsm': '/netops/config/textfsm',
    'netops.compliance': '/netops/compliance',
    'netops.monitoring': '/netops/monitoring',
    'netops.alerts': '/alerts?tab=netops',
    'netops.alert-config': '/alerts?tab=netopsConfig',
    'netops.incidents': '/alerts?tab=incidents',
    'netops.topology': '/netops/topology',
    'netops.knowledge-graph': '/netops/knowledge-graph',
    'netops.wan': '/netops/wan',
    'netops.capacity': '/netops/capacity',
    'netops.telemetry': '/netops/telemetry',
    'netops.snmp': '/netops/snmp',
    'netops.cmdb': '/netops/cmdb',
    'netops.ipam': '/netops/ipam',
    'netops.fhrp': '/netops/fhrp',
    'netops.vips': '/netops/vips',
    'netops.reconcile': '/netops/reconcile',
    'netops.locator': '/netops/locator',
    'netops.odf': '/netops/cmdb/odf',
    'netops.jobs': '/netops/jobs',
    'netops.inspection': '/netops/inspection',
    'netops.scripts': '/netops/scripts',
    'netops.playbooks': '/netops/playbooks',
    'netops.tickets': '/netops/tickets',
    'netops.service': '/netops/service-catalog',
    'netops.sla': '/netops/sla',
    'netops.pam': '/netops/pam',
    'netops.reports': '/netops/reports',
    'netops.platforms': '/netops/platforms',
    'netops.librenms': '/netops/librenms',
    'netops.storage': '/netops/storage',
    'netops.knowledge': '/netops/knowledge',
    'netops.changeorders': '/netops/change-orders',
    'netops.security': '/netops/security',
    'netops.audit': '/netops/audit',
    'netops.schedules': '/netops/schedules',
    'events.wall': '/events/wall',
    'events.environments': '/events/environments',
    'events.sources': '/events/sources',
    'cloudsecurity.waf': '/cloud-security/waf',
    'cloudsecurity.internal-platform': '/security-center/internal-platform',
    'cloudsecurity.webshell': '/security-center/webshell',
    'tasks.workbench': '/tasks/workbench',
    'tasks.resources': '/tasks/resources',
    'workorders.releases': '/workorders/releases',
    'workorders.sql': '/workorders/sql',
    'workorders.transactions': '/workorders/transactions',
    'workorders.approval-flows': '/workorders/approval-flows',
    'containers.k8s': '/containers/k8s',
    'containers.docker': '/containers/docker',
    'system.users': '/users',
    'system.audit': '/users/audit',
    'system.modules': '/users/modules',
}


@transaction.atomic
def ensure_builtin_rbac():
    permission_by_code = {}
    created_permission_codes = set()
    for index, (code, name, category, description) in enumerate(PERMISSION_DEFINITIONS, start=1):
        if not permission_feature_enabled(code):
            continue
        permission, created = PermissionDefinition.objects.update_or_create(
            code=code,
            defaults={
                'name': name,
                'category': category,
                'description': description,
                'sort_order': index,
                'is_builtin': True,
            },
        )
        permission_by_code[code] = permission
        if created:
            created_permission_codes.add(code)

    for role_data in BUILTIN_ROLES:
        role, created = Role.objects.get_or_create(
            code=role_data['code'],
            defaults={
                'name': role_data['name'],
                'description': role_data['description'],
                'is_builtin': True,
            },
        )
        codes = role_data['permissions']
        if '*' in codes:
            desired = list(permission_by_code)
        else:
            desired = [code for code in filter_feature_permissions(codes) if code in permission_by_code]
        if created:
            role.permissions.set([permission_by_code[code] for code in desired])
        else:
            # 已存在的内置角色只补齐新增权限，不覆盖管理员调整过的权限与名称
            additions = [permission_by_code[code] for code in desired if code in created_permission_codes]
            if additions:
                role.permissions.add(*additions)


@transaction.atomic
def ensure_default_superuser():
    if os.getenv('SXDEVOPS_SEED_ADMIN', '0') != '1':
        return
    if User.objects.filter(is_superuser=True).exists():
        return

    initial_password = os.getenv(DEFAULT_ADMIN_PASSWORD_ENV, '').strip()
    if not initial_password:
        return

    try:
        user = User.objects.create_superuser(
            username=DEFAULT_ADMIN_USERNAME,
            email=DEFAULT_ADMIN_EMAIL,
            password=initial_password,
        )
    except IntegrityError:
        # 并发首个请求：另一个进程已创建
        return
    role = Role.objects.filter(code='platform-admin').first()
    if role:
        role.users.add(user)


def get_user_direct_roles(user):
    if not getattr(user, 'is_authenticated', False):
        return Role.objects.none()
    return user.rbac_roles.prefetch_related('permissions').all()


def get_user_group_roles(user):
    if not getattr(user, 'is_authenticated', False):
        return Role.objects.none()
    return Role.objects.filter(user_groups__users=user).prefetch_related('permissions').distinct()


def _permission_cache_enabled():
    """测试里禁用缓存：TestCase 回滚不会触发 m2m 信号，缓存会跨用例串味。"""
    return 'test' not in sys.argv


def _permission_cache_key(user):
    # 预览身份会改变有效权限集合，必须进 key，否则切换预览配置后读到旧结果。
    scope = 'preview' if is_preview_user(user) else 'normal'
    return f'rbac:perms:{user.pk}:{getattr(user, "username", "")}:{scope}'


def invalidate_user_permissions(user):
    """权限变更后立刻失效缓存；找不到用户时按 pk 前缀清理。"""
    if user is None:
        return
    if getattr(user, 'pk', None) is None:
        return
    cache.delete(_permission_cache_key(user))


def invalidate_identity_permissions(instance):
    """角色/用户组/用户任一变更后，清理受影响用户的权限缓存。"""
    if instance is None:
        return
    if isinstance(instance, User):
        invalidate_user_permissions(instance)
        return
    if isinstance(instance, Role):
        users = User.objects.filter(Q(rbac_roles=instance) | Q(rbac_groups__roles=instance)).distinct()
    elif isinstance(instance, UserGroup):
        users = User.objects.filter(rbac_groups=instance).distinct()
    else:
        return
    for user in users.only('id', 'username'):
        invalidate_user_permissions(user)


def get_user_effective_permissions(user):
    if not getattr(user, 'is_authenticated', False) or not getattr(user, 'is_active', False):
        return set()
    if not _permission_cache_enabled():
        return _compute_user_effective_permissions(user)
    cache_key = _permission_cache_key(user)
    cached = cache.get(cache_key)
    if cached is not None:
        return set(cached)
    permissions = _compute_user_effective_permissions(user)
    # 终端每帧都会读权限；缓存 60 秒，权限变更走 invalidate_user_permissions 主动失效。
    cache.set(cache_key, set(permissions), 60)
    return permissions


def _compute_user_effective_permissions(user):
    if is_preview_user(user):
        return set(filter_feature_permissions([
            code for code, *_ in PERMISSION_DEFINITIONS if is_preview_read_permission(code)
        ]))
    if getattr(user, 'is_superuser', False):
        return set(filter_feature_permissions(PermissionDefinition.objects.values_list('code', flat=True)))

    permission_codes = set(
        PermissionDefinition.objects.filter(roles__users=user).values_list('code', flat=True)
    )
    permission_codes.update(
        PermissionDefinition.objects.filter(roles__user_groups__users=user).values_list('code', flat=True)
    )
    return set(filter_feature_permissions(permission_codes))


def user_has_permissions(user, codes):
    if not getattr(user, 'is_authenticated', False) or not getattr(user, 'is_active', False):
        return False
    codes = [code for code in (codes or []) if code]
    if any(not permission_feature_enabled(code) for code in codes):
        return False
    if not codes:
        return True
    if getattr(user, 'is_superuser', False) and not is_preview_user(user):
        return True
    granted = get_user_effective_permissions(user)
    return all(code in granted for code in codes)


def user_has_console_access(user, codes):
    """WebSocket 控制台（SSH/Pod exec）专用：公开预览账号一律拒绝。"""
    if is_preview_user(user):
        return False
    return user_has_permissions(user, codes)


def get_permission_catalog():
    disabled_codes = [
        code
        for code in PermissionDefinition.objects.values_list('code', flat=True)
        if not permission_feature_enabled(code)
    ]
    return PermissionDefinition.objects.exclude(code__in=disabled_codes).order_by('sort_order', 'code')


def get_builtin_role_catalog():
    return Role.objects.filter(is_builtin=True).order_by('name')


@transaction.atomic
def ensure_system_module_settings():
    existing = {item.code: item for item in SystemModuleSetting.objects.all()}
    for module in SYSTEM_MODULE_CATALOG:
        setting = existing.get(module['code'])
        if setting is None:
            legacy_boards = existing.get('observability.boards') if module['code'] == 'observability.system-posture' else None
            try:
                SystemModuleSetting.objects.create(
                    code=module['code'],
                    enabled=legacy_boards.enabled if legacy_boards else not module.get('incomplete', False),
                    sort_order=legacy_boards.sort_order if legacy_boards else None,
                )
            except IntegrityError:
                # 并发首个请求：另一个进程已插入同一模块
                continue


def get_default_system_module_code():
    ensure_system_module_settings()
    configured_code = SystemModuleSetting.objects.filter(
        is_default=True,
        code__in=SYSTEM_MODULE_PATHS,
    ).values_list('code', flat=True).first()
    return configured_code or DEFAULT_SYSTEM_MODULE_CODE


def get_default_system_page():
    code = get_default_system_module_code()
    return SYSTEM_MODULE_PATHS.get(code, SYSTEM_MODULE_PATHS[DEFAULT_SYSTEM_MODULE_CODE])


def get_system_module_settings():
    ensure_system_module_settings()
    setting_map = {item.code: item for item in SystemModuleSetting.objects.all()}
    default_code = next((
        item.code
        for item in setting_map.values()
        if item.is_default and item.code in SYSTEM_MODULE_PATHS
    ), DEFAULT_SYSTEM_MODULE_CODE)
    items = []
    for module in SYSTEM_MODULE_CATALOG:
        setting = setting_map.get(module['code'])
        items.append({
            'code': module['code'],
            'title': module['title'],
            'description': module['description'],
            'required': module['required'],
            'incomplete': module.get('incomplete', False),
            'sort_order': setting.sort_order if setting is not None and setting.sort_order is not None else module['sort_order'],
            'default_sort_order': module['sort_order'],
            'parent_code': module.get('parent_code', ''),
            'level': module.get('level', 1),
            'config_type': module.get('config_type', 'menu'),
            'path': SYSTEM_MODULE_PATHS.get(module['code'], ''),
            'enabled': module['required'] or (setting.enabled if setting is not None else not module.get('incomplete', False)),
            'is_default': module['code'] == default_code,
            'updated_by': '' if setting is None else setting.updated_by,
            'updated_at': None if setting is None else setting.updated_at,
        })
    ordered = sorted(items, key=lambda item: (item['sort_order'], item['default_sort_order'], item['code']))
    children = {}
    for item in ordered:
        children.setdefault(item['parent_code'], []).append(item)

    def flatten(parent_code=''):
        result = []
        for item in children.get(parent_code, []):
            result.append(item)
            result.extend(flatten(item['code']))
        return result

    return flatten()


def get_user_summary(user):
    roles = list(Role.objects.filter(users=user).values('id', 'code', 'name'))
    groups = list(UserGroup.objects.filter(users=user).values('id', 'code', 'name'))
    return {
        'roles': roles,
        'groups': groups,
        'effective_permissions': sorted(get_user_effective_permissions(user)),
    }
