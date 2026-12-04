"""AI 语义嵌入状态（适配层）。

只读汇总引擎语义嵌入提供商的诊断信息、已配置的 embedding 模型，以及
受控知识文档分块中语义向量（``embedding_v2``）的覆盖情况；不写库、
不触达模型或提供商，响应不含提供商地址、密钥或租户标识。
"""
from __future__ import annotations

from netops.engine.ai.providers.embedding import semantic_embedding_status

MAX_EMBEDDING_MODELS = 50
SEMANTIC_TABLE = 'ai_document_chunk'
SEMANTIC_COLUMN = 'embedding_v2'


def _bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ('1', 'true', 'yes', 'on')
    return bool(value)


def _values(row, columns) -> dict:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in columns if key in row.keys()}
    return dict(zip(columns, row))


def _count(row) -> int:
    return int(_values(row, ('total',)).get('total') or 0)


def _engine(state) -> dict:
    data = state if isinstance(state, dict) else {}
    return {
        'provider': str(data.get('provider') or ''),
        'status': str(data.get('status') or 'unknown'),
        'model': str(data.get('model') or data.get('model_id') or ''),
        'dimensions': int(data.get('dimensions') or 0),
        'version': str(data.get('version') or ''),
        'contract_verified': _bool(data.get('contract_verified')),
        'cooling_down': _bool(data.get('cooling_down')),
        'available': _bool(data.get('available')),
    }


def _configured_models(conn) -> list[dict]:
    rows = conn.execute(
        'SELECT m.id, m.name, m.model_code, p.name AS provider_name, '
        'm.enabled, p.enabled AS provider_enabled '
        'FROM ai_model m JOIN ai_provider p ON p.id = m.provider_id '
        "WHERE LOWER(COALESCE(m.model_type, '')) = 'embedding' "
        'ORDER BY m.enabled DESC, m.name ASC LIMIT ?',
        (MAX_EMBEDDING_MODELS,),
    ).fetchall()
    columns = (
        'id', 'name', 'model_code', 'provider_name', 'enabled', 'provider_enabled',
    )
    models = []
    for row in rows or []:
        item = _values(row, columns)
        models.append({
            'id': str(item.get('id') or ''),
            'name': str(item.get('name') or ''),
            'model_code': str(item.get('model_code') or ''),
            'provider_name': str(item.get('provider_name') or ''),
            'enabled': _bool(item.get('enabled')) and _bool(item.get('provider_enabled')),
        })
    return models


def _has_semantic_column(conn) -> bool:
    row = conn.execute(
        'SELECT column_name FROM information_schema.columns '
        'WHERE table_schema = current_schema() AND table_name = ? '
        'AND column_name = ?',
        (SEMANTIC_TABLE, SEMANTIC_COLUMN),
    ).fetchone()
    return bool(row)


def _chunk_stats(conn, has_semantic: bool) -> dict:
    semantic = (
        f'COUNT(*) FILTER (WHERE c.{SEMANTIC_COLUMN} IS NOT NULL)'
        if has_semantic else '0'
    )
    row = conn.execute(
        f'SELECT COUNT(*) AS total, {semantic} AS semantic_v2, '
        'COUNT(*) FILTER (WHERE c.embedding IS NOT NULL) AS local_v1 '
        'FROM ai_document_chunk c JOIN ai_document d ON d.id = c.document_id '
        "WHERE d.status = 'active'",
    ).fetchone()
    values = _values(row, ('total', 'semantic_v2', 'local_v1'))
    total = int(values.get('total') or 0)
    semantic_v2 = int(values.get('semantic_v2') or 0)
    local_v1 = int(values.get('local_v1') or 0)
    return {
        'total_chunks': total,
        'semantic_v2_chunks': semantic_v2,
        'local_v1_chunks': local_v1,
        'semantic_coverage_percent': (
            round(semantic_v2 * 100 / total, 2) if total else 0.0
        ),
        'semantic_column_present': has_semantic,
    }


def embedding_status(conn) -> dict:
    """只读返回语义嵌入引擎状态、embedding 模型与分块覆盖。"""
    has_semantic = _has_semantic_column(conn)
    return {
        'engine': _engine(semantic_embedding_status()),
        'configured_models': _configured_models(conn),
        'chunk_stats': _chunk_stats(conn, has_semantic),
    }
