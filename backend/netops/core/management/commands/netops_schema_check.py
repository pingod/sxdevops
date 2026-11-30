"""检查 nexora 库 schema 是否与吸收基线一致。"""
import json

from django.core.management.base import BaseCommand, CommandError

from netops.core.status import build_status


class Command(BaseCommand):
    help = '检查网络运维数据库与 schema 就绪状态'

    def add_arguments(self, parser):
        parser.add_argument('--json', action='store_true', help='输出 JSON')
        parser.add_argument('--allow-missing', action='store_true',
                            help='缺少表时仍返回 0（用于部署前检查）')

    def handle(self, *args, **options):
        status = build_status()
        database = status.get('database') or {}
        if options['json']:
            self.stdout.write(json.dumps(status, ensure_ascii=False, indent=2))
        else:
            state = '就绪' if database.get('ready') else '未就绪'
            self.stdout.write(f'netops schema: {state}')
            self.stdout.write(f'模块: {", ".join(status.get("modules") or [])}')
            if database.get('error'):
                self.stdout.write(f'错误: {database["error"]}')
            for name in database.get('missing_tables') or []:
                self.stdout.write(f'缺少表: {name}')
            for name in database.get('missing_extensions') or []:
                self.stdout.write(f'缺少扩展: {name}')
        if not database.get('ready') and not options['allow_missing']:
            raise CommandError('netops schema 未就绪')
        return None