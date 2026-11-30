"""netops 数据库连接。

Django 侧走 ``DATABASES['netops']``；vendored 引擎读 ``DATABASE_URL``，
这里负责把同一份配置换算成 URL，并在首次调用引擎前写入环境变量。
"""
import logging
import os
from contextlib import contextmanager
from urllib.parse import quote

from django.conf import settings

logger = logging.getLogger(__name__)

NETOPS_DB_ALIAS = 'netops'


def netops_database_config():
    return dict((getattr(settings, 'DATABASES', {}) or {}).get(NETOPS_DB_ALIAS) or {})


def build_database_url(config=None):
    config = config or netops_database_config()
    if config.get('ENGINE') != 'django.db.backends.postgresql':
        return ''
    user = quote(str(config.get('USER') or ''), safe='')
    password = quote(str(config.get('PASSWORD') or ''), safe='')
    host = config.get('HOST') or 'localhost'
    port = config.get('PORT') or '5432'
    name = config.get('NAME') or 'nexora'
    credentials = user
    if password:
        credentials = f'{user}:{password}'
    auth = f'{credentials}@' if credentials else ''
    return f'postgresql://{auth}{host}:{port}/{name}'


def engine_database_url():
    return str(getattr(settings, 'NETOPS_DATABASE_URL', '') or build_database_url())


def ensure_engine_environment():
    """在首次导入引擎模块前写入 ``DATABASE_URL``；引擎在导入期读取它。"""
    url = engine_database_url()
    if not url:
        raise RuntimeError(
            'NETOPS 数据库未配置：请设置 NETOPS_DB_NAME 或 NETOPS_DATABASE_URL。'
        )
    os.environ.setdefault('DATABASE_URL', url)
    return url


@contextmanager
def engine_connection():
    """打开一条引擎连接；调用方负责在 with 块内提交。"""
    ensure_engine_environment()
    from netops.engine.database.core import get_db_connection

    conn = get_db_connection()
    try:
        yield conn
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001 - 关闭失败不影响业务结果
            logger.warning('netops engine connection close failed', exc_info=True)