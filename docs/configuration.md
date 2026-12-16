# 配置参考

配置实现以 [Django settings](../backend/sxdevops/settings.py)、[容器入口](../docker/entrypoint.sh)和 [Compose 编排](../docker-compose.yml)为准。

## 配置来源与优先级

后端默认读取 `backend/config.json`，可通过 `SXDEVOPS_CONFIG_FILE` 指定其他路径；相对路径按 `backend/` 解析。复制 [config.example.json](../backend/config.example.json) 后修改，不要提交真实配置。

数据库、缓存、功能开关及 CMDB 加密密钥等通过 `_setting_value` 解析的选项，优先级是 **JSON 中有效字段 → 环境变量 → 默认值**。不要以为设置环境变量一定能覆盖已有 JSON。`SECRET_KEY`、`DEBUG`、`ALLOWED_HOSTS` 和 `CORS_ALLOW_ALL_ORIGINS` 当前直接读取环境变量；LangGraph 参数也直接读取环境变量。

Compose 的 `.env` 用于变量插值，只有编排 `environment` / `env_file` 声明的值才会进入容器。仅把新变量写进 `.env`，不会自动传给应用。覆盖配置也要同步到调度器和 worker。

## 数据库与缓存

| 环境变量 | 默认 / 用途 |
| --- | --- |
| `DATABASE_ENGINE` | 默认 `postgresql`（推荐）；备选 `mysql`；本地测试显式用 `sqlite` |
| `POSTGRES_HOST` / `POSTGRES_PORT` | PostgreSQL 地址和端口；无配置默认 `127.0.0.1:5432`，Compose 为 `postgres:5432` |
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | 默认库名和用户为 `sxdevops`；密码由启动脚本随机生成并保存在 `.env`，Kubernetes 保存于 Secret |
| `POSTGRES_SSLMODE` | 可选 PostgreSQL SSL 模式，如远程数据库使用 `verify-full`；证书等参数通过 JSON 的 `database.options` 配置 |
| `SQLITE_PATH` | 默认 `backend/db.sqlite3`，相对路径按 `backend/` 解析 |
| `MYSQL_HOST` / `MYSQL_PORT` | MySQL 地址和端口；Compose 为 `mysql:3306` |
| `MYSQL_DATABASE` / `MYSQL_USER` / `MYSQL_PASSWORD` | 数据库、用户与密码 |
| `DATABASE_CONN_MAX_AGE` | 可选连接复用时长（秒） |
| `REDIS_URL` | Django 共享缓存，例如 `redis://redis:6379/0` |
| `CHANNEL_REDIS_URL` | Channels 通信，例如 `redis://redis:6379/1` |
| `CACHE_BACKEND` | `redis` 或 `local`；未配 Redis 时默认进程内缓存 |
| `CACHE_IGNORE_EXCEPTIONS` | Redis 异常是否忽略；部署清单设为 `0`，登录计数失败时拒绝登录 |
| `NETOPS_DB_NAME` | 网络运维库名，默认 `nexora`；与主库同一 PostgreSQL 实例，首次启动自动创建 |
| `NETOPS_TEST_DB_NAME` | 网络运维测试库名，默认 `test_nexora` |
| `NETOPS_DATABASE_URL` | 可选；直接覆盖引擎读取的 `DATABASE_URL`。留空时由 `NETOPS_DB_NAME` 与主库连接参数拼装 |

JSON 示例中的 `database` 和 `cache` 字段分别映射这些设置。多实例环境应使用共享 Redis；进程内缓存无法统一登录限流计数。缓存容错不等于限流始终有效，应监控 Redis 故障并在入口网关补充限流。

## 密钥与访问入口

