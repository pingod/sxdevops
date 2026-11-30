"""吸收进度自检：模块开关、数据库与 schema 是否就绪。"""
import logging

from django.conf import settings
from django.db import connections

from netops.features import enabled_modules

logger = logging.getLogger(__name__)

REQUIRED_TABLES = ('users', 'roles', 'credentials', 'devices', 'config_snapshots')
REQUIRED_EXTENSIONS = ('vector', 'pg_trgm')


def _database_status():
    connection = connections['netops']
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT current_database(), version()')
            database, version = cursor.fetchone()
            cursor.execute(
                'SELECT tablename FROM pg_tables WHERE schemaname = %s',
                ['public'],
            )
            tables = {row[0] for row in cursor.fetchall()}
            cursor.execute('SELECT extname FROM pg_extension')
            extensions = {row[0] for row in cursor.fetchall()}
    except Exception as exc:  # noqa: BLE001 - 状态页要显示不可用原因
        logger.warning('netops database status check failed: %s', exc)
        return {
            'ready': False,
            'error': str(exc),
        }, set(), set()

    missing_tables = [name for name in REQUIRED_TABLES if name not in tables]
    missing_extensions = [
        name for name in REQUIRED_EXTENSIONS if name not in extensions
    ]
    return {
        'ready': not missing_tables,
        'database': database,
        'server_version': version.split(' ')[0] if version else '',
        'table_count': len(tables),
        'missing_tables': missing_tables,
        'missing_extensions': missing_extensions,
    }, tables, extensions


def build_status():
    modules = list(enabled_modules())
    database, _, _ = _database_status()
    return {
        'enabled': bool(modules),
        'modules': modules,
        'engine': {
            'postgres_versions': list(
                getattr(settings, 'NETOPS_SUPPORTED_POSTGRES_VERSIONS', (16, 17, 18))
            ),
        },
        'database': database,
    }