"""Wave 5 Playbook 版本治理与场景模板。

版本生命周期（DRAFT → IN_REVIEW → APPROVED → PUBLISHED）由 vendored 引擎
的 ``playbook_version_service`` 管理；本模块只做本地校验、分页与场景登记。
执行仍需要实时设备与 WebSocket，不在本模块范围内。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from netops.core.db import engine_connection

VERSION_STATUSES = ('DRAFT', 'IN_REVIEW', 'APPROVED', 'PUBLISHED', 'DEPRECATED', 'SNAPSHOT')
VERSION_STATUS_LABELS = {
    'DRAFT': '草稿',
    'IN_REVIEW': '待审批',
    'APPROVED': '已批准',
    'PUBLISHED': '已发布',
    'DEPRECATED': '已弃用',
    'SNAPSHOT': '执行快照',
}
VALIDATION_LABELS = {'PENDING': '未校验', 'PASSED': '通过', 'FAILED': '未通过'}


def _service():
    from netops.engine.services import playbook_version_service

    return playbook_version_service


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _tenant_scope(user):
    from netops.engine.core.tenant_policy import tenant_scope_for_user

    return tenant_scope_for_user(user)


def _write_tenant(user):
    from netops.engine.core.tenant_policy import tenant_id_for_write

    return tenant_id_for_write(user=user)


# ──────────────────────────────────────────────
# 平台与场景模板
# ──────────────────────────────────────────────

def list_platforms():
    from netops.engine.builtin_scenarios import PLATFORMS

    return {
        'items': [
            {'id': key, **value}
            for key, value in PLATFORMS.items()
        ]
    }


def list_scenarios(user):
    from netops.engine.playbook_scenarios import _all_scenarios

    items = _all_scenarios(_tenant_scope(user))
    return {'items': items, 'total': len(items)}


def create_custom_scenario(payload, *, user):
    data = payload if isinstance(payload, dict) else {}
    scenario_id = str(data.get('id') or '').strip() or f'custom-{uuid.uuid4().hex[:10]}'
    name = str(data.get('name') or '').strip()
    if not name:
        raise ValueError('场景名称不能为空')
    supported_platforms = data.get('supported_platforms') or []
    if not isinstance(supported_platforms, list) or not supported_platforms:
        raise ValueError('至少需要选择一个支持的平台')
    default_platform = str(data.get('default_platform') or supported_platforms[0]).strip()
    platform_phases = data.get('platform_phases') or {}
    if default_platform not in platform_phases:
        raise ValueError('platform_phases 必须包含默认平台')
    if not isinstance(platform_phases, dict):
        raise ValueError('platform_phases 必须是对象')

    from netops.engine.builtin_scenarios import BUILTIN_SCENARIOS
    from netops.engine.playbook_scenarios import validate_controlled_phases

    if scenario_id in {str(item.get('id')) for item in BUILTIN_SCENARIOS}:
        raise FileExistsError(f'场景标识与内置模板冲突: {scenario_id}')
    errors = validate_controlled_phases(platform_phases)
    if errors:
        raise ValueError(errors[0].get('message') or 'Playbook 步骤未通过受控动作校验')

    scenario_doc = {
        'id': scenario_id,
        'name': name,
        'name_zh': data.get('name_zh') or name,
        'description': data.get('description') or '',
        'description_zh': data.get('description_zh') or data.get('description') or '',
        'category': data.get('category') or 'Custom',
        'icon': data.get('icon') or '🧩',
        'risk': data.get('risk') or 'medium',
        'supported_platforms': supported_platforms,
        'default_platform': default_platform,
        'variables': data.get('variables') or [],
        'platform_phases': platform_phases,
        'is_custom': True,
    }
    now = _now()
    with engine_connection() as conn:
        existing = conn.execute(
            'SELECT id FROM custom_scenarios WHERE id = ?', (scenario_id,)
        ).fetchone()
        if existing:
            raise FileExistsError(f'场景标识已存在: {scenario_id}')
        conn.execute(
            'INSERT INTO custom_scenarios '
            '(id, data_json, tenant_id, created_by, created_at, updated_at) '
            'VALUES (?, ?, ?, ?, ?, ?)',
            (
                scenario_id,
                json.dumps(scenario_doc, ensure_ascii=False),
                _write_tenant(user),
                str((user or {}).get('username') or 'admin'),
                now,
                now,
            ),
        )
        conn.commit()
    return scenario_doc


# ──────────────────────────────────────────────
# 剧本族与版本
# ──────────────────────────────────────────────

def list_playbook_families(*, q='', page=1, page_size=20):
    """按 playbook_id 聚合版本，返回每个剧本的最新版本与发布状态。"""
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 200))
    q = str(q or '').strip()
    params = []
    where = "WHERE status <> 'SNAPSHOT'"
    if q:
        where += ' AND LOWER(playbook_id) LIKE ?'
        params.append(f'%{q.lower()}%')
    sql = f'''
        SELECT p.playbook_id,
               COUNT(*) OVER (PARTITION BY p.playbook_id) AS version_count,
               p.id, p.version_number, p.status, p.validation_status, p.name,
               p.created_by, p.updated_at, p.published_at
          FROM (
                SELECT *, ROW_NUMBER() OVER (
                    PARTITION BY playbook_id ORDER BY version_number DESC
                ) AS rn
                  FROM playbook_versions
                 {where}
               ) p
         WHERE p.rn = 1
         ORDER BY p.updated_at DESC, p.playbook_id
    '''
    with engine_connection() as conn:
        rows = [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]
        published_rows = conn.execute(
            "SELECT playbook_id, id, version_number FROM playbook_versions "
            "WHERE status = 'PUBLISHED' ORDER BY version_number DESC"
        ).fetchall()
    published = {}
    for row in published_rows:
        item = dict(row)
        published.setdefault(str(item.get('playbook_id')), item)
    items = []
    for row in rows:
        row['status_label'] = VERSION_STATUS_LABELS.get(str(row.get('status')), row.get('status') or '')
        row['validation_label'] = VALIDATION_LABELS.get(
            str(row.get('validation_status')), row.get('validation_status') or ''
        )
        pub = published.get(str(row.get('playbook_id')))
        row['published_version_id'] = pub.get('id') if pub else ''
        row['published_version_number'] = pub.get('version_number') if pub else None
        items.append(row)
    total = len(items)
    start = (page - 1) * page_size
    return {
        'items': items[start:start + page_size],
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
    }


def _decorate_version(item):
    value = dict(item)
    value['status_label'] = VERSION_STATUS_LABELS.get(str(value.get('status')), value.get('status') or '')
    value['validation_label'] = VALIDATION_LABELS.get(
        str(value.get('validation_status')), value.get('validation_status') or ''
    )
    return value


def list_versions(playbook_id, *, user, include_snapshots=False):
    items = _service().list_versions(playbook_id, user, include_snapshots=include_snapshots)
    return {'items': [_decorate_version(item) for item in items]}


def get_version(version_id, *, user):
    return _decorate_version(_service().get_version(version_id, user))


def create_version(playbook_id, payload, *, user):
    data = payload if isinstance(payload, dict) else {}
    definition = data.get('definition')
    if definition is None:
        raise ValueError('请提供 Playbook 定义（definition）')
    if isinstance(definition, str):
        try:
            definition = json.loads(definition)
        except json.JSONDecodeError as exc:
            raise ValueError(f'Playbook 定义不是合法 JSON：{exc}') from exc
    name = str(data.get('name') or '').strip()
    if not name:
        raise ValueError('版本名称不能为空')
    return _decorate_version(
        _service().create_version(playbook_id, {'name': name, 'definition': definition}, user)
    )


def update_version(version_id, payload, *, user):
    data = payload if isinstance(payload, dict) else {}
    body = {}
    if 'name' in data:
        body['name'] = data['name']
    if 'definition' in data:
        definition = data['definition']
        if isinstance(definition, str):
            try:
                definition = json.loads(definition)
            except json.JSONDecodeError as exc:
                raise ValueError(f'Playbook 定义不是合法 JSON：{exc}') from exc
        body['definition'] = definition
    if not body:
        raise ValueError('没有可更新的字段')
    return _decorate_version(_service().update_version(version_id, body, user))


def validate_version(version_id, *, user):
    return _service().validate_version(version_id, user)


def submit_version(version_id, *, user):
    return _decorate_version(_service().submit_version(version_id, user))


def approve_version(version_id, *, user):
    return _decorate_version(_service().approve_version(version_id, user))


def publish_version(version_id, *, user):
    return _decorate_version(_service().publish_version(version_id, user))


def rollback_version(playbook_id, version_id, *, user):
    return _decorate_version(_service().rollback_version(playbook_id, version_id, user))