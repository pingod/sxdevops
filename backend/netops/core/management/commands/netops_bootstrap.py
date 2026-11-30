"""创建 nexora 库并在快照可用时执行基线迁移。

Compose 启动时由 entrypoint 调用：
- 库不存在时用同一个 PostgreSQL 实例的管理连接创建；
- 存在 ``backend/netops/schema/nexora_schema.sql`` 时执行 ``migrate --database=netops``；
- 快照缺失只告警，不阻塞主平台启动（Wave 0 尚未生成快照时仍可登录）。
"""
import logging
from pathlib import Path

import psycopg
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

logger = logging.getLogger(__name__)

NETOPS_ALIAS = 'netops'
SQL_PATH = Path(settings.BASE_DIR) / 'netops' / 'schema' / 'nexora_schema.sql'


class Command(BaseCommand):
    help = '初始化网络运维数据库（建库 + 基线迁移）'

    def add_arguments(self, parser):
        parser.add_argument('--skip-migrate', action='store_true',
                            help='只建库，不执行迁移')

    def handle(self, *args, **options):
        database = settings.DATABASES[NETOPS_ALIAS]
        if database.get('ENGINE') != 'django.db.backends.postgresql':
            self.stdout.write(self.style.WARNING(
                'netops 数据库不是 PostgreSQL，跳过初始化。'
            ))
            return

        created = self._ensure_database(database)
        if created:
            self.stdout.write(f'已创建数据库 {database["NAME"]}')

        if options['skip_migrate']:
            return
        if not SQL_PATH.exists():
            self.stdout.write(self.style.WARNING(
                f'缺少 schema 快照 {SQL_PATH}，跳过 netops 迁移；'
                '运行 tools/nexora_schema_snapshot.py 生成后再执行 migrate。'
            ))
            return
        call_command('migrate', database=NETOPS_ALIAS, interactive=False,
                     verbosity=1)

    def _ensure_database(self, database):
        target = database['NAME']
        conn_kwargs = {
            'dbname': 'postgres',
            'user': database.get('USER') or None,
            'password': database.get('PASSWORD') or None,
            'host': database.get('HOST') or None,
            'port': database.get('PORT') or None,
        }
        try:
            with psycopg.connect(**conn_kwargs, autocommit=True) as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        'SELECT 1 FROM pg_database WHERE datname = %s', [target]
                    )
                    if cursor.fetchone():
                        return False
                    cursor.execute(f'CREATE DATABASE "{target}"')
                    return True
        except psycopg.Error as exc:
            raise CommandError(f'创建 netops 数据库失败: {exc}') from exc