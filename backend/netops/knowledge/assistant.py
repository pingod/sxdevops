"""AI 助手对话（首期非流式）。

对话与消息由引擎会话服务持久化；回答走引擎的本地/已配置模型路由。
未配置对话模型时由引擎返回本地降级结果，不会自动调用外部模型。
"""
from __future__ import annotations

from asgiref.sync import async_to_sync

from .services import _text


def _conversations():
    from netops.engine.ai.services import conversation_service

    return conversation_service


def _assistant():
    from netops.engine.ai.services.assistant import ai_assistant_service

    return ai_assistant_service


def _tenant(user):
    from netops.engine.core.tenant_policy import tenant_id_for_write

    return tenant_id_for_write(user=user)


def _user_id(user):
    return str(user.get('username') or user.get('id') or 'user')


def _page(value, field, default, minimum, maximum):
    try:
        number = int(value if value not in (None, '') else default)
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数') from None
    if number < minimum or number > maximum:
        raise ValueError(f'{field} 必须在 {minimum}–{maximum} 之间')
    return number


def list_conversations(params, user):
    params = params if isinstance(params, dict) else {}
    return _conversations().list_conversations(
        tenant_id=_tenant(user),
        user_id=_user_id(user),
        page=_page(params.get('page'), 'page', 1, 1, 10000),
        page_size=_page(params.get('page_size'), 'page_size', 20, 1, 50),
        include_archived=bool(params.get('include_archived')),
        search=_text(params.get('search'), 'search', 200),
    )


def create_conversation(data, user):
    data = data if isinstance(data, dict) else {}
    return _conversations().create_conversation(
        tenant_id=_tenant(user),
        user_id=_user_id(user),
        title=_text(data.get('title'), 'title', 200) or None,
        selected_model_id=_text(data.get('model_id'), 'model_id', 128) or None,
    )


def get_conversation(conversation_id, user):
    return _conversations().get_context(
        conversation_id=conversation_id,
        tenant_id=_tenant(user),
        user_id=_user_id(user),
    )


def rename_conversation(conversation_id, data, user):
    data = data if isinstance(data, dict) else {}
    title = _text(data.get('title'), 'title', 200, required=True)
    return _conversations().rename_conversation(
        conversation_id=conversation_id,
        tenant_id=_tenant(user),
        user_id=_user_id(user),
        title=title,
    )


def archive_conversation(conversation_id, data, user):
    data = data if isinstance(data, dict) else {}
    return _conversations().archive_conversation(
        conversation_id=conversation_id,
        tenant_id=_tenant(user),
        user_id=_user_id(user),
        archived=bool(data.get('archived', True)),
    )


def delete_conversation(conversation_id, user):
    return _conversations().delete_conversation(
        conversation_id=conversation_id,
        tenant_id=_tenant(user),
        user_id=_user_id(user),
    )


def chat(data, user):
    data = data if isinstance(data, dict) else {}
    message = _text(data.get('message'), 'message', 8000, required=True)
    conversation_id = _text(data.get('conversation_id'), 'conversation_id', 128) or None
    model_id = _text(data.get('model_id'), 'model_id', 128) or None
    tenant_id = _tenant(user)
    user_id = _user_id(user)
    history = None
    if conversation_id:
        context = get_conversation(conversation_id, user)
        history = [
            {'role': item.get('role'), 'content': item.get('content')}
            for item in context.get('messages') or []
            if item.get('role') in {'user', 'assistant'} and item.get('content')
        ]
        _conversations().append_message(
            conversation_id=conversation_id,
            tenant_id=tenant_id,
            user_id=user_id,
            role='user',
            content=message,
            requested_model_id=model_id,
        )
    result = async_to_sync(_assistant().chat)(
        message,
        history=history,
        user_id=user_id,
        tenant_id=tenant_id,
        roles=[str(user.get('role'))] if user.get('role') else [],
        context={'conversation_id': conversation_id} if conversation_id else {},
    )
    if conversation_id:
        try:
            _conversations().append_message(
                conversation_id=conversation_id,
                tenant_id=tenant_id,
                user_id=user_id,
                role='assistant',
                content=str(result.get('answer') or ''),
                citations=result.get('citations') or [],
                requested_model_id=result.get('requested_model_id') or model_id,
                actual_model_id=result.get('model_id'),
                provider_id=result.get('provider_id'),
                route_reason=result.get('route_reason'),
                fallback_used=bool(result.get('fallback_used')),
                execution_mode=result.get('execution_mode'),
                external_egress=result.get('external_egress'),
                input_tokens=result.get('input_tokens'),
                output_tokens=result.get('output_tokens'),
                latency_ms=result.get('latency_ms'),
            )
        except (LookupError, ValueError):
            pass
    return result