| 变量 | 配置要求 |
| --- | --- |
| `SECRET_KEY` | 生产显式设置稳定的长随机值，各应用进程一致；未配会在进程启动时随机生成 |
| `CMDB_PASSWORD_ENCRYPTION_KEY` | 平台唯一 Fernet 密钥；v2.0.3 起同时用于 SSH 口令、SQL 数据源密码、云厂商 AK/SK、模型 API Key 和 MCP 鉴权配置。必须在保存任何凭据前配置，各实例一致并单独备份 |
| `DEBUG` | 当前默认 `0`；生产保持关闭 |
| `ALLOWED_HOSTS` | `DEBUG=1` 时默认 `*`；生产填写实际域名/IP，逗号分隔，不带协议和路径。`DEBUG=0` 且仍含 `*` 时启动会输出收敛告警 |
| `CORS_ALLOW_ALL_ORIGINS` | 后端默认跟随 `DEBUG`（`DEBUG=0` 时为关闭）；Compose 已显式写成 `${CORS_ALLOW_ALL_ORIGINS:-0}`。同源生产部署保持 `0` |
| `SXDEVOPS_TRUSTED_PROXIES` | 默认空；逗号分隔的可信入口代理 IP/CIDR，控制登录 IP 对 `X-Forwarded-For` 的信任 |
| `SESSION_COOKIE_SECURE` / `CSRF_COOKIE_SECURE` | 默认跟随 `DEBUG`：`DEBUG=0` 时开启，只允许 HTTPS 回传 Cookie；纯 HTTP 内网部署需显式设为 `0` |
| `LOKI_URL` | 默认空；Loki 查询端点和默认日志数据源只在配置后启用，仓库不再内置任何监控主机地址 |

生成 Fernet 密钥：

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

**已有密文后必须保留原密钥。** 更换或丢失密钥会导致历史凭据全部无法解密（SSH 登录、SQL 执行、云同步、模型调用、MCP 连接都会失败）；保留数据库备份还不足以恢复，因为密钥不在库里。v2.0.3 未提供在线轮换工具，升级时保持密钥不变。

密文统一带 `fernet:v1:` 前缀（`backend/sxdevops/secrets.py`）。读取时无前缀的值按历史明文返回，写入时立即加密，因此迁移后手动导入的明文数据可以用 `python manage.py encrypt_ssh_passwords` 补加密（仅覆盖 ops 四张表）。

当前 settings 未提供 CORS 来源列表、CSRF 可信来源列表和 HTTPS 代理设置的同名环境变量映射。优先采用同源反向代理；确需跨域或 Session 跨站请求时，需先在 Django 配置中显式接入准确白名单及可信代理设置，再验证。不能通过写入未支持的环境变量假定其已生效。

## 网络运维（NEXORA 吸收）

