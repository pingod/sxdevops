"""AI Prompt 中心的只读/写入适配层。

引擎侧 ``netops.engine.ai.prompts.manager`` 只有 seed 与按场景读取，没有
CRUD；这里用参数化 SQL 直接维护 ``ai_prompt`` 与 ``ai_prompt_version``：
每次内容变更都追加一条版本记录，当前版本号单调递增，发布旧版本会以
``restored_from_version`` 标记来源。所有写入由视图层在事务内提交。
"""
from __future__ import annotations

import difflib
import json
import re
import uuid
from datetime import datetime, timezone

PROMPT_COLUMNS = (
    'id', 'code', 'name', 'scene', 'vendor', 'platform', 'system_prompt',
    'user_prompt_template', 'output_schema', 'temperature', 'max_tokens',
    'version', 'enabled', 'created_by', 'created_at', 'updated_at',
)
VERSION_COLUMNS = (
    'id', 'prompt_id', 'version', 'system_prompt', 'user_prompt_template',
    'output_schema', 'temperature', 'max_tokens', 'created_by', 'created_at',
    'change_reason', 'change_type', 'restored_from_version',
)
CODE_PATTERN = re.compile(r'^[A-Z][A-Z0-9_]{1,63}$')
MAX_CODE = 64
MAX_NAME = 128
MAX_SCENE = 64
MAX_VENDOR = 64
MAX_PLATFORM = 64
MAX_SYSTEM_PROMPT = 20000
MAX_USER_PROMPT = 20000
MAX_SCHEMA = 20000
MAX_REASON = 500
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 200
MAX_AUDIT_ROWS = 100
MAX_COMPARE_LINES = 600
COMPARE_FIELDS = (
    'system_prompt', 'user_prompt_template', 'output_schema',
    'temperature', 'max_tokens',
)


def _text(value, field, limit, *, required=False):
    text = str(value or '').strip()
    if not text:
        if required:
            raise ValueError(f'{field} 不能为空')
        return ''
    if len(text) > limit:
        raise ValueError(f'{field} 长度不能超过 {limit} 字符')
    return text


def _number(value, field, default, minimum, maximum, *, integer=False):
    raw = value if value not in (None, '') else default
    try:
        number = int(raw) if integer else float(raw)
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是{"整数" if integer else "数字"}') from None
    if number < minimum or number > maximum:
        raise ValueError(f'{field} 必须在 {minimum}–{maximum} 之间')
    return number


def _flag(value, default=True):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _schema_text(value):
    text = _text(value, 'output_schema', MAX_SCHEMA) or '{}'
    try:
        parsed = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise ValueError('output_schema 必须是合法 JSON') from exc
    if not isinstance(parsed, dict):
        raise ValueError('output_schema 必须是 JSON 对象')
    return json.dumps(parsed, ensure_ascii=False)


def normalize_filters(params):
    params = params or {}
    scene = _text(params.get('scene'), 'scene', MAX_SCENE)
    keyword = _text(params.get('keyword') or params.get('search'), 'keyword', 128)
    enabled_raw = str(params.get('enabled') or '').strip().lower()
    enabled = None
    if enabled_raw in {'1', 'true', 'yes', 'on'}:
        enabled = True
    elif enabled_raw in {'0', 'false', 'no', 'off'}:
        enabled = False
    try:
        page = int(params.get('page') or 1)
    except (TypeError, ValueError):
        raise ValueError('page 必须是整数') from None
    try:
        page_size = int(params.get('page_size') or params.get('limit') or DEFAULT_PAGE_SIZE)
    except (TypeError, ValueError):
        raise ValueError('page_size 必须是整数') from None
    return {
        'scene': scene,
        'keyword': keyword,
        'enabled': enabled,
        'page': max(page, 1),
        'page_size': max(1, min(page_size, MAX_PAGE_SIZE)),
    }


def normalize_payload(data, *, partial=False):
    """收敛写入字段；``partial`` 时只保留提交的键。"""
    data = data if isinstance(data, dict) else {}
    payload = {}
    if not partial or 'code' in data:
        code = _text(data.get('code'), 'code', MAX_CODE, required=not partial)
        if code and not CODE_PATTERN.match(code):
            raise ValueError('code 须以大写字母开头，仅含大写字母、数字与下划线')
        payload['code'] = code
    for field, limit, required in (
        ('name', MAX_NAME, True),
        ('scene', MAX_SCENE, True),
        ('vendor', MAX_VENDOR, False),
        ('platform', MAX_PLATFORM, False),
        ('system_prompt', MAX_SYSTEM_PROMPT, True),
        ('user_prompt_template', MAX_USER_PROMPT, True),
    ):
        if not partial or field in data:
            payload[field] = _text(data.get(field), field, limit, required=required)
    if not partial or 'vendor' in data:
        payload['vendor'] = payload.get('vendor') or 'all'
    if not partial or 'platform' in data:
        payload['platform'] = payload.get('platform') or 'all'
    if not partial or 'output_schema' in data:
        payload['output_schema'] = _schema_text(data.get('output_schema'))
    if not partial or 'temperature' in data:
        payload['temperature'] = _number(
            data.get('temperature'), 'temperature', 0.2, 0.0, 2.0,
        )
    if not partial or 'max_tokens' in data:
        payload['max_tokens'] = _number(
            data.get('max_tokens'), 'max_tokens', 2048, 64, 32768, integer=True,
        )
    if not partial or 'enabled' in data:
        payload['enabled'] = _flag(data.get('enabled'), True)
    return payload


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _row_dict(row, columns):
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        data = {key: row[key] for key in row.keys()}
    else:
        data = dict(zip(columns, row))
    return {key: data.get(key) for key in columns if key in data}


