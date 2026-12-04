"""AI Agent 智能诊断编排（适配层）。

对齐上游 ``/ai/agents``：列出已注册的只读诊断 Agent 与工具目录，运行多步
只读工具循环，按本人与租户读取执行轨迹，并允许取消运行中的任务。引擎
``ai.agents.runner.agent_runner`` 负责步数、工具调用数、整体超时与取消标记，
``ai.tools.registry.tool_registry`` 提供工具目录。

运行默认关闭：视图在 ``AI_ENABLED`` 未开启时直接拒绝，本适配层不触达任何
模型；轨迹与取消只读写 nexora 自己的 ``ai_agent_run`` / ``ai_agent_step``
等表，按租户与不透明用户标识收敛。
"""
from __future__ import annotations

import json

DEFAULT_AGENT = 'troubleshooting_agent'
DEFAULT_TENANT = 'tenant-default'
MAX_CODE = 64
MAX_QUESTION = 2000
MAX_RUN_ID = 128
DEFAULT_STEPS = 6
MIN_STEPS = 1
MAX_STEPS = 20
DEFAULT_TOOL_CALLS = 12
MIN_TOOL_CALLS = 1
MAX_TOOL_CALLS = 50
DEFAULT_TIMEOUT = 180
MIN_TIMEOUT = 5
MAX_TIMEOUT = 900
TERMINAL_STATUSES = (
    'finished', 'error', 'cancelled', 'timeout', 'budget_exceeded', 'step_limit',
)
AGENT_COLUMNS = (
    'id', 'code', 'name', 'description', 'allowed_tools', 'max_steps',
    'timeout', 'enabled', 'created_at', 'updated_at',
)
TRACE_RUN_COLUMNS = (
    'id', 'agent_id', 'question', 'status', 'started_at', 'finished_at',
    'final_result',
)
TRACE_STEP_COLUMNS = (
    'step_no', 'step_type', 'tool_name', 'tool_input', 'tool_output',
    'status', 'started_at', 'finished_at',
)
TOOL_FIELDS = (
    'name', 'display_name', 'description', 'category', 'risk_level',
    'read_only', 'require_confirmation', 'permission_code', 'timeout_seconds',
)
RUN_PERMISSIONS = frozenset({'ai.view', 'ai.assistant', 'ai.agent.use'})


def _text(value, field: str, max_length: int, required: bool = False) -> str:
    text = str(value or '').strip()
    if required and not text:
        raise ValueError(f'{field} 不能为空。')
    if len(text) > max_length:
        raise ValueError(f'{field} 不能超过 {max_length} 个字符。')
    return text


def _int(value, field: str, default: int, minimum: int, maximum: int) -> int:
    if value in (None, ''):
        return default
    if isinstance(value, bool):
        raise ValueError(f'{field} 必须是整数。')
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数。') from None
    if not minimum <= number <= maximum:
        raise ValueError(f'{field} 必须在 {minimum} 到 {maximum} 之间。')
    return number


def _user_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('username') or actor.get('id') or 'user')


def _tenant_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('tenant_id') or DEFAULT_TENANT)


def _row_dict(row) -> dict:
    if row is None:
        return {}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _json_value(value):
    if value in (None, ''):
        return None
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(str(value))
    except (TypeError, ValueError):
        return None


def _allowed_tools(value) -> list[str]:
    parsed = _json_value(value)
    if not isinstance(parsed, list):
        return []
    return [str(item).strip() for item in parsed if str(item or '').strip()]


def _project_agent(row) -> dict:
    item = _row_dict(row)
    return {
        'id': str(item.get('id') or ''),
        'code': str(item.get('code') or ''),
        'name': str(item.get('name') or ''),
        'description': str(item.get('description') or ''),
        'allowed_tools': _allowed_tools(item.get('allowed_tools')),
        'max_steps': int(item.get('max_steps') or DEFAULT_STEPS),
        'timeout': int(item.get('timeout') or DEFAULT_TIMEOUT),
        'enabled': bool(item.get('enabled')),
        'created_at': str(item.get('created_at') or ''),
        'updated_at': str(item.get('updated_at') or ''),
    }