| 变量 | 默认 / 含义 |
| --- | --- |
| `NETOPS_ENABLED` | 默认 `1`，但主库不是 PostgreSQL 时强制关闭（引擎只支持 PG）；设为 `0` 时 `netops.*` 权限与菜单全部不可见，接口仍安装但无法授权 |
| `NETOPS_MODULES` | 逗号分隔的已启用模块，默认 `core,inventory,config,monitoring,cmdb,ipam,automation,tickets,changeorders,pam,reporting,platforms,storage,knowledge`；`config` 提供配置快照、备份运行与备份策略，`monitoring` 提供监控、告警、拓扑、WAN 与容量，`cmdb` 提供站点/机架/VLAN/VRF，`ipam` 提供地址空间、前缀、地址、对账与 IP 定位，`automation` 提供作业中心、巡检、脚本库、Playbook 版本治理与实时执行，`tickets` 提供故障工单、服务目录/申请、工作日历与 SLA，`changeorders` 提供网络变更工单、审批流转、收藏与模板，`pam` 提供受控终端、远程桌面、会话审计、访问申请与 JIT 临时授权，`reporting` 提供运行报表，`platforms` 提供平台档案与版本发布，`storage` 提供存储 Provider 状态与 S3 对象浏览，`knowledge` 提供知识库、目录与文档治理 |
| `NETOPS_JOB_BATCH_SIZE` | `netops_worker` 每轮最多领取的自动化作业数，默认 `2`；单个作业内部仍按作业自身的并发上限执行目标 |
| `NETOPS_BACKUP_QUEUE_TIMEOUT_SECONDS` | 配置备份排队超时秒数，默认 `3600`；超过仍未开始执行会标记为 `failed`，最小 `60` |
| `NETOPS_BACKUP_RUN_TIMEOUT_SECONDS` | 配置备份执行超时秒数，默认 `21600`（6 小时）；worker 按 `heartbeat_at`/`started_at` 判断，超时标记为 `failed`，最小 `60` |
| `NETOPS_ROTATION_QUEUED_TIMEOUT` | 凭据轮换排队超时秒数，默认 `600`；调度器把超过时限且尚未开始的 `queued` 任务重新派发执行 |
| `NETOPS_ROTATION_RUN_TIMEOUT` | 凭据轮换执行超时秒数，默认 `3600`；超过时限的 `preflight`/`running` 任务标记为 `manual_intervention` 并释放凭据锁 |
| `NETOPS_IMPORT_QUEUED_TIMEOUT` | 设备后台导入排队超时秒数，默认 `600`；调度器把超过时限仍为 `queued` 的任务标记为失败并要求重新上传 |
| `NETOPS_IMPORT_RUN_TIMEOUT` | 设备后台导入执行超时秒数，默认 `3600`；超过时限的 `running` 任务标记为失败，设备写入状态需人工核对 |
| `NETOPS_INSPECTION_MASTER_CRON` | `netops_scheduler` 检查巡检计划是否到期的 cron，默认 `* * * * *`（每分钟）；计划自身仍按各自 `cron_expr` 或一次性 `scheduled_at` 触发 |
| `NETOPS_CAPACITY_SNAPSHOT_CRON` | `netops_scheduler` 生成容量规划快照的 cron，默认 `17 2 * * *`（每天 02:17）；同一日期只保留一条自动快照 |
| `NETOPS_INCIDENT_SYNC_CRON` | `netops_scheduler` 按页面聚合规则同步故障事件的 cron，默认 `* * * * *`（每分钟）；同步同时按规则投递新开/恢复通知，自动通知总开关关闭时不投递 |
| `NETOPS_GRAFANA_WEBHOOK_TOKEN` | Grafana 告警 Webhook 的共享令牌，请求头 `X-Netops-Webhook-Token` 需与之一致；留空时 `POST /api/netops/alerts/webhook/grafana/` 返回 503 且不接受写入。令牌只在服务端比较，不回显到页面或日志 |
| `NETOPS_HEALTH_SAMPLE_SECONDS` | `netops_scheduler` 记录设备健康快照的间隔秒数，默认 `60`，收敛到 30–3600；快照写入 `device_health_samples` 并保留 30 天，供设备详情趋势与监控页采样覆盖使用 |
| `NETOPS_TACACS_ACCOUNTING_FILE` | 可选的 tac_plus 记账日志路径，供 `netops_scheduler` 与页面「自动采集」增量读取；留空时采集任务静默跳过。文件需对后端进程可读，日志被截断时自动从头读取 |
| `NETOPS_TACACS_COLLECT_CRON` | `netops_scheduler` 采集 TACACS 记账日志的 cron，默认 `*/5 * * * *`（每 5 分钟）；未配置 `NETOPS_TACACS_ACCOUNTING_FILE` 时任务不写任何记录 |
| `NETOPS_CREDENTIAL_ENCRYPTION_KEY` | 网络设备与配置凭据的 PBKDF2 主密钥，与 `CMDB_PASSWORD_ENCRYPTION_KEY` 相互独立。保存任何网络凭据前配置并单独备份；留空时加密/解密直接报错，不会退化为明文 |
| `NETOPS_STORAGE_ROOT` | 配置快照存储目录，默认 `backend/netops/data/storage`；Compose 挂载 `netops_data` 卷 |
| `NETOPS_CHANGE_ATTACHMENT_ROOT` | 变更工单附件目录，默认 `backend/netops/data/change_order_attachments`；Compose 挂载 `netops_data` 卷，单文件上限 10 MB |
| `NETOPS_SPOOL_ROOT` | 上传与导出临时目录，默认 `backend/netops/data/spool` |
| `NETOPS_MONITORING_ARTIFACT_ROOT` | 监控配置产物与运行目录，默认 `backend/netops/data/monitoring/artifacts`；SNMP 编译包写入 `artifact-v*`/`current`/`previous`，Telemetry 接收器写入 `runtime/telemetry/receiver.json`；Compose 建议挂载 `netops_data` 卷 |
| `NETOPS_SNMP_EXPORTER_RELOAD_URL` | 可选，snmp-exporter 热加载地址（如 `http://snmp-exporter:9116/-/reload`）；留空时只发布运行目录并标记 `not_configured`，配置后下发/回滚会 POST 该地址，失败返回 503 且保持待加载状态 |
| `PLAYBOOK_RAW_OUTPUT_RETENTION_DAYS` | Playbook 执行输出加密列的保留天数，默认 `30`，超期后自动清理 |
| `NETOPS_LIBRENMS_ALLOWED_HOSTS` | LibreNMS 实例 Base URL 允许的主机白名单（逗号分隔，可带端口），默认沿用引擎的 `librenms,localhost,127.0.0.1`；为空时不覆盖引擎默认值 |
| `NETWORK_SNMP_PER_DEVICE_CONCURRENCY` | 可选，引擎 SNMP 采集单设备并发数，默认 `4`；不设置时使用引擎默认值 |
| `NETWORK_PROBE_PER_DEVICE_CONCURRENCY` | 可选，引擎探测单设备并发数，默认 `4`；不设置时使用引擎默认值 |
| `GUACAMOLE_JSON_SECRET_KEY` | Guacamole 网关的 JSON 鉴权密钥，必须为 32 位十六进制（16 字节）；`start.sh` / `start.ps1` 首次启动会生成并写入 `.env`，已有部署需补齐；未配置时远程桌面接口返回「网关不可用」，不建立隧道 |
| `GUACAMOLE_BASE_URL` | Guacamole 服务地址，默认 `http://guacamole:8080/guacamole`（Compose 内置网关）；只允许 `http/https`，不能包含账号、查询串或片段 |
| `GUACAMOLE_RECORDING_DIR` | 后端可见的远程桌面录像目录，Compose 中为 `/app/backend/remote_desktop_recordings`，挂载与 guacd 共享的 `netops_remote_desktop_recordings` 卷；本地源码运行时默认 `NETOPS_SPOOL_ROOT/remote_desktop_recordings` |
| `GUACAMOLE_GUACD_RECORDING_DIR` | guacd 容器内对应录像目录的绝对路径，Compose 中为 `/recordings`，默认值相同；仅拼接服务端生成的会话 ID |

