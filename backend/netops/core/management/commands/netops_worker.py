"""网络运维后台作业进程。

常驻循环执行 ``netops.core.jobs`` 里注册的处理器；Wave 0 还没有处理器，
命令只做数据库连通性检查并保持心跳，方便 Compose 的 healthcheck 与日志观察。
"""
import logging
import signal
import time

from django.core.management.base import BaseCommand, CommandError

from netops.core import jobs
from netops.core.db import engine_connection

logger = logging.getLogger('netops.worker')


class Command(BaseCommand):
    help = '运行网络运维后台作业 worker'

    def add_arguments(self, parser):
        parser.add_argument('--interval', type=float, default=5.0,
                            help='空闲时的轮询间隔（秒）')
        parser.add_argument('--once', action='store_true',
                            help='只执行一轮后退出')
        parser.add_argument('--max-iterations', type=int, default=0,
                            help='最多执行多少轮，0 表示不限')

    def _recover_orphaned_backups(self):
        """worker 重启后把上一进程遗留的 running 备份收敛为 failed。"""
        from netops import features

        if not features.module_enabled('config'):
            return 0
        try:
            from netops.config.runner import recover_orphaned_runs, worker_id

            with engine_connection() as conn:
                return int(recover_orphaned_runs(conn, current_worker=worker_id()) or 0)
        except Exception:  # noqa: BLE001 - 收敛失败不阻止 worker 启动
            logger.warning('配置备份中断记录收敛失败', exc_info=True)
            return 0

    def handle(self, *args, **options):
        try:
            with engine_connection() as conn:
                conn.execute('SELECT 1').fetchone()
        except Exception as exc:  # noqa: BLE001
            raise CommandError(f'netops 数据库不可用: {exc}') from exc

        recovered = self._recover_orphaned_backups()
        if recovered:
            self.stdout.write(f'已收敛 {recovered} 条中断的配置备份记录')

        registered = sorted(jobs.handlers())
        self.stdout.write(
            f'netops worker 启动，已注册作业: {", ".join(registered) or "无"}'
        )

        stopping = {'value': False}

        def _stop(signum, frame):
            stopping['value'] = True

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)

        interval = max(float(options['interval']), 0.5)
        max_iterations = max(int(options['max_iterations'] or 0), 0)
        iterations = 0
        while not stopping['value']:
            processed = jobs.drain_once()
            iterations += 1
            if processed:
                self.stdout.write(f'netops worker 处理作业 {processed} 个')
            if options['once'] or (max_iterations and iterations >= max_iterations):
                break
            deadline = time.monotonic() + interval
            while not stopping['value'] and time.monotonic() < deadline:
                time.sleep(min(0.5, max(deadline - time.monotonic(), 0)))
        self.stdout.write('netops worker 已停止')