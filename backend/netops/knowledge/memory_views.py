"""AI 运维记忆库接口。

读取与写入都按当前账号租户收敛；写入只镜像 id、类型与标题等元数据，
不把记忆正文写入事件墙。引擎负责密钥与凭据材料拦截。
"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import memory_ops


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class AiMemoryListView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.view',)
    required_write_permissions = ('aiops.chat.analyze',)

    def get_permissions(self):
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            self.required_permissions = self.required_write_permissions
        return super().get_permissions()

    def get(self, request):
        payload = _run(
            memory_ops.list_memories, self.netops_user(), request.query_params
        )
        return Response(payload)

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        item = _run(memory_ops.create_memory, self.netops_user(), data)
        mirror_event(
            request,
            action='netops.ai.memory.create',
            title=f"新增运维记忆 {item.get('title') or ''}",
            summary=str(item.get('memory_type') or ''),
            resource_type='ai_memory',
            resource_id=str(item.get('id') or ''),
            metadata={'entity_key': item.get('entity_key')},
        )
        return Response(item, status=201)


class AiMemoryReinforceView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.analyze',)

    def post(self, request, memory_id):
        payload = _run(memory_ops.reinforce_memory, self.netops_user(), memory_id)
        mirror_event(
            request,
            action='netops.ai.memory.reinforce',
            title=f"强化运维记忆 {memory_id}",
            resource_type='ai_memory',
            resource_id=memory_id,
        )
        return Response(payload)


class AiMemoryDetailView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.analyze',)

    def delete(self, request, memory_id):
        payload = _run(memory_ops.delete_memory, self.netops_user(), memory_id)
        mirror_event(
            request,
            action='netops.ai.memory.delete',
            title=f"删除运维记忆 {memory_id}",
            summary=str(payload.get('status') or ''),
            resource_type='ai_memory',
            resource_id=memory_id,
        )
        return Response(payload)
