"""AI 运维记忆库节点与关系边表：支撑语义/情景记忆的浏览、强化与删除。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS ai_memory_nodes (
    id text PRIMARY KEY,
    tenant_id text NOT NULL DEFAULT 'tenant-default',
    memory_type text NOT NULL DEFAULT 'semantic',
    entity_key text NOT NULL DEFAULT 'global',
    title text NOT NULL,
    content text NOT NULL,
    tags_json text NOT NULL DEFAULT '[]',
    weight double precision NOT NULL DEFAULT 1.0,
    hit_count integer NOT NULL DEFAULT 0,
    created_by text DEFAULT 'system',
    created_at text NOT NULL,
    updated_at text NOT NULL,
    last_activated_at text
);
CREATE INDEX IF NOT EXISTS ix_ai_memory_nodes_tenant_entity
    ON ai_memory_nodes (tenant_id, entity_key);
CREATE INDEX IF NOT EXISTS ix_ai_memory_nodes_tenant_type
    ON ai_memory_nodes (tenant_id, memory_type, weight DESC);

CREATE TABLE IF NOT EXISTS ai_memory_edges (
    id text PRIMARY KEY,
    tenant_id text NOT NULL DEFAULT 'tenant-default',
    source_key text NOT NULL,
    relation text NOT NULL,
    target_key text NOT NULL,
    weight double precision NOT NULL DEFAULT 1.0,
    created_at text NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ai_memory_edges_tenant_src
    ON ai_memory_edges (tenant_id, source_key);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS ai_memory_edges;
DROP TABLE IF EXISTS ai_memory_nodes;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0030_ai_security_gateway_tables')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
