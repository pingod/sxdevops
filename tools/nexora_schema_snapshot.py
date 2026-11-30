#!/usr/bin/env python3
"""生成 netops 基线 schema 快照。

流程：
1. 启动临时 pgvector PostgreSQL 容器；
2. 用 NEXORA 自己的依赖与迁移器在容器内建库（只读挂载本地源码）；
3. ``pg_dump --schema-only`` 导出 DDL；
4. 清理 psql 元命令与 PG17+ 专有参数，保证能在 PG16 上由 Django RunSQL 执行；
5. 可选：在 pgvector PG16 容器里空跑一遍作为兼容性硬校验。

用法:
    python tools/nexora_schema_snapshot.py
    python tools/nexora_schema_snapshot.py --validate-pg16

要求：本机 Docker 可用，且 ``~/githome/Release-netops`` 是只读源码。
"""
from __future__ import annotations

import argparse
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = REPO_ROOT.parent / 'Release-netops'
DEFAULT_OUTPUT = REPO_ROOT / 'backend' / 'netops' / 'schema' / 'nexora_schema.sql'
RUNNER = REPO_ROOT / 'tools' / 'nexora_schema_snapshot_run.py'

PG_IMAGE = 'pgvector/pgvector:0.8.6-pg18-bookworm'
PG16_IMAGE = 'pgvector/pgvector:0.8.6-pg16-bookworm'
APP_IMAGE = 'python:3.11-slim'

EXTENSIONS_SQL = (
    '-- 由 tools/nexora_schema_snapshot.py 生成\n'
    '-- 由 SxDevOps 吸收 NEXORA 的基线 schema；不要手工编辑。\n'
    'CREATE EXTENSION IF NOT EXISTS vector;\n'
    'CREATE EXTENSION IF NOT EXISTS pg_trgm;\n'
)


def run(cmd, **kwargs):
    return subprocess.run(
        cmd, check=True, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, **kwargs,
    )


def docker(*args, **kwargs):
    return run(['docker', *args], **kwargs)


def wait_for_pg(container: str, user: str, database: str, timeout=120):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            docker('exec', container, 'pg_isready', '-U', user, '-d', database)
            return
        except subprocess.CalledProcessError:
            time.sleep(2)
    raise SystemExit(f'PostgreSQL 容器未就绪: {container}')


def start_postgres(image: str, name: str, password: str, port: int):
    docker(
        'run', '-d', '--name', name, '--rm',
        '-e', 'POSTGRES_DB=nexora',
        '-e', f'POSTGRES_USER=nexora',
        '-e', f'POSTGRES_PASSWORD={password}',
        '-p', f'127.0.0.1:{port}:5432',
        image,
    )
    wait_for_pg(name, 'nexora', 'nexora')
    return f'postgresql://nexora:{password}@127.0.0.1:{port}/nexora'


def build_schema(source: Path, dsn: str):
    docker(
        'run', '--rm', '--network', 'host',
        '-v', f'{source / "backend"}:/src/backend:ro',
        '-v', f'{RUNNER}:/tools/snapshot_run.py:ro',
        '-e', f'DATABASE_URL={dsn}',
        '-e', 'CREDENTIAL_ENCRYPTION_KEY=snapshot-only',
        APP_IMAGE,
        'bash', '-lc',
        'pip install --no-cache-dir -q -r /src/backend/requirements.txt '
        '&& cd /src/backend && python /tools/snapshot_run.py',
    )


def dump_schema(container: str) -> str:
    result = run([
        'docker', 'exec', container,
        'pg_dump', '-U', 'nexora', '-d', 'nexora',
        '--schema-only', '--no-owner', '--no-privileges',
        '--exclude-table=schema_migrations',
    ])
    return result.stdout


def sanitize(sql: str) -> str:
    lines = []
    for line in sql.splitlines():
        stripped = line.strip()
        if stripped.startswith('\\'):
            # psql 元命令（\\restrict / \\unrestrict / \\connect）不能被 psycopg 执行。
            continue
        if stripped.startswith('SET transaction_timeout'):
            # PG17+ 参数，PG16 会报 unrecognized configuration parameter。
            continue
        if stripped.startswith("SELECT pg_catalog.set_config('search_path'"):
            # pg_dump 会把 search_path 清空，导致同一连接上的 Django 找不到 django_migrations。
            continue
        if stripped.startswith('CREATE EXTENSION'):
            continue
        if stripped.startswith('COMMENT ON EXTENSION'):
            continue
        lines.append(line)
    body = '\n'.join(lines).strip()
    return EXTENSIONS_SQL + body + '\nSET search_path = public, pg_catalog;\n'


def validate_pg16(sql_path: Path):
    name = f'netops-schema-validate-{os.getpid()}'
    password = secrets.token_urlsafe(16)
    try:
        dsn = start_postgres(PG16_IMAGE, name, password, 55432)
        docker('exec', '-i', name, 'psql', '-v', 'ON_ERROR_STOP=1',
               '-U', 'nexora', '-d', 'nexora', stdin=sql_path.open('rb'))
        count = docker(
            'exec', name, 'psql', '-tAc',
            "SELECT count(*) FROM pg_tables WHERE schemaname='public'",
            '-U', 'nexora', '-d', 'nexora',
        ).stdout.strip()
        print(f'PG16 校验通过，public 表数量: {count}  (dsn={dsn.rsplit("@", 1)[-1]})')
    finally:
        subprocess.run(['docker', 'stop', name], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default=str(DEFAULT_SOURCE))
    parser.add_argument('--output', default=str(DEFAULT_OUTPUT))
    parser.add_argument('--port', type=int, default=55433)
    parser.add_argument('--validate-pg16', action='store_true')
    parser.add_argument('--keep-sql', action='store_true')
    args = parser.parse_args()

    source = Path(args.source).expanduser().resolve()
    if not (source / 'backend' / 'database' / 'schema.py').is_file():
        raise SystemExit(f'不是 NEXORA 源码目录: {source}')
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    for tool in ('docker',):
        if shutil.which(tool) is None:
            raise SystemExit(f'缺少命令: {tool}')

    name = f'netops-schema-src-{os.getpid()}'
    password = secrets.token_urlsafe(16)
    try:
        print('启动临时 PostgreSQL 18 + pgvector ...')
        dsn = start_postgres(PG_IMAGE, name, password, args.port)
        print('在容器内安装 NEXORA 依赖并执行迁移（首次较慢）...')
        build_schema(source, dsn)
        print('导出 schema ...')
        sql = sanitize(dump_schema(name))
        output.write_text(sql, encoding='utf-8')
        print(f'已写入 {output} ({len(sql.splitlines())} 行)')
    finally:
        subprocess.run(['docker', 'stop', name], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)

    if args.validate_pg16:
        validate_pg16(output)
    return 0


if __name__ == '__main__':
    sys.exit(main())
