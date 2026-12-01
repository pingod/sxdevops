"""AI 助手对话、流式输出、澄清追问与反馈。

对话与消息由引擎会话服务持久化；回答走引擎的本地/已配置模型路由。
未配置对话模型或 API Key 时由引擎返回本地降级结果，不会自动调用外部模型。
"""
from __future__ import annotations

import asyncio
import json
import logging
import queue
import threading
import uuid
from datetime import datetime, timezone
from asgiref.sync import async_to_sync

from netops.core.db import engine_connection

from .services import _text

logger = logging.getLogger(__name__)

FEEDBACK_RATINGS = {'positive', 'negative'}
FEEDBACK_REASONS = {
    'incorrect', 'outdated', 'unsafe', 'unclear', 'missing_citation', 'other',
}
MAX_FEEDBACK_COMMENT = 2000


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


def get_status():
    from .ai_config import get_ai_status

    return get_ai_status()


def list_models():
    from .ai_config import chat_models

    return chat_models()


def _model_for_request(model_id, conversation=None):
    """Validate an explicitly selected model; fall back to the conversation's choice."""

    selected = _text(model_id, 'model_id', 128)
    if not selected and isinstance(conversation, dict):
        selected = str(conversation.get('selected_model_id') or '').strip()
    if not selected:
        return None, None
    with engine_connection() as conn:
        row = conn.execute(
            """SELECT m.id, m.model_code, p.id AS provider_id
               FROM ai_model m JOIN ai_provider p ON p.id = m.provider_id
               WHERE m.id = ? AND m.enabled = 1 AND p.enabled = 1 AND m.model_type = 'chat'
               LIMIT 1""",
            (selected,),
        ).fetchone()
    if not row:
        raise ValueError('所选对话模型不存在或未启用')
    return str(row['id']), str(row['provider_id'])


def _clarification_response(value):
    if value in (None, '', {}):
        return None
    if not isinstance(value, dict):
        raise ValueError('clarification_response 必须是对象')
    action = str(value.get('action') or '').strip().lower()
    result = {}
    if action == 'cancel':
        result['action'] = 'cancel'
    else:
        values = value.get('values')
        if not isinstance(values, dict) or not values:
            raise ValueError('澄清回复必须提供 values 或 action=cancel')
        clean = {}
        for key, item in list(values.items())[:12]:
            name = _text(key, 'clarification field', 64, required=True)
            text = _text(item, f'clarification values.{name}', 1000)
            if text:
                clean[name] = text
        if not clean:
            raise ValueError('澄清回复不能为空')
        result['values'] = clean
    for key in ('state_id', 'revision'):
        if value.get(key) not in (None, ''):
            result[key] = value.get(key)
    return result


def _context_for_request(conversation_id, user):
    if not conversation_id:
        return None
    return get_conversation(conversation_id, user)


def _apply_clarification_state(conversation_id, user, tenant_id, user_id, base_revision,
                               pending_existed, clarification, response):
    if not conversation_id:
        return
    try:
        if isinstance(clarification, dict) and clarification.get('required'):
            _conversations().set_clarification_state(
                conversation_id=conversation_id,
                tenant_id=tenant_id,
                user_id=user_id,
                state=clarification,
                expected_revision=int(base_revision) if base_revision is not None else None,
            )
        elif pending_existed or response is not None:
            _conversations().clear_clarification_state(
                conversation_id=conversation_id,
                tenant_id=tenant_id,
                user_id=user_id,
                expected_revision=int(base_revision) if base_revision is not None else None,
            )
    except (LookupError, ValueError, RuntimeError):
        logger.warning('AI clarification state update skipped', exc_info=True)


