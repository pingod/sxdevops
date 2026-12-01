"""AI Provider 与模型配置。

模型与外部 Provider 默认关闭：新建 Provider、新建模型都写入 ``enabled=0``，
只有完成安全评估并显式启用后才允许参与路由。API Key 只以引擎加密格式落库，
列表接口仅返回掩码与是否已配置，绝不回传密文。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from netops.core.db import engine_connection

from .services import _flag, _int_value, _text

PROVIDER_ENABLED_VALUES = {0, 1}
MODEL_TYPES = {'chat', 'embedding'}
DATA_REGIONS = {'unknown', 'cn', 'global', 'on_premise'}
DATA_CLASSIFICATIONS = {'PUBLIC', 'INTERNAL', 'CONFIDENTIAL'}
MAX_PROVIDERS = 100
MAX_MODELS = 500
MAX_TAGS = 20
PROVIDER_PUBLIC_FIELDS = (
    'id', 'name', 'provider_type', 'base_url', 'api_key_masked', 'timeout',
    'max_retries', 'proxy_url', 'enabled', 'created_by', 'created_at',
    'updated_at', 'health_status', 'data_region', 'allowed_data_classification',
    'no_training_confirmed', 'retention_days', 'data_processing_agreement_ref',
    'agreement_reviewed_at', 'approved_endpoint_patterns_json', 'disabled_reason',
)
MODEL_PUBLIC_FIELDS = (
    'id', 'provider_id', 'name', 'model_code', 'model_type', 'thinking_supported',
    'tool_call_supported', 'json_supported', 'context_length', 'max_output_tokens',
    'default_temperature', 'default_max_tokens', 'enabled', 'is_default',
    'priority', 'created_at', 'updated_at', 'stream_supported', 'display_name',
    'cost_input_per_1k', 'cost_output_per_1k', 'health_status',
)


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _tenant(user):
    return str(user.get('tenant_id') or '')


def _safe_json(value, default):
    if isinstance(value, (dict, list)):
        return value
    try:
        parsed = json.loads(value or '')
    except (TypeError, ValueError):
        return default
    return parsed


def _provider_types():
    from netops.engine.ai.providers.registry import ADAPTER_REGISTRY

    return sorted(ADAPTER_REGISTRY)


def _provider_type(value):
    provider_type = _text(value, 'provider_type', 64, required=True).lower().replace('-', '_')
    if provider_type not in _provider_types():
        raise ValueError(f'不支持的 Provider 类型：{provider_type}')
    return provider_type


def _local_provider(provider_type):
    return str(provider_type or '').lower() in {'local', 'ollama'}


def _url(value, field, limit=500):
    text = _text(value, field, limit)
    if text and not (text.startswith('https://') or text.startswith('http://')):
        raise ValueError(f'{field} 仅支持 http:// 或 https:// 地址')
    return text or None


def _tags(value):
    if value in (None, ''):
        return {}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            raise ValueError('tags 必须是 JSON 对象') from None
    if not isinstance(value, dict):
        raise ValueError('tags 必须是 JSON 对象')
    if len(value) > MAX_TAGS:
        raise ValueError(f'tags 最多 {MAX_TAGS} 项')
    clean = {}
    for key, item in value.items():
        name = _text(key, 'tags key', 64)
        if not name:
            continue
        clean[name] = _text(item, f'tags.{name}', 256)
    return clean


def _encrypt_key(plaintext, provider_id):
    from netops.engine.ai.security.crypto import encrypt_api_key

    try:
        return encrypt_api_key(plaintext, provider_id=provider_id)
    except RuntimeError as exc:
        raise ValueError(
            '未配置凭据加密主密钥（CREDENTIAL_ENCRYPTION_KEY），无法保存 Provider API Key'
        ) from exc


def _mask_key(plaintext):
    from netops.engine.ai.security.crypto import mask_api_key

    return mask_api_key(plaintext)


def _provider_row(conn, provider_id):
    row = conn.execute(
        'SELECT *, (api_key_encrypted IS NOT NULL AND api_key_encrypted <> \'\') AS has_api_key '
        'FROM ai_provider WHERE id = ? LIMIT 1',
        (provider_id,),
    ).fetchone()
    return dict(row) if row else None


def _require_provider(conn, provider_id):
    provider = _provider_row(conn, provider_id)
    if not provider:
        raise LookupError('Provider 不存在')
    return provider


def _security_controls(conn, provider_id, tenant_id):
    row = conn.execute(
        'SELECT * FROM ai_provider_security_controls WHERE tenant_id = ? AND provider_id = ? LIMIT 1',
        (tenant_id, provider_id),
    ).fetchone()
    return dict(row) if row else None


def security_snapshot(provider, controls=None):
    """Return the recorded security assessment and the fields still missing."""

    controls = controls or {}
    external = not _local_provider(provider.get('provider_type'))
    region = str(provider.get('data_region') or 'unknown')
    classification = str(provider.get('allowed_data_classification') or '').upper()
    no_training = bool(provider.get('no_training_confirmed'))
    agreement_ref = str(provider.get('data_processing_agreement_ref') or '')
    reviewed_at = str(provider.get('agreement_reviewed_at') or '')
    patterns = _safe_json(provider.get('approved_endpoint_patterns_json'), [])
    missing = []
    if region == 'unknown':
        missing.append('data_region')
    if classification not in DATA_CLASSIFICATIONS:
        missing.append('allowed_data_classification')
    if not reviewed_at:
        missing.append('agreement_reviewed_at')
    if external and not no_training:
        missing.append('no_training_confirmed')
    if external and not agreement_ref:
        missing.append('data_processing_agreement_ref')
    if external and not patterns:
        missing.append('approved_endpoint_patterns')
    if controls.get('kill_switch'):
        missing.append('kill_switch')
    return {
        'provider_id': provider.get('id'),
        'provider_type': provider.get('provider_type'),
        'external': external,
        'data_region': region,
        'allowed_data_classification': classification,
        'no_training_confirmed': no_training,
        'retention_days': provider.get('retention_days'),
        'data_processing_agreement_ref': agreement_ref,
        'agreement_reviewed_at': reviewed_at,
        'approved_endpoint_patterns': patterns if isinstance(patterns, list) else [],
        'kill_switch': bool(controls.get('kill_switch')),
        'reason_code': controls.get('reason_code') or '',
        'complete': not missing,
        'missing': missing,
    }


def _public_provider(provider, controls=None):
    result = {
        key: provider.get(key)
        for key in PROVIDER_PUBLIC_FIELDS
        if key in provider
    }
    result['enabled'] = bool(provider.get('enabled'))
    result['has_api_key'] = bool(provider.get('has_api_key'))
    result['no_training_confirmed'] = bool(provider.get('no_training_confirmed'))
    result['approved_endpoint_patterns'] = _safe_json(
        provider.get('approved_endpoint_patterns_json'), []
    )
    result.pop('approved_endpoint_patterns_json', None)
    result['tags'] = _safe_json(provider.get('tags_json'), {})
    result.pop('tags_json', None)
    result['security'] = security_snapshot(provider, controls)
    return result


def _public_model(row):
    result = {key: row.get(key) for key in MODEL_PUBLIC_FIELDS if key in row}
    for key in ('thinking_supported', 'tool_call_supported', 'json_supported', 'enabled', 'is_default', 'stream_supported'):
        if key in result:
            result[key] = bool(result[key])
    return result


def list_providers(params=None, user=None):
    params = params if isinstance(params, dict) else {}
    user = user or {}
    search = _text(params.get('search'), 'search', 200).lower()
    enabled_filter = str(params.get('enabled') or 'all').lower()
    if enabled_filter not in {'all', 'enabled', 'disabled'}:
        raise ValueError('enabled 仅支持 all / enabled / disabled')
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT *, (api_key_encrypted IS NOT NULL AND api_key_encrypted <> \'\') AS has_api_key '
            'FROM ai_provider ORDER BY created_at ASC, id ASC LIMIT ?',
            (MAX_PROVIDERS,),
        ).fetchall()
        items = []
        for row in rows:
            provider = dict(row)
            if search and search not in f"{provider.get('name', '')} {provider.get('provider_type', '')} {provider.get('base_url') or ''}".lower():
                continue
            if enabled_filter == 'enabled' and not provider.get('enabled'):
                continue
            if enabled_filter == 'disabled' and provider.get('enabled'):
                continue
            controls = _security_controls(conn, provider['id'], _tenant(user))
            items.append(_public_provider(provider, controls))
    return {'items': items, 'total': len(items)}


def get_provider(provider_id, user=None):
    with engine_connection() as conn:
        provider = _require_provider(conn, provider_id)
        controls = _security_controls(conn, provider_id, _tenant(user or {}))
    return _public_provider(provider, controls)


def create_provider(data, user):
    data = data if isinstance(data, dict) else {}
    name = _text(data.get('name'), 'name', 128, required=True)
    provider_type = _provider_type(data.get('provider_type'))
    base_url = _url(data.get('base_url'), 'base_url')
    if not _local_provider(provider_type) and not base_url:
        raise ValueError('外部 Provider 必须提供 base_url')
    timeout = _int_value(data.get('timeout'), 'timeout', 30, 1, 600)
    max_retries = _int_value(data.get('max_retries'), 'max_retries', 3, 0, 10)
    proxy_url = _url(data.get('proxy_url'), 'proxy_url')
    provider_id = f'prov_{uuid.uuid4().hex[:20]}'
    api_key = _text(data.get('api_key'), 'api_key', 4096)
    encrypted = _encrypt_key(api_key, provider_id) if api_key else None
    masked = _mask_key(api_key) if api_key else None
    now = _now()
    with engine_connection() as conn:
        count = conn.execute('SELECT COUNT(*) AS total FROM ai_provider').fetchone()['total']
        if int(count or 0) >= MAX_PROVIDERS:
            raise ValueError(f'Provider 数量不能超过 {MAX_PROVIDERS}')
        conn.execute(
            """INSERT INTO ai_provider
               (id, name, provider_type, base_url, api_key_encrypted, api_key_masked,
                timeout, max_retries, proxy_url, enabled, created_by, created_at,
                updated_at, tags_json, data_region, allowed_data_classification,
                no_training_confirmed)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, 'unknown', 'PUBLIC', 0)""",
            (
                provider_id, name, provider_type, base_url, encrypted, masked,
                timeout, max_retries, proxy_url, str(user.get('username') or 'system'),
                now, now, json.dumps(_tags(data.get('tags')), ensure_ascii=False),
            ),
        )
        conn.commit()
        provider = _require_provider(conn, provider_id)
    result = _public_provider(provider)
    result['notice'] = 'Provider 默认关闭；请先完成安全评估，再配置模型并显式启用。'
    return result


def _activation_missing(provider, controls):
    missing = security_snapshot(provider, controls)['missing']
    if not _local_provider(provider.get('provider_type')) and not provider.get('has_api_key'):
        missing.append('api_key')
    return missing


def update_provider(provider_id, data, user):
    data = data if isinstance(data, dict) else {}
    with engine_connection() as conn:
        provider = _require_provider(conn, provider_id)
        controls = _security_controls(conn, provider_id, _tenant(user))
        updates = {}
        if 'name' in data:
            updates['name'] = _text(data.get('name'), 'name', 128, required=True)
        if 'provider_type' in data:
            updates['provider_type'] = _provider_type(data.get('provider_type'))
        if 'base_url' in data:
            updates['base_url'] = _url(data.get('base_url'), 'base_url')
        if 'proxy_url' in data:
            updates['proxy_url'] = _url(data.get('proxy_url'), 'proxy_url')
        if 'timeout' in data:
            updates['timeout'] = _int_value(data.get('timeout'), 'timeout', 30, 1, 600)
        if 'max_retries' in data:
            updates['max_retries'] = _int_value(data.get('max_retries'), 'max_retries', 3, 0, 10)
        if 'tags' in data:
            updates['tags_json'] = json.dumps(_tags(data.get('tags')), ensure_ascii=False)
        if data.get('clear_api_key'):
            updates['api_key_encrypted'] = None
            updates['api_key_masked'] = None
        elif 'api_key' in data:
            plaintext = _text(data.get('api_key'), 'api_key', 4096)
            updates['api_key_encrypted'] = _encrypt_key(plaintext, provider_id) if plaintext else None
            updates['api_key_masked'] = _mask_key(plaintext) if plaintext else None
        if 'enabled' in data:
            enabled = _flag(data.get('enabled'))
            candidate = dict(provider)
            candidate.update(updates)
            if 'api_key_encrypted' in updates:
                candidate['has_api_key'] = bool(updates.get('api_key_encrypted'))
            if enabled:
                missing = _activation_missing(candidate, controls)
                if missing:
                    raise ValueError(
                        '启用 Provider 前需要完成安全评估与密钥配置，缺少：' + '、'.join(missing)
                    )
            updates['enabled'] = 1 if enabled else 0
            if not enabled:
                updates['disabled_reason'] = _text(data.get('disabled_reason'), 'disabled_reason', 500) or None
        elif provider.get('enabled') and ('provider_type' in updates or 'base_url' in updates):
            candidate = dict(provider)
            candidate.update(updates)
            missing = _activation_missing(candidate, controls)
            if missing:
                raise ValueError(
                    '修改已启用 Provider 的类型或地址前需完成安全评估与密钥配置，缺少：' + '、'.join(missing)
                )
        if not updates:
            raise ValueError('没有可更新的字段')
        updates['updated_at'] = _now()
        assignments = ', '.join(f'{key} = ?' for key in updates)
        conn.execute(
            f'UPDATE ai_provider SET {assignments} WHERE id = ?',
            (*updates.values(), provider_id),
        )
        conn.commit()
        provider = _require_provider(conn, provider_id)
        controls = _security_controls(conn, provider_id, _tenant(user))
    return _public_provider(provider, controls)


def delete_provider(provider_id, user):
    with engine_connection() as conn:
        _require_provider(conn, provider_id)
        model_count = conn.execute(
            'SELECT COUNT(*) AS total FROM ai_model WHERE provider_id = ?', (provider_id,)
        ).fetchone()['total']
        if int(model_count or 0) > 0:
            raise ValueError(f'该 Provider 仍关联 {int(model_count)} 个模型，请先删除模型')
        conn.execute(
            'DELETE FROM ai_provider_security_controls WHERE provider_id = ?',
            (provider_id,),
        )
        conn.execute('DELETE FROM ai_provider WHERE id = ?', (provider_id,))
        conn.commit()
    return {'id': provider_id, 'deleted': True}


def save_security_evaluation(provider_id, data, user):
    data = data if isinstance(data, dict) else {}
    with engine_connection() as conn:
        provider = _require_provider(conn, provider_id)
        current = security_snapshot(provider, _security_controls(conn, provider_id, _tenant(user)))
        region = _text(data.get('data_region'), 'data_region', 32).lower() or current['data_region']
        if region not in DATA_REGIONS:
            raise ValueError('data_region 仅支持 unknown / cn / global / on_premise')
        classification = (
            _text(data.get('allowed_data_classification'), 'allowed_data_classification', 32).upper()
            or current['allowed_data_classification']
        )
        if classification not in DATA_CLASSIFICATIONS:
            raise ValueError('allowed_data_classification 仅支持 PUBLIC / INTERNAL / CONFIDENTIAL')
        no_training = (
            _flag(data.get('no_training_confirmed'))
            if 'no_training_confirmed' in data
            else current['no_training_confirmed']
        )
        agreement_ref = _text(
            data.get('data_processing_agreement_ref'),
            'data_processing_agreement_ref',
            512,
        ) or current['data_processing_agreement_ref']
        reviewed_at = _text(
            data.get('agreement_reviewed_at'), 'agreement_reviewed_at', 64
        ) or current['agreement_reviewed_at'] or _now()
        retention_days = data.get('retention_days', current.get('retention_days'))
        if retention_days in (None, ''):
            retention_days = None
        else:
            retention_days = _int_value(retention_days, 'retention_days', 0, 0, 3650)
        patterns = data.get('approved_endpoint_patterns', current['approved_endpoint_patterns'])
        if isinstance(patterns, str):
            try:
                patterns = json.loads(patterns)
            except ValueError:
                patterns = [patterns]
        if not isinstance(patterns, list):
            raise ValueError('approved_endpoint_patterns 必须是数组')
        clean_patterns = []
        for item in patterns[:20]:
            text = _text(item, 'approved_endpoint_patterns', 500)
            if text and text not in clean_patterns:
                clean_patterns.append(text)
        if not clean_patterns and provider.get('base_url'):
            clean_patterns = [provider['base_url']]
        kill_switch = _flag(data.get('kill_switch')) if 'kill_switch' in data else current['kill_switch']
        reason_code = _text(data.get('reason_code'), 'reason_code', 128) or current['reason_code']
        now = _now()
        conn.execute(
            """UPDATE ai_provider
               SET data_region = ?, allowed_data_classification = ?,
                   no_training_confirmed = ?, retention_days = ?,
                   data_processing_agreement_ref = ?, agreement_reviewed_at = ?,
                   approved_endpoint_patterns_json = ?, updated_at = ?
               WHERE id = ?""",
            (
                region, classification, 1 if no_training else 0, retention_days,
                agreement_ref, reviewed_at,
                json.dumps(clean_patterns, ensure_ascii=False), now, provider_id,
            ),
        )
        conn.execute(
            """INSERT INTO ai_provider_security_controls
               (id, tenant_id, provider_id, kill_switch, allowed_data_regions_json,
                allowed_classifications_json, reason_code, changed_by, changed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (tenant_id, provider_id) DO UPDATE SET
                   kill_switch = EXCLUDED.kill_switch,
                   allowed_data_regions_json = EXCLUDED.allowed_data_regions_json,
                   allowed_classifications_json = EXCLUDED.allowed_classifications_json,
                   reason_code = EXCLUDED.reason_code,
                   changed_by = EXCLUDED.changed_by,
                   changed_at = EXCLUDED.changed_at""",
            (
                f'sec_{uuid.uuid4().hex[:20]}', _tenant(user), provider_id,
                1 if kill_switch else 0,
                json.dumps([region], ensure_ascii=False),
                json.dumps([classification], ensure_ascii=False),
                reason_code, str(user.get('username') or 'system'), now,
            ),
        )
        conn.commit()
        provider = _require_provider(conn, provider_id)
        controls = _security_controls(conn, provider_id, _tenant(user))
    return {
        'provider_id': provider_id,
        'security': security_snapshot(provider, controls),
        'provider': _public_provider(provider, controls),
    }


def list_models(params=None, user=None):
    params = params if isinstance(params, dict) else {}
    provider_id = _text(params.get('provider_id'), 'provider_id', 128)
    model_type = _text(params.get('model_type'), 'model_type', 32).lower()
    if model_type and model_type not in MODEL_TYPES:
        raise ValueError('model_type 仅支持 chat / embedding')
    enabled_filter = str(params.get('enabled') or 'all').lower()
    if enabled_filter not in {'all', 'enabled', 'disabled'}:
        raise ValueError('enabled 仅支持 all / enabled / disabled')
    clauses = []
    values = []
    if provider_id:
        clauses.append('m.provider_id = ?')
        values.append(provider_id)
    if model_type:
        clauses.append('m.model_type = ?')
        values.append(model_type)
    if enabled_filter == 'enabled':
        clauses.append('m.enabled = 1')
    elif enabled_filter == 'disabled':
        clauses.append('m.enabled = 0')
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    with engine_connection() as conn:
        rows = conn.execute(
            f"""SELECT m.*, p.name AS provider_name, p.provider_type AS provider_type,
                       p.enabled AS provider_enabled,
                       (p.api_key_encrypted IS NOT NULL AND p.api_key_encrypted <> '') AS provider_has_key
                FROM ai_model m LEFT JOIN ai_provider p ON p.id = m.provider_id
                {where} ORDER BY m.model_type, m.is_default DESC, m.priority DESC, m.created_at
                LIMIT ?""",
            (*values, MAX_MODELS),
        ).fetchall()
    items = []
    for row in rows:
        item = _public_model(dict(row))
        item['provider_name'] = row.get('provider_name')
        item['provider_type'] = row.get('provider_type')
        item['provider_enabled'] = bool(row.get('provider_enabled'))
        items.append(item)
    return {'items': items, 'total': len(items)}


def _require_model(conn, model_id):
    row = conn.execute('SELECT * FROM ai_model WHERE id = ? LIMIT 1', (model_id,)).fetchone()
    if not row:
        raise LookupError('模型不存在')
    return dict(row)


def _model_code(value, required=False):
    code = _text(value, 'model_code', 128, required=required)
    if code and any(char.isspace() for char in code):
        raise ValueError('model_code 不能包含空白字符')
    return code


def create_model(data, user):
    data = data if isinstance(data, dict) else {}
    provider_id = _text(data.get('provider_id'), 'provider_id', 128, required=True)
    model_code = _model_code(data.get('model_code'), required=True)
    model_type = str(data.get('model_type') or 'chat').strip().lower()
    if model_type not in MODEL_TYPES:
        raise ValueError('model_type 仅支持 chat / embedding')
    name = _text(data.get('display_name'), 'display_name', 128) or _text(
        data.get('name'), 'name', 128
    ) or model_code
    with engine_connection() as conn:
        _require_provider(conn, provider_id)
        duplicate = conn.execute(
            'SELECT id FROM ai_model WHERE provider_id = ? AND model_code = ? LIMIT 1',
            (provider_id, model_code),
        ).fetchone()
        if duplicate:
            raise ValueError('该 Provider 下已存在相同 model_code 的模型')
        count = conn.execute('SELECT COUNT(*) AS total FROM ai_model').fetchone()['total']
        if int(count or 0) >= MAX_MODELS:
            raise ValueError(f'模型数量不能超过 {MAX_MODELS}')
        model_id = f'model_{uuid.uuid4().hex[:20]}'
        now = _now()
        conn.execute(
            """INSERT INTO ai_model
               (id, provider_id, name, model_code, model_type, thinking_supported,
                tool_call_supported, json_supported, context_length, max_output_tokens,
                default_temperature, default_max_tokens, enabled, is_default, priority,
                created_at, updated_at, stream_supported, display_name,
                cost_input_per_1k, cost_output_per_1k, health_status)
               VALUES (?, ?, ?, ?, ?, 0, 1, 1, 131072, 16384, 0.7, 4096, 0, 0, 10,
                       ?, ?, 1, ?, 0, 0, 'unknown')""",
            (model_id, provider_id, name, model_code, model_type, now, now, name),
        )
        conn.commit()
        row = _require_model(conn, model_id)
    result = _public_model(row)
    result['provider_name'] = _text(data.get('provider_name'), 'provider_name', 128) or None
    result['notice'] = '模型默认关闭；完成 Provider 安全评估后可显式启用。'
    return result


def update_model(model_id, data, user):
    data = data if isinstance(data, dict) else {}
    with engine_connection() as conn:
        model = _require_model(conn, model_id)
        provider = _require_provider(conn, model['provider_id'])
        updates = {}
        if 'model_code' in data:
            code = _model_code(data.get('model_code'), required=True)
            duplicate = conn.execute(
                'SELECT id FROM ai_model WHERE provider_id = ? AND model_code = ? AND id <> ? LIMIT 1',
                (model['provider_id'], code, model_id),
            ).fetchone()
            if duplicate:
                raise ValueError('该 Provider 下已存在相同 model_code 的模型')
            updates['model_code'] = code
        if 'display_name' in data:
            updates['display_name'] = _text(data.get('display_name'), 'display_name', 128) or None
            updates['name'] = updates['display_name'] or model['model_code']
        if 'model_type' in data:
            value = str(data.get('model_type') or '').strip().lower()
            if value not in MODEL_TYPES:
                raise ValueError('model_type 仅支持 chat / embedding')
            updates['model_type'] = value
        for field, minimum, maximum in (
            ('context_length', 1024, 2000000),
            ('max_output_tokens', 1, 200000),
            ('priority', 0, 1000),
            ('default_max_tokens', 1, 200000),
        ):
            if field in data:
                updates[field] = _int_value(data.get(field), field, model[field], minimum, maximum)
        if 'default_temperature' in data:
            try:
                temperature = float(data.get('default_temperature'))
            except (TypeError, ValueError):
                raise ValueError('default_temperature 必须是数字') from None
            if temperature < 0 or temperature > 2:
                raise ValueError('default_temperature 必须在 0–2 之间')
            updates['default_temperature'] = temperature
        for field in ('thinking_supported', 'tool_call_supported', 'json_supported', 'stream_supported'):
            if field in data:
                updates[field] = 1 if _flag(data.get(field)) else 0
        if 'enabled' in data:
            enabled = _flag(data.get('enabled'))
            if enabled:
                if not provider.get('enabled'):
                    raise ValueError('所属 Provider 尚未启用，请先完成安全评估并启用 Provider')
                missing = _activation_missing(provider, _security_controls(conn, provider['id'], _tenant(user)))
                if missing:
                    raise ValueError('Provider 安全评估未完成，缺少：' + '、'.join(missing))
            updates['enabled'] = 1 if enabled else 0
            if not enabled:
                updates['is_default'] = 0
        if 'is_default' in data:
            is_default = _flag(data.get('is_default'))
            if is_default:
                if not _flag(data.get('enabled', model.get('enabled'))):
                    raise ValueError('只有已启用的模型才能设为默认模型')
                conn.execute(
                    "UPDATE ai_model SET is_default = 0 WHERE model_type = ?",
                    (updates.get('model_type', model['model_type']),),
                )
            updates['is_default'] = 1 if is_default else 0
        if not updates:
            raise ValueError('没有可更新的字段')
        updates['updated_at'] = _now()
        assignments = ', '.join(f'{key} = ?' for key in updates)
        conn.execute(
            f'UPDATE ai_model SET {assignments} WHERE id = ?',
            (*updates.values(), model_id),
        )
        conn.commit()
        row = _require_model(conn, model_id)
    return _public_model(row)


def delete_model(model_id, user):
    with engine_connection() as conn:
        _require_model(conn, model_id)
        conn.execute('DELETE FROM ai_model WHERE id = ?', (model_id,))
        conn.commit()
    return {'id': model_id, 'deleted': True}


def chat_models(user=None):
    """Enabled chat models whose Provider is also enabled (selection list)."""

    with engine_connection() as conn:
        rows = conn.execute(
            """SELECT m.id, m.name, m.display_name, m.model_code, m.provider_id,
                      m.is_default, m.priority, m.context_length,
                      p.name AS provider_name, p.provider_type,
                      (p.api_key_encrypted IS NOT NULL AND p.api_key_encrypted <> '') AS provider_has_key
               FROM ai_model m JOIN ai_provider p ON p.id = m.provider_id
               WHERE m.model_type = 'chat' AND m.enabled = 1 AND p.enabled = 1
               ORDER BY m.is_default DESC, m.priority DESC, m.model_code""",
        ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item['is_default'] = bool(item.get('is_default'))
        item['provider_has_key'] = bool(item.get('provider_has_key'))
        items.append(item)
    return {'items': items, 'total': len(items), 'default_model_id': next((item['id'] for item in items if item['is_default']), None)}


def get_ai_status():
    """Runtime readiness without decrypting or returning any Provider key."""

    from netops.engine.core.config import settings

    enabled = bool(getattr(settings, 'AI_ENABLED', False))
    external_enabled = bool(getattr(settings, 'EXTERNAL_AI_ENABLED', False))
    with engine_connection() as conn:
        providers = conn.execute(
            """SELECT COUNT(*) AS total,
                      COALESCE(SUM(CASE WHEN enabled = 1 THEN 1 ELSE 0 END), 0) AS enabled_count,
                      COALESCE(SUM(CASE WHEN enabled = 1 AND api_key_encrypted IS NOT NULL AND api_key_encrypted <> '' THEN 1 ELSE 0 END), 0) AS keyed_count,
                      COALESCE(SUM(CASE WHEN enabled = 1 AND provider_type IN ('local', 'ollama') THEN 1 ELSE 0 END), 0) AS local_count
               FROM ai_provider"""
        ).fetchone()
        models = conn.execute(
            """SELECT m.model_type, COUNT(*) AS total,
                      COALESCE(SUM(CASE WHEN m.enabled = 1 AND p.enabled = 1 THEN 1 ELSE 0 END), 0) AS ready_count
               FROM ai_model m LEFT JOIN ai_provider p ON p.id = m.provider_id
               GROUP BY m.model_type"""
        ).fetchall()
        evaluated = conn.execute(
            """SELECT COUNT(*) AS total FROM ai_provider
               WHERE data_region <> 'unknown'
                 AND allowed_data_classification IN ('PUBLIC', 'INTERNAL', 'CONFIDENTIAL')
                 AND agreement_reviewed_at IS NOT NULL AND agreement_reviewed_at <> ''"""
        ).fetchone()['total']
        kill_switches = conn.execute(
            'SELECT COUNT(*) AS total FROM ai_provider_security_controls WHERE kill_switch = 1'
        ).fetchone()['total']
    counts = {str(row['model_type']): dict(row) for row in models}
    chat_ready = int((counts.get('chat') or {}).get('ready_count', 0) or 0)
    embedding_ready = int((counts.get('embedding') or {}).get('ready_count', 0) or 0)
    provider_total = int(providers['total'] or 0)
    provider_enabled = int(providers['enabled_count'] or 0)
    keyed = int(providers['keyed_count'] or 0)
    provider_counts = dict(providers) if providers else {}
    local_enabled = int(provider_counts.get('local_count') or 0)
    messages = []
    if not enabled:
        messages.append('AI 默认关闭：当前只使用本地规则、模板与只读数据，不调用外部模型。')
    elif not external_enabled:
        messages.append('外部模型出口未开启（EXTERNAL_AI_ENABLED=false），不会产生外部调用。')
    if provider_total == 0:
        messages.append('尚未配置模型 Provider，请先在“模型配置”中新增 Provider。')
    elif provider_enabled == 0:
        messages.append('没有已启用的 Provider，请先完成安全评估并显式启用。')
    elif keyed == 0:
        messages.append('没有可用 API Key，外部模型调用会被跳过，回答使用本地降级模式。')
    if chat_ready == 0:
        messages.append('没有已启用的对话模型；智能问答将返回本地降级结果。')
    if embedding_ready == 0:
        messages.append('没有已启用的向量化模型；文档导入可保留分块文本，但不会生成向量。')
    return {
        'enabled': enabled,
        'external_enabled': external_enabled,
        'ready': bool(enabled and chat_ready > 0 and (keyed > 0 or local_enabled > 0)),
        'chat_ready': chat_ready > 0,
        'embedding_ready': embedding_ready > 0,
        'provider_total': provider_total,
        'provider_enabled': provider_enabled,
        'provider_keyed': keyed,
        'local_provider_enabled': local_enabled,
        'security_evaluated': int(evaluated or 0),
        'kill_switches': int(kill_switches or 0),
        'chat_models_enabled': chat_ready,
        'embedding_models_enabled': embedding_ready,
        'message': ' '.join(messages) or 'AI 已就绪。',
    }