def _public_prompt(item):
    if not item:
        return {}
    result = dict(item)
    result['enabled'] = bool(result.get('enabled'))
    result['temperature'] = float(result.get('temperature') or 0)
    result['max_tokens'] = int(result.get('max_tokens') or 0)
    result['version'] = int(result.get('version') or 0)
    return result


def _public_version(item):
    if not item:
        return {}
    result = dict(item)
    result['temperature'] = float(result.get('temperature') or 0)
    result['max_tokens'] = int(result.get('max_tokens') or 0)
    result['version'] = int(result.get('version') or 0)
    return result


def list_prompts(conn, filters):
    conditions = []
    params = []
    if filters.get('scene'):
        conditions.append('scene = ?')
        params.append(filters['scene'])
    if filters.get('enabled') is not None:
        conditions.append('enabled = ?')
        params.append(1 if filters['enabled'] else 0)
    if filters.get('keyword'):
        conditions.append(
            "(COALESCE(code, '') ILIKE ? OR COALESCE(name, '') ILIKE ? "
            "OR COALESCE(scene, '') ILIKE ?)"
        )
        like = f"%{filters['keyword']}%"
        params.extend([like, like, like])
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ''
    total_row = conn.execute(
        f'SELECT COUNT(*) AS cnt FROM ai_prompt{where}', params,
    ).fetchone()
    if total_row is None:
        total = 0
    elif hasattr(total_row, 'keys'):
        total = int(dict(total_row).get('cnt') or 0)
    else:
        total = int(total_row[0] or 0)
    offset = (filters['page'] - 1) * filters['page_size']
    rows = conn.execute(
        f"SELECT {', '.join(PROMPT_COLUMNS)} FROM ai_prompt{where} "
        'ORDER BY scene, code, id LIMIT ? OFFSET ?',
        params + [filters['page_size'], offset],
    ).fetchall()
    items = [_public_prompt(_row_dict(row, PROMPT_COLUMNS)) for row in rows]
    return {
        'items': items,
        'total': total,
        'page': filters['page'],
        'page_size': filters['page_size'],
        'total_pages': max(1, -(-total // filters['page_size'])),
    }


def get_prompt(conn, prompt_id):
    row = conn.execute(
        f"SELECT {', '.join(PROMPT_COLUMNS)} FROM ai_prompt WHERE id = ?",
        (str(prompt_id or ''),),
    ).fetchone()
    return _public_prompt(_row_dict(row, PROMPT_COLUMNS)) or None


def get_prompt_by_code(conn, code):
    row = conn.execute(
        f"SELECT {', '.join(PROMPT_COLUMNS)} FROM ai_prompt WHERE code = ?",
        (str(code or ''),),
    ).fetchone()
    return _public_prompt(_row_dict(row, PROMPT_COLUMNS)) or None


def list_versions(conn, prompt_id):
    rows = conn.execute(
        f"SELECT {', '.join(VERSION_COLUMNS)} FROM ai_prompt_version "
        'WHERE prompt_id = ? ORDER BY version DESC, created_at DESC LIMIT 100',
        (str(prompt_id or ''),),
    ).fetchall()
    return [_public_version(_row_dict(row, VERSION_COLUMNS)) for row in rows]


def _next_version(conn, prompt_id):
    row = conn.execute(
        'SELECT MAX(version) AS max_version FROM ai_prompt_version WHERE prompt_id = ?',
        (str(prompt_id),),
    ).fetchone()
    data = dict(row or {}) if hasattr(row, 'keys') else {'max_version': row[0] if row else 0}
    return int(data.get('max_version') or 0) + 1


def _insert_version(conn, prompt_id, version, payload, user, *, change_type='update',
                    change_reason='', restored_from=None):
    conn.execute(
        '''INSERT INTO ai_prompt_version
               (id, prompt_id, version, system_prompt, user_prompt_template,
                output_schema, temperature, max_tokens, created_by, created_at,
                change_reason, change_type, restored_from_version)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (
            f'pv_{uuid.uuid4().hex[:12]}', str(prompt_id), int(version),
            payload['system_prompt'], payload['user_prompt_template'],
            payload['output_schema'], payload['temperature'], payload['max_tokens'],
            str(user or ''), _now(), change_reason, change_type, restored_from,
        ),
    )


def create_prompt(conn, data, user, *, change_reason=''):
    payload = normalize_payload(data)
    if get_prompt_by_code(conn, payload['code']):
        raise ValueError(f"prompt code 已存在：{payload['code']}")
    prompt_id = f'prompt_{uuid.uuid4().hex[:12]}'
    now = _now()
    conn.execute(
        '''INSERT INTO ai_prompt
               (id, code, name, scene, vendor, platform, system_prompt,
                user_prompt_template, output_schema, temperature, max_tokens,
                version, enabled, created_by, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (
            prompt_id, payload['code'], payload['name'], payload['scene'],
            payload['vendor'], payload['platform'], payload['system_prompt'],
            payload['user_prompt_template'], payload['output_schema'],
            payload['temperature'], payload['max_tokens'], 1,
            1 if payload['enabled'] else 0, str(user or ''), now, now,
        ),
    )
    _insert_version(
        conn, prompt_id, 1, payload, user,
        change_type='create', change_reason=change_reason or '创建 Prompt',
    )
    return get_prompt(conn, prompt_id)


def update_prompt(conn, prompt_id, data, user, *, change_reason=''):
    current = get_prompt(conn, prompt_id)
    if not current:
        return None
    payload = normalize_payload(data, partial=True)
    merged = {**current, **payload}
    if 'code' in payload and payload['code'] != current['code']:
        raise ValueError('prompt code 创建后不可修改')
    version = _next_version(conn, prompt_id)
    conn.execute(
        '''UPDATE ai_prompt SET name = ?, scene = ?, vendor = ?, platform = ?,
               system_prompt = ?, user_prompt_template = ?, output_schema = ?,
               temperature = ?, max_tokens = ?, version = ?, enabled = ?, updated_at = ?
           WHERE id = ?''',
        (
            merged['name'], merged['scene'], merged['vendor'], merged['platform'],
            merged['system_prompt'], merged['user_prompt_template'],
            merged['output_schema'], merged['temperature'], merged['max_tokens'],
            version, 1 if merged['enabled'] else 0, _now(), str(prompt_id),
        ),
    )
    _insert_version(
        conn, prompt_id, version, merged, user,
        change_type='update', change_reason=change_reason or '更新 Prompt',
    )
    return get_prompt(conn, prompt_id)


def publish_version(conn, prompt_id, version, user, *, change_reason=''):
    current = get_prompt(conn, prompt_id)
    if not current:
        return None
    row = conn.execute(
        f"SELECT {', '.join(VERSION_COLUMNS)} FROM ai_prompt_version "
        'WHERE prompt_id = ? AND version = ?',
        (str(prompt_id), int(version)),
    ).fetchone()
    source = _public_version(_row_dict(row, VERSION_COLUMNS))
    if not source:
        return None
    next_version = _next_version(conn, prompt_id)
    conn.execute(
        '''UPDATE ai_prompt SET system_prompt = ?, user_prompt_template = ?,
               output_schema = ?, temperature = ?, max_tokens = ?,
               version = ?, updated_at = ?
           WHERE id = ?''',
        (
            source['system_prompt'], source['user_prompt_template'],
            source['output_schema'], source['temperature'], source['max_tokens'],
            next_version, _now(), str(prompt_id),
        ),
    )
    _insert_version(
        conn, prompt_id, next_version, source, user,
        change_type='publish', change_reason=change_reason or f'发布版本 {version}',
        restored_from=int(version),
    )
    return get_prompt(conn, prompt_id)


def copy_prompt(conn, prompt_id, data, user, *, change_reason=''):
    """以现有 Prompt 的当前内容复制出一条新 Prompt（v1）。"""
    source = get_prompt(conn, prompt_id)
    if not source:
        return None
    data = data if isinstance(data, dict) else {}
    code = _text(data.get('code'), 'code', MAX_CODE, required=True)
    if not CODE_PATTERN.match(code):
        raise ValueError('code 须以大写字母开头，仅含大写字母、数字与下划线')
    if get_prompt_by_code(conn, code):
        raise FileExistsError(f'prompt code 已存在：{code}')
    name = _text(data.get('name'), 'name', MAX_NAME) or f"{source.get('name') or code} (Copy)"
    payload = normalize_payload({
        'code': code,
        'name': name,
        'scene': source.get('scene'),
        'vendor': source.get('vendor') or 'all',
        'platform': source.get('platform') or 'all',
        'system_prompt': source.get('system_prompt'),
        'user_prompt_template': source.get('user_prompt_template'),
        'output_schema': source.get('output_schema') or '{}',
        'temperature': source.get('temperature'),
        'max_tokens': source.get('max_tokens'),
        'enabled': True,
    })
    new_id = f'prompt_{uuid.uuid4().hex[:12]}'
    now = _now()
    conn.execute(
        '''INSERT INTO ai_prompt
               (id, code, name, scene, vendor, platform, system_prompt,
                user_prompt_template, output_schema, temperature, max_tokens,
                version, enabled, created_by, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?, ?)''',
        (
            new_id, payload['code'], payload['name'], payload['scene'],
            payload['vendor'], payload['platform'], payload['system_prompt'],
            payload['user_prompt_template'], payload['output_schema'],
            payload['temperature'], payload['max_tokens'],
            str(user or ''), now, now,
        ),
    )
    _insert_version(
        conn, new_id, 1, payload, user,
        change_type='copy',
        change_reason=change_reason or f"复制自 {source.get('code') or prompt_id}",
    )
    return get_prompt(conn, new_id)


def _version_number(value, field):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数') from None
    if number < 1:
        raise ValueError(f'{field} 必须大于 0')
    return number


def compare_versions(conn, prompt_id, left_version, right_version):
    """对比两个版本的内容字段，返回有界 unified diff。"""
    left_version = _version_number(left_version, 'left_version')
    right_version = _version_number(right_version, 'right_version')
    rows = conn.execute(
        f"SELECT {', '.join(VERSION_COLUMNS)} FROM ai_prompt_version "
        'WHERE prompt_id = ? AND version IN (?, ?)',
        (str(prompt_id or ''), left_version, right_version),
    ).fetchall()
    items = {}
    for row in rows:
        item = _public_version(_row_dict(row, VERSION_COLUMNS))
        items[int(item.get('version') or 0)] = item
    left = items.get(left_version)
    right = items.get(right_version)
    if not left or not right:
        raise LookupError('版本不存在')
    changed_fields = [
        field for field in COMPARE_FIELDS if left.get(field) != right.get(field)
    ]
    diff = {}
    for field in COMPARE_FIELDS[:3]:
        if left.get(field) == right.get(field):
            continue
        diff[field] = list(difflib.unified_diff(
            str(left.get(field) or '').splitlines(),
            str(right.get(field) or '').splitlines(),
            fromfile=f'v{left_version}',
            tofile=f'v{right_version}',
            lineterm='',
        ))[:MAX_COMPARE_LINES]
    return {
        'prompt_id': str(prompt_id or ''),
        'left': left,
        'right': right,
        'changed_fields': changed_fields,
        'diff': diff,
    }


def seed_prompts(conn):
    """补齐内置 Prompt（幂等），返回新增数量。"""
    from netops.engine.ai.prompts.manager import SEED_PROMPTS

    now = _now()
    inserted = 0
    for item in SEED_PROMPTS:
        if get_prompt_by_code(conn, item['code']):
            continue
        payload = {
            'system_prompt': item['system_prompt'],
            'user_prompt_template': item['user_prompt_template'],
            'output_schema': item.get('output_schema') or '{}',
            'temperature': float(item.get('temperature', 0.2)),
            'max_tokens': int(item.get('max_tokens', 2048)),
        }
        prompt_id = f'prompt_{uuid.uuid4().hex[:12]}'
        conn.execute(
            '''INSERT INTO ai_prompt
                   (id, code, name, scene, vendor, platform, system_prompt,
                    user_prompt_template, output_schema, temperature, max_tokens,
                    version, enabled, created_by, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, 'system', ?, ?)''',
            (
                prompt_id, item['code'], item['name'], item['scene'],
                item.get('vendor', 'all'), item.get('platform', 'all'),
                payload['system_prompt'], payload['user_prompt_template'],
                payload['output_schema'], payload['temperature'],
                payload['max_tokens'], now, now,
            ),
        )
        _insert_version(
            conn, prompt_id, 1, payload, 'system',
            change_type='create', change_reason='内置 Prompt 初始化',
        )
        inserted += 1
    return inserted


def list_audit(conn, prompt_id, limit=50):
    rows = conn.execute(
        '''SELECT id, event_type, severity, status, actor_username, summary,
                  created_at
             FROM audit_events
            WHERE target_type = 'ai_prompt' AND target_id = ?
            ORDER BY created_at DESC LIMIT ?''',
        (str(prompt_id or ''), max(1, min(int(limit or 50), MAX_AUDIT_ROWS))),
    ).fetchall()
    columns = (
        'id', 'event_type', 'severity', 'status', 'actor_username', 'summary',
        'created_at',
    )
    return [_row_dict(row, columns) for row in rows]