def _project_tool(tool) -> dict:
    item = tool if isinstance(tool, dict) else {}
    return {field: item.get(field) for field in TOOL_FIELDS}


def _owner_opaque(user) -> str:
    from netops.engine.ai.security.tokenization import opaque_user_id

    return opaque_user_id(
        _user_id(user), tenant_id=_tenant_id(user), task_id='agent-owner',
    )


def list_agents(conn) -> dict:
    """已注册 Agent 目录；不返回系统提示词。"""
    rows = conn.execute(
        f"SELECT {', '.join(AGENT_COLUMNS)} FROM ai_agent "
        'ORDER BY enabled DESC, name ASC, code ASC'
    ).fetchall()
    items = [_project_agent(row) for row in rows]
    return {'items': items, 'total': len(items)}


def list_tools() -> dict:
    """只读工具目录（不含输入 schema，避免响应过大）。"""
    from netops.engine.ai.tools.registry import tool_registry

    items = [_project_tool(tool) for tool in tool_registry.list_tools()]
    return {'items': items, 'total': len(items)}


def run_agent(user, data) -> dict:
    """运行一次多步只读诊断；异常与结果由引擎负责。"""
    payload = data if isinstance(data, dict) else {}
    agent_code = _text(payload.get('agent_code'), 'agent_code', MAX_CODE)
    question = _text(payload.get('question'), 'question', MAX_QUESTION, required=True)
    max_steps = _int(payload.get('max_steps'), 'max_steps', DEFAULT_STEPS, MIN_STEPS, MAX_STEPS)
    max_tool_calls = _int(
        payload.get('max_tool_calls'), 'max_tool_calls',
        DEFAULT_TOOL_CALLS, MIN_TOOL_CALLS, MAX_TOOL_CALLS,
    )
    timeout_seconds = _int(
        payload.get('timeout_seconds'), 'timeout_seconds',
        DEFAULT_TIMEOUT, MIN_TIMEOUT, MAX_TIMEOUT,
    )

    from netops.engine.ai.agents.runner import AgentNotFoundError
    from netops.engine.ai.agents.runner import agent_runner
    from netops.knowledge.ai_analysis_ops import _run_async

    coroutine = agent_runner.run(
        agent_code=agent_code or DEFAULT_AGENT,
        question=question,
        max_steps=max_steps,
        max_tool_calls=max_tool_calls,
        timeout_seconds=timeout_seconds,
        user_id=_user_id(user),
        tenant_id=_tenant_id(user),
        permissions=set(RUN_PERMISSIONS),
    )
    try:
        result = _run_async(coroutine)
    except AgentNotFoundError as exc:
        raise LookupError(str(exc)) from exc
    return result if isinstance(result, dict) else {}


def _load_run(conn, user, run_id) -> dict:
    run_id = _text(run_id, 'run_id', MAX_RUN_ID, required=True)
    row = conn.execute(
        f"SELECT {', '.join(TRACE_RUN_COLUMNS)} FROM ai_agent_run "
        'WHERE id = ? AND tenant_id = ? AND user_id_opaque = ?',
        (run_id, _tenant_id(user), _owner_opaque(user)),
    ).fetchone()
    run = _row_dict(row)
    if not run:
        raise LookupError('Agent 运行记录不存在。')
    return run


