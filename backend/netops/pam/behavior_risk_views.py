"""PAM 行为风险识别与台账接口。"""
from __future__ import annotations

from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import behavior_risk_ops


def _call(function, *args):
    try:
        return function(*args)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class PamBehaviorRiskView(NetopsAPIView):
    """按运维提交的行为指标计算 PAM 行为风险分值与等级。"""

    netops_module = 'pam'
    required_permissions = ('netops.pam.operate',)

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            payload = behavior_risk_ops.detect(self.netops_user(), data)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='pam.behavior_risk.detect',
            title=f"PAM 行为风险 {payload.get('risk_level')}",
            summary=f"风险分值 {payload.get('risk_score')}",
            resource_type='netops_pam_behavior_flag',
            resource_id=str(payload.get('id') or ''),
            metadata={
                'risk_level': payload.get('risk_level'),
                'risk_score': payload.get('risk_score'),
                'signals': sorted((payload.get('signals') or {}).keys()),
            },
        )
        return Response(payload)


class PamBehaviorFlagListView(NetopsAPIView):
    """按当前账号租户分页浏览 PAM 行为风险台账。"""

    netops_module = 'pam'
    required_permissions = ('netops.pam.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _call(
                behavior_risk_ops.list_flags,
                conn, self.netops_user(), request.query_params,
            )
        return Response(payload)


class PamBehaviorFlagReviewView(NetopsAPIView):
    """把仍待处理的行为风险标记置为已复核。"""

    netops_module = 'pam'
    required_permissions = ('netops.pam.operate',)

    def post(self, request, flag_id):
        with engine_connection() as conn:
            payload = _call(
                behavior_risk_ops.review_flag, conn, self.netops_user(), flag_id,
            )
            if not payload:
                raise NotFound('行为风险标记不存在。')
            conn.commit()
        mirror_event(
            request,
            action='pam.behavior_flag.review',
            title=f"复核 PAM 行为风险 {payload.get('id')}",
            summary=str(payload.get('risk_level') or ''),
            resource_type='netops_pam_behavior_flag',
            resource_id=str(payload.get('id') or ''),
            metadata={
                'risk_level': payload.get('risk_level'),
                'risk_score': payload.get('risk_score'),
                'state': payload.get('state'),
            },
        )
        return Response(payload)