def set_model(conversation_id, data, user):
    data = data if isinstance(data, dict) else {}
    model_id = _text(data.get('model_id'), 'model_id', 128)
    if model_id:
        with engine_connection() as conn:
            row = conn.execute(
                'SELECT id FROM ai_model WHERE id = ? AND enabled = 1 AND model_type = \'chat\' LIMIT 1',
                (model_id,),
            ).fetchone()
        if not row:
            raise ValueError('所选对话模型不存在或未启用')
    return _conversations().set_conversation_model(
        conversation_id=conversation_id,
        tenant_id=_tenant(user),
        user_id=_user_id(user),
        model_id=model_id,
        locked=bool(data.get('locked', True)),
    )


def _unavailable_answer(status):
    if not status.get('enabled'):
        return (
            'AI 模型默认关闭：当前不会调用任何外部模型。'
            '如需启用智能问答，请先在“模型配置”中完成 Provider 安全评估与 API Key 配置，'
            '开启 AI_ENABLED / EXTERNAL_AI_ENABLED，并显式启用对话模型。'
        )
    if not status.get('chat_ready'):
        return (
            '当前没有已启用的对话模型，智能问答不会调用模型。'
            '请在“模型配置”中启用至少一个对话模型；未启用前可继续使用本地规则与只读数据功能。'
        )
    if not status.get('ready'):
        return (
            'AI 尚未就绪：' + str(status.get('message') or '缺少可用模型或 API Key。')
            + ' 在完成配置前，智能问答不会调用外部模型。'
        )
    return ''


def _local_result(answer, status):
    return {
        'answer': answer,
        'intent': 'general_qa',
        'facts_retrieved': False,
        'citations': [],
        'clarification': None,
        'execution_mode': 'local_disabled',
        'external_egress': False,
        'input_tokens': 0,
        'output_tokens': 0,
        'token_source': 'local_zero',
        'model_unavailable_reason': status.get('message'),
    }


def _local_stream(answer, status):
    def events():
        payload = {
            'intent': 'general_qa',
            'facts_retrieved': False,
            'citations': [],
            'clarification': None,
            'execution_mode': 'local_disabled',
            'external_egress': False,
            'input_tokens': 0,
            'output_tokens': 0,
            'token_source': 'local_zero',
            'model_unavailable_reason': status.get('message'),
        }
        yield f"event: meta\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        yield f"event: token\ndata: {json.dumps({'content': answer}, ensure_ascii=False)}\n\n"
        done = {
            'status': 'completed', 'execution_mode': 'local_disabled',
            'external_egress': False, 'input_tokens': 0, 'output_tokens': 0,
            'token_source': 'local_zero',
        }
        yield f"event: done\ndata: {json.dumps(done, ensure_ascii=False)}\n\n"

    return events()


def chat(data, user):
    data = data if isinstance(data, dict) else {}
    message = _text(data.get('message'), 'message', 8000, required=True)
    conversation_id = _text(data.get('conversation_id'), 'conversation_id', 128) or None
    tenant_id = _tenant(user)
    user_id = _user_id(user)
    context = _context_for_request(conversation_id, user)
    conversation = (context or {}).get('conversation') or {}
    status = get_status()
    unavailable = _unavailable_answer(status)
    model_id, _provider_id = (None, None) if unavailable else _model_for_request(
        data.get('model_id'), conversation
    )
    pending = conversation.get('pending_clarification') if conversation else None
    pending_existed = bool(isinstance(pending, dict) and pending.get('required'))
    base_revision = conversation.get('clarification_state_version')
    response = _clarification_response(data.get('clarification_response'))
    history = None
    if conversation_id:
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
    if unavailable:
        result = _local_result(unavailable, status)
        if conversation_id:
            try:
                _conversations().append_message(
                    conversation_id=conversation_id,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    role='assistant',
                    content=unavailable,
                    execution_mode='local_disabled',
                    external_egress=False,
                    input_tokens=0,
                    output_tokens=0,
                    token_source='local_zero',
                )
            except (LookupError, ValueError):
                logger.warning('AI disabled answer persistence skipped', exc_info=True)
        return result
    result = async_to_sync(_assistant().chat)(
        message,
        history=history,
        user_id=user_id,
        tenant_id=tenant_id,
        roles=[str(user.get('role'))] if user.get('role') else [],
        model_id=model_id,
        model_selection_source='conversation' if model_id else 'default',
        context={'conversation_id': conversation_id} if conversation_id else {},
        pending_clarification=pending,
        clarification_response=response,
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
                token_source=result.get('token_source'),
            )
        except (LookupError, ValueError):
            logger.warning('AI assistant message persistence skipped', exc_info=True)
        _apply_clarification_state(
            conversation_id, user, tenant_id, user_id, base_revision,
            pending_existed, result.get('clarification'), response,
        )
    return result


