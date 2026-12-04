"""AI 场景模型路由（适配层）。

直接读写引擎 ``ai_model_route``：按场景指定主模型、回退模型、优先级与
数据分级，供 ``ai.gateway.router`` 在对话、命令解释、配置 Diff、告警分析
与变更方案等场景解析模型。表为全局配置（与上游一致），不含租户列。
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

MAX_SCENE = 64
MAX_MODEL_ID = 128
MIN_PRIORITY = 1
MAX_PRIORITY = 100
DEFAULT_PRIORITY = 10
DEFAULT_CLASSIFICATION = 'PUBLIC'
CLASSIFICATIONS = ('PUBLIC', 'INTERNAL', 'CONFIDENTIAL')
SCENE_PATTERN = re.compile(r'^[a-z0-9_:-]+$')
SUGGESTED_SCENES = (
    'chat',
    'command_explain',
    'config_explain',
    'config_diff',
    'alarm_analysis',
    'change_plan',
    'natural_query',
    'agent',
    'model_health_probe',
    'provider_test',
)
ROUTE_COLUMNS = (
    'r.id', 'r.scene', 'r.model_id', 'm.model_code AS model_code',
    'COALESCE(m.display_name, m.name) AS model_name', 'r.fallback_model_id',
    'fm.model_code AS fallback_model_code',
    'COALESCE(fm.display_name, fm.name) AS fallback_model_name',
    'r.enabled', 'r.priority', 'r.data_classification', 'r.created_at', 'r.updated_at',
)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value, field: str, max_length: int, required: bool = False) -> str:
    text = str(value or '').strip()
    if required and not text:
        raise ValueError(f'{field} 不能为空。')
    if len(text) > max_length:
        raise ValueError(f'{field} 不能超过 {max_length} 个字符。')
    return text


def normalize_scene(value) -> str:
    scene = _text(value, 'scene', MAX_SCENE, required=True).lower()
    if not SCENE_PATTERN.match(scene):
        raise ValueError('scene 只能包含小写字母、数字、下划线、冒号或连字符。')
    return scene


def _model_id(value, field: str, required: bool = False) -> str:
    return _text(value, field, MAX_MODEL_ID, required=required)


def _priority(value) -> int:
    if value in (None, ''):
        return DEFAULT_PRIORITY
    if isinstance(value, bool):
        raise ValueError('priority 必须是整数。')
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError('priority 必须是整数。') from None
    if not MIN_PRIORITY <= number <= MAX_PRIORITY:
        raise ValueError(f'priority 必须在 {MIN_PRIORITY} 到 {MAX_PRIORITY} 之间。')
    return number


def normalize_classification(value) -> str:
    text = _text(value, 'data_classification', 32).upper() or DEFAULT_CLASSIFICATION
    if text not in CLASSIFICATIONS:
        raise ValueError('data_classification 仅支持 PUBLIC / INTERNAL / CONFIDENTIAL。')
    return text


def _bool(value, default: bool = True) -> bool:
    if value in (None, ''):
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ('1', 'true', 'yes', 'on'):
        return True
    if text in ('0', 'false', 'no', 'off'):
        return False
    raise ValueError('enabled 必须是布尔值。')


def _project(row) -> dict:
    item = row if isinstance(row, dict) else {}
    return {
        'id': str(item.get('id') or ''),
        'scene': str(item.get('scene') or ''),
        'model_id': str(item.get('model_id') or ''),
        'model_code': str(item.get('model_code') or ''),
        'model_name': str(item.get('model_name') or ''),
        'fallback_model_id': str(item.get('fallback_model_id') or ''),
        'fallback_model_code': str(item.get('fallback_model_code') or ''),
        'fallback_model_name': str(item.get('fallback_model_name') or ''),
        'enabled': bool(item.get('enabled')),
        'priority': int(item.get('priority') or DEFAULT_PRIORITY),
        'data_classification': str(item.get('data_classification') or DEFAULT_CLASSIFICATION),
        'created_at': str(item.get('created_at') or ''),
        'updated_at': str(item.get('updated_at') or ''),
    }


def list_routes(conn) -> dict:
    rows = conn.execute(
        f"SELECT {', '.join(ROUTE_COLUMNS)} FROM ai_model_route r "
        'LEFT JOIN ai_model m ON m.id = r.model_id '
        'LEFT JOIN ai_model fm ON fm.id = r.fallback_model_id '
        'ORDER BY r.scene ASC, r.priority DESC, r.updated_at DESC'
    ).fetchall()
    items = [_project(dict(row)) for row in rows]
    return {'items': items, 'total': len(items)}


def route_options(conn) -> dict:
    model_rows = conn.execute(
        'SELECT m.id, m.name, m.model_code, m.display_name, m.model_type, m.enabled, '
        'p.name AS provider_name, p.provider_type '
        'FROM ai_model m LEFT JOIN ai_provider p ON p.id = m.provider_id '
        'ORDER BY m.priority DESC, m.name ASC'
    ).fetchall()
    models = [
        {
            'id': str(dict(row).get('id') or ''),
            'name': str(dict(row).get('display_name') or dict(row).get('name') or ''),
            'code': str(dict(row).get('model_code') or ''),
            'model_type': str(dict(row).get('model_type') or 'chat'),
            'enabled': bool(dict(row).get('enabled')),
            'provider_name': str(dict(row).get('provider_name') or ''),
            'provider_type': str(dict(row).get('provider_type') or ''),
        }
        for row in model_rows
    ]
    route_rows = conn.execute(
        'SELECT DISTINCT scene FROM ai_model_route ORDER BY scene ASC'
    ).fetchall()
    scenes = list(SUGGESTED_SCENES)
    for row in route_rows:
        scene = str(dict(row).get('scene') or '')
        if scene and scene not in scenes:
            scenes.append(scene)
    return {
        'scenes': scenes,
        'models': models,
        'classifications': list(CLASSIFICATIONS),
    }


def _require_enabled(conn, model_id: str, field: str) -> None:
    row = conn.execute(
        'SELECT id, enabled FROM ai_model WHERE id = ?', (model_id,),
    ).fetchone()
    if not row or not dict(row).get('enabled'):
        raise ValueError(f'{field} 不存在或未启用。')


def _load_route(conn, scene: str) -> dict:
    row = conn.execute(
        f"SELECT {', '.join(ROUTE_COLUMNS)} FROM ai_model_route r "
        'LEFT JOIN ai_model m ON m.id = r.model_id '
        'LEFT JOIN ai_model fm ON fm.id = r.fallback_model_id '
        'WHERE r.scene = ? LIMIT 1',
        (scene,),
    ).fetchone()
    return _project(dict(row)) if row else {}


def upsert_route(conn, user, data) -> dict:
    payload = data if isinstance(data, dict) else {}
    scene = normalize_scene(payload.get('scene'))
    model_id = _model_id(payload.get('model_id'), 'model_id', required=True)
    fallback_id = _model_id(payload.get('fallback_model_id'), 'fallback_model_id')
    if fallback_id and fallback_id == model_id:
        raise ValueError('fallback_model_id 不能与主模型相同。')
    priority = _priority(payload.get('priority'))
    classification = normalize_classification(payload.get('data_classification'))
    enabled = _bool(payload.get('enabled'), default=True)

    _require_enabled(conn, model_id, '主模型')
    if fallback_id:
        _require_enabled(conn, fallback_id, '回退模型')

    now = _now()
    existing = conn.execute(
        'SELECT id FROM ai_model_route WHERE scene = ?', (scene,),
    ).fetchone()
    if existing:
        route_id = str(dict(existing).get('id') or '')
        conn.execute(
            'UPDATE ai_model_route SET model_id = ?, fallback_model_id = ?, enabled = ?, '
            'priority = ?, data_classification = ?, updated_at = ? WHERE scene = ?',
            (model_id, fallback_id or None, int(enabled), priority, classification, now, scene),
        )
    else:
        route_id = f'route_{uuid.uuid4().hex[:12]}'
        conn.execute(
            'INSERT INTO ai_model_route '
            '(id, scene, model_id, fallback_model_id, enabled, priority, data_classification, created_at, updated_at) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (
                route_id, scene, model_id, fallback_id or None, int(enabled),
                priority, classification, now, now,
            ),
        )
    route = _load_route(conn, scene)
    if not route:
        route = {
            'id': route_id, 'scene': scene, 'model_id': model_id,
            'fallback_model_id': fallback_id, 'enabled': enabled,
            'priority': priority, 'data_classification': classification,
            'created_at': now, 'updated_at': now,
        }
    return route


def delete_route(conn, scene) -> dict:
    scene = normalize_scene(scene)
    cursor = conn.execute('DELETE FROM ai_model_route WHERE scene = ?', (scene,))
    if not int(getattr(cursor, 'rowcount', 0) or 0):
        raise LookupError('场景路由不存在。')
    return {'scene': scene, 'status': 'deleted'}
