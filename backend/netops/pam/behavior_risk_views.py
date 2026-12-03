"""PAM 行为风险识别接口。"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import behavior_risk_ops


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