def _parse_sse(chunk, state):
    for block in str(chunk or '').split('\n\n'):
        event = ''
        data_lines = []
        for line in block.splitlines():
            if line.startswith('event:'):
                event = line[6:].strip()
            elif line.startswith('data:'):
                data_lines.append(line[5:].strip())
        if not event or not data_lines:
            continue
        try:
            payload = json.loads('\n'.join(data_lines))
        except (TypeError, ValueError):
            continue
        if event == 'token':
            state['parts'].append(str(payload.get('content') or ''))
        elif event == 'citation':
            citation = payload.get('citation')
            if isinstance(citation, dict):
                key = json.dumps(citation, ensure_ascii=False, sort_keys=True)
                if key not in state['citation_keys']:
                    state['citation_keys'].add(key)
                    state['citations'].append(citation)
        elif event == 'meta':
            state['meta'].update(payload)
            for citation in payload.get('citations') or []:
                if isinstance(citation, dict):
                    key = json.dumps(citation, ensure_ascii=False, sort_keys=True)
                    if key not in state['citation_keys']:
                        state['citation_keys'].add(key)
                        state['citations'].append(citation)
        elif event == 'done':
            state['done'].update(payload)
        elif event == 'error':
            state['error'] = payload


def _stream_error(payload):
    data = {
        'code': (payload or {}).get('code') or 'AI_STREAM_UNAVAILABLE',
        'message': (payload or {}).get('message') or '模型服务暂时不可用，请稍后重试。',
        'retryable': bool((payload or {}).get('retryable', True)),
    }
    return f"event: error\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _persist_stream(conversation_id, user, tenant_id, user_id, model_id, base_revision,
                    pending_existed, response, state):
    if not conversation_id:
        return
    answer = ''.join(state['parts']).strip()
    meta = state['meta']
    done = state['done']
    if answer:
        try:
            _conversations().append_message(
                conversation_id=conversation_id,
                tenant_id=tenant_id,
                user_id=user_id,
                role='assistant',
                content=answer,
                citations=state['citations'],
                requested_model_id=meta.get('requested_model_id') or model_id,
                actual_model_id=done.get('model_id') or meta.get('model_id'),
                provider_id=done.get('provider_id') or meta.get('provider_id'),
                route_reason=done.get('route_reason') or meta.get('route_reason'),
                fallback_used=bool(done.get('fallback_used') or meta.get('fallback_used')),
                execution_mode=done.get('execution_mode') or meta.get('execution_mode'),
                external_egress=done.get('external_egress', meta.get('external_egress')),
                input_tokens=done.get('input_tokens', meta.get('input_tokens')),
                output_tokens=done.get('output_tokens', meta.get('output_tokens')),
                latency_ms=done.get('latency_ms'),
                token_source=done.get('token_source') or meta.get('token_source'),
            )
        except (LookupError, ValueError):
            logger.warning('AI stream message persistence skipped', exc_info=True)
    _apply_clarification_state(
        conversation_id, user, tenant_id, user_id, base_revision,
        pending_existed, meta.get('clarification'), response,
    )