`NETOPS_MODULES` 只控制菜单与权限可见性，不会创建或删除表；schema 由 `netops.core.migrations.0001_nexora_schema` 的基线快照建立。关闭模块比回退数据库更容易，删库会丢失全部网络运维数据。

## 凭据、终端与调度开关

| 变量 | 默认 / 含义 |
| --- | --- |
| `SXDEVOPS_SSH_KNOWN_HOSTS` | `backend/runtime/known_hosts`；首次连接写入主机密钥，之后密钥变更直接拒绝连接。容器部署必须让该目录落在持久卷上 |
| `SXDEVOPS_SSH_STRICT_HOST_KEY` | 默认 `1`（TOFU 校验）。设为 `0` 退回 `AutoAddPolicy` 并打印告警，仅用于临时排障 |
| `HOST_TASK_ANSIBLE_BINARY` | 默认 `ansible`；镜像内置 ansible-core 2.21，通常无需修改；自定义控制端时填写可执行文件路径 |
| `HOST_TASK_ANSIBLE_PLAYBOOK_BINARY` | 默认 `ansible-playbook`；自定义控制端时填写 playbook 可执行文件路径 |
| `HOST_TASK_ANSIBLE_FALLBACK_TO_SSH` | 默认跟随 `DEBUG`；Ansible 控制端不可用时是否回退到 Paramiko SSH，生产环境建议显式设为 `0` |
| `SXDEVOPS_OBSERVABILITY_SCHEDULER` | 默认 `1`；进程内每小时刷新系统态势快照。Compose 部署设为 `0`，改由 `observability-scheduler` 服务单实例执行 |
| `SXDEVOPS_OBSERVABILITY_SCHEDULER_START_DELAY` | 进程内调度线程的首轮延迟秒数，默认 `15` |
| `EMAIL_TIMEOUT` | 告警邮件外发超时，默认 `10` 秒；不设置时邮件发送可能长时间占住 worker |
| `SXDEVOPS_COLLECTOR_<AUTH_REF>_<FIELD>` | CMDB 采集凭据来源。`<AUTH_REF>` 由采集任务的 `auth_ref` 给出，必须是 `^[A-Z][A-Z0-9_]{0,63}$`；`<FIELD>` 限 `USERNAME`/`PASSWORD`/`ACCESS_KEY_ID`/`ACCESS_KEY_SECRET`/`SECRET_KEY`/`PROJECT_ID` |

