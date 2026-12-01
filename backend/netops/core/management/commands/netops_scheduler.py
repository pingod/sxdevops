"""网络运维调度进程。

复用引擎的全局 AsyncIOScheduler（``netops.engine.core.scheduler_manager``），
启动后把数据库里启用的定时任务同步进来，并周期性刷新。
"""
import asyncio
import signal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

REFRESH_JOB_ID = 'netops_refresh_dynamic'


class Command(BaseCommand):
    help = '运行网络运维调度器（APScheduler）'

    def add_arguments(self, parser):
        parser.add_argument('--refresh-seconds', type=int, default=60,
                            help='重新同步数据库定时任务的间隔（秒）')
        parser.add_argument('--once', action='store_true',
                            help='同步一次后退出，不常驻')

    def handle(self, *args, **options):
        try:
            asyncio.run(self._run(
                refresh_seconds=max(int(options['refresh_seconds']), 5),
                once=bool(options['once']),
            ))
        except CommandError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise CommandError(f'netops scheduler 启动失败: {exc}') from exc

    def _register_inspection_master(self, scheduler):
        """注册巡检计划检查器；默认每分钟检查一次各计划的 cron 是否到期。"""
        from apscheduler.triggers.cron import CronTrigger

        from netops.automation.schedules import run_due_inspections

        expression = getattr(settings, 'NETOPS_INSPECTION_MASTER_CRON', '* * * * *')
        try:
            trigger = CronTrigger.from_crontab(expression, timezone=scheduler.timezone)
        except (ValueError, KeyError):
            self.stderr.write(f'巡检计划 cron 非法，使用每分钟检查: {expression}')
            trigger = CronTrigger(minute='*', timezone=scheduler.timezone)
        scheduler.add_job(
            run_due_inspections,
            trigger,
            id='netops_inspection_master',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
        )

    def _register_capacity_snapshot(self, scheduler):
        """每天生成一次容量快照，供容量历史趋势回看。"""
        from apscheduler.triggers.cron import CronTrigger

        from netops.monitoring.capacity_history_service import snapshot_daily

        expression = getattr(settings, 'NETOPS_CAPACITY_SNAPSHOT_CRON', '17 2 * * *')
        try:
            trigger = CronTrigger.from_crontab(expression, timezone=scheduler.timezone)
        except (ValueError, KeyError):
            self.stderr.write(f'容量快照 cron 非法，使用每日 02:17: {expression}')
            trigger = CronTrigger(hour=2, minute=17, timezone=scheduler.timezone)
        scheduler.add_job(
            snapshot_daily,
            trigger,
            id='netops_capacity_snapshot',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=3600,
        )

    def _register_sla_sweep(self, scheduler):
        """每分钟评估 SLA 时钟，并按通知开关投递违约/临期通知。"""
        from netops.tickets.sla import sweep

        scheduler.add_job(
            sweep,
            'interval',
            minutes=1,
            id='netops_sla_sweep',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=120,
        )

    def _register_rotation_sweep(self, scheduler):
        """每分钟检查一次凭据轮换计划，命中 schedule_hour/minute 时执行扫描。"""
        from netops.inventory.rotation import run_scheduled_rotation

        scheduler.add_job(
            run_scheduled_rotation,
            'interval',
            minutes=1,
            id='netops_rotation_sweep_master',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=120,
        )

    def _register_rotation_recovery(self, scheduler):
        """每分钟收敛崩溃进程遗留的凭据轮换任务。"""
        from netops.inventory.rotation import recover_stale_jobs

        scheduler.add_job(
            recover_stale_jobs,
            'interval',
            minutes=1,
            id='netops_rotation_recovery',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=120,
        )

    def _register_import_recovery(self, scheduler):
        """每分钟收敛重启后遗留的设备导入任务。"""
        from netops.inventory.import_jobs import recover_stale_jobs

        scheduler.add_job(
            recover_stale_jobs,
            'interval',
            minutes=1,
            id='netops_import_recovery',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=120,
        )

    def _register_incident_sync(self, scheduler):
        """按页面聚合规则同步故障事件，并联动新开/恢复通知。"""
        from apscheduler.triggers.cron import CronTrigger

        from netops.monitoring.incident_service import scheduled_sync

        expression = getattr(settings, 'NETOPS_INCIDENT_SYNC_CRON', '* * * * *')
        try:
            trigger = CronTrigger.from_crontab(expression, timezone=scheduler.timezone)
        except (ValueError, KeyError):
            self.stderr.write(f'故障事件同步 cron 非法，使用每分钟同步: {expression}')
            trigger = CronTrigger(minute='*', timezone=scheduler.timezone)
        scheduler.add_job(
            scheduled_sync,
            trigger,
            id='netops_incident_sync',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=120,
        )

    def _register_tacacs_collection(self, scheduler):
        """按 cron 增量采集 TACACS 记账日志；未配置路径时任务自行跳过。"""
        from apscheduler.triggers.cron import CronTrigger

        from netops.pam.tacacs import scheduled_collect

        expression = getattr(settings, 'NETOPS_TACACS_COLLECT_CRON', '*/5 * * * *')
        try:
            trigger = CronTrigger.from_crontab(expression, timezone=scheduler.timezone)
        except (ValueError, KeyError):
            self.stderr.write(f'TACACS 采集 cron 非法，使用每 5 分钟: {expression}')
            trigger = CronTrigger(minute='*/5', timezone=scheduler.timezone)
        scheduler.add_job(
            scheduled_collect,
            trigger,
            id='netops_tacacs_collection',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=240,
        )

    def _register_report_subscriptions(self, scheduler):
        """每分钟创建到期报表订阅并执行待推送/待重试记录。"""
        from netops.reporting.subscriptions import dispatch

        scheduler.add_job(
            dispatch,
            'interval',
            minutes=1,
            id='netops_report_subscriptions',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=120,
        )

    def _register_host_resource_sampler(self, scheduler):
        """每分钟记录宿主机资源采样，供监控总览的当前状态与趋势使用。"""
        from netops.monitoring.host_resources import sample_once

        scheduler.add_job(
            sample_once,
            'interval',
            minutes=1,
            id='netops_host_resource_sampler',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=120,
        )

    def _register_device_health_sampler(self, scheduler):
        """按配置间隔记录设备健康快照，供设备详情趋势与覆盖统计使用。"""
        from netops.monitoring.health_samples import sample_interval, sample_once

        scheduler.add_job(
            sample_once,
            'interval',
            seconds=sample_interval(),
            id='netops_device_health_sampler',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=120,
        )

    async def _run(self, *, refresh_seconds, once):
        from netops.engine.core.scheduler_manager import scheduler
        from netops.engine.services.scheduler_service import sync_scheduler_jobs

        sync_scheduler_jobs(scheduler)
        self._register_inspection_master(scheduler)
        self._register_rotation_sweep(scheduler)
        self._register_rotation_recovery(scheduler)
        self._register_import_recovery(scheduler)
        self._register_capacity_snapshot(scheduler)
        self._register_sla_sweep(scheduler)
        self._register_incident_sync(scheduler)
        self._register_tacacs_collection(scheduler)
        self._register_report_subscriptions(scheduler)
        self._register_host_resource_sampler(scheduler)
        self._register_device_health_sampler(scheduler)
        job_count = len(scheduler.get_jobs())
        self.stdout.write(f'netops scheduler 同步完成，任务数: {job_count}')
        if once:
            return

        scheduler.start()
        scheduler.add_job(
            sync_scheduler_jobs,
            'interval',
            seconds=refresh_seconds,
            args=[scheduler],
            id=REFRESH_JOB_ID,
            replace_existing=True,
            max_instances=1,
        )

        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                loop.add_signal_handler(sig, stop_event.set)
            except NotImplementedError:  # pragma: no cover - Windows 无信号处理
                pass
        self.stdout.write('netops scheduler 已启动')
        try:
            await stop_event.wait()
        finally:
            scheduler.shutdown(wait=False)
            self.stdout.write('netops scheduler 已停止')