def stream_chat(data, user):
    """Start one SSE stream; the returned generator persists the final answer."""

    data = data if isinstance(data, dict) else {}
    message = _text(data.get('message'), 'message', 8000, required=True)
    conversation_id = _text(data.get('conversation_id'), 'conversation_id', 128) or None
    tenant_id = _tenant(user)
    user_id = _user_id(user)
    context = _context_for_request(conversation_id, user)
    conversation = (context or {}).get('conversation') or {}
    status = get_status()
    unavailable = _unavailable_answer(status)
    model_id, _provider_id = (None, None) if unavailable else _model_for_request(
        data.get('model_id'), conversation
    )
    pending = conversation.get('pending_clarification') if conversation else None
    pending_existed = bool(isinstance(pending, dict) and pending.get('required'))
    base_revision = conversation.get('clarification_state_version')
    response = _clarification_response(data.get('clarification_response'))
    history = None
    if conversation_id:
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
    stream_id = f'sse_{uuid.uuid4().hex}'
    if unavailable:
        if conversation_id:
            try:
                _conversations().append_message(
                    conversation_id=conversation_id,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    role='assistant',
                    content=unavailable,
                    execution_mode='local_disabled',
                    external_egress=False,
                    input_tokens=0,
                    output_tokens=0,
                    token_source='local_zero',
                )
            except (LookupError, ValueError):
                logger.warning('AI disabled stream answer persistence skipped', exc_info=True)
        return {
            'conversation_id': conversation_id,
            'stream_id': stream_id,
            'model_id': None,
            'events': _local_stream(unavailable, status),
        }
    state = {
        'parts': [], 'citations': [], 'citation_keys': set(),
        'meta': {}, 'done': {}, 'error': None, 'finalized': False,
    }
    events = queue.Queue(maxsize=512)
    closed = threading.Event()

    def put_event(item):
        while not closed.is_set():
            try:
                events.put(item, timeout=0.5)
                return True
            except queue.Full:
                continue
        return False

    def producer():
        async def consume():
            generator = _assistant().chat_stream(
                message,
                history=history,
                user_id=user_id,
                tenant_id=tenant_id,
                roles=[str(user.get('role'))] if user.get('role') else [],
                model_id=model_id,
                model_selection_source='conversation' if model_id else 'default',
                context={'conversation_id': conversation_id} if conversation_id else {},
                stream_id=stream_id,
                request_id=f'req_{uuid.uuid4().hex[:20]}',
                pending_clarification=pending,
                clarification_response=response,
            )
            try:
                async for chunk in generator:
                    if closed.is_set() or not put_event(('chunk', chunk)):
                        break
            finally:
                try:
                    await generator.aclose()
                except Exception:  # noqa: BLE001 - 关闭生成器失败不影响已发送事件
                    pass

        try:
            asyncio.run(consume())
        except Exception:  # noqa: BLE001 - 通过 SSE 返回统一错误
            logger.exception('AI stream producer failed')
            put_event(('error', {'message': '模型服务暂时不可用，请稍后重试。', 'code': 'AI_STREAM_UNAVAILABLE', 'retryable': True}))
        finally:
            put_event(('end', None))

    worker = threading.Thread(target=producer, name='netops-ai-stream', daemon=True)
    worker.start()

    def iterator():
        try:
            while True:
                kind, payload = events.get()
                if kind == 'end':
                    break
                if kind == 'error':
                    state['error'] = payload
                    yield _stream_error(payload)
                    break
                yield payload
                _parse_sse(payload, state)
        finally:
            closed.set()
            if not state['finalized']:
                state['finalized'] = True
                try:
                    _persist_stream(
                        conversation_id, user, tenant_id, user_id, model_id,
                        base_revision, pending_existed, response, state,
                    )
                except Exception:  # noqa: BLE001 - 持久化失败不阻断已发送的回答
                    logger.exception('AI stream persistence failed')

    return {
        'conversation_id': conversation_id,
        'stream_id': stream_id,
        'model_id': model_id,
        'events': iterator(),
    }


