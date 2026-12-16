#!/usr/bin/env python3
"""把本地 NEXORA（Release-netops）后端引擎 vendored 进 backend/netops/engine。

只复制被 SxDevOps 吸收所需的包，并把引擎内部的顶层导入改写到
``netops.engine.*`` 命名空间，避免 ``core`` / ``services`` / ``api`` 这类
通用顶层名与 Django 或三方包互相遮蔽。

不复制：``api/``（HTTP 层按波次改写为 DRF）、``ai/api/``（FastAPI 路由）、
``tests/``、``main.py``、``database/migrations/``（schema 由 Django 基线迁移承载）。

用法:
    python tools/vendor_nexora_engine.py [--source ~/githome/Release-netops]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEST = REPO_ROOT / 'backend' / 'netops' / 'engine'
MANIFEST = REPO_ROOT / 'integrations' / 'nexora' / 'engine-manifest.json'

# 顶层包 -> 额外排除的相对路径
PACKAGES = {
    'services': [],
    'core': [],
    'database': ['migrations'],
    'drivers': [],
    'collectors': [],
    'schemas': [],
    'domain': [],
    'repository': [],
    'engine': [],
    'puresnmp_plugins': [],
    'scripts': [],
    'models': [],
    'ai': ['api'],
}

ASSET_COPIES = [
    ('assets/catalog', 'backend/netops/assets/catalog'),
    ('docs/knowledge-engine/catalog', 'backend/netops/docs/knowledge-engine/catalog'),
    ('data/textfsm_templates', 'backend/netops/release-textfsm-templates'),
]

# 巡检报告模板随引擎进入 netops/engine/templates。上游同目录下的 simhei.ttf
# 是专有字体，不随仓库分发；部署镜像改为安装 fonts-wqy-microhei。
REPORT_TEMPLATE_FILES = (
    'inspection_report.html.j2',
    'inspection_report_pdf.html.j2',
)

IMPORT_PACKAGES = (
    'services|core|database|drivers|collectors|schemas|domain|repository|'
    'engine|puresnmp_plugins|scripts|models|ai'
)
FROM_RE = re.compile(
    rf'^(?P<indent>\s*)from (?P<pkg>{IMPORT_PACKAGES})(?P<sub>(?:\.[\w.]+)?) import ',
    re.MULTILINE,
)
IMPORT_RE = re.compile(
    rf'^(?P<indent>\s*)import (?P<pkg>{IMPORT_PACKAGES})(?P<sub>(?:\.[\w.]+)?)'
    rf'(?P<alias>\s+as\s+\w+)?\s*$',
    re.MULTILINE,
)
PLAYBOOK_IMPORT = re.compile(
    r'^(?P<indent>\s*)from api\.playbooks\.scenarios import '
)
CELERY_APP_IMPORT = re.compile(
    r'^(?P<indent>\s*)from celery_app import '
)
BUILTIN_SCENARIOS_IMPORT = re.compile(
    r'^(?P<indent>\s*)from \.builtin_scenarios import '
)
EXTRA_MODULE_COPIES = [
    ('api/playbooks/scenarios.py', 'playbook_scenarios.py'),
    ('api/playbooks/builtin_scenarios.py', 'builtin_scenarios.py'),
    ('celery_app.py', 'celery_app.py'),
    # 配置备份执行器（run_scheduled_backup 及其存储/运行记录辅助函数）仍留在
    # FastAPI 模块里；原样 vendored 后由 DRF 视图与 worker 直接调用。
    ('api/configs.py', 'config_backup_runner.py'),
]
# 上游增量 schema 迁移随引擎 vendored，由 Django 迁移 0033 按顺序执行。
# 完整基线仍由 backend/netops/schema/nexora_schema.sql 承载。
MIGRATION_FILES = [
    'm0348_user_ai_copilot_grant',
    'm0349_ai_message_scope_fingerprint',
    'm0350_ai_provider_proxy_auth',
    'm0351_spatial_locations_foundation',
    'm0352_spatial_plans_and_layouts',
    'm0353_fiber_resources_and_tracing',
    'm0354_spatial_layout_facility_types',
    'm0355_spatial_layout_fiber_tray',
    'm0356_snmp_collection_timeout',
    'm0357_stack_member_rack_placements',
    'm0358_pam_access_endpoints',
    'm0359_outbound_probe_packet_counts',
    'm0360_wan_endpoint_role_context',
    'm0361_wan_endpoint_measurement_samples',
    'm0362_wan_probe_executor_context',
    'm0363_wan_logical_services',
    'm0364_wan_service_schema_repair',
    'm0365_recover_renamed_default_site',
    'm0366_outbound_probe_unknown_measurements',
    'm0367_wan_probe_queue',
    'm0368_wan_nqa_results',
    'm0369_wan_nqa_h3c_adapter',
    'm0370_wan_circuit_archived_at',
]
# (相对 backend/netops/engine 的路径, 原文, 替换)；锚点缺失时直接失败。
TEXT_PATCHES = [
    (
        'database/schema.py',
        'def init_db():\n    global _db_initialized\n    if _db_initialized:\n        return\n',
        'def init_db():\n    global _db_initialized\n    if _db_initialized:\n        return\n'
        "    if os.environ.get('NETOPS_SCHEMA_MANAGED', '').strip().lower() in ('1', 'true', 'yes'):\n"
        '        _db_initialized = True\n'
        '        return\n',
    ),
    (
        'services/inspection_service.py',
        "                'SELECT * FROM inspection_correlation_rules WHERE enabled = 1'\n",
        "                'SELECT * FROM inspection_correlation_rules WHERE enabled = 1 '\n"
        "                'ORDER BY priority ASC, id ASC'\n",
    ),
    (
        'services/storage_service.py',
        '    encrypted_access_key = str(_row_value(row, "access_key_id_encrypted", "") or "")\n'
        '    encrypted_secret_key = str(_row_value(row, "secret_access_key_encrypted", "") or "")\n'
        '    try:\n'
        '        access_key = decrypt_credential(encrypted_access_key)\n'
        '        secret_key = decrypt_credential(encrypted_secret_key)\n'
        '    except Exception as exc:\n'
        '        raise StorageError("Storage provider credentials could not be decrypted") from exc\n'
        '    if (encrypted_access_key and access_key is None) or (encrypted_secret_key and secret_key is None):\n'
        '        raise StorageError("Storage provider credentials could not be decrypted")\n'
        '    if not str(access_key or "").strip() or not str(secret_key or "").strip():\n'
        '        raise StorageError("Storage provider credentials are not configured")\n',
        '    encrypted_access_key = str(_row_value(row, "access_key_id_encrypted", "") or "")\n'
        '    encrypted_secret_key = str(_row_value(row, "secret_access_key_encrypted", "") or "")\n'
        '    backend = str(_row_value(row, "backend", "s3") or "s3").strip().lower()\n'
        '    if not encrypted_access_key and not encrypted_secret_key and backend == "local":\n'
        '        # 本地文件系统 Provider 不需要访问密钥。\n'
        '        access_key = secret_key = ""\n'
        '    else:\n'
        '        try:\n'
        '            access_key = decrypt_credential(encrypted_access_key)\n'
        '            secret_key = decrypt_credential(encrypted_secret_key)\n'
        '        except Exception as exc:\n'
        '            raise StorageError("Storage provider credentials could not be decrypted") from exc\n'
        '        if (encrypted_access_key and access_key is None) or (encrypted_secret_key and secret_key is None):\n'
        '            raise StorageError("Storage provider credentials could not be decrypted")\n'
        '        if backend == "s3" and (\n'
        '            not str(access_key or "").strip() or not str(secret_key or "").strip()\n'
        '        ):\n'
        '            raise StorageError("Storage provider credentials are not configured")\n',
    ),
    (
        'services/ip_locator_service.py',
        '    init_db()\n\n# 模块加载时建表\ntry:\n    _ensure_arp_cache_table()\n'
        'except Exception:\n    logger.warning("[IPLocator] arp_cache table init deferred")\n',
        '    # 表结构由 Django migration 管理，运行时不再触发 init_db。\n'
        '    return None\n\n# 模块加载时不再建表。\n',
    ),
]
PG_VERSION_PATCH = (
    'SUPPORTED_POSTGRES_MAJOR_VERSION = 18\n',
    'SUPPORTED_POSTGRES_MAJOR_VERSION = 18\n'
    '# SxDevOps 吸收部署允许在 PG16 上运行（NEXORA 的 18 版本要求是启动策略）。\n'
    'SUPPORTED_POSTGRES_MAJOR_VERSIONS = (16, 17, 18)\n',
)
PG_CHECK_PATCH = (
    '    if major_version != SUPPORTED_POSTGRES_MAJOR_VERSION:\n',
    '    if major_version not in SUPPORTED_POSTGRES_MAJOR_VERSIONS:\n',
)


def run(cmd: list[str], cwd: Path | None = None) -> str:
    return subprocess.run(
        cmd, cwd=cwd, check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ).stdout.strip()


def copy_package(source: Path, name: str, excludes: list[str]) -> int:
    src = source / 'backend' / name
    if not src.is_dir():
        raise SystemExit(f'缺少源码包: {src}')
    dst = DEST / name
    ignore = shutil.ignore_patterns(
        '__pycache__', '*.pyc', '.pytest_cache', 'tests', 'test_*.py', *excludes
    )
    shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)
    return sum(1 for _ in dst.rglob('*.py'))


def rewrite_imports(path: Path) -> int:
    text = path.read_text(encoding='utf-8')
    if not (FROM_RE.search(text) or IMPORT_RE.search(text)
            or PLAYBOOK_IMPORT.search(text) or CELERY_APP_IMPORT.search(text)
            or BUILTIN_SCENARIOS_IMPORT.search(text)):
        return 0
    changed = 0
    out: list[str] = []
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith('#') or 'netops.engine.' in line:
            out.append(line)
            continue
        new_lines = [line]
        if PLAYBOOK_IMPORT.match(line):
            new_lines = [line.replace(
                'from api.playbooks.scenarios import',
                'from netops.engine.playbook_scenarios import', 1,
            )]
        elif CELERY_APP_IMPORT.match(line):
            new_lines = [line.replace(
                'from celery_app import',
                'from netops.engine.celery_app import', 1,
            )]
        elif BUILTIN_SCENARIOS_IMPORT.match(line):
            new_lines = [line.replace(
                'from .builtin_scenarios import',
                'from netops.engine.builtin_scenarios import', 1,
            )]
        else:
            match = FROM_RE.match(line)
            if match:
                new_lines = [
                    f"{match.group('indent')}from netops.engine.{match.group('pkg')}"
                    f"{match.group('sub')} import " + line[match.end():]
                ]
            else:
                match = IMPORT_RE.match(line.rstrip('\n'))
                if match:
                    indent = match.group('indent')
                    pkg = match.group('pkg')
                    sub = match.group('sub')
                    alias = match.group('alias')
                    if sub and not alias:
                        # import services.x 依赖首段名字做属性访问，补一个同名别名。
                        new_lines = [
                            f'{indent}import netops.engine.{pkg}{sub}\n',
                            f'{indent}{pkg} = netops.engine.{pkg}\n',
                        ]
                    else:
                        suffix = alias or (' as ' + pkg)
                        new_lines = [
                            f'{indent}import netops.engine.{pkg}{sub}{suffix}\n'
                        ]
        if new_lines != [line]:
            changed += 1
        out.extend(new_lines)
    if changed:
        path.write_text(''.join(out), encoding='utf-8')
    return changed


def apply_text_patches() -> None:
    for relpath, old, new in TEXT_PATCHES:
        path = DEST / relpath
        text = path.read_text(encoding='utf-8')
        if new in text:
            continue
        if old not in text:
            raise SystemExit(f'补丁锚点缺失: {path}')
        path.write_text(text.replace(old, new, 1), encoding='utf-8')


def patch_pg_version(path: Path) -> None:
    text = path.read_text(encoding='utf-8')
    if 'SUPPORTED_POSTGRES_MAJOR_VERSIONS' in text:
        return
    for old, new in (PG_VERSION_PATCH, PG_CHECK_PATCH):
        if old not in text:
            raise SystemExit(f'PG 版本检查补丁锚点缺失: {path}')
        text = text.replace(old, new, 1)
    path.write_text(text, encoding='utf-8')


def ensure_init_files() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / '__init__.py').touch()
    for name in PACKAGES:
        init = DEST / name / '__init__.py'
        if not init.exists():
            init.touch()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--source', default=os.environ.get('NETOPS_SOURCE_DIR', str(REPO_ROOT.parent / 'Release-netops')),
    )
    parser.add_argument('--keep', action='store_true', help='保留目标目录，仅覆盖文件')
    parser.add_argument('--commit', default='', help='源码压缩包没有 .git 时指定上游 commit')
    parser.add_argument('--describe', default='', help='源码压缩包没有 .git 时指定上游版本标识')
    args = parser.parse_args()

    source = Path(args.source).expanduser().resolve()
    if not (source / 'backend' / 'services').is_dir():
        raise SystemExit(f'不是 NEXORA 源码目录: {source}')

    if DEST.exists() and not args.keep:
        shutil.rmtree(DEST)
    DEST.mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {}
    for name, excludes in PACKAGES.items():
        counts[name] = copy_package(source, name, excludes)
        print(f'  copied {name}: {counts[name]} files')

    # 引擎依赖的少量顶层模块（不在包目录里）
    for rel_src, dst_name in EXTRA_MODULE_COPIES:
        src = source / 'backend' / rel_src
        if not src.is_file():
            raise SystemExit(f'缺少引擎模块: {src}')
        shutil.copy2(src, DEST / dst_name)

    migration_dst = DEST / 'database' / 'migrations'
    migration_dst.mkdir(parents=True, exist_ok=True)
    (migration_dst / '__init__.py').touch()
    for name in MIGRATION_FILES:
        src = source / 'backend' / 'database' / 'migrations' / f'{name}.py'
        if not src.is_file():
            raise SystemExit(f'缺少上游 schema 迁移: {src}')
        shutil.copy2(src, migration_dst / f'{name}.py')
    print(f'  copied schema migrations: {len(MIGRATION_FILES)}')

    # LibreNMS 规则/MIB 运行时数据随引擎一起 vendored（路径为 engine/vendor/librenms）。
    vendor_src = source / 'backend' / 'vendor'
    if vendor_src.is_dir():
        shutil.copytree(
            vendor_src, DEST / 'vendor', dirs_exist_ok=True,
            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'),
        )
        print(f'  copied vendor assets: {vendor_src}')

    if not (DEST / 'ai' / 'api').exists():
        # ai/api 是 FastAPI 路由层，不随引擎进入吸收部署；保留空包避免相对导入报错。
        (DEST / 'ai' / 'api').mkdir(exist_ok=True)
        (DEST / 'ai' / 'api' / '__init__.py').touch()

    ensure_init_files()

    rewritten = 0
    py_files = 0
    for path in DEST.rglob('*.py'):
        py_files += 1
        rewritten += rewrite_imports(path)

    report_template_dir = DEST / 'templates'
    report_template_dir.mkdir(parents=True, exist_ok=True)
    for name in REPORT_TEMPLATE_FILES:
        src = source / 'backend' / 'templates' / name
        if not src.is_file():
            raise SystemExit(f'缺少报告模板: {src}')
        shutil.copy2(src, report_template_dir / name)
        print(f'  copied template {name}')

    patch_pg_version(DEST / 'database' / 'schema.py')
    apply_text_patches()

    local_patch = REPO_ROOT / 'integrations' / 'nexora' / 'local-engine.patch'
    if local_patch.is_file():
        applied = subprocess.run(
            ['patch', '-p1', '--batch', '--forward', '-d', str(DEST)],
            input=local_patch.read_text(encoding='utf-8'),
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        if applied.returncode != 0:
            raise SystemExit(f'本地引擎补丁应用失败: {applied.stdout[-2000:]}')
        print(f'  applied local engine patch: {local_patch.relative_to(REPO_ROOT)}')

    for rel_src, rel_dst in ASSET_COPIES:
        src = source / rel_src
        dst = REPO_ROOT / rel_dst
        if not src.is_dir():
            print(f'  skip asset (missing): {rel_src}')
            continue
        if dst.exists():
            shutil.rmtree(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dst)
        print(f'  copied asset {rel_src} -> {rel_dst}')

    try:
        commit = run(['git', '-C', str(source), 'rev-parse', 'HEAD'])
        describe = run(['git', '-C', str(source), 'describe', '--tags', '--always'])
    except (subprocess.CalledProcessError, FileNotFoundError):
        commit = args.commit or os.environ.get('NETOPS_SOURCE_COMMIT', 'unknown')
        describe = args.describe or os.environ.get('NETOPS_SOURCE_DESCRIBE', commit[:8])

    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps({
        'source': 'Release-netops (NEXORA)',
        'license': 'Apache-2.0',
        'commit': commit,
        'describe': describe,
        'vendored_packages': sorted(PACKAGES),
        'vendored_modules': [dst for _, dst in EXTRA_MODULE_COPIES],
        'excluded': ['api/', 'ai/api/', 'tests/', 'main.py', 'database/migrations/'],
        'files_copied': counts,
        'python_files': py_files,
        'import_lines_rewritten': rewritten,
        'patches': [
            'imports -> netops.engine.*',
            'api.playbooks.scenarios -> netops.engine.playbook_scenarios',
            'api.playbooks.builtin_scenarios -> netops.engine.builtin_scenarios',
            'celery_app -> netops.engine.celery_app',
            'database/schema.py: PG 16-18 版本检查',
            'database/schema.py: NETOPS_SCHEMA_MANAGED 时跳过 init_db',
            'services/ip_locator_service.py: 移除 import 期 init_db 调用',
            'services/storage_service.py: 本地 Provider 允许空凭据',
            'database/migrations/m0348-m0370: 随引擎 vendored，由 Django 迁移 0033 执行',
            'integrations/nexora/local-engine.patch: sxdevops 本地引擎补丁',
        ],
    }, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    compilecheck = subprocess.run(
        [sys.executable, '-m', 'compileall', '-q', str(DEST)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    print(f'  compileall exit={compilecheck.returncode} files={py_files} imports_rewritten={rewritten}')
    if compilecheck.returncode != 0:
        print(compilecheck.stdout[-4000:])
        return compilecheck.returncode
    print(f'manifest: {MANIFEST.relative_to(REPO_ROOT)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())