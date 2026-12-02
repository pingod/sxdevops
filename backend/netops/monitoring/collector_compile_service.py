"""采集器配置编译与下发。

控制面把在线设备、采集计划、SNMP 模块/变体与凭据编译成版本化
snmp_exporter/vmagent 配置包，写入 `monitoring_config_versions` 与
`monitoring_target_snapshots`；发布时把版本包复制到采集器运行目录并
（可选）触发 snmp-exporter 热加载。凭据只进入受保护的配置文件，
不进入接口响应、清单或日志。
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

from django.conf import settings

TENANT_ID = 'tenant-default'
DEFAULT_RELOAD_TIMEOUT = 3


class ReloadPending(RuntimeError):
    """配置文件已发布，但 snmp-exporter 热加载尚未成功。"""

    status_code = 503


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _artifact_root():
    value = getattr(settings, 'NETOPS_MONITORING_ARTIFACT_ROOT', '')
    if not value:
        from django.conf import settings as django_settings

        value = str(Path(django_settings.BASE_DIR) / 'netops' / 'data' / 'monitoring' / 'artifacts')
    return Path(value)


def _reload_url():
    return str(
        os.getenv('NETOPS_SNMP_EXPORTER_RELOAD_URL', '').strip()
        or getattr(settings, 'NETOPS_SNMP_EXPORTER_RELOAD_URL', '')
        or ''
    )


def _reload_exporter():
    """按配置触发 snmp-exporter 热加载；未配置时返回 not_configured。"""
    url = _reload_url()
    if not url:
        return {'status': 'not_configured'}
    request = Request(url, method='POST')
    try:
        opener = build_opener(ProxyHandler({}))
        with opener.open(request, timeout=DEFAULT_RELOAD_TIMEOUT) as response:
            code = int(response.status)
    except Exception as exc:  # noqa: BLE001 - 热加载失败只返回状态
        raise ReloadPending(f'SNMP_EXPORTER_RELOAD_PENDING: {exc}') from exc
    if not 200 <= code < 300:
        raise ReloadPending(f'SNMP_EXPORTER_RELOAD_PENDING: HTTP {code}')
    return {'status': 'reloaded'}


def _row(value):
    return value if isinstance(value, dict) else dict(value)


def _get_collector(conn, collector_id):
    row = conn.execute(
        'SELECT * FROM monitoring_collectors WHERE id = ?', (str(collector_id),),
    ).fetchone()
    if not row:
        raise LookupError('采集器不存在。')
    return _row(row)


def _collector_enabled(collector):
    return bool(int(collector.get('enabled') or 0))


def _load_devices(conn):
    sql = """
        SELECT d.*,
               COALESCE(profile.verification_status, '') AS snmp_profile_verification_status,
               COALESCE(NULLIF(s.site_name, ''), NULLIF(s.site_code, ''), '') AS site_name
          FROM devices d
          LEFT JOIN snmp_metric_profiles profile
            ON profile.id = d.snmp_metric_profile_id
          LEFT JOIN sites s
            ON (s.id = d.site_id OR s.id = d.site OR s.site_code = d.site
                OR s.site_name = d.site)
         WHERE d.status IS NULL OR LOWER(d.status) = 'online'
    """
    try:
        return [_row(row) for row in conn.execute(sql).fetchall()]
    except Exception:  # noqa: BLE001 - 兼容尚未补齐站点/档案列的旧库
        conn.rollback()
        return [
            _row(row) for row in conn.execute(
                "SELECT * FROM devices WHERE status IS NULL OR LOWER(status) = 'online'",
            ).fetchall()
        ]


def _load_servers(conn):
    sql = """
        SELECT id, 'server' AS asset_type, management_ip, hostname, platform,
               status, site_id, 'tenant-default' AS tenant_id
          FROM physical_assets
         WHERE asset_type = 'server'
           AND (status IS NULL OR status IN ('active', 'in_production', 'online'))
    """
    try:
        return [_row(row) for row in conn.execute(sql).fetchall()]
    except Exception:  # noqa: BLE001 - 服务器目标为可选增强
        conn.rollback()
        return []


def _load_interface_profiles(conn):
    sql = """
        SELECT COALESCE(d.asset_id, d.id) AS asset_id,
               i.interface_name, i.interface_role,
               i.utilization_warn_pct, i.utilization_high_pct,
               i.utilization_critical_pct
          FROM interfaces i
          JOIN devices d ON d.id = i.device_id
         WHERE d.status IS NULL OR LOWER(d.status) = 'online'
    """
    try:
        return [_row(row) for row in conn.execute(sql).fetchall()]
    except Exception:  # noqa: BLE001 - 接口阈值缺失时使用采集器默认值
        conn.rollback()
        return []


def _load_credentials(conn):
    from netops.engine.core.crypto import decrypt_credential

    try:
        rows = conn.execute(
            '''SELECT id, credential_type, username, snmp_community,
                      encrypted_password, snmp_security_level,
                      snmp_auth_protocol, snmp_auth_password,
                      snmp_priv_protocol, snmp_priv_password,
                      snmp_context_name
                 FROM credentials''',
        ).fetchall()
    except Exception:  # noqa: BLE001 - 旧库可能缺少 SNMPv3 列
        conn.rollback()
        rows = conn.execute(
            'SELECT id, credential_type, username, snmp_community, encrypted_password '
            'FROM credentials',
        ).fetchall()
    credentials = []
    for value in rows:
        item = _row(value)
        item['community'] = decrypt_credential(item.pop('snmp_community', '') or '') or ''
        item['password'] = decrypt_credential(item.pop('encrypted_password', '') or '') or ''
        item['auth_protocol'] = item.pop('snmp_auth_protocol', 'SHA') or 'SHA'
        item['security_level'] = item.pop('snmp_security_level', 'authPriv') or 'authPriv'
        item['priv_protocol'] = item.pop('snmp_priv_protocol', 'AES') or 'AES'
        item['context_name'] = item.pop('snmp_context_name', '') or ''
        item['priv_password'] = decrypt_credential(item.pop('snmp_priv_password', '') or '') or ''
        item['auth_password'] = decrypt_credential(item.pop('snmp_auth_password', '') or '') or ''
        if item['auth_password']:
            item['password'] = item['auth_password']
        credentials.append(item)
    return credentials


def load_compile_inputs(conn, collector_id):
    """加载编译所需输入，返回与引擎 `build_assignments` 对齐的七元组。"""
    from netops.engine.services.monitoring_compiler import opaque_auth_alias
    from netops.engine.services.vault_service import resolve_collector_credentials

    devices = _load_devices(conn)
    servers = _load_servers(conn)
    interface_profiles = _load_interface_profiles(conn)
    modules = [_row(row) for row in conn.execute(
        'SELECT * FROM snmp_modules WHERE enabled = 1',
    ).fetchall()]
    variants = [_row(row) for row in conn.execute(
        'SELECT * FROM snmp_module_variants WHERE enabled = 1',
    ).fetchall()]
    collectors = [_row(row) for row in conn.execute(
        'SELECT * FROM monitoring_collectors WHERE enabled = 1',
    ).fetchall()]
    plans = [_row(row) for row in conn.execute(
        'SELECT * FROM monitoring_collection_plans WHERE enabled = 1',
    ).fetchall()]
    credentials = _load_credentials(conn)
    aliases = {
        str(item['id']): opaque_auth_alias(str(item['id']))
        for item in credentials if item.get('id')
    }
    credentials_by_id = {str(item.get('id') or ''): item for item in credentials}

    snmp_devices = []
    for device in devices:
        if str(device.get('role') or '').lower() == 'server':
            continue
        device.setdefault('collector_id', collector_id)
        device.setdefault('tag_ids', [])
        try:
            resolved = resolve_collector_credentials(device)
            snmp = resolved.get('snmp') or {}
            credential_id = str(device.get('snmp_credential_id') or '')
            community = str(snmp.get('community') or '')
            if not credential_id and community:
                asset_key = str(device.get('asset_id') or device.get('id') or '')
                credential_id = f'inline-snmp-{opaque_auth_alias(asset_key)}'
                device['snmp_credential_id'] = credential_id
                credentials.append({
                    'id': credential_id,
                    'credential_type': 'snmpv2',
                    'community': community,
                })
                aliases[credential_id] = opaque_auth_alias(credential_id)
            bound = credentials_by_id.get(credential_id)
            if bound and community:
                bound['community'] = community
            auth_alias = str(device.get('auth_alias') or aliases.get(credential_id) or '')
            if auth_alias:
                device['auth_alias'] = auth_alias
            if auth_alias or (credential_id and credential_id in aliases):
                snmp_devices.append(device)
        except Exception:  # noqa: BLE001 - 单台凭据异常交给编译校验标记
            continue
    return (
        snmp_devices, plans, modules, variants, collectors, credentials,
        aliases, servers, interface_profiles,
    )


def _next_version(conn, collector_id, requested):
    row = conn.execute(
        'SELECT COALESCE(MAX(config_version), 0) AS version '
        'FROM monitoring_config_versions WHERE collector_id = ?',
        (str(collector_id),),
    ).fetchone()
    current = int((_row(row).get('version') if row else 0) or 0)
    if requested in (None, ''):
        return current + 1
    try:
        version = int(requested)
    except (TypeError, ValueError):
        raise ValueError('config_version 必须是正整数') from None
    if isinstance(requested, bool) or version < 1:
        raise ValueError('config_version 必须是正整数')
    return version


def compile_collector(conn, collector_id, requested_version=None, actor=''):
    """把控制面配置编译成版本化配置包并落库。"""
    from netops.engine.services.monitoring_compiler import (
        build_assignments,
        compile_artifact,
        validate_artifact,
        validate_assignments,
    )

    collector = _get_collector(conn, collector_id)
    collector_type = str(collector.get('collector_type') or 'LOCAL').strip().upper()
    enabled = _collector_enabled(collector)
    inputs = load_compile_inputs(conn, collector_id)
    devices, plans, modules, variants, collectors, credentials, aliases, servers, profiles = inputs
    if enabled:
        assignments = build_assignments(
            devices, plans, modules, variants, collectors,
            credential_aliases=aliases,
        )
    elif collector_type == 'LOCAL':
        assignments = []
    else:
        raise ValueError('已停用的远程采集器不能编译。')
    errors = validate_assignments(assignments)
    if errors:
        raise ValueError('；'.join(str(item) for item in errors[:10]))

    version = _next_version(conn, collector_id, requested_version)
    used_credentials = {
        str(item.get('credential_id') or '') for item in assignments
    }
    root = _artifact_root()
    root.mkdir(parents=True, exist_ok=True)
    artifact = compile_artifact(
        assignments,
        collector_id=str(collector_id),
        config_version=version,
        credentials=[
            item for item in credentials
            if str(item.get('id') or '') in used_credentials
        ],
        modules=modules,
        variants=variants,
        servers=servers if enabled else [],
        interface_profiles=profiles,
        output_root=str(root),
    )
    validate_artifact(artifact)
    manifest = artifact['manifest']
    now = _now()
    config_id = f'config-{uuid.uuid4().hex[:16]}'
    conn.execute(
        'UPDATE monitoring_collection_assignments SET enabled = 0, updated_at = ? '
        'WHERE collector_id = ?',
        (now, str(collector_id)),
    )
    for assignment in assignments:
        conn.execute(
            '''INSERT INTO monitoring_collection_assignments
               (id, asset_id, collector_id, module_variant_id, credential_id,
                auth_alias, interval_seconds, scrape_timeout_seconds, enabled,
                source_type, source_plan_id, assignment_hash, last_compiled_at,
                last_config_version, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (id) DO UPDATE SET enabled = 1,
                 last_compiled_at = excluded.last_compiled_at,
                 last_config_version = excluded.last_config_version,
                 updated_at = excluded.updated_at''',
            (
                assignment['id'], assignment['asset_id'], assignment['collector_id'],
                assignment['module_variant_id'], assignment.get('credential_id', ''),
                assignment.get('auth_alias', ''), assignment['interval_seconds'],
                assignment['scrape_timeout_seconds'], assignment['source_type'],
                assignment['source_plan_id'], assignment['assignment_hash'], now,
                version, now, now,
            ),
        )
    conn.execute(
        '''INSERT INTO monitoring_target_snapshots
           (id, collector_id, config_version, snapshot_json, checksum,
            is_last_known_good, created_at)
           VALUES (?, ?, ?, ?, ?, 0, ?)''',
        (
            f'snapshot-{uuid.uuid4().hex[:16]}', str(collector_id), version,
            json.dumps(artifact['snapshot'], ensure_ascii=False, sort_keys=True),
            manifest['checksum'], now,
        ),
    )
    conn.execute(
        '''INSERT INTO monitoring_config_versions
           (id, collector_id, config_version, status, artifact_path,
            manifest_json, checksum, error_code, error_message, created_at)
           VALUES (?, ?, ?, 'COMPILED', ?, ?, ?, '', '', ?)''',
        (
            config_id, str(collector_id), version, artifact.get('artifact_path') or '',
            json.dumps(manifest, ensure_ascii=False), manifest['checksum'], now,
        ),
    )
    conn.execute(
        "UPDATE monitoring_collectors SET last_config_version = ?, "
        "last_config_status = 'COMPILED', updated_at = ? WHERE id = ?",
        (version, now, str(collector_id)),
    )
    conn.commit()
    return {
        'status': 'COMPILED',
        'collector_id': str(collector_id),
        'config_version': version,
        'assignment_count': len(assignments),
        'manifest': manifest,
        'artifact_path': artifact.get('artifact_path') or '',
    }


def _latest_version(conn, collector_id):
    row = conn.execute(
        '''SELECT id, collector_id, config_version, status, artifact_path,
                  manifest_json, checksum, error_code, error_message,
                  created_at, applied_at, rolled_back_at
             FROM monitoring_config_versions
            WHERE collector_id = ?
            ORDER BY config_version DESC LIMIT 1''',
        (str(collector_id),),
    ).fetchone()
    return _row(row) if row else None


def validate_collector_config(conn, collector_id):
    """校验采集器最近一次编译配置的清单与制品，只读不写。"""
    from netops.engine.services.monitoring_compiler import (
        CompileError,
        validate_artifact,
    )

    _get_collector(conn, collector_id)
    latest = _latest_version(conn, collector_id)
    if not latest:
        raise LookupError('采集器尚无已编译配置。')
    try:
        manifest = json.loads(latest.get('manifest_json') or '{}')
    except (TypeError, ValueError):
        manifest = {}
    if not isinstance(manifest, dict):
        manifest = {}

    errors = []
    if not manifest.get('schema_version'):
        errors.append('MANIFEST_SCHEMA_MISSING')
    try:
        manifest_version = int(manifest.get('config_version') or 0)
    except (TypeError, ValueError):
        manifest_version = 0
    try:
        row_version = int(latest.get('config_version') or 0)
    except (TypeError, ValueError):
        row_version = 0
    if manifest_version != row_version:
        errors.append('MANIFEST_VERSION_MISMATCH')

    artifact_path = str(latest.get('artifact_path') or '')
    checked_files = 0
    if not artifact_path:
        errors.append('ARTIFACT_PATH_MISSING')
    else:
        try:
            verified = validate_artifact(artifact_path)
        except CompileError as exc:
            errors.append(str(exc))
        except OSError:
            errors.append('ARTIFACT_UNREADABLE')
        else:
            checked_files = int(verified.get('checked_files') or 0)

    return {
        'collector_id': str(collector_id),
        'config_version': latest.get('config_version'),
        'status': latest.get('status') or '',
        'valid': not errors,
        'errors': errors[:20],
        'manifest_schema_version': str(manifest.get('schema_version') or ''),
        'checksum': str(latest.get('checksum') or ''),
        'checked_files': checked_files,
    }


def publish_collector(conn, collector_id, actor=''):
    """把最新编译包发布到采集器运行目录并标记 APPLIED。"""
    from netops.engine.services.collector_artifact_service import (
        ArtifactStoreError,
        CollectorArtifactStore,
    )

    collector = _get_collector(conn, collector_id)
    enabled = _collector_enabled(collector)
    collector_type = str(collector.get('collector_type') or 'LOCAL').strip().upper()
    if not enabled and collector_type != 'LOCAL':
        raise ValueError('已停用的远程采集器不能发布。')
    if not enabled:
        compile_collector(conn, collector_id, actor=actor)
    latest = _latest_version(conn, collector_id)
    if not latest:
        raise ValueError('请先编译采集配置。')
    version = int(latest['config_version'])
    artifact_path = str(latest.get('artifact_path') or '')
    if not artifact_path:
        raise ValueError('COLLECTOR_ARTIFACT_MISSING_RECOMPILE_REQUIRED')
    reload_configured = bool(_reload_url())
    try:
        store = CollectorArtifactStore(str(Path(artifact_path).parent))
        store.publish(
            artifact_path, config_version=version,
            runtime_status='RELOAD_PENDING' if reload_configured else 'APPLIED',
        )
    except (ArtifactStoreError, OSError, ValueError, TypeError) as exc:
        raise ValueError(f'发布采集配置失败：{exc}') from exc
    reload_status = _reload_exporter()
    if reload_status['status'] in {'reloaded', 'not_configured'}:
        store.mark_runtime_applied(config_version=version)
    now = _now()
    conn.execute(
        "UPDATE monitoring_config_versions SET status = 'APPLIED', applied_at = ? "
        'WHERE collector_id = ? AND config_version = ?',
        (now, str(collector_id), version),
    )
    conn.execute(
        'UPDATE monitoring_target_snapshots '
        'SET is_last_known_good = CASE WHEN config_version = ? THEN 1 ELSE 0 END '
        'WHERE collector_id = ?',
        (version, str(collector_id)),
    )
    conn.execute(
        'UPDATE monitoring_collectors SET last_config_version = ?, '
        "last_config_status = 'APPLIED', last_config_applied_at = ?, updated_at = ? "
        'WHERE id = ?',
        (version, now, now, str(collector_id)),
    )
    conn.commit()
    return {
        'status': 'APPLIED',
        'collector_id': str(collector_id),
        'config_version': version,
        'reload': reload_status,
        'runtime_pending': False,
    }


def rollback_collector(conn, collector_id, actor=''):
    """回滚到上一个已应用/已编译版本。"""
    from netops.engine.services.collector_artifact_service import (
        ArtifactStoreError,
        CollectorArtifactStore,
    )

    _get_collector(conn, collector_id)
    rows = conn.execute(
        '''SELECT config_version, artifact_path
             FROM monitoring_config_versions
            WHERE collector_id = ? AND status IN ('APPLIED', 'COMPILED')
            ORDER BY config_version DESC LIMIT 2''',
        (str(collector_id),),
    ).fetchall()
    if len(rows) < 2:
        raise ValueError('没有可回滚的历史配置版本。')
    latest, target = _row(rows[0]), _row(rows[1])
    latest_path = str(latest.get('artifact_path') or '')
    target_path = str(target.get('artifact_path') or '')
    if not latest_path or not target_path:
        raise ValueError('历史配置包缺少文件，请重新编译。')
    target_version = int(target['config_version'])
    try:
        CollectorArtifactStore(str(Path(target_path).parent)).rollback()
    except (ArtifactStoreError, OSError, ValueError, TypeError) as exc:
        raise ValueError(f'回滚采集配置失败：{exc}') from exc
    reload_status = _reload_exporter()
    now = _now()
    conn.execute(
        "UPDATE monitoring_config_versions SET status = 'ROLLED_BACK', rolled_back_at = ? "
        'WHERE collector_id = ? AND config_version > ?',
        (now, str(collector_id), target_version),
    )
    conn.execute(
        "UPDATE monitoring_config_versions SET status = 'APPLIED', applied_at = ? "
        'WHERE collector_id = ? AND config_version = ?',
        (now, str(collector_id), target_version),
    )
    conn.execute(
        'UPDATE monitoring_target_snapshots '
        'SET is_last_known_good = CASE WHEN config_version = ? THEN 1 ELSE 0 END '
        'WHERE collector_id = ?',
        (target_version, str(collector_id)),
    )
    conn.execute(
        'UPDATE monitoring_collectors SET last_config_version = ?, '
        "last_config_status = 'ROLLED_BACK', updated_at = ? WHERE id = ?",
        (target_version, now, str(collector_id)),
    )
    conn.commit()
    return {
        'status': 'ROLLED_BACK',
        'collector_id': str(collector_id),
        'config_version': target_version,
        'reload': reload_status,
    }


def list_collector_configs(conn, collector_id, limit=50):
    try:
        limit = max(1, min(int(limit), 200))
    except (TypeError, ValueError):
        raise ValueError('limit 必须是整数') from None
    _get_collector(conn, collector_id)
    rows = conn.execute(
        '''SELECT id, collector_id, config_version, status, artifact_path,
                  manifest_json, checksum, error_code, error_message,
                  created_at, applied_at, rolled_back_at
             FROM monitoring_config_versions
            WHERE collector_id = ?
            ORDER BY config_version DESC
            LIMIT ?''',
        (str(collector_id), limit),
    ).fetchall()
    items = []
    for value in rows:
        item = _row(value)
        try:
            item['manifest'] = json.loads(item.pop('manifest_json', '{}') or '{}')
        except (TypeError, ValueError):
            item['manifest'] = {}
        items.append(item)
    return {'items': items, 'total': len(items)}


def get_target_snapshot(conn, collector_id):
    _get_collector(conn, collector_id)
    row = conn.execute(
        '''SELECT collector_id, config_version, snapshot_json, checksum,
                  is_last_known_good, created_at
             FROM monitoring_target_snapshots
            WHERE collector_id = ?
            ORDER BY is_last_known_good DESC, config_version DESC LIMIT 1''',
        (str(collector_id),),
    ).fetchone()
    if not row:
        raise LookupError('采集器还没有编译快照。')
    item = _row(row)
    try:
        item['targets'] = json.loads(item.pop('snapshot_json', '[]') or '[]')
    except (TypeError, ValueError):
        item['targets'] = []
    return item