采集凭据不再接受裸环境变量名：设置 `auth_ref=VSPHERE_PROD` 时实际读取的是 `SXDEVOPS_COLLECTOR_VSPHERE_PROD_PASSWORD`。`auth_ref` 非法或字段不在白名单时采集任务直接失败并给出"采集凭据不可用"。

## 初始化开关

| 变量 | 当前行为 |
| --- | --- |
| `SXDEVOPS_WAIT_FOR_DB` | 容器默认 `1`，根据有效 Django 配置等待 PostgreSQL / MySQL TCP 可连接，最长 120 秒；SQLite 跳过 |
| `SXDEVOPS_MIGRATE` | 容器默认 `1`；多实例升级应改为一次独立迁移 |
| `SXDEVOPS_WAIT_FOR_SCHEMA` | 容器默认 `0`；Compose 后台服务设为 `1`，等待当前镜像要求的迁移完成，最长 600 秒；Kubernetes 使用初始化容器完成同一检查 |
| `SXDEVOPS_SEED_DATA` | 默认 `0`；只在隔离体验环境显式导入业务演示数据 |
| `SXDEVOPS_SEED_TEMPLATES` | 容器默认 `1`；正式升级建议独立评估模板同步，后台服务保持 `0` |
| `SXDEVOPS_ADMIN_INITIAL_PASSWORD` | 迁移后在满足条件时创建初始 `admin`，不会重置现有账号；也可直接用 `createsuperuser` |
| `SXDEVOPS_DEMO_PASSWORD` | 仅供显式运行 `seed_rbac_demo` 为新测试账号设密码，不是生产登录配置 |

首次管理员推荐交互运行 `python manage.py createsuperuser`。初始化密码不应长期留在部署配置中。登录请求本身不会初始化账号或同步内置角色。

## AIOps checkpoint 与运行参数

| 变量 | 默认 / 含义 |
| --- | --- |
| `AIOPS_LANGGRAPH_CHECKPOINT_BACKEND` | 默认跟随应用数据库：`postgresql` / `mysql` / `sqlite`；可显式指定，须与数据库配置相匹配 |
| `AIOPS_LANGGRAPH_CHECKPOINT_PATH` | SQLite 文件默认 `backend/runtime/aiops-langgraph-checkpoints.sqlite3` |
| `AIOPS_LANGGRAPH_QUERY_RETRIES` | `1`，允许范围 0–3；只对平台允许的只读临时连接错误重试 |
| `AIOPS_LANGGRAPH_NODE_TIMEOUT_SECONDS` | `180` 秒节点预算；不能撤销已发出的外部请求 |
| `AIOPS_LANGGRAPH_RETENTION_DAYS` | `30` 天；完成且符合清理条件的状态才会清理 |

PostgreSQL / MySQL checkpoint 使用应用数据库配置（含 PostgreSQL SSL 选项），首次建表需要相应权限；应用和 worker 的存储后端、数据库、代码与图版本应一致。切换后端不会自动迁移未完成 checkpoint，升级前先处理活动任务。运行命令见 [AIOps 架构说明](AIOps-LangGraph-试点说明.md)。

接口限流速率写在 `REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']`（当前 `user=600/min`、`expensive=30/min`、`cmdb_password_reveal=10/min`），不是环境变量；缓存不可用时计数会失败，多实例必须共用 Redis。

平台数据库与 SQL 审计的业务数据源独立配置。SQL 审计支持 MySQL、PostgreSQL、MongoDB；PostgreSQL 数据源默认端口 `5432`，连接数据库留空时用 `postgres` 发现可连接库，查询和变更连接工单选定的目标库。查询使用只读事务；变更工单统一提交，失败回滚，不执行 `CREATE DATABASE`、`VACUUM`、`CREATE INDEX CONCURRENTLY` 等要求在事务外运行的操作。

[文档目录](README.md)
