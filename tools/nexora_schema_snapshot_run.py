"""在临时容器内运行 NEXORA 迁移器，建出最终 schema。

由 ``tools/nexora_schema_snapshot.py`` 挂载进容器执行；不要直接在仓库里运行，
它依赖 NEXORA 自己的 backend 依赖树。
"""
import os
import sys

BACKEND = os.environ.get('NEXORA_BACKEND', '/src/backend')


def main():
    sys.path.insert(0, BACKEND)
    os.chdir(BACKEND)
    from database.schema import init_db

    init_db()
    print('NEXORA schema initialized')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())