def get_trace(conn, user, run_id) -> dict:
    """按本人与租户读取一次运行的步骤、工具调用与证据。"""
    run = _load_run(conn, user, run_id)
    run_id = str(run.get('id') or '')
    step_rows = conn.execute(
        f"SELECT {', '.join(TRACE_STEP_COLUMNS)} FROM ai_agent_step "
        'WHERE run_id = ? ORDER BY step_no ASC',
        (run_id,),
    ).fetchall()
    steps = []
    for row in step_rows:
        step = _row_dict(row)
        steps.append({
            'step_no': int(step.get('step_no') or 0),
            'step_type': str(step.get('step_type') or ''),
            'tool_name': str(step.get('tool_name') or ''),
            'tool_input': _json_value(step.get('tool_input')),
            'tool_output': _json_value(step.get('tool_output')),
            'status': str(step.get('status') or ''),
            'started_at': str(step.get('started_at') or ''),
            'finished_at': str(step.get('finished_at') or ''),
        })

    tool_calls = []
    evidence = []
    try:
        call_rows = conn.execute(
            'SELECT id, step_no, tool_name, status, policy_decision, source, freshness '
            'FROM ai_tool_calls WHERE task_id = ? AND tenant_id = ? AND user_id_opaque = ? '
            'ORDER BY step_no ASC, id ASC',
            (run_id, _tenant_id(user), _owner_opaque(user)),
        ).fetchall()
        tool_calls = [
            {
                'id': str(_row_dict(row).get('id') or ''),
                'step_no': int(_row_dict(row).get('step_no') or 0),
                'tool_name': str(_row_dict(row).get('tool_name') or ''),
                'status': str(_row_dict(row).get('status') or ''),
                'policy_decision': str(_row_dict(row).get('policy_decision') or ''),
                'source': str(_row_dict(row).get('source') or ''),
                'freshness': str(_row_dict(row).get('freshness') or ''),
            }
            for row in call_rows
        ]
    except Exception:  # noqa: BLE001 - 旧库缺少附加投影时保留基础轨迹
        tool_calls = []
    try:
        evidence_rows = conn.execute(
            'SELECT id, tool_call_id, source_type, source_id, citation, confidence, collected_at '
            'FROM ai_evidence WHERE task_id = ? AND tenant_id = ? AND user_id_opaque = ? '
            'ORDER BY collected_at ASC, id ASC',
            (run_id, _tenant_id(user), _owner_opaque(user)),
        ).fetchall()
        evidence = [
            {
                'id': str(_row_dict(row).get('id') or ''),
                'tool_call_id': str(_row_dict(row).get('tool_call_id') or ''),
                'source_type': str(_row_dict(row).get('source_type') or ''),
                'source_id': str(_row_dict(row).get('source_id') or ''),
                'citation': str(_row_dict(row).get('citation') or ''),
                'confidence': _row_dict(row).get('confidence'),
                'collected_at': str(_row_dict(row).get('collected_at') or ''),
            }
            for row in evidence_rows
        ]
    except Exception:  # noqa: BLE001 - 旧库缺少附加投影时保留基础轨迹
        evidence = []

    return {
        'run_id': run_id,
        'agent_id': str(run.get('agent_id') or ''),
        'question': str(run.get('question') or ''),
        'status': str(run.get('status') or ''),
        'started_at': str(run.get('started_at') or ''),
        'finished_at': str(run.get('finished_at') or ''),
        'final_result': run.get('final_result') or '',
        'steps': steps,
        'tool_calls': tool_calls,
        'evidence': evidence,
    }


def cancel_run(conn, user, run_id) -> dict:
    """请求取消本人运行中的 Agent；终态不再写库。"""
    run = _load_run(conn, user, run_id)
    status = str(run.get('status') or '')
    run_id = str(run.get('id') or '')
    if status in TERMINAL_STATUSES:
        return {'run_id': run_id, 'status': status, 'cancel_requested': False}
    conn.execute(
        'UPDATE ai_agent_run SET cancel_requested = 1 '
        'WHERE id = ? AND tenant_id = ? AND user_id_opaque = ?',
        (run_id, _tenant_id(user), _owner_opaque(user)),
    )
    return {'run_id': run_id, 'status': 'cancelling', 'cancel_requested': True}
