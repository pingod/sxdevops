#!/usr/bin/env python3
"""导入冒烟测试：逐个 import backend/netops/engine 下的模块。

用法（在镜像或虚拟环境里，保证依赖齐全）:
    PYTHONPATH=backend DATABASE_URL=postgresql://u:p@127.0.0.1:5432/nexora \\
        python tools/smoke_nexora_engine.py [--allow module ...]

默认忽略 ``engine/scripts``（一次性运维脚本）与 ``ai/api``（FastAPI 路由层）。
退出码非 0 表示存在导入失败，输出会按模块列出首个异常。
"""
from __future__ import annotations

import argparse
import importlib
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ENGINE = REPO_ROOT / 'backend' / 'netops' / 'engine'

DEFAULT_IGNORE_PREFIXES = (
    'netops.engine.scripts.',
    'netops.engine.ai.api.',
    # 上游遗留模块：engine/base.py 没有 ExecutionProvider，NEXORA 自身也未引用。
    'netops.engine.engine.factory',
    'netops.engine.engine.local',
)


def module_name(path: Path) -> str:
    rel = path.relative_to(REPO_ROOT / 'backend').with_suffix('')
    parts = [p for p in rel.parts if p != '__init__']
    return '.'.join(parts)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--allow', nargs='*', default=[],
                        help='允许失败的模块前缀')
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args()

    os.environ.setdefault('PYTHONPATH', str(REPO_ROOT / 'backend'))
    os.environ.setdefault(
        'DATABASE_URL', 'postgresql://nexora:nexora@127.0.0.1:5432/nexora')
    sys.path.insert(0, str(REPO_ROOT / 'backend'))

    modules = sorted(
        module_name(p) for p in ENGINE.rglob('*.py')
        if p.name != '__init__.py'
    )
    failures: list[tuple[str, str]] = []
    ignored = 0
    for name in modules:
        if name.startswith(DEFAULT_IGNORE_PREFIXES) or any(
            name.startswith(prefix) for prefix in args.allow
        ):
            ignored += 1
            continue
        try:
            importlib.import_module(name)
        except Exception as exc:  # noqa: BLE001 - 冒烟测试需要列出所有失败
            failures.append((name, f'{type(exc).__name__}: {exc}'))
            if not args.quiet:
                print(f'FAIL {name}: {type(exc).__name__}: {exc}')

    print(f'\nmodules={len(modules)} ignored={ignored} '
          f'ok={len(modules) - ignored - len(failures)} failures={len(failures)}')
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())