def list_feedback(conversation_id, user):
    context = get_conversation(conversation_id, user)
    owner = _conversation_owner(conversation_id)
    with engine_connection() as conn:
        rows = conn.execute(
            """SELECT id, conversation_id, message_id, rating, reasons_json,
                      comment_safe, created_at
               FROM ai_conversation_feedback
               WHERE tenant_id = ? AND conversation_id = ? AND user_id_opaque = ?
               ORDER BY created_at DESC, id DESC LIMIT 200""",
            (_tenant(user), conversation_id, owner),
        ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        try:
            item['reasons'] = json.loads(item.pop('reasons_json') or '[]')
        except (TypeError, ValueError):
            item['reasons'] = []
        items.append(item)
    return {'items': items, 'total': len(items), 'conversation': context.get('conversation')}


def _conversation_owner(conversation_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT user_id_opaque FROM ai_conversations WHERE id = ? LIMIT 1',
            (conversation_id,),
        ).fetchone()
    if not row:
        raise LookupError('对话不存在')
    return str(row['user_id_opaque'])


def submit_feedback(conversation_id, data, user):
    data = data if isinstance(data, dict) else {}
    message_id = _text(data.get('message_id'), 'message_id', 128, required=True)
    rating = _text(data.get('rating'), 'rating', 16, required=True).lower()
    if rating not in FEEDBACK_RATINGS:
        raise ValueError('rating 仅支持 positive / negative')
    reasons = data.get('reasons') or []
    if not isinstance(reasons, list):
        raise ValueError('reasons 必须是数组')
    clean_reasons = []
    for item in reasons[:5]:
        reason = _text(item, 'reasons', 32).lower()
        if reason and reason not in FEEDBACK_REASONS:
            raise ValueError('reasons 包含不支持的取值')
        if reason and reason not in clean_reasons:
            clean_reasons.append(reason)
    comment = _text(data.get('comment'), 'comment', MAX_FEEDBACK_COMMENT)
    if rating == 'negative' and not (clean_reasons or comment):
        raise ValueError('负反馈请至少选择一个原因或填写备注')
    if comment:
        try:
            from netops.engine.ai.security.sanitizer import redact_secrets

            comment, _ = redact_secrets(comment)
        except Exception:  # noqa: BLE001 - 脱敏失败时仍保留长度受限的备注
            pass
    get_conversation(conversation_id, user)
    with engine_connection() as conn:
        message = conn.execute(
            'SELECT role FROM ai_messages WHERE id = ? AND conversation_id = ? LIMIT 1',
            (message_id, conversation_id),
        ).fetchone()
    if message is None or str(message['role']) != 'assistant':
        raise ValueError('只能对当前对话中的助手消息提交反馈')
    tenant_id = _tenant(user)
    owner = _conversation_owner(conversation_id)
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    feedback_id = f'fb_{uuid.uuid4().hex[:20]}'
    with engine_connection() as conn:
        conn.execute(
            """INSERT INTO ai_conversation_feedback
               (id, tenant_id, conversation_id, message_id, user_id_opaque,
                rating, reasons_json, comment_safe, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (tenant_id, conversation_id, message_id, user_id_opaque)
               DO UPDATE SET rating = EXCLUDED.rating,
                             reasons_json = EXCLUDED.reasons_json,
                             comment_safe = EXCLUDED.comment_safe,
                             created_at = EXCLUDED.created_at""",
            (
                feedback_id, tenant_id, conversation_id, message_id, owner,
                rating, json.dumps(clean_reasons, ensure_ascii=False), comment, now,
            ),
        )
        conn.commit()
        row = conn.execute(
            """SELECT id, conversation_id, message_id, rating, reasons_json,
                      comment_safe, created_at
               FROM ai_conversation_feedback
               WHERE tenant_id = ? AND conversation_id = ? AND message_id = ? AND user_id_opaque = ?
               LIMIT 1""",
            (tenant_id, conversation_id, message_id, owner),
        ).fetchone()
    item = dict(row)
    item['reasons'] = json.loads(item.pop('reasons_json') or '[]')
    return item