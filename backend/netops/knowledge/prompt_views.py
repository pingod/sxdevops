"""AI Prompt 中心接口：列表、详情、版本、发布与内置初始化。"""
from __future__ import annotations

from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import prompt_ops


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _username(request):
    try:
        return str(request.user.get_username() or '')
    except Exception:  # noqa: BLE001 - 匿名/测试对象兜底
        return str(getattr(request.user, 'username', '') or '')


class PromptViewSet(NetopsServiceViewSet):
    """Prompt Center：内容维护、版本追加与发布。"""

    netops_module = 'knowledge'
    required_permissions = ('netops.knowledge.view',)
    required_write_permissions = ('netops.knowledge.manage',)
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'retrieve': 'netops.knowledge.view',
        'versions': 'netops.knowledge.view',
        'audit': 'netops.knowledge.view',
        'create': 'netops.knowledge.manage',
        'update': 'netops.knowledge.manage',
        'partial_update': 'netops.knowledge.manage',
        'publish': 'netops.knowledge.manage',
        'copy': 'netops.knowledge.manage',
        'compare': 'netops.knowledge.view',
        'seed': 'netops.knowledge.manage',
    }

    def list(self, request):
        filters = _run(prompt_ops.normalize_filters, request.query_params)
        with engine_connection() as conn:
            payload = _run(prompt_ops.list_prompts, conn, filters)
        return Response(payload)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            item = _run(prompt_ops.get_prompt, conn, pk)
            if not item:
                raise NotFound('Prompt 不存在。')
            versions = _run(prompt_ops.list_versions, conn, pk)
        return Response({**item, 'versions': versions})

    def create(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        with engine_connection() as conn:
            item = _run(
                prompt_ops.create_prompt, conn, data, _username(request),
                change_reason=str(data.get('change_reason') or ''),
            )
            conn.commit()
        mirror_event(
            request,
            action='netops.prompt.create',
            title=f"创建 Prompt {item.get('code')}",
            summary=str(item.get('name') or ''),
            resource_type='ai_prompt',
            resource_id=str(item.get('id') or ''),
            resource_name=str(item.get('name') or ''),
        )
        return Response(item, status=201)

    def update(self, request, pk=None):
        data = request.data if isinstance(request.data, dict) else {}
        with engine_connection() as conn:
            item = _run(
                prompt_ops.update_prompt, conn, pk, data, _username(request),
                change_reason=str(data.get('change_reason') or ''),
            )
            if not item:
                raise NotFound('Prompt 不存在。')
            conn.commit()
        mirror_event(
            request,
            action='netops.prompt.update',
            title=f"更新 Prompt {item.get('code')}",
            summary=f"版本 {item.get('version')}",
            resource_type='ai_prompt',
            resource_id=str(item.get('id') or ''),
            resource_name=str(item.get('name') or ''),
        )
        return Response(item)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    @action(detail=True, methods=['get'], url_path='versions')
    def versions(self, request, pk=None):
        with engine_connection() as conn:
            if not _run(prompt_ops.get_prompt, conn, pk):
                raise NotFound('Prompt 不存在。')
            items = _run(prompt_ops.list_versions, conn, pk)
        return Response({'items': items, 'total': len(items)})

    @action(detail=True, methods=['post'], url_path='publish')
    def publish(self, request, pk=None):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            version = int(data.get('version'))
        except (TypeError, ValueError):
            raise ValidationError('version 必须是整数')
        with engine_connection() as conn:
            item = _run(
                prompt_ops.publish_version, conn, pk, version, _username(request),
                change_reason=str(data.get('change_reason') or ''),
            )
            if not item:
                raise NotFound('Prompt 或指定版本不存在。')
            conn.commit()
        mirror_event(
            request,
            action='netops.prompt.publish',
            title=f"发布 Prompt {item.get('code')} 版本 {version}",
            summary=f"当前版本 {item.get('version')}",
            resource_type='ai_prompt',
            resource_id=str(item.get('id') or ''),
            resource_name=str(item.get('name') or ''),
            metadata={'restored_from_version': version},
        )
        return Response(item)

    @action(detail=True, methods=['post'], url_path='copy')
    def copy(self, request, pk=None):
        data = request.data if isinstance(request.data, dict) else {}
        with engine_connection() as conn:
            item = _run(
                prompt_ops.copy_prompt, conn, pk, data, _username(request),
                change_reason=str(data.get('change_reason') or ''),
            )
            if not item:
                raise NotFound('Prompt 不存在。')
            conn.commit()
        mirror_event(
            request,
            action='netops.prompt.copy',
            title=f"复制 Prompt {item.get('code')}",
            summary=str(item.get('name') or ''),
            resource_type='ai_prompt',
            resource_id=str(item.get('id') or ''),
            resource_name=str(item.get('name') or ''),
            metadata={'source_prompt_id': str(pk)},
        )
        return Response(item, status=201)

    @action(detail=True, methods=['get'], url_path='versions/compare')
    def compare(self, request, pk=None):
        with engine_connection() as conn:
            if not _run(prompt_ops.get_prompt, conn, pk):
                raise NotFound('Prompt 不存在。')
            payload = _run(
                prompt_ops.compare_versions, conn, pk,
                request.query_params.get('left_version'),
                request.query_params.get('right_version'),
            )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='audit')
    def audit(self, request, pk=None):
        with engine_connection() as conn:
            if not _run(prompt_ops.get_prompt, conn, pk):
                raise NotFound('Prompt 不存在。')
            items = _run(
                prompt_ops.list_audit, conn, pk,
                request.query_params.get('limit') or 50,
            )
        return Response({'items': items, 'total': len(items)})

    @action(detail=False, methods=['post'], url_path='seed')
    def seed(self, request):
        with engine_connection() as conn:
            inserted = _run(prompt_ops.seed_prompts, conn)
            conn.commit()
        mirror_event(
            request,
            action='netops.prompt.seed',
            title='补齐内置 Prompt',
            summary=f'新增 {inserted} 条',
            resource_type='ai_prompt',
            metadata={'inserted': inserted},
        )
        return Response({'inserted': inserted})
