"""网络运维吸收模块的开关。

``NETOPS_MODULES`` 控制哪些吸收波次对用户可见；``core`` 常开，
``inventory`` / ``config`` 在 Wave 1–2 开启，``monitoring`` 在 Wave 3 开启，
``cmdb`` / ``ipam`` 在 Wave 4 开启（对账与 IP 定位归入 ``ipam``），
``automation`` 在 Wave 5 开启（作业中心、巡检与脚本库），``tickets`` 在 Wave 6 开启
（故障工单、服务申请与 SLA），``pam`` 在 Wave 7 开启（会话审计与访问申请），
``reporting`` 在 Wave 8 开启（运行报表），``platforms`` 在 Wave 8 开启
（平台注册与版本），``storage`` 在 Wave 8 开启（对象存储状态与 S3 浏览），``knowledge`` 在 Wave 9
开启（知识库、目录与文档治理），``changeorders`` 在 Wave 9 开启（变更工单与审批）。
权限与菜单都按这里判定，未开启的模块既不显示菜单，也不授予权限。
"""
from django.conf import settings

NETOPS_PERMISSION_PREFIX = 'netops.'
DEFAULT_MODULES = ('core',)

# 权限码第二段 -> 模块开关名
PERMISSION_MODULE_MAP = {
    'audit': 'core',
    'credential': 'inventory',
    'device': 'inventory',
    'tag': 'inventory',
    'config': 'config',
    'monitoring': 'monitoring',
    'alert': 'monitoring',
    'incident': 'monitoring',
    'topology': 'monitoring',
    'wan': 'monitoring',
    'capacity': 'monitoring',
    'cmdb': 'cmdb',
    'ipam': 'ipam',
    'reconcile': 'ipam',
    'locate': 'ipam',
    'job': 'automation',
    'inspection': 'automation',
    'script': 'automation',
    'playbook': 'automation',
    'ticket': 'tickets',
    'service': 'tickets',
    'sla': 'tickets',
    'pam': 'pam',
    'report': 'reporting',
    'platform': 'platforms',
    'storage': 'storage',
    'knowledge': 'knowledge',
    'change': 'changeorders',
}
BASE_PERMISSION_SCOPES = {'view', 'operate', 'admin'}


def enabled_modules():
    raw = getattr(settings, 'NETOPS_MODULES', DEFAULT_MODULES)
    if isinstance(raw, str):
        items = raw.split(',')
    else:
        items = list(raw or ())
    modules = tuple(dict.fromkeys(
        str(item).strip().lower() for item in items if str(item).strip()
    ))
    return modules or DEFAULT_MODULES


def is_enabled():
    return bool(enabled_modules())


def module_enabled(code):
    return str(code or '').strip().lower() in enabled_modules()


def permission_enabled(code):
    """``netops.*`` 权限是否对当前部署可见。"""
    if not str(code or '').startswith(NETOPS_PERMISSION_PREFIX):
        return True
    if not is_enabled():
        return False
    parts = str(code).split('.')
    if len(parts) < 3:
        # netops.view / netops.operate / netops.admin
        return parts[-1] in BASE_PERMISSION_SCOPES if len(parts) == 2 else True
    scope = parts[1]
    if scope in BASE_PERMISSION_SCOPES:
        return True
    return module_enabled(PERMISSION_MODULE_MAP.get(scope, scope))


def enabled_permission_codes(codes):
    return [code for code in (codes or ()) if permission_enabled(code)]