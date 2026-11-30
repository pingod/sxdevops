"""NEXORA 基线 schema（RunSQL）。

DDL 由 ``tools/nexora_schema_snapshot.py`` 从上游迁移器生成，落在
``backend/netops/schema/nexora_schema.sql``。这里只负责执行快照，不再重放
上游 348 个迁移；后续差量同样以 RunSQL 迁移追加。

快照缺失时迁移会明确失败，避免空库被误认为“已建好”。
"""
from pathlib import Path

from django.db import migrations

SQL_PATH = Path(__file__).resolve().parents[2] / 'schema' / 'nexora_schema.sql'


def _load_sql():
    if not SQL_PATH.exists():
        return ''
    return SQL_PATH.read_text(encoding='utf-8').strip()


def _missing_schema(apps, schema_editor):
    raise RuntimeError(
        f'缺少 NEXORA schema 快照: {SQL_PATH}。'
        '请先运行 python tools/nexora_schema_snapshot.py 生成 DDL。'
    )


SQL = _load_sql()


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    if SQL:
        operations = [
            # 快照包含全部表、索引、约束与扩展；回退只通过删除 nexora 库完成。
            migrations.RunSQL(
                sql=SQL,
                reverse_sql=migrations.RunSQL.noop,
                state_operations=[],
            ),
        ]
    else:
        operations = [
            migrations.RunPython(_missing_schema, migrations.RunPython.noop),
        ]