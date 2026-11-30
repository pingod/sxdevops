"""把网络运维动作镜像到 SxDevOps 事件墙。

引擎内部仍会把审计写入 nexora.audit_events；这里额外写一条统一事件，
让「操作审计」「事件中心」按同一套字段检索网络运维操作。
"""
import logging

from eventwall.models import EventRecord
from eventwall.services import record_event

logger = logging.getLogger(__name__)

NETOPS_MODULE = 'netops'
NETOPS_CATEGORY = 'netops'


def mirror_event(
    request=None,
    *,
    action,
    title,
    summary='',
    detail='',
    result=EventRecord.RESULT_SUCCESS,
    severity=EventRecord.SEVERITY_INFO,
    resource_type='',
    resource_id='',
    resource_name='',
    metadata=None,
):
    """写一条事件墙记录；失败只记日志，不影响业务操作。"""
    return record_event(
        module=NETOPS_MODULE,
        category=NETOPS_CATEGORY,
        action=action,
        title=title,
        summary=summary,
        detail=detail,
        result=result,
        severity=severity,
        request=request,
        resource_module=NETOPS_MODULE,
        resource_type=resource_type,
        resource_id=resource_id,
        resource_name=resource_name,
        metadata=dict(metadata or {}),
    )


def mirror_failure(request=None, *, action, title, error='', **kwargs):
    return mirror_event(
        request,
        action=action,
        title=title,
        summary=error or title,
        result=EventRecord.RESULT_FAILURE,
        severity=EventRecord.SEVERITY_WARNING,
        **kwargs,
    )