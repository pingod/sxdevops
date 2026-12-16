# NEXORA（Release-netops）吸收说明

本目录记录 SxDevOps 吸收 NEXORA 网络运维平台的上游来源、改动点与重跑方式。
上游代码不随仓库二次分发；`backend/netops/engine/` 是只读源码的 vendored 结果。

## 上游

- 项目：Release-netops（NEXORA）
- 许可：Apache-2.0，全文见 [`LICENSES/Apache-2.0.txt`](LICENSES/Apache-2.0.txt)
- 固定基线：`599d416a`（完整 commit `599d416ab42639b777fbfabaffb8b6a4766badaa`，2026-12-08），相对上一基线 `v1.0.11`（`c283b708`）包含 66 个上游提交；文件统计见 [`engine-manifest.json`](engine-manifest.json)
- 本地源码目录：默认 `../Release-netops`，可用 `NETOPS_SOURCE_DIR` 覆盖

## 吸收方式

| 上游资产 | 处理 |
| --- | --- |
| `backend/services`、`core`、`database`、`drivers`、`collectors`、`schemas`、`domain`、`repository`、`engine`、`puresnmp_plugins`、`scripts`、`models`、`ai` | vendored 到 `backend/netops/engine/`，顶层导入改写为 `netops.engine.*` |
| `backend/api/`（FastAPI 路由） | 不复制；逐波改写为 DRF |
| `backend/ai/api/`、`backend/tests/`、`main.py` | 不复制 |
| `database/migrations/m0348`–`m0370` | 复制到 `backend/netops/engine/database/migrations/`，由 Django 迁移 `netops_core.0033_nexora_m0348_m0370` 在数据库事务内按顺序执行 |
| `backend/vendor/librenms` | 复制到 `backend/netops/engine/vendor/librenms/`，供 MIB/识别规则读取 |
| `celery_app.py` | 复制为 `backend/netops/engine/celery_app.py`，仅用于告警通知 outbox |
| `api/playbooks/scenarios.py` | 复制为 `backend/netops/engine/playbook_scenarios.py` |
| 数据资产（TextFSM 模板、产品目录、知识引擎目录） | 复制到 `backend/netops/{release-textfsm-templates,docs/knowledge-engine/catalog,assets/catalog}` |

机械补丁：

1. `from services.` / `from core.` / `from database.` … → `from netops.engine.*`；`import x.y` 同步改名。
2. `from api.playbooks.scenarios import` → `from netops.engine.playbook_scenarios import`。
3. `from celery_app import` → `from netops.engine.celery_app import`。
4. `database/schema.py` 的 PostgreSQL 版本检查从「仅 18」放宽到 `(16, 17, 18)`；吸收部署运行在 PG16 + pgvector。
5. `services/snmp_v3_aes_ext.py` 的 `puresnmp_plugins.security.usm` 保持指向已安装的顶层 `puresnmp_plugins` 包，不改写为 `netops.engine.*`。

本地业务补丁固化在 [`local-engine.patch`](local-engine.patch)，由 vendoring 脚本在机械补丁后自动应用；
当前包括配置备份运行的幂等 upsert、合规发现重开与已解决状态、接口状态历史写入、本地存储空凭据、
通知自动开关、故障分组策略、WAN 分组删除与 SLA 历史等。

## 重跑

```bash
python tools/vendor_nexora_engine.py --source /path/to/Release-netops \
  --commit 599d416ab42639b777fbfabaffb8b6a4766badaa --describe 599d416a   # 重新生成 vendored 引擎
python tools/smoke_nexora_engine.py               # 在依赖齐全的环境逐个导入模块
python tools/nexora_schema_snapshot.py --validate-pg16   # 生成 schema 基线快照
```

重跑后审阅 `git diff backend/netops/engine`，确认上游变更是否符合当前波次范围；
未记录版本不得直接更新 vendored 引擎。

## 本地修改

除上述机械补丁外，vendored 代码不手工修改。需要改变行为时：

- 能在外层适配的（认证、分页、权限、错误码）放在 `backend/netops/core/`；
- 必须改引擎的，先在 `tools/vendor_nexora_engine.py` 中固化为补丁并写入 manifest，
  避免下次 vendoring 丢失。
