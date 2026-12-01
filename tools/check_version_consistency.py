#!/usr/bin/env python3
"""校验项目版本号在各发布位置保持一致。

用法：python tools/check_version_consistency.py
以 frontend/package.json 的 version 为准，检查 README、Compose、Kubernetes 清单、
发布说明与文档索引；任一不一致时返回非零退出码。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


def main() -> int:
    version = json.loads(_read('frontend/package.json'))['version']
    tag = f'v{version}'
    problems: list[str] = []

    readme = _read('README.md')
    if f'Version-{tag}-' not in readme:
        problems.append(f'README.md 版本徽章不是 {tag}')
    if f'releases/tag/{tag}' not in readme:
        problems.append(f'README.md 版本链接不是 {tag}')
    if f'平台版本使用 `{tag}`' not in readme:
        problems.append(f'README.md 平台版本说明不是 {tag}')
    if f'sxdevops:{tag}' not in readme:
        problems.append(f'README.md Kubernetes 示例镜像不是 {tag}')

    for compose in ('docker-compose.yml', 'docker-compose.mysql.yml'):
        text = _read(compose)
        expected = f'${{SXDEVOPS_IMAGE_TAG:-{tag}}}'
        if expected not in text:
            problems.append(f'{compose} 应用镜像默认标签不是 {expected}')
        if 'image: sxdevops:latest' in text:
            problems.append(f'{compose} 仍有未固定版本的 sxdevops:latest')

    for manifest in ('k8s/sxdevops.yaml', 'k8s/sxdevops-mysql.yaml'):
        text = _read(manifest)
        if f'sxdevops:{tag}' not in text:
            problems.append(f'{manifest} 应用镜像不是 {tag}')
        if 'sxdevops:latest' in text:
            problems.append(f'{manifest} 仍有未固定版本的 sxdevops:latest')

    if f'{tag}' not in _read('k8s/test_deploy.py'):
        problems.append(f'k8s/test_deploy.py 预期镜像不是 {tag}')

    if not (ROOT / 'docs' / 'releases' / f'{tag}.md').is_file():
        problems.append(f'缺少发布说明 docs/releases/{tag}.md')
    if f'releases/{tag}.md' not in _read('docs/README.md'):
        problems.append(f'docs/README.md 未索引 releases/{tag}.md')

    lock = json.loads(_read('frontend/package-lock.json'))
    if lock.get('version') != version:
        problems.append(f'frontend/package-lock.json 版本不是 {version}')

    if problems:
        print(f'版本一致性检查失败（基准 {tag}）：')
        for problem in problems:
            print(f'  - {problem}')
        return 1
    print(f'版本一致性检查通过：{tag}')
    return 0


if __name__ == '__main__':
    sys.exit(main())