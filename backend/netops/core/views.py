"""DRF -> vendored NEXORA 引擎的适配层。

约定：
- 视图先由 Django RBAC 判定权限，service 内的 role/role_profile 做第二道校验；
- 引擎异常统一转换为 DRF 异常，不把内部堆栈暴露给前端；
- 同步 I/O 只出现在 DRF 同步视图；Channels 消费者必须用 ``sync_to_async``。
"""
from __future__ import annotations

import importlib
import logging

from django.conf import settings
from rest_framework import status, viewsets
from rest_framework.exceptions import (
    APIException,
    NotFound,
    PermissionDenied,
    Throttled,
    ValidationError,
)
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.permissions import build_rbac_permission

from .pagination import NetopsPagination
from .users import netops_user_dict

logger = logging.getLogger(__name__)


class NetopsEngineError(APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = '网络运维引擎执行失败。'
    default_code = 'netops_engine_error'


class NetopsConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = '目标资源已存在或状态冲突。'
    default_code = 'conflict'


class NetopsTimeout(APIException):
    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    default_detail = '网络运维查询超时，请缩小范围后重试。'
    default_code = 'netops_timeout'


def _split_codes(value):
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return list(value)


def _http_status(exc):
    value = getattr(exc, 'status_code', None)
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def translate_engine_exception(exc):
    """把引擎异常映射为 DRF 异常；未知异常在非 DEBUG 下隐藏细节。"""
    if isinstance(exc, APIException):
        return exc

    status_code = _http_status(exc)
    detail = getattr(exc, 'detail', None) or str(exc) or '网络运维操作失败。'
    if status_code is not None and not isinstance(exc, (PermissionError, ValidationError)):
        if status_code == 400:
            return ValidationError(detail)
        if status_code in {401, 403}:
            return PermissionDenied(detail)
        if status_code == 404:
            return NotFound(detail)
        if status_code == 409:
            return NetopsConflict(detail)
        if status_code == 429:
            return Throttled(detail=detail)
        if status_code >= 500:
            logger.warning('netops engine HTTP %s: %s', status_code, detail)
            return NetopsEngineError('网络运维引擎执行失败，请稍后重试。')
        return ValidationError(detail)

    if isinstance(exc, PermissionError):
        return PermissionDenied(str(exc) or '没有执行该网络运维操作的权限。')
    if isinstance(exc, FileExistsError):
        return NetopsConflict(str(exc) or '目标资源已存在。')
    # KeyError 也是 LookupError，必须先按参数错误处理，否则缺字段会被报成 404。
    if isinstance(exc, (ValueError, KeyError, TypeError)):
        return ValidationError(str(exc) or '请求参数不合法。')
    if isinstance(exc, LookupError):
        return NotFound(str(exc) or '目标资源不存在。')
    if isinstance(exc, TimeoutError):
        return NetopsTimeout(str(exc) or '网络运维查询超时，请缩小范围后重试。')

    logger.exception('netops engine call failed', exc_info=exc)
    if settings.DEBUG:
        return NetopsEngineError(f'{type(exc).__name__}: {exc}')
    return NetopsEngineError()


def _ensure_engine_ready():
    """引擎模块在导入期读取 ``DATABASE_URL``；请求进入时先补齐。"""
    if not settings.NETOPS_ENABLED:
        return
    from netops.core.db import ensure_engine_environment

    try:
        ensure_engine_environment()
    except RuntimeError:
        # 数据库未配置时交给具体引擎调用返回统一错误，避免这里变成 500。
        logger.warning('netops engine database URL is not configured', exc_info=True)


def engine_function(module, function):
    """按 NEXORA 的 ``services.<module>.<function>`` 约定解析可调用对象。"""
    try:
        service = importlib.import_module(f'netops.engine.services.{module}')
    except ImportError as exc:
        raise NetopsEngineError(f'网络运维引擎模块不可用: {module}') from exc
    target = getattr(service, function, None)
    if not callable(target):
        raise NetopsEngineError(f'网络运维引擎函数不存在: {module}.{function}')
    return target


class NetopsServiceViewSet(viewsets.ViewSet):
    """调用引擎 service 的 DRF ViewSet 基类。

    子类声明 ``required_permissions``（读）与 ``required_write_permissions``
    （写），或用 ``rbac_permissions`` 按 action 精确映射权限码。
    """

    required_permissions = ()
    required_write_permissions = ()
    rbac_permissions = {}
    pagination_class = NetopsPagination
    # 波次模块开关；未启用时整组接口返回 404，而不是只隐藏前端入口。
    netops_module = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if self.netops_module:
            from netops import features

            if not (settings.NETOPS_ENABLED and features.module_enabled(self.netops_module)):
                raise NotFound(f'网络运维模块未启用: {self.netops_module}')
        _ensure_engine_ready()

    def get_permissions(self):
        action = getattr(self, 'action', None)
        mapping = self.rbac_permissions or {}
        if action in mapping:
            codes = _split_codes(mapping[action])
        elif getattr(self.request, 'method', 'GET') in SAFE_METHODS:
            codes = _split_codes(self.required_permissions)
        else:
            codes = _split_codes(self.required_write_permissions) or _split_codes(
                self.required_permissions
            )
        return [IsAuthenticated(), build_rbac_permission(*codes)()]

    def netops_user(self):
        return netops_user_dict(self.request.user)

    def get_pagination(self, default_page_size=20, max_page_size=200):
        pagination_cls = self.pagination_class or NetopsPagination
        return pagination_cls(
            self.request,
            default_page_size=default_page_size,
            max_page_size=max_page_size,
        )

    def call_service(self, module, function, *args, **kwargs):
        """解析并调用引擎函数，异常统一转换。"""
        target = engine_function(module, function)
        try:
            return target(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 统一异常边界
            raise translate_engine_exception(exc) from exc

    def call_with_user(self, module, function, *args, **kwargs):
        """多数 NEXORA service 的第一个位置参数是 NEXORA 用户字典。"""
        return self.call_service(
            module, function, self.netops_user(), *args, **kwargs
        )


class NetopsAPIView(APIView):
    """非 ViewSet 场景的最小基类。

    同一视图同时承载读写方法时，可用 ``required_write_permissions`` 覆盖
    写方法的权限；未声明时沿用 ``required_permissions``。
    """

    required_permissions = ()
    required_write_permissions = ()
    netops_module = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if self.netops_module:
            from netops import features

            if not (settings.NETOPS_ENABLED and features.module_enabled(self.netops_module)):
                raise NotFound(f'网络运维模块未启用: {self.netops_module}')
        _ensure_engine_ready()

    def get_permissions(self):
        if getattr(self.request, 'method', 'GET') in SAFE_METHODS:
            codes = _split_codes(self.required_permissions)
        else:
            codes = _split_codes(self.required_write_permissions) or _split_codes(
                self.required_permissions
            )
        return [IsAuthenticated(), build_rbac_permission(*codes)()]

    def netops_user(self):
        return netops_user_dict(self.request.user)

    def call_service(self, module, function, *args, **kwargs):
        target = engine_function(module, function)
        try:
            return target(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            raise translate_engine_exception(exc) from exc

class NetopsStatusView(NetopsAPIView):
    """吸收进度自检；不区分模块，只要求基础查看权限。"""

    required_permissions = ('netops.view',)

    def get(self, request):
        from .status import build_status

        return Response(build_status())


def _run_mfa(function, *args):
    try:
        return function(*args)
    except Exception as exc:  # noqa: BLE001 - 统一异常边界
        raise translate_engine_exception(exc) from exc


def _mfa_code(request, field='code'):
    data = request.data if isinstance(request.data, dict) else {}
    return str(data.get(field) or '').strip()


class NetopsMfaStatusView(NetopsAPIView):
    """当前账号的 MFA 状态；不依赖网络运维模块开关。"""

    required_permissions = ()

    def get(self, request):
        from . import mfa as mfa_service

        return Response(_run_mfa(mfa_service.status, request.user))


class NetopsMfaEnrollView(NetopsAPIView):
    required_permissions = ()

    def post(self, request):
        from . import mfa as mfa_service

        return Response(_run_mfa(mfa_service.start_enrollment, request.user))


class NetopsMfaEnableView(NetopsAPIView):
    required_permissions = ()

    def post(self, request):
        from netops.core.audit import mirror_event

        from . import mfa as mfa_service

        code = _mfa_code(request)
        if not code:
            raise ValidationError('请输入动态验证码')
        payload = _run_mfa(mfa_service.enable, request.user, code)
        mirror_event(
            request=request,
            action='security.mfa.enable',
            title=f'启用 MFA {request.user.get_username()}',
            summary='TOTP 多因素认证已启用',
            resource_type='netops_user',
            resource_id=request.user.get_username(),
        )
        return Response(payload)


class NetopsMfaVerifyView(NetopsAPIView):
    required_permissions = ()

    def post(self, request):
        from . import mfa as mfa_service

        code = _mfa_code(request)
        if not code:
            raise ValidationError('请输入动态验证码')
        return Response(_run_mfa(mfa_service.verify, request.user, code))


class NetopsMfaDisableView(NetopsAPIView):
    required_permissions = ()

    def post(self, request):
        from netops.core.audit import mirror_event

        from . import mfa as mfa_service

        code = _mfa_code(request)
        if not code:
            raise ValidationError('请输入动态验证码')
        payload = _run_mfa(mfa_service.disable, request.user, code)
        mirror_event(
            request=request,
            action='security.mfa.disable',
            title=f'关闭 MFA {request.user.get_username()}',
            summary='TOTP 多因素认证已关闭',
            severity='warning',
            resource_type='netops_user',
            resource_id=request.user.get_username(),
        )
        return Response(payload)
