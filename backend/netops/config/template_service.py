"""Wave 2 配置模板中心：CRUD、参数校验与渲染。

版本历史与审批流在本模块；直接下发由 ``push_service`` 负责，仅在
模板已发布时连接设备执行渲染后的配置命令。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

LIST_COLUMNS = (
    'id, name, type, category, vendor, content, rollback, last_used, '
    'description, platform_family, software_version, official_reference, '
    'validation_status, code, source_type, risk_level, status, current_version, '
    'is_official, created_by, created_at, updated_at, variable_schema_json, '
    'example_values_json, usage_notes, risk_notes, tags_json, favorite_count, '
    'use_count, quality_score'
)


def _center():
    from netops.engine.services.config_template_center_service import (
        checksum,
        enrich_variable_schema,
        infer_variable_schema,
        json_value,
        normalize_template_definition,
        redact_output,
        redact_parameter_values,
        render_template_center,
        template_quality_score,
        validate_parameters,
    )

    return {
        'checksum': checksum,
        'enrich_variable_schema': enrich_variable_schema,
        'infer_variable_schema': infer_variable_schema,
        'json_value': json_value,
        'normalize_template_definition': normalize_template_definition,
        'redact_output': redact_output,
        'redact_parameter_values': redact_parameter_values,
        'render_template_center': render_template_center,
        'template_quality_score': template_quality_score,
        'validate_parameters': validate_parameters,
    }


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_json(raw, fallback):
    try:
        value = json.loads(raw or '')
    except (TypeError, ValueError):
        return fallback
    return value if isinstance(value, type(fallback)) else fallback


def _bump_version(version):
    parts = str(version or '1.0').split('.')
    try:
        major = int(parts[0])
        minor = int(parts[1]) if len(parts) > 1 else 0
    except (TypeError, ValueError):
        major, minor = 1, 0
    return f'{major}.{minor + 1}'


def _next_version(conn, template_id, current_version):
    rows = conn.execute(
        'SELECT version FROM config_template_versions WHERE template_id = ?',
        (template_id,),
    ).fetchall()
    used = {str(row['version']) for row in rows}
    version = _bump_version(current_version)
    while version in used:
        version = _bump_version(version)
    return version


def _template_row(conn, template_id):
    row = conn.execute('SELECT * FROM templates WHERE id = ?', (template_id,)).fetchone()
    if not row:
        raise LookupError('配置模板不存在')
    return dict(row)


def _serialize_version(row):
    item = dict(row)
    item['variable_schema'] = _parse_json(item.get('variable_schema_json'), [])
    item['example_values'] = _parse_json(item.get('example_values_json'), {})
    item.pop('variable_schema_json', None)
    item.pop('example_values_json', None)
    item.pop('render_options_json', None)
    return item


def _upsert_version(conn, template, version, actor, *, status='draft',
                    source='editor', change_summary='', published_at='',
                    published_by=''):
    """写入或更新模板版本快照；同一模板同一版本只保留一行。"""
    center = _center()
    content = str(template.get('content') or '')
    rollback = str(template.get('rollback') or '')
    now = _now()
    conn.execute(
        '''
        INSERT INTO config_template_versions (
            id, template_id, version, source, rollback_source,
            variable_schema_json, example_values_json, render_options_json,
            change_summary, checksum, status, created_by, created_at,
            published_at, name, content, rollback, published_by
        ) VALUES (?, ?, ?, ?, '', ?, ?, '{}', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (template_id, version) DO UPDATE SET
          source = excluded.source,
          variable_schema_json = excluded.variable_schema_json,
          example_values_json = excluded.example_values_json,
          change_summary = excluded.change_summary,
          checksum = excluded.checksum,
          status = excluded.status,
          published_at = excluded.published_at,
          published_by = excluded.published_by,
          name = excluded.name,
          content = excluded.content,
          rollback = excluded.rollback
        ''',
        (
            str(uuid.uuid4()), template.get('id'), version, source,
            template.get('variable_schema_json') or '[]',
            template.get('example_values_json') or '{}',
            str(change_summary or '')[:1000],
            center['checksum'](content), status, actor, now,
            published_at, str(template.get('name') or ''),
            content, rollback, published_by,
        ),
    )


def _version_row(conn, template_id, version):
    row = conn.execute(
        '''
        SELECT * FROM config_template_versions
        WHERE template_id = ? AND version = ?
        ''',
        (template_id, version),
    ).fetchone()
    return dict(row) if row else None


def _ensure_version(conn, template, actor=''):
    version = str(template.get('current_version') or '1.0')
    row = _version_row(conn, template['id'], version)
    if row:
        return row
    _upsert_version(
        conn, template, version, actor,
        status='draft' if (template.get('status') or 'draft') == 'draft'
        else (template.get('status') or 'draft'),
    )
    return _version_row(conn, template['id'], version)


def _serialize(row, include_content=True):
    item = dict(row)
    item['variable_schema'] = _parse_json(item.get('variable_schema_json'), [])
    item['example_values'] = _parse_json(item.get('example_values_json'), {})
    item['tags'] = _parse_json(item.get('tags_json'), [])
    item['is_official'] = bool(item.get('is_official'))
    item['variable_count'] = len(item['variable_schema'])
    if not include_content:
        item.pop('content', None)
        item.pop('rollback', None)
    return item


def list_templates(conn, params, page, page_size, username=''):
    clauses = ['1 = 1']
    values = []
    status = str(params.get('status') or '').strip()
    if not status:
        clauses.append("COALESCE(status, 'draft') <> 'archived'")
    keyword = str(params.get('keyword') or params.get('search') or '').strip().lower()
    if keyword:
        clauses.append(
            '''(
                LOWER(COALESCE(name, '')) LIKE ?
                OR LOWER(COALESCE(description, '')) LIKE ?
                OR LOWER(COALESCE(vendor, '')) LIKE ?
                OR LOWER(COALESCE(platform_family, '')) LIKE ?
                OR LOWER(COALESCE(category, '')) LIKE ?
                OR LOWER(COALESCE(code, '')) LIKE ?
            )'''
        )
        values.extend([f'%{keyword}%'] * 6)
    for key, column in (
        ('vendor', 'vendor'),
        ('platform', 'platform_family'),
        ('category', 'category'),
        ('source_type', 'source_type'),
        ('risk_level', 'risk_level'),
    ):
        value = str(params.get(key) or '').strip().lower()
        if value:
            clauses.append(f"LOWER(COALESCE({column}, '')) = ?")
            values.append(value)
    if status:
        clauses.append("LOWER(COALESCE(status, '')) = ?")
        values.append(status.lower())
    order_by = {
        'name': 'name ASC',
        'usage': 'use_count DESC, name ASC',
        'quality': 'quality_score DESC, name ASC',
    }.get(str(params.get('sort') or 'updated'), 'updated_at DESC, name ASC')
    where = ' AND '.join(clauses)
    total = conn.execute(
        f'SELECT COUNT(*) AS count FROM templates WHERE {where}', tuple(values),
    ).fetchone()['count']
    rows = conn.execute(
        f'SELECT {LIST_COLUMNS} FROM templates WHERE {where} '
        f'ORDER BY {order_by} LIMIT ? OFFSET ?',
        tuple([*values, page_size, (page - 1) * page_size]),
    ).fetchall()
    items = [_serialize(row, include_content=False) for row in rows]
    favorites: set[str] = set()
    if username and items:
        placeholders = ', '.join('?' for _ in items)
        favorites = {
            row['template_id']
            for row in conn.execute(
                'SELECT template_id FROM config_template_favorites '
                f'WHERE username = ? AND template_id IN ({placeholders})',
                (username, *[item['id'] for item in items]),
            ).fetchall()
        }
    for item in items:
        item['is_favorite'] = item['id'] in favorites
    return items, int(total or 0)


def get_template(conn, template_id):
    row = conn.execute(
        f'SELECT {LIST_COLUMNS} FROM templates WHERE id = ?', (template_id,),
    ).fetchone()
    if not row:
        raise LookupError('配置模板不存在')
    return _serialize(row)


def _definition(payload, existing=None):
    center = _center()
    content = str(payload.get('content') or '')
    schema, examples = center['normalize_template_definition'](
        content,
        variable_schema=payload.get('variable_schema') or payload.get('variable_schema_json'),
        example_values=payload.get('example_values') or payload.get('example_values_json'),
    )
    metadata = dict(existing or {})
    metadata.update(payload)
    metadata['content'] = content
    metadata['variable_schema'] = schema
    metadata['examples'] = examples
    metadata['variable_schema_json'] = json.dumps(schema, ensure_ascii=False)
    metadata['example_values_json'] = json.dumps(examples, ensure_ascii=False)
    tags = payload.get('tags', payload.get('tags_json', []))
    if isinstance(tags, str):
        tags = center['json_value'](tags, [])
    metadata['tags_json'] = json.dumps(tags if isinstance(tags, list) else [], ensure_ascii=False)
    return metadata


def _validate_definition(definition, payload):
    from netops.engine.services.config_template_validation_service import validate_template
    from netops.engine.services.config_vendor_platform_service import validate_vendor_platform

    vendor, platform = validate_vendor_platform(
        payload.get('vendor') or '', payload.get('platform_family') or '',
    )
    validation = validate_template(
        definition['content'],
        variables=definition.get('examples') or {},
        vendor=vendor,
        platform=platform,
        rollback=payload.get('rollback') or '',
    )
    if not validation['syntax_valid']:
        raise ValueError('模板语法校验失败：' + '；'.join(
            str(item) for item in validation.get('issues') or []
        ))
    return vendor, platform, validation


def create_template(conn, payload, actor=''):
    center = _center()
    definition = _definition(payload)
    vendor, platform, validation = _validate_definition(definition, payload)
    template_id = str(payload.get('id') or uuid.uuid4())
    now = _now()
    code = payload.get('code') or f'custom-{template_id[:8]}'
    quality = center['template_quality_score'](definition, definition['variable_schema'])['score']
    conn.execute(
        f'''
        INSERT INTO templates ({LIST_COLUMNS})
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            template_id, payload.get('name') or '', payload.get('type') or 'Jinja2',
            payload.get('category') or 'custom', vendor, definition['content'],
            payload.get('rollback') or '', payload.get('last_used') or '',
            payload.get('description') or '', platform,
            payload.get('software_version') or '', payload.get('official_reference') or '',
            'draft', code, 'custom', validation.get('risk_level') or 'low',
            'draft', '1.0', 0, actor, now, now,
            definition['variable_schema_json'], definition['example_values_json'],
            payload.get('usage_notes') or '', payload.get('risk_notes') or '',
            definition['tags_json'], 0, 0, quality,
        ),
    )
    _upsert_version(conn, {
        'id': template_id,
        'name': payload.get('name') or '',
        'content': definition['content'],
        'rollback': payload.get('rollback') or '',
        'variable_schema_json': definition['variable_schema_json'],
        'example_values_json': definition['example_values_json'],
    }, '1.0', actor, status='draft', source='create')
    conn.commit()
    return {'success': True, 'id': template_id, 'version': '1.0'}


def update_template(conn, template_id, payload, actor=''):
    existing_row = conn.execute(
        'SELECT * FROM templates WHERE id = ?', (template_id,),
    ).fetchone()
    if not existing_row:
        raise LookupError('配置模板不存在')
    existing = dict(existing_row)
    if bool(existing.get('is_official')) or existing.get('source_type') == 'official':
        raise PermissionError('官方模板只读；请先复制为自定义模板再编辑')
    if (existing.get('status') or 'draft') != 'draft':
        raise PermissionError('模板非草稿状态不可修改；请先创建新版本')
    merged = dict(existing)
    merged.update({key: value for key, value in payload.items() if value is not None})
    if 'variable_schema' not in payload and 'variable_schema_json' not in payload:
        merged['variable_schema'] = _parse_json(existing.get('variable_schema_json'), [])
    if 'example_values' not in payload and 'example_values_json' not in payload:
        merged['example_values'] = _parse_json(existing.get('example_values_json'), {})
    definition = _definition(merged, existing=existing)
    vendor, platform, validation = _validate_definition(definition, merged)
    now = _now()
    center = _center()
    quality = center['template_quality_score'](definition, definition['variable_schema'])['score']
    conn.execute(
        '''
        UPDATE templates SET
          name = ?, type = ?, category = ?, vendor = ?, content = ?, rollback = ?,
          description = ?, platform_family = ?, software_version = ?,
          validation_status = ?, risk_level = ?, updated_at = ?,
          variable_schema_json = ?, example_values_json = ?, usage_notes = ?,
          risk_notes = ?, tags_json = ?, quality_score = ?
        WHERE id = ?
        ''',
        (
            merged.get('name') or '', merged.get('type') or 'Jinja2',
            merged.get('category') or 'custom', vendor, definition['content'],
            merged.get('rollback') or '', merged.get('description') or '', platform,
            merged.get('software_version') or '', 'draft',
            validation.get('risk_level') or 'low', now,
            definition['variable_schema_json'], definition['example_values_json'],
            merged.get('usage_notes') or '', merged.get('risk_notes') or '',
            definition['tags_json'], quality, template_id,
        ),
    )
    version = str(existing.get('current_version') or '1.0')
    _upsert_version(conn, {
        **existing,
        **merged,
        'content': definition['content'],
        'variable_schema_json': definition['variable_schema_json'],
        'example_values_json': definition['example_values_json'],
    }, version, actor, status='draft', source='editor')
    conn.commit()
    return {'success': True, 'id': template_id, 'updated_by': actor, 'version': version}


def delete_template(conn, template_id):
    row = conn.execute(
        'SELECT id, is_official, source_type, status FROM templates WHERE id = ?',
        (template_id,),
    ).fetchone()
    if not row:
        raise LookupError('配置模板不存在')
    if bool(row['is_official']) or row['source_type'] == 'official':
        raise PermissionError('官方模板只读，不能删除')
    if (row['status'] or 'draft') != 'draft':
        raise PermissionError('非草稿模板不能删除；请先归档或保留版本历史')
    conn.execute(
        'DELETE FROM config_template_versions WHERE template_id = ?', (template_id,),
    )
    conn.execute('DELETE FROM templates WHERE id = ?', (template_id,))
    conn.commit()
    return {'success': True}


def list_versions(conn, template_id):
    _template_row(conn, template_id)
    rows = conn.execute(
        '''
        SELECT * FROM config_template_versions
        WHERE template_id = ?
        ORDER BY created_at DESC, version DESC
        ''',
        (template_id,),
    ).fetchall()
    return [_serialize_version(row) for row in rows]


def get_version(conn, template_id, version):
    _template_row(conn, template_id)
    row = _version_row(conn, template_id, version)
    if not row:
        raise LookupError('模板版本不存在')
    return _serialize_version(row)


def create_version(conn, template_id, payload=None, actor=''):
    payload = payload or {}
    row = _template_row(conn, template_id)
    if bool(row.get('is_official')) or row.get('source_type') == 'official':
        raise PermissionError('官方模板只读，不能创建版本')
    status = row.get('status') or 'draft'
    if status in {'draft', 'pending_review'}:
        raise ValueError('模板已有草稿或待审批版本，请先完成审批或发布')
    version = _next_version(conn, template_id, row.get('current_version'))
    now = _now()
    _upsert_version(
        conn, row, version, actor,
        status='draft', source='new_version',
        change_summary=payload.get('change_summary') or '',
    )
    conn.execute(
        '''
        UPDATE templates
        SET current_version = ?, status = 'draft', updated_at = ?
        WHERE id = ?
        ''',
        (version, now, template_id),
    )
    conn.commit()
    return {'success': True, 'id': template_id, 'version': version}


def submit_template(conn, template_id, actor=''):
    row = _template_row(conn, template_id)
    if bool(row.get('is_official')) or row.get('source_type') == 'official':
        raise PermissionError('官方模板只读，不能提交审批')
    if (row.get('status') or 'draft') != 'draft':
        raise ValueError('只有草稿状态的模板可以提交审批')
    definition = _definition({
        'content': row.get('content') or '',
        'variable_schema_json': row.get('variable_schema_json'),
        'example_values_json': row.get('example_values_json'),
        'tags_json': row.get('tags_json'),
    }, existing=row)
    _, _, validation = _validate_definition(definition, row)
    version = str(row.get('current_version') or '1.0')
    now = _now()
    _upsert_version(conn, {
        **row,
        'content': definition['content'],
        'variable_schema_json': definition['variable_schema_json'],
        'example_values_json': definition['example_values_json'],
    }, version, actor, status='pending_review', source='submission')
    conn.execute(
        '''
        UPDATE templates
        SET status = 'pending_review', validation_status = 'valid',
            risk_level = ?, updated_at = ?
        WHERE id = ?
        ''',
        (validation.get('risk_level') or 'low', now, template_id),
    )
    conn.commit()
    result = get_template(conn, template_id)
    return {
        'success': True, 'id': template_id, 'version': version,
        'status': result.get('status'),
        'risk_level': result.get('risk_level'),
    }


def review_template(conn, template_id, action, note='', actor=''):
    row = _template_row(conn, template_id)
    if bool(row.get('is_official')) or row.get('source_type') == 'official':
        raise PermissionError('官方模板只读，不能审批')
    if (row.get('status') or 'draft') != 'pending_review':
        raise ValueError('只有待审批状态的模板可以审批')
    if actor and row.get('created_by') and actor == row.get('created_by'):
        raise PermissionError('审批人不能是模板创建人')
    normalized = {
        'approve': 'approved', 'approved': 'approved',
        'reject': 'rejected', 'rejected': 'rejected',
    }.get(str(action or '').strip().lower())
    if not normalized:
        raise ValueError('action 只能是 approve 或 reject')
    note = str(note or '').strip()[:1000]
    if normalized == 'rejected' and not note:
        raise ValueError('驳回模板必须填写原因')
    version = str(row.get('current_version') or '1.0')
    now = _now()
    conn.execute(
        '''
        INSERT INTO config_template_reviews (
            id, template_id, template_version, action, note, reviewer, reviewed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ''',
        (str(uuid.uuid4()), template_id, version, normalized, note, actor, now),
    )
    template_status = 'approved' if normalized == 'approved' else 'draft'
    conn.execute(
        'UPDATE templates SET status = ?, updated_at = ? WHERE id = ?',
        (template_status, now, template_id),
    )
    conn.execute(
        '''
        UPDATE config_template_versions SET status = ?
        WHERE template_id = ? AND version = ?
        ''',
        (normalized, template_id, version),
    )
    conn.commit()
    return {
        'success': True,
        'id': template_id,
        'version': version,
        'status': template_status,
        'version_status': normalized,
        'reviewed_by': actor,
        'reviewed_at': now,
    }


def publish_template(conn, template_id, actor=''):
    row = _template_row(conn, template_id)
    if bool(row.get('is_official')) or row.get('source_type') == 'official':
        raise PermissionError('官方模板只读，不能发布')
    if (row.get('status') or 'draft') != 'approved':
        raise ValueError('只有审批通过的模板可以发布')
    version = str(row.get('current_version') or '1.0')
    now = _now()
    _ensure_version(conn, row, actor)
    conn.execute(
        '''
        UPDATE config_template_versions SET status = 'superseded'
        WHERE template_id = ? AND status = 'published' AND version <> ?
        ''',
        (template_id, version),
    )
    conn.execute(
        '''
        UPDATE config_template_versions
        SET status = 'published', published_at = ?, published_by = ?
        WHERE template_id = ? AND version = ?
        ''',
        (now, actor, template_id, version),
    )
    conn.execute(
        '''
        UPDATE templates SET status = 'published', updated_at = ?
        WHERE id = ?
        ''',
        (now, template_id),
    )
    conn.commit()
    return {
        'success': True, 'id': template_id, 'version': version,
        'status': 'published', 'published_at': now, 'published_by': actor,
    }


def validate_inline(payload):
    from netops.engine.services.config_template_validation_service import validate_template
    from netops.engine.services.config_vendor_platform_service import validate_vendor_platform

    content = str(payload.get('content') or '')
    if not content.strip():
        raise ValueError('模板内容不能为空')
    vendor, platform = validate_vendor_platform(
        payload.get('vendor') or '', payload.get('platform_family') or '',
    )
    return validate_template(
        content,
        variables=payload.get('example_values') or payload.get('variables') or {},
        vendor=vendor,
        platform=platform,
        rollback=payload.get('rollback') or '',
    )


def _schema_for(template):
    center = _center()
    schema = template.get('variable_schema') or _parse_json(
        template.get('variable_schema_json'), [],
    )
    if not schema:
        schema = center['infer_variable_schema'](template.get('content') or '')
    return center['enrich_variable_schema'](schema, template.get('content') or '')


def validate_parameters_service(conn, template_id, parameters):
    template = get_template(conn, template_id)
    schema = _schema_for(template)
    return _center()['validate_parameters'](
        schema,
        parameters or {},
        vendor=template.get('vendor') or '',
        platform=template.get('platform_family') or '',
    )


def render(conn, template_id, parameters=None, options=None, actor=''):
    center = _center()
    template = get_template(conn, template_id)
    schema = _schema_for(template)
    result = center['render_template_center'](
        content=template.get('content') or '',
        rollback=template.get('rollback') or '',
        schema=schema,
        values=parameters or {},
        vendor=template.get('vendor') or '',
        platform=template.get('platform_family') or '',
        software_version=template.get('software_version') or '',
        options=options or {},
    )
    now = _now()
    conn.execute(
        '''
        INSERT INTO config_template_render_history (
            id, template_id, template_version, parameter_profile_id,
            parameters_json, rendered_output, render_status,
            validation_result_json, created_by, created_at
        ) VALUES (?, ?, ?, '', ?, ?, ?, ?, ?, ?)
        ''',
        (
            str(uuid.uuid4()), template_id,
            template.get('current_version') or '1.0',
            json.dumps(center['redact_parameter_values'](schema, parameters or {}), ensure_ascii=False),
            center['redact_output'](result.get('rendered_output') or ''),
            result.get('render_status') or 'error',
            json.dumps({
                'warnings': result.get('warnings', []),
                'errors': result.get('errors', []),
                'risk_level': result.get('risk_level', 'none'),
            }, ensure_ascii=False),
            actor, now,
        ),
    )
    quality = center['template_quality_score'](template, schema)['score']
    conn.execute(
        '''
        UPDATE templates
        SET last_used = ?, use_count = COALESCE(use_count, 0) + 1,
            quality_score = ?, updated_at = ?
        WHERE id = ?
        ''',
        (now, quality, now, template_id),
    )
    conn.commit()
    return {
        **result,
        'template_id': template_id,
        'template_version': template.get('current_version') or '1.0',
        'quality_score': quality,
    }