# 网络运维平台吸收待办（自动执行计划）

本文件是 NEXORA 吸收剩余功能的唯一排队清单，供自动推进使用。`docs/网络运维平台集成.md` 中「尚未落地」的条目以本清单为准同步收敛。

## 执行规则

1. 每轮只处理**最上方一个未勾选条目**，不要并行开多个功能。
2. 完成标准：后端 DRF 接口与权限、前端页面/交互、单元测试、同提交文档（`docs/网络运维平台集成.md`、`docs/维护记录.md`、`docs/releases/v2.1.0.md` 如涉及）、`npm run build` 与分模块后端测试通过。
3. 每项完成后在本文件勾选，并写一行结果（提交号 + 一句话）。
4. 阻塞时在条目下写「阻塞：原因/所需信息」，然后继续下一项；遇到破坏性操作或缺失凭据再询问用户。
5. 只改本仓库；不修改 `~/githome/Release-netops`；不 push；不写入密钥、真实主机或内网地址。
6. 测试按模块执行并设置内存上限，禁止把整套后端测试放在一个进程里跑。

## 当前进度

- 已完成：拓扑节点搜索与路径追踪（提交 259a645）、宿主机资源监控与历史趋势（提交 47186f7）、设备 SNMP 系统信息与 LLDP 诊断（提交 84d25cd）、网络审计事件浏览与导出（提交 66594f1）、标签目录管理与使用统计（提交 55789f2）、站点批量导入与导出（提交 5cd408a）、机架批量创建（提交 c3a4f0d）、账号资源范围管理（提交 c0a2ac2）、VLAN 业务归属绑定（提交 52808df）、机架数据质量审计与问题处置（提交 160f4c4）、Windows 资产 WinRM 管理（提交 164b544）、配置合规基线与审计发现（提交 d3028d8、206b040）、存储用途历史对象批量盘点（提交 fdae2ec）、自定义报表定义、运行与导出（提交 6ff87cf）、TACACS 记账日志自动采集与对账（提交 e6c4eb7）、PAM 文件传输断点续传与目录上传（提交 81172fd）、PAM 命令风险解释与行为分析（提交 0c88a85）、三维机房项目设备对象解析与导出（提交 141fb5e）、机架三维编排视图与跨机架拖拽迁移批次（提交 2ba7fe2）、ODF 熔配盘元数据维护与跳纤拓扑可视化（提交 324d6b0）、WAN 告警处理流与探测绑定（提交 c759a35）、故障事件聚合规则配置与通知联动（提交 cdad8f8）、Telemetry 采集器配置发布与任务收敛（提交 371f903）、SNMP 采集计划编译与配置下发（提交 52a8e22）、拓扑节点全局布局与链路关系人工确认（提交 dac2dc9）、巡检报告导出、巡检健康趋势图、巡检关联规则管理、Playbook 工单 MFA 复核与命令级比对、设备批量导入与连通性测试、凭据密码轮换、配置 Diff 报告审批流、配置漂移与模板治理补齐、备份作业独立队列、Telemetry/SNMP 采集配置写操作、告警规则/静默/维护窗口、拓扑/WAN/容量历史、故障事件处理流、机架与 ODF 深化、地址空间与前缀操作、对账与 IP 定位补齐、与现有 CMDB 台账映射、工单协作补齐、服务目录与 SLA 补齐、PAM 回放与干预、报表导出与订阅、LibreNMS 无线控制器同步（提交 520fa90）、AI 中心补齐（提交 bd0d5ba）、知识库文档直接上传（提交 0bcb951）、Playbook 审批快照哈希（提交 24042c7）、SLA 报表导出与责任组统计（提交 e58b0db）、变更工单附件在线预览（提交 36c0428）、站内消息中心（提交 841ab93）、变更工单分页流式导出（提交 2bc3f3c）、SLA 违约报表分页导出（提交 0b769c0）、设备批量导入 Excel 模板（提交 85bb69d）、站内消息清理与未读角标（提交 a3d3ad4）、SNMP 模块变体 CRUD（提交 68f3841）、故障工单批量操作与导出（提交 d51bbcb）、平台动作参数模板与批量执行（提交 70f0847）、知识检索轨迹浏览（提交 998fefb）、采集分配健康视图（提交 e292589）、告警批量确认与指派（提交 f4ec5bf）、网络知识图谱浏览与路径追踪（提交 1a3bdaf）、设备主动发现与差异回链（提交 907e37b）、交换机堆叠成员档案与 SNMP 对账（提交 79b9d5b）、FHRP 冗余组与虚拟 IP 关联（提交 da93115）、设备运营数据采集（提交 181b4bd）、设备全息视图（提交 f0442d6）、设备采集诊断（提交 7994360）、设备与接口监控报表导出（提交 82e0de8）、监控报表预览与筛选（提交 a631ba0）、SNMP MIB 资源库浏览与节点检索（提交 59987c9）、出向探测报表预览与导出（提交 038945a）、SNMP 模块与变体校验、测试与发布（提交 18c7910）、SNMP 采集器配置校验（提交 985652e）、路由邻居 SNMP 采集（提交 dc5b9cb）、SNMP 型号指标模板管理（提交 cf81f86）、设备接口清单与状态按需 SNMP 刷新（提交 5cda6af）、设备 SNMP 硬件传感器与采集覆盖浏览（提交 aeda882）、MAC 地址接入位置定位（提交 d6f664b）、IPAM 地址池与 DHCP 租约读写与地址冲突检测（提交 8908888）、WAN 线路探测证据与证据优先 SLA（提交 af52b76）、前缀网络类型批量分类与分类统计（提交 05ca2b1）、VLAN 目录观测证据浏览与目录重算（提交 1bb2417）、终端位置漂移历史浏览（提交 0cdaad1）、IPAM 原生模型目录（提交 c380e0c）、设备采集状态与熔断浏览（提交 c6df4dc）、设备采集计划与 NSOT 模板管理（提交 f8b2074）、服务器 Web 访问入口管理（提交 fe4c986）、IPAM 事件触发增量刷新（提交 9b9329e）、MIB 符号目录分页与模块删除（提交 c62ccd2）、设备平台自动识别链（提交 953ae14）、知识来源版本与刷新观测（提交 e41aed7）、知识目录自定义集合（提交 ef61bff）、产品目录版本导入与回滚（提交 aa88c8f）、CMDB 统一资源检索、租户目录与字段权威质量（提交 ba2873f）、告警关联分析、风暴、投递追踪与生命周期试算（提交 424592c）、知识导入作业与企业 SOP/本地官方文件导入（提交 153ea28）、配置备份统计概览（提交 8b9d156）、配置备份设备覆盖（提交 e43d6d2）、物理资产概览（提交 6160a94）、库存总量概览（提交 0bc51a2）、物理资产分类树（提交 8160255）、CMDB 接口台账与监控阈值档案（提交 3b8d12a）、IPAM 利用率分析与容量概览（提交 a2c86f7）、VLAN 端口与终端明细与清单导出（提交 5849d5a）、告警规则通知分组、范围目录、规则预览与变更历史（提交 3e8dc93）、IPAM 前缀可用地址/子前缀建议、删除预检与范围完整性审计（提交 596aa10）、采集分配浏览与设备分配预览（提交 071af61）、TextFSM 智能解析与动作关联选项（提交 7f294c8）、配置模板按设备渲染、渲染历史与跨模板对比（提交 556fb82）、配置模板参数方案与渲染统计（提交 a1b6c49）、配置模板测试用例与运行（提交 d9ca211）、配置模板版本对比与复制（提交 3c90bfd）、配置模板导出、导入与收藏（提交 69c6ef9）、配置模板审核记录浏览（提交 ac8b660）、告警邮件通道（SMTP）配置档案（提交 3055f0b）、告警备注更新（提交 a330425）、告警规则批量启停与批量删除（提交 478a392）、按标签查找设备（提交 0201de1）、设备自定义只读查询（提交 6810d86）、设备口令上手状态机（提交 9da93a6）、CMDB 字段权威回填（提交 fa46a60）、PAM 变更事务与回滚检查点（提交 bd94b7e）、设备健康总览与历史趋势（提交 d5d7766）、IPAM 路由上下文映射与候选确认（提交 3a778f2）、配置 Diff 变更确认与验证工作流（提交 800f7d7）、CMDB 接口批量采集同步（提交 c91e4e2）、设备标签批量绑定（提交 b6ca257）、配置漂移回滚预览（提交 b3b83cf）、配置模板参数方案导入导出（提交 572bdd6）、配置搜索索引任务浏览（提交 0b16171）、单设备配置搜索命中明细（提交 4e1f187）、配置搜索关联信息（提交 b0a8ccc）、配置搜索结果导出（提交 3f49ba8）、配置 Diff 合规规则管理（提交 35dbc00）、从配置搜索生成合规规则（提交 86230d3）、配置 Diff 合规扫描（提交 11bd20f）、配置模板生成任务草稿（提交 2f84332）、Telemetry 订阅模拟推送验证（提交 f2e07f0）、配置模板任务草稿浏览与删除（提交 82f2a00）、配置模板任务草稿按草稿下发（提交 3e55fce）、设备 LibreNMS 固定规则探测（提交 72586f4）、SNMP 采集计划编译自检（提交 db7011e）、物理资产连通性验证（提交 c53e1d7）、MAC 厂商识别（提交 50355a4）、SNMP 内置指标目录浏览（提交 58ba590）、只读诊断编排计划、执行与粘贴解析（提交 289878b）、设备硬件部件状态摘要（提交 11e6e34）、设备硬件发现诊断（提交 641adad）、知识文档版本历史与生命周期（提交 a8d90ee）、机架视觉资产目录与解析（提交 04f6082）、IP 定位持久任务与运行健康（提交 e6b1ce8）、官方来源建议复核、批量 Seed 与站点告警（提交 8b72e17）、ARP 手动采集与 IP 资产明细（提交 24b00f0）、设备实时流量与硬件状态（提交 a91fc36）、监控指标下钻设备集（提交 ebb44a1）、监控网络设备服务端分页列表（提交 5cbbd60）、WAN 链路按设备刷新接口清单（提交 33ed18c）、出口 IP 观测历史（提交 84b0c76）、单设备流量趋势（提交 cf51ce6）、IPAM 当前发现终端清单（提交 34368ac）、发现终端登记与 MAC 校准（提交 975430f）、IPAM 前缀批量删除（提交 75b90a8）、WAN 链路手动触发全局采集（提交 beb95a8）、PAM 会话操作摘要（提交 f005b69）、配置快照全局保留策略（提交 d8c024e）、PAM 外发审计事件投递（提交 890d9dd）、配置备份全局调度策略（提交 1b392bb）、拓扑物理链路清单（提交 159ac39）、拓扑站点概览卡片（提交 4f7385e）、PAM 行为风险识别（提交 dccee29）、PAM 命令审批（提交 cde89d1）、AI 安全网关审计（提交 ec2c63b）、PAM 延迟动作登记（提交 02f976f）、AI Agent 智能诊断编排（提交 ca28649）、AI 运维记忆库（提交 8c83232）、AI 配置生成与变更草稿（提交 f7fa3f9）、AI 场景模型路由（提交 d2b049c）、AI 模型健康巡检（提交 cc0b2f5）、AI 运行时指标快照（提交 034aaf9）、AI 用量总览与预算（提交 c995568）、Prompt 复制与版本对比（提交 e0e8480）、AI 安全策略只读视图（提交 e319a57）、AI 安全策略试运行（提交 5ce008a）、AI 安全事件导出（提交 b655a6e）、AI 安全事件工单手动创建（提交 c8476a2）、AI 附件安全预检（提交 c64e1ed）、AI 安全事件导出支持筛选（提交 e790e3b）、AI 适配器边界审计（提交 3dcef98）、AI 安全事件工单导出（提交 83b3570）、PAM 行为风险台账浏览与复核（提交 35ee740）、AI 数据库可观测性快照（提交 035ff7d）、AI 模型目录只读浏览（提交 d1496c9）、AI 模型删除预检（提交 b5a329c）、AI 语义嵌入状态与覆盖（提交 4278f96）、AI 模型访问控制条目维护（提交 4c36714）、AI 个人默认模型设置（提交 9e72fe3）、AI 模型访问控制条目移除（提交 baeb55a）、AI 个人默认模型清除（提交 e78d45e）、AI 模型目录筛选导出（提交 a3fb735）、AI 模型参数与启停维护（提交 9c3dfb5）、AI 模型物理删除（提交 b3b1363）、AI 模型新增（提交 6142b55）、AI 提供商目录（提交 3b31ced）、AI 提供商密钥历史（提交 29ed799）、AI 实验观测（提交 b56b199）、知识库元数据厂商/平台选项（提交 f0de997）、AI 提供商运行配置维护（提交 c94407d）、AI 提供商详情与引用预检（提交 53de9e2）、PAM 远程桌面档案批量查询（提交 db07f67）、PAM 会话结构化命令事件（提交 dd634da）、Telemetry 采集器目标端点校验（提交 d4e79fe）、Telemetry 发布任务详情（提交 0943ea0）、PAM 命令事件风险解释（提交 ef8be67）、Telemetry 设备配置预校验（提交 ad4ea9b）、机架批量设备索引与跨柜链路概览（提交 c008153）、机架 U 位占用快速校验（提交 d27c178）、设备硬件发现交接状态（提交 f0b5a9d）、服务器资产密码轮换状态（提交 f862595）、配置模板全局变量库（提交 a143732）、FHRP 组当前观测状态（提交 ed2d79c）、Grafana 告警 Webhook 接入（提交 eeab9bf）、接口状态时间线（提交 29606b0）、知识库评测运行接口（提交 4bb7a7d）、指标 Shadow 对比（提交 8bd9a10）、WAN 链路分组删除与 SLA 策略历史（提交 53082fe）、故障事件 Playbook 联动执行（提交 c6e99a9）、.guac 录像画面回放（提交 8a66639）、远程桌面内置 Guacamole 网关（提交 9e63c86）
- 下一项：上游 599d416a 增量端点与页面移植（见下方条目）。
- 说明：引擎已同步上游 `599d416a`（v2.2.0），下列新增 FastAPI/React 能力尚未改写为 DRF/Vue，按顺序逐项补齐。

## 位置树与空间布局（locations/spatial）

- [ ] **位置树与空间布局（locations/spatial）** — 待开发（上游 599d416a 新增，尚未移植）
  范围：上游 `locations.py` 新增位置树 CRUD、迁移审计/回填、quick-room、overview、move 等 11 个端点；`spatial.py` 新增布局方案 CRUD、背景/布局与位置平面图等 8 个端点。Django 迁移 `0033` 已执行对应 schema 增量。补齐 DRF 视图与权限、Vue 位置/平面图页面、测试与文档。
  验收：读写校验与权限覆盖；响应不含凭据或内部租户字段；分模块测试、`manage.py check`、`npm run build` 通过。

## 光纤资源与 ODF 路径追踪（fiber/odf）

- [ ] **光纤资源与 ODF 路径追踪（fiber/odf）** — 待开发（上游 599d416a 新增，尚未移植）
  范围：上游 `fiber.py` 新增 21 个端点（机柜/光缆/纤芯/端点/连接/路由段/回路/测量/追踪/错配/影响面 CRUD）；`odf.py` 新增 `path-trace` 与端口故障更新 2 个端点。补齐 DRF 视图与权限、Vue 光纤/ODF 页面、测试与文档。
  验收：路径追踪与错配查询返回有界脱敏结果；权限与 404/400 校验覆盖；分模块测试、`manage.py check`、`npm run build` 通过。

## WAN 服务、探测证据与 NQA（monitoring wan-*）

- [ ] **WAN 服务、探测证据与 NQA（monitoring wan-*）** — 待开发（上游 599d416a 新增，尚未移植）
  范围：上游 `monitoring.py` 新增 WAN 链路探测证据/历史、探测能力、WAN 服务 CRUD/概览/关联/SLA、探测绑定刷新证据与 Grafana query_range 查询等 12 个端点。补齐 DRF 视图与权限、Vue WAN 页面区块、测试与文档。
  验收：只读与写操作权限分离；外部查询失败返回明确错误；不返回凭据或连接串；分模块测试、`manage.py check`、`npm run build` 通过。

## DCIM 地图与资产档案增量（dcim/assets）

- [ ] **DCIM 地图与资产档案增量（dcim/assets）** — 待开发（上游 599d416a 新增，尚未移植）
  范围：上游 `dcim.py` 新增地球/地图资产与状态、地图注册表、总览摘要等 5 个端点；`assets.py` 新增 `ssh-profiles` CRUD 与 `stack-members` 维护等 6 个端点；`racks.py` 新增摆放搜索、导入与布局批量 3 个端点。补齐 DRF 视图与权限、Vue 页面、测试与文档。
  验收：导入与批量写入有参数校验与审计；响应不含凭据；分模块测试、`manage.py check`、`npm run build` 通过。

## 配置摘要、PAM 端点与 Playbook 摘要

- [ ] **配置摘要、PAM 端点与 Playbook 摘要** — 待开发（上游 599d416a 新增，尚未移植）
  范围：上游 `config_drift.py` 新增 `config-drift/summary`、`configs.py` 新增 `backup-failures-summary`、`pam.py` 新增 `access-endpoints`、`playbooks/routes.py` 新增 `playbooks/summary`。补齐 DRF 视图与权限、Vue 页面区块、测试与文档。
  验收：摘要口径与现有列表一致，权限复用现有权限码；分模块测试、`manage.py check`、`npm run build` 通过。

## 上游前端与 AI/远程桌面增量页面

- [ ] **上游前端与 AI/远程桌面增量页面** — 待开发（上游 599d416a 新增，尚未移植）
  范围：上游 209 个 React `src/` 文件对应的 Vue 页面/交互未移植；`remote_desktop.py` 档案路径由 `{protocol}` 调整为 `{profile_key}` 并新增档案 CRUD 3 个端点；上游 AI 网关与提供商代理增量仅随引擎同步。补齐 Vue 页面与 API 封装、DRF 远程桌面档案接口、测试与文档。
  验收：页面沿用飞书工作台样式；接口权限与路径兼容现有调用；分模块测试、`manage.py check`、`npm run build` 通过。

## 接口状态时间线（interfaces/{id}/status-history）

- [x] **接口状态时间线（interfaces/{id}/status-history）** — 已完成（提交 29606b0）：迁移 `0032_interface_history` 建 `interface_status_history` 与 `interface_statistics_history`；SNMP 状态刷新仅在新旧 `oper_status` 不同时写历史，新接口写 `None → 状态`；新增只读 `GET /api/netops/interfaces/{id}/status-history/`（`limit` 1–200、404/400 校验、`netops.device.view`）；设备接口表新增「状态历史」弹窗与刷新。9 个新用例与 `netops.inventory.tests` 42 个用例、`manage.py check`、`npm run build` 通过；统计历史表暂未写入。
  范围：接口页能看到当前 up/down 与速率，但看不到状态翻转历史。引擎 `backend/netops/engine/repository/inventory_repository.py` 已有 `save_status_history`、`get_status_timeline` 与统计时间线查询，但基线 schema 未建 `interface_status_history`、`interface_statistics_history` 表，状态变化时也没有调用方，历史始终为空。补齐：新增迁移建两张历史表（接口 ID、旧/新状态、原因、时间，统计表字段对齐引擎 SQL）；在接口保存路径先读旧 `oper_status`，仅状态变化时调用 `save_status_history`；新增 `GET /api/netops/interfaces/{id}/status-history/`（`limit` 默认 50、上限 200，权限 `netops.device.view`）；前端接口详情抽屉增加「状态时间线」区块与刷新。只读查询，不触发采集。
  验收：迁移可建表可回滚；状态不变不写历史、翻转写一条且带原因；接口不存在 404、`limit` 越界 400；响应只含时间、旧/新状态与原因，不含凭据、管理地址或引擎原始异常；测试用假连接，不访问真实数据库，也不写入真实主机或内网地址；`netops.inventory.test_interface_status_history`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

## 知识库评测运行（knowledge/evaluation/run）

- [x] **知识库评测运行（knowledge/evaluation/run）** — 已完成（提交 4bb7a7d）：新增 `POST /api/netops/knowledge/evaluation/run/`（`netops.knowledge.manage`），调用引擎评测并只返回阈值、指标、逐项结论与耗时，剥离用例明细、文档标识与租户标识；数据集/运行脚本缺失或 PostgreSQL 不可用返回 503 中文说明，格式/大小不合法返回 400；知识库「评测观测」页增加「运行评测」按钮与结论表。7 个新用例、`netops.knowledge.tests` 61 个用例、`manage.py check`、`npm run build` 通过。仓库仍缺评测用例与 runner，真实评测会走 503 分支。
  范围：引擎 `knowledge_evaluation_service` 已实现 V1 评测集读取、阈值判定与脱敏报告，但路由只暴露只读的 `ai/evaluation/observability`，无法触发评测；评测依赖的 `docs/knowledge-engine/eval/v1-baseline-cases.yaml` 与 `eval-golden-400.yaml` 不在仓库。补齐：在 `backend/netops/docs/knowledge-engine/eval/` 放入基线用例（或保留缺失检测），新增 `POST /api/netops/knowledge/evaluation/run/`（权限 `netops.knowledge.manage`）调用评测服务并返回脱敏报告，前端知识库页增加「评测」入口与结果展示。
  验收：用例文件缺失返回 503 与中文说明，不伪造空报告；成功路径只返回阈值、指标与通过/失败结论，不含 SQL、chunk 正文、文档 ID 或供应商数据；触发需 manage 权限，只读账号 403；不访问外部模型或真实主机；测试 mock 评测服务；`netops.knowledge.test_knowledge_evaluation`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  备注：接口与页面已落地；上游未提供评测用例与 `scripts/knowledge_baseline_pg.py`，真实评测请求会返回 503，待用例与 runner 确定后即可直接跑通。

## Playbook 执行联动（incidents/{id}/playbooks/{id}/execute）

- [x] **Playbook 执行联动（incidents/{id}/playbooks/{id}/execute）** — 已完成（提交 c6e99a9）：新增 `POST /api/netops/incidents/{id}/playbooks/{scenario_id}/execute/`（`netops.playbook.execute`），只允许执行当前建议中允许手动执行的只读场景，目标设备固定为建议主设备；要求二次确认、执行说明与实施中的配置变更工单，复用执行管线校验目标设备/命令/MFA；执行结束按最终状态写引擎审计。事件详情处置建议表新增执行入口与预填对话框。6 个新用例、`netops.monitoring.tests` 112 个、`netops.automation.tests` 147 个用例、`manage.py check`、`npm run build` 通过；未做真实设备执行。
  范围：故障事件「处置建议」只返回只读建议（`automatic_execution: false`），页面不提供执行按钮；引擎侧没有执行入口、审批或回滚语义。若补齐，需要引擎先提供执行 API，再在本仓库加带审批的执行视图、审计与前端二次确认流。
  验收：执行必须经审批与二次确认，成功/失败都写审计与事件墙，失败不留在半执行状态。
  备注：仓库已有 Playbook 执行管线（`netops.automation.playbook_runs`），本次以故障事件建议白名单 + 变更工单/MFA 审批 + 二次确认接入；未做真实设备执行。

## Shadow 指标对比（metrics/shadow-compare）

- [x] **Shadow 指标对比（metrics/shadow-compare）** — 已完成（提交 8bd9a10）：新增只读 `GET /api/netops/metrics/shadow-compare/`，按设备与指标同时取原生/VictoriaMetrics 样本，返回逐项差值、容差、一致/偏差结论与对比覆盖率，部分不可比时列出原因，全部不可比或 provider 构造失败返回 503；不写观测行、不返回连接串。设备指标区新增对比按钮与结果表。5 个新用例、`netops.monitoring.test_metric_views` 18 个用例、`netops.monitoring.tests` 112 个用例、`manage.py check`、`npm run build` 通过。本地无 VictoriaMetrics，真实双源采样未实测。
  范围：`metric_provider` 支持 native/shadow/victoriametrics 三种来源，但 `metrics` 接口只暴露单一来源的 latest/range/query，无法把 shadow 结果与原生结果并排对比。补齐：新增只读对比 action，按 asset 与 metric key 同时取两来源并返回差值、覆盖率与不可用原因；provider 不可用时返回 503 而非空结果。
  验收：只读、不改写任何指标；provider 未配置返回 503 中文说明；响应不含连接串或凭据。
  备注：接口与页面已落地；本地没有可用的 VictoriaMetrics 实例，真实双源采样未实测，不可用与部分可比分支由 mock 用例覆盖。

## .guac 录像画面回放（pam/sessions/{id}/recording-stream）

- [x] **.guac 录像画面回放** — 已完成（提交 8a66639）：新增 `GET /api/netops/pam/sessions/{id}/recording-stream/`（`netops.pam.view`），与录像下载同权限并以 `inline`、`no-store` 返回录像字节，单独审计 `pam.session.recording.stream`；回放弹窗在 guacamole 格式下用仓库内置 Guacamole 客户端把录像 Blob 在浏览器本地渲染为画面，支持播放/暂停、拖动进度与重播，加载失败回退到脱敏时间线并提示。3 个新用例、`netops.pam.tests` 93 个用例、`manage.py check`、`npm run build` 通过；回放进度随播放刷新，加载中关闭弹窗会中止解析（修复提交 75dd0b2）；本地无真实 .guac 录像，未做浏览器画面抽查。
  范围：`.guac` 录像此前只展示协议时间线，不渲染桌面画面。补齐：服务端提供与下载同权限、可审计的内联字节接口；前端用仓库已内置的 Guacamole 客户端解析录像并在本地渲染，不连接目标主机。
  验收：回放不连接目标主机、不新增凭据字段；接口带 `Cache-Control: no-store` 与 `X-Content-Type-Options: nosniff`；录像不存在 404、未完成 400；读取失败时页面提示并回退时间线。
  备注：录像原文复用与下载相同的权限与审计通道，不新增匿名或旁路入口。

## 远程桌面内置 Guacamole 网关（guacd 编排）

- [x] **远程桌面内置 Guacamole 网关（guacd 编排）** — 已完成（提交 9e63c86）：标准 PostgreSQL Compose 增加 `guacamole/guacamole:1.6.0` 与 `guacamole/guacd:1.6.0`，只接入内部网络 `remote_desktop_api` / `remote_desktop_protocol`，guacd 另接 `remote_desktop_egress`，均不发布宿主机端口；新增共享录像卷 `netops_remote_desktop_recordings`，后端创建会话目录后移交 UID 1000 供 guacd 写入；`start.sh` / `start.ps1` 首次启动生成 32 位十六进制 `GUACAMOLE_JSON_SECRET_KEY`，已有 `.env` 自动补齐。`docker compose config -q`、`netops.pam.tests` 94 个用例、`manage.py check`、`npm run build` 通过；另用本地临时容器验证 `guacamole-auth-json` 扩展加载与引擎 `create_connection` 鉴权握手成功，未做真实 RDP/VNC 会话与录像写入联调。
  范围：远程桌面依赖外部 Guacamole 网关与 guacd，应用镜像内不启动；本次把二者作为独立服务纳入标准 Compose，并提供 JSON 认证密钥、内部网络与共享录像目录。
  验收：网关不可用时给出明确提示；不把网关凭据写入仓库。
  备注：网关以独立容器随 Compose 提供，不打包进应用镜像；外部网关仍可通过 `GUACAMOLE_BASE_URL` 覆盖。

## WAN 分组删除与 SLA 历史（wan-link-groups/{id} DELETE、wan-circuits/{id}/sla-history）

- [x] **WAN 分组删除与 SLA 历史（wan-link-groups/{id} DELETE、wan-circuits/{id}/sla-history）** — 已完成（提交 53082fe）：引擎补 `delete_wan_link_group`（按租户/资源范围校验，分组仍有成员抛专用异常，接口 409）与 `list_wan_circuit_sla_history`（按时间倒序分页）；新增 `DELETE /api/netops/wan-link-groups/{id}/` 与 `GET /api/netops/wan-links/{id}/sla-history/`（`netops.wan.view`）；WAN 页分组表加删除按钮、SLA 区加策略历史表。10 个新用例、`netops.monitoring.tests` 112 个用例、`manage.py check`、`npm run build` 通过。本地无 PostgreSQL，真实 SQL 未执行。
  范围：WAN 分组视图注明「引擎不提供删除」，SLA 只能查当前策略、不能查历史；引擎没有 `delete_wan_link_group` 与 SLA 历史查询函数。补齐需要先在引擎侧提供这两个能力，再在本仓库加删除（带成员校验）与历史列表接口及页面。
  验收：删除前校验分组仍被引用时返回 409；历史只读、按时间倒序分页。
  备注：所需引擎函数已在本仓库 `backend/netops/engine/services` 补齐并落地接口与页面；本地无 PostgreSQL，真实库 SQL 未实测。

## Grafana 告警 Webhook 接入（alerts/webhook/grafana）

- [x] **Grafana 告警 Webhook 接入（alerts/webhook/grafana）**
  范围：平台已有告警中心、告警规则与通知渠道，但外部 Grafana 统一告警无法写入平台，外部监控只能在 Grafana 里自闭环。上游提供 `POST /alerts/webhook/grafana`，按去重键写入 `alert_events`/`alert_activity`。后端新增 `backend/netops/monitoring/grafana_webhook.py` 负责载荷解析、去重键、设备关联与 `alert_events`/`alert_activity` 落库，`backend/netops/monitoring/webhook_views.py` 负责令牌校验与请求边界，路由 `POST /api/netops/alerts/webhook/grafana/`；令牌取自 `NETOPS_GRAFANA_WEBHOOK_TOKEN`。前端在 `/netops/alert-config` 新增「Webhook 接入」页签（接入地址、请求头、请求示例、字段说明与复制）。文档同步 `docs/网络运维平台集成.md`、`docs/configuration.md`、`docs/维护记录.md`。
  验收：未配置令牌返回 503、令牌不符 403、请求体非对象或 `alerts` 非数组或超过 500 条返回 400；`firing` 新建或刷新未关闭告警，`resolved`/`ok` 关闭告警，状态变化写 `alert_activity`；去重键优先 `fingerprint`，缺失时按告警名 + 对象 + IP 生成；设备按 `device_id`/`hostname`/IP 关联；不投递通知、不触发采集、不返回凭据，写失败整批回滚；路由可反解；`netops.monitoring.test_grafana_webhook`、`netops.monitoring.tests` 带内存上限通过；`manage.py check` 与 `npm run build` 通过；中文源码与文档 UTF-8 无乱码；测试不访问真实数据库，不写入真实主机或内网地址。
- 结果：`eeab9bf` 已完成；`netops.monitoring.test_grafana_webhook` 24 个、`netops.monitoring.tests` 110 个用例通过，`manage.py check` 与 `npm run build` 通过；接入端点使用共享令牌鉴权，写 `alert_events`/`alert_activity`，不投递通知、不触发采集、不返回凭据，无迁移；中文源码与文档 UTF-8 无乱码。

## FHRP 组当前观测状态（ipam/fhrp/groups/{id}/current）

- [x] **FHRP 组当前观测状态（ipam/fhrp/groups/{id}/current）**
  范围：FHRP 页面能维护冗余组、成员与虚拟 IP，但看不到成员设备当前上报的 HSRP/VRRP 状态（活动/备份、优先级、虚拟 IP、Master 地址）与最近采集是否完整，排障只能去 SNMP 采集页反查。上游提供 `GET /ipam/fhrp/groups/{group_id}/current`。后端新增 `backend/netops/network/fhrp_current_ops.py`：先按组详情取协议、组号、地址族与成员，非 HSRP/VRRP 或无成员时直接返回空结果；调用引擎 `list_current_fhrp_observation_projection` 与 `get_current_fhrp_collection_states`，按成员设备与规范化接口、协议、组号、地址族过滤观测，最多返回 500 条，并附带成员采集状态；响应投影观测字段 `id`、`device_id`、`device_name`、`hostname`、`site_name`、`address_space_id`、`address_space_name`、`scope_status`、`scope_reason`、`protocol`、`group_id`、`address_family`、`interface_name`、`normalized_interface_name`、`priority`、`state`、`master_address`、`virtual_ip`、`virtual_mac`、`generation`、`observed_at`、`last_success_at`、`collection_status`、`coverage_complete`、`evidence_status`，采集状态投影 `device_id`、`device_name`、`protocol`、`latest_status`、`latest_attempt_generation`、`last_success_generation`、`last_attempt_at`、`last_completed_at`、`last_success_at`、`current_row_count`、`last_error_code`、`updated_at`；`FhrpGroupViewSet` 增加 `current` 动作（`GET ipam-fhrp-groups/{id}/current/`，权限 `netops.ipam.view`）。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsFhrp.vue` 详情抽屉新增「当前状态」区块，展示成员观测与采集状态，支持刷新。
  验收：组不存在返回 404；非 HSRP/VRRP 或无成员返回空列表且不调用引擎观测函数；只返回上述白名单字段，不含租户、VRF、采集运行 ID、原始 SNMP 载荷或引擎异常原文；只读、不写库、不触发采集、不创建或修改正式 VIP；路由可反解且要求 `netops.ipam.view`；测试 mock 组详情与引擎服务，不访问真实数据库，也不写入真实主机或内网地址；`netops.network.test_fhrp_current`、`netops.network.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`ed2d79c` 已完成；`netops.network.test_fhrp_current` 10 个、`netops.network.tests` 58 个用例通过，`manage.py check` 与 `npm run build` 通过；只读调用引擎当前 FHRP 投影与采集状态并投影白名单字段，不写库、不触发采集，无迁移；中文源码与文档 UTF-8 无乱码。

## 配置模板全局变量库（global-vars）

- [x] **配置模板全局变量库（global-vars）**
  范围：配置模板的公共变量（如站点编码、域名后缀）散落在各模板参数里，缺少统一维护入口；上游提供 `GET/POST /vars` 与 `PUT/DELETE /vars/{id}`。后端新增 `backend/netops/config/global_vars.py`：直接读写引擎共享的 `global_vars` 表，列表支持 `keyword`（≤120，按变量名忽略大小写模糊匹配）并按变量名排序，响应只投影 `id`、`key`、`value`、`created_at`、`updated_at`；变量名要求 1–64 字符、以字母或下划线开头且只含字母数字下划线，变量值上限 4096 字符，变量名忽略大小写唯一（重复返回 409），不存在返回 404；`views.py` 新增 `GlobalVarViewSet`（`global-vars` 路由，列表/详情 `netops.config.view`，增改删 `netops.config.manage`，写操作写事件墙），`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsConfigTemplates.vue` 工具栏增加「全局变量」按钮与弹窗，支持搜索、新增、编辑、删除，只读账号仅可浏览。
  验收：变量名为空、超长、非法字符或变量值超长返回 400；重复变量名返回 409；变量不存在返回 404；响应只含上述白名单字段，不含租户、内部审计字段或引擎异常原文；写操作要求 `netops.config.manage`，只读账号 403；列表只读、不写库；测试用假连接，不访问真实数据库，也不写入真实主机或内网地址；`netops.config.test_global_vars`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`a143732` 已完成；`netops.config.test_global_vars` 29 个、`netops.config.tests` 82 个用例通过，`manage.py check` 与 `npm run build` 通过；直接读写 `global_vars` 表并投影白名单字段，无迁移；中文源码与文档 UTF-8 无乱码。

## 服务器资产密码轮换状态（assets/{id}/rotation-status）

- [x] **服务器资产密码轮换状态（assets/{id}/rotation-status）**
  范围：凭据中心能看全局轮换状态与历史，但服务器资产详情看不出这台资产关联设备的轮换是否成功、最近何时轮换、失败原因是什么，只能回凭据页反查。上游提供 `GET /assets/{asset_id}/rotation-status`。后端在 `backend/netops/inventory/rotation.py` 增加 `get_asset_rotation_status`：先确认资产存在（否则 `LookupError` → 404），再按 `devices.asset_id` 取 `rotation_status`、`lifecycle_status`、`password_last_rotated`、`takeover_error`；资产未关联设备时返回 `rotation_status='none'` 与空字段，`takeover_error` 截断 500 字符；`asset_views.py` 新增 `ServerAssetRotationStatusView`（`GET assets/servers/{id}/rotation-status/`，权限 `netops.device.view`），`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsServers.vue` 详情抽屉新增「密码轮换」区块，展示状态标签、最近轮换时间、生命周期与接管错误，并支持刷新。
  验收：资产不存在返回 404；响应只含 `asset_id`、`rotation_status`、`lifecycle_status`、`password_last_rotated`、`takeover_error`，不含口令、密文、凭据或引擎原始异常；未关联设备时状态为 `none`；只读、不写库、不触发轮换；路由可反解且要求 `netops.device.view`；测试 mock 数据库连接，不访问真实数据库，也不写入真实主机或内网地址；`netops.inventory.test_server_rotation_status`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`f862595` 已完成；`netops.inventory.test_server_rotation_status` 9 个、`netops.inventory.tests` 41 个用例通过，`manage.py check` 与 `npm run build` 通过；只读查询资产与设备轮换字段并投影白名单，不写库，无迁移；中文源码与文档 UTF-8 无乱码。

## 设备硬件发现交接状态（devices/{id}/snmp-discovery）

- [x] **设备硬件发现交接状态（devices/{id}/snmp-discovery）**
  范围：设备的 SNMP 硬件发现与轮询由绑定的 LibreNMS 运行时负责，但页面没有入口说明这一点，用户容易把「硬件传感器/发现诊断为空」误判为平台故障。上游提供 `GET /devices/{device_id}/snmp-discovery`，明确返回交接状态与设备身份。后端新增 `backend/netops/inventory/snmp_discovery_ops.py`：只读设备台账，设备不存在抛 `LookupError`（404），响应固定 `status=delegated_to_librenms`、中文 `reason`、`identity`（厂商/平台/型号）、`serial_number`（优先 `serial_number`、回退 `sn`）与空的 `metrics`/`interface`/`exporter_module`；`DeviceViewSet` 增加 `snmp_discovery` 动作（`GET devices/{id}/snmp-discovery/`，权限 `netops.device.view`），异常统一走 `translate_engine_exception`。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsDevices.vue` 详情抽屉「诊断」区增加「硬件发现」按钮与对话框，展示交接说明、身份与序列号。
  验收：设备不存在返回 404；响应只含 `device_id`、`status`、`reason`、`identity`、`serial_number`、`metrics`、`interface`、`exporter_module`，不含管理地址、凭据、团体名或引擎原始异常；只读、不触发采集、不访问外部服务、不写库；路由可反解且要求 `netops.device.view`；测试 mock 设备台账，不访问真实数据库，也不写入真实主机或内网地址；`netops.inventory.test_snmp_discovery`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`f0b5a9d` 已完成；`netops.inventory.test_snmp_discovery` 10 个、`netops.inventory.tests` 41 个用例通过，`manage.py check` 与 `npm run build` 通过；只读台账并投影白名单字段，不写库、不触发采集，无迁移；中文源码与文档 UTF-8 无乱码。

## 机架 U 位占用快速校验（racks/validate-u）

- [x] **机架 U 位占用快速校验（racks/validate-u）**
  范围：机架上架前的占用预检只能走 `POST /cmdb-rack-devices/validate/`，必须带设备类型与完整上架字段，想在拖拽或排布前快速确认「某机架从第 N U 起连续 M U 是否可用」时没有轻量入口。上游提供 `GET /racks/validate-u?rack=...&start_u=...&u_height=...`，按机架引用与 U 位范围返回可用性、原因与告警。后端在 `backend/netops/network/rack_ops_service.py` 增加 `validate_u`：校验机架引用与 1–200 的起始 U、1–100 的占用高度，按 ID/编码/名称解析机架（重名返回 409），可选把 `exclude_asset_id` 映射为机架设备 ID 后交给引擎 `rack_placement_service.validate`（不要求设备类型、`check_asset=False`），响应投影 `valid`、`rack_id`、`rack_name`、`rack_code`、`start_u`、`u_height`、`position`、`mount_kind`、`reason`、`errors`、`warnings`；`RackDeviceViewSet` 增加 `validate_u` 动作（`GET cmdb-rack-devices/validate-u/`，权限 `netops.cmdb.view`）。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsCmdb.vue` 机房三维编排抽屉增加「U 位校验」按钮与弹窗，选择机架、起始 U、占用高度、安装面与挂载方式后展示可用性与告警。
  验收：缺少机架引用或 U 位参数非法返回 400；机架不存在返回 404、名称重名返回 409；响应只含上述白名单字段，不返回占用设备明细、凭据或引擎异常原文；只读、不写库、不生成迁移批次；路由可反解且要求 `netops.cmdb.view`；测试 mock 引擎放置校验与机架解析，不访问真实数据库，也不写入真实主机或内网地址；`netops.network.test_rack_validate_u`、`netops.network.tests`、`netops.network.test_rack_batch` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`d27c178` 已完成；`netops.network.test_rack_validate_u` 14 个、`netops.network.tests` 58 个、`netops.network.test_rack_batch` 19 个用例通过，`manage.py check` 与 `npm run build` 通过；只读调用引擎 `rack_placement_service.validate` 并投影白名单字段，不写库，无迁移；中文源码与文档 UTF-8 无乱码。

## 机架批量设备索引与跨柜链路概览（racks/device-index）

- [x] **机架批量设备索引与跨柜链路概览（racks/device-index）**
  范围：机房视图一次只打开一批机架，想判断哪些链路跨机柜时只能逐个机架查布局或去拓扑页手工比对，没有批量「机架 → 设备身份」索引。上游提供 `GET /racks/device-index?rack_ids=...`，一次最多 100 个机架，返回按机架分组的轻量设备身份索引，供多机柜拓扑连线复用。后端在 `backend/netops/network/rack_ops_service.py` 增加 `device_index`：拆分并去重逗号分隔的机架标识、限制 100 个、只用一次 SQL 过滤出真实存在的机架，再调用引擎 `rack_service.list_rack_device_index`，响应按白名单投影 `id`、`name`、`physical_hostname`、`network_device_id`、`network_hostname`，并返回 `requested_count`、`rack_count`、`device_count`、`limit`、`truncated`；`RackViewSet` 增加 `device_index` 动作（`GET cmdb-racks/device-index/`，权限 `netops.cmdb.view`，`rack_ids`/`ids` 参数）。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsCmdb.vue` 机房三维编排抽屉在具备 `netops.topology.view` 时，用该索引把拓扑物理链路两端映射到机架，展示「跨柜链路」区块（源/目标机架、设备、端口、状态，最多 300 行），按机房范围收敛。
  验收：不传机架标识时不执行 SQL；标识去重、忽略空项、最多 100 个且超出时 `truncated=true`；未知机架不出现在结果中；响应只含上述白名单字段，不含租户、资产主键、管理地址或原始 LLDP 载荷；只读、不写库；路由可反解且要求 `netops.cmdb.view`；前端无拓扑权限时不请求链路；测试 mock 引擎索引函数与数据库连接，不访问真实数据库，也不写入真实主机或内网地址；`netops.network.test_rack_device_index`、`netops.network.tests`、`netops.network.test_rack_batch` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`c008153` 已完成；`netops.network.test_rack_device_index` 10 个、`netops.network.tests` 58 个、`netops.network.test_rack_batch` 19 个用例通过，`manage.py check` 与 `npm run build` 通过；只读调用引擎 `list_rack_device_index` 并投影白名单字段，不写库，无迁移；中文源码与文档 UTF-8 无乱码。

## Telemetry 设备配置预校验（telemetry/devices/{id}/validate）

- [x] **Telemetry 设备配置预校验（telemetry/devices/{id}/validate）**
  范围：设备 Telemetry 配置只能保存后才知道协议档案、采集器、TLS 与允许来源是否满足启用条件，保存又会生成发布任务；缺少不影响现网的预检入口。上游提供 `POST /telemetry/devices/{device_id}/validate`，用与保存相同的请求体做只读校验，不写库、不生成任务。后端在 `backend/netops/monitoring/telemetry_views.py` 的 `TelemetryViewSet` 增加 `device_validate` 动作（`POST devices/{id}/validate/`，权限 `netops.monitoring.manage`）：用 `_payload('TelemetryDeviceConfigUpsert', ...)` 校验请求体、调用引擎 `validate_device_config`，异常统一走 `translate_engine_exception`；响应投影 `valid`、`device_id`、`profile_id`、`support_status`、估算序列/采样率、允许来源数、就绪与状态、档案匹配状态/字段/说明、版本确认、设备来源地址以及采集器端点字段。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsTelemetry.vue` 订阅页在管理权限下增加「配置预检」入口，选择设备/协议档案/采集器/允许来源后展示校验结果。
  验收：请求体非法返回 400；设备、协议档案或采集器不存在按引擎状态码映射（404/409）；响应只含上述白名单字段，不含租户、端点之外的内部键或引擎异常原文；未配置设备端点时结果中 `endpoint_configured=false`；只读、不写库、不生成发布任务；路由可反解且要求 `netops.monitoring.manage`；测试 mock 引擎服务，不访问真实数据库，也不写入真实主机或内网地址；`netops.monitoring.test_telemetry_device_validate`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`ad4ea9b` 已完成；`netops.monitoring.test_telemetry_device_validate` 10 个、`netops.monitoring.tests` 110 个用例通过，`manage.py check` 与 `npm run build` 通过；只读调用引擎 `validate_device_config` 并投影白名单字段，不写库、不生成发布任务，无迁移；中文源码与文档 UTF-8 无乱码。

## PAM 命令事件风险解释（pam/command-events/{id}/risk-explanation）

- [x] **PAM 命令事件风险解释（pam/command-events/{id}/risk-explanation）**
  范围：会话详情的「结构化命令事件」已能看到风险等级、策略判定与确认要求，但看不到引擎为什么给出该等级；排障与复核时只能凭经验判断。上游提供 `GET /pam/command-events/{command_event_id}/risk-explanation`，按命令事件返回确定性的风险原因码、风险维度与策略判定。后端在 `backend/netops/pam/risk.py` 增加 `explain_command_event`：校验事件标识长度、调用引擎 `pam_audit_service.explain_command_risk`，事件不存在转成 404，响应只投影 `command_event_id`、`risk_level`、`policy_decision`、`confirmation_required`、`reasons`、`dimensions`、`generated_by`，不返回租户、原始命令或引擎异常原文；`views.py` 新增 `PamCommandEventRiskExplanationView`（`netops.pam.view`，`pam` 模块开关），`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsPam.vue` 结构化命令事件表格增加「解释」操作与说明弹窗，把原因码翻译成中文。
  验收：事件不存在返回 404；事件标识为空或超过 128 字符返回 400；响应只含上述白名单字段，不含 `tenant_id`、原始命令、原始输出或引擎异常；`reasons` 非列表回落空列表、`dimensions` 非对象回落空对象、`risk_level`/`policy_decision` 统一大写；只读、不写库；路由可反解且要求 `netops.pam.view`；测试 mock 引擎服务，不访问真实数据库，也不写入真实主机或内网地址；`netops.pam.test_pam_command_risk_explanation`、`netops.pam.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`ef8be67` 已完成；`netops.pam.test_pam_command_risk_explanation` 9 个、`netops.pam.tests` 89 个用例通过，`manage.py check` 与 `npm run build` 通过；只读调用引擎 `explain_command_risk` 并投影白名单字段，无迁移；中文源码与文档 UTF-8 无乱码。

## Telemetry 发布任务详情（telemetry/jobs/{id}）

- [x] **Telemetry 发布任务详情（telemetry/jobs/{id}）**
  范围：发布任务抽屉只有列表行（时间、采集器、动作、版本、状态、尝试次数、错误码），失败任务看不到更新时间、目标设备配置/订阅以及完整状态，排查只能直接查库。上游提供 `GET /telemetry/jobs/{job_id}`（按租户与设备可见范围校验）。后端在 `backend/netops/monitoring/telemetry_views.py` 的 `TelemetryViewSet` 增加 `job_detail` 动作（`GET jobs/{id}/`，权限 `netops.monitoring.view`，调用引擎 `telemetry_config_service.get_job`），响应只投影 `id`、`collector_id`、`device_config_id`、`subscription_id`、`action`、`desired_version`、`state`、`attempt`、`error_code`、`created_at`、`updated_at`，不返回 `tenant_id`、`idempotency_key`、租约或引擎原文。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsTelemetry.vue` 发布任务表格增加「详情」操作与详情弹窗。
  验收：任务不存在或不可见返回 404；响应只含上述白名单字段，不含 `tenant_id`、`idempotency_key`、`lease_owner`、`lease_expires_at`、`next_retry_at`；路由可反解且要求 `netops.monitoring.view`；只读、不写库、不修改环境变量；测试 mock 引擎服务，不访问真实数据库，也不写入真实主机或内网地址；`netops.monitoring.test_telemetry_job_detail`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`0943ea0` 已完成；`netops.monitoring.test_telemetry_job_detail` 7 个、`netops.monitoring.tests` 110 个用例通过，`manage.py check` 与 `npm run build` 通过；只读调用引擎 `get_job` 并投影白名单字段，无迁移；中文源码与文档 UTF-8 无乱码。

## Telemetry 采集器目标端点校验（telemetry/collectors/{id}/endpoint/validate）

- [x] **Telemetry 采集器目标端点校验（telemetry/collectors/{id}/endpoint/validate）**
  范围：采集器页只能看到容量和发布状态，设备侧要连的 gRPC 目标地址与端口是否已正确配置没有可视入口；排障时只能去服务器上看环境变量。上游提供 `POST /telemetry/collectors/{collector_id}/endpoint/validate`，只读取环境配置、校验采集器存在且启用，不修改 `.env`。后端在 `backend/netops/monitoring/telemetry_views.py` 的 `TelemetryViewSet` 增加 `collector_endpoint_validate` 动作（`POST collectors/{id}/endpoint/validate`，权限 `netops.monitoring.manage`，调用引擎 `validate_collector_endpoint`，异常统一走 `translate_engine_exception`）。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsTelemetry.vue` 采集器表格在管理权限下增加「校验端点」按钮，弹窗展示是否可用、目标地址、gRPC 端口、配置状态、错误码与提示，未配置时给出明确告警。
  验收：只读、不写环境变量与数据库；采集器不存在返回 404，非本地专用采集器或已停用返回 409；响应只含 `collector_id`、`valid`、`target_address`、`grpc_port`、`endpoint_configured`、`error_code`、`message`，不返回密钥或引擎异常原文；未配置时 `valid=false`、`error_code=TELEMETRY_COLLECTOR_ENDPOINT_UNCONFIGURED`；路由可反解且要求 `netops.monitoring.manage`，只读账号 403；测试 mock 引擎服务，不访问真实数据库，也不写入真实主机或内网地址；`netops.monitoring.test_collector_endpoint_validate`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`d4e79fe` 已完成；`netops.monitoring.test_collector_endpoint_validate` 11 个、`netops.monitoring.tests` 110 个用例通过，`manage.py check` 与 `npm run build` 通过；只读调用引擎 `validate_collector_endpoint` 并投影白名单字段，无迁移；中文源码与文档 UTF-8 无乱码。

## PAM 会话结构化命令事件（pam/sessions/{id}/command-events）

- [x] **PAM 会话结构化命令事件（pam/sessions/{id}/command-events）**
  范围：会话详情的命令流水只返回相对时间、命令文本、数字风险、策略与执行状态，看不到规范化动作、厂商平台、CLI 模式、风险维度、是否需要确认、接受状态与起止时间；排查命令审计时仍要直接查库。上游提供 `GET /pam/sessions/{session_id}/command-events`（结构化投影、分页，绝不返回原始击键）。后端在 `backend/netops/pam/services.py` 增加 `list_session_command_events`：校验会话存在、`limit` 1–500 与 `offset` ≥0，读取 `pam_command_events` 白名单列并解析 `risk_dimensions_json`，返回 `items`/`total`/`limit`/`offset`；`views.py` 的 `PamSessionViewSet` 增加 `command_events` 动作（`netops.pam.view`）。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsPam.vue` 会话详情在命令流水下方增加「结构化命令事件」分页表格。
  验收：会话不存在返回 404；`limit` 非整数、越界或 `offset` 负数返回 400；响应只含白名单字段，`risk_dimensions_json` 解析失败回落空对象，不返回录像路径、原始击键或引擎异常；分页总数与窗口正确；路由可反解且要求 `netops.pam.view`；测试用假连接，不访问真实数据库；`netops.pam.test_pam_command_events`、`netops.pam.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`dd634da` 已完成；`netops.pam.test_pam_command_events` 12 个、`netops.pam.tests` 89 个用例通过，`manage.py check` 与 `npm run build` 通过；只读查询 `pam_sessions` 与 `pam_command_events`，无迁移；中文源码与文档 UTF-8 无乱码。

## PAM 远程桌面档案批量查询（pam/remote-desktop-profiles）

- [x] **PAM 远程桌面档案批量查询（pam/remote-desktop-profiles）**
  范围：单资产档案已可读，但发起会话时只能在选中资产后逐个读取；资产下拉无法提示哪些资产已配置可用的 RDP/VNC 档案。上游提供 `GET /pam/remote-desktop-profiles?asset_ids=a,b`（单次最多 200 个资产，按调用者资源范围过滤）。后端在 `backend/netops/pam/remote_desktop.py` 增加 `list_profiles_batch`：解析并去重资产 ID、校验单条长度与总数、调用引擎 `list_scoped_profiles` 按资源范围取档案、保持请求顺序分组返回；`views.py` 新增 `PamRemoteDesktopProfileBatchView`（`netops.pam.view`，`pam` 模块开关），`urls.py` 注册 `pam/remote-desktop-profiles/`。前端 `api/modules/netops.js` 增加封装；`NetopsPam.vue` 发起会话对话框在资产搜索结果中标注可用协议，未配置档案的资产不再误导用户。
  验收：空 `asset_ids` 返回空列表且不查库；重复 ID 去重；单条 ID 不超过 200 字符、单次不超过 200 个资产；响应只含档案白名单字段与按资产分组结果，不返回密码、密文或地址；越权资产由引擎资源范围过滤，受限账号无授权站点时 fail-closed；路由可反解且要求 `netops.pam.view`；测试用假连接与 mock 引擎，不访问真实数据库；`netops.pam.test_remote_desktop_profiles`、`netops.pam.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`db07f67` 已完成；`netops.pam.test_remote_desktop_profiles` 12 个、`netops.pam.tests` 89 个用例通过，`manage.py check` 与 `npm run build` 通过；只读查询 `asset_remote_desktop_profiles`，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 提供商详情、健康与引用预检（ai/providers/{id} GET）

- [x] **AI 提供商详情、健康与引用预检（ai/providers/{id} GET）**
  范围：提供商目录只有列表行，单条详情、最近错误时间与模型/场景路由引用都看不到；排查提供商异常或准备停用/删除时只能翻列表或直接查库。上游提供 `GET /providers/{provider_id}`、`GET /providers/{provider_id}/health` 与 `GET /providers/{provider_id}/delete-preview`。后端在 `backend/netops/knowledge/provider_ops.py` 增加 `get_provider`、`provider_health`、`delete_preview`：详情复用白名单投影；健康返回状态、最近巡检/成功/错误码与错误时间；引用预检统计该提供商的模型（标识、名称、启停）与主/回退场景路由，`can_delete` 仅在无模型且无路由时为真；提供商不存在统一返回 404，响应不含地址、代理、密钥或审批信息。`provider_views.py` 的 `AiProviderUpdateView` 增加 GET（读权限 `aiops.config.view`，写仍为 `aiops.config.manage`），新增 `AiProviderHealthView`（`aiops.config.view`）与 `AiProviderDeletePreviewView`（`aiops.config.manage`）；`urls.py` 注册 `health/` 与 `delete-preview/` 路由，详情复用原路径。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 提供商表格新增「详情」对话框，展示运行配置、最近健康与引用关系；引用预检仅在管理权限下加载。
  验收：详情 GET 要求 `aiops.config.view`，健康 GET 要求 `aiops.config.view`，引用预检要求 `aiops.config.manage`；PUT/PATCH 仍要求 `aiops.config.manage`；提供商不存在返回 404；详情与健康响应不含地址、代理、密钥（含掩码）或审批字段；引用预检按模型与场景路由计数，`can_delete` 仅在两者都为空时为真；路由可反解；测试用假连接模拟查询，不访问真实数据库；`netops.knowledge.test_ai_provider_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`53de9e2` 已完成；`netops.knowledge.test_ai_provider_catalog` 38 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；只读查询引擎 `ai_provider`、`ai_model` 与 `ai_model_route`，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 提供商运行配置维护（ai/providers/{id} PUT/PATCH）

- [x] **AI 提供商运行配置维护（ai/providers/{id} PUT/PATCH）**
  范围：提供商目录只能浏览，启用状态、超时、重试、数据区域、数据分级、禁止训练确认、保留天数与标签都无法在页面维护，接入或停用提供商后只能直接改库。上游提供 `PUT /providers/{provider_id}`，同时会处理地址、代理与密钥；本仓库只吸收非敏感运行配置。后端在 `backend/netops/knowledge/provider_ops.py` 增加 `update_provider(conn, provider_id, data)`：只接受 `name`、`enabled`、`timeout`（1–600）、`max_retries`（0–10）、`data_region`（≤64，空值记 `unknown`）、`allowed_data_classification`（PUBLIC/INTERNAL/CONFIDENTIAL）、`no_training_confirmed`、`retention_days`（0–3650，可空）与 `tags`（≤32 个、单个 ≤64，逗号或数组输入，去重）；地址、代理、密钥、类型与审批字段明确拒绝；提供商不存在返回 404；校验全部通过后才写入，并刷新 `updated_at`，返回白名单投影与 `updated_fields`。`provider_views.py` 新增 `AiProviderUpdateView`（PUT/PATCH `/api/netops/ai/providers/{provider_id}/`，`aiops.config.manage`），提交事务并镜像事件墙（`aiops.provider.update`，只记录字段名）。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 提供商表格新增「编辑」对话框，维护上述字段，保存后刷新提供商与模型目录。
  验收：PUT/PATCH 要求 `aiops.config.manage`；只接受白名单字段，地址、代理、密钥、提供商类型与审批字段返回 400；名称空、超时/重试/保留天数越界、数据分级非法、标签过多或非字符串均返回 400 且不写库；提供商不存在返回 404；成功返回 200、白名单投影与 `updated_fields`，响应不含地址、密钥或掩码；事件墙只记录字段名；前端仅在有管理权限时显示编辑入口；路由可反解；测试用假连接模拟查询与写入，不访问真实数据库；`netops.knowledge.test_ai_provider_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`c94407d` 已完成；`netops.knowledge.test_ai_provider_catalog` 26 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；只更新引擎 `ai_provider` 的非敏感运行配置，无迁移；中文源码与文档 UTF-8 无乱码。

## 知识库元数据厂商/平台选项（knowledge/options）

- [x] **知识库元数据厂商/平台选项（knowledge/options）**
  范围：上传知识文档与新建知识来源时，厂商、平台只能手工输入，容易与资产台账中的名称不一致，后续按厂商/平台筛选文档时出现同义重复；上游提供 `GET /assistant/knowledge-options`，从 `physical_assets` 聚合资产中已存在的厂商/平台组合。后端在 `backend/netops/knowledge/services.py` 增加 `list_asset_options()`：调用引擎 `list_asset_vendor_platform_options()`，去除空白与重复的厂商/平台、归零非法资产计数、按厂商与平台分别限制 300/200 条、文本截断 128 字符，返回 `source`、`asset_count` 与 `vendors[].platforms[].asset_count`；`KnowledgeOverviewViewSet` 增加 `options` 动作（GET `/api/netops/knowledge/options/`，`netops.knowledge.view`），只读、不触达外部服务。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsKnowledge.vue` 在上传文档与新建来源对话框把厂商、平台改为可搜索、可手填的下拉，选项按当前厂商联动，打开对话框时按需加载，页面刷新时一并加载。
  验收：接口要求 `netops.knowledge.view`；只返回资产台账中的厂商/平台名称与计数，不含地址、凭据或资产明细；空白与重复项被过滤，计数非法时归零，超限按 300/200 截断；空台账返回空列表而非报错；下拉仍允许手填未登记的名称；路由可反解；测试 mock 引擎聚合函数，不访问真实数据库；`netops.knowledge.test_knowledge_options`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`f0de997` 已完成；`netops.knowledge.test_knowledge_options` 8 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；只读聚合引擎 `physical_assets`，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 实验观测（ai/evaluation/observability）

- [x] **AI 实验观测（ai/evaluation/observability）**
  范围：知识检索已有轨迹浏览，但评测实验的运行、灰度指针与影子观测只存在于引擎库表，页面看不到最近实验、灰度比例与排序差异；上游提供 `GET /knowledge/evaluation` 系列，其中报告与 fixture 依赖本仓库未携带的数据集文件，只有观测接口可由数据库驱动。后端新增 `backend/netops/knowledge/experiment_observability_ops.py`：`observability(limit, tenant_id)` 校验 `limit` 1–100（默认 50）、租户缺省 `tenant-default`，延迟导入并调用引擎 `get_experiment_observability`；实验持久化需要 PostgreSQL，不可用时由视图映射 503。新增 `evaluation_views.py` 的 `AiExperimentObservabilityView`（GET `/api/netops/ai/evaluation/observability/`，`netops.knowledge.view`），只读、返回已脱敏的实验运行、灰度指针与影子观测；`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsKnowledge.vue` 在「检索轨迹」旁新增「评测观测」页签，展示运行/灰度/影子三类表格与条数切换，不可用时显示提示。
  验收：接口要求 `netops.knowledge.view`；`limit` 非整数或超出 1–100 返回 400；租户取当前账号、缺省 `tenant-default`；响应只含引擎已脱敏字段，不含提示词、答案、文档或分块标识；实验持久化不可用返回 503 而非空结果；只读且不触达外部服务；模块导入不要求 PostgreSQL（`manage.py check` 在 SQLite 配置下通过）；路由可反解；测试 mock 引擎观测函数，不访问真实数据库；`netops.knowledge.test_ai_experiment_observability`、`netops.knowledge.test_ai_provider_catalog`、`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`b56b199` 已完成；`netops.knowledge.test_ai_experiment_observability` 8 个、`netops.knowledge.test_ai_provider_catalog` 18 个、`netops.knowledge.test_ai_model_catalog` 89 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；只读调用引擎实验观测，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 提供商密钥历史（ai/providers/{id}/key-history）

- [x] **AI 提供商密钥历史（ai/providers/{id}/key-history）**
  范围：提供商目录只展示当前是否已配置密钥，密钥轮换与失效后无法确认历史版本、操作人与原因；排障时只能直接查库。上游提供 `GET /providers/{provider_id}/key-history`，但返回掩码密钥，本仓库不吸收。后端在 `backend/netops/knowledge/provider_ops.py` 增加 `key_history(conn, provider_id)`：`provider_id` 校验 1–128 字符；提供商不存在返回 404；读取 `ai_provider_key_rotation` 最近 50 个版本（版本号、状态、创建人/时间、退役/失效时间、是否保留密文）与 `ai_provider_key_audit` 最近 100 条审计（版本、动作、操作人、原因码、时间），不返回密钥明文、密文或掩码值。`provider_views.py` 新增 `AiProviderKeyHistoryView`（GET `/api/netops/ai/providers/{provider_id}/key-history/`，`aiops.config.manage`），只读、不触达提供商；`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 在模型目录下方增加提供商概览（名称、类型、数据区域、健康、密钥配置、启停），行内「密钥历史」打开对话框展示版本与审计表，并提示不返回密钥内容。
  验收：接口要求 `aiops.config.manage`；提供商不存在返回 404，标识为空返回 400；版本按版本号倒序、审计按时间倒序，分别最多 50/100 条；响应只含白名单字段，密钥明文、密文、掩码值与地址不出现；空历史返回空列表而非报错；只读且不触达提供商；前端仅在具备管理权限时提供密钥历史入口；路由可反解；测试用假连接模拟查询，不访问真实数据库；`netops.knowledge.test_ai_provider_catalog`、`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`29ed799` 已完成；`netops.knowledge.test_ai_provider_catalog` 18 个、`netops.knowledge.test_ai_model_catalog` 89 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；只读查询密钥轮换与审计表，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 提供商目录（ai/providers/ GET）

- [x] **AI 提供商目录（ai/providers/ GET）**
  范围：模型目录、新增与编辑都需要提供商标识，但页面没有提供商列表，只能手工填写 `provider_id`；模型健康汇总虽然按提供商分组，却看不到提供商的启用状态、健康、数据区域与密钥配置情况。上游提供 `GET /providers` 分页目录，但返回 `base_url`、代理地址与掩码密钥，本仓库不吸收这些字段。新增 `backend/netops/knowledge/provider_ops.py`：`list_providers(conn, params)` 支持 `search`（名称/类型/数据区域/标签）、`provider_type`、`data_region`、`health_status`、`enabled` 与 `page`/`page_size`（1–100，默认 20），按创建时间倒序分页；只投影标识、名称、类型、启用、健康状态与最近巡检/成功时间、错误码、数据区域、数据分级、禁止训练确认、保留天数、标签、超时、重试次数、是否已配置密钥（仅布尔）、创建人与时间。新增 `provider_views.py` 的 `AiProviderListView`（GET `/api/netops/ai/providers/`，`aiops.config.view`），只读、不触达提供商；`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 在挂载时加载提供商目录，模型目录的提供商筛选改为可搜索下拉（仍允许手填标识），新增/编辑对话框的提供商标识改为可搜索下拉。
  验收：接口要求 `aiops.config.view`；响应只含白名单字段，`base_url`、代理地址、密钥（含掩码值）、审批引用与端点白名单不出现；`enabled` 过滤、数据区域/健康/类型等值过滤与搜索均下推到 SQL，`page_size` 上限 100、默认 20；标签 JSON 解析失败时降级为空列表而不报错；空结果返回 `items=[]`、`total=0`；只读且不触达提供商；路由可反解；测试用假连接模拟查询，不访问真实数据库；`netops.knowledge.test_ai_provider_catalog`、`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`3b31ced` 已完成；`netops.knowledge.test_ai_provider_catalog` 10 个、`netops.knowledge.test_ai_model_catalog` 89 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；只读查询引擎 `ai_provider`，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 模型新增（ai/models/ POST）

- [x] **AI 模型新增（ai/models/ POST）**
  范围：模型目录已支持浏览、编辑、启停与删除，但没有新增入口；接入新提供商后只能在库里手工插入 `ai_model`，还要自行保证提供商启用、编码唯一与默认位互斥。上游提供 `POST /models`。后端在 `backend/netops/knowledge/model_catalog_ops.py` 增加 `create_model(conn, user, data)`：`provider_id`、`name`、`model_code` 必填（空值 400）；提供商不存在返回 404、已停用返回 409；同一提供商下 `model_code` 重复返回 409；`model_type` 仅 chat/reasoning/embedding/rerank；能力开关、上下文与输出上限、默认温度/最大 Tokens、优先级、启停、默认位与成本缺省沿用上游默认值并做同样范围校验；`display_name` 未提供时回退为名称；`is_default=true` 时先清除其他模型默认位；生成 `model_<uuid>` 标识并写入 `created_at`/`updated_at`，回读目录结构返回并带 `created` 标记。`model_views.py` 的 `AiModelListView` 增加 POST（写权限 `aiops.config.manage`，读仍为 `aiops.config.view`），提交事务并镜像事件墙（`aiops.model.create`，只带提供商标识与模型编码）。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 模型目录工具栏在 `canManage` 时提供「新增模型」，复用编辑对话框表单（新增时填写提供商标识），保存后刷新目录。
  验收：POST 要求 `aiops.config.manage`；`provider_id`/`name`/`model_code` 缺失或为空返回 400 且不写库；提供商不存在 404、停用 409；同提供商编码重复 409；`is_default=true` 后其他模型默认位被清除；缺省值与上游一致且布尔/数值校验同编辑接口；成功返回 201、目录结构、`created=true` 与生成标识；事件墙只记录提供商标识与编码，不含地址、密钥或租户标识；路由可反解；测试用假连接模拟查询与写入，不访问真实数据库；`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`6142b55` 已完成；`netops.knowledge.test_ai_model_catalog` 89 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；写入引擎 `ai_model` 并校验提供商与编码唯一，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 模型物理删除（ai/models/{model_id} DELETE）

- [x] **AI 模型物理删除（ai/models/{model_id} DELETE）**
  范围：模型目录已支持删除预检，能看场景路由与历史消息引用数并给出 `can_delete`，但没有真正删除的入口；同时存在预检与删除之间依赖变化的竞态，页面需要服务端再次校验。上游提供 `DELETE /models/{model_id}`，路由或历史消息存在时返回结构化 409。后端在 `backend/netops/knowledge/model_catalog_ops.py` 增加 `delete_model(conn, model_id)`：`model_id` 校验 1–128 字符；模型不存在返回 404；先统计 `ai_model_route` 的主/回退引用，存在则拒绝（409，提示先修改路由或改为停用）；再统计 `ai_messages` 的请求/实际模型引用，存在则拒绝（409，提示保留溯源、改为停用）；均无引用时执行 `DELETE FROM ai_model`，返回 `model_id`、`model_code` 与 `deleted`，关联的 ACL、个人偏好与健康巡检记录由引擎外键级联清理。`model_views.py` 的 `AiModelUpdateView` 增加 DELETE（`aiops.config.manage`），提交事务并镜像事件墙（`aiops.model.delete`，只带模型标识与编码）。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 删除预检对话框在 `can_delete` 时提供「删除模型」，二次确认后调用，成功后刷新目录与个人默认模型展示。
  验收：DELETE 要求 `aiops.config.manage`；模型不存在返回 404；存在路由或历史消息引用返回 409 且不执行删除，错误文案分别提示修改路由/保留溯源；无引用时删除成功并返回 `deleted=true`；路由与消息检查顺序与预检一致；写入后提交并镜像事件墙，事件不含地址、密钥或租户标识；前端仅在 `can_delete` 时允许点击删除并要求二次确认；路由可反解；测试用假连接模拟查询与删除，不访问真实数据库；`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`b3b1363` 已完成；`netops.knowledge.test_ai_model_catalog` 79 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；无引用时删除引擎 `ai_model`，关联 ACL/偏好/巡检记录级联清理，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 模型参数与启停维护（ai/models/{model_id} PUT）

- [x] **AI 模型参数与启停维护（ai/models/{model_id} PUT）**
  范围：模型目录目前只能浏览、设默认与维护 ACL，模型需要临时停用、恢复启用，或调整优先级、成本、上下文与能力时仍要直接改库；删除预检虽然能判断能否删除，但删除前先把模型停用也没有入口。上游提供 `PUT /models/{model_id}`。后端在 `backend/netops/knowledge/model_catalog_ops.py` 增加 `update_model(conn, user, model_id, data)`：`model_id` 校验 1–128 字符；模型不存在返回 404；只接受白名单字段 `name`、`display_name`、`model_code`、`model_type`、`context_length`、`max_output_tokens`、`default_max_tokens`、`default_temperature`、`priority`、`enabled`、`is_default`、`thinking_supported`、`tool_call_supported`、`json_supported`、`stream_supported`、`cost_input_per_1k`、`cost_output_per_1k`，空请求返回 400；`model_type` 仅 chat/reasoning/embedding/rerank；整数字段非负、`priority ≥ 1`、`default_temperature` 在 0–2 之间，布尔字段严格解析；修改 `model_code` 时校验同提供商下不重复（重复 409）；`is_default=true` 时先清空其他模型的默认位；更新 `updated_at` 后回读并按目录结构投影，返回 `updated_fields`。新增 `model_views.py` 的 `AiModelUpdateView`（PUT `/api/netops/ai/models/{model_id}/`，`aiops.config.manage`），提交事务并镜像事件墙（`aiops.model.update`，只记录字段名，不记录值）；`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 模型目录在 `canManage` 时提供「编辑」对话框，可修改名称、编码、类型、上下文与输出上限、温度、优先级、启停、默认位、能力开关与成本，保存后刷新目录。
  验收：PUT 要求 `aiops.config.manage`；模型不存在返回 404；空请求或字段类型非法返回 400 且不写库；`model_code` 在同一提供商内重复返回 409；`is_default=true` 后其他模型默认位被清除；只写入白名单字段并更新 `updated_at`；响应与目录条目同结构并带 `updated_fields`，不含提供商地址、密钥或租户标识；事件墙只记录字段名；路由可反解；测试用假连接模拟查询与更新，不访问真实数据库；`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`9c3dfb5` 已完成；`netops.knowledge.test_ai_model_catalog` 71 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；白名单更新引擎 `ai_model` 参数并校验编码唯一，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 模型目录筛选导出（ai/models/export）

- [x] **AI 模型目录筛选导出（ai/models/export）**
  范围：模型目录已支持筛选、分页、ACL 可见性与删除预检，但资产盘点、交接或审计时需要把当前视图带走，只能手工抄录；模型数量与成本信息还会变化，导出快照有独立价值。后端在 `backend/netops/knowledge/model_catalog_ops.py` 增加 `export_models(conn, user, params)`：透传 `provider_id`、`model_type`、`enabled`、`search`（复用 `list_models` 的校验、排序与 ACL 可见性），固定导出前 200 条，字段为模型标识、名称/编码、提供商标识、类型、能力（thinking/tools/json/stream）、上下文与输出上限、优先级、启停/默认、输入/输出成本、健康状态、最近延迟/成功时间/错误码与更新时间；空结果只返回表头。新增 `model_views.py` 的 `AiModelExportView`（GET `/api/netops/ai/models/export/`，`aiops.config.view`），返回带 UTF-8 BOM 的 `text/csv`、下载文件名、200 行上限与导出行数响应头，并镜像事件墙（`aiops.model.export`，只带行数、提供商与类型筛选）。前端 `frontend/src/api/modules/netops.js` 增加 blob 封装；`AiModelHealthPanel.vue` 模型目录工具栏增加「导出」，带上当前搜索、提供商、类型与启停筛选，下载 `ai-models-YYYYMMDD.csv`。
  验收：导出要求 `aiops.config.view`；筛选与列表接口同校验，非法值返回 400 且不查询；导出遵循当前账号租户的 ACL 可见性与排序，最多 200 条；CSV 表头、BOM、文件名与行数响应头稳定，空结果为表头且行数为 0；响应不含提供商地址、密钥或租户标识；事件墙只记录行数与筛选；路由可反解；测试用假连接模拟查询，不访问真实数据库；`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`a3fb735` 已完成；`netops.knowledge.test_ai_model_catalog` 58 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用目录查询与 ACL 可见性导出 CSV，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 个人默认模型清除（ai/models/preferences/default DELETE）

- [x] **AI 个人默认模型清除（ai/models/preferences/default DELETE）**
  范围：个人默认模型已支持设置与查看，但没有清除入口；设置后想回到系统场景路由只能改选另一个可用模型，若只想恢复默认行为则无从下手（上一轮维护记录已列为遗留）。后端在 `backend/netops/knowledge/model_catalog_ops.py` 增加 `clear_model_preference(conn, user)`：按当前账号租户与不透明用户键查找偏好，存在则删除并返回被清除的 `model_id` 与 `cleared=true`，不存在返回空 `model_id` 与 `cleared=false`；租户与用户键始终取当前账号。`model_views.py` 的 `AiModelPreferenceView` 增加 DELETE（`aiops.chat.analyze`），提交事务并镜像事件墙（`aiops.model.preference.clear`，只带被清除的模型标识）。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 在已设置个人默认模型时于模型目录工具栏显示「清除默认」，二次确认后调用并刷新偏好展示。
  验收：DELETE 要求 `aiops.chat.analyze`；按当前账号租户与不透明用户键收敛，无偏好时幂等返回 `cleared=false`；清除后网关回到系统场景路由；响应不含租户标识或密钥，事件墙只带模型标识；缺少用户标识返回 400；路由可反解；测试用假连接模拟查询与删除，不访问真实数据库；`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`e78d45e` 已完成；`netops.knowledge.test_ai_model_catalog` 53 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；删除引擎 `ai_user_model_preference` 条目，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 模型访问控制条目移除（ai/models/{id}/access DELETE）

- [x] **AI 模型访问控制条目移除（ai/models/{id}/access DELETE）**
  范围：上一轮已能在页面新增或更新模型 ACL，但只能把条目改成「拒绝」来撤销，无法删除；而只要租户下存在任意 ACL 记录，可见性就不再是默认的全员可见，因此误加的条目会长期影响模型可见范围。本轮补齐删除：后端在 `backend/netops/knowledge/model_catalog_ops.py` 抽出 `_acl_subject(data)` 统一校验主体类型与标识，新增 `delete_model_acl(conn, user, model_id, params)`：校验模型存在（不存在 404），按当前账号租户与主体类型/标识定位条目（不存在 404），执行 `DELETE` 后统计该模型在该租户的剩余条目数，返回 `removed` 与 `open_to_all`（剩余 0 即回到默认全员可见）。`model_views.py` 的 `AiModelAccessView` 增加 DELETE（`aiops.config.manage`），以查询参数定位主体，提交事务并镜像事件墙（`aiops.model.access.delete`，只带主体类型与标识）；`urls.py` 路由不变。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 的访问控制对话框在每条 ACL 行提供「移除」，二次确认后调用并刷新条目与目录，提示移除后回到默认可见性判断。
  验收：DELETE 要求 `aiops.config.manage`；`subject_type` 非法或 `subject_id` 为空返回 400 且不查库；模型不存在或条目不存在返回 404；删除按当前账号租户收敛，不跨租户；返回 `open_to_all` 与剩余条目数一致；写入后提交并镜像事件墙，事件只带主体类型与标识；路由可反解；测试用假连接模拟查询、删除与计数，不访问真实数据库；`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`baeb55a` 已完成；`netops.knowledge.test_ai_model_catalog` 49 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；删除引擎 `ai_model_acl` 条目并按当前租户收敛，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 个人默认模型设置（ai/models/preferences/default）

- [x] **AI 个人默认模型设置（ai/models/preferences/default）**
  范围：引擎网关在对话与自然语言查询时会读取 `ai_user_model_preference` 决定当前账号的默认模型，但本仓库没有任何入口写入或查看该偏好，管理员只能在库里手工插值，而且无法确认某模型是否已授权给该账号。上游提供 `POST /models/preferences/default`。后端在 `backend/netops/knowledge/model_catalog_ops.py` 增加 `get_model_preference(conn, user)` 与 `set_model_preference(conn, user, data)`：读取时按当前账号租户与 `opaque_user_id(..., task_id='model-preference')` 查询偏好并联表返回模型名称/编码/启用状态；写入时校验 `model_id`（≤128，空值 400），模型与提供商均需启用（否则 404），复用模型目录的 ACL 可见性（无条目视为可见，有条目需显式允许且角色/用户/租户匹配，否则 403），再按租户与不透明用户键新增或更新偏好，返回 `created` 与更新时间。租户始终取当前账号，响应不含租户标识。新增 `model_views.py` 的 `AiModelPreferenceView`（GET/POST `/api/netops/ai/models/preferences/default/`，读 `aiops.chat.view`、写 `aiops.chat.analyze`），POST 提交事务并镜像事件墙（`aiops.model.preference.update`，只带模型标识）；`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 对具备 `aiops.chat.analyze` 的账号在目录行显示「设为默认」，并在目录脚注展示当前个人默认模型、行上标记「我的默认」。
  验收：读取要求 `aiops.chat.view`、写入要求 `aiops.chat.analyze`；`model_id` 为空或超长返回 400 且不查库；模型不存在或未启用返回 404；ACL 不允许返回 403；重复设置更新原偏好而非新增；租户与不透明用户键始终取当前账号，响应与事件墙不含租户标识或密钥；路由可反解；测试 mock 引擎不透明用户键以外的数据库访问（假连接），不访问真实数据库；`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`9e72fe3` 已完成；`netops.knowledge.test_ai_model_catalog` 43 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；读写引擎 `ai_user_model_preference` 并复用模型 ACL 可见性，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 模型访问控制条目维护（ai/models/{id}/access）

- [x] **AI 模型访问控制条目维护（ai/models/{id}/access）**
  范围：模型目录已按 `ai_model_acl` 复刻上游可见性，但没有任何入口查看或维护 ACL：租户一旦存在 ACL 记录，管理员只能直接改库才能放行角色/用户。上游提供 `POST /models/{model_id}/access`。后端在 `backend/netops/knowledge/model_catalog_ops.py` 增加 `list_model_acl(conn, user, model_id)` 与 `set_model_acl(conn, user, model_id, data)`：列表校验模型存在（不存在 404），按当前账号租户读取主体类型、主体标识、允许位、操作人与时间，返回 `open_to_all`（无条目即对所有账号可见）；写入校验 `subject_type` 仅 role/user/tenant、`subject_id` 1–128 字符、`allow_access` 默认 true，租户始终取当前账号并忽略前端传入，按 `(model_id, tenant_id, subject_type, subject_id)` 新增或更新，返回 `created` 标记。新增 `model_views.py` 的 `AiModelAccessView`（GET/POST `/api/netops/ai/models/{model_id}/access/`，`aiops.config.manage`），POST 提交事务并镜像事件墙（`aiops.model.access.update`，只带主体类型、标识与允许位）；`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 模型目录在 `canManage` 时显示「访问控制」对话框：展示现有条目与「无 ACL 即全员可见」提示，并可按角色/用户/租户新增或更新允许/拒绝，保存后刷新目录。
  验收：读写都要求 `aiops.config.manage`；列表与写入均按当前账号租户收敛，忽略前端 `tenant_id`；`subject_type` 非法、`subject_id` 为空或超长、`allow_access` 非布尔返回 400 且不查库；模型不存在返回 404；重复主体更新原记录而非新增；响应不含租户标识，事件墙只记录主体类型、标识与允许位；路由可反解；测试用假连接模拟查询与写入，不访问真实数据库；`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`4c36714` 已完成；`netops.knowledge.test_ai_model_catalog` 32 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；读写引擎 `ai_model_acl` 并校验 `ai_model`，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 语义嵌入状态与覆盖（ai/models/semantic-embedding/status）

- [x] **AI 语义嵌入状态与覆盖（ai/models/semantic-embedding/status）**
  范围：知识检索依赖语义嵌入，但页面看不到当前生效的 embedding 提供商、模型与维度，也不知道活跃分块中有多少已完成语义向量化；语义列缺失或模型配置错误时只能从检索效果倒推。上游提供 `GET /models/semantic-embedding/status`。后端新增 `backend/netops/knowledge/semantic_embedding_ops.py`：`embedding_status(conn)` 调用引擎 `semantic_embedding_status()`，按固定白名单投影提供商、状态、模型、维度、版本、契约校验、冷却与可用性，丢弃 `last_error`、地址与密钥等字段；查询 `ai_model` 联 `ai_provider` 的 embedding 模型（名称、编码、提供商名称、双方启停联合后的 `enabled`，最多 50 条）；探测 `ai_document_chunk.embedding_v2` 列是否存在，按活跃文档统计分块总数、语义 v2 分块数、旧版 `embedding` 本地向量数与覆盖率（总数 0 时记 0，避免除零）。只读、不写库、不触达模型或提供商，不返回分块正文、提供商地址或密钥。新增 `model_views.py` 的 `AiSemanticEmbeddingStatusView`（GET `/api/netops/ai/models/semantic-embedding/status/`，`aiops.config.view`）；`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 在模型健康下方增加只读「语义嵌入」区块，展示引擎状态/提供商/模型/维度/覆盖率、embedding 模型表，以及语义列缺失时的回退提示。
  验收：接口要求 `aiops.config.view`；响应只含白名单字段，`last_error`、提供商地址与密钥不出现；引擎状态缺失时降级为 `unknown`；embedding 模型启停取模型与提供商双方的与值；语义列不存在时语义分块数为 0 且 `semantic_column_present=false`，分块总数为 0 时覆盖率为 0；只读且不触达外部服务；路由可反解；测试 mock 引擎状态函数并用假连接模拟查询，不访问真实数据库；`netops.knowledge.test_ai_semantic_embedding`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`4278f96` 已完成；`netops.knowledge.test_ai_semantic_embedding` 9 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；只读查询引擎状态、`ai_model` / `ai_provider` 与 `ai_document_chunk`，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 模型删除预检（ai/models/{id}/delete-preview）

- [x] **AI 模型删除预检（ai/models/{id}/delete-preview）**
  范围：模型目录上一轮已支持只读浏览，但删除模型前无法判断它是否仍被场景路由或历史对话引用；直接删除会破坏路由解析或丢失溯源。上游提供 `GET /models/{model_id}/delete-preview`。后端在 `backend/netops/knowledge/model_catalog_ops.py` 增加 `delete_preview(conn, model_id)`：校验 `model_id`（≤128 字符，空值返回 400），查询 `ai_model` 的基础信息，不存在返回 404；统计 `ai_model_route` 中主模型或回退模型引用该模型的记录（按场景排序），以及 `ai_messages` 中 `requested_model_id`/`actual_model_id` 的历史消息数；返回模型标识/名称/编码、`route_count`、路由明细、`message_count` 与 `can_delete`（两者都为 0）。只读、不写库、不删除模型，不返回提供商地址、密钥或租户标识。新增 `model_views.py` 的 `AiModelDeletePreviewView`（GET `/api/netops/ai/models/{model_id}/delete-preview/`，`aiops.config.manage`）；`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 模型目录在 `canManage` 时显示「删除预检」按钮，对话框展示引用计数、路由明细与结论，并提示存在依赖时应改为停用。
  验收：接口要求 `aiops.config.manage`；空 `model_id` 返回 400 且不查库，不存在返回 404；`can_delete` 仅在路由与历史消息引用都为 0 时为真；响应只含模型基础信息、路由场景与模型标识、引用计数与结论，不含提供商地址、密钥或租户标识；只读且不执行删除；路由可反解；测试用假连接模拟查询，不访问真实数据库；`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`b5a329c` 已完成；`netops.knowledge.test_ai_model_catalog` 19 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；只读查询引擎 `ai_model` / `ai_model_route` / `ai_messages`，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 模型目录只读浏览（ai/models）

- [x] **AI 模型目录只读浏览（ai/models）**
  范围：上游提供 `GET /ai/models` 模型目录，本仓库已有模型健康、场景路由与治理页签，但没有一处能查看已配置模型的类型、能力、上下文与成本；排查路由与选型时只能查库。后端新增 `backend/netops/knowledge/model_catalog_ops.py`：`normalize_filters` 校验 `page`/`page_size`（1–200，默认 50）、`provider_id`、`model_type`、`enabled` 与 `search`（≤128 字符）；`list_models(conn, user, params)` 直接查询引擎 `ai_model`，SQL 组合过滤并按 `priority DESC, created_at DESC, id` 排序，再按当前账号租户读取 `ai_model_acl` 复刻上游可见性——该租户没有任何 ACL 记录时全部可见，存在记录时只有 `allow_access` 为真且主体类型为角色/用户/租户并匹配当前账号的模型可见；投影只保留模型标识、名称/编码、类型、能力开关、上下文与输出上限、优先级、启停/默认、成本与健康摘要，不返回提供商地址、密钥、租户标识或 ACL 明细。新增 `model_views.py` 的 `AiModelListView`（GET `/api/netops/ai/models/`，`aiops.config.view`），只读、不写库、不触达模型或提供商；`urls.py` 注册路由。前端 `frontend/src/api/modules/netops.js` 增加封装；`AiModelHealthPanel.vue` 在模型健康下方新增「模型目录」只读区域，支持搜索、提供商、类型与启停筛选、分页与能力/成本展示。
  验收：接口要求 `aiops.config.view`；`page`/`page_size` 越界、`enabled` 非布尔与字段超长返回 400 且不查库；无 ACL 记录时全部模型可见，有记录时只放行显式允许且主体匹配的模型；响应不含提供商地址、密钥、租户标识或 ACL 明细；分页与过滤在 SQL 侧完成，非法筛选不发起查询；路由可反解；测试用假连接模拟查询，不访问真实数据库；`netops.knowledge.test_ai_model_catalog`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`d1496c9` 已完成；`netops.knowledge.test_ai_model_catalog` 11 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；直接读取引擎 `ai_model` / `ai_model_acl`，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 数据库可观测性快照（ai/metrics/database）

- [x] **AI 数据库可观测性快照（ai/metrics/database）**
  范围：上游 `/ai/metrics` 的响应包含 `database` 区块，用于在 AI 运行指标页展示 PostgreSQL 目录统计；本仓库此前只返回进程内计数与队列水位，数据库容量、缓存命中与慢查询信号不可见（维护记录已将其列为遗留）。后端在 `backend/netops/knowledge/metrics_ops.py` 增加数据库区块投影，并在 `snapshot()` 中调用引擎 `ai.services.database_observability.snapshot()`：整体 `backend`/`status`/`read_only`/`production_authority`，`relation_stats`（受控知识表的活跃行、死行、总大小、索引大小、死行比与真空信号），`cache`（命中/读取块数与命中率），`slow_queries`（扩展状态、阈值、样本数、慢查询数、活动最大耗时与最多 20 条语句哈希指标），`capacity`（库大小、预算、使用率与预算来源）。所有子块只保留固定白名单字段，失败探针只保留 `status=UNAVAILABLE`、错误类名与探针名；不返回 SQL 文本、参数、凭据、租户标识、文档正文或连接串。`redaction` 明确声明五类内容均不外发。前端 `AiRuntimeMetricsPanel.vue` 增加「数据库可观测性」区域，展示整体状态、缓存命中率、慢查询计数、库容量与关系表统计，并说明只读与不含 SQL 文本。
  验收：接口仍要求 `aiops.chat.view`；响应包含 `database` 区块且子块字段固定，未知字段一律丢弃；SQL 文本、参数、连接串、租户标识与文档正文不出现；失败探针显示 `UNAVAILABLE` 与错误类名；引擎异常经统一边界映射；测试 mock 引擎三处快照，不访问真实数据库；`netops.knowledge.test_ai_runtime_metrics`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`035ff7d` 已完成；`netops.knowledge.test_ai_runtime_metrics` 10 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用引擎只读数据库快照，无迁移；中文源码与文档 UTF-8 无乱码。

## PAM 行为风险台账浏览与复核（pam/behavior-flags）

- [x] **PAM 行为风险台账浏览与复核（pam/behavior-flags）**
  范围：行为风险识别达到 30 分时引擎会写入 `pam_behavior_flags`，页面提示「会在行为风险台账中立案」，但此前没有台账入口，已立案记录只能直接查库，也无法标记复核。后端在 `backend/netops/pam/behavior_risk_ops.py` 增加分页查询与复核：`list_flags(conn, user, params)` 按当前账号租户查询 `pam_behavior_flags`，支持 `state`（open/informational/reviewed/closed）、`risk_level`（L1–L4）、`search`（用户/会话/标记）与 `page`/`page_size`（1–100，默认 20），投影等级、分值、命中信号、状态、创建时间与复核人/时间，不返回租户标识与 `signals_json` 原文；`review_flag(conn, user, flag_id)` 只把仍待处理的 `open`/`informational` 置为 `reviewed` 并写入复核人与时间，已复核记录按现状返回，不存在返回 `None`。`behavior_risk_views.py` 新增 `PamBehaviorFlagListView`（GET `/api/netops/pam/behavior-flags/`，`netops.pam.view`）与 `PamBehaviorFlagReviewView`（POST `/api/netops/pam/behavior-flags/{id}/review/`，`netops.pam.operate`），复核成功镜像事件墙（`pam.behavior_flag.review`，只带等级、分值与状态）。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsPam.vue` 新增「行为风险台账」页签，支持状态/等级/关键词筛选、分页与按权限复核。
  验收：列表要求 `netops.pam.view`、复核要求 `netops.pam.operate`；查询按当前账号租户收敛，非法状态/等级/分页返回 400 且不查库；响应不含租户标识与 `signals_json` 原文；复核只作用于待处理记录，重复复核不改变复核人，跨租户与不存在统一返回 404；复核写事件墙；路由可反解；测试用假连接模拟查询与更新，不访问真实数据库；`netops.pam.test_behavior_flags`、`netops.pam.test_pam_behavior_risk`、`netops.pam.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`35ee740` 已完成；`netops.pam.test_behavior_flags` 15 个、`netops.pam.test_pam_behavior_risk` 15 个、`netops.pam.tests` 89 个用例通过，`manage.py check` 与 `npm run build` 通过；直接读取引擎 `pam_behavior_flags`，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 安全事件工单导出（ai/security/incidents/export）

- [x] **AI 安全事件工单导出（ai/security/incidents/export）**
  范围：安全事件已经可以按筛选导出，但工单只能在页面分页浏览与逐条关闭，审计归档、交接复盘时需要手工抄录。后端在 `backend/netops/knowledge/security_ops.py` 增加 `export_incidents(user, params=None)`：复用 `normalize_incident_filters` 的 `status`、`severity`、`search` 校验，按当前账号租户调用引擎 `list_security_incidents(limit=500, offset=0)`，用与事件导出一致的 CSV 构造器输出 `id`、类型、严重度、类别、状态、任务/请求标识、创建与关闭时间；不返回租户标识、证据值、`resolved_by` 或任何正文。空结果只返回表头。新增 `AiSecurityIncidentExportView`（GET `/api/netops/ai/security/incidents/export/`，`aiops.audit.view`）：透传查询参数，返回带 UTF-8 BOM 的 `text/csv`、下载文件名、500 行上限与导出行数响应头，并镜像事件墙（`aiops.security.incidents.export`，只带行数）。前端 `frontend/src/api/modules/netops.js` 增加 blob 封装；`AIOpsConfig.vue` 工单区块增加「导出工单」按钮，导出时带上当前状态、严重度与关键词。
  验收：接口要求 `aiops.audit.view`；`status`/`severity`/`search` 与列表接口同校验，非法值返回 400 且不调用引擎；租户始终取当前账号，不接受前端传入；CSV 表头、BOM、文件名与 500 行上限稳定，空结果为表头且行数为 0；响应不含租户标识、证据值、`resolved_by` 或正文；事件墙只记录行数；路由可反解；测试 mock 引擎列表函数与事件墙，不访问真实数据库；`netops.knowledge.test_ai_security_incident_export`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`83b3570` 已完成；`netops.knowledge.test_ai_security_incident_export` 10 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用工单列表筛选与脱敏 CSV 构造器，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 适配器边界审计（ai/security/adapter-audit）

- [x] **AI 适配器边界审计（ai/security/adapter-audit）**
  范围：对齐上游 `GET /security/adapter-audit`。安全网关只能约束经过网关的请求，如果有人新增适配器直接调用提供商端点，策略、分级与脱敏都会被绕过，而页面目前没有自检入口。上游函数按 `backend/ai` 目录做静态扫描，本仓库的引擎位于 `backend/netops/engine/ai`，默认根目录会扫到空目录并误报 `PASS`，因此后端在 `backend/netops/knowledge/security_ops.py` 增加 `adapter_audit(root=None)`：以引擎 `engine/ai` 为根（`root` 仅用于测试注入），遍历 `*.py`，跳过 `tests` 目录与边界清单（`gateway/llm_gateway.py`、`providers/embedding.py`、`providers/openai_compatible.py`、`security/security_service.py`，以及直接探测模型端点的 `services/model_health.py`），命中 `httpx.AsyncClient`/`requests.request`/`requests.get(`/`requests.post(` 的文件计入直接外呼。响应只含审计版本、检查范围、命中数量、最多 100 条相对路径、边界清单、`PASS`/`REVIEW` 与生成时间，不返回源码、文件内容或绝对路径；目录缺失按 404 处理。新增 `AiSecurityAdapterAuditView`（GET `/api/netops/ai/security/adapter-audit/`，`aiops.audit.view`），不写库、不镜像事件。前端 `frontend/src/api/modules/netops.js` 增加封装；`AIOpsConfig.vue` 安全网关页签增加「适配器边界审计」区块与运行按钮，展示结论、命中数量、边界文件数与命中路径。
  验收：接口要求 `aiops.audit.view`；只返回相对路径与计数，不返回源码或文件内容；边界清单与 `tests` 目录内的调用不计入；命中数量完整、路径最多 100 条；全为边界文件时返回 `PASS`，存在越界直连时返回 `REVIEW`；目录缺失返回 404；路由可反解；测试用临时目录注入扫描根，不扫描真实代码树、不访问网络；`netops.knowledge.test_ai_security_adapter_audit`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`3dcef98` 已完成；`netops.knowledge.test_ai_security_adapter_audit` 10 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；真实引擎目录扫描结果为 `PASS`/0 个越界文件；无迁移；中文源码与文档 UTF-8 无乱码。

## AI 安全事件导出支持筛选（ai/security/events/export-filter）

- [x] **AI 安全事件导出支持筛选（ai/security/events/export-filter）**
  范围：上一轮的安全事件导出固定导出当前租户最近 500 条全部事件，而页面已经支持按决策、分级与关键词筛选；审计人员按筛选结果归档时仍需导出全量再手工过滤，导出的 CSV 与页面看到的列表对不上。后端在 `backend/netops/knowledge/security_ops.py` 把 `export_events(user)` 改为 `export_events(user, params=None)`：复用已有的 `normalize_event_filters`，接受 `decision`、`classification` 与 `search`（同列表接口的枚举校验与长度限制），透传给引擎 `list_security_events(tenant_id=..., limit=500, offset=0)`；CSV 字段与顺序保持不变，`finding_categories` 仍按 JSON 输出，空结果只返回表头。`AiSecurityEventExportView` 把 `request.query_params` 传入，响应头、BOM、文件名、事件墙行数统计保持原样。前端 `frontend/src/api/modules/netops.js` 的 `exportAISecurityEvents` 接收查询参数；`AIOpsConfig.vue` 导出时带上当前 `securityEventFilters` 的决策、分级与关键词（不含分页），实现「所见即所得」导出。
  验收：接口仍要求 `aiops.audit.view`；无筛选时行为与上一轮一致（当前租户最近 500 条）；带 `decision`/`classification`/`search` 时原样透传给引擎并做枚举与长度校验，非法值返回 400 且不调用引擎；租户始终取当前账号，不接受前端传入；CSV 表头、BOM、`attachment` 文件名与 500 行上限不变，空结果仍为表头、行数为 0；响应不含提示词、证据原文或租户标识；路由可反解；测试 mock 引擎列表函数与事件墙，不访问真实数据库；`netops.knowledge.test_ai_security_event_export`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`e790e3b` 已完成；`netops.knowledge.test_ai_security_event_export` 10 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用列表筛选与引擎事件列表查询，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 附件安全预检（ai/security/attachment-check）

- [x] **AI 附件安全预检（ai/security/attachment-check）**
  范围：对齐上游 `POST /security/attachment-check`。文档或终端输出在放入 AI 上下文前没有独立的预检入口，只能等导入或问答时被拒绝；运维人员无法先判断一段文本能否安全外发。后端在 `backend/netops/knowledge/security_ops.py` 增加 `scan_attachment(data)`：`text` 必须为字符串（可空，≤2,000,000 UTF-8 字节），`format` 为 1–32 字符（缺省 `txt`，统一小写）；超限直接返回 `BLOCK`/`ATTACHMENT_TOO_LARGE`，不进入扫描器。按引擎 `ParsedDocument` + `ParsedBlock` 构造单块文档，调用 `scan_document_security`；扫描异常返回 `BLOCK`/`SECRET`/`ATTACHMENT_SCAN_FAILED`，区隔而不透出内部错误。正常结果按上游映射：隔离 → `BLOCK`/`SECRET`，仅命中原因码 → `MINIMIZE`/`INTERNAL`，干净 → `ALLOW`/`INTERNAL`，并返回有界 `reason_codes` 与中文提示；不返回扫描器内部结构、文档哈希或正文。新增 `security_views.py` 的 `AiSecurityAttachmentCheckView`（POST `/api/netops/ai/security/attachment-check/`，`aiops.chat.analyze`），不写库、不镜像事件墙、不触达模型或外部服务。前端 `frontend/src/api/modules/netops.js` 增加封装；`AIOpsConfig.vue` 安全网关页签增加「附件预检」对话框（文本、格式），展示判定、分级、原因码与提示。
  验收：接口要求 `aiops.chat.analyze`；文本非字符串或格式超长返回 400；超过 2,000,000 字节返回 `ATTACHMENT_TOO_LARGE` 且不调用扫描器；扫描异常返回 `ATTACHMENT_SCAN_FAILED`；隔离/最小化/放行三条路径映射正确；响应不含正文、文档哈希或内部错误；路由可反解；测试 mock 扫描器，不访问真实数据库、模型或外部服务；`netops.knowledge.test_ai_security_attachment`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`c64e1ed` 已完成；`netops.knowledge.test_ai_security_attachment` 13 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用引擎本地文档安全扫描，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 安全事件工单手动创建（ai/security/incidents/create）

- [x] **AI 安全事件工单手动创建（ai/security/incidents/create）**
  范围：对齐上游 `POST /security/incidents`。安全事件工单目前只能由引擎自动产生并在页面关闭，运维人员发现策略绕过、跨租户访问或附件风险时无法登记工单，也无法把工单与已有的任务/请求关联起来。后端在 `backend/netops/knowledge/security_ops.py` 增加 `create_incident(user, data)`：`incident_type` 仅支持 `policy_violation`/`secret_egress`/`adapter_bypass`/`cross_tenant`/`provider_compromise`/`attachment`/`prompt_injection`/`diagnostic`（缺省 `policy_violation`），`severity` 仅支持 low/medium/high/critical（缺省 high），`category` ≤64、`task_id` ≤128、`request_id` ≤256，`evidence` 必须是 ≤64 键的对象；租户强制取当前账号；调用引擎 `create_security_incident`（证据在引擎侧按白名单裁剪）并把返回值投影为 id、类型、严重度、类别、状态、证据键与创建时间，不返回租户标识或证据值。为同一路径的 POST 增加写权限，`NetopsAPIView` 支持 `required_write_permissions`（安全方法用读权限，写方法用写权限或回退读权限）。`AiSecurityIncidentView` 增加 `post`（写权限 `aiops.audit.manage`），成功后镜像事件墙（`aiops.security.incident.create`，只带类型、严重度与证据键数量）。前端 `frontend/src/api/modules/netops.js` 增加封装；`AIOpsConfig.vue` 安全事件工单区块增加「新建工单」对话框（类型、严重度、类别、任务标识、请求标识），提交后刷新列表。
  验收：创建要求 `aiops.audit.manage`，原 GET 列表仍只要求 `aiops.audit.view`；非法类型/严重度/超长字段/非对象证据返回 400 且不写库；租户取当前账号；响应不含租户标识、证据值、提示词或终端输出；成功返回 201 并镜像事件墙；路由可反解；测试 mock 引擎创建函数与事件墙，不访问真实数据库；`netops.knowledge.test_ai_security_incident_create`、`netops.knowledge.tests`、`netops.core.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`c8476a2` 已完成；`netops.knowledge.test_ai_security_incident_create` 8 个、`netops.knowledge.tests` 61 个、`netops.core.tests` 35 个用例通过，`manage.py check` 与 `npm run build` 通过；复用引擎工单创建，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 安全事件导出（ai/security/events/export）

- [x] **AI 安全事件导出（ai/security/events/export）**
  范围：对齐上游 `GET /security/events/export`。安全事件目前只能在页面分页浏览，做审计归档或离线分析时要手工抄录；上游直接导出当前租户最近 500 条事件的脱敏 CSV。后端在 `backend/netops/knowledge/security_ops.py` 增加 `export_events(user)`：按当前账号租户调用引擎 `export_security_events(tenant_id=...)`，只接受字符串结果，空值或非字符串按 400 处理；CSV 仅含引擎白名单元数据字段（事件、请求、策略版本、分级、区域、决策、处置、提供商/模型标识、命中类别、字节、错误码、时间），不返回提示词、证据原文或租户标识。新增 `security_views.py` 的 `AiSecurityEventExportView`（GET `/api/netops/ai/security/events/export/`，`aiops.audit.view`）：返回带 UTF-8 BOM 的 `text/csv`，设置下载文件名与 500 行上限响应头，并镜像事件墙（`aiops.security.events.export`，只带导出行数）。前端 `frontend/src/api/modules/netops.js` 增加 blob 封装；`AIOpsConfig.vue` 安全网关页签增加「导出安全事件」按钮，下载带日期的 CSV 并提示结果。
  验收：接口要求 `aiops.audit.view`；租户取当前账号，空结果仍返回表头；CSV 带 BOM、`text/csv` 与 `attachment` 文件名；导出上限 500 行，事件墙只记录行数；引擎异常经统一边界映射，不把原始错误透给前端；路由可反解；测试 mock 引擎导出函数与事件墙，不访问真实数据库；`netops.knowledge.test_ai_security_event_export`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`b655a6e` 已完成；`netops.knowledge.test_ai_security_event_export` 9 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用引擎脱敏 CSV 导出，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 安全策略试运行（ai/security/test-payload）

- [x] **AI 安全策略试运行（ai/security/test-payload）**
  范围：对齐上游 `POST /security/test-payload`。平台已能查看策略与出站事件，但在调整 Prompt、数据分级或提供商前，无法预判一段内容会被判定为放行、最小化、令牌化还是阻断，只能等真实调用被拒绝后才知道。后端在 `backend/netops/knowledge/security_ops.py` 增加 `test_payload`：校验并收敛消息（1–1000 条，`role` 1–32、`content` 1–200000 字符）、`tools`（≤100）、`provider_type`（≤64，默认 `deepseek`）、`data_classification`/`data_region`/`workspace_id`/`site_id`（长度上限）与 `document_scope`（对象，≤64 键）；租户强制取当前账号，忽略客户端传入。调用引擎 `ai_security_gateway.protect(...)` 只执行安全管线（分类、最小化、令牌化、DLP、范围与提供商校验），不发起任何外部模型调用；成功时只返回 `decision`、`max_data_level`、`finding_categories`、`payload_bytes`、`policy_version`、`classification`、`security_mode`、`external_call_made=false`，不返回消息正文或令牌化内容；引擎抛 `SecurityBlocked` 时按上游返回 `BLOCK`、最高数据级别、命中类别、`reason_code` 与中文提示。新增 `security_views.py` 的 `AiSecurityTestPayloadView`（POST `/api/netops/ai/security/test-payload/`，`aiops.audit.view`），不写库、不镜像事件墙、不返回任何内容原文。前端 `frontend/src/api/modules/netops.js` 增加封装；`AIOpsConfig.vue` 安全网关页签增加「策略试运行」对话框（检测内容、提供商类型、数据分级、数据区域，展示判定、级别、命中类别、原因码与外部调用标记）。
  验收：接口要求 `aiops.audit.view`；消息为空、超过条数、字段缺失或超长返回 400；租户始终取当前账号；响应不含消息正文、令牌化文本、凭据、密钥、主机或内网地址；成功与阻断两条路径都标记未发起外部调用；阻断响应含稳定的 `reason_code` 与中文提示；路由可反解；测试 mock 引擎 `protect` 与 `SecurityBlocked`，不访问真实数据库、模型或提供商；`netops.knowledge.test_ai_security_test_payload`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`5ce008a` 已完成；`netops.knowledge.test_ai_security_test_payload` 13 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；只执行安全管线不调用外部模型，无迁移；中文源码与文档 UTF-8 无乱码。

## AI 安全策略只读视图（ai/security/policy）

- [x] **AI 安全策略只读视图（ai/security/policy）**
  范围：对齐上游 `GET /security/policy`。平台已有 AI 安全网关的部署状态、出站事件与事件工单，但看不到当前生效策略本身：允许哪些提供商类型、数据分级与数据区域，哪些提供商/租户被熔断，载荷上限与令牌化/敏感最小化开关是什么，临时测试模式是否开启，以及存储策略与部署侧硬上限叠加后的生效值。后端在 `backend/netops/knowledge/security_ops.py` 增加 `policy()`：只读引擎 `ai_security_gateway.policy` 与 `effective_policy()`、`dev_passthrough.status()`、`deployment_status()`，投影策略版本、`external_ai_enabled`/`kill_switch`（存储值与生效值分开）、`max_payload_bytes`、`identifiers_must_be_tokenized`、`allow_sensitive_minimization`、允许的提供商类型/数据分级/数据区域、提供商与租户熔断映射、数据范围规则、临时测试模式（支持/启用/剩余秒/上限/环境/模式）、部署限制；所有列表最多 50 项、映射最多 100 键、文本最多 64 字符，非预期类型降级为空值。新增 `security_views.py` 的 `AiSecurityPolicyView`（GET `/api/netops/ai/security/policy/`，`aiops.audit.view`），只读、不写库、不修改网关状态、不触达模型。前端 `frontend/src/api/modules/netops.js` 增加封装；`AIOpsConfig.vue` 安全网关页签在状态摘要下展示策略版本、载荷上限、存储/生效开关、允许的提供商/分级/区域、熔断、数据范围规则、临时测试模式与部署限制。
  验收：接口要求 `aiops.audit.view`；响应区分存储值与部署叠加后的生效值；所有集合与文本有界，非预期类型不抛错；不出现凭据、密钥、主机或内网地址；策略读取失败映射为 400；路由可反解；测试 mock 引擎网关、临时测试模式与部署状态，不访问真实数据库、模型或提供商；`netops.knowledge.test_ai_security_policy`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`e319a57` 已完成；`netops.knowledge.test_ai_security_policy` 9 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；只读引擎策略，无迁移；中文源码与文档 UTF-8 无乱码。

## Prompt 复制与版本对比（ai/prompts/copy-compare）

- [x] **Prompt 复制与版本对比（ai/prompts/copy-compare）**
  范围：对齐上游 `POST /prompts/{id}/copy` 与 `GET /prompts/{id}/versions/compare`。Prompt 中心已支持新建、编辑、发布与审计，但复制一条相近 Prompt 只能手工重填全部内容，且版本历史只能逐条查看，无法看出两个版本到底改了哪些字段与哪些行。后端在 `backend/netops/knowledge/prompt_ops.py` 增加 `copy_prompt`（源 Prompt 不存在返回 404；新 code 必填并符合大写标识规则，重复返回 409；名称缺省为“源名称 (Copy)”；复制当前内容作为新 Prompt 的 v1，`change_type=copy`，启用状态按上游置为启用）与 `compare_versions`（左右版本必须是 ≥1 的整数且都存在，否则 400/404；对系统提示词、用户模板、输出 Schema 生成有界 unified diff（每个字段最多 600 行），并列出温度与 Max Tokens 等变更字段）；新增 `prompt_views.py` 的 `copy`（POST `{id}/copy/`，`netops.knowledge.manage`，镜像事件墙 `netops.prompt.copy`）与 `compare`（GET `{id}/versions/compare/`，`netops.knowledge.view`）。前端 `frontend/src/api/modules/netops.js` 增加两个封装；`NetopsPrompts.vue` 列表行增加「复制」并弹窗填写新 code/名称/变更说明，版本历史支持勾选两个版本「对比」并在对话框展示变更字段与逐行 diff。
  验收：复制要求 `netops.knowledge.manage`、对比要求 `netops.knowledge.view`；源 Prompt 不存在返回 404，重复 code 返回 409，非法 code 返回 400 且不写库；复制后新 Prompt 为 v1 且带 `copy` 版本记录，事件墙不写正文；对比缺参、非整数或版本不存在返回 400/404，相同版本返回空变更；diff 有界且只含版本内容；两个路由可反解；测试用假连接验证 SQL 与投影，不访问真实数据库，`netops.knowledge.test_prompt_compare`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`e0e8480` 已完成；`netops.knowledge.test_prompt_compare` 16 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用基线 schema 的 `ai_prompt`、`ai_prompt_version`，无需迁移；中文源码与文档 UTF-8 无乱码。

## AI 用量总览与预算（ai/usage/summary）

- [x] **AI 用量总览与预算（ai/usage/summary）**
  范围：对齐上游 `GET /usage/summary`。平台已有按天/按场景的窗口用量，但看不到累计请求与 Token、按提供商与模型的成本明细，也不知道当日估算成本距离预算还有多少；成本异常或预算将超时没有页面提示。上游直接聚合 `ai_request_log` 与 `ai_usage_daily`，预算取引擎 `AI_DAILY_BUDGET_USD`。后端新增 `backend/netops/knowledge/usage_overview_ops.py`：从 `ai_request_log` 汇总累计请求数、输入/输出 Token、平均延迟与状态分布；从 `ai_usage_daily` 按提供商/模型聚合请求、成功/失败、Token、估算成本与按请求数加权的平均延迟，联表补提供商与模型展示名，按成本倒序并限制 200 行；当日成本按 UTC 日期聚合，预算与告警阈值（≥80%）从引擎配置读取，预算为 0 时不告警。新增 `usage_overview_views.py` 的 `GET /api/netops/ai/usage/summary/`（`aiops.chat.view`），只读、不写库、不触达模型。前端 `frontend/src/api/modules/netops.js` 增加封装；新增 `AiUsageSummaryPanel.vue` 并挂到 AIOps 配置页「用量预算」页签（累计请求/Token/延迟/今日成本/预算占比统计、状态与场景分布、提供商与模型成本表、预算告警条）。
  验收：接口要求 `aiops.chat.view`；累计值、状态与场景分布、提供商成本与错误率、加权延迟投影正确，提供商/模型缺失时降级为 ID；预算为 0 时占比为 0 且不告警，达到 80% 时置告警；提供商明细最多 200 行；路由可反解；测试用假连接验证 SQL 聚合与投影并 mock 预算读取，不访问真实数据库或模型；`netops.knowledge.test_ai_usage_overview`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`c995568` 已完成；`netops.knowledge.test_ai_usage_overview` 9 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用基线 schema 的 `ai_request_log`、`ai_usage_daily`，无需迁移；中文源码与文档 UTF-8 无乱码。

## AI 运行时指标快照（ai/metrics）

- [x] **AI 运行时指标快照（ai/metrics）**
  范围：对齐上游 `GET /usage/metrics`。平台已有按天落库的 AI 用量与审计，但看不到引擎进程内的实时运行指标：请求开始/成功/失败计数、各场景平均与 P95 延迟、各提供商/模型的错误率、Token 与估算成本、限流与回退次数、检索未命中与低置信度、工具/Agent 调用计数，以及导入/重建索引队列积压与告警；模型变慢或提供商错误率上升时只能翻日志。引擎 `ai.services.metrics.AIMetrics.snapshot()` 已提供低基数内存计数（不含提示词、请求体、凭据），`ai.services.job_observability.snapshot()` 已提供队列水位、来源与告警阈值，仓库未暴露。后端新增 `backend/netops/knowledge/metrics_ops.py`：调用引擎快照并按白名单投影请求计数、场景延迟、提供商指标、限流/回退/意图/检索/工具/Agent 计数与缓存说明，把 `job_observability` 合并进 `jobs.observability`；未知字段一律丢弃，防止引擎后续新增的请求体或凭据字段透出。新增 `metrics_views.py` 的 `GET /api/netops/ai/metrics/`（`aiops.chat.view`），只读、不写库、不触达模型或提供商。前端 `frontend/src/api/modules/netops.js` 增加封装；新增 `AiRuntimeMetricsPanel.vue` 并挂到 AIOps 配置页「运行指标」页签（关键计数卡、场景延迟表、提供商错误率/Token/成本表、检索与工具计数、导入/重建索引队列与告警）。
  验收：接口要求 `aiops.chat.view`；响应只包含白名单字段，不出现提示词、请求体、提供商地址或凭据；空快照返回零计数而不是报错；`jobs.observability` 合并来源、队列、告警与阈值；路由可反解；测试 mock 引擎快照与队列观测函数，不访问真实数据库、模型或提供商；`netops.knowledge.test_ai_runtime_metrics`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`034aaf9` 已完成；`netops.knowledge.test_ai_runtime_metrics` 9 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；只读引擎进程内计数，无需迁移；中文源码与文档 UTF-8 无乱码。

## AI 模型健康巡检（ai/model-health）

- [x] **AI 模型健康巡检（ai/model-health）**
  范围：对齐上游 `/models/health-summary`、`/models/health-check-all` 与 `/models/{model_id}/health-check`。平台已能维护 Provider、模型与场景路由，但看不到每个模型近期的可用率、平均延迟与按天状态，也无法手动或全量触发一次安全探测；模型异常时只能等业务请求失败才发现。引擎 `ai.services.model_health` 已实现按天时间线（`build_health_timeline`）、单模型探测（`check_model_health`，走正常 AI 网关并复用安全策略、限流与审计）与全量巡检（`run_scheduled_model_health_checks`），仓库未暴露。后端新增 `backend/netops/knowledge/model_health_ops.py`：汇总接口 `window_days` 7–90（默认 90），联表投影模型、Provider、类型与启停，按天聚合 `ai_model_health_check` 的成功次数、可用率与平均延迟并补零时间线；停用模型标记 `disabled`、非 chat/reasoning/embedding 标记 `not_supported`；整体状态按异常 > 降级 > 未知 > 健康收敛。单模型与全量探测通过 `_run_async` 桥接引擎，结果白名单投影状态、延迟、错误码与 24 小时 SLA，不返回提示词或模型输出。新增 `model_health_views.py` 的三个视图：汇总用 `aiops.config.view`，探测用 `aiops.config.manage`，`AI_ENABLED` 未开启返回 403 且不调用引擎；探测成功镜像事件墙（`netops.ai.model_health.check`、`netops.ai.model_health.check_all`），不存在的模型返回 404。前端 `frontend/src/api/modules/netops.js` 增加汇总与探测封装；新增 `AiModelHealthPanel.vue` 并挂到 AIOps 配置页「模型健康」页签（窗口切换、整体状态与可用率/延迟统计、提示条、按天时间线、单模型与全量巡检）。
  验收：汇总要求 `aiops.config.view`，探测要求 `aiops.config.manage`；`window_days` 缺失取 90，越界或非整数返回 400；`AI_ENABLED` 未开启时探测返回 403 且不调用引擎；探测不存在的模型返回 404；单模型与全量探测成功写事件墙且事件不含提示词、模型输出或凭据；三个路由可反解；测试用假连接验证 SQL 聚合与时间线、mock 引擎探测函数，不访问真实数据库与模型；`netops.knowledge.test_ai_model_health`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`cc0b2f5` 已完成；`netops.knowledge.test_ai_model_health` 18 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用基线 schema 的 `ai_model`、`ai_model_health_check`，无需迁移；中文源码与文档 UTF-8 无乱码。

## AI 场景模型路由（ai/model-routes）

- [x] **AI 场景模型路由（ai/model-routes）**
  范围：对齐上游 `/models/routes` 的列表、按场景新增/更新与删除。平台已能维护 Provider 与模型，但所有 AI 场景（问答、命令解释、配置 Diff、告警分析、变更方案等）只能落到全局默认模型，无法为高价值场景单独指定主模型与回退模型、优先级和数据分级；也没有页面能看出某场景当前走哪个模型。引擎 `ai.gateway.router` 已按 `ai_model_route`（场景 + 启用 + 优先级）解析路由并在缺失时回退默认模型，仓库未暴露。后端新增 `backend/netops/knowledge/model_route_ops.py`：列表联表投影场景、主/回退模型的编码与名称、启停、优先级、数据分级与时间戳，按场景与优先级倒序；选项接口返回建议场景（chat、command_explain、config_explain、config_diff、alarm_analysis、change_plan、natural_query、agent 等）、可用模型（编码、名称、提供商、类型与启停）与允许的数据分级；写入校验场景为小写标识（≤64）、主模型必填且必须存在并启用、回退模型可选且必须存在并启用且不能与主模型相同、优先级 1–100（默认 10）、数据分级仅 PUBLIC/INTERNAL/CONFIDENTIAL（默认 PUBLIC）、启停布尔；同一场景存在则更新、否则新增；删除不存在的场景返回 404。新增 `model_route_views.py` 的列表/选项/详情视图（读 `aiops.config.view`，写 `aiops.config.manage`），写入与删除镜像事件墙（`netops.ai.model_route.upsert/delete`）。前端 `frontend/src/api/modules/netops.js` 增加四个封装；新增 `AiModelRoutePanel.vue` 并挂到 AIOps 配置页「场景路由」页签（路由表格、场景与主/回退模型选择、优先级、数据分级、启停、删除）。
  验收：列表与选项要求 `aiops.config.view`，写入与删除要求 `aiops.config.manage`；场景为空、超长或非法字符，主模型缺失/停用，回退模型与主模型相同，优先级越界与非法分级返回 400 且不写库；同一场景重复提交只保留一条并更新；删除不存在场景返回 404；写入与删除写事件墙且事件不含模型凭据；四个路由可反解；测试用假连接验证 SQL 投影与参数，不访问真实数据库；`netops.knowledge.test_ai_model_routes`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`d2b049c` 已完成；`netops.knowledge.test_ai_model_routes` 18 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用基线 schema 的 `ai_model_route`，无需迁移；中文源码与文档 UTF-8 无乱码。

## AI 配置生成与变更草稿（ai/governance）

- [x] **AI 配置生成与变更草稿（ai/governance）**
  范围：对齐上游 `/governance/generate-config` 与 `/governance/create-draft`。平台已有配置模板渲染、变更工单与危险命令校验，但没有“用自然语言描述变更意图 → 生成厂商配置与验证/回滚命令 → 绑定服务端签发的计划令牌转变更草稿”的闭环；管理员只能手写命令，无法约束草稿必须来自服务端已做过安全检查的方案。引擎 `ai.services.config_generation` 已实现厂商/平台感知的配置生成、危险命令识别与 JSON 解析，`ai.services.change_governance` 已实现按请求人生成 `change_orders` 草稿，仓库未暴露。后端新增 `backend/netops/knowledge/governance_ops.py`：生成接口校验 `intent` 必填 ≤2000、`vendor` ≤64（默认 Huawei）、`platform` ≤64（默认 huawei_vrp），`AI_ENABLED` 未开启返回 403 且不触达模型；生成结果白名单投影（意图、厂商、平台、命令、验证命令、回滚命令、摘要、安全告警、是否需审批、请求标识），并对命令/验证/回滚计算 SHA-256 摘要后用 `SECRET_KEY` 派生密钥签发 30 分钟有效的计划令牌（含用户与租户、摘要、是否含告警、过期时间）。草稿接口校验 `title` 1–200、`device_id` 1–128、`commands` 1–500 条、验证 ≤200 条、回滚 ≤500 条、`plan_token` 16–4096 与 `risk_acknowledged`；令牌无效、过期、用户/租户不符或命令被篡改返回 403，方案含高危告警但未确认风险返回 409；通过后调用引擎生成草稿并镜像事件墙。新增 `governance_views.py` 的两个视图（生成与草稿均用 `aiops.chat.analyze`；生成默认关闭）。前端 `frontend/src/api/modules/netops.js` 增加两个封装；新增 `AiConfigGovernance.vue` 并挂到 AIOps 配置页「配置生成」页签（意图表单、生成结果与告警、计划令牌、草稿标题/设备与风险确认、生成结果链接）。
  验收：生成与草稿接口要求 `aiops.chat.analyze`；`AI_ENABLED` 未开启时生成返回 403 且不调用引擎；空意图、超长字段、越界命令数与非法计划令牌返回 400/403 且不调用引擎；令牌绑定用户、租户、命令摘要与 30 分钟有效期，篡改命令、换用户或过期均拒绝；含告警的方案未勾选风险确认返回 409；草稿成功返回 `change_id`/`order_number` 并镜像事件墙，事件不含完整命令正文；两个路由可反解；测试 mock 引擎生成与草稿服务，不访问真实模型与数据库；`netops.knowledge.test_ai_governance`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`f7fa3f9` 已完成；`netops.knowledge.test_ai_governance` 21 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用基线 schema 的 `change_orders`，无需迁移；中文源码与文档 UTF-8 无乱码。

## AI 运维记忆库（ai/memories）

- [x] **AI 运维记忆库（ai/memories）**
  范围：对齐上游 `/assistant/memories` 的列表、创建、强化与删除。智能助手已支持多轮问答与诊断案例，但排障结论、变更窗口、HA 关系等长期经验没有可维护的落点，助手无法在后续会话中召回，也无法人工纠偏或清理。引擎 `ai.services.memory_graph` 已实现语义/情景记忆节点（`ai_memory_nodes`）、实体关系边（`ai_memory_edges`）、密钥与凭据材料拦截、租户隔离，以及按权重与最近更新时间排序的列表，仓库未暴露。后端新增 `backend/netops/knowledge/memory_ops.py`：列表支持 `memory_type`（semantic/episodic）与 `limit` 1–200（默认 50），租户取当前账号并默认 `tenant-default`，响应白名单投影（id、类型、实体键、标题、内容、标签、权重、命中次数、创建人、创建/最近激活时间），不返回租户标识；创建校验 `title` 1–140、`content` 1–1000、`memory_type` 枚举、`entity_key` ≤120（默认 global）、`tags` ≤10 项且每项 ≤32、`related_entity` ≤120 与 `relation` ≤40（默认 `related_to`），标签与关联实体去空白去重后调用引擎；强化与删除按 id 与租户收敛，不存在返回 404；引擎拒绝含密钥/凭据的内容时映射 400。新增 `memory_views.py` 的列表/创建与强化/删除视图（读 `aiops.chat.view`，写 `aiops.chat.analyze`），写操作镜像事件墙（`netops.ai.memory.create/reinforce/delete`）；新增迁移 `0031_ai_memory_tables` 显式建表与索引。前端 `frontend/src/api/modules/netops.js` 增加列表、创建、强化与删除封装；新增 `AiMemoryPanel.vue` 并挂到 AIOps 配置页「运维记忆」页签（类型筛选、记忆卡片/表格、创建弹窗、强化与删除）。
  验收：列表要求 `aiops.chat.view`，创建/强化/删除要求 `aiops.chat.analyze`；列表按租户收敛且不返回 `tenant_id`；非法类型、越界 `limit`、空标题/内容、超长字段与超过 10 个标签返回 400 且不调用引擎；引擎密钥拦截映射 400；不存在或跨租户的记忆强化/删除返回 404；创建/强化/删除写事件墙；四个路由可反解；迁移可正反向执行；测试 mock 引擎记忆函数，不访问真实数据库与模型；`netops.knowledge.test_ai_memories`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`8c83232` 已完成；`netops.knowledge.test_ai_memories` 20 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；新增迁移 `0031_ai_memory_tables`，中文源码与文档 UTF-8 无乱码。

## AI Agent 智能诊断编排（ai/agents）

- [x] **AI Agent 智能诊断编排（ai/agents）**
  范围：对齐上游 `/ai/agents`、`/ai/agents/tools`、`/ai/agents/run`、`/ai/agents/runs/{id}/cancel` 与 `/ai/agents/runs/{id}/trace`。平台已有 AI 分析与用量审计，但没有多步只读智能体：无法查看已注册 Agent 与工具目录，无法把排障问题交给 Agent 逐级调用只读工具，也看不到每一步的轨迹。引擎 `ai.agents.runner.agent_runner` 已实现只读工具循环、步数与工具调用上限、整体超时与取消标记，`ai.tools.registry.tool_registry` 提供工具目录，仓库未暴露。后端新增 `backend/netops/knowledge/agent_ops.py`：Agent 列表只投影 `id`、`code`、`name`、`description`、`allowed_tools`（JSON 解析）、`max_steps`、`timeout`、`enabled` 与时间戳，不返回 `system_prompt`；工具目录只返回名称、展示名、说明、分类、风险等级、只读/确认标记、权限码与超时；运行校验 `agent_code`（≤64，缺省 `troubleshooting_agent`）、`question`（必填 ≤2000）、`max_steps` 1–20、`max_tool_calls` 1–50、`timeout_seconds` 5–900，租户取当前账号并固定只读权限集（`ai.view`、`ai.assistant`、`ai.agent.use`），异步调用引擎并桥接；轨迹按租户与不透明用户标识收敛，读取 `ai_agent_run`、`ai_agent_step` 并解析工具输入输出 JSON，同时返回 `ai_tool_calls` 与 `ai_evidence` 投影；取消只允许本人运行中的任务写入 `cancel_requested`，终态直接返回原状态。新增 `agent_views.py` 的五个视图（列表用 `aiops.chat.view`，运行与取消用 `aiops.chat.analyze`，轨迹用 `aiops.chat.view`），运行默认关闭：未开启 `AI_ENABLED` 返回 403，不触达模型；运行与取消镜像事件墙。前端 `frontend/src/api/modules/netops.js` 增加五个封装；新增 `AiAgentConsole.vue` 并挂到 AIOps 配置页「智能诊断」页签（Agent 选择、问题与预算、运行结果、步骤轨迹、工具目录与取消）。
  验收：列表、工具目录与轨迹要求 `aiops.chat.view`，运行与取消要求 `aiops.chat.analyze`；`AI_ENABLED` 未开启时运行返回 403 且不调用引擎；非法 Agent 编码、空问题、超长问题与越界预算返回 400 且不调用引擎；轨迹与取消按租户与用户标识收敛，越权或不存在的运行返回 404；终态取消不写库；运行与取消写事件墙；五个路由可反解；测试 mock 引擎 Runner、工具注册表与数据库连接，不访问真实数据库、模型或设备；`netops.knowledge.test_ai_agents`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`ca28649` 已完成；`netops.knowledge.test_ai_agents` 20 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；复用基线 schema 的 Agent 运行表，无需迁移；中文源码与文档 UTF-8 无乱码。

## PAM 延迟动作登记（pam/deferred-actions）

- [x] **PAM 延迟动作登记（pam/deferred-actions）**
  范围：对齐上游 `POST /pam/deferred-actions`。PAM 会话页能发起受控会话、申请命令审批与登记批量操作，但高风险命令只有“立即执行或拒绝”两种选择，无法把非凭据、非破坏性的动作登记为稍后执行并留下风险等级与原因。引擎 `pam_audit_service.create_deferred_action` 已校验执行时间必须在未来、拒绝 `CREDENTIAL_INPUT` 与 `DESTRUCTIVE_CHANGE`、按租户写入 `pam_deferred_actions`，仓库未暴露。后端新增 `backend/netops/pam/deferred_action_ops.py`：`session_id`/`command_event_id` 去空白且 ≤128（可空）、`action_code` 必填且 ≤120、`reason` ≤500、`risk_level` 仅接受 L1–L5（缺省 L3）、`execute_at` 必须是带时区的 ISO-8601 且晚于当前时间；租户取当前账号并默认 `tenant-default`。`list_deferred_actions` 直接读取 `pam_deferred_actions`，按租户收敛，支持 `state`（scheduled/executed/cancelled/expired/all）、`mine` 与分页（`page_size` ≤200），响应白名单投影且不返回租户标识；`create_deferred_action` 调用引擎并复用同一投影。新增 `deferred_action_views.py` 的 `PamDeferredActionViewSet`（`/api/netops/pam/deferred-actions/`，list 用 `netops.pam.view`，create 用 `netops.pam.operate`），登记成功后镜像事件墙。前端 `frontend/src/api/modules/netops.js` 增加列表与登记封装；`NetopsPam.vue` 新增「延迟动作」页签（状态/仅本人筛选、分页、风险等级标签）与「登记延迟动作」弹窗，会话详情 CONFIRM 命令旁增加快捷入口。
  验收：列表要求 `netops.pam.view`，登记要求 `netops.pam.operate`；跨租户记录不可见，列表响应不含 `tenant_id`；缺失或超长字段、非法风险等级、非 ISO 时间与过去时间返回 400 且不调用引擎；引擎拒绝凭据/破坏性动作时映射 400；登记成功写事件墙并返回 `id`、`state`、`execute_at`；`netops-pam-deferred-action-list`、`-create` 可反解，`pam/tests.py` router 前缀集合断言同步；测试 mock 引擎函数与数据库连接，不访问真实数据库与外部服务；`netops.pam.test_deferred_actions`、`netops.pam.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

- 结果：`02f976f` 已完成；`netops.pam.test_deferred_actions` 16 个、`netops.pam.tests` 89 个用例通过，`manage.py check` 与 `npm run build` 通过；复用基线 schema 的 `pam_deferred_actions`，中文源码与文档 UTF-8 无乱码。

## AI 安全网关审计（ai/security）

- [x] **AI 安全网关审计（ai/security）**
  范围：对齐上游 `GET /security/events`、`GET /security/incidents`、`POST /security/incidents/{id}/resolve` 与部署状态查询。仓库的 AI 审计页只覆盖出站审计与通用事件，缺少 AI 安全网关自己产生的出站安全事件（策略决策、数据分级、脱敏处置、命中类别、字节数）与安全事件工单（秘密外发、适配器绕过、跨租户、提示注入等）的浏览与关闭入口。引擎 `ai.security.gateway.deployment_status` 与 `ai.security.security_service` 的 `list_security_events`、`count_security_events`、`list_security_incidents`、`count_security_incidents`、`resolve_security_incident` 已实现按租户过滤、分页与关闭流程，仓库未暴露。后端新增 `backend/netops/knowledge/security_ops.py`：部署状态只返回六个布尔开关；事件筛选校验 `decision`（ALLOW/MINIMIZE/TOKENIZE/BLOCK）与 `classification`（PUBLIC/INTERNAL/CONFIDENTIAL/SECRET，大小写不敏感），工单筛选校验 `status`（open/investigating/resolved）与 `severity`（low/medium/high/critical），`search` ≤256，分页 `page_size` ≤200；租户取当前账号并默认 `tenant-default`，响应做白名单投影（事件剔除租户与 `finding_categories_json` 原文，工单不返回 `evidence_json`），关闭工单只接受 `resolved` 并返回关闭时间。新增 `backend/netops/core/migrations/0030_ai_security_gateway_tables.py` 创建 `ai_security_events`、`ai_security_incidents` 及租户/状态索引。新增 `security_views.py` 的四个只读/关闭视图（`/api/netops/ai/security/status|events|incidents/` 与 `incidents/{id}/resolve/`），查看用 `aiops.audit.view`，关闭用 `aiops.audit.manage`，关闭镜像事件墙。前端 `frontend/src/api/modules/netops.js` 增加状态、事件、工单与关闭封装；`AIOpsConfig.vue` 新增「安全网关」页签（开关摘要、事件筛选与分页、工单筛选与关闭），按 `aiops.audit.view/manage` 控制可见与操作。
  验收：状态、事件与工单接口要求 `aiops.audit.view`，关闭工单要求 `aiops.audit.manage`；事件与工单按租户收敛，响应不含 `tenant_id` 与证据原文；非法枚举、超长搜索与非法分页返回 400 且不调用引擎；关闭不存在的工单返回 404；关闭成功镜像事件墙；四个路由可反解；测试 mock 引擎函数，不访问真实数据库与外部模型；`netops.knowledge.test_ai_security`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

- 结果：`ec2c63b` 已完成；`netops.knowledge.test_ai_security` 16 个、`netops.knowledge.tests` 61 个用例通过，`manage.py check` 与 `npm run build` 通过；新增迁移 `0030_ai_security_gateway_tables`，中文源码与文档 UTF-8 无乱码。

## PAM 命令审批（pam/approvals）

- [x] **PAM 命令审批（pam/approvals）**
  范围：对齐上游 `POST /pam/approvals` 与 `POST /pam/approvals/{id}/decision`。PAM 会话详情能看到 CONFIRM 命令的待确认状态，但没有独立的审批单：另一名管理员无法通过平台完成 MFA 复核后的通过/拒绝，也无法查看待办审批。引擎 `pam_audit_service.create_approval_request` / `decide_approval` 已实现申请与决定（校验会话归属、仅 CONFIRM 命令、申请人≠审批人、通过需 MFA、过期自动置 expired），仓库未暴露。后端新增 `backend/netops/pam/approval_ops.py`：申请校验 `session_id`/`command_event_id`（≤128 且必填）、`reason`（≤500）与 `ttl_seconds`（60–86400，缺省 900），租户固定取当前账号并默认 `tenant-default`；决定校验 `approved` 必填、`mfa_verified` 布尔（缺省 false）与 `decision_note`（≤500）；列表/详情直接读取 `pam_approval_requests`，按租户收敛，支持 `state`（pending/approved/denied/expired/all）、`mine` 与分页（≤200），响应白名单投影且不返回租户标识。新增 `backend/netops/core/migrations/0029_pam_approval_requests.py` 创建审批表与租户/状态、会话索引。新增 `approval_views.py` 的 `PamApprovalViewSet`（`/api/netops/pam/approvals/`，list/retrieve 用 `netops.pam.view`，create 用 `netops.pam.request`，decide 用 `netops.pam.operate`），申请与决定均镜像事件墙。会话命令流水补充 `id` 与 `policy_decision`，供前端对 CONFIRM 命令直接发起申请。前端 `frontend/src/api/modules/netops.js` 增加列表、详情、申请与决定封装；`NetopsPam.vue` 新增「命令审批」页签（状态/仅本人筛选、分页、通过/拒绝），会话详情 CONFIRM 命令旁增加「申请审批」，并新增申请与决定弹窗（通过时必须确认 MFA）。
  验收：列表与详情要求 `netops.pam.view`，申请要求 `netops.pam.request`，决定要求 `netops.pam.operate`；跨租户审批单不可见，列表响应不含 `tenant_id`；非法 `ttl_seconds`、超长 ID/原因/意见与缺少 `approved` 返回 400 且不调用引擎；引擎校验失败（非 CONFIRM、非本人会话、重复申请、过期、本人审批）映射 400；审批通过或拒绝写事件墙；`netops-pam-approval-list`、`-detail`、`-decide` 可反解，`pam/tests.py` router 前缀集合断言同步；测试 mock 引擎函数与数据库连接，不访问真实数据库与外部服务；`netops.pam.test_pam_approvals`、`netops.pam.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

- 结果：`cde89d1` 已完成；`netops.pam.test_pam_approvals` 21 个、`netops.pam.tests` 89 个用例通过，`manage.py check` 与 `npm run build` 通过；新增迁移 `0029_pam_approval_requests`，中文源码与文档 UTF-8 无乱码。

## PAM 行为风险识别（pam/behavior-risk）

- [x] **PAM 行为风险识别（pam/behavior-risk）**
  范围：对齐上游 `POST /pam/behavior-risk`。PAM 会话页能看单会话命令风险与行为分析，但缺少按运维行为指标即时识别风险的入口：并发会话、非工作时间访问、被阻断命令、关键资产操作、批量下载与大量写操作无法合并评分，也无法把高风险落到行为风险台账。引擎 `pam_audit_service.detect_behavior_risk` 已按指标计算分值与等级，分值达到 30 时写入 `pam_behavior_flags`（状态 `open`）。后端新增 `backend/netops/pam/behavior_risk_ops.py`：`metrics` 必须是 JSON 对象，四项计数（`concurrent_sessions`、`blocked_commands`、`downloads`、`write_commands`）接受非负整数或数字文本，范围 0–1000000，拒绝布尔值与小数；两项布尔信号（`off_hours`、`critical_asset`）接受布尔或 true/1/yes/on、false/0/no/off；`session_id` 去空白且不超过 128 字符；租户固定 `tenant-default`，用户标识取调用者用户名或 ID；结果白名单投影为 `id`、`user_id`、`session_id`、`risk_level`、`risk_score`（收敛到 0–100）、`signals`（只保留为真的信号）、`state`、`created_at`，不返回租户标识。新增 `behavior_risk_views.py` 的 `PamBehaviorRiskView`（`POST /api/netops/pam/behavior-risk/`，权限 `netops.pam.operate`），校验错误映射 400、无权限 403，成功后镜像事件墙 `pam.behavior_risk.detect`。前端 `frontend/src/api/modules/netops.js` 增加 `detectPamBehaviorRisk`；`NetopsPam.vue` 会话页签工具栏增加「行为风险」按钮，弹窗填写六项指标，提交后展示等级、分值、状态与命中信号（中文标签）。
  验收：接口要求 `netops.pam.operate`；非法 `metrics`、负数/超限计数、无法识别的布尔值与超长 `session_id` 返回 400 且不调用引擎；缺省指标按 0/false 补齐；风险分值收敛到 0–100，信号只保留真值；结果不含 `tenant_id`；成功调用镜像事件墙；`netops-pam-behavior-risk` 可反解；测试 mock 引擎函数与事件墙，不访问真实数据库与外部服务；`netops.pam.test_pam_behavior_risk`、`netops.pam.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

- 结果：`dccee29` 已完成；`netops.pam.test_pam_behavior_risk` 15 个、`netops.pam.tests` 89 个用例通过，`manage.py check` 与 `npm run build` 通过；中文源码与文档 UTF-8 无乱码，未新增 router 前缀。

## 拓扑站点概览卡片（topology/sites）

- [x] **拓扑站点概览卡片（topology/sites）**
  范围：对齐上游 `GET /topology/sites`。拓扑页只有全量证据图与链路清单，缺少站点级概览：每个站点有多少设备、在线/离线、多少链路与跨站点链路、多少失效链路与未解析邻居、最近一次采集状态。引擎 `topology_service.get_topology_site_summaries` 已按站点聚合 `sites`、`devices`、`topology_links`、未解析 LLDP 观测与采集运行，并按租户/站点/设备集合过滤；仓库未暴露。后端新增 `backend/netops/monitoring/topology_site_ops.py`：复用上一轮 `topology_links_ops.resolve_scope` 与 `authorized_device_ids` 求调用者资源范围，把 `tenant_id`/`site_ids`/设备集合传给引擎；站点卡片白名单投影为 `site_id`、`site_code`、`site_name`、`site_status`、`device_count`、`online_devices`、`offline_devices`、`link_count`、`cross_site_links`、`stale_links`、`orphan_devices`、`last_discovery_at`、`last_discovery_status`，计数字段收敛为非负整数，丢弃租户标识与站点别名；返回 `{items, total}`。在 `TopologyViewSet` 增加 `sites` action（`GET /api/netops/topology/sites/`，不新增 router 前缀），权限 `netops.topology.view`。前端 `frontend/src/api/modules/netops.js` 增加 `getTopologySites`；`NetopsTopology.vue` 工具栏增加「站点概览」按钮，弹窗展示站点数/设备/链路/失效汇总与站点表格（编码、状态、设备在线离线、链路、跨站点、失效、未解析、最近采集），支持刷新。
  验收：接口要求 `netops.topology.view`；无站点范围的账号拿到空站点卡片；卡片只含白名单字段，不含 `tenant_id`、站点别名或原始观测；计数为非负整数，缺省为 0；引擎返回非列表时返回空 `items`；`netops-topology-sites` 可反解，`monitoring/tests.py` router 前缀集合断言不变；测试 mock 引擎站点汇总、资源范围与权限，不访问真实数据库、不发起网络请求；`netops.monitoring.test_topology_sites`、`netops.monitoring.test_topology_links`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

- 结果：`4f7385e` 已完成；`netops.monitoring.test_topology_sites` 11 个、`netops.monitoring.test_topology_links` 29 个、`netops.monitoring.tests` 110 个用例通过，`manage.py check` 与 `npm run build` 通过；`monitoring/tests.py` router 前缀集合断言未改动。

## 拓扑物理链路清单（topology/links）

- [x] **拓扑物理链路清单（topology/links）**
  范围：对齐上游 `GET /topology/links`。拓扑页目前只能看证据图与节点详情里的相邻链路，缺少一份可按站点/机架筛选、可包含失效证据的物理链路清单，无法核对 LLDP 采集出的端口互联是否完整。引擎 `topology_service.get_current_links` 已实现从 `topology_links` 读取当前物理链路（按 `site_id`、设备集合与 `include_stale` 过滤，补充 LAG 聚合名称、成员与接口 up/down 状态），并配套 `get_topology_node_metadata`、`get_topology_collection_status`、`get_unmanaged_neighbors`、`decorate_topology_link_evidence`；仓库未暴露。后端新增 `backend/netops/monitoring/topology_links_ops.py`：校验 `limit`（1–20000，缺省返回完整授权链路集）、`site_id`/`rack_id`（≤128）、`include_stale`（布尔或 1/true/yes/on）；按 `allowed_resource_scope(conn, user, 'asset', 'view')` 收敛授权设备集合（空站点范围返回空集，服务器设备排除），指定站点时经 `rack_scope_service.enforce_site` 校验范围（越权 403）；`rack_id` 支持机架主键或编码，经 `rack_scope_service.enforce_loaded_rack` 校验，找不到返回 404，机架设备与授权集合求交；链路读取异常或为空时回退 `topology_graph_service.get_physical_links` 并标记 `graph_read_model`；合并范围内重新解析的未管理邻居链路，按 `link_key`/`id` 去重后与未管理链路一起套用 `decorate_topology_link_evidence`，机架范围或空设备集不查询未管理邻居；结果只投影白名单字段（链路不含 `metadata_json`、租户标识与原始 LLDP 载荷），返回 `links`、`node_metadata`、`device_collection_status`、`unmanaged_nodes`、`unmanaged_links`、`truncated`、`limit`、`graph_read_model`。在 `TopologyViewSet` 增加 `links` action（`GET /api/netops/topology/links/`，不新增 router 前缀），权限 `netops.topology.view`。前端 `frontend/src/api/modules/netops.js` 增加 `getTopologyLinks`；`NetopsTopology.vue` 工具栏增加「链路清单」按钮，弹窗按站点、机架、limit 与「包含失效链路」筛选，表格展示源/对端设备与接口、站点、链路类型、运行状态、证据等级与最近观测，顶部显示总条数、截断提示与读取模型。
  验收：接口要求 `netops.topology.view`；`limit` 非整数或越界返回 400，`site_id`/`rack_id` 超长返回 400；站点越权返回 403 中文说明，机架不存在返回 404；无站点范围的账号返回空链路集；响应链路只含白名单字段，不含 `metadata_json`、租户标识与原始 LLDP 载荷；`limit` 缺省时不截断，显式 `limit` 命中上限时 `truncated` 为真；读取失败回退物理图并标记 `graph_read_model`；`netops-topology-links` 可反解，`monitoring/tests.py` router 前缀集合断言不变；测试 mock 引擎链路读取、资源范围、站点/机架校验与权限，不访问真实数据库、不发起网络请求；`netops.monitoring.test_topology_links`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

- 结果：`159ac39` 已完成；`netops.monitoring.test_topology_links` 29 个、`netops.monitoring.tests` 110 个用例通过，`manage.py check` 与 `npm run build` 通过；`monitoring/tests.py` router 前缀集合断言未改动。

## 配置快照全局保留策略（retention）

- [x] **配置快照全局保留策略（retention）**
  范围：对齐上游 `GET/PUT /configs/retention`。配置备份页能按策略触发备份、查看快照与运行记录，但看不到也改不了全局快照保留策略（按天数和每设备份数清理过期快照），过期清理只能沿用引擎默认值。引擎 `config_backup_runner` 已在 `global_vars` 的 `backup_retention` 键上实现读取与保存，并对清理流程生效；仓库未暴露。后端新增 `backend/netops/config/retention_ops.py`：读取时投影 `max_days`/`max_per_device` 并收敛到 1–3650 / 1–5000，未配置时返回默认 90 天 / 每设备 30 份；更新时校验两个字段为非布尔整数（允许整数字符串与整值浮点），越界返回中文 400，缺省字段回落到默认值，保存后回显规范化结果。新增 `ConfigRetentionView`（`GET/PUT /api/netops/retention/`，不新增 router 前缀），读取要求 `netops.config.view`，写入额外校验 `netops.config.manage`，成功写事件墙 `netops.config.retention.update`。前端 `frontend/src/api/modules/netops.js` 增加 `getConfigRetention`/`updateConfigRetention`；`NetopsConfigBackup.vue` 顶部工具栏增加「保留策略」按钮（管理权限可见），弹窗加载当前值、校验范围后保存并刷新。
  验收：读取接口要求 `netops.config.view`，写入接口缺少 `netops.config.manage` 时返回 403；`max_days` 1–3650、`max_per_device` 1–5000，布尔、非整数、越界返回 400 中文说明，缺省字段使用默认值；读取未配置时返回 90/30，保存后再次读取返回新值；响应只含两个白名单字段，不含引擎内部键；`netops-config-retention` 可反解，`config/urls.py` 路由前缀集合不变；测试 mock 引擎读写函数与权限，不访问真实数据库、不发起网络请求；`netops.config.test_config_retention`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

- 结果：`d8c024e` 已完成；`netops.config.test_config_retention` 15 个、`netops.config.tests` 82 个用例通过，`manage.py check` 与 `npm run build` 通过；`config/urls.py` 路由前缀集合未改动。

## 配置备份全局调度策略（schedule）

- [x] **配置备份全局调度策略（schedule）**
  范围：对齐上游 `GET/PUT /configs/schedule` 与 `GET /configs/schedule/preview`。上一轮补齐了快照保留策略，但全局备份调度（是否启用、cron 表达式与未来执行时间预览）仍只能在引擎配置里改：备份页看不到定时任务何时运行、会覆盖哪些设备，也无法停用默认调度。引擎 `config_backup_runner` 已实现 `get_schedule`、`_save_schedule_to_db`、`reschedule_backup` 与 `preview_schedule`（返回未来 N 次执行时间与候选设备）；仓库未暴露。后端新增 `backend/netops/config/schedule_ops.py`：读取时兼容旧 `hour`/`minute` 格式并合成 cron；更新时校验 `enabled` 为布尔值（接受 true/false/1/0/yes/no/on/off）、`cron` 非空且 ≤100 字符并用 croniter 校验 5 段格式，保存后调用引擎同步默认策略与定时任务；预览校验 `n` 1–50（默认 10），投影 `{enabled, cron, upcoming, devices, device_count}`，设备只含 `id`/`hostname`/`ip_address`/`platform`/`status`。新增 `ConfigScheduleView`（`GET/PUT /api/netops/schedule/`）与 `ConfigSchedulePreviewView`（`GET /api/netops/schedule/preview/`，均以 path 注册，不新增 router 前缀）；读取要求 `netops.config.view`，写入额外校验 `netops.config.manage`，成功写事件墙 `netops.config.schedule.update`。前端 `frontend/src/api/modules/netops.js` 增加 `getConfigSchedule`/`updateConfigSchedule`/`getConfigSchedulePreview`；`NetopsConfigBackup.vue` 顶部增加「备份调度」按钮（管理权限可见），弹窗内启用开关、cron 输入、未来执行时间与候选设备列表，保存后刷新预览。
  验收：读取接口要求 `netops.config.view`，写入缺少 `netops.config.manage` 返回 403；`enabled` 非布尔、`cron` 为空/超长/非法、`n` 越界或非整数返回 400 中文说明；更新成功后引擎默认定时任务同步刷新；预览只返回白名单设备字段，不含凭据与内部字段；`netops-config-schedule`、`netops-config-schedule-preview` 可反解，`config/urls.py` router 前缀集合不变；测试 mock 引擎调度读写、预览与权限，不访问真实数据库、不发起网络请求；`netops.config.test_config_schedule`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

- 结果：`1b392bb` 已完成；`netops.config.test_config_schedule` 19 个、`netops.config.tests` 82 个用例通过，`manage.py check` 与 `npm run build` 通过；`config/urls.py` router 前缀集合未改动。

## PAM 外发审计事件投递（pam/external-events）

- [x] **PAM 外发审计事件投递（pam/external-events）**
  范围：对齐上游 `POST /pam/external-events`。PAM 会话页能看命令流水、风险解释与操作摘要，但无法把脱敏后的审计事件推送到 SIEM、日志平台或消息总线，只能在平台内查看。引擎 `pam_audit_service.queue_external_event` 已实现目标类型白名单（`syslog`/`cef`/`json`/`webhook`/`kafka`/`api`）、敏感字段剔除（`raw_command`/`raw_output`/`password`/`secret`/`token`/`private_key` 等）与 `pam_external_events` 排队；仓库未暴露。后端新增 `backend/netops/pam/external_event_ops.py`：校验目标类型、事件类型（缺省 `pam.audit`，非字母数字字符替换为 `_` 且 ≤100）、可选会话 ID（≤128，提供时确认会话存在，否则 404）、`payload` 必须为 JSON 对象且 ≤32 KB；以调用者租户（缺省 `tenant-default`）调用引擎排队，结果投影为 `{id, session_id, event_type, destination_type, state, metadata_keys, created_at}`，丢弃租户标识。新增 `PamExternalEventView`（`POST /api/netops/pam/external-events/`，path 注册，不新增 router 前缀），权限 `netops.pam.operate`，成功写事件墙 `pam.audit.external_event.queue`。前端 `frontend/src/api/modules/netops.js` 增加 `queuePamExternalEvent`；`NetopsPam.vue` 会话详情「实时干预与文件」区增加「外发审计」按钮（操作权限可见），弹窗选择目标类型、填写事件类型与 JSON 载荷，提交成功展示排队 ID、状态与脱敏后的字段名。
  验收：接口要求 `netops.pam.operate`；目标类型不在白名单、事件类型超长、会话 ID 超长、`payload` 非对象或超过 32 KB 返回 400 中文说明；提供不存在会话返回 404；调用者租户透传，缺省为 `tenant-default`；响应只含白名单字段，不含租户标识与原始命令/输出；引擎 `ValueError` 映射为 400 中文、其他异常映射为 502；`netops-pam-external-event` 可反解，`pam/urls.py` router 前缀集合不变；测试 mock 数据库游标与引擎排队函数，不访问真实数据库、不发起网络请求；`netops.pam.test_external_events`、`netops.pam.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

- 结果：`890d9dd` 已完成；`netops.pam.test_external_events` 18 个、`netops.pam.tests` 89 个用例通过，`manage.py check` 与 `npm run build` 通过；`pam/urls.py` router 前缀集合未改动。

## PAM 会话操作摘要（pam/sessions/{id}/summary）

- [x] **PAM 会话操作摘要（pam/sessions/{id}/summary）**
  范围：对齐上游 `GET /pam/sessions/{session_id}/summary`。PAM 会话详情已能看到命令流水与命令风险，但没有一份可复用的确定性摘要：命令总数、配置变更命令数、高风险命令数、被阻断命令数、按动作归类统计与最终核验结论。引擎 `pam_audit_service.generate_session_summary` 已从 `pam_command_events` 聚合这些指标并写入 `pam_session_summaries`；仓库未暴露。后端新增 `backend/netops/pam/session_summary_ops.py`：校验会话 ID 非空，先按 `pam_sessions` 确认会话存在（不存在返回 404 中文说明），再以调用者租户（缺省 `tenant-default`）调用引擎摘要，把结果白名单投影为 `session_id`、`command_count`、`configuration_command_count`、`high_risk_count`、`blocked_count`、`commands_by_action`、`final_verification` 与可选的 `generated_at`，丢弃租户标识与内部摘要 ID，计数字段统一为非负整数。在 `PamSessionViewSet` 增加 `summary` action（`GET /api/netops/pam/sessions/{id}/summary/`，不新增 router 前缀），权限 `netops.pam.view`。前端 `frontend/src/api/modules/netops.js` 增加 `getPamSessionSummary`；`NetopsPam.vue` 会话详情抽屉新增「操作摘要」区块：展示命令总数、配置变更、高风险、阻断计数与核验结论标签，并按动作列出命令分布；摘要加载失败不阻断其余详情内容。
  验收：接口要求 `netops.pam.view`；会话不存在返回 404，空会话 ID 返回 400；摘要只含白名单字段，不含 `tenant_id`、摘要记录 ID 与引擎内部字段；计数字段为非负整数，`commands_by_action` 为动作到计数的映射，`final_verification` 缺省为 `unknown`；引擎 `ValueError` 映射为 400 中文说明，其他引擎异常映射为 502；`netops-pam-session-summary` 可反解，`pam/urls.py` 路由前缀集合不变；测试 mock 数据库游标与引擎摘要函数，不访问真实数据库、不发起网络请求；`netops.pam.test_session_summary`、`netops.pam.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

- 结果：`f005b69` 已完成；`netops.pam.test_session_summary` 12 个、`netops.pam.tests` 89 个用例通过，`manage.py check` 与 `npm run build` 通过；`pam/urls.py` 路由前缀集合未改动。

## WAN 链路手动触发全局采集（wan-links/trigger）

- [x] **WAN 链路手动触发全局采集（wan-links/trigger）**
  范围：对齐上游 `POST /monitoring/wan-trigger`。WAN 页面只有单链路「测试采集」，运维在调整链路配置或完成网络变更后无法一次性刷新全部启用链路的采集结果，只能等待定时任务。引擎 `wan_link_service.run_wan_collection_once()` 已实现「读取全部启用链路并逐条采集写库」；仓库未暴露。后端新增 `backend/netops/monitoring/wan_collection_ops.py`：按 `allowed_resource_scope(conn, user, 'wan_link', 'test')` 校验调用者拥有全局 WAN 范围（仅站点或设备组范围、`scope_mode=restricted` 的空范围返回 403），进程内限制同时只允许一次全局采集（冲突返回 409 中文说明），同一账号 30 秒冷却（再次触发返回 429 中文说明并给出重试秒数），调用引擎采集后把每条链路结果投影为 `link_id`/`collection_status`/`health_status`/`error_code`/`error_message`，返回 `{ok, total, counts, results}`，不透出引擎内部字段。在 `WanLinkViewSet` 增加 `trigger` action（`POST /api/netops/wan-links/trigger/`，不新增 router 前缀），声明权限 `netops.wan.view` 并在 action 内校验 `netops.wan.manage`，成功写事件墙 `netops.wan.collection.trigger`。前端 `frontend/src/api/modules/netops.js` 增加 `triggerWanCollection`；`NetopsWan.vue` 顶部工具栏增加「手动采集」按钮（管理权限可见），点击后展示结果对话框（总链路数、各状态计数与逐条结果），失败时给出中文错误提示，成功后刷新链路列表。
  验收：接口要求 `netops.wan.manage`（只读角色 403）；全局/租户级 WAN 范围可触发，站点或设备组范围返回 403 中文说明；30 秒内重复触发返回 429 且带 `retry_after`，已有采集运行时返回 409；无操作人身份返回 403；响应只含白名单字段与状态计数，不含凭据、引擎内部字段与租户标识；引擎异常映射为 502；`netops-wan-link-trigger` 可反解，`monitoring/tests.py` 前缀集合断言不变；测试 mock 引擎采集、资源范围与用户，不访问真实数据库、不发起网络请求；`netops.monitoring.test_wan_trigger`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

- 结果：`beb95a8` 已完成；`netops.monitoring.test_wan_trigger` 16 个、`netops.monitoring.tests` 110 个用例通过，`manage.py check` 与 `npm run build` 通过；`monitoring/tests.py` 前缀集合断言未改动。

## IPAM 前缀批量删除（ipam-subnets/batch-delete）

- [x] **IPAM 前缀批量删除（ipam-subnets/batch-delete）**
  范围：对齐上游 `POST /ipam/subnets/batch-delete`。IPAM 前缀页已支持多选，但只能对选中前缀批量设置网络类型，无法批量删除；单条删除又必须逐个确认，清理试验网段与重复前缀时成本很高。引擎 `ipam_service.delete_subnets(ids, expected_revisions=...)` 已在单个事务内完成修订号校验与依赖检查（在用正式地址、地址池、已分配 VIP、DHCP 租约等依赖会拒绝删除），并写入审计事件，仓库尚未暴露。后端在 `backend/netops/network/ipam_prefix_ops.py` 增加 `delete_batch`：校验 `ids` 为 1–200 个不重复的非空前缀 ID、`expected_revisions` 必须覆盖全部所选项且为正整数；用 `prefix_classification_ops.resolve_visible_prefix_ids` 取调用者可见前缀集合（全局管理员为不受限），存在越权前缀时返回 403；调用引擎批量删除，把修订号过期、依赖未清理、ID 重复/为空等 `ValueError` 映射为中文 400，前缀不存在映射为 404 中文说明；结果投影为 `{ok, deleted, failed, ids}`。在 `SubnetViewSet` 增加 `batch_delete` action（`POST /api/netops/ipam-subnets/batch-delete/`，不新增 router 前缀），写权限 `netops.ipam.manage`，成功写事件墙 `netops.ipam.prefix.batch_delete`。前端 `frontend/src/api/modules/netops.js` 增加 `batchDeleteIpamSubnets`；`NetopsIpam.vue` 在多选工具栏增加「批量删除」按钮与二次确认弹窗（列出数量与依赖提示、要求勾选确认），按 `row.revision || 1` 构造 `expected_revisions`，成功后清空选择并刷新前缀列表与分类统计。
  验收：接口要求 `netops.ipam.manage`；`ids` 为空、非数组、超过 200、含空值或重复返回 400 中文说明；`expected_revisions` 缺失、未覆盖全部 ID 或非正整数返回 400；所选前缀存在调用者不可见项返回 403；引擎修订号过期与依赖未清理映射为 400 中文说明，前缀不存在返回 404；成功时返回删除计数与规范化后的 ID 列表，响应不含租户标识与审计字段；`netops-ipam-subnet-batch-delete` 可反解，`network/tests.py` 前缀集合断言不变；测试 mock 引擎服务、资源范围与用户，不访问真实数据库、不发起网络请求；`netops.network.test_ipam_prefix_batch_delete`、`netops.network.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

## 发现终端登记与 MAC 校准（reconciliation/register、calibrate）

- [x] **发现终端登记与 MAC 校准（reconciliation/register、calibrate）**
  范围：对齐上游 `POST /ipam/reconciliation/register` 与 `POST /ipam/reconciliation/calibrate`。上一轮已把当前 ARP/NDP/FDB 观测投影为「发现终端」清单，但只能看不能处理：操作者无法把一条仍有效的观测按显式选择的前缀登记为 IP 地址，也无法把 IPAM 地址的 MAC 校准为同一地址空间内唯一当前观测的 MAC。引擎已提供 `ipam_discovery_service.register_current_endpoint_observation` 与 `calibrate_current_endpoint_mac`，并自带观测版本比较、地址空间锁、重复检查与审计日志。后端新增 `backend/netops/network/ipam_endpoint_action_ops.py`：登记校验 `observation_id`/`subnet_id`/`expected_observed_at`（≤64）与 `confirmed_scope`，先按目标前缀解析租户/站点并 `authorize_resource(ip_address/create)` 校验，未确认范围直接返回 400；校准校验 `observation_id`/`ipam_address_id`/`expected_observed_at`/`expected_mac_address`（≤64）与 `confirmed`，按地址关联前缀解析租户/站点并 `authorize_resource(ip_address/update)` 校验；把引擎错误码（`ip_not_in_subnet`、`observation_not_current`、`ipam_mac_version_changed`、`mac_calibration_not_required` 等）翻译为中文，登记/校准结果只投影地址 ID、观测 ID、创建标记、MAC 与范围中的站点/VRF/子网/地址空间，不透出租户标识与审计字段。在 `ReconciliationViewSet` 增加 `register`、`calibrate` 两个 action（`POST /api/netops/reconciliation/register/`、`/calibrate/`，不新增 router 前缀），权限 `netops.ipam.manage`，成功写事件墙 `netops.ipam.discovery.register` / `netops.ipam.discovery.mac_calibrate`。前端 `netops.js` 增加 `registerIpamDiscoveredEndpoint`/`calibrateIpamDiscoveredEndpoint`；`NetopsIpLocator.vue`「发现终端」详情抽屉增加「登记为 IP 地址」「校准 MAC」按钮与确认弹窗（登记默认填入建议前缀、要求勾选范围确认；校准展示 IPAM 当前 MAC 与观测 MAC、要求勾选确认），成功后刷新列表与详情。
  验收：两个接口要求 `netops.ipam.manage`；登记缺参、未确认范围返回 400 中文说明，前缀不存在返回 404，目标前缀不在调用者范围返回 403；校准缺参、未确认返回 400，地址不存在返回 404，地址越权返回 403；引擎 `ValueError` 统一映射为 400 中文、`LookupError` 映射为 404，未知错误码使用中文兜底；响应不含租户标识、`audit_context`、地址空间 ID 之外的内部字段；`netops-reconciliation-register`、`netops-reconciliation-calibrate` 可反解，`network/tests.py` 前缀集合断言不变；测试 mock 引擎服务、资源范围与授权函数，不访问真实数据库、不发起网络请求；`netops.network.test_ipam_endpoint_actions`、`netops.network.test_ipam_endpoints`、`netops.network.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`975430f` 已完成；`netops.network.test_ipam_endpoint_actions` 24 个、`netops.network.test_ipam_endpoints` 21 个、`netops.network.tests` 58 个用例通过，`manage.py check` 与 `npm run build` 通过；`network/tests.py` 前缀集合断言未改动。

- 结果：`75b90a8` 已完成；`netops.network.test_ipam_prefix_batch_delete` 25 个、`netops.network.tests` 58 个用例通过，`manage.py check` 与 `npm run build` 通过；`network/tests.py` 前缀集合断言未改动。

## IPAM 当前发现终端清单（ipam/endpoints）

- [x] **IPAM 当前发现终端清单（ipam/endpoints）**
  范围：对齐上游 `GET /ipam/endpoints` 与 `GET /ipam/endpoints/{observation_id}`。引擎 `ipam_discovery_service` 已把最近成功的 ARP/NDP/FDB 采集投影为当前终端观测，并标注终端分类（接入主机/基础设施/候选/仅 MAC）、取证新鲜度、登记状态、范围解析、覆盖度、MAC 冲突与建议前缀；仓库只有 `ip-locator/endpoints/` 读取旧的 `network_endpoints` 缓存表，看不到这些取证与登记信息。后端新增 `backend/netops/network/ipam_endpoint_ops.py`：校验 `kind`、`evidence_status`、`registration_status`、`network_scope`、`endpoint_class` 枚举与 `page`/`page_size`（1–100，默认 20），按 `authorize_resource(ip_address/view)` 从 `sites`/`prefixes`/`network_endpoints` 候选构造可见 `(tenant_id, site_id)` 集合（全局管理员为 None），透传引擎并白名单投影列表项、汇总计数、站点/VRF/设备选项和详情取证行，丢弃租户标识、身份哈希与内部运行标识；越权站点与不可见详情统一 404。新增 `IpamEndpointListView`/`IpamEndpointDetailView` 并以 `path()` 注册 `ipam/endpoints/`、`ipam/endpoints/<observation_id>/`（不新增 router 前缀，`network/tests.py` 前缀集合断言不变），权限 `netops.ipam.view`。前端 `netops.js` 增加 `listIpamDiscoveredEndpoints`/`getIpamDiscoveredEndpoint`；`NetopsIpLocator.vue` 新增「发现终端」页签：站点/VRF/采集设备/分类/登记状态/取证状态筛选、汇总标签、分页表格与详情抽屉（分类依据、建议前缀、覆盖度、取证行）。
  验收：接口要求 `netops.ipam.view`；枚举或分页非法返回 400 中文说明；全局管理员不受站点限制，受限账号只看到授权 `(tenant, site)` 的观测，`site_id` 越权与详情越权返回 404；列表响应只含白名单字段，不含 `tenant_id`、`source_identity_key`、`source_run_id`；汇总计数与覆盖状态、站点/VRF/设备选项可用；`netops-ipam-endpoint-list`、`netops-ipam-endpoint-detail` 可反解，`network/tests.py` 前缀集合断言不变；测试 mock 引擎服务、资源范围与授权函数，不访问真实数据库、不发起网络请求；`netops.network.test_ipam_endpoints`、`netops.network.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`34368ac` 已完成；`netops.network.test_ipam_endpoints` 21 个、`netops.network.tests` 58 个用例通过，`manage.py check` 与 `npm run build` 通过；`network/tests.py` 前缀集合断言未改动。

## 单设备流量趋势（monitoring/device/{device_id}/trend）

- [x] **单设备流量趋势（monitoring/device/{device_id}/trend）**
  范围：对齐上游 `GET /monitoring/device/{device_id}/trend`。监控页的设备抽屉只有「实时流量」（窗口 ≤180 分钟），无法查看 24 小时到 30 天的历史流量曲线，也无法按接口过滤或切换原始/分钟/5 分钟分辨率；上游该端点支持 `range_hours` 1–720、`resolution` auto/5s/1m/5m、`interface_name` 与显式 ISO 时间窗，服务器与网络设备分别读 `device_telemetry_samples`/`device_telemetry_hourly` 与 `interface_telemetry_raw`/`interface_telemetry_1m`。后端新增 `backend/netops/monitoring/device_trend_ops.py`：校验参数与时间窗（`start_time` 必须早于 `end_time`，`provider` 仅 `native`），按设备类型与分辨率选表，网络设备 5m 在内存按 300 秒分桶（流量均值、峰值最大、计数求和）并用空桶补齐时间轴，逐行白名单投影。新增 `DeviceTrendView` 并以 `path()` 注册 `monitoring/device/<device_id>/trend/`（不新增 router 前缀，`monitoring/tests.py` 前缀集合断言不变），权限 `netops.monitoring.view`。前端 `netops.js` 增加 `getMonitoringDeviceTrend`；`NetopsMonitoring.vue` 设备抽屉新增「流量趋势」区块，可切换时间窗与分辨率、按接口过滤，并绘制入向/出向/错包（服务器为 CPU/内存）折线。
  验收：接口要求 `netops.monitoring.view`；`range_hours`、`resolution`、`provider`、时间窗非法返回 400 中文说明；设备不存在或越权返回 404；`auto` 在 ≤24h 走 `5s`、>24h 走 `1m`，`5m` 输出 300 秒分桶且补齐空桶；响应不含租户标识、设备凭据或 SNMP 团体名；`netops-monitoring-device-trend` 可反解、`monitoring/tests.py` 前缀集合断言不变；测试 mock 数据库游标与设备加载，不访问真实数据库、不发起网络请求；`netops.monitoring.test_device_trend`、`netops.monitoring.tests`、`netops.monitoring.test_device_realtime` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`cf51ce6` 已完成；`netops.monitoring.test_device_trend` 22 个、`netops.monitoring.tests` 110 个、`netops.monitoring.test_device_realtime` 15 个用例通过，`manage.py check` 与 `npm run build` 通过。

## 出口 IP 观测历史（monitoring/outbound-egress-events）

- [x] **出口 IP 观测历史（monitoring/outbound-egress-events）**
  范围：对齐上游 `GET /monitoring/outbound-egress-events`。引擎在每次出口 IP 快照或带出口 IP 的手动探测时把观测写入 `outbound_egress_ip_events`（节点、观测时间、上一出口 IP、确认出口 IP、来源 A/B、一致性、错误、公网来源与校验标记），仓库的出向探测页只显示当前出口 IP，看不到出口 IP 何时变化、是否一致或读取失败。后端新增 `backend/netops/monitoring/outbound_egress_ops.py`：校验 `limit` 1–200（默认 50），按 `observed_at` 倒序读取事件并左连 `outbound_probe_nodes` 取节点名称，逐行白名单投影（id/node_id/node_name/observed_at/previous_ip/confirmed_ip/source_a_ip/source_b_ip/consistent/changed/error_message/public_ip_source/public_ip_verified），`changed` 由「上一 IP 与确认 IP 均非空且不同」计算；返回 `items`、`total`、`limit` 与 `generated_at`。新增 `OutboundEgressEventsView` 并以 `path()` 注册 `monitoring/outbound-egress-events/`（不新增 router 前缀，`monitoring/tests.py` 前缀集合断言不变），权限 `netops.monitoring.view`。前端 `frontend/src/api/modules/netops.js` 增加 `getOutboundEgressEvents`；`NetopsOutbound.vue` 新增「出口 IP 历史」页签，表格展示时间、节点、出口 IP、上一 IP、一致性、来源 A/B、公网来源与错误，并支持条数切换与刷新。
  验收：接口要求 `netops.monitoring.view`；`limit` 越界或非整数返回 400 中文说明；事件按 `observed_at` 倒序，`total` 与返回条数一致；`consistent`/`public_ip_verified` 统一为布尔值，`changed` 仅在两个 IP 均非空且不同时为真；响应不含租户标识、节点凭据或引擎内部字段；`netops-monitoring-outbound-egress-events` 可反解、`monitoring/tests.py` 前缀集合断言不变；测试 mock 数据库游标与用户，不访问真实数据库、不发起网络请求；`netops.monitoring.test_outbound_egress`、`netops.monitoring.tests`、`netops.monitoring.test_outbound_probes` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
- 结果：`84b0c76` 已完成；`netops.monitoring.test_outbound_egress` 16 个、`netops.monitoring.tests` 110 个、`netops.monitoring.test_outbound_probes` 22 个用例通过，`manage.py check` 与 `npm run build` 通过。

## WAN 链路按设备刷新接口清单（wan-options/interfaces-refresh）

- [x] **WAN 链路按设备刷新接口清单（wan-options/interfaces-refresh）** — 已完成（提交 `33ed18c`）。
  结果：`POST /api/netops/wan-links/options/devices/{device_id}/interfaces/refresh/` 已落地，`test_wan_interface_refresh` 20 个用例通过，`manage.py check` 与 `npm run build` 通过。
  范围：对齐上游 `POST /monitoring/wan-options/devices/{device_id}/interfaces/refresh`。上游先按调用者 WAN 资源范围确认设备可见，再对该设备执行一次只读 SNMP IF-MIB 接口清单采集并落库到 `interfaces`，然后重新读取可选接口返回给链路表单；SNMP 未配置、凭据缺失、地址或端口非法映射为 409，读取失败或无可用端口映射为 502，设备不可见返回 404。仓库的 WAN 链路表单只在打开时加载一次 `wan-links/options`，设备新增端口或接口名变化后必须重开页面，也没有手动触发采集落库的入口。后端新增 `backend/netops/monitoring/wan_interface_ops.py`：校验并规范化 `device_id`（≤128）与 `action`（`create`/`update`，默认 `create`），复用引擎 `list_wan_link_options_scoped` 确认设备在 WAN 可选范围内，调用 `interface_collection_service.refresh_snmp_interface_inventory` 采集并落库，再重新读取该设备的接口清单；成功返回 `success`、`device`（id/hostname/ip_address/platform/role/device_category/site_id/site_name）、`refresh`（device_id/action/interface_count/updated_count）、`interfaces`（id/device_id/interface_name/if_index/description/speed/oper_status）与 `interface_count`，白名单投影剔除凭据与引擎内部字段。在 `WanLinkViewSet` 增加 `refresh_device_interfaces` action（`url_path='options/devices/<device_id>/interfaces/refresh'`，不新增 router 前缀，`monitoring/tests.py` 前缀集合断言不变），写权限 `netops.wan.manage`，成功写事件墙 `netops.wan.interface_refresh`。前端 `frontend/src/api/modules/netops.js` 增加 `refreshWanDeviceInterfaces`；`NetopsWan.vue` 新建链路表单在设备选择后提供「刷新接口」按钮，刷新期间禁用并提示，完成后用返回的接口替换该设备在 `linkOptions.interfaces` 中的条目，已选接口不再存在时清空。
  验收：接口要求 `netops.wan.manage`；`device_id` 为空或超长、`action` 不在 `create|update` 内返回 400 中文说明；设备不存在或不在 WAN 可选范围返回 404；SNMP 采集关闭、凭据不可用、未配置 SNMP、设备地址缺失或端口非法返回 409 中文说明；SNMP 读取失败、没有有效接口或落库失败返回 502 中文说明；成功时返回采集计数与刷新后的接口清单，响应不含设备凭据、SNMP 团体字与租户标识；创建/更新参数只用于记录，不绕过资源范围检查；`netops-wan-link-options-devices-interfaces-refresh` 可反解、`monitoring/tests.py` 前缀集合断言不变；测试 mock 引擎函数与权限，不访问真实数据库、不发起网络请求；`netops.monitoring.test_wan_interface_refresh`、`netops.monitoring.tests`、`netops.monitoring.test_wan_writes` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

## 监控网络设备服务端分页列表（monitoring/network-devices）

- [x] **监控网络设备服务端分页列表（monitoring/network-devices）** — 已完成（提交 `5cbbd60`）。
  结果：`GET /api/netops/monitoring/network-devices/`、`network-device-search/`、`search-devices/` 已落地，`test_network_devices` 34 个用例通过，`manage.py check` 与 `npm run build` 通过。
  范围：对齐上游 `GET /monitoring/network-devices`、`GET /monitoring/network-device-search` 与 `GET /monitoring/search-devices`。上游只取网络设备（按平台、`device_category`/`role` 与 `physical_assets.asset_type` 排除服务器类资产），按站点（`site_id`/`site` 双列回退）、在线/离线状态与关键词（主机名/IP 模糊匹配）在服务端过滤，返回 `page`/`page_size`/`pages`/`total` 分页、站点下拉选项（`site_options`）与在线/离线计数（`status_counts`）；搜索端点用于设备选择器，在线优先排序并以 `LIMIT limit+1` 给出 `has_more`。仓库当前监控页把 `services.overview` 的全量设备一次性下发到前端，在 `NetopsMonitoring.vue` 里用 `filteredDevices` 客户端过滤，站点/状态筛选与分页都不存在，设备选择器也没有服务端搜索。后端新增 `backend/netops/monitoring/network_devices_ops.py`：用 `allowed_resource_scope(asset/view)` 取调用者范围，再用 `device_scope_predicate` 拼站点/设备组范围条件，拼网络设备谓词（排除 server 平台、server 类 `device_category`/`role` 与 `physical_assets.asset_type like 'server%'`），复用上游的 `site_id_expr`/`site_name_expr` 回退逻辑；`network-devices` 校验 `q` ≤ 120、`site_id`（默认 `all`）、`status`（`all|online|offline`）、`page` 1–100000、`page_size` 10–100（默认 30），返回白名单投影的 `items`、`total`、`page`、`page_size`、`pages`、回显参数、`site_options` 与 `status_counts`；`network-device-search` 要求 `q` 非空且 ≤ 120、`limit` 10–200（默认 100），在线优先再按主机名/ID 排序并返回 `has_more`；`search-devices` 只匹配在线设备的 `hostname`/`ip_address`，`limit` 1–50（默认 20）。三者均以 `path()` 注册（不新增 router 前缀，`monitoring/tests.py` 前缀集合断言不变），权限 `netops.monitoring.view`。前端 `frontend/src/api/modules/netops.js` 增加 `getMonitoringNetworkDevices`、`searchMonitoringNetworkDevices`、`searchMonitoringDevices`；`NetopsMonitoring.vue` 的设备列表改为服务端分页与筛选（站点下拉取 `site_options`、在线/离线切换、关键词搜索、分页器，统计卡沿用 `status_counts`）。
  验收：三个接口均要求 `netops.monitoring.view`；`q` 超长、`page`/`page_size`/`limit` 越界或非整数、`status` 不在 `all|online|offline` 内返回 400 中文说明；结果只含网络设备，服务器平台/类别/角色与 `physical_assets.asset_type like 'server%'` 的资产被排除；站点与关键词筛选在 SQL 层完成且站点/设备组范围条件生效；`site_options` 去重且不含空站点，`status_counts` 的在线+离线数等于 `total`；`page` 超出 `pages` 返回空 `items` 但 `total` 不变；搜索端点在线优先排序，`has_more` 由 `LIMIT limit+1` 判定；响应不含租户标识、设备凭据与引擎内部字段；`netops-monitoring-network-devices`、`netops-monitoring-network-device-search`、`netops-monitoring-search-devices` 可反解、`monitoring/tests.py` 前缀集合断言不变；测试 mock 数据库游标与用户，不访问真实数据库、不发起网络请求；`netops.monitoring.test_network_devices`、`netops.monitoring.tests`、`netops.monitoring.test_device_health_api` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

## 监控指标下钻设备集（monitoring/health-devices）

- [x] **监控指标下钻设备集（monitoring/health-devices）** — 已完成（提交 `ebb44a1`）。
  结果：`GET /api/netops/monitoring/health-devices/` 已落地，`test_health_devices` 19 个用例通过，`manage.py check` 与 `npm run build` 通过。
  范围：对齐上游 `GET /monitoring/health-devices`。上游复用健康总览同一套健康模型（`load_devices_for_health` + `annotate_devices_with_health`）先按调用者资源范围取设备，再按健康状态、可用性、采集状态、站点、角色、告警严重级别（critical/major/warning 开放告警数）与问题类型（在 `health_reasons`、`collection_failures` 与 `health_summary` 中做包含匹配）筛选，按健康等级（严重 0 / 警告 1 / 未知 2 / 健康 3）再按主机名排序，`limit` 1–500（默认 100）、`offset` ≥ 0 分页，最后按白名单投影返回 `items`、`total`、`limit`、`offset` 与回显的 `filters`。仓库此前只有健康总览的 Top 风险切片与单设备详情，页面无法按条件查看完整设备集。后端新增 `backend/netops/monitoring/health_devices_ops.py`，复用 `allowed_resource_scope(asset/view)` 与引擎健康模型，不重算评分；筛选值统一小写比较，`limit`/`offset` 越界或非整数、`severity` 不在 `all|critical|major|warning` 内返回 400 中文说明；投影剔除租户标识、`collection_failures` 原文、`health_findings` 与引擎内部字段；新增 `HealthDevicesView` 并以 `path()` 注册 `monitoring/health-devices/`（不新增 router 前缀，`monitoring/tests.py` 前缀集合断言不变），权限 `netops.monitoring.view`。前端 `frontend/src/api/modules/netops.js` 增加 `getMonitoringHealthDevices`，`NetopsDeviceHealth.vue` 新增「设备明细」页签（健康/可用性/采集/级别/问题类型/站点/角色筛选、分页表格、行点击复用健康详情抽屉），顶部健康/警告/严重/未知统计可点击直接带筛选下钻。
  验收：接口要求 `netops.monitoring.view`；`limit`/`offset` 越界或非整数、`severity` 不在枚举内返回 400 中文说明；`health_status`、`availability_status`、`collection_status`、`site`、`role` 不区分大小写匹配，`severity` 按 critical/major/warning 开放告警数过滤，`problem_type` 命中健康原因、采集失败或健康摘要；结果按健康等级与主机名排序，`total` 为过滤后总数而 `items` 按 `limit`/`offset` 切片；响应不含租户标识、`collection_failures` 原文与 `health_findings`；`netops-monitoring-health-devices` 可反解、`monitoring/tests.py` 前缀集合断言不变；测试 mock 引擎与用户，不访问真实数据库、不发起网络请求；`netops.monitoring.test_health_devices`、`netops.monitoring.test_device_health_api`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

## 设备实时流量与硬件状态（monitoring/device/{id}/realtime）

- [x] **设备实时流量与硬件状态（monitoring/device/{id}/realtime）** — 已完成（提交 `a91fc36`）。
  范围：对齐上游 `GET /monitoring/device/{device_id}/realtime`。上游按调用者租户范围取设备，服务器读 `device_telemetry_samples`（CPU/内存/IO/TCP/进程与服务），交换机读 `interface_telemetry_raw` 并剔除虚拟接口、附加 `snmp_interface_counter_samples` 的 IF-MIB 累计计数器，最后给出最新接口、按时间聚合的流量序列与汇总；硬件字段不再回退 `devices` 表的遗留快照列，只用可信硬件部件状态与指标后端的即时值。仓库此前只有健康总览/历史/趋势与原生指标查询，页面看不到窗口内的实时流量与硬件读数。后端新增 `backend/netops/monitoring/device_realtime_ops.py`，按 `allowed_resource_scope(asset/view)` 收敛设备（不存在或越权抛 `LookupError` → 404），校验 `window_minutes` 1–180（默认 15）、`limit` 50–2000（默认 600）与 `provider`（native/victoriametrics/shadow），服务器与交换机分支分别投影白名单字段，剔除租户标识、设备凭据、SNMP 团体名与引擎内部字段；新增 `DeviceRealtimeView` 并以 `path()` 注册 `monitoring/device/<str:device_id>/realtime/`（不新增 router 前缀，`monitoring/tests.py` 前缀集合断言不变），权限 `netops.monitoring.view`。前端 `frontend/src/api/modules/netops.js` 增加 `getMonitoringDeviceRealtime`，`NetopsMonitoring.vue` 设备抽屉新增「实时流量与硬件状态」区块（时间窗切换、CPU/内存/温度/风扇/电源/接口汇总标签、入向出向或 CPU/磁盘折线图、接口表或主机采样表）。
  结果：`GET /api/netops/monitoring/device/{device_id}/realtime/` 已落地，`test_device_realtime` 15 个用例通过，`manage.py check` 与 `npm run build` 通过。
  验收：接口要求 `netops.monitoring.view`；`window_minutes`/`limit` 越界或非整数、`provider` 不在枚举内返回 400 中文说明；设备不存在或超出资源范围返回 404；服务器响应含 `is_server=true` 与 `series`，交换机响应含 `latest_interfaces`、`summary` 与按时间聚合的 `series`，虚拟接口（VLAN/Loopback/子接口等）不出现；指标后端不可用时硬件字段留空但实时流量仍返回；响应不含租户标识、设备口令/团体名与引擎内部字段；`netops-monitoring-device-realtime` 可反解、`monitoring/tests.py` 前缀集合断言不变；测试 mock 引擎与用户，不访问真实数据库、不发起网络请求；`netops.monitoring.test_device_realtime`、`netops.monitoring.test_device_health_api`、`netops.monitoring.tests`、`netops.monitoring.test_metric_views` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

## ARP 手动采集与 IP 资产明细（ip-locator/arp-sweep|ip-inventory）

- [x] **ARP 手动采集与 IP 资产明细（ip-locator/arp-sweep|ip-inventory）** — 已完成（提交 `24b00f0`）。
  范围：对齐上游 `POST /ip-locator/arp-sweep` 与 `GET /ip-locator/ip-inventory`。引擎 `ip_locator_service.run_arp_sweep_async` 已实现带跨进程租约的全量 ARP 采集（按网关设备分批、失败分类与退避、逐设备结果），`project_endpoint_evidence` 在采集成功后立即把观测投影到 IPAM 发现事实，`get_ip_inventory` 直接读取 `ip_inventory` 表并汇总类型/站点统计；仓库此前只有只读的 `arp-table` 与 `endpoints`，采集只能等后台定时任务，页面既不能手动触发，也看不到 IP 资产明细。后端在 `backend/netops/network/views.py` 的 `IpLocatorViewSet` 增加两个 action（不新增 router 前缀）：`arp_sweep`（POST，`netops.locate.operate`）先取锁执行采集，未跳过时再投影终端证据，最后回读 ARP 表；返回 `success`、中文 `message`（跳过 / 采到条目 / 已检查但无新条目 / 无可用设备四种措辞）、`sweep` 摘要与 `data`（ARP 表白名单视图），失败时写事件墙 `netops.locate.arp_sweep` 失败记录并返回 502 中文说明；`ip_inventory`（GET，`netops.locate.view`）返回 `total`、`type_stats`、`site_stats`、`entries`（ip/mask/device_id/device_name/interface/type/last_seen/site_name）与表名/列名/生成时间，并对逐条记录做白名单投影、剔除租户与引擎异常。前端 `frontend/src/api/modules/netops.js` 增加 `triggerArpSweep` 与 `getIpInventory`，`NetopsIpLocator.vue` 的 ARP 表页签新增「立即采集」按钮（按 `netops.locate.operate` 显示，采集期间按钮 loading，完成后刷新 ARP 表并提示采集摘要），新增「IP 资产」页签展示类型/站点统计条与明细表（关键词过滤、刷新）。
  结果：`POST /api/netops/ip-locator/arp-sweep/` 与 `GET /api/netops/ip-locator/ip-inventory/` 已落地，`test_locator_inventory` 13 个用例通过，`manage.py check` 与 `npm run build` 通过。
  验收：`POST /ip-locator/arp-sweep/` 要求 `netops.locate.operate`，`GET /ip-locator/ip-inventory/` 要求 `netops.locate.view`；采集返回结构包含 `success`、`message`、`sweep`、`data`（ARP 表）且不含租户标识、授权设备明细、采集锁与引擎原始异常；跳过、采到条目、无新条目、无可用设备四种情形分别给出对应中文提示；采集异常返回 502 中文说明并写事件墙失败记录；IP 资产明细按 `last_seen` 倒序，统计条数与明细条数一致，表为空时返回空列表与 0 计数；`network/tests.py` 前缀集合断言不变、`netops-ip-locator-arp-sweep` 与 `netops-ip-locator-ip-inventory` 可反解；测试 mock 引擎函数与用户，不访问真实数据库、不发起网络请求；`netops.network.test_locator_inventory`、`netops.network.test_ip_locator_actions`、`netops.network.test_ip_locator_runs`、`netops.network.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

## 单条官方 URL 导入（knowledge/ingestion/official-url）

- [x] **单条官方 URL 导入（knowledge/ingestion/official-url）** — 已完成（提交 `e9d3656`）。
  范围：对齐上游 `POST /knowledge/ingestion/official-url`（成功且需续流 202、同请求完成 200、失败 502）。引擎 `official_url_import_service.import_single_official_url` 已实现完整的「白名单预检 → 受控抓取 → 来源登记 → 版本登记 → 变更检测 → 可选发布」链路，并在作业失败时把错误收敛进 `_error_result` 而不是抛异常；仓库此前只有企业 SOP 与本地官方文件两条导入入口，已复核的官方 URL 只能靠批量 Seed，单条临时补录没有入口。新增 `backend/netops/knowledge/ingestion.py` 的 `import_official_url`：收敛 `url`（≤4096）、`source_kind`、`vendor`（≤128）、`product_family`（≤256）、`version_scope{primary,compatibility}`（均必填 ≤128，兼容扁平 `version_scope_primary`/`version_scope_compatibility`）、`terms_review_status`（`approved`/`waived`/`not_required`）、`reviewer`/`reviewed_at`/`name`/`description`/`feature`/`feature_domain`/`idempotency_key`/`request_id`、`max_retries`（0–5）与 `publish_to_knowledge_base`，以 `operational_policy=True` 执行 robots 与出向限制；把 `OfficialUrlImportError` 按 `status_code` 与错误码翻译成中文，并新增 `OFFICIAL_URL_NOT_ALLOWLISTED`、`SECRET_FIELD_FORBIDDEN`、`PUBLISH_*` 等文案；对 `success`/`job`/`source`/`version`/`document`/`document_version`/`source_observation`/`publication`/`fetch` 逐项做白名单投影，剔除 `tenant_id`、`original_content`、`resolved_addresses`、`redirect_chain`、`storage_document_id` 与 robots 策略明细。`KnowledgeIngestionImportViewSet` 增加 `official_url` action（`POST /api/netops/knowledge/ingestion/official-url/`，`netops.knowledge.manage`，不新增 router 前缀）并镜像事件墙 `knowledge.ingestion.official_url`，失败时返回 502 并保留脱敏错误码。前端 `frontend/src/api/modules/netops.js` 增加 `importKnowledgeOfficialUrl`，`NetopsKnowledge.vue` 官方来源页签新增「导入官方 URL」按钮与对话框（URL、厂商、产品系列、版本范围、条款复核、来源类型、复核人、名称、同步发布），并在结果面板展示作业、续流、发布分块与失败错误码。
  验收：接口要求 `netops.knowledge.manage`；缺少 `url`/`vendor`/`product_family`/`terms_review_status`、`version_scope` 缺 `primary` 或 `compatibility`、`max_retries` 越界、出现含密钥字段均返回 400 中文说明；URL 未命中官方白名单或条款未复核返回 403，来源状态冲突返回 409；导入成功且需续流返回 202，同请求内完成返回 200，作业失败返回 502 且响应体带 `success=false` 与脱敏 `error.code`；响应不含 `tenant_id`、`original_content`、`resolved_addresses`、`redirect_chain`、`storage_document_id`、发布内部标识、robots 策略明细与异常栈；`knowledge/tests.py` 前缀集合断言不变、`netops-knowledge-ingestion-official-url` 可反解；测试 mock 引擎与用户，不访问真实数据库、不发起网络请求；`netops.knowledge.test_official_url`、`netops.knowledge.test_official_source`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.knowledge.test_official_url` 17 条、`netops.knowledge.test_official_source` 27 条、`netops.knowledge.tests` 61 条带内存上限通过；`manage.py check` 无问题；`npm run build` 生成 434 个静态压缩变体；改动文件 UTF-8 与乱码扫描无异常。

## 知识来源手动抓取与版本登记（knowledge/sources/{id}/fetch|versions）

- [x] **知识来源手动抓取与版本登记（knowledge/sources/{id}/fetch|versions）** — 已完成（提交 `882591d`）。
  范围：对齐上游 `POST /knowledge/sources/{id}/fetch` 与 `POST /knowledge/sources/{id}/versions`。引擎 `knowledge_v1_source_service.collect_source` 已实现受控出向抓取（HTTPS、主机白名单、robots 预检、体积/重定向/超时限制）并在成功时通过 `record_source_version` 登记哈希版本；`record_source_version` 支持内容哈希或正文校验、解析器固定信息、清单字段校验与同哈希幂等重放。仓库此前只暴露只读的 `versions`/`refresh-observations`/`refresh-status`，`sources.py` 明确把抓取留给引擎后台任务，页面无入口。新增 `backend/netops/knowledge/source_collect_ops.py`：抓取只接受 `method` GET/HEAD（默认 GET），以 `operational_policy=True` 执行 robots 预检；版本登记接受 `content_hash`（64 位十六进制）或 `content`、`parser_name`/`parser_version`、`byte_size`、`fetched_at`、`http_status`、`source_etag`、`source_last_modified`、`fetch_url`、`response_content_type`、`verification_method`、`error_code` 与 `status`（`draft`/`fetched`/`verified`/`failed`/`quarantined`），拒绝未知字段与含密钥类字段的 `metadata`；把引擎 `SourceRegistryError`/`OutboundCollectionError` 按错误码翻译成中文（403 robots/主机、409 未启用/未校验、502 上游 4xx/5xx/传输/DNS、504 超时、413 体积超限、400 哈希/解析器/http_status/状态非法）；抓取与版本行做白名单投影，剔除租户标识、解析地址、重定向链、原始正文、引擎清单与异常栈。`KnowledgeSourceViewSet.versions` 扩展为 GET/POST 双方法（GET 仍为 `netops.knowledge.view`，POST 通过 `_require_manage` 要求 `netops.knowledge.manage`），新增 `fetch` action（POST，`netops.knowledge.manage`）；两个写操作镜像事件墙 `knowledge.source.fetch`、`knowledge.source.version.register`。前端 `frontend/src/api/modules/netops.js` 增加封装，`NetopsKnowledge.vue` 知识来源详情抽屉新增「手动抓取」与「登记版本」入口：抓取对话框可选 GET/HEAD 并展示 HTTP 状态/字节/robots 结果/检测类型/版本，登记版本对话框填写哈希、解析器与状态并展示幂等重放结果。
  验收：`POST /sources/{id}/fetch/` 与 `POST /sources/{id}/versions/` 均要求 `netops.knowledge.manage`，`GET /sources/{id}/versions/` 仍为 `netops.knowledge.view`；抓取方法非 GET/HEAD 返回 400 中文说明；robots 拒绝或主机不在白名单返回 403，来源未启用/未校验返回 409，上游 4xx/5xx 返回 502，超时返回 504，体积超限返回 413，来源不存在返回 404；版本登记缺少 `content_hash`/`content`、哈希不是 64 位十六进制、缺少 `parser_name`/`parser_version`、`http_status` 不在 100–599、`status` 不在枚举内、`metadata` 含密钥类字段或授权文本、出现未知字段均返回 400 中文说明，同哈希重放返回 `deduplicated=true`；响应只含白名单字段，不含租户标识、解析地址、重定向链、原始/标准化正文、引擎清单与异常栈；`knowledge/tests.py` 前缀集合断言不变、`netops-knowledge-source-versions` 与 `netops-knowledge-source-fetch` 可反解；测试 mock 引擎与用户，不访问真实数据库、不发起网络请求；`netops.knowledge.test_source_collect`、`netops.knowledge.test_source_lifecycle`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.knowledge.test_source_collect` 31 条、`netops.knowledge.test_source_lifecycle` 16 条、`netops.knowledge.tests` 61 条带内存上限通过；`manage.py check` 无问题；`npm run build` 生成 434 个静态压缩变体；改动文件 UTF-8 与乱码扫描无异常。


## 官方来源建议复核、批量 Seed 与站点告警（knowledge/ingestion/official-source-suggestions|official-seed-batch|official-site-alerts）

- [x] **官方来源建议复核、批量 Seed 与站点告警（knowledge/ingestion/official-source-suggestions|official-seed-batch|official-site-alerts）** — 已完成（提交 `8b72e17`）。
  范围：对齐上游 `GET /knowledge/ingestion/official-source-suggestions`、`POST /knowledge/ingestion/official-source-suggestions/{id}/review`、`POST /knowledge/ingestion/official-seed-batch`（202）与 `GET /knowledge/ingestion/official-site-alerts`。引擎 `official_source_supplement_service` 已把检索未命中时生成的白名单官方来源建议持久化到 `official_source_suggestion`（`pending`/`approved`/`rejected`/`failed`/`imported`/`collecting`），支持按状态、关键词与追踪标识分页查询，并在人工复核通过后走 `import_single_official_url` 完成导入与回检；`official_seed_batch_service` 已实现最多 20 条已复核 URL 的限速并发批量采集（每租户每主机固定间隔、可配置并发与退避）、失败站点告警归并与 `list_site_anomaly_alerts` 只读告警模型；仓库 `KnowledgeIngestionImportViewSet` 只有企业 SOP 与本地官方文件两条导入入口，官方来源建议、批量 Seed 与站点告警完全没有入口。新增 `backend/netops/knowledge/official_source_ops.py`：收敛 `status`/`search`/`page`/`page_size`、复核 `decision` 与厂商/型号/版本/特性/URL/来源类型字段、批量条目与限速/并发/退避参数、站点告警 `host`/`status`/`limit`；把引擎 `OfficialSourceSupplementError` 与 `OfficialSeedBatchError` 按 `status_code` 与错误码翻译成中文说明（404 建议不存在、409 已复核或 URL 重复、403 未命中白名单、400 参数非法）；建议行、批量结果与告警做白名单投影，剔除 `tenant_id`、`request_id`、`query_hash` 等内部字段。`KnowledgeIngestionImportViewSet` 增加四个 action 与 `rbac_permissions` 条目（不新增 router 前缀）：`official_source_suggestions`/`official_site_alerts` 用 `netops.knowledge.view`，`official_source_suggestion_review`/`official_seed_batch` 用 `netops.knowledge.manage`；复核与批量采集镜像事件墙 `knowledge.ingestion.official_suggestion_review`、`knowledge.ingestion.official_seed_batch`。前端 `frontend/src/api/modules/netops.js` 增加封装，`NetopsKnowledge.vue` 导入任务页签旁新增「官方来源」页签：建议列表按状态筛选、复核对话框（通过需补齐范围字段、驳回需二次确认）、批量 Seed 表单（条目编辑、限速/并发/退避）与站点告警条。
  验收：两个读接口要求 `netops.knowledge.view`，复核与批量采集要求 `netops.knowledge.manage`；`status` 只接受 `all`/`pending`/`approved`/`rejected`/`failed`/`imported`/`collecting`，`search` 超过 128 字符、`page`/`page_size` 越界返回 400 中文说明；`decision` 只能是 `approve`/`reject`，缺失或非法返回 400，通过时厂商/型号/软件版本/特性/官方 URL 任一为空返回 400，建议不存在返回 404，已复核返回 409；批量 Seed 条目数不在 1–20、`rate_limit_per_minute` 不在 1–30、`concurrency` 不在 1–4、`backoff_base_seconds` 不在 0–5、条目缺少 URL 或厂商等必填字段、规范化后 URL 重复分别返回 400/409 中文说明，未命中官方白名单返回 403；批量采集返回 202 与 `batch_id`/计数/逐条结果，响应不含 `tenant_id`、`request_id`、`query_hash`；站点告警 `status` 只接受空值或 `open`/`resolved`，`limit` 越界返回 400；引擎异常按既有规则翻译为中文且不泄露异常栈与真实地址；`knowledge/tests.py` 前缀集合断言不变、四条路由可反解；测试 mock 引擎服务与用户，不访问真实数据库、不发起网络请求；`netops.knowledge.test_official_source`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.knowledge.test_official_source` 27 条、`netops.knowledge.tests` 61 条带内存上限通过；`manage.py check` 无问题；`npm run build` 生成 434 个压缩变体；改动文件 UTF-8 与乱码扫描无异常。

## IP 定位持久任务与运行健康（ip-locator/trace|runs|health）

- [x] **IP 定位持久任务与运行健康（ip-locator/trace|runs|health）** — 已完成（提交 `e6b1ce8`）。
  范围：对齐上游 `POST /ip-locator/trace`、`POST /ip-locator/runs`（202）、`GET /ip-locator/runs/{run_id}`、`POST /ip-locator/runs/{run_id}/cancel` 与 `GET /ip-locator/health`。引擎 `ip_locator_trace_service` 已实现四阶段 CLI 定位与 `add_legacy_compatibility`，`ip_locator_task_service` 已实现 PostgreSQL 持久任务（`locator_runs`/`locator_run_tasks`/`locator_query_tasks`）的创建、读取与取消，`ip_locator_run_worker_service` 可按运行 ID 抢占执行，`ip_locator_cache_service`/`ip_locator_session_pool` 提供不含凭据的缓存与 CLI 会话池健康摘要；仓库 `IpLocatorViewSet` 只有旧版 `locate`，没有持久任务、没有运行健康入口。新增 `backend/netops/network/ip_locator_run_ops.py`：校验目标 IP、`vrf`、`site_id`、`start_device_id`、`network_domain_id` 与运行 ID；按 `mac_locate_ops.resolve_authorized_device_ids` 收敛授权设备集合并计算范围哈希；同步定位走 `trace_ip_async`，持久任务走 `create_locator_run` 并在守护线程中执行 `run_locator_run_by_id`；读取与取消前重新校验「原始授权设备 ⊆ 当前授权设备」，归属不符统一按 404 处理；结果、任务行与统计做白名单投影，剔除租户、范围哈希、部署标识、租约与 `authorized_device_ids` 明细。`IpLocatorViewSet` 增加五个 action 与 `rbac_permissions` 条目（不新增 router 前缀）：`trace`/`runs`/`run_detail`/`run_cancel` 用 `netops.locate.operate`，`health` 用 `netops.locate.view`；写操作与失败镜像事件墙 `netops.locate.trace`、`netops.locate.run_create`、`netops.locate.run_cancel`。前端 `frontend/src/api/modules/netops.js` 增加封装，`NetopsIpLocator.vue` 增加「定位任务」页签：目标 IP 表单、同步定位、持久任务创建与轮询（终态停止）、取消、结果与覆盖缺口展示，以及缓存/会话池健康摘要条。
  验收：五个接口分别要求 `netops.locate.operate`（trace/runs/run_detail/run_cancel）与 `netops.locate.view`（health）；目标 IP 非法、`network_domain_id` 非空、`vrf`/`site_id`/`start_device_id` 超长、运行 ID 为空或超长返回 400 中文说明；授权范围内没有设备、`start_device_id` 不在授权范围、任务不属于当前账号或当前授权范围已收缩返回 404 中文说明；PostgreSQL 不可用时返回 503 中文说明；创建任务返回 202 与可轮询的任务行；取消已处于终态的任务原样返回且不重复写入；响应只含白名单字段，不含租户标识、范围哈希、部署标识、租约字段、`authorized_device_ids` 明细、缓存主机端口、凭据或引擎异常栈；健康接口在缓存或会话池不可用时返回 `available=false`/`degraded=true` 与中文状态，不抛异常；`network/tests.py` 前缀集合断言不变、五条路由可反解；测试 mock 引擎服务与用户，不访问真实数据库、不连接设备；`netops.network.test_ip_locator_runs`、`netops.network.test_ip_locator_actions`、`netops.network.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.network.test_ip_locator_runs` 31 条、`test_ip_locator_actions` 14 条、`network.tests` 58 条、`test_mac_locate` 20 条带内存上限通过；`rbac.test_permission_surface` 13 条通过；`manage.py check` 无问题；`npm run build` 生成 434 个压缩变体；改动文件 UTF-8 与乱码扫描无异常。

## 机架视觉资产目录与解析（rack-assets/catalog|resolve）

- [x] **机架视觉资产目录与解析（rack-assets/catalog|resolve）** — 已完成（提交 `04f6082`）。
  范围：对齐上游 `GET /rack-assets/catalog` 与 `GET /rack-assets/resolve`。引擎 `rack_asset_resolver` 维护 RackVision 三维渲染用的资产登记表（`assets/catalog/asset_registry.json` 100 条 + `model_mapping.json`），并按「精确型号 → 同系列 → 厂商通用 → 全局通用」四级回退解析；机架布局虽已带出每台设备的解析结果，但目录本身与按型号试算没有任何入口，运维无法确认某型号会命中哪个资产、是否已有可发布的 GLB。新增 `backend/netops/network/rack_asset_ops.py`：目录接口按 `vendor`/`device_type`/`status` 过滤，返回裁剪后的登记项（型号清单截断至 32 条并标记截断、`available`、状态中文标签、尺寸）与汇总（总数、可用数、按状态计数、厂商与设备类型集合），剔除 `glb_path`、`source_blend`、`source_refs`、`public_path` 等构建侧字段；解析接口按 `vendor`/`model`/`device_type`/`height_u`/`model_key` 试算，只返回白名单字段（资产键、系列、`asset_url`、状态、可用性、渲染策略、解析层级与中文保真度标签、回退原因）。两条 `path()` 只读视图 `RackAssetCatalogView`/`RackAssetResolveView`（`netops.cmdb.view`），不访问数据库、不写事件墙、不新增 router 前缀。前端 `frontend/src/api/modules/netops.js` 增加封装；`NetopsCmdb.vue` 三维编排抽屉工具栏新增「资产目录」对话框（筛选、汇总、分页列表）与按设备行「视觉资产」试算，机柜内设备块显示解析层级与可用性徽标。
  验收：两条接口都要求 `netops.cmdb.view`，未认证返回 401、无权限返回 403；`status` 只接受 `draft`/`review`/`approved`/`deprecated` 或留空，非法值返回 400 中文说明；`vendor`/`device_type` 超过 64 字符、`model`/`model_key` 超过 128 字符返回 400；`height_u` 必须是 1–60 的整数，非整数或越界返回 400；缺省 `device_type` 为 `other`，与引擎默认一致；目录响应不含 `glb_path`、`source_blend`、`source_refs`、`public_path`，解析响应不含构建路径与 Blender 源文件，只保留公开 `asset_url`；型号清单最多 32 条并带 `model_count`/`models_truncated`；两条接口均标记 `read_only=true`，不访问数据库、不写事件墙、不触发文件发布；引擎异常按既有规则翻译为中文且不泄露异常栈；`network/tests.py` 前缀集合断言不变、两条路由可反解；测试全部 mock 引擎函数，不访问真实数据库；`netops.network.test_rack_assets`、`netops.network.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `04f6082`）。新增 `GET /api/netops/rack-assets/catalog/` 与 `GET /api/netops/rack-assets/resolve/` 两条只读接口，按厂商/类型/状态浏览 RackVision 资产登记表并按型号试算四级回退结果，响应剔除构建路径、Blender 源文件与来源链接，只保留公开 `asset_url`；三维编排抽屉新增「资产目录」对话框与设备块可渲染圆点，机架布局表格新增视觉资产试算入口。`netops.network.test_rack_assets` 14 条、`netops.network.tests` 58 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 知识文档版本历史与生命周期（knowledge/documents/{id}/lifecycle|versions）

- [x] **知识文档版本历史与生命周期（knowledge/documents/{id}/lifecycle|versions）** — 已完成（提交 `a8d90ee`）。
  范围：引擎 `document_version_service` 与 `document_lifecycle_service` 已把文档修订记录在 `ai_document_revision`（`record_type=document_revision` 与 `lifecycle_event`），支持版本列表、两版对比（内容哈希、解析器、字节数、正文差异行数）、生命周期状态机（`draft`/`published`/`quarantined`/`superseded`/`disabled`/`active`/`archived` 等允许流转）、发布、指定替代版本取代与回滚，并做权限、幂等（`request_id`）与乐观锁（`expected_status`）校验；仓库已有文档列表、详情、启停与重建索引，但没有任何版本历史或生命周期入口，文档治理只能看当前状态。新增 `backend/netops/knowledge/document_lifecycle_ops.py`：桥接三个引擎服务，把引擎结构化错误按 `status_code` 与错误码翻译成中文 DRF 异常（404 不存在、403 无权限、409 状态冲突/过期/非法流转、400 参数非法），版本发布/取代/回滚要求 `confirm=true`，写操作镜像事件墙；`KnowledgeDocumentViewSet` 增加 action：`GET/POST {id}/lifecycle/`、`GET {id}/versions/`、`GET {id}/versions/compare/`、`POST {id}/versions/{version_id}/publish|supersede|rollback/`，读用 `netops.knowledge.view`、写用 `netops.knowledge.manage`，不新增 router 前缀。前端新增 `NetopsDocumentVersionsDialog.vue`，从文档行与详情打开：展示当前生命周期、修订号与事件时间线，版本表格支持勾选两版对比、发布、取代（填替代版本）、回滚，均二次确认；`frontend/src/api/modules/netops.js` 增加封装。
  验收：读接口要求 `netops.knowledge.view`，写接口要求 `netops.knowledge.manage`；文档或版本不存在返回 404 中文说明；非法目标状态、同版本对比、缺失替代版本、非法流转与乐观锁冲突分别返回 400/409 中文说明；`confirm` 缺失时版本发布/取代/回滚返回 400；响应只含引擎的文档、版本、事件与对比字段，不含凭据、真实主机或内网地址；引擎结构化错误统一翻译为中文且不泄露异常栈；测试 mock 引擎服务与用户，不访问真实数据库；`netops.knowledge.test_document_lifecycle`、`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `a8d90ee`）。新增文档 lifecycle/versions/versions-compare 与 publish/supersede/rollback 七个 action，复用引擎状态机、幂等与乐观锁，错误按状态码翻译为中文，版本写操作要求 `confirm=true` 并镜像事件墙；知识库页面新增「版本与生命周期」对话框（事件时间线、两版对比、发布/取代/回滚）。`netops.knowledge.test_document_lifecycle` 24 条、`netops.knowledge.tests` 61 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 设备硬件发现诊断（devices/{id}/hardware-diagnostic）

- [x] **设备硬件发现诊断（devices/{id}/hardware-diagnostic）** — 已完成（提交 `641adad`）。
  范围：引擎 `librenms_diagnostic_service.diagnose_librenms_hardware` 会把本设备已保存的 SNMP 硬件库存收敛成一份诊断视图：整体状态（`available`/`metadata_only`/`pending`/`no_native_hardware_data`/`unavailable`）与中文说明、采集时间线（最近发现、最近轮询、采样间隔、过期阈值）、逐来源覆盖、按「来源 + 部件类别」的分组摘要（实体/启用/在用/有值/新鲜计数与 `available`/`stale`/`unknown`/`missing` 状态），以及每条传感器的新鲜度与可信标记；上游用它回答「为什么这台设备没有硬件数据」。仓库已有传感器、采集覆盖、发现记录与风扇/电源状态摘要，但没有这个整体判定与新鲜度视图。新增 `backend/netops/inventory/hardware_diagnostic_ops.py`：用台账字段（id/主机名/平台/型号/厂商/序列号，绝不下传 IP）构造设备信息，桥接异步引擎函数，并按白名单输出，去掉原始 SNMP 值、OID 明细、绑定信息与异常栈；`DeviceViewSet` 增加 action `hardware_diagnostic`（`GET /api/netops/devices/{id}/hardware-diagnostic/`），权限 `netops.device.view`，设备不存在 404，只读、不写库、不写事件墙、不触发即时采集。前端 `NetopsHardwareSensorsDialog.vue` 增加「发现诊断」页签（状态与说明、采集时间线、分组摘要、传感器新鲜度），`frontend/src/api/modules/netops.js` 增加封装。
  验收：`GET /api/netops/devices/{id}/hardware-diagnostic/` 要求 `netops.device.view`，设备不存在返回 404，空或超长设备 ID 返回 400；响应只含白名单字段（`device_id`、`state`、`state_label`、`message`、`generated_at`、`identity`、`collection`、`capabilities`、`groups`、`sensors`、计数与 `read_only`），不含设备地址、凭据、原始 SNMP 值、OID 明细或异常栈；设备无主机名时 `identity.hostname` 为空而不是回落到 IP；无库存时状态为 `pending`/`no_native_hardware_data` 并给出中文说明，不推断健康；引擎异常按既有规则翻译为中文错误；前端在无数据时显示明确提示；测试 mock 引擎函数与台账行，不访问真实数据库、不连接设备；`netops.inventory.test_hardware_diagnostic`、`netops.inventory.test_hardware_sensors`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `641adad`）。新增 `GET /api/netops/devices/{id}/hardware-diagnostic/` 与硬件传感器对话框「发现诊断」页签：只读已保存库存，输出整体状态与中文说明、采集时间线、来源覆盖、分组摘要与逐传感器新鲜度；台账只下传白名单字段（不含 IP/凭据），响应去掉原始 SNMP 值、OID 明细与绑定信息；`netops.inventory.test_hardware_diagnostic` 14 条、`test_hardware_status` 12 条、`test_hardware_sensors` 15 条、`netops.inventory.tests` 41 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 设备硬件部件状态摘要（devices/{id}/hardware-status）

- [x] **设备硬件部件状态摘要（devices/{id}/hardware-status）** — 已完成（提交 `11e6e34`）。
  范围：引擎 `snmp_hardware_status_service.current_hardware_component_statuses` 会把风扇与电源的 SNMP 部件样本按「可信来源 + 采样新鲜度 + 质量/发现状态」收敛成 `fan_status`/`psu_status`（`ok`/`warning`/`failed`/`unknown`/`None`），上游监控详情直接把它合并进设备健康视图；仓库已有硬件传感器、采集覆盖与发现记录浏览，但没有任何接口或页面给出这两个聚合状态，运维需要逐条翻传感器自己判断。新增 `backend/netops/inventory/hardware_status_ops.py`：只读调用引擎服务，返回 `device_id`、`fan_status`、`psu_status` 与逐部件的可信样本计数（按状态分桶），并给出每个状态对应的中文说明与判定依据（哪些传感器计入、为何为空）；`DeviceViewSet` 增加 action `hardware_status`（`GET /api/netops/devices/{id}/hardware-status/`），权限 `netops.device.view`，设备不存在 404，不写库、不写事件墙、不返回凭据/地址/原始 SNMP 值。前端 `NetopsHardwareSensorsDialog.vue` 顶部增加状态摘要条（风扇/电源状态标签、计数、空状态说明），`frontend/src/api/modules/netops.js` 增加封装。
  验收：`GET /api/netops/devices/{id}/hardware-status/` 要求 `netops.device.view`，设备不存在返回 404；响应只含白名单字段（`device_id`、`fan_status`、`psu_status`、各状态计数、`has_data`、说明文案），不含凭据、设备地址、原始采样值或异常栈；无新鲜可信样本时状态为 `null` 且 `has_data=false`，不推断健康或故障；引擎异常按既有规则翻译为中文错误；前端摘要条在无数据时显示明确提示而不是「正常」；测试 mock 引擎服务，不访问真实数据库、不连接设备；`netops.inventory.test_hardware_sensors`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `11e6e34`）。新增 `GET /api/netops/devices/{id}/hardware-status/` 与硬件传感器对话框顶部状态摘要条：复用引擎可信判定汇总风扇/电源状态，附逐部件在用传感器数量与中文说明，无新鲜可信样本时返回 `null` 且 `has_data=false`、不推断健康；`netops.inventory.test_hardware_status` 12 条、`netops.inventory.test_hardware_sensors` 15 条、`netops.inventory.tests` 41 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 只读诊断编排（devices/{id}/diagnostic-plan|run|paste）

- [x] **只读诊断编排（devices/{id}/diagnostic-plan|run|paste）** — 已完成（提交 `289878b`）。
  范围：对齐上游 `POST /diagnostics/plan`、`POST /diagnostics/run` 与 `POST /diagnostics/paste`。引擎 `netops/engine/services/diagnostic_orchestrator.py` 自带诊断状态机、剧本（`unreachable`/`interface_down`/`interface_flap`/`ospf`/`bgp`/`packet_loss`/`cpu`/`memory`）与厂商命令契约，但仓库只有只读的「诊断案例」台账，没有任何生成计划、按授权步骤执行或解析粘贴输出的入口，排障时无法用统一剧本收集只读证据。新增 `backend/netops/inventory/diagnostic_ops.py`：只从 CMDB 设备台账解析厂商/平台（客户端提交的厂商、平台与步骤一律忽略），生成只读计划并标注各剧本在当前平台的可用性；执行时本地步骤走 ICMP/管理端口 TCP，CLI 步骤只调用设备已发布平台动作中的 `get_*` 只读命令，未授权步骤标记 `DIA_NOT_AUTHORIZED`，同设备 60 秒最多 6 次、进程内最多 4 个并发，超限 429；粘贴解析完全本地完成，不回显原始输出。新增 `backend/netops/inventory/diagnostic_views.py` 与四条路由（`GET /api/netops/devices/diagnostic-options/`、`POST /diagnostic-plan/`、`POST /diagnostic-run/`、`POST /diagnostic-paste/`），权限分别为 `netops.device.view`（选项/计划/粘贴）与 `netops.device.manage`（执行），执行写事件墙 `netops.device.diagnostic_run`。前端新增 `frontend/src/components/netops/NetopsDeviceDiagnosticDialog.vue` 并挂到设备详情「诊断」区，提供剧本选择、计划逐步骤勾选、执行结果（状态机结论、逐步骤证据、可能原因与后续建议）与粘贴解析页签；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`GET /api/netops/devices/diagnostic-options/`、`POST /diagnostic-plan/`、`POST /diagnostic-paste/` 要求 `netops.device.view`，`POST /diagnostic-run/` 要求 `netops.device.manage`；设备不存在返回 404；厂商与平台只从台账解析，客户端提交的 `vendor`/`platform`/`steps` 不生效；台账厂商与平台不一致、厂商不受支持或缺少可识别平台时返回 400 中文说明且不回退到其他厂商命令；未知剧本、空故障现象、超长故障现象与非法 `authorized_steps`（非整数、越界、布尔）返回 400；计划含剧本步骤、命令契约与各剧本可用性，缺少所需只读命令的剧本标记为不可用且不能生成计划；未授权步骤返回 `DIA_NOT_AUTHORIZED`，CLI 步骤缺少平台动作返回 `DIA_UNSUPPORTED`、连接失败返回 `DIA_UNREACHABLE`、认证失败返回 `DIA_SSH_AUTH_FAILED`；同设备执行超频与并发超限返回 429；粘贴解析失败返回稳定错误码且响应不含原始输出，解析成功标记 `external_call=false`；响应始终带 `read_only=true` 与 `write_operations_enabled=false`，不含原始 CLI 输出、设备地址、凭据或异常栈；测试 mock 设备台账、ICMP/TCP 探测与平台动作执行，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.inventory.test_diagnostic`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `289878b`）。新增只读诊断编排四条接口与设备详情「只读诊断」对话框，按 CMDB 台账确定厂商/平台生成剧本计划，执行时只跑勾选的本地 ICMP/TCP 与已发布 `get_*` 只读动作并做并发/频率限制，粘贴解析完全本地完成；`netops.inventory.test_diagnostic` 33 条、`netops.inventory.tests` 41 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## SNMP 内置指标目录浏览（telemetry/oid-catalog）

- [x] **SNMP 内置指标目录浏览（telemetry/oid-catalog）** — 已完成（提交 `58ba590`）。
  范围：引擎 `monitoring_oid_catalog` 内置了基线（通用接口/系统）与各厂商模块变体的 OID 指标定义，但仓库只使用其中的基线变体做编译，运维在新建模块/变体或核对 OID 时看不到内置目录，也无法判断某个内置模块是否已导入本地。新增 `backend/netops/monitoring/oid_catalog_ops.py`：只读读取 `iter_builtin_catalog()`，按搜索词（模块键、名称、厂商、平台、说明、变体键、指标名与 OID）、厂商、指标域与本地状态（`imported`/`missing`）过滤并分页，返回模块与变体摘要（指标数、walk/get 数、支持平台/型号/版本、MIB 包、变体状态），并用本地 `snmp_modules`/`snmp_module_variants` 标注是否已导入及启用状态；同时返回目录版本与汇总计数（模块、变体、启用变体、厂商、指标条目、已导入模块/变体）。模块详情返回该变体的 `walk`/`get`/`mib_sources` 与指标清单（名称、OID、类型、单位、索引、说明、枚举值），指标最多 200 条。`TelemetryViewSet` 增加 action `oid_catalog`（`GET /api/netops/telemetry/oid-catalog/`）与 `oid_catalog_detail`（`GET /api/netops/telemetry/oid-catalog/{module_key}/`），权限 `netops.monitoring.view`；只读，不写库、不连接设备、不写事件墙。前端 `/netops/snmp` 工具栏增加「内置目录」对话框：搜索/厂商/本地状态筛选、汇总统计、分页列表与模块详情（指标与 walk/get 清单）；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`GET /api/netops/telemetry/oid-catalog/` 要求 `netops.monitoring.view`；返回内置模块/变体摘要、目录版本与汇总计数；搜索可命中模块键、厂商、变体键与指标名/OID；厂商与指标域精确过滤；`local_state=imported` 只返回本地已有模块或变体，`missing` 反之，本地状态字段与实际启用状态一致；非法 `local_state` 返回 400 中文说明；分页参数容错（非法值回落到默认，页大小上限 100）；`GET /oid-catalog/{module_key}/` 模块不存在返回 404，空键返回 400；详情包含 walk/get/mib_sources 与指标 OID 清单，指标最多 200 条并标记截断；响应不包含凭据、设备地址、真实主机或异常栈；测试 mock 内置目录与数据库行，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.monitoring.test_oid_catalog`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `58ba590`）。新增内置 SNMP 指标目录浏览接口与 `/netops/snmp`「内置目录」对话框，按搜索词、厂商、指标域与本地导入状态过滤分页，并用本地模块/变体标注导入与启用状态，模块详情展示 WALK/GET 与指标 OID 清单；全程只读，不写库、不连接设备、不写事件墙；`netops.monitoring.test_oid_catalog` 20 条、`netops.monitoring.tests` 110 条、`netops.core.tests` 35 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## MAC 厂商识别（ip-locator/mac-vendor）

- [x] **MAC 厂商识别（ip-locator/mac-vendor）** — 已完成（提交 `50355a4`）。
  范围：引擎 `oui_lookup` 内置常见网络设备、终端与虚拟化厂商的 OUI 前缀表，但仓库 MAC 定位只返回地址与位置，排障时无法判断终端属于哪家厂商，也没有独立查询入口。新增 `backend/netops/network/mac_vendor_ops.py`：复用 `mac_locate_ops.normalize_mac` 归一化 MAC，按前 6 位十六进制查询引擎 OUI 表，返回 `mac`、`mac_display`、`oui`、`vendor`（截断 80 字符）与 `known`；未收录前缀返回空厂商，不猜测、不访问外部服务。MAC 定位结果增加 `vendor` 字段（受限账号无可见设备时也返回）。`IpLocatorViewSet` 增加 action `mac_vendor`（`GET /api/netops/ip-locator/mac-vendor/?mac=…`，`netops.locate.view`），空 MAC 返回 400。前端在 MAC 定位结果中展示厂商标签；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`GET /api/netops/ip-locator/mac-vendor/?mac=…` 要求 `netops.locate.view`；冒号、短横线、点分与裸 12 位十六进制均可归一化，非法 MAC 返回 400 中文说明；命中前缀返回 OUI 与厂商，未收录前缀返回空厂商且 `known=false`；MAC 定位响应始终包含 `vendor`，且不新增设备地址或凭据字段；测试 mock OUI 查询，不访问外部服务或真实数据库；`netops.network.test_mac_vendor`、`netops.network.test_mac_locate`、`netops.network.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `50355a4`）。新增 MAC 厂商查询接口与 MAC 定位厂商字段，按归一化 MAC 的前 6 位查询引擎内置 OUI 表，未收录前缀返回空厂商；页面 MAC 定位展示厂商标签；`netops.network.test_mac_vendor` 11 条、`netops.network.test_mac_locate` 20 条、`netops.network.tests` 58 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 物理资产连通性验证（assets/servers/{id}/verify）

- [x] **物理资产连通性验证（assets/servers/{id}/verify）** — 已完成（提交 `c53e1d7`）。
  范围：对齐上游 `GET /assets/{asset_id}/verify` 的连通性验证能力，并收敛为不接触凭据的探测子集。仓库服务器资产只有台账与 Web 入口，缺少排障时确认「资产管理地址与管理端口是否可达」的入口。新增 `backend/netops/inventory/asset_verify_ops.py`：从资产记录读取 `management_ip` 与 `management_port`（缺省 22），请求体不能指定目标；在发起任何网络调用前校验地址（只接受字面量 IPv4，拒绝回环/链路本地/组播/未指定/保留/云元数据地址与非 RFC1918-ULA 私有段）与端口（1–65535）；随后执行 ICMP 与管理端口 TCP 两步探测，结论以 TCP 是否可建立连接为准（ICMP 被过滤不算失败）；进程内最多 4 个并发探测、单资产 60 秒内最多 10 次，超限返回 429；不读取凭据、不尝试 SSH 登录，结果不含密码或指纹字段。`ServerAssetVerifyView` 提供 `POST /api/netops/assets/servers/{id}/verify/`（`netops.device.view`），成功/失败写事件墙，失败审计不含地址与异常栈。前端在服务器资产详情抽屉新增「连通性验证」区块：按钮触发验证并展示 ICMP/TCP 步骤结果、耗时与检查时间；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/assets/servers/{id}/verify/` 要求 `netops.device.view`；资产不存在返回 404；未配置管理 IP、非法 IP（含回环、链路本地、云元数据、非允许私有段、IPv6 与主机名）与非法端口返回 400 中文说明且不发起探测；合法 RFC1918/ULA 地址可验证；TCP 可达时 `success=true`、不可达时 `success=false` 并返回步骤明细；并发或频率超限返回 429；响应不含凭据、密码、指纹与异常栈；测试 mock 资产查询与 ICMP/TCP 探测，不访问真实数据库、不发起真实网络请求、不写入密钥或真实主机；`netops.inventory.test_asset_verify`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `c53e1d7`）。新增物理资产连通性验证接口与服务器详情「连通性验证」区块，按资产记录的管理地址做 ICMP + 管理端口 TCP 探测，目标在调用前校验并限制并发与频率，不接触凭据也不尝试 SSH 登录；`netops.inventory.test_asset_verify` 16 条、`netops.inventory.tests` 41 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## SNMP 采集计划编译自检（collection-plans/{id}/compile-test）

- [x] **SNMP 采集计划编译自检（collection-plans/{id}/compile-test）** — 已完成（提交 `db7011e`）。
  范围：对齐上游 `POST /collection-plans/{plan_id}/compile-test`。采集计划保存时会校验模块/变体与采集周期，但目录后续可能被改动（模块停用、变体退回 DRAFT、OID 定义被删除），此时计划仍能打开，只在真正编译时才失败，排障时无法一次看清全部问题。新增 `backend/netops/monitoring/plan_compile_test.py`：读取已保存计划，按当前启用目录（`snmp_modules`/`snmp_module_variants` 的 `enabled = 1`）逐条目校验模块与变体是否存在、变体是否达到 `TESTED`/`PUBLISHED`、`interval`/`scrape_timeout` 是否合法且超时小于间隔，并调用引擎 `render_exporter_modules` 收集编译错误；问题以 `code` + 中文说明返回（去重、最多 100 条），附逐条目明细（最多 50 条）、可编译模块数与启用目录计数；只读，不写库、不写事件墙、不连接设备，设备覆盖范围仍由计划预览负责。`TelemetryViewSet` 增加 action `compile_test_plan`（`POST /api/netops/telemetry/collection-plans/{plan_id}/compile-test/`，`netops.monitoring.view`）。前端在 `/netops/snmp` 采集计划行增加「编译自检」按钮与结果对话框：展示通过/问题概览、问题码列表与逐条目校验明细；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/telemetry/collection-plans/{plan_id}/compile-test/` 要求 `netops.monitoring.view`；计划不存在返回 404；无模块计划返回 `PLAN_HAS_NO_MODULES`；模块或变体被停用/删除返回对应问题码；变体非 TESTED/PUBLISHED 返回 `MODULE_VARIANT_NOT_PUBLISHED`；周期非法、超时大于等于间隔分别返回 `INTERVAL_INVALID`/`TIMEOUT_INVALID`；引擎编译错误写入 `COMPILE_ERROR`；问题去重且最多 100 条、明细最多 50 条；响应不包含凭据、设备地址或异常栈；测试 mock 计划读取与引擎编译，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.monitoring.test_plan_compile_test`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `db7011e`）。新增采集计划编译自检接口与计划行「编译自检」对话框，按当前启用目录一次性列出模块/变体缺失、状态未达发布、周期与超时非法及引擎编译错误，附逐条目明细与启用目录计数；自检只读，不写库、不写事件墙、不连接设备；`netops.monitoring.test_plan_compile_test` 17 条、`netops.monitoring.tests` 110 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 设备 LibreNMS 固定规则探测（devices/{id}/librenms-rule-probe）

- [x] **设备 LibreNMS 固定规则探测（devices/{id}/librenms-rule-probe）** — 已完成（提交 `72586f4`）。
  范围：对齐上游 `backend/api/devices.py` 的 `POST /platform-registry/snmp-librenms-rule-test`。上游已淘汰自定义 OID 采集，只保留「按固定 LibreNMS 规则对单台受管设备做一次只读探测」；仓库有硬件传感器/覆盖状态的持久化浏览，但没有主动探测入口，排障时无法确认设备能否被规则识别、能发现哪些传感器以及规则来源。新增 `backend/netops/inventory/librenms_probe_ops.py`：只接受受管设备 ID（长度 ≤128，空与超长返回 400），按 `devices` 读取设备身份后调用引擎 `inspect_librenms_hardware_rules`（异步走 `_run_async` 桥接）；规则须通过 `verify_bundled_rule`、传感器须通过 `is_trusted_hardware_sensor`，未通过的规则置空、未受信传感器丢弃；结果按白名单裁剪（状态、消息、sysName/sysdescr/model、规则 OS/厂商/平台/来源文件/提交号、类别结果 ≤30、传感器 ≤100），不返回设备地址、团体名与原始 SNMP 响应。`DeviceViewSet` 增加 action `librenms_rule_probe`（`POST /api/netops/devices/{id}/librenms-rule-probe/`，`netops.device.view`），成功/失败分别写审计事件。前端在设备详情「诊断」区增加「规则探测」按钮与结果对话框：展示探测状态、规则来源、类别结果与传感器摘要；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/devices/{id}/librenms-rule-probe/` 要求 `netops.device.view`；请求只接受受管设备 ID，设备不存在返回 404；规则未通过来源校验时 `success=false` 且不返回规则；未受信传感器不返回；传感器最多 100 条、类别最多 30 条并标记截断；响应不含设备地址、凭据、团体名与原始 SNMP 响应；引擎异常沿用统一映射且审计不泄露异常栈；测试 mock 引擎探测与来源校验，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.inventory.test_librenms_probe`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `72586f4`）。新增设备 LibreNMS 固定规则探测接口与详情「规则探测」对话框，规则与传感器均做来源校验，结果按白名单裁剪且不含设备地址与原始响应；`netops.inventory.test_librenms_probe` 11 条、`netops.inventory.tests` 41 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置模板任务草稿按草稿下发（config-templates/task-drafts/{id}/push）

- [x] **配置模板任务草稿按草稿下发（config-templates/task-drafts/{id}/push）** — 已完成（提交 `3e55fce`）。
  范围：补齐「草稿生成后无法进入执行」的链路。任务草稿已能创建、浏览与删除，但草稿固化的参数与渲染结果只能查看，不能直接用于下发；模板页的直接下发又要求重新选择模板、重新填写参数，草稿等于死数据。新增 `backend/netops/config/template_draft_ops.py` 的 `push_draft`：读取草稿脱敏参数，校验模板当前版本与草稿记录版本一致（不一致返回 400 要求重新生成草稿），再用草稿参数重新渲染并复用 `push_service.push_template`，沿用已发布模板、敏感参数拒绝、单次 ≤20 台、`confirm=true`、保存/备份/回滚与平台命令等既有规则；请求体中的 `parameters` 一律忽略，不能覆盖草稿参数。`ConfigTemplateViewSet` 增加 action `task_draft_push`（`POST /task-drafts/{id}/push/`，`netops.job.manage`），成功写审计事件（设备数、成功/失败数、是否保存），失败写失败审计并沿用统一异常映射。前端在任务草稿详情对话框增加「按草稿下发」按钮（管理权限且草稿为 `draft` 状态时显示）：搜索并多选设备（≤20）、设置保存/备份/回滚，二次确认后下发，对话框展示逐台状态、保存结果与错误摘要；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/config-templates/task-drafts/{id}/push/` 要求 `netops.job.manage`；草稿不存在返回 404；模板版本与草稿不一致返回 400 中文说明且不下发；请求体 `parameters` 不能覆盖草稿参数；下发沿用 `push_service` 的发布状态、敏感参数、设备数量与确认校验，未确认返回 400；成功返回逐台结果并写审计事件，失败写失败审计且不泄露凭据或异常栈；测试 mock 模板读取、草稿读取与下发服务，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.config.test_template_draft_push`、`netops.config.test_template_draft_detail`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `3e55fce`）。新增按草稿下发接口与详情「按草稿下发」对话框，用草稿参数重新渲染并复用直接下发规则，模板版本变化时拒绝下发，请求体参数不能覆盖草稿参数；`netops.config.test_template_draft_push` 10 条、`netops.config.test_template_draft_detail` 18 条、`netops.config.test_template_draft` 11 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置模板任务草稿浏览与删除（config-templates/task-drafts）

- [x] **配置模板任务草稿浏览与删除（config-templates/task-drafts）** — 已完成（提交 `82f2a00`）。
  范围：补齐上一轮「配置模板生成任务草稿」留下的缺口（`docs/维护记录.md` 已登记为遗留项）。仓库能创建任务草稿并返回 `redirect_path`，但草稿只能写不能查：管理员无法确认草稿是否生成、内容是否正确，也无法清理误生成的草稿，任务中心拿到的 `template_draft` 参数没有对应读取入口。新增 `backend/netops/config/template_draft_ops.py` 的 `list_drafts`（按状态、模板、创建人过滤，分页，按创建时间倒序，联表带出模板名称与厂商）、`get_draft`（返回脱敏参数、脱敏渲染结果与校验摘要）、`delete_draft`（仅允许删除 `draft` 状态草稿，其余状态返回冲突说明；不存在返回 404）。`ConfigTemplateViewSet` 的 `task_draft` action 改为同时接受 `GET`（列表，`netops.job.view`）与 `POST`（原有创建逻辑，分支内自行校验 `netops.job.manage`），新增 `task_draft_detail`（`GET/DELETE /task-drafts/{id}/`，读取 `netops.job.view`、删除 `netops.job.manage`），删除写审计事件。前端在模板中心工具栏增加「任务草稿」按钮（按 `netops.job.view` 显示）：对话框按状态筛选、分页浏览草稿，点击查看详情（参数、渲染结果、校验告警与错误），管理权限下可删除草稿；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`GET /api/netops/config-templates/task-drafts/` 要求 `netops.job.view`，按状态/模板/创建人过滤并分页，返回白名单字段与渲染摘要；`GET /task-drafts/{id}/` 返回脱敏参数与渲染结果，不存在返回 404；`DELETE /task-drafts/{id}/` 要求 `netops.job.manage`，非 `draft` 状态拒绝删除，成功删除并提交事务、写审计事件；`POST` 创建仍要求 `netops.job.manage`，原有校验、脱敏与审计行为不变；列表与详情不返回渲染记录、凭据或异常原文；测试 mock 数据库连接，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.config.test_template_draft_detail`、`netops.config.test_template_draft`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `82f2a00`）。新增任务草稿列表、详情与删除接口及模板中心「任务草稿」对话框，草稿可筛选分页浏览、查看脱敏细节并清理，删除仅限 `draft` 状态；`netops.config.test_template_draft_detail` 18 条、`netops.config.test_template_draft` 11 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## Telemetry 订阅模拟推送验证（telemetry/{id}/simulate）

- [x] **Telemetry 订阅模拟推送验证（telemetry/{id}/simulate）** — 已完成（提交 `f2e07f0`）。
  范围：对齐上游 `backend/api/telemetry.py` 的 `POST /subscriptions/{subscription_id}/simulate`。仓库已能维护 Telemetry 模板、订阅与采集器，但订阅是否真的能收数、协议档案的 wire frame 能否被解码归一化，只能等设备真实推送或依赖外部采集环境，排障时没有主动验证手段。新增 `backend/netops/monitoring/telemetry_simulate_ops.py`：调用引擎 `simulate_subscription_push`，按订阅绑定的协议档案（华为 serviceArgs、H3C v3、H3C v2 DialoutMsg）构造官方 wire frame，走完整解码与归一化链路，并回写订阅运行态；接口只返回安全摘要（订阅、设备标识、厂商、协议档案、wire 格式、模拟路径、逐帧 `sensor_path`/`wire_bytes`/`sample_count`、活动序列数、采样率、是否写入指标库、运行态），**不返回**归一化后的原始样本行与指标库地址，避免泄露内网地址与大批量数据。`TelemetryViewSet` 增加 action `simulate`（`POST /api/netops/telemetry/{id}/simulate/`，`netops.monitoring.manage`），成功写审计事件、失败写失败审计并沿用统一异常映射（订阅不存在 404）。前端在订阅列表操作列增加「模拟推送」按钮（仅管理权限显示），执行后弹出结果对话框展示 wire 格式、模拟路径、逐帧解码摘要、活动序列数与采样率，并提示是否已写入指标库；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/telemetry/{id}/simulate/` 要求 `netops.monitoring.manage`；订阅不存在返回 404；成功响应只包含白名单摘要字段，不包含 `normalized_samples`、`vm_import_url`、凭据或异常原文；引擎异常沿用统一映射，不泄露内部异常栈；成功与失败分别写审计事件；测试 mock 引擎 `simulate_subscription_push`，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.monitoring.test_telemetry_simulate`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `f2e07f0`）。新增 Telemetry 订阅模拟推送接口与订阅列表「模拟推送」按钮，按协议档案构造官方 wire frame 并返回白名单摘要，不返回原始样本行与指标库地址；`netops.monitoring.test_telemetry_simulate` 12 条、`netops.monitoring.tests` 110 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置模板生成任务草稿（config-templates/task-drafts）

- [x] **配置模板生成任务草稿（config-templates/task-drafts）** — 已完成（提交 `2f84332`）。
  范围：对齐上游 `backend/api/config_templates.py` 的 `POST /automation/tasks/from-template`。仓库模板只能渲染预览或直接下发，缺少「把已校验的渲染结果固化成任务草稿、再进入任务中心」的中间步骤。新增 `backend/netops/config/template_draft_ops.py`：读取模板与变量定义，用请求参数与选项调用引擎渲染；渲染失败或参数校验不通过返回 400 且不写库；通过后写入 `config_template_task_drafts`（模板版本、参数方案、脱敏参数、脱敏渲染结果、行数/命令数/变量摘要、风险级别、校验结果），返回草稿 ID、状态与 `redirect_path`。`ConfigTemplateViewSet` 增加 action `task_draft`（`POST task-drafts/`，`netops.job.manage`），写审计事件。前端在模板「渲染预览」对话框渲染成功后增加「生成任务草稿」按钮（按 `netops.job.manage` 显示），提交当前参数与参数方案；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/config-templates/task-drafts/` 要求 `netops.job.manage`；`template_id` 为空、`parameters`/`options` 非对象返回 400 中文说明；模板不存在返回 404；渲染失败返回 400 且不写入草稿、不提交事务；成功时写入 `config_template_task_drafts` 并提交，参数与渲染结果中的敏感值已脱敏，返回 `status=draft` 与 `redirect_path`；草稿不选择设备、不审批、不下发、不写渲染历史；响应与审计不包含凭据、真实主机或原始异常；测试 mock 数据库连接、模板读取与渲染引擎，不访问真实数据库、不连接设备、不写入密钥；`netops.config.test_template_draft`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `2f84332`）。新增配置模板转任务草稿接口与渲染对话框「生成任务草稿」按钮，渲染通过后脱敏写入草稿并返回任务中心跳转路径；`netops.config.test_template_draft` 11 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置 Diff 合规扫描（config-diff/compliance/scan）

- [x] **配置 Diff 合规扫描（config-diff/compliance/scan）** — 已完成（提交 `11bd20f`）。
  范围：对齐上游 `backend/api/config_diff_analysis.py` 的 `POST /config-diff/compliance/scan`。仓库已能维护 `config_compliance_rules`，但只能在单次 Diff 里看到当前快照的合规结果，无法对一批设备统一扫描并留存结果。新增 `backend/netops/config/compliance_scan_ops.py`：按 `device_ids`（≤500，空表示全部、最多取 500 台）读取设备，逐台取最新一份有效运行配置快照（排除 `invalid`/`corrupt`），用启用中的合规规则调用引擎 `evaluate_compliance`，把合规数、不合规数、合规率与命中明细写入 `config_compliance_scan_results`；无有效快照返回 `no_valid_snapshot`，快照读取或解析失败返回 `error` 且不泄露异常文本。`ConfigDiffViewSet` 增加 action `compliance_scan`（`POST compliance/scan/`，`netops.config.manage`），写审计事件。前端在配置 Diff「风险与合规」页签增加「合规扫描」按钮：可多选设备（留空扫描全部），展示逐台状态、合规数/不合规数与合规率，并提示未能扫描的设备；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/config-diff/compliance/scan/` 要求 `netops.config.manage`；`device_ids` 非数组或超过 500 台返回 400 中文说明；只使用 `enabled=1` 的规则；每台设备只取最新有效运行配置快照并按设备顺序返回结果；无快照返回 `no_valid_snapshot`，读取失败返回 `error` 且响应不含原始异常；扫描结果写入 `config_compliance_scan_results` 并提交事务，返回 `items`、`total` 与 `completed`；响应与审计不包含凭据、配置原文或真实主机；测试 mock 数据库连接、快照读取与引擎评估，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.config.test_compliance_scan`、`netops.config.test_compliance_rules`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `11bd20f`）。新增配置 Diff 合规扫描接口与「合规扫描」对话框，按设备最新有效运行快照评估启用规则并写入扫描结果；`netops.config.test_compliance_scan` 12 条、`netops.config.test_compliance_rules` 23 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 从配置搜索生成合规规则（config-search/compliance-rules）

- [x] **从配置搜索生成合规规则（config-search/compliance-rules）** — 已完成（提交 `86230d3`）。
  范围：对齐上游 `backend/api/config_search.py` 的 `POST /configs/search/compliance-rules`。仓库已能在线检索配置并维护 Diff 合规规则，但检索到的配置片段无法一键固化成规则，管理员只能手工抄写匹配内容。新增 `backend/netops/config/compliance_rule_ops.py` 的 `create_from_search`：校验查询条件（1–512 字符）、按 `search_service.validate_options` 规范搜索类型并要求作用域固定 `LATEST_VALID_RUNNING`；`search_type=REGEX` 时原样作为正则，其余类型用 `re.escape` 转成字面量正则，再复用 `save_rule` 写入 `config_compliance_rules`（名称、说明、整改建议、类型、级别、最少次数、`scope` 仍走统一校验），返回规则 ID、类型与实际写入的正则。`ConfigSearchViewSet` 增加 action `compliance_rule_from_search`（`POST compliance-rules/`，`netops.config.manage`），写审计事件。前端在配置搜索工具栏增加「生成规则」按钮（仅 `netops.config.manage` 可用），按当前查询预填匹配内容，填写名称、类型、级别、说明与整改建议后保存；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/config-search/compliance-rules/` 要求 `netops.config.manage`；查询条件为空或超长返回 400 中文说明；`search_type` 非法返回 400；非 `REGEX` 查询写入的是转义后的字面量正则（特殊字符不再有正则语义），`REGEX` 查询原样写入；规则名称/类型/级别/最少次数仍按既有校验返回 400；成功后规则出现在 `GET /api/netops/config-diff/compliance/rules/`；响应与审计不包含凭据、敏感原文或原始异常；测试 mock 数据库连接与搜索选项校验，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.config.test_search_compliance_rule`、`netops.config.test_compliance_rules`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `86230d3`）。新增从配置搜索生成合规规则接口与「生成规则」对话框，非 REGEX 查询按字面量转义后写入，规则可直接参与配置 Diff 合规检查；`netops.config.test_search_compliance_rule` 11 条、`netops.config.test_compliance_rules` 23 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置 Diff 合规规则管理（config-diff/compliance/rules）

- [x] **配置 Diff 合规规则管理（config-diff/compliance/rules）** — 已完成（提交 `35dbc00`）。
  范围：对齐上游 `backend/api/config_diff_analysis.py` 的 `GET/POST /config-diff/compliance/rules` 与 `PUT/DELETE /config-diff/compliance/rules/{rule_id}`。仓库的配置 Diff 会读取 `config_compliance_rules` 参与合规检查，但没有任何接口或页面可以查看、新增、修改或停用这些规则，规则只能靠直接改库。新增 `backend/netops/config/compliance_rule_ops.py`：`list_rules` 按级别与名称排序列出规则（脱敏投影，`scope_json` 解析为 `scope`，`enabled` 转布尔）；`save_rule` 创建或更新规则（名称 ≤160、匹配内容 ≤2000、`rule_type` 限 `require`/`forbid`、`minimum_count` 1–1000、级别限 `critical`/`high`/`medium`/`low`/`info`、`scope` 必须为对象、描述与整改建议 ≤2000）；`delete_rule` 删除指定规则。`ConfigDiffViewSet` 增加 `compliance_rules`（`GET/POST compliance/rules/`，读 `netops.config.view`、写 `netops.config.manage`）与 `compliance_rule`（`PUT/DELETE compliance/rules/{rule_id}/`，`netops.config.manage`），写操作记录审计事件。前端在配置 Diff「风险与合规」页签增加「规则管理」对话框：列出规则、启停状态、新增/编辑/删除，只有 `netops.config.manage` 显示写操作；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`GET /api/netops/config-diff/compliance/rules/` 要求 `netops.config.view`，返回白名单字段与 `enabled` 布尔值；`POST`/`PUT`/`DELETE` 要求 `netops.config.manage`；名称为空或超长、匹配内容为空、超长或不是合法正则、`rule_type`/`severity` 非法、`minimum_count` 越界、`scope` 非对象均返回 400 中文说明；更新或删除不存在的规则返回 404；创建成功后写入 `config_compliance_rules` 并提交事务；响应与审计不包含原始异常、凭据或真实主机；测试 mock 数据库连接，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.config.test_compliance_rules`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `35dbc00`）。新增配置 Diff 合规规则列表、新增、更新与删除接口及「规则管理」对话框，规则参与配置 Diff 合规检查，正则非法在保存前拦截；`netops.config.test_compliance_rules` 23 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置搜索结果导出（config-search/export）

- [x] **配置搜索结果导出（config-search/export）** — 已完成（提交 `3f49ba8`）。
  范围：对齐上游 `backend/api/config_search.py` 的 `POST /configs/search/export?format=csv|xlsx|json|markdown`。仓库配置搜索只能在线浏览，命中结果不能带走做评审或留档。新增 `backend/netops/config/search_service.py` 的 `export_search`：沿用查询校验（搜索类型/作用域、正则仅管理员、`filters` 必须为对象、查询条件非空），以固定 `page=1`、`page_size=100`、`include_sensitive=false` 调引擎搜索，再按格式生成 CSV（UTF-8 BOM）、JSON、Markdown 或 XLSX 文件；文件名带时间戳，CSV/XLSX 逐条展开设备的命中行（设备、地址、厂商、平台、站点、快照、对象、原因、行号、内容），Markdown 按设备分节列出命中行。`ConfigSearchViewSet` 增加 action `export`（`POST export/`，`netops.config.view`）。前端在配置搜索工具栏增加「导出结果」下拉（CSV / JSON / Markdown / Excel），按当前查询条件、筛选与上下文行数下载文件；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/config-search/export/` 要求 `netops.config.view`；`format` 不受支持返回 400 中文说明；查询条件为空、`filters` 非对象返回 400；非管理员 `REGEX` 返回 403；导出固定单页 100 条且 `include_sensitive=false`；四种格式均返回带时间戳文件名的附件与对应 Content-Type，CSV 带 UTF-8 BOM，XLSX 可被 openpyxl 读取；导出内容不含凭据、敏感原文或原始异常；测试 mock 搜索引擎，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.config.test_search_export`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。


  结果：已完成（提交 `3f49ba8`）。新增配置搜索结果导出接口与「导出结果」下拉，支持 CSV / JSON / Markdown / Excel，固定单页 100 台设备且不含敏感原文；`netops.config.test_search_export` 11 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置搜索关联信息（config-search/associations）

- [x] **配置搜索关联信息（config-search/associations）** — 已完成（提交 `b0a8ccc`）。
  范围：对齐上游 `backend/api/config_search.py` 的 `GET /configs/search/associations`。仓库已有跨设备配置检索与单设备命中明细，但无法从命中设备继续查看「这个设备在拓扑上连了谁、它的地址台账在哪」。新增 `backend/netops/config/search_service.py` 的 `associations`：按 `address` 查询 `ip_addresses`（联 `prefixes` 返回前缀、前缀名称与站点），按 `device_id` 查询 `topology_links` 的源/目标链路；IPAM 最多 50 条、拓扑最多 100 条，按更新时间/置信度倒序。返回只做白名单投影（地址、主机名、设备、接口、状态、描述、前缀与站点；链路 ID、两端设备/主机名/端口、置信度、状态、最后发现时间、链路类型），不返回租户、MAC、凭据或内部元数据。`ConfigSearchViewSet` 增加只读 action `associations`（`GET associations/`，`netops.config.view`）。前端在搜索结果操作列增加「关联信息」按钮：按设备 ID 打开对话框，分「IPAM 地址」「拓扑链路」两张表展示，空态明确；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`GET /api/netops/config-search/associations/` 要求 `netops.config.view`；两个参数都为空时返回 `ipam=[]` 与 `topology=[]`；`address` 超过 128 字符或 `device_id` 超过 120 字符返回 400 中文说明；IPAM 最多 50 条、拓扑最多 100 条且 SQL 带 `ORDER BY` 与 `LIMIT`；响应只包含白名单字段，不含租户、MAC、凭据、原始 metadata_json 或异常堆栈；测试 mock 数据库连接，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.config.test_search_associations`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。


  结果：已完成（提交 `b0a8ccc`）。新增配置搜索关联信息接口与「关联信息」对话框，只读返回设备拓扑链路与地址台账，白名单投影且参数超长返回 400；`netops.config.test_search_associations` 10 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 单设备配置搜索命中明细（config-search/devices/matches）

- [x] **单设备配置搜索命中明细（config-search/devices/matches）** — 已完成（提交 `4e1f187`）。
  范围：对齐上游 `backend/api/config_search.py` 的 `GET /configs/search/devices/{device_id}/matches`。仓库的跨设备搜索结果按设备聚合，展开只能看到当前分页返回的命中，缺少「锁定一台设备、按历史快照查看其全部命中」的入口。新增 `backend/netops/config/search_service.py` 的 `device_matches`：校验设备 ID 与查询条件（1–512 字符），复用引擎 `search_configurations` 并把 `filters.device_ids` 固定为该设备，默认作用域 `HISTORY`、上下文 3 行、每页 20 条（页大小 1–100）；正则搜索仍仅管理员可用，敏感原文强制关闭。`ConfigSearchViewSet` 增加只读 action `device_matches`（`GET devices/{device_id}/matches/`，`netops.config.view`）。前端在配置搜索结果操作列增加「设备命中明细」按钮：以当前查询条件打开对话框，展示该设备的命中行、对象类型、匹配原因与上下文，无命中时给出空态；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`GET /api/netops/config-search/devices/{device_id}/matches/` 要求 `netops.config.view`；缺少设备 ID 或查询条件返回 400 中文说明，查询条件超长返回 400，非法分页参数返回 400；默认 `scope=HISTORY`、`page=1`、`page_size=20`、`context_lines=3`，`page_size` 收敛在 1–100；请求固定带 `filters.device_ids=[device_id]` 且 `include_sensitive=false`；非管理员使用 `REGEX` 返回 403；测试 mock 搜索引擎，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.config.test_device_matches`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。


  结果：已完成（提交 `4e1f187`）。新增单设备命中明细接口与搜索结果「命中明细」对话框，固定按目标设备与历史快照检索并强制关闭敏感原文，正则仅管理员；`netops.config.test_device_matches` 9 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置搜索索引任务浏览（config-search/index-jobs）

- [x] **配置搜索索引任务浏览（config-search/index-jobs）** — 已完成（提交 `0b16171`）。
  范围：对齐上游 `backend/api/config_search.py` 的 `GET /configs/search/index/jobs`。仓库重建索引时已把任务写入 `config_search_index_jobs`（状态、作用域、请求人、总/完成/失败条数与起止时间），但没有读取入口，无法判断上一次重建是成功、失败还是仍在执行。新增 `backend/netops/config/search_service.py` 的 `list_index_jobs`：按创建时间倒序读取最多 100 条，白名单投影任务 ID、作用域类型与值、解析器版本、状态、总/完成/失败条数、请求人、创建/开始/完成时间与截断后的错误摘要，不返回内部租户或原始异常堆栈；`limit` 非整数或越界返回 400 中文说明（1–100）。`ConfigSearchViewSet` 增加只读 action `index_jobs`（`GET index/jobs/`，`netops.config.manage`，与上游 `configuration/update` 对齐）。前端在配置搜索页工具栏增加「索引任务」按钮（仅管理员可见），对话框按状态标签展示最近任务的处理进度、作用域、请求人与错误摘要，支持刷新；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`GET /api/netops/config-search/index/jobs/` 要求 `netops.config.manage`，只读账号 403；`limit` 缺省 20、非整数返回 400，超过 100 自动收敛为 100；返回按创建时间倒序并按白名单投影，错误摘要截断且不返回堆栈、凭据或内部地址；空表返回 `items=[]` 与 `total=0`；测试 mock 数据库连接，不访问真实数据库、不写入密钥或真实主机；`netops.config.test_search_index_jobs`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。


  结果：已完成（提交 `0b16171`）。新增索引任务只读接口与搜索页「索引任务」对话框，按创建时间倒序展示作用域、状态、处理进度、请求人与截断后的错误摘要，`limit` 收敛在 1–100；`netops.config.test_search_index_jobs` 11 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置模板参数方案导入导出（config-templates/parameter-profiles/import-export）

- [x] **配置模板参数方案导入导出（config-templates/parameter-profiles/import-export）** — 已完成（提交 `572bdd6`）。
  范围：对齐上游 `backend/api/config_templates.py` 的 `GET /config-templates/{template_id}/parameter-profiles/{profile_id}/export` 与 `POST /config-templates/{template_id}/parameter-profiles/import`。仓库已有模板参数方案的列出、保存、更新、删除与渲染统计，但方案只能手工填写，跨模板或跨环境复用需要重新录入。新增 `backend/netops/config/template_profile_ops.py` 的导出与导入：导出按「共享范围或本人创建」校验可见性，返回 `format=nexora-template-profile`、格式版本、导出时间与方案名称/说明/模板版本/参数值/参数来源，不导出记录 ID、创建人与内部时间戳；导入校验格式标记与内容，参数值仍按模板变量定义走引擎校验与敏感值脱敏，范围强制为 `private`、默认方案强制为 `false`，同名方案自动追加「（导入）」后缀去重。`ConfigTemplateViewSet` 增加 `export_parameter_profile`（GET，`netops.config.view`，返回 JSON 附件）与 `import_parameter_profile`（POST，`netops.config.manage`，镜像事件墙 `netops.config.template.profile.import`）。前端在渲染对话框参数方案区域增加「导出方案」「导入方案」按钮：导出下载 JSON 文件，导入读取 JSON 后确认并刷新方案列表；`frontend/src/api/modules/netops.js` 增加封装。
  验收：导出仅返回共享方案或本人方案，其他方案返回 404 中文说明；导出文件含格式标记、格式版本与白名单字段，不含记录 ID、创建人、租户或内部路径。导入要求 `netops.config.manage`；格式标记不支持、缺少方案内容、缺少参数值返回 400 中文说明；导入后方案范围恒为 `private` 且非默认，同名方案自动改名；非法参数返回 400 且不落库；成功后返回新方案 ID 与名称并镜像事件墙；测试 mock 数据库与模板校验，不访问真实数据库、不写入密钥或真实主机；`netops.config.test_template_profiles`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。


  结果：已完成（提交 `572bdd6`）。新增参数方案 JSON 导出与导入接口，导出只含白名单字段且仅共享或本人方案可见，导入固定私有/非默认并自动改名；渲染对话框增加导出/导入按钮，同时修复参数方案写路由与导入路径的匹配冲突。`netops.config.test_template_profiles` 41 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置漂移回滚预览（config-drift/rollback-preview）

- [x] **配置漂移回滚预览（config-drift/rollback-preview）** — 已完成（提交 `b3b83cf`）。
  范围：对齐上游 `backend/api/config_drift.py` 的 `POST /config-drift/rollback-preview`。仓库已有漂移扫描、设备差异、快照列表与基线设置，但缺少「把目标快照转为回滚命令前的风险预览」：无法在真正下发前看到命令行、阻断项、完整性校验与高风险命令。新增 `backend/netops/config/rollback_preview_ops.py`：校验设备与快照 ID、快照属于该设备、设备存在，读取目标快照与设备最新快照内容；`selected_lines` 为空时返回全量配置行并强制 `executable=false`，提示必须走厂商恢复驱动、审批工单与恢复保护；指定行号时按「当前 → 目标快照」的差异选出重放的 `add` 行。每份预览都附带阻断项（快照未通过 SHA-256 完整性校验、缺少备用管理地址、设备不在线）、`snapshot_hash` 与 `integrity_status`，并用本地命令守卫扫描命令：清空启动配置、恢复出厂、格式化等命中即 `block`，重启、接口启停、控制面/账号/管理通道变更标记为需审批，返回逐行中文原因与 `max_risk`。`ConfigDriftViewSet` 增加只读 action `rollback_preview`（`POST rollback-preview/`，`netops.config.view`），不写库、不写事件墙、不连接设备。前端在漂移详情抽屉增加「回滚预览」按钮与对话框：可选填回滚行号或留空查看全量，展示阻断项、守卫结论与命令列表；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/config-drift/rollback-preview/` 要求 `netops.config.view`；缺设备/快照 ID 返回 400，快照不存在或设备不存在返回 404，快照不属于该设备返回 400，快照内容不可读返回 400 中文说明；`selected_lines` 非正整数数组返回 400；全量模式返回 `mode=full`、`executable=false` 与恢复要求标记，选择行模式只返回命中的 add 行且 `executable` 受阻断项与守卫共同约束；`write erase`、`erase startup-config`、`format` 等命令 `guard.blocked=true`，`reload`、`shutdown`、`aaa/ssh` 等标记为 `require_approval`；响应不含凭据、管理密码、设备真实地址或原始存储路径；测试 mock 快照内容读取与数据库连接，不访问真实数据库、不连接设备、不执行任何命令；`netops.config.test_rollback_preview`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `b3b83cf`）。新增只读回滚预览接口与漂移详情「回滚预览」对话框：全量模式固定不可直接执行，按行模式按差异新增行生成候选命令，并给出完整性/在线状态阻断项与命令级风险命中；`netops.config.test_rollback_preview` 26 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 设备标签批量绑定（tags/devices/batch）

- [x] **设备标签批量绑定（tags/devices/batch）** — 已完成（提交 `b6ca257`）。
  范围：对齐上游 `backend/api/tags.py` 的 `POST /tags/devices/batch`。仓库已有标签目录、按标签查设备、设备详情单台全量设置标签，但没有把一组标签批量追加到多台设备的入口。新增 `backend/netops/inventory/tag_ops.py` 的批量校验与执行：`device_ids` 与 `tag_ids` 必须是数组，去重后设备 1–200 台、标签 1–50 个，单个 ID 不超过 128 字符；先校验标签存在且已启用、设备存在，再按标签的 `exclusive_group` 预检互斥冲突，避免引擎逐条写入后才发现冲突导致部分成功；通过后调用引擎 `tag_service.batch_set_device_tags` 追加标签（不覆盖已有标签），返回新增绑定数、设备数与标签数。`TagViewSet` 增加 `batch_devices` action（`POST devices/batch/`，`netops.tag.manage`），成功镜像 `netops.tag.batch_assign`，失败写 `mirror_failure`，错误统一翻译为中文 400。前端在「标签目录」工具栏增加「批量打标签」对话框：选择标签（多选）与设备（远程搜索多选，最多 200 台），提示只追加不覆盖，提交后刷新目录与统计；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/tags/devices/batch/` 要求 `netops.tag.manage`，只读账号 403；`device_ids`/`tag_ids` 缺失、非数组、为空、超限或 ID 超长返回 400 中文说明；标签不存在或已停用返回 400，设备不存在返回 400 并列出缺失数量；与设备已有互斥标签冲突返回 400 且不写入任何绑定；成功返回 `assigned`、`device_count`、`tag_count`，重复绑定不重复计数；响应不含设备凭据、标签内部审计字段或引擎原始异常；测试 mock 引擎批量写入与数据库连接，不访问真实数据库、不写入密钥或真实主机；`netops.inventory.test_tag_batch`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `b6ca257`）。新增设备标签批量绑定接口与「批量打标签」对话框，写入前校验标签/设备并预检互斥冲突；`netops.inventory.test_tag_batch` 11 条、`netops.inventory.tests` 41 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## CMDB 接口批量采集同步（cmdb/interfaces/sync）

- [x] **CMDB 接口批量采集同步（cmdb/interfaces/sync）** — 已完成（提交 `c91e4e2`）。
  范围：对齐上游 `backend/api/cmdb.py` 的 `POST /cmdb/interfaces/sync`（202）与 `GET /cmdb/interfaces/sync/{job_id}`。仓库已有单设备「刷新接口清单/状态」与作业中心的 `interface_collection` 作业类型，但 CMDB 页缺少「一次同步全部在线网络设备接口」的入口，也没有复用执行中任务与查看设备级进度的接口。新增 `backend/netops/network/interface_sync_ops.py`：先查同类型 `queued/running/failed/timeout` 作业，存在则直接返回该任务并标记 `reused`；否则查询 `status='online'` 的设备并复用引擎 `is_online_network_device_for_interface_collection` 排除服务器与非网络资产，没有可采集设备返回 409 中文说明；创建 `interface_collection` 作业（步骤 `collect_interface_status`、`cmdb_cli_snapshot_v1` 采集器、`cmdb_cli_only` 与站点/厂商并发收敛、超时 180 秒、不重试），交由后台 worker 领取，不在请求内直连设备。任务详情按 `job_service.get_job` 读取，校验 `job_type`，返回任务进度、目标状态计数与设备级目标（主机名、状态、开始/结束时间、失败原因）白名单投影，`targets_truncated` 标识截断；不返回 `scope_json`、凭据或引擎原始事件。`network/views.py` 新增 `CmdbInterfaceSyncView`（POST，`netops.cmdb.manage`，202，镜像 `netops.cmdb.interface_sync`）与 `CmdbInterfaceSyncStatusView`（GET，`netops.cmdb.view`）；`network/urls.py` 注册 `cmdb/interfaces/sync/` 与 `cmdb/interfaces/sync/<job_id>/`。前端在 CMDB「接口」页签增加「采集接口状态」按钮与进度对话框（状态、进度、成功/失败计数、设备级明细、3 秒轮询，终态自动停止并刷新台账）；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/cmdb/interfaces/sync/` 要求 `netops.cmdb.manage`，只读账号 403；存在执行中任务时返回同一 `job_id` 且 `reused=true`，不重复创建；没有在线网络设备时返回 409 中文说明；创建成功返回 202、`job_id`、`collector` 与目标数，作业参数含 `cmdb_cli_only`；`GET /api/netops/cmdb/interfaces/sync/{job_id}/` 要求 `netops.cmdb.view`，任务不存在或不是 `interface_collection` 返回 404；响应不含 `scope_json`、凭据、管理密码或引擎原始事件；测试 mock 作业服务、采集过滤函数与数据库连接，不访问真实数据库、不连接设备、不写入密钥或真实主机；`netops.network.test_interface_sync`、`netops.network.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `c91e4e2`）。新增接口批量采集触发与任务进度两个接口，页面提供「采集接口状态」按钮与 3 秒轮询的设备级进度对话框；`netops.network.test_interface_sync` 11 条、`netops.network.tests` 58 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置 Diff 变更确认与验证工作流（config-diff/confirm|source-links|workflows）

- [x] **配置 Diff 变更确认与验证工作流（config-diff/confirm|source-links|workflows）** — 已完成（提交 `800f7d7`）。
  范围：对齐上游 `backend/api/config_diff.py` 的 `POST /config-diff/confirm`、`POST /config-diff/source-links` 与 `GET/POST /config-diff/workflows`。仓库已能对比快照、生成与审批报告，但差异结论无法人工确认、无法把差异挂到工单/任务/审计事件，也没有变更验证工作流的记录面。新增 `backend/netops/config/diff_workflow_ops.py`：确认与来源关联先校验设备存在、A/B 快照属于该设备且不相同（同一快照 400、快照不属于设备 404），确认状态限 `confirmed/expected/accepted_risk/false_positive`，来源类型限 `change_order/automation_task/audit_event/external_ticket`，备注与来源说明限制长度；来源关联后删除该快照对的 `config_diff_cache`，使下次对比重新计算来源关联。工作流创建可带变更前后快照，调用 `diff_service.analyze(mode='normalized', force_refresh=False)` 做一次预演，只保存变更对象数、差异行数、是否需要 MFA 与风险计数，阶段限 `precheck/dry_run/approval/executing/postcheck/rollback/closed`；列表按设备过滤、更新时间倒序、`limit` 收敛到 1–200，并解析预演/风险/预检/后检/回滚计划 JSON 后白名单投影。`ConfigDiffViewSet` 增加 `confirm`、`source-links`、`workflows` 三个 action，读 `netops.config.view`、写 `netops.config.manage`，三个写操作分别镜像 `netops.diff.confirm`、`netops.diff.source_link`、`netops.diff.workflow.create`，失败写 `mirror_failure`。前端在「配置 Diff」页面工具栏增加「确认差异」「关联来源」按钮与对应对话框，并新增「验证工作流」页签（列表、刷新与新建对话框，选择前后快照时立即预演）；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`POST /api/netops/config-diff/confirm/` 缺设备/快照返回 400 中文说明，确认状态非法返回 400，同一快照返回 400，快照不属于设备返回 404，成功返回 `id`、`status` 与 `confirmed_at`；`POST /api/netops/config-diff/source-links/` 来源类型非法或缺来源 ID 返回 400，成功写入来源并删除对应 Diff 缓存；`POST /api/netops/config-diff/workflows/` 缺设备返回 400、设备不存在返回 404，阶段非法返回 400，带前后快照时预演结果写入工作流，未带快照时不调用分析；`GET /api/netops/config-diff/workflows/?device_id=` 按设备过滤并解析 JSON 字段，`limit` 非整数返回 400；只读账号可查列表但不能确认/关联/新建；响应不含租户标识或引擎原始行；测试 mock 引擎分析与数据库连接，不访问真实数据库、不连接设备；`netops.config.test_diff_workflows`、`netops.config.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `800f7d7`）。新增差异确认、来源关联与验证工作流三个接口，页面提供确认/关联对话框和预演的工作流页签；`netops.config.test_diff_workflows` 19 条、`netops.config.tests` 82 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## IPAM 路由上下文映射与候选确认（ipam-routing-contexts）

- [x] **IPAM 路由上下文映射与候选确认（ipam-routing-contexts）** — 已完成（提交 `3a778f2`）。
  范围：对齐上游 `backend/api/ipam.py` 的 `GET /ipam/routing-contexts/candidates`、`POST /ipam/routing-contexts` 与 `PUT /ipam/routing-contexts/{context_id}`。仓库只在「IP 定位」页签只读列出 `ipam_device_routing_contexts`，没有候选汇总，也无法把设备本地 VRF/全局路由表确认到某个地址空间。新增 `backend/netops/network/routing_context_ops.py`：复用引擎 `get_routing_context_device_scope`、`get_routing_context_scope`、`list_device_routing_contexts`、`list_device_routing_context_candidates`、`create_device_routing_context`、`update_device_routing_context`；候选按设备聚合 ARP/ND 与接口地址快照并标注 `can_confirm`、`mapping_status`；创建校验 `context_source`（cli/snmp）、`context_type`（vrf/global）、本地上下文键与地址空间，更新按 `expected_revision` 做比较交换，设备/地址空间不存在返回 404，重复映射或版本过期返回 409 中文说明；读写均按设备租户/站点执行 `enforce_resource_scope(prefix)`，列表逐行按 `authorize_resource` 过滤并白名单投影。新增 `IpamRoutingContextViewSet`（路由 `ipam-routing-contexts`：列表、`candidates`、创建、更新），读 `netops.ipam.view`、写 `netops.ipam.manage`，创建与更新镜像事件墙 `netops.ipam.routing_context.create/update`；`network/tests.py` 路由前缀集合补 `ipam-routing-contexts`。前端在「IP 定位 · 路由上下文」页签增加候选面板（按设备加载候选、可确认为映射）与映射新增/编辑抽屉（地址空间、显示名称、启停），并展示版本与状态；`frontend/src/api/modules/netops.js` 增加封装。
  验收：`GET /ipam-routing-contexts/candidates/?device_id=` 缺设备返回 400、设备不存在或越权返回 404，返回候选项含 `can_confirm`、`mapping_status`、`observation_count`；`POST` 只接受 `cli`/`snmp` 与 `vrf`/`global`，缺失必填字段返回 400 中文说明，重复映射返回 409；`PUT /{id}/` 缺 `expected_revision` 返回 400，版本不匹配返回 409，映射不存在或越权返回 404，成功后 `revision` 递增；响应不含租户标识、内部审计字段或引擎 `sources` 以外的原始行；测试 mock 引擎函数与范围服务，不访问真实数据库；`netops.network.test_routing_contexts`、`netops.network.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `3a778f2`）。新增映射列表、候选汇总、创建与版本化更新四个接口及页面候选确认/映射编辑；`netops.network.test_routing_contexts` 17 条、`netops.network.tests` 58 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 设备健康总览与历史趋势（device-health）

- [x] **设备健康总览与历史趋势（device-health）** — 已完成（提交 `d5d7766`）。
  范围：对齐上游 `backend/api/device_health.py` 的 `GET /device-health/overview`、`GET /device-health/history`、`GET /device-health/device/{device_id}` 与 `GET /device-health/device/{device_id}/trend`。仓库目前只暴露了健康快照采样覆盖（`monitoring/health-samples/`），评分、总览、历史与单设备趋势只在引擎 `device_health_service` 内部，页面上看不到健康分与风险设备。新增 `backend/netops/monitoring/device_health_ops.py`：按调用者资源范围（`allowed_resource_scope(asset/view)`）收敛设备，复用引擎 `load_devices_for_health`、`annotate_devices_with_health`、`build_health_overview`、`fetch_device_health_history`、`fetch_device_health_trend`；总览返回健康/警告/严重/未知计数、平均分、可用性与采集异常汇总、Top 风险设备（可带 `rack_id` 机架过滤并返回设备明细），历史返回时间序列（平均分、在线率、采集成功率、开放告警与新增/恢复告警、平均 MTTR），单设备详情返回健康字段与最近未恢复告警，趋势返回该设备样本序列；字段全部白名单投影，不返回其他租户或内部 JSON 原文。新增 `backend/netops/monitoring/device_health_views.py` 与 `device-health/overview|history|devices/<id>|devices/<id>/trend` 路由，权限 `netops.monitoring.view`，全部只读（GET 不触发采样）。前端新增 `frontend/src/views/netops/NetopsDeviceHealth.vue`（健康统计卡、风险设备表、详情抽屉含健康趋势图、全局历史曲线与「立即采样」入口）并挂到菜单 `/netops/device-health`；`frontend/src/api/modules/netops.js` 增加封装。
  验收：四个接口均要求 `netops.monitoring.view`，只读账号只读、无写权限也能查看；`range_hours` 非 1–720 返回 400 中文说明，设备不存在或超出资源范围返回 404；总览带 `rack_id` 时先校验机架范围，机架不存在返回 404；历史与趋势无样本时返回 `sample_count=0` 与空序列，不隐式写库；返回字段不含租户标识、引擎 `metadata` 或 `health_reasons_json` 原文；测试 mock 引擎函数与资源范围服务，不访问真实数据库；`netops.monitoring.test_device_health_api` 与 `netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `d5d7766`）。新增设备健康总览、历史、单设备详情与趋势四个只读接口及 `/netops/device-health` 页面，按资源范围收敛并白名单投影；`netops.monitoring.test_device_health_api` 16 条、`netops.monitoring.tests` 110 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 434 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## PAM 变更事务与回滚检查点（pam/change-transactions）

- [x] **PAM 变更事务与回滚检查点（pam/change-transactions）** — 已完成（提交 `bd94b7e`）。
  范围：对齐上游 `backend/api/pam.py` 中 `POST /pam/change-transactions`、`POST /pam/rollback-checkpoints` 与 `POST /pam/rollback-checkpoints/{id}/verify`，补齐仓库已有 PAM 会话审计、访问审批、JIT 授权与批量操作，却没有「变更事务 + 回滚检查点」入口的缺口。新增 `backend/netops/pam/change_transaction_ops.py`：校验风险等级 `L1–L4`、检查点类型 `pre_change`/`post_change`/`health_check`、健康状态 `UP`/`DEGRADED`/`DOWN`/`UNKNOWN` 与各文本长度，`diff`/`rollback_plan`/`details` 只接受对象；创建事务调用引擎 `pam_audit_service.create_change_transaction`（租户 `tenant-default`，创建人取当前账号），创建检查点调用 `create_rollback_checkpoint` 并先确认事务存在，校验调用 `verify_rollback_checkpoint` 并先确认检查点属于该事务；同时提供只读事务列表（状态/设备/会话/关键词筛选、分页）与详情（事务字段与检查点列表，白名单投影，不返回其他租户记录）。`pam/views.py` 新增 `PamChangeTransactionViewSet`（路由 `pam/change-transactions`，读 `netops.pam.view`，写 `netops.pam.operate`），创建事务、创建检查点与健康校验分别镜像事件墙 `netops.pam.change_transaction.create`、`netops.pam.rollback_checkpoint.create`、`netops.pam.rollback_checkpoint.verify`，失败写 `mirror_failure`；`pam/tests.py` 的前缀集合补 `pam/change-transactions`。前端新增 `frontend/src/components/netops/PamChangeTransactions.vue` 并挂到「变更事务」页签：事务列表与状态筛选、新建事务（目标、工单、风险、提交模型、变更说明与回滚计划 JSON）、检查点抽屉（新增检查点与健康校验）。
  验收：`POST /api/netops/pam/change-transactions/` 要求 `netops.pam.operate`，只读账号返回 403；风险等级非 `L1–L4`、`diff`/`rollback_plan` 非对象、文本超长返回 400 中文说明，成功后返回事务 `id`、`state=draft` 等引擎字段；`POST /api/netops/pam/change-transactions/{id}/checkpoints/` 在事务不存在时返回 404、检查点类型非法返回 400；`POST /api/netops/pam/change-transactions/{id}/checkpoints/{checkpoint_id}/verify/` 在检查点不属于该事务时返回 404，健康状态非法返回 400，通过时 `verification_state=passed`、失败时 `rollback_state=requested`；列表与详情不返回敏感字段，缺省按创建时间倒序分页；测试 mock 引擎创建/校验函数与数据库连接，不访问真实数据库、不创建真实变更；`netops.pam.test_change_transactions`、`netops.pam.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `bd94b7e`）。新增变更事务列表/详情、创建事务、检查点创建与健康校验接口，「变更事务」页签可新建事务并管理检查点；`netops.pam.test_change_transactions` 18 条、`netops.pam.tests` 89 条、`netops.pam.test_windows` 11 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## CMDB 字段权威回填（cmdb-resources/backfill-authority）

- [x] **CMDB 字段权威回填（cmdb-resources/backfill-authority）** — 已完成（提交 `fa46a60`）。
  范围：对齐上游 `backend/api/cmdb.py` 中 `POST /cmdb/data-quality/backfill-authority`。仓库已有 `GET /api/netops/cmdb-resources/field-authority/` 只读质量统计，并在返回里显式标记 `backfill_exposed: false`，但缺少上游那条「确定、非破坏性的权威字段回填」入口。新增 `cmdb_resource_ops.project_backfill_result`：把引擎 `cmdb_service.backfill_field_authority` 的 `updated` 计数（设备站点 ID、地址接口 ID、链路源/目标接口 ID）投影为中文标签与合计变更数，并把回填后的 `quality` 复用现有字段权威投影；`project_field_authority` 的 `backfill_exposed` 改为 `true`。`CmdbResourceViewSet` 新增 `backfill_authority`（POST，`url_path='backfill-authority'`，权限 `netops.cmdb.manage`）action，成功镜像事件墙 `netops.cmdb.backfill_authority`（只记各类变更条数，不落台账明细），失败镜像 `mirror_failure` 并统一走 `translate_engine_exception`。`frontend/src/api/modules/netops.js` 增加封装，`NetopsCmdb.vue` 在字段权威区块增加「回填字段权威」按钮（需 `netops.cmdb.manage`，二次确认后执行，成功后刷新质量统计并提示变更条数），把「只读统计，不触发回填」标签改为反映当前能力。新增 `backend/netops/network/test_cmdb_backfill.py` 并更新 `test_cmdb_resources.py` 的缺口断言；同提交更新 `docs/网络运维平台集成.md` 与 `docs/维护记录.md`。
  验收：`POST /api/netops/cmdb-resources/backfill-authority/` 要求 `netops.cmdb.manage`，只读账号返回 403；成功返回 `updated`（每类 `key`/`label`/`count`）、`changed` 合计与 `quality`（与字段权威接口同结构），且不再返回任何台账明细或敏感列；只回填引擎认定的唯一匹配项，引擎抛出的校验错误按 400 中文说明透出，权限错误 403、不存在 404、上游 5xx 归为引擎错误；`GET field-authority` 仍不调用回填且返回 `backfill_exposed: true`；测试 mock 引擎回填函数与数据库连接，不访问真实数据库、不写真实台账；`netops.network.test_cmdb_backfill`、`netops.network.test_cmdb_resources` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `fa46a60`）。`POST /api/netops/cmdb-resources/backfill-authority/` 在字段权威质量区提供显式回填，返回各类中文计数、合计与回填后质量；「资源检索」页签新增二次确认按钮，仅管理权限可见；`netops.network.test_cmdb_backfill` 6 条、`netops.network.test_cmdb_resources` 15 条、`netops.network.tests` 58 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 设备口令上手状态机（devices/{id}/onboard）

- [x] **设备口令上手状态机（devices/{id}/onboard）** — 已完成（提交 `9da93a6`）。
  范围：对齐上游 `backend/api/devices.py` 中 `POST /devices/{device_id}/onboard`，补齐仓库 `devices.onboarding_status` 字段已存在、设备页也能看到该字段，却没有状态流转入口的缺口。新增 `backend/netops/inventory/onboarding_ops.py`：实现 `pending_credentials → credentials_set → verified → active` 状态机（`verified → active`、`credentials_set/verified/active → pending_credentials`），`action` 仅接受 `set_credentials`、`verify`、`activate`、`reset`；`set_credentials` 只允许绑定凭据中心已存在的 SSH 凭据（不在设备表内联保存口令），`verify` 复用引擎 `AutomationService.check_connectivity` 做只读 SSH 登录校验，`activate` 同时把设备状态置为 `online`，`reset` 回到待配置凭据；非法流转返回 409，缺凭据或凭据不存在返回 400/404。`backend/netops/inventory/views.py` 的 `DeviceViewSet` 新增 `onboard`（POST，`netops.device.manage`）action，成功与失败分别镜像事件墙 `netops.device.onboard`，只记录动作与前后状态。新增 `backend/netops/inventory/test_onboarding.py`；`frontend/src/api/modules/netops.js` 增加封装，新增 `frontend/src/components/netops/NetopsDeviceOnboardDialog.vue` 并在 `frontend/src/views/netops/NetopsDevices.vue` 行操作与详情抽屉挂载「入网」入口；同提交文档。
  验收：`POST /api/netops/devices/{id}/onboard/` 的 `action` 非枚举值返回 400；状态机不允许的流转返回 409 且不写库；`set_credentials` 缺 `credential_id` 返回 400、凭据不存在返回 404，成功后设备绑定该凭据并进入 `credentials_set`；`verify` 在 SSH 校验失败时返回 400 中文说明且状态不变，成功进入 `verified`；`activate` 进入 `active` 并把设备状态置为 `online`；`reset` 从任意状态回到 `pending_credentials`；设备不存在返回 404；接口要求 `netops.device.manage`，只读账号返回 403；测试 mock 数据库连接与引擎连通性校验，不访问真实数据库、不连接真实设备；`netops.inventory.test_onboarding`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `9da93a6`）。设备台账行操作与详情抽屉新增「入网」，按状态展示绑定凭据、验证连通、启用与重置；`netops.inventory.test_onboarding` 17 条与 `netops.inventory.tests` 41 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 设备自定义只读查询（devices/{id}/parsed-command）

- [x] **设备自定义只读查询（devices/{id}/parsed-command）** — 已完成（提交 `6810d86`）。
  范围：对齐上游 `backend/api/devices.py` 中 `POST /devices/{device_id}/parsed-command`，补齐仓库已有平台注册表「发布动作 / 动作预览 / 动作执行」，但设备页无法按自定义只读命令一次性查询并查看原始输出的缺口。新增 `backend/netops/inventory/parsed_command_ops.py`：校验 `command` 按行拆分为 1–20 条、单条最长 200 字符，`auth_role` 只允许 `normal`/`auto`（拒绝管理凭据），逐条用引擎 `platform_registry_service.resolve_device_action_code` 精确匹配已发布动作、`preview_platform_action` 预检，未绑定命令直接拒绝；随后 `execute_platform_action(include_raw_output=True)` 执行并汇总结构化记录、命令原始输出（单条与合计限制长度并标记 `truncated`）、失败原因与动作码，不返回设备凭据或内部异常堆栈。`backend/netops/inventory/views.py` 的 `DeviceViewSet` 新增 `parsed_command`（POST，`netops.device.manage`）action，成功与失败分别镜像事件墙 `netops.device.parsed_command`，只记录命令条数、动作码与记录数，不落命令正文与原始输出。新增 `backend/netops/inventory/test_parsed_command.py`；`frontend/src/api/modules/netops.js` 增加封装，新增 `frontend/src/components/netops/NetopsParsedCommandDialog.vue` 并在 `frontend/src/views/netops/NetopsDevices.vue` 行操作与详情抽屉挂载「自定义查询」入口；同提交文档。
  验收：`POST /api/netops/devices/{id}/parsed-command/` 缺 `command`、超过 20 条命令、单条超过 200 字符返回 400 中文说明；`auth_role=admin` 返回 403；命令未绑定当前已发布平台动作时整批拒绝且不执行任何命令；成功返回 `success`、`categories`（命令、记录、原始输出、错误）、`records`、`count`、`raw_output`、`action_codes`，原始输出按上限截断并标记；设备不存在返回 404，引擎权限错误返回 403、引擎 404 返回 404；接口要求 `netops.device.manage`，只读账号返回 403；测试全部 mock 平台注册表与设备模型，不访问真实数据库、不连接真实设备；`netops.inventory.test_parsed_command`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `6810d86`）。设备台账行操作与详情抽屉新增「自定义查询」，按已发布平台动作执行多行只读命令并展示解析记录与原始输出；`netops.inventory.test_parsed_command` 18 条、`netops.inventory.test_operational_data` 25 条与 `netops.inventory.tests` 41 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 按标签查找设备（tags 的 query 与 resolve-devices）

- [x] **按标签查找设备（tags 的 query 与 resolve-devices）** — 已完成（提交 `0201de1`）。
  范围：对齐上游 `backend/api/tags.py` 中 `GET /tags/query` 与 `POST /tags/resolve-devices`，补齐仓库已有标签定义与设备打标、却没有按标签筛选设备入口的缺口。新增 `backend/netops/inventory/tag_query_ops.py`：`query_devices(conn, params)` 解析 `tag_ids`（逗号分隔或数组、去重、最长 128 字符、最多 100 个）、`exclude_tag_ids` 与 `match_all`（默认 true），按 AND 拆成每组一个标签、OR 合并为一组，调用引擎 `tag_service.resolve_device_ids_by_filter`；`resolve_devices(conn, payload)` 优先走 `resolve_device_ids_by_expression`（表达式必须是对象或数组），否则校验 `include_groups`（最多 50 组、每组最多 100 个标签）并走条件组过滤；两者都按解析顺序补充设备白名单字段（每 200 个 ID 分批查询 `devices`）。`backend/netops/inventory/views.py` 的 `TagViewSet` 新增 `query`（GET）与 `resolve_devices`（POST）action，均要求 `netops.tag.view`。新增 `backend/netops/inventory/test_tag_query.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsTags.vue` 增加「按标签查设备」对话框（包含/排除标签多选、AND/OR、命中数量与设备表）；同提交文档。
  验收：`GET /api/netops/tags/query/?tag_ids=a,b&match_all=true&exclude_tag_ids=c` 按 AND 解析并返回 `device_ids`、`devices`、`total`，`match_all=false` 改为 OR；缺 `tag_ids`、标签超过 100 个或单个 ID 超过 128 字符返回 400 中文说明；`POST /api/netops/tags/resolve-devices/` 的 `expression` 非对象/数组返回 400，缺 `expression` 且缺 `include_groups` 返回 400，`include_groups` 超过 50 组返回 400；设备补充字段只含 `id`/`hostname`/`ip_address`/`platform`/`status` 并按解析顺序返回；两个接口只要求 `netops.tag.view`；测试 mock 引擎标签服务与数据库连接，不访问真实数据库；`netops.inventory.test_tag_query`、`netops.inventory.test_tags`、`netops.inventory.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `0201de1`）。标签目录页可按包含/排除标签与 AND/OR 查找设备并直接查看命中设备清单；`netops.inventory.test_tag_query` 15 条、`netops.inventory.test_tags` 24 条与 `netops.inventory.tests` 41 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 告警规则批量启停与批量删除（alert-config 的 rules/batch-toggle 与 batch-delete）

- [x] **告警规则批量启停与批量删除（alert-config 的 rules/batch-toggle 与 batch-delete）** — 已完成（提交 `478a392`）。
  范围：对齐上游 `backend/api/alerts.py` 中 `POST /alerts/rules/batch-toggle` 与 `POST /alerts/rules/batch-delete`，补齐仓库告警规则只能逐条编辑/删除的缺口。新增 `backend/netops/monitoring/alert_rule_batch_ops.py`：`batch_toggle(rule_ids, enabled, actor)` 去重并限制 1–200 条，逐条读取引擎规则、启用前拦截 `rule_supported` 为假的规则（返回 400 与规则名）、只对状态变化的规则调用 `update_rule`，返回更新/未变/跳过计数；`batch_delete(rule_ids)` 逐条确认存在后调用 `delete_rule`，返回删除/跳过计数。`backend/netops/monitoring/alert_config_views.py` 在 `AlertConfigViewSet` 上新增 `rules/batch-toggle` 与 `rules/batch-delete`（POST，`netops.alert.manage`）action，批量操作各镜像一条事件墙记录；`rules/{rule_id}` 的 `url_path` 增加负向先行断言 `(?!batch-)`，避免吞掉批量路由。新增 `backend/netops/monitoring/test_alert_rule_batch.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsAlertConfig.vue` 的告警规则页签增加多选列与批量启用/停用/删除工具栏（按 `netops.alert.manage` 显示，结果提示更新/删除与跳过数量）；同提交文档。
  验收：`POST /api/netops/alert-config/rules/batch-toggle/` 的 `enabled` 非布尔返回 400，`rule_ids` 非数组或为空返回 400、超过 200 条返回 400 中文说明；启用含无告警执行器规则时整批拒绝并在文案中列出规则名，停用不受该限制；只对状态变化的规则落库并写规则变更历史，已是最新状态的计入 `unchanged_count`，不存在的 ID 计入 `skipped_count`；`batch-delete` 删除存在的规则并返回 `deleted_count`/`skipped_count`，删除前的规则快照仍保留在变更历史；两个接口要求 `netops.alert.manage`，只读角色返回 403；`rules/batch-toggle`、`rules/batch-delete` 与 `rules/{rule_id}` 路由互不遮蔽；测试全部 mock 引擎规则服务与视图依赖，不访问真实数据库；`netops.monitoring.test_alert_rule_batch`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `478a392`）。告警规则页签支持多选批量启用/停用/删除，启用前拦截缺少执行器的规则；`netops.monitoring.test_alert_rule_batch` 12 条与 `netops.monitoring.tests` 110 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 告警备注更新（alerts 的 note）

- [x] **告警备注更新（alerts 的 note）** — 已完成（提交 `a330425`）。
  范围：对齐上游 `backend/api/alerts.py` 中 `POST /alerts/{alert_id}/note`，补齐仓库告警已有 `note` 字段与确认/恢复带备注、却没有独立备注编辑入口的缺口。`backend/netops/monitoring/alert_service.py` 新增 `update_note(conn, alert_id, note, actor)`：确认告警存在后去空白并限制 2000 字，写 `alert_events.note` 与 `updated_at`，追加一条 `noted` 类型 `alert_activity`（空备注记「清空备注」），提交后返回最新告警。`backend/netops/monitoring/views.py` 在 `AlertViewSet` 上新增 `note`（POST，`netops.alert.operate`）action，镜像事件墙 `netops.alert.note` 并记录备注长度但不落正文。新增 `backend/netops/monitoring/test_alert_notes.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsAlerts.vue` 的详情抽屉新增「告警备注」区块（当前备注展示、可编辑文本域、保存按钮，只读账号只展示文案，保存后刷新告警与处理流水）；同提交文档。
  验收：`POST /api/netops/alerts/{id}/note/` 成功返回最新告警，`note` 去首尾空白后写入并追加 `noted` 处理流水，空字符串表示清空；超过 2000 字返回 400 中文说明，告警不存在返回 404；接口要求 `netops.alert.operate`，只读角色返回 403；事件墙只记录备注长度，不写入备注正文；测试全部 mock 数据库连接，不访问真实数据库；`netops.monitoring.test_alert_notes`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `a330425`）。告警详情抽屉可直接维护备注并留下处理流水；`netops.monitoring.test_alert_notes` 8 条与 `netops.monitoring.tests` 110 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 告警邮件通道（SMTP）配置档案（notification-channels/email/profiles）

- [x] **告警邮件通道（SMTP）配置档案（notification-channels/email/profiles）** — 已完成（提交 `3055f0b`）。
  范围：对齐上游 `backend/api/alerts.py` 中 `/alerts/notification-channels/email/profiles` 与 `/alerts/notification-channels/email/recipients`，补齐仓库已有 `notification_smtp_configs` 表与引擎 `notification_service.test_smtp_connection`/`send_email` 却没有邮件档案读写入口的缺口。新增 `backend/netops/monitoring/email_profile_ops.py`：`list_profiles`/`get_profile`/`save_profile`/`set_enabled`/`delete_profile` 读写 `notification_smtp_configs`（单租户固定 `tenant-default`，不做跨租户继承），密码经引擎 `encrypt_credential` 加密写入 `password_ciphertext`、接口只回 `has_password`，校验服务器地址、发件人/回信邮箱、`security` 枚举、端口 1–65535、超时 1–120 秒、每分钟上限 1–10000 与收件对象（仅活跃账号与用户组），`list_recipients` 只投影活跃账号白名单字段与分组人数。新增 `backend/netops/monitoring/email_profile_views.py` 与 `alert-email-profiles` 路由：列表/详情/创建/更新/删除、`enabled` 启停、`test-connection` 连通性测试、`test` 测试发信、`recipients` 收件人目录；写操作与测试发信镜像事件墙，测试失败映射 502。新增 `backend/netops/monitoring/test_email_profiles.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsAlertConfig.vue` 的「通知渠道」页签新增「邮件（SMTP）通道」表格与编辑抽屉（启停、测试连接、测试发信、删除，收件人按用户组/账号多选）；同提交文档。
  验收：`GET /api/netops/alert-email-profiles/` 返回 `items`，项只含白名单字段与 `has_password`，不返回密码明文或密文；创建缺少服务器地址、发件人邮箱非法、`security` 非枚举、端口/超时/上限越界、收件对象为空或账号不存在时返回 400 中文说明，无加密密钥时保存密码返回 400；更新省略密码保持原密文、`clear_password` 清空；`POST .../{id}/enabled/` 非布尔返回 400；`test-connection` 只建连不发信，失败返回 502 与引擎错误码；`test` 省略 `recipient` 使用当前账号邮箱，未配置邮箱返回 400；`recipients` 只返回活跃账号白名单字段；新接口需要 `netops.alert.view`/`.manage`，`netops.monitoring.tests` 的 router 前缀集合同步更新；测试全部 mock 数据库连接与引擎发信，不访问真实数据库、不发起真实 SMTP 连接；`netops.monitoring.test_email_profiles`、`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `3055f0b`）。新增邮件通道档案读写、启停、连通性测试、测试发信与收件人目录接口，告警配置页「通知渠道」页签可直接维护 SMTP 通道；`netops.monitoring.test_email_profiles` 22 条与 `netops.monitoring.tests` 110 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置模板审核记录浏览（config-templates 的 reviews）

- [x] **配置模板审核记录浏览（config-templates 的 reviews）** — 已完成（提交 `ac8b660`）。
  范围：对齐上游 `backend/api/config_templates.py` 中 `GET /config-templates/{id}/reviews`，补齐仓库审核动作已写入 `config_template_reviews`、却没有查看审核历史入口的缺口。新增 `backend/netops/config/template_review_ops.py`：`list_reviews(conn, template_id, params)` 先确认模板存在，再按 `limit`（默认 50、1–200，非法返回 400 中文说明）读取审核记录，按 `reviewed_at DESC, id DESC` 倒序，只投影 `id`/`template_id`/`template_version`/`action`/`note`/`reviewer`/`reviewed_at`，返回 `items`、`total`、`limit`，不返回模板内容或内部列。`backend/netops/config/wave2_views.py` 在 `ConfigTemplateViewSet` 上新增 `reviews`（GET，`netops.config.view`）action，只读不写事件墙，不新增 router 前缀；新增 `backend/netops/config/test_template_reviews.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsConfigTemplates.vue` 增加「审核记录」行操作与抽屉（时间、版本、动作、审核人、备注，动作按通过/驳回着色）；同提交文档。
  验收：`GET /api/netops/config-templates/{id}/reviews/` 返回 `items`、`total`、`limit`，项只含上述白名单字段并按审核时间倒序；`limit` 非 1–200 整数返回 400 中文说明，模板不存在返回 404；只读接口不新增 router 前缀，`netops.config.tests` 的集合断言保持不变；测试全部 mock 模板服务与数据库连接，不访问真实数据库；`netops.config.tests`、`netops.config.test_template_reviews` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `ac8b660`）。新增模板审核记录只读接口，模板页「审核记录」抽屉展示版本、动作、审核人、备注与时间；`netops.config.tests` 82 条与 `netops.config.test_template_reviews` 8 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置模板导出、导入与收藏（config-templates 的 export / import / favorite）

- [x] **配置模板导出、导入与收藏（config-templates 的 export / import / favorite）** — 已完成（提交 `69c6ef9`）。
  范围：对齐上游 `backend/api/config_templates.py` 中 `GET /config-templates/{id}/export`、`POST /config-templates/import` 与 `PUT /config-templates/{id}/favorite`，补齐仓库已有 `config_template_favorites`、`config_template_import_audit` 表却没有导出、导入与收藏入口的缺口。新增 `backend/netops/config/template_transfer_ops.py`：`toggle_favorite(conn, template_id, favorite, user)` 按账号写入/删除 `config_template_favorites` 并回写 `templates.favorite_count`；`export_template(conn, template_id)` 打包模板元数据、当前版本快照（源码、回滚、变量定义、示例值）与 SHA-256 校验和，返回带 `format`/`format_version`/`exported_at` 的 JSON 结构；`import_template(conn, payload, user, actor)` 兼容 `{template, version}` 导出文件与裸模板两种载荷，校验源码非空、`expected_checksum` 与可选签名，官方模板仅管理员可导入，校验通过后创建新的自定义草稿模板并写入 `config_template_import_audit`（校验和、期望校验和、签名状态、导入人）。`backend/netops/config/template_service.py` 的 `list_templates` 增加 `username` 参数，按当前账号批量标记 `is_favorite`；`backend/netops/config/wave2_views.py` 在 `ConfigTemplateViewSet` 上新增 `favorite`（PUT）、`export`（GET，返回 JSON 附件）、`import`（POST）三个 action，favorite/import 镜像事件墙，不新增 router 前缀。新增 `backend/netops/config/test_template_transfer.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsConfigTemplates.vue` 增加收藏星标切换、行内导出下载与「导入模板」文件选择（JSON 解析、确认后导入并刷新）；同提交文档。
  验收：`PUT /api/netops/config-templates/{id}/favorite/` 支持请求体或查询参数 `favorite`，返回 `success`、`favorite`、`favorite_count`、`changed`，重复收藏/取消幂等，模板不存在返回 404；`GET /api/netops/config-templates/{id}/export/` 返回 `application/json` 附件，内容含 `format=nexora-config-template`、`format_version=1`、`exported_at`、`template`、`version` 与 SHA-256 `checksum`，模板或版本不存在返回 404；`POST /api/netops/config-templates/import/` 缺少源码、校验和不匹配、签名不匹配返回 400 中文说明，非管理员导入官方模板返回 403，成功返回 201 与 `id`、`name`、`code`、`version`、`checksum`、`signature_status`，并写入导入审计行；模板列表项新增 `is_favorite`，按当前账号标记；两个新写接口不新增 router 前缀，`netops.config.tests` 的集合断言保持不变；测试全部 mock 模板服务与数据库连接，不访问真实数据库；`netops.config.tests`、`netops.config.test_template_transfer` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `69c6ef9`）。新增收藏、导出、导入三个接口：模板列表按账号返回收藏状态与收藏计数，页面支持星标切换、导出 JSON 文件与从文件导入为草稿模板；`netops.config.tests` 82 条与 `netops.config.test_template_transfer` 24 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置模板版本对比与复制（config-templates 的 versions/diff 与 copy）

- [x] **配置模板版本对比与复制（config-templates 的 versions/diff 与 copy）** — 已完成（提交 `3c90bfd`）。
  范围：对齐上游 `backend/api/config_templates.py` 中 `GET /config-templates/{id}/versions/diff` 与 `POST /config-templates/{id}/copy`，补齐仓库已有版本历史与创建模板、却没有「版本间差异对比」与「以现有模板为源复制草稿」入口的缺口。新增 `backend/netops/config/template_version_ops.py`：`diff_versions(conn, template_id, params)` 读取模板与两个版本快照，用 `difflib.unified_diff` 生成统一 diff，返回 `from_version`/`to_version`/`diff` 与 `summary.added`/`summary.removed`，两版本相同时返回空 diff；`copy_template(conn, template_id, payload, actor)` 复制源模板的名称（缺省为「<原名> - 副本」）、类型、厂商、平台、版本、内容、回滚脚本、变量定义、示例值、标签与说明，生成新的 `code`（缺省 `<原code>-copy-<随机后缀>`），调用 `template_service.create_template` 落库为自定义草稿并写版本 1.0，同时复制 `config_template_compatibility` 兼容性行，不改动源模板。`backend/netops/config/wave2_views.py` 在 `ConfigTemplateViewSet` 上新增 `versions/diff`（GET，`netops.config.view`）与 `copy`（POST，`netops.config.manage`）两个 action，复制镜像事件墙，不新增 router 前缀；同时把 `version_detail` 的 `url_path` 改为带负向先行断言的 `versions/(?P<version>(?!diff/?$)[^/]+)`，避免动态路由吞掉 `versions/diff/`。新增 `backend/netops/config/test_template_versions.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsConfigTemplates.vue` 增加行操作「复制」与版本抽屉内的起止版本选择、对比按钮和 diff 展示；同提交文档。
  验收：`GET /api/netops/config-templates/{id}/versions/diff/?from_version=&to_version=` 缺少任一版本返回 400 中文说明，模板或版本不存在返回 404，成功返回 `from_version`、`to_version`、`diff` 行数组与 `summary.added`/`summary.removed`，两版本相同时 `diff` 为空数组，短参数名 `from`/`to` 亦可识别；`POST /api/netops/config-templates/{id}/copy/` 成功返回 201 与 `success`、`id`、`name`、`version`、`compatibility_count`、`source_id`，未指定名称时使用「<原名> - 副本」，`code` 自动加随机后缀避免冲突，兼容性行随模板复制，源模板不存在返回 404；`versions/diff/` 与 `versions/{version}/` 路由互不遮蔽；两个接口不新增 router 前缀，`netops.config.tests` 的集合断言保持不变；测试全部 mock 模板服务与数据库连接，不访问真实数据库；`netops.config.tests`、`netops.config.test_template_versions` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `3c90bfd`）。新增版本对比与模板复制两个接口：版本抽屉可选择起止版本查看 unified diff 与增删行数，模板列表行新增「复制」并按新名称生成自定义草稿模板；`netops.config.tests` 82 条与 `netops.config.test_template_versions` 16 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置模板测试用例与运行（config-templates 的 tests 与 run）

- [x] **配置模板测试用例与运行（config-templates 的 tests 与 run）** — 已完成（提交 `d9ca211`）。
  范围：对齐上游 `backend/api/config_templates.py` 中 `GET/POST /config-templates/{id}/tests` 与 `POST /config-templates/{id}/tests/{test_id}/run`，补齐仓库已有 `config_template_tests` 表、却没有测试用例入口的缺口。新增 `backend/netops/config/template_test_ops.py`：`list_tests(conn, template_id)` 返回模板全部用例（最近创建在前），只投影 `id`/`template_id`/`template_version`/`name`/`parameters`/`expected_contains`/`expected_not_contains`/`expected_risk_level`/`enabled`/`last_status`/`last_result`/`last_run_at`/`created_by`/`created_at`/`updated_at`；`create_test(conn, template_id, payload, user, actor)` 校验名称（≤80 字）、参数必须是 JSON 对象、期望包含/不应包含文本（数组或分号/换行分隔，去重、≤20 条、单条 ≤200 字）与期望风险等级（`none`/`low`/`medium`/`high`/`critical` 或空），版本缺省取模板当前版本后落库；`run_test(conn, template_id, test_id, user)` 复用模板渲染（不写渲染历史、不连接设备），对照期望包含/不应包含文本与风险等级生成中文失败原因，把 `passed`/`failed` 与结果 JSON、运行时间写回用例。`backend/netops/config/wave2_views.py` 在 `ConfigTemplateViewSet` 上新增 `tests`（GET，`netops.config.view`）、`tests`（POST，`netops.config.manage`）与 `tests/{test_id}/run`（POST，`netops.config.manage`）三个 action，新增/运行镜像事件墙，不新增 router 前缀；新增 `backend/netops/config/test_template_tests.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsConfigTemplates.vue` 增加「测试用例」行操作与对话框（用例表格、状态、新增表单、逐条运行与失败原因提示）；同提交文档。
  验收：`GET /api/netops/config-templates/{id}/tests/` 返回 `items` 与 `total`，项只含上述白名单字段、不含原始 JSON 列，模板不存在返回 404；`POST .../tests/` 名称必填，参数非对象、期望文本超过 20 条或风险等级非法返回 400 中文说明，成功返回 201 与 `id`，`template_version` 缺省取模板当前版本；`POST .../tests/{test_id}/run/` 对不存在的用例返回 404，返回 `id`、`name`、`success`、`failures`、`render_status`、`risk_level`，缺少期望文本、出现禁止文本、风险等级不符与渲染失败均记为 `failed` 并给出中文原因，运行结果写回 `last_status`/`last_result_json`/`last_run_at`，且不写 `config_template_render_history`、不连接设备；三个接口不新增 router 前缀，`netops.config.tests` 的集合断言保持不变；测试全部 mock 模板服务、渲染函数与数据库连接，不访问真实数据库；`netops.config.tests`、`netops.config.test_template_tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `d9ca211`）。新增测试用例列表/新增/运行三个接口，模板页新增「测试用例」行操作与对话框（表格、状态、新增表单、逐条运行与失败原因）；`netops.config.tests` 82 条与 `netops.config.test_template_tests` 20 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置模板参数方案与渲染统计（config-templates 的 parameter-profiles 与 statistics）

- [x] **配置模板参数方案与渲染统计（config-templates 的 parameter-profiles 与 statistics）** — 已完成（提交 `a1b6c49`）。
  范围：对齐上游 `backend/api/config_templates.py` 中 `GET/POST /config-templates/{id}/parameter-profiles`、`PUT/DELETE /config-templates/{id}/parameter-profiles/{profile_id}` 与 `GET /config-templates/{id}/statistics` 三个接口，补齐仓库虽已有 `config_template_parameter_profiles` 表与渲染历史里的 `parameter_profile_id` 字段、但没有任何参数方案读写与模板统计入口的缺口。新增 `backend/netops/config/template_profile_ops.py`：`list_profiles(conn, template_id, user)` 只返回共享范围（`global`/`official_example`）或本人创建的方案，默认方案优先、按更新时间倒序，只投影 `id`/`template_id`/`template_version`/`name`/`description`/`values`/`value_sources`/`scope`/`is_default`/`created_by`/`created_at`/`updated_at`；`save_profile(conn, template_id, payload, user, actor)` 先按模板变量定义调用引擎 `validate_parameters` 校验参数，再用 `redact_parameter_values` 脱敏后写入，支持新建与本人方案更新，`is_default` 互斥，共享范围仅管理员可写；`delete_profile(conn, template_id, profile_id, user)` 只允许删除本人创建的方案；`template_statistics(conn, template_id, user, params, can_view_all)` 读取 `config_template_render_history`，返回渲染总数、成功/失败数与成功率、最近渲染时间，普通账号只统计自己、管理员可统计全部。`backend/netops/config/wave2_views.py` 在 `ConfigTemplateViewSet` 上新增 `parameter-profiles`（GET，`netops.config.view`）、`parameter-profiles`（POST，`netops.config.manage`）、`parameter-profiles/{profile_id}`（PUT/DELETE，`netops.config.manage`）与 `statistics`（GET，`netops.config.view`），写操作镜像事件墙，不新增 router 前缀；新增 `backend/netops/config/test_template_profiles.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsConfigTemplates.vue` 的渲染对话框增加参数方案下拉（应用）、保存为方案对话框（名称/说明/范围/默认）与删除入口，并显示模板渲染统计；同提交文档。
  验收：`GET /api/netops/config-templates/{id}/parameter-profiles/` 返回 `items` 与 `total`，项只含上述白名单字段，`scope IN ('global','official_example')` 或 `created_by=当前账号`，默认方案排前，模板不存在返回 404；`POST /api/netops/config-templates/{id}/parameter-profiles/` 名称必填（最多 80 字），`values` 按模板变量定义校验，非法返回 400 中文说明，写入前敏感参数经 `redact_parameter_values` 脱敏，`scope` 只接受 `private`/`team`/`global`/`official_example`，非管理员创建共享方案返回 403，`is_default=true` 会清除同模板同账号的旧默认，创建返回 201 与 `id`；`PUT`/`DELETE /api/netops/config-templates/{id}/parameter-profiles/{profile_id}/` 只作用于本人创建的方案，否则 404，成功返回 `success=true`；`GET /api/netops/config-templates/{id}/statistics/` 返回 `total_renders`、`success_count`、`failure_count`、`success_rate`（无记录为 `null`）、`last_rendered_at`，普通账号只统计本人记录、`netops.config.manage` 可统计全部；所有接口不新增 router 前缀，`netops.config.tests` 的集合断言保持不变；测试全部 mock 模板服务与数据库连接，不访问真实数据库；`netops.config.tests`、`netops.config.test_template_profiles` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `a1b6c49`）。新增参数方案列表/保存/更新/删除与模板渲染统计四组接口，渲染对话框支持方案回填、保存与删除并显示渲染统计；`netops.config.tests` 82 条与 `netops.config.test_template_profiles` 23 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置模板按设备渲染、渲染历史与跨模板对比（config-templates 的 render-per-device / render-history / render-comparison）

- [x] **配置模板按设备渲染、渲染历史与跨模板对比（config-templates 的 render-per-device / render-history / render-comparison）** — 已完成（提交 `556fb82`）。
  范围：对齐上游 `backend/api/config_templates.py` 中 `POST /config-templates/{id}/render-per-device`、`GET /config-templates/{id}/render-history`、`POST /config-templates/render-comparison` 三个接口，补齐仓库当前只有「单模板渲染预览」与「直接下发」、缺少「按设备上下文批量预览」「渲染历史回看」「多模板同参对比」的缺口。新增 `backend/netops/config/template_render_ops.py`：`render_per_device(conn, template_id, payload, user, actor)` 按 `device_ids`（≤100）读取授权范围内的设备，复用 `rack_scope_service.allowed_resource_scope` 与 `device_scope_predicate` 做租户/站点/设备组过滤，把 `device`、`device.hostname`、`device.ip_address`、`device.model`、`device.version` 合入参数后调用 `config_template_center_service.render_template_center`，逐台返回 `device_id`/`hostname`/`ip_address`/`platform`/`success`/`render_status`/`rendered_output`/`warnings`/`errors`/`risk_level`/`template_version`，并给出 `success_count`、`failed_count`；`list_render_history(conn, template_id, params, user, can_view_all)` 只读 `config_template_render_history`，普通账号按 `created_by` 过滤、管理员可看全部，`limit` 限 1–100，返回版本、参数档案、渲染状态、风险、告警/错误计数、操作人与时间，不返回参数明文；`compare_templates(conn, payload)` 用同一组参数渲染 2–5 个模板并返回模板元数据与逐模板渲染结果。三个函数都不连接设备、不下发配置、不写库。`backend/netops/config/wave2_views.py` 在 `ConfigTemplateViewSet` 上新增 `render-per-device`（POST，`netops.config.view`）、`render-history`（GET，`netops.config.view`）、`render-comparison`（POST，`netops.config.view`）三个 `@action`，不新增 router 前缀；新增 `backend/netops/config/test_template_render_ops.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsConfigTemplates.vue` 增加「按设备渲染」「渲染历史」行操作与「跨模板对比」工具条按钮及三个对话框；同提交文档。
  验收：`POST /api/netops/config-templates/{id}/render-per-device/` 请求体含 `device_ids`（必填，最多 100 台，去重去空白）与 `parameters`，返回 `items`、`total`、`success_count`、`failed_count`、`template_id`、`template_version`、`generated_at`，逐台项只含上述白名单字段、不含设备密码/凭据或模板全文；设备不存在返回 404、越权返回 403、模板不存在返回 404、空设备列表与超量返回 400 中文说明；`GET /api/netops/config-templates/{id}/render-history/?limit=` 返回 `items`、`total`、`limit`、`generated_at`，`limit` 非 1–100 整数返回 400，普通账号查询带 `created_by` 过滤、`netops.config.manage` 账号可看全部，`validation_result_json` 损坏时降级为 `risk_level=none`、空告警；`POST /api/netops/config-templates/render-comparison/` 请求体含 `template_ids`（2–5 个，去重）与 `parameters`，越界返回 400 中文说明，返回项只含模板元数据与渲染结果白名单字段；三个接口均不写库、不写事件墙，`netops.config.tests` 的 router 前缀集合断言保持不变；测试全部 mock 引擎函数与数据库连接，不访问真实数据库；`netops.config.tests`、`netops.config.test_template_render_ops` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `556fb82`）。新增 `POST /api/netops/config-templates/{id}/render-per-device/`、`GET /api/netops/config-templates/{id}/render-history/`、`POST /api/netops/config-templates/render-comparison/`，模板页新增「按设备渲染」「渲染历史」行操作与「跨模板对比」工具条按钮及三个对话框；`netops.config.tests` 82 条、`netops.config.test_template_render_ops` 25 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## TextFSM 智能解析与动作关联选项（textfsm-templates 的 smart-parse 与 action-options）

- [x] **TextFSM 智能解析与动作关联选项（textfsm-templates 的 smart-parse 与 action-options）** — 已完成（提交 `7f294c8`）。
  范围：对齐上游 `backend/api/textfsm_templates.py` 中 `GET /textfsm/action-options` 与 `POST /textfsm/smart-parse` 两个接口，补齐仓库当前只有「按模板文件做沙箱测试」、缺少「按命令回显自动选模板解析」与「命令与平台动作对照」的缺口。`backend/netops/config/textfsm_service.py` 新增 `action_options(platform)` 与 `smart_parse(payload)`：`action_options` 复用引擎 `platform_registry_service.iter_action_definitions()` 与 `get_profile_action_commands()`，沿用上游的华三平台别名映射、动作分组表与「配置全文类动作不参与解析关联」的排除表，按解析平台族取命令目录，返回动作编码、中英文名称、用途、风险、命令、中英文分组与 `available`；`smart_parse` 复用引擎 `core.textfsm.smart_parse_cli`，剥离 ANSI、提示符与分页符后按「原生 XML/JSON → 自定义模板 → 内置模板 → 兼容退级」解析，输入输出只投影 `success`、`platform`、`command`、`template`、`template_source`、`confidence`、`candidate_rows`、`matched_rows`、`data` 与中文 `message`，不返回模板全文、文件路径或引擎原始异常。`backend/netops/config/wave2_views.py` 在 `TextfsmTemplateViewSet` 上新增 `smart-parse`（POST，`netops.config.manage`，解析属于测试动作）与 `action-options`（GET，`netops.config.view`）两个 `@action(detail=False)`，只读、不写事件墙、不新增 router 前缀；新增 `backend/netops/config/test_textfsm_smart_parse.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsTextfsm.vue` 增加「智能解析」对话框（命令、平台、版本、型号与回显样本输入，结果统计与记录表格）并在新建/编辑模板表单的「动作编码」处提供按平台加载的动作选项下拉（展示中文名、命令与可用状态）；同提交文档。
  验收：`GET /api/netops/textfsm-templates/action-options/?platform=…` 返回 `items`，项只含 `action_code`/`name_zh`/`name_en`/`purpose`/`risk`/`command`/`group_zh`/`group_en`/`available`，不含动作字段定义、保留天数或引擎内部参数；`platform` 为空时按解析平台族兜底返回全部可用动作且 `available` 为 false 的项命令为 `null`，华三 v5/v7/v9 别名映射到对应命令目录，`get_running_config`、`get_startup_config` 不出现在结果中，平台目录缺失时返回空命令而不是报错；`POST /api/netops/textfsm-templates/smart-parse/` 请求体含 `output`、`command`，可选 `platform`、`version`、`model`，`output` 或 `command` 为空返回 400 中文说明，返回 `success`、`platform`、`command`、`template`、`template_source`、`confidence`、`candidate_rows`、`matched_rows`、`data` 与中文 `message`，未匹配到模板时 `success` 为 false、`data` 为空数组、`message` 为中文说明而不是 5xx，`data` 为记录数组且字段名原样保留，响应不包含模板文件路径、模板全文或异常堆栈；两个接口均不修改任何表、不写事件墙，`netops-textfsm-template-smart-parse`、`-action-options` 可反解，`netops.config.tests` 的 router 前缀集合断言保持不变；测试全部 mock 引擎函数，不访问数据库；`netops.config.tests`、`netops.config.test_textfsm_smart_parse` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `7f294c8`）。新增 `GET /api/netops/textfsm-templates/action-options/` 与 `POST /api/netops/textfsm-templates/smart-parse/`，TextFSM 页新增「智能解析」对话框，模板表单的动作编码改为按平台加载的动作下拉；`netops.config.tests` 82 条、`netops.config.test_textfsm_smart_parse` 18 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 采集分配浏览与设备分配预览（collection-plans 的 assignments 与 preview-assignments）

- [x] **采集分配浏览与设备分配预览（collection-plans 的 assignments 与 preview-assignments）** — 已完成（提交 `071af61`）。
  范围：新增 `backend/netops/monitoring/assignment_ops.py`，对齐引擎 `monitoring_v1` 中 `GET /monitoring/assignments`、`GET /monitoring/devices/{device_id}/assignments`、`POST /monitoring/devices/{device_id}/preview-assignments` 三个接口的口径，补齐仓库此前只有编译期落库、没有浏览与预览入口的缺口：分配浏览按当前账号 `allowed_resource_scope(asset/view)` 收敛到授权设备（设备组授权无法映射时失败关闭），支持采集器、设备、模块变体、启用状态与关键词筛选，服务端分页并返回按采集器分组的计数；设备分配预览复用 `collector_compile_service.load_compile_inputs` 与引擎 `monitoring_compiler.build_assignments`，只计算「如果现在编译会得到哪些分配」，不写库、不触发采集、不下发配置，`validate_assignments` 的英文问题码翻译为中文并给出 `can_apply`，`CompileError` 同样翻译为中文 400。两个能力都只投影白名单字段，丢弃 `credential_id`、`auth_alias`、`assignment_hash`、租户标识与引擎原始异常。`backend/netops/monitoring/collection_plan_views.py` 在既有 `CollectionPlanViewSet` 上新增 `assignments`、`device_assignments`、`preview_assignments` 三个 `@action(detail=False)`（扁平路径，避免与 `device-plans/<device_id>` 路由冲突），均需 `netops.monitoring.view`，只读、不写事件墙、不新增 router 前缀；新增 `backend/netops/monitoring/test_collection_assignments.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsCollectionPlans.vue` 增加「分配浏览」页签（筛选条、汇总统计、分配表格、分页）与设备计划抽屉中的「分配预览」操作（预览条目、中文问题项与 `can_apply` 提示）；同提交文档。
  验收：`GET /api/netops/collection-plans/assignments/` 返回 `items`、`total`、`page`、`page_size`、`summary`（`total`/`enabled`/`disabled`/`device_count`/`variant_count`/`collector_count`/`by_collector`）、`collectors`、`scope_limited` 与 `generated_at`，项只含 `id`/`asset_id`/`hostname`/`ip_address`/`collector_id`/`collector_name`/`module_key`/`variant_key`/`module_variant_id`/`interval_seconds`/`scrape_timeout_seconds`/`enabled`/`source_type`/`source_plan_id`/`last_compiled_at`/`last_config_version`/`updated_at`，不含 `credential_id`、`auth_alias`、`assignment_hash` 或租户；`enabled` 仅接受 true/false 词形，其余返回 400 中文说明，`page_size` 1–200、`page` ≥1，越界返回 400 中文说明；`GET /api/netops/collection-plans/device-plans/<device_id>/assignments/` 设备不存在或不在授权范围内返回 404 中文说明，`device_id` 为空返回 400；`POST /api/netops/collection-plans/device-plans/<device_id>/preview-assignments/` 返回 `device`（白名单）、`collector_id`、`items`（白名单）、中文 `issues`、`can_apply` 与 `generated_at`，无分配或存在问题项时 `can_apply` 为 false，缺 SNMP 凭据等编译错误返回 400 中文说明，权限不足返回 403；三个接口只读、不写事件墙、不修改任何表，`netops-collection-plan-assignments`、`-device-assignments`、`-preview-assignments` 可反解，`monitoring/tests.py` 的 router 前缀集合断言保持不变；测试全部 mock 引擎函数与资源范围，不访问数据库；`netops.monitoring.tests`、`netops.monitoring.test_collection_assignments` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `071af61`）。新增 `GET /api/netops/collection-plans/assignments/`、`GET /api/netops/collection-plans/device-plans/<id>/assignments/` 与 `POST /api/netops/collection-plans/device-plans/<id>/preview-assignments/`，采集计划页新增「分配浏览」页签与设备计划抽屉内的分配预览区块；`netops.monitoring.test_collection_assignments` 26 条、`netops.monitoring.test_collection_plans` 35 条、`netops.monitoring.tests` 110 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## IPAM 前缀可用地址/子前缀建议、删除预检与范围完整性审计（ipam-subnets 的 next-available 与 audit）

- [x] **IPAM 前缀可用地址/子前缀建议、删除预检与范围完整性审计（ipam-subnets 的 next-available 与 audit）** — 已完成（提交 `596aa10`）。
  范围：新增 `backend/netops/network/ipam_prefix_ops.py`，对齐引擎 `ipam_service.get_next_available_ip_details`、`get_next_available_prefix`、`preview_delete_subnet`、`audit_ipam_scope_integrity` 四个只读函数的口径：可用地址按地址池可选范围返回下一个可用 IP 与待复核发现数（`pool_id` 可选，只接受当前前缀地址空间内已启用地址池），子前缀返回指定长度下第一个未被占用的子网或中文原因（前缀未归属地址空间、长度不大于父前缀、范围内无可用子网分别给出说明），删除预检返回地址/地址池/VIP/租约/子前缀计数与 `can_delete`，并把引擎英文阻断项翻译为中文；范围完整性审计按当前账号可见前缀收敛（设备组授权无法映射到前缀时按失败关闭传入空集合），返回地址/地址池/VIP 空间不一致、未归属地址空间的历史前缀与重复历史 CIDR 计数与明细，明细单类最多 200 条并标记截断。`backend/netops/network/views.py` 在 `SubnetViewSet` 上新增 `next-available-ip`、`next-available-prefix`、`delete-preview` 三个 `@action(detail=True, methods=['get'])` 与 `scope-integrity`（`@action(detail=False, methods=['get'])`），均需 `netops.ipam.view`，只读、不写事件墙、不新增 router 前缀；前缀不存在返回 404，引用未授权前缀或纯设备组授权账号返回 403，`prefix_len` 必须是 1–128 的整数、`pool_id` 最长 128 字符，越界返回 400 中文说明；新增 `backend/netops/network/test_ipam_prefix_helpers.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsIpam.vue` 的前缀抽屉增加「可用建议」与「删除预检」对话框，页面新增「范围完整性」区块（五类计数、明细页签、截断提示与刷新）；同提交文档。
  验收：`GET /api/netops/ipam-subnets/{id}/next-available-ip/?pool_id=…` 返回 `next_available_ip`、`pending_discovery_count` 与 `generated_at`，无可用地址时 `next_available_ip` 为 `null` 而不是报错；地址池未启用、策略待确认、不允许本地分配或范围超出前缀时返回 400 中文说明；`GET /api/netops/ipam-subnets/{id}/next-available-prefix/?prefix_len=…` 返回 `prefix_id`、`parent_prefix`、`prefix_len`、`next_available_prefix`、中文 `reason` 与 `generated_at`，前缀未归属地址空间或 `prefix_len` 不大于父前缀长度时返回 400 中文说明，无可用子前缀时 `next_available_prefix` 为 `null` 且 `reason` 非空；`GET /api/netops/ipam-subnets/{id}/delete-preview/` 返回 `prefix_id`、`prefix`、`name`、`status`、`revision`、`active_ip_count`、`released_ip_count`、`pool_count`、`vip_count`、`lease_count`、`child_prefix_count`、`can_delete` 与中文 `blockers`，不含英文引擎原文；`GET /api/netops/ipam-subnets/scope-integrity/` 返回 `summary`（五个计数与 `healthy`）、`ip_mismatches`/`pool_mismatches`/`vip_mismatches`（仅地址、名称、前缀与对象 ID）、`unmapped_legacy_prefixes`（前缀、名称、状态）、`duplicate_legacy_cidrs`（前缀、ID 列表、次数）、`truncated` 与 `generated_at`，不返回租户、地址空间 ID、VRF、管理 IP 或凭据；四个接口只读、不写事件墙、不修改任何表，`netops-ipam-subnet-*` 名称可反解，`network/tests.py` 的 router 前缀集合断言保持不变；测试全部 mock 引擎函数与资源范围，不访问数据库；`netops.network.tests`、`netops.network.test_ipam_prefix_helpers` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `596aa10`）。新增 `GET /api/netops/ipam-subnets/<id>/next-available-ip/`、`/next-available-prefix/`、`/delete-preview/` 与 `GET /api/netops/ipam-subnets/scope-integrity/` 四个只读接口，IPAM 页前缀抽屉新增「可用建议」「删除预检」对话框并新增「范围完整性」区块；`netops.network.tests` 58 条、`netops.network.test_ipam_prefix_helpers` 36 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 告警规则通知分组、范围目录、规则预览与变更历史（alert-config 的 insights）

- [x] **告警规则通知分组、范围目录、规则预览与变更历史（alert-config 的 insights）** — 已完成（提交 `3e8dc93`）。
  范围：新增 `backend/netops/monitoring/alert_rule_insights.py`，对齐引擎 `alert_rule_service` 的 `list_notification_groups`、`get_scope_catalog`、`get_rules_preview`、`list_rule_history` 四个只读函数的口径（四个函数各自打开连接，因此视图不额外包 `engine_connection()`，只有范围目录需要先借连接解析资源范围）：通知分组按活跃账号分组返回名称与成员数，不返回成员明细；范围目录按 `allowed_resource_scope(asset/view)` 收敛后返回站点/角色/类别/平台的可选值与计数、最多 50 台（显式 `device_ids` 时最多 200 台）设备检索结果与缺失设备 ID，设备只投影白名单字段；规则预览返回近 24 小时告警数、已解决数、重复键数量、Top 重复告警与未关闭告警分组；变更历史按 `rule_id` 与 `limit`（1–100）返回变更人、时间与规则快照，快照只保留白名单字段，不透出租户。`backend/netops/monitoring/alert_config_views.py` 在 `AlertConfigViewSet` 上新增 `notification-groups`、`scope-catalog`、`rule-preview`、`rule-history` 四个 `@action(detail=False, methods=['get'])`（为避免与既有 `rules/<rule_id>` 路由冲突，全部使用扁平路径而不是 `rules/` 子路径），均需 `netops.alert.view`，只读、不写事件墙、不新增 router 前缀；`search` 与 `rule_id` 限 128 字符，`device_ids` 逗号分隔且最多 200 个，`limit` 1–100，越界返回 400 中文说明；新增 `backend/netops/monitoring/test_alert_rule_insights.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsAlertConfig.vue` 增加「规则洞察」页签（预览统计与重复告警、通知分组、按规则筛选的变更历史、授权范围目录与设备检索）；同提交文档。
  验收：`GET /api/netops/alert-config/notification-groups/` 返回 `items`（每项仅 `name`、`member_count`）与 `generated_at`；`GET /api/netops/alert-config/scope-catalog/` 返回 `sites`/`roles`/`categories`/`platforms`（每项 `value`、`count`）、`devices`（仅 `id`、`hostname`、`ip_address`、`platform`、`role`、`site`、`category`、`status`）、`device_total`、`missing_device_ids` 与 `generated_at`，不返回 `serial_number`、`asset_tag`、`management_ip` 或租户；`GET /api/netops/alert-config/rule-preview/` 返回 `alerts_24h`、`resolved_24h`、`repeated_key_count`、`top_repeated_alerts`（`dedupe_key`/`title`/`severity`/`event_count`/`last_seen`）、`open_alert_groups`（`title`/`severity`/`open_count`）与 `generated_at`；`GET /api/netops/alert-config/rule-history/?limit=20&rule_id=…` 返回 `items`（`id`/`rule_id`/`changed_by`/`created_at`/`snapshot`）与 `generated_at`，快照不含 `tenant_id`；`limit` 超出 1–100、`device_ids` 超过 200 个、`search`/`rule_id` 超过 128 字符返回 400 中文说明；四个接口只读、不写事件墙、不修改任何表，`netops-alert-config-*` 名称可反解，`monitoring/tests.py` 的 router 前缀集合断言保持不变；测试全部 mock 引擎函数与资源范围，不访问数据库；`netops.monitoring.tests`、`netops.monitoring.test_alert_rule_insights` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `3e8dc93`）。新增 `GET /api/netops/alert-config/notification-groups/`、`/scope-catalog/`、`/rule-preview/`、`/rule-history/` 四个只读接口与告警配置页「规则洞察」页签；`netops.monitoring.tests` 110 条、`netops.monitoring.test_alert_rule_insights` 27 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 432 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## VLAN 端口与终端明细、VLAN 清单导出（cmdb-vlans 的 details 与 export）

- [x] **VLAN 端口与终端明细、VLAN 清单导出（cmdb-vlans 的 details 与 export）** — 已完成（提交 `5849d5a`）。
  范围：新增 `backend/netops/network/vlan_detail_ops.py`，对齐引擎 `cmdb_service.get_vlan_details` 与 `cmdb_service.export_vlans` 的口径：前者按单个 VLAN（含 `cmdb-vlan-observed:<站点>:<VLAN>` 观测行）返回接入端口明细（设备、设备地址、接口、描述、端口模式、打标方式、来源）、ARP/MAC 终端明细（来源、地址、MAC、接口、设备、最近更新）与计数元数据（端口数、无描述端口数、ARP/MAC 条数、接口/ARP/MAC 采集时间），支持 `site_id` 与 `device_id` 限定；后者输出与 UI 分页无关的完整行式清单（每行一个接入接口，无接入接口时输出网关行，ARP/MAC 聚合为文本），供 CSV 导出。两者都按当前账号资源范围收敛：站点授权要求 VLAN 站点在授权集合内，设备组授权无法映射到站点时按失败关闭处理，受限账号导出必须指定授权站点。响应只投影白名单字段，不透出租户、网关、管理 IP、凭据或厂商原始异常。`backend/netops/network/views.py` 在 `VlanViewSet` 上新增 `details`（`GET /api/netops/cmdb-vlans/<pk>/details/`）与 `export`（`GET /api/netops/cmdb-vlans/export/`，UTF-8 BOM CSV，`Content-Disposition` 附件名 `vlan_inventory.csv`）两个 `@action`，均需 `netops.cmdb.view`，只读、不写事件墙、不新增 router 前缀；新增 `backend/netops/network/test_vlan_details.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsCmdb.vue` 的 VLAN 页签增加「端口与终端」抽屉与「导出清单」按钮；同提交文档。
  验收：`GET /api/netops/cmdb-vlans/<pk>/details/` 返回 `observed_only`、`port_detail_rows`（白名单字段）、`endpoint_details`（白名单字段）、`meta`（`port_count`/`undocumented_port_count`/`arp_count`/`mac_count`/`endpoint_last_seen_at`/`interface_collected_at`/`arp_collected_at`/`mac_collected_at`）与 `generated_at`，不含租户、网关、管理 IP、凭据或内部列；`site_id`、`device_id` 透传给引擎，VLAN 不存在时返回 404 中文说明；站点授权账号访问未授权站点返回 403，设备组授权账号按失败关闭返回 403；`GET /api/netops/cmdb-vlans/export/` 返回 `text/csv; charset=utf-8` 的 BOM 文件，表头为「站点、设备名称、设备IP、VLAN ID、VLAN描述、网关、网段、接入接口、接口描述、ARP/MAC信息、接口采集时间、ARP采集时间、MAC采集时间、业务系统、业务部门、负责人」，带 `X-Total-Count`；受限账号未指定站点或指定未授权站点返回 400/403 中文说明；两个接口只读、不写事件墙、不修改任何表；`netops-cmdb-vlan-details` 与 `netops-cmdb-vlan-export` 可反解，`network/tests.py` 的 router 前缀集合断言保持不变；测试全部 mock 引擎函数与资源范围，不访问数据库；`netops.network.tests`、`netops.network.test_vlan_details` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `5849d5a`）。新增 `GET /api/netops/cmdb-vlans/<pk>/details/` 与 `GET /api/netops/cmdb-vlans/export/`，网络 CMDB 页 VLAN 页签新增「端口与终端」抽屉与「导出清单」按钮；`netops.network.tests` 58 条、`netops.network.test_vlan_details` 35 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 430 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## IPAM 利用率分析与容量概览（ipam-subnets 的 analytics 与 summary）

- [x] **IPAM 利用率分析与容量概览（ipam-subnets 的 analytics 与 summary）** — 已完成（提交 `a2c86f7`）。
  范围：新增 `backend/netops/network/ipam_utilization_ops.py`，对齐引擎 `ipam_service.get_utilization_analytics` 与 `ipam_service.ipam_summary` 的口径：前者按 `network_scope`（`business` 只统计已分类业务网络类型，`all` 保留历史全量口径）汇总前缀容量，输出概览、Top 5 高利用率前缀、站点分布与最近 14 天分配趋势；后者输出子网数、地址数、总容量、已用、保留与可分配剩余，并补算容量利用率。两个引擎函数各自打开连接、不接受 `conn`，因此视图通过 `self.call_service` 直接调用，不用 `engine_connection()` 包裹；调用前用 `prefix_classification_ops.resolve_visible_prefix_ids` 解析当前账号可见前缀并作为 `allowed_prefix_ids` 传入，设备组授权无法映射到前缀时按失败关闭处理（空集合 → 引擎侧 `1 = 0`）。响应只投影白名单字段，不透出租户、VRF、网关、管理 IP、凭据或厂商原始异常，并丢弃引擎为兼容保留的逐前缀扁平 `items`。`backend/netops/network/views.py` 在 `SubnetViewSet` 上新增 `analytics`（`GET /api/netops/ipam-subnets/analytics/`，`network_scope` 仅接受 `business`/`all`，默认 `all`，非法值返回中文 400）与 `summary`（`GET /api/netops/ipam-subnets/summary/`）两个 `@action(detail=False)`，均需 `netops.ipam.view`，只读、不写事件墙，不新增 router 前缀；新增 `backend/netops/network/test_ipam_utilization.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsIpam.vue` 新增「容量与利用率」区块（口径切换、容量概览、利用率概览、分配趋势折线、高利用率前缀与站点分布表格）；同提交文档。
  验收：`GET /api/netops/ipam-subnets/analytics/` 返回 `network_scope`、`overview`（含 `prefixes_count`、`total_ips`、`registered_ips`、`effective_used_ips`、`allocatable_free_ips`、`effective_utilization_rate` 等白名单字段）、`top_utilized_prefixes`（最多 5 条，按利用率倒序，只含前缀、名称、状态、网络类型、容量与利用率字段）、`site_breakdown`（站点、总地址、已用、利用率）与 `forecast_trend`（`day`/`allocated`，最多 14 点），不含逐前缀扁平 `items`、租户、VRF、网关或管理 IP；`network_scope` 仅接受 `business` 与 `all`，其余值返回 400 中文说明且不调用引擎；`GET /api/netops/ipam-subnets/summary/` 返回 `total_subnets`、`total_addresses`、`total_capacity`、`total_used`、`total_reserved`、`total_allocatable_free`、`total_effective_used`、`capacity_prefixes_count`、`excluded_prefixes_count` 与补算的容量利用率，空结果各计数为 0 而不是 `null`；两个接口都按当前账号可见前缀收敛，设备组授权无法映射前缀时返回空统计；只读接口不写事件墙、不修改任何表；`netops-ipam-subnet-analytics` 与 `netops-ipam-subnet-summary` 可反解，`network/tests.py` 的 router 前缀集合断言保持不变；测试全部 mock 引擎函数与可见范围解析，不访问数据库；`netops.network.tests`、`netops.network.test_ipam_utilization` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：已完成（提交 `a2c86f7`）。新增 `GET /api/netops/ipam-subnets/analytics/` 与 `GET /api/netops/ipam-subnets/summary/`，IPAM 页新增「容量与利用率」区块（全量/业务口径切换、容量概览、累计分配趋势、高利用率前缀与站点分布）；`netops.network.tests` 58 条与 `netops.network.test_ipam_utilization` 21 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 430 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## CMDB 接口台账与监控阈值档案（cmdb/interfaces）

- [x] **CMDB 接口台账与监控阈值档案（cmdb/interfaces）** — 已完成（提交 `3b8d12a`）。
  范围：新增 `backend/netops/network/cmdb_interface_ops.py`，对齐引擎 `cmdb_service.list_cmdb_interfaces` 与 `update_interface_monitoring_profile` 的口径：列表按 `has_ip`/`device_id`/`search` 过滤并分页，只投影白名单字段（设备、接口、地址、状态、角色与利用率阈值），不透出密码、SNMP community、Vault 路径、指纹或厂商原始异常；监控阈值写入前本地校验 `interface_role` 枚举与三个百分比（0–100，三者同时提交时要求 warn < high < critical），引擎侧英文阈值错误与「不存在」错误收敛为中文 400/404；`backend/netops/network/views.py` 新增 `CmdbInterfaceListView`（`GET /api/netops/cmdb/interfaces/`，需 `netops.cmdb.view`，只读、不写事件墙）与 `CmdbInterfaceMonitoringProfileView`（`PATCH /api/netops/cmdb/interfaces/<path:interface_id>/monitoring-profile/`，需 `netops.cmdb.manage`，成功与失败都镜像事件墙），`backend/netops/network/urls.py` 以 `path()` 注册，不改变 router 前缀集合；新增 `backend/netops/network/test_cmdb_interfaces.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsCmdb.vue` 新增「接口」页签（筛选条、汇总、接口表格、阈值编辑对话框，`profile_editable=false` 的行禁用编辑）；同提交文档。
  验收：`GET /api/netops/cmdb/interfaces/` 返回 `items`、`total`、`page`、`page_size`、`total_pages`、`summary`（`total`/`with_ip`/`oper_up`/`with_links`）与 `device_options`；`has_ip` 仅接受 true/false，非法值返回 400 中文说明；`page` ≥1、`page_size` 1–100，越界或非整数返回 400 中文说明；返回项只含白名单字段，不含密码、community、Vault 路径、指纹或内部生成列；`PATCH .../monitoring-profile/` 至少提交一个阈值字段，角色必须是 `uplink`/`wan`/`transit`/`server`/`storage`/`management`/`access`/`loopback`/`other`/`unclassified`，百分比必须是 0–100 的数字，三者同时提交时要求 warn < high < critical，否则 400 中文说明；接口不存在返回 404；成功响应回显四个阈值字段并写一条事件墙记录；只读接口不写事件墙、不修改任何表；`network/tests.py` 的 router 前缀集合断言保持不变，两个路由可反解；测试全部使用假连接与 mock 引擎函数，不访问数据库；`netops.network.tests`、`netops.network.test_cmdb_interfaces` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：已完成（提交 `3b8d12a`）。新增 `GET /api/netops/cmdb/interfaces/` 与 `PATCH /api/netops/cmdb/interfaces/<id>/monitoring-profile/`，网络 CMDB 页新增「接口」页签与阈值档案对话框；`netops.network.tests` 58 条、`netops.network.test_cmdb_interfaces` 22 条、`netops.network.test_cmdb_resources` 15 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 430 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 物理资产分类树（assets 的 asset_tree）

- [x] **物理资产分类树（assets 的 asset_tree）** — 已完成（提交 `8160255`）。
  范围：新增 `backend/netops/inventory/asset_tree.py`，对齐引擎 `assets.asset_tree` 的口径，对 `physical_assets` 按「站点 → 资产类型 → 设备类别 → 在线状态」分组计数，生成树源：站点缺失归入 `unassigned` 并显示「未分配站点」，资产类型/设备类别缺失归入 `other`；在线状态优先取关联设备 `devices.status`，缺失时按资产状态回退（`active` → `online`，`inactive`/`maintenance`/`decommissioned` → `offline`，其余 `pending`）；同一资产的多条关联设备行用 `COUNT(DISTINCT pa.id)` 去重，保证一个资产只计一次；只返回分类键与计数，不返回任何资产明细列，不透出密码、SNMP community、Vault 路径、指纹、管理 IP 或 MAC；`backend/netops/inventory/asset_views.py` 新增 `AssetTreeView`（`GET /api/netops/assets/tree/`，需 `netops.device.view`，只读、不写事件墙），`backend/netops/inventory/urls.py` 以 `path()` 注册，不改变 router 前缀集合；新增 `backend/netops/inventory/test_asset_tree.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsServers.vue` 新增「资产分类树」区域（el-tree 展示站点/类型/类别/在线状态与计数，点击叶子按站点与资产类型回填台账筛选）；同提交文档。
  验收：`GET /api/netops/assets/tree/` 返回 `items`（节点含 `id`/`kind`/`label`/`count`/`children`，`kind` 依次为 `site`/`asset_type`/`device_category`/`online_status`）、`total` 与 `generated_at`；`total` 等于所有 `site` 节点 `count` 之和，且每个父节点 `count` 等于其子节点 `count` 之和；站点按名称排序且 `unassigned` 恒排最后；在线状态子节点按 `online`/`offline`/`pending`/`unknown` 顺序排列；缺失站点、类型与类别分别落到 `unassigned` 与 `other` 且带中文标签；返回体与执行的 SQL 均不含密码、community、Vault 路径、指纹、管理 IP 或 MAC 列；只读接口不写事件墙、不修改任何表；`netops-asset-tree` 可反解且 `inventory/tests.py` 的 router 前缀集合断言保持不变；测试全部使用假连接，不访问数据库；`netops.inventory.tests`、`netops.inventory.test_asset_tree` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：已完成（提交 `8160255`）。新增 `GET /api/netops/assets/tree/` 与服务器资产页「资产分类树」面板；`netops.inventory.tests` 41 条、`netops.inventory.test_asset_tree` 13 条、`netops.inventory.test_inventory_summary` 10 条与 `netops.inventory.test_asset_summary` 9 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 430 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 库存总量概览（interfaces 的 inventory/summary）

- [x] **库存总量概览（interfaces 的 inventory/summary）** — 已完成（提交 `0bc51a2`）。
  范围：新增 `backend/netops/inventory/inventory_summary.py`，对齐引擎 `interfaces.api_get_inventory_summary` → `InventoryRepository.get_inventory_summary` 的口径，对 `devices` 与 `interfaces` 做只读计数：设备总数、接口总数、运行状态为 `up` 的接口数、其余接口数（`down` 口径 = 总数 − up）与 CRC/FCS 错误累计和；CRC 口径改为汇总 `interface_telemetry_1m.fcs_sum`，因为本仓库 schema 的 `interfaces` 表没有上游端点查询的 `crc_errors` 列，照抄会直接报错；只返回计数，不返回任何设备或接口明细列，不透出管理 IP、MAC、凭据引用与厂商原始异常；`backend/netops/inventory/asset_views.py` 新增 `InventorySummaryView`（`GET /api/netops/inventory/summary/`，需 `netops.device.view`，只读、不写事件墙），`backend/netops/inventory/urls.py` 以 `path()` 注册，不改变 router 前缀集合；新增 `backend/netops/inventory/test_inventory_summary.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsOverview.vue` 增加「库存总量」区块（设备/接口/up/下联与 CRC 错误计数，数据来自该接口）；同提交文档。
  验收：`GET /api/netops/inventory/summary/` 返回 `devices_count`、`interfaces_count`、`interfaces_up_count`、`interfaces_down_count`、`total_crc_errors` 与 `generated_at`；`interfaces_down_count` 恒等于 `interfaces_count - interfaces_up_count` 且不为负；`total_crc_errors` 在无遥测或全为 NULL 时返回 0 而不是 `null`；`up` 判定按 `LOWER(TRIM(COALESCE(oper_status, ''))) = 'up'`，大小写与首尾空白不影响计数；返回体与执行的 SQL 均不含密码、community、Vault 路径、指纹、MAC 或管理 IP 列；只读接口不写事件墙、不修改任何表；`netops-inventory-summary` 可反解且 `inventory/tests.py` 的 router 前缀集合断言保持不变；测试全部使用假连接，不访问数据库；`netops.inventory.tests`、`netops.inventory.test_inventory_summary` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：已完成（提交 `0bc51a2`）。新增 `GET /api/netops/inventory/summary/` 与网络运维概览页「库存总量」面板；`netops.inventory.tests` 41 条、`netops.inventory.test_inventory_summary` 10 条与 `netops.inventory.test_asset_summary` 9 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 430 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。CRC 口径改为汇总 `interface_telemetry_1m.fcs_sum`。

## 物理资产概览（assets 的 asset_summary）

- [x] **物理资产概览（assets 的 asset_summary）** — 已完成（提交 `6160a94`）。
  范围：新增 `backend/netops/inventory/asset_summary.py`，对齐引擎 `assets.asset_summary` 的口径，对 `physical_assets` 做只读聚合：总数、按资产类型（服务器/网络设备）、按状态、按厂商（前 10）、按站点、按部门、按在线状态、按平台与按严重度（`critical`/`major`/`warning`/`healthy`）计数，以及保修临期数量；在线状态优先取关联设备 `devices.status`，缺失时回退资产状态；严重度按离线/退服、维护、保修临期或库存/待上线、其余健康四档判定；只返回聚合计数，不返回任何资产明细列，杜绝密码、SNMP community、Vault 路径与指纹字段外泄；`backend/netops/inventory/asset_views.py` 新增 `AssetSummaryView`（`GET /api/netops/assets/summary/`，需 `netops.device.view`，只读、不写事件墙），`soon_days` 1–365 默认 90，非法或越界返回 400 中文说明；`backend/netops/inventory/urls.py` 以 `path()` 注册，不改变 router 前缀集合；新增 `backend/netops/inventory/test_asset_summary.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsServers.vue` 顶部统计卡改为接口数据并新增「资产概览」区域（类型/在线状态/严重度/厂商/站点/部门分布与保修临期提示）；同提交文档。
  验收：`GET /api/netops/assets/summary/` 返回 `total`、`by_type`（`server`/`network_device`）、`by_status`、`by_vendor`（`value`/`count`，最多 10 项）、`by_site`（`value`/`count`，最多 20 项）、`by_department`、`by_online_status`、`by_platform`、`by_severity`（四个键齐全）、`warranty_expiring_soon`、`warranty_soon_days` 与 `generated_at`；严重度只统计 `network_device` 与 `server` 两类资产，未知严重度值被忽略；`soon_days` 非整数或不在 1–365 返回 400 中文说明；返回体与执行的 SQL 均不含密码、community、Vault 路径或指纹列；只读接口不写事件墙、不修改任何表；`netops-asset-summary` 可反解且 `assets/servers/` 等既有路由不变；测试全部使用假连接，不访问数据库；`netops.inventory.tests`、`netops.inventory.test_server_assets`、`netops.inventory.test_asset_summary` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：已完成（提交 `6160a94`）。新增 `GET /api/netops/assets/summary/` 与服务器资产页「资产概览」面板；`netops.inventory.tests` 41 条、`netops.inventory.test_server_assets` 19 条与 `netops.inventory.test_asset_summary` 9 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 428 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 备份覆盖（config_backup_runner 的 devices-with-backups）

- [x] **备份覆盖（config_backup_runner 的 devices-with-backups）** — 已完成（提交 `e43d6d2`）。
  范围：新增 `backend/netops/config/coverage.py`，对齐引擎 `config_backup_runner.list_devices_with_backups` 的口径，复用 `config_backup_command_service` 的厂商/平台默认命令别名与 `is_config_backup_candidate` 判定：只纳入「厂商默认备份命令命中」或「已发布平台配置含 `get_running_config` 动作」的网络设备，服务器资产（`physical_assets.asset_type` 为 `server`/`host`/`physical_server`）一律排除；按设备聚合 `config_snapshots` 计数与最近备份时间，已备份设备优先、按最近备份时间倒序、再按主机名排序，未备份设备也返回，便于操作员发起首次备份；支持 `search`（主机名/管理 IP/站点名模糊）、`site_id`（含 `unassigned`）、`asset_type`、`device_category`、`device_role` 过滤与 `page`/`page_size` 分页；返回站点/资产类型/设备类别/角色四级树（节点带 `branch` 筛选分支）与站点/类型/类别/角色筛选选项计数；只返回白名单字段，不透出厂商原始异常、凭据或内部 ID；`backend/netops/config/views.py` 新增 `ConfigBackupCoverageView`（`GET /api/netops/backup-coverage/`，需 `netops.config.view`，只读、不写事件墙），`backend/netops/config/urls.py` 以 `path()` 注册，不改变 router 前缀集合；新增 `backend/netops/config/test_coverage.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsConfigBackup.vue` 新增「备份覆盖」页签（筛选条、站点树、覆盖表格、未备份提示与分页）；同提交文档。
  验收：`GET /api/netops/backup-coverage/` 返回 `items`（`id`/`hostname`/`ip_address`/`platform`/`status`/`site_id`/`site_name`/`site_code`/`asset_type`/`device_category`/`device_role`/`backup_count`/`latest_backup`）、`total`、`page`、`page_size`、`summary`（`total`/`backed`/`unbacked`）、`options`（`sites`/`asset_types`/`device_categories`/`device_roles`，各含 `value`/`label`/`count`）与 `tree`（`id`/`kind`/`label`/`count`/`branch`/`children`，根节点 `kind=root`）；服务器资产与无默认命令且无已发布备份动作的设备不出现在结果中；`site_id=unassigned` 只返回站点未分配的设备且不追加绑定参数；`page` ≥1、`page_size` 1–100，越界或非整数返回 400 中文说明；只读接口不写事件墙、不修改任何表；`config/tests.py` 的 router 前缀集合断言保持不变，`netops-config-backup-coverage` 可反解；测试全部使用假连接与桩判定函数，不访问数据库；`netops.config.tests`、`netops.config.test_backup_stats`、`netops.config.test_coverage` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：已完成（提交 `e43d6d2`）。新增 `GET /api/netops/backup-coverage/` 与「备份覆盖」页签；`netops.config.tests` 82 条、`netops.config.test_backup_stats` 11 条与 `netops.config.test_coverage` 19 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 428 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 配置备份统计概览（config_backup_runner 的 backup-stats）

- [x] **配置备份统计概览（config_backup_runner 的 backup-stats）** — 已完成（提交 `8b9d156`）。
  范围：新增 `backend/netops/config/backup_stats.py`，对齐引擎 `config_backup_runner.get_backup_stats` 的口径，直接从 `config_snapshots`、`config_backup_runs`、`config_backup_run_devices` 聚合：今日备份口径（优先执行台账，台账为空时回退快照并给出未观测设备数）、近 N 日按日趋势（`scheduled`/`manual`/`other`）、快照总数、已备份设备数、存储占用字节、设备维度备份次数与最近一次触发、最近 N 条快照；统一排除服务器资产（`physical_assets.asset_type` 为 `server`/`host`/`physical_server`），只返回统计口径字段，不透出凭据、存储路径或引擎异常；`backend/netops/config/views.py` 新增 `ConfigBackupStatsView`（`GET /api/netops/backup-stats/`，需 `netops.config.view`，不写事件墙），`history_days` 1–30、`recent_limit` 1–50、`device_limit` 1–1000、`device_offset` ≥0，越界或非整数返回 400 中文说明；`backend/netops/config/urls.py` 以 `path()` 注册，不改变 router 前缀集合；新增 `backend/netops/config/test_backup_stats.py`；`frontend/src/api/modules/netops.js` 增加封装，`frontend/src/views/netops/NetopsConfigBackup.vue` 顶部统计卡改为真实数据并新增「备份概览」页签（今日口径、近 7 日趋势、设备备份覆盖表格与最近备份）；同提交文档。
  验收：`GET /api/netops/backup-stats/` 返回 `today`（`total`/`scheduled`/`manual`/`success`/`failed`/`skipped`/`unobserved`）、`today_source`（`ledger` 或 `snapshot`）、`daily_history`（`date`/`scheduled`/`manual`/`other`/`total`）、`history_days`、`total_snapshots`、`total_devices_backed`、`storage_bytes`、`device_stats`（`id`/`hostname`/`ip_address`/`platform`/`status`/`backup_count`/`latest_backup`/`last_trigger`）与 `device_stats_total`、`recent_backups`（`id`/`device_id`/`hostname`/`vendor`/`timestamp`/`trigger`/`author`/`tag`/`size`）、`generated_at`；执行台账有当日记录时 `today_source=ledger` 且 `unobserved=0`，台账为空时回退快照口径并统计在线未备份设备数；服务器资产在所有统计查询中被排除；`history_days`、`recent_limit`、`device_limit`、`device_offset` 越界或非整数返回 400 中文说明；只读接口不写事件墙、不修改任何表；`config/tests.py` 的 router 前缀集合断言保持不变，`netops-config-backup-stats` 可反解；测试全部使用假连接，不访问数据库；`netops.config.tests`、`netops.config.test_backup_stats` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：已完成（提交 `8b9d156`）。新增 `GET /api/netops/backup-stats/` 与「备份概览」页签；`netops.config.tests` 82 条与 `netops.config.test_backup_stats` 11 条带内存上限通过，`manage.py check` 无问题，`npm run build` 生成 428 个压缩变体，改动文件 UTF-8 与乱码扫描无异常。

## 知识导入作业与企业 SOP/本地官方文件导入（ingestion_pipeline_service、enterprise_sop_import_service、local_official_file_import_service）

- [x] **知识导入作业与企业 SOP/本地官方文件导入（ingestion_pipeline_service、enterprise_sop_import_service、local_official_file_import_service）** — 已完成（提交 `153ea28`）。
  范围：新增 `backend/netops/knowledge/ingestion.py`，包装引擎 `ingestion_pipeline`（`list_jobs_page`、`get_job`、`request_cancel`、`retry_job`）、`enterprise_sop_import_service.import_enterprise_sop_file` 与 `local_official_file_import_service.import_local_official_file`，把 `IngestionPipelineError`/`EnterpriseSopImportError`/`LocalOfficialFileImportError`/`SourceRegistryError` 的错误码映射为中文提示并保留 400/403/404/409/413/503 状态码；作业与错误明细按白名单投影，剔除 `tenant_id`/`owner_id`/`fencing_token`/`idempotency_key`/`lease_owner` 等内部字段；`backend/netops/knowledge/views.py` 新增 `KnowledgeIngestionJobViewSet`（router 前缀 `knowledge/ingestion/jobs`，含 `list`、`retrieve`、`errors`、`cancel`、`retry`）与 `KnowledgeIngestionImportViewSet`（router 前缀 `knowledge/ingestion`，含 `enterprise-sop`、`official-file` 两个上传动作），读需 `netops.knowledge.view`，取消/重试/导入需 `netops.knowledge.manage`，写操作镜像事件墙；`backend/netops/knowledge/urls.py` 注册两个新前缀并同步 `backend/netops/knowledge/tests.py` 的精确前缀集合断言；新增 `backend/netops/knowledge/test_ingestion.py`；`frontend/src/api/modules/netops.js` 补齐封装，`frontend/src/views/netops/NetopsKnowledge.vue` 新增「导入任务」页签（作业表格、状态/阶段/进度、取消与重试、错误明细抽屉、企业 SOP 与本地官方文件上传对话框）；同提交文档。
  验收：`GET /api/netops/knowledge/ingestion/jobs/`（以及 `/api/netops/knowledge/ingestion/jobs/{id}/`、`.../errors/`、`.../cancel/`、`.../retry/`、`/api/netops/knowledge/ingestion/enterprise-sop/`、`/api/netops/knowledge/ingestion/official-file/`）透传 `execution_state`/`phase`/`job_kind`/`search`/`page`/`page_size`，返回 `{items,total,page,page_size}` 分页结构与作业白名单字段，`page` ≥1、`page_size` 1–100，越界返回 400 中文说明；`GET .../jobs/{id}/` 返回作业详情，不存在 404；`GET .../jobs/{id}/errors/` 返回 `{code,safe_message,phase,item_id,source_id,attempt_no,retryable,occurred_at,correlation_id}` 白名单，不透出内部关联 ID；`POST .../jobs/{id}/cancel/` 需 `confirm=true` 且需 `manage`，引擎拒绝取消返回 409 中文说明；`POST .../jobs/{id}/retry/` 仅允许失败作业，重复调度 409、预算耗尽 409，成功返回子作业 ID；`POST .../enterprise-sop/` 接收 multipart 文件（`file` 字段）与 `title`/`vendor`/`product_family` 等元数据，强制 INTERNAL 分类，外部 URL 或非 INTERNAL 分类返回 403 中文说明，超过 20 MB 返回 413；`POST .../official-file/` 接收 multipart 文件与 `source_url`/`source_kind`/`vendor`/`product_family`/`terms_review_status`/`version_scope`/`evidence_url`，条款复核未完成返回 403、证据 URL 与规范 URL 不一致返回 403、超过 20 MB 返回 413；本地 `backend/netops/engine/docs/` 目录缺失导致 CAT-001 官方来源白名单不可用时，`official-file` 返回 503 中文说明而不透出原始英文异常（企业 SOP 路径不依赖白名单，可正常导入）；`knowledge/tests.py` 前缀集合断言加入 `knowledge/ingestion` 与 `knowledge/ingestion/jobs` 且七个路由可反解，`rbac_permissions` 读为 `netops.knowledge.view`、写为 `netops.knowledge.manage`；测试全部 mock 引擎函数与文件内容，不触达数据库、网络或真实文件系统；`netops.knowledge.tests`、`netops.knowledge.test_ingestion` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：已完成（提交 `153ea28`）。新增导入作业与企业 SOP/本地官方文件导入接口与「导入任务」页签；`netops.knowledge.test_ingestion` 28 条与 `netops.knowledge.tests` 61 条带内存上限通过，`manage.py check` 与 `npm run build` 通过；本地缺少 CAT-001 白名单，`official-file` 仅验证到 503 预检分支。

## 告警关联分析、风暴、投递追踪与生命周期试算（alert_control_service）

- [x] **告警关联分析、风暴、投递追踪与生命周期试算（alert_control_service）** — 已完成（提交 `424592c`）。
  范围：新增 `backend/netops/monitoring/alert_analysis.py`，包装引擎 `alert_control_service` 的 `correlate_alerts`、`suppress_dependency_alerts`、`detect_storm`、`rank_rca_candidates`、`compute_health`、`check_no_data`、`transition_state` 纯函数，做参数收敛、告警/拓扑边字段白名单、结果中文化与限流（告警 500、拓扑边 2000、`limit` 200）；`backend/netops/monitoring/views.py` 在 `AlertViewSet` 上新增 `GET alerts/{id}/correlations/`、`GET alerts/{id}/deliveries/`、`GET alerts/storms/`、`POST alerts/analyze-batch/`、`POST alerts/health-evaluate/`、`POST alerts/dry-run/` 六个动作（不新增 router 前缀），全部只读、需 `netops.alert.view`，不写告警状态、不发通知、不镜像事件；新增 `backend/netops/monitoring/test_alert_analysis.py`；`frontend/src/api/modules/netops.js` 补齐封装，`frontend/src/views/netops/NetopsAlerts.vue` 增加「关联分析」页签（风暴判定、依赖抑制、关联关系、RCA 候选、风暴快照）与详情抽屉的关联关系/通知投递区块；同提交文档。
  验收：`POST /api/netops/alerts/analyze-batch/` 返回 `alerts`（含 `is_suppressed`/`suppression_type`/`suppression_type_label`/`root_alert_id`）、`correlations`（`correlation_type` + 中文 `correlation_label`、`confidence`、`evidence`）、`storm`（`is_storm`/`alert_count`/`site_count`/`type_count`/`top_sites`/`top_types`）与 `rca_candidates`，固定 `external_calls=0` 且不打开数据库连接；`alerts` 缺 `id`、非数组、超过 500 条、单字段超 256 字符返回 400 中文说明；`correlation_window_seconds`/`storm_window_seconds` 1–86400、`storm_threshold` 1–100000，越界或非整数 400；`edges` 缺端点的条目被跳过，超过 2000 条 400；`POST /api/netops/alerts/health-evaluate/` 返回 `health.state` + 中文 `state_label`、`evidence`、`no_data` 与阈值，布尔参数只接受 true/false/1/0/yes/no/on/off，非法值 400；`POST /api/netops/alerts/dry-run/` 返回 `state`/`state_label`/`emit`/`event`/`reason`/`counters` 与空 `side_effects`，未知 `state` 400；`GET alerts/{id}/correlations/` 与 `GET alerts/{id}/deliveries/` 在告警不存在时 404 中文说明，`limit` 1–200 否则 400，投递接口按渠道给出最近一次状态摘要且不透出 `error_summary` 以外的敏感字段；`GET alerts/storms/` 的 `status` 仅接受 `open`/`closed`/`all`，非法值 400，`all` 不加 `WHERE status` 条件；`monitoring/tests.py` 前缀集合断言不变、六个新路由可反解且 `rbac_permissions` 均为 `netops.alert.view`；测试全部 mock 引擎函数与数据库连接，不触达数据库、设备或通知渠道；`netops.monitoring.tests`、`netops.monitoring.test_alert_analysis` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.monitoring.test_alert_analysis` 28 + `netops.monitoring.tests` 110 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 426 个压缩变体，8 个改动文件 UTF-8 与乱码扫描无异常。

## CMDB 统一资源检索、租户目录与字段权威质量（cmdb_service）

- [x] **CMDB 统一资源检索、租户目录与字段权威质量（cmdb_service）** — 已完成（提交 `ba2873f`）。
  范围：新增 `backend/netops/network/cmdb_resource_ops.py`，包装引擎 `cmdb_service` 的 `list_resource_search`、`list_tenants`、`get_field_authority_quality`，做参数白名单与返回字段投影，并批量补充设备标签；`backend/netops/network/views.py` 新增 `CmdbResourceViewSet`（router 前缀 `cmdb-resources`，含 `list` 与 `tenants`、`field_authority` 两个只读动作），全部需 `netops.cmdb.view`，不提供字段权威回填（引擎回填会改台账，不在此只读波次暴露）；`backend/netops/network/tests.py` 前缀集合与路由反解同步更新；新增 `backend/netops/network/test_cmdb_resources.py`；`frontend/src/api/modules/netops.js` 补齐封装，`frontend/src/views/netops/NetopsCmdb.vue` 新增「资源检索」页签（关键词/检索字段/匹配方式/站点/资产类型/生命周期/标签筛选、标签列与分页）与字段权威质量卡片；同提交文档。
  验收：`GET /api/netops/cmdb-resources/` 透传 `q`/`search_field`/`search_mode`/`site_id`/`asset_type`/`device_category`/`vendor`/`platform`/`status`/`lifecycle_status`/`tag_ids`/`tag_match_all`/`page`/`page_size`，返回分页结构与资源白名单字段（设备/台账 ID、主机名、资产标签、序列号、资产类型、类别、角色、厂商、型号、平台、管理/业务 IP、在线状态、生命周期、站点与接口/链路计数）以及只含 `id`/`category`/`code`/`label`/`label_zh`/`color` 的标签列表，不透出凭据、团体名或引擎原始异常；`search_field` 与 `search_mode` 非法返回 400 中文说明，`tag_ids` 支持数组与逗号/分号/中文逗号分隔且去重、最多 100 个，`page_size` 上限 500；`GET /api/netops/cmdb-resources/tenants/` 只返回 `id`/`name`/`description`；`GET /api/netops/cmdb-resources/field-authority/` 返回中文问题标签、计数与去重处置建议，且明确 `backfill_exposed=false`；`network/tests.py` 前缀集合断言同步更新且三个新路由可反解；测试全部 mock 引擎函数与数据库连接；`netops.network.tests`、`netops.network.test_cmdb_resources` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.network.tests` 58 + `netops.network.test_cmdb_resources` 15 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 424 个压缩变体，10 个改动文件 UTF-8 与乱码扫描无异常。

## 知识目录版本导入与回滚（catalog_version_service）

- [x] **知识目录版本导入与回滚（catalog_version_service）** — 已完成（提交 `aa88c8f`）。
  范围：新增 `backend/netops/knowledge/catalog_versions.py`，包装引擎 `catalog_version_service` 的 `list_catalog_versions`、`preview_catalog_version`、`import_catalog_version`、`rollback_catalog_version`，把 `CatalogVersionError` 的 `CATALOG_VERSION_*`/`STALE_ACTIVE_VERSION`/`ALIAS_*`/`BUNDLE_*` 等错误码映射为中文提示并保留 400/403/404/409/503 状态码；`backend/netops/knowledge/views.py` 在 `KnowledgeCatalogViewSet` 上新增 `GET catalog/versions/`、`POST catalog/versions/preview/`、`POST catalog/versions/import/`、`POST catalog/versions/{version_id}/rollback/`（不新增 router 前缀），读与预览需 `netops.knowledge.view`，导入与回滚需 `netops.knowledge.manage` 并镜像事件墙；新增 `backend/netops/knowledge/test_catalog_versions.py` 覆盖白名单投影、确认开关、乐观锁与错误映射；`frontend/src/views/netops/NetopsKnowledge.vue` 产品目录页签增加「目录版本」区域（版本列表、Diff 预览、导入、回滚），API 封装补齐；同提交文档。
  验收：版本列表返回版本元数据白名单（`version_id`/`version`/`content_hash`/`active`/`is_seed`/`model_count`/`alias_count`/`created_by`/`created_at`）与审计摘要，剔除租户标识与模型/别名正文；预览返回 `valid`/`can_import`/`validation.errors`/`baseline`/`candidate`/`diff`（计数、`total_changes`、`truncated`、条目按实体/动作/关键字段投影）；导入必须 `confirm=true` 否则 400，`expected_active_version_id` 不一致 409，重复版本同内容 409 `CATALOG_VERSION_NOOP`、不同内容 409 `CATALOG_VERSION_CONFLICT`；回滚必须 `confirm=true`，目标不存在 404，目标即当前 409，`expected_active_version_id` 不一致 409；引擎异常不透出原始英文细节；导入与回滚镜像事件墙；`knowledge/tests.py` 前缀集合断言不变、四个新路由可反解；测试全部 mock 引擎函数；`netops.knowledge.tests`、`netops.knowledge.test_catalog_versions` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.knowledge.tests` 61 + `netops.knowledge.test_catalog_versions` 15 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 424 个压缩变体，8 个改动文件 UTF-8 与乱码扫描无异常。

## 知识目录自定义集合（catalog_collection_service）

- [x] **知识目录自定义集合（catalog_collection_service）** — 已完成（提交 `ef61bff`）。
  范围：新增 `backend/netops/knowledge/collections.py`，包装引擎 `catalog_collection_service` 的 `collection_boundary`、`list_custom_collections`、`create_custom_collection`、`update_custom_collection`、`archive_custom_collection`，把 `CatalogCollectionError` 的 `COLLECTION_*` 错误码映射为中文提示并保留 400/403/404/409 状态码；`backend/netops/knowledge/views.py` 新增 `KnowledgeCollectionViewSet`（`knowledge/collections` 路由，动作 `boundary`/`list`/`create`/`partial_update`/`archive`），读需 `netops.knowledge.view`、写需 `netops.knowledge.manage`，写操作镜像事件墙（审计写入器沿用引擎 `audit_writer` 回调）；`backend/netops/knowledge/tests.py` 前缀集合与路由反解同步更新，新增 `test_catalog_collections.py` 覆盖分页/白名单/校验/冲突/归档；`frontend/src/views/netops/NetopsKnowledge.vue` 产品目录页签增加「自定义集合」区域（列表、新建、编辑、归档，显示只读边界与临时存储提示），API 封装补齐；同提交文档。
  验收：`GET knowledge/collections/boundary/` 返回官方目录只读与自定义集合租户隔离的边界声明；列表支持 `status` 过滤（`all`/`draft`/`active`/`disabled`/`archived`），非法值 400；创建校验 `code` 为 3–64 位小写 slug、`name` 1–128、`description` ≤1024、`acl` 仅允许 `allowed_roles`/`allowed_user_ids`/`allowed_site_ids`/`deny_roles`/`deny_user_ids` 且各 ≤500 项、`catalog_model_refs` ≤500 项，服务端权威字段（`collection_kind`/`is_official`/`official`/`source_artifact`）一律拒绝；重复 `code` 409、更新不存在 404、已归档更新 409、`expected_updated_at` 不一致 409；归档必须带 `confirm=true`，否则 400；响应只返回白名单字段（ID、code、名称、说明、状态、ACL、型号引用、只读标记、可改字段、创建/更新时间、操作者与审计摘要），不透出租户标识与引擎原始异常；列表 `items` 不含 `tenant_id`；`knowledge/tests.py` 前缀集合断言同步更新且新路由可反解；测试全部 mock 引擎函数与数据库连接；`netops.knowledge.tests`、`netops.knowledge.test_catalog_collections` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.knowledge.tests` 61 + `netops.knowledge.test_catalog_collections` 19 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 424 个压缩变体，10 个改动文件 UTF-8 与乱码扫描无异常。

## 知识来源版本与刷新观测（knowledge_v1_source_service）

- [x] **知识来源版本与刷新观测（knowledge_v1_source_service）** — 已完成（提交 `e41aed7`）。
  范围：扩展 `backend/netops/knowledge/sources.py`，包装引擎 `list_source_versions`、`list_source_refresh_observations`、`get_source_refresh_status`，提供来源版本列表（分页、排序白名单）、刷新观测列表（`limit` 上限 200、分页）与刷新健康摘要；`backend/netops/knowledge/views.py` 在 `KnowledgeSourceViewSet` 上新增 `GET sources/<id>/versions/`、`GET sources/<id>/refresh-observations/`、`GET sources/<id>/refresh-status/` 三个动作（不新增 router 前缀）；`backend/netops/knowledge/tests.py` 增加路由、分页、白名单与错误映射测试；`frontend/src/views/netops/NetopsKnowledge.vue` 知识来源页签增加「版本」「刷新观测」「刷新状态」抽屉，API 封装补齐；同提交文档。
  验收：读接口需 `netops.knowledge.view`；来源不存在返回 404 中文说明，引擎 `SourceRegistryError` 的 403/404/409 保留状态码，其他异常按通用边界转 502；版本列表按 `fetched_at` 倒序分页，`page` 1–100000、`page_size` 1–100，越界返回 400；刷新观测 `limit` 1–200，`page_size` 不超过 `limit`；响应只返回白名单字段（版本：ID、来源、抓取时间、内容哈希、字节数、解析器、ETag、Last-Modified、抓取地址、内容类型、HTTP 状态、校验方式、错误码、状态；观测：检查时间、请求方法、HTTP 状态、结果、检测类型、内容哈希、字节数、版本信号、替换地址），不透出正文、原始内容、租户标识与引擎原始异常；刷新状态返回健康度、最近检查时间/结果/检测类型、错误码、观测计数与最新版本摘要；`knowledge/tests.py` 前缀集合断言不变、三个新路由可反解；测试全部 mock 引擎函数与数据库连接；`netops.knowledge.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：已完成（提交 `e41aed7`）。新增三个只读接口与来源详情抽屉；`netops.knowledge.tests` 61 条、`test_source_lifecycle` 16 条通过，`manage.py check` 无问题，`npm run build` 成功。

## 设备平台自动识别链（platform-detect）

- [x] **设备平台自动识别链（platform_identification_service）** — 已完成（提交 `953ae14`）。
  范围：扩展 `backend/netops/platforms/services.py`，新增 `detect_platform_device`，对齐引擎识别链：有 `observations` 时走 `identify_device`（含冲突落库），否则依次尝试 `identify_device_from_snmp` → `identify_device_from_inventory` → `identify_device_live`，并按 `source` 生成中文提示；新增 `PlatformDetectError` 把引擎 `PlatformRegistryError` 的 `DEVICE_NOT_FOUND`/`DEVICE_SCOPE_DENIED`/`IDENTIFICATION_DRIVER_UNSUPPORTED`/`IDENTIFICATION_COMMAND_FAILED` 映射为中文 404/403/409/502，不透出引擎原文；响应只返回白名单字段（设备、来源、版本、厂商、解析平台、连接驱动、状态、建议与已选档案），不透出 CLI 原始输出。`backend/netops/platforms/views.py` 在 `PlatformRegistryViewSet` 上新增 `POST devices/<device_id>/platform-detect/` 动作（权限 `netops.platform.view`，不新增 router 前缀）。`backend/netops/platforms/tests.py` 增加路由、权限映射、链路顺序、错误映射与白名单测试；`frontend/src/views/netops/NetopsPlatforms.vue` 识别对话框增加「自动识别」按钮与来源/提示展示，API 封装补齐；同提交文档。
  验收：`observations` 非空时只调用 `identify_device`，空对象/空字符串按未提供处理；自动链按 SNMP → 库存 → CLI 顺序短路，前一步返回结果即停止；返回 `success`/`data`/`message` 三段，`source` 为 `snmp_live`/`snmp_inventory` 时给出中文跳过 CLI 提示；设备不存在 404、越权 403、驱动无识别命令 409、识别命令失败 502，文案为中文；`observations` 最多 20 条、单条 ≤100000 字符，`platform_code` ≤64，违反返回 400；`platforms/tests.py` 路由与权限断言通过；测试全部 mock 引擎函数，不触达数据库与设备；`netops.platforms.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。

  结果：`netops.platforms.tests` 68 + `netops.core.tests` 35 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 424 个压缩变体，9 个改动文件 UTF-8 与乱码扫描无异常。

## MIB 符号目录分页与模块删除

- [x] **MIB 符号目录分页与模块删除（snmp_mib_service）** — 已完成（提交 `c62ccd2`）。
  范围：扩展 `backend/netops/monitoring/mib_ops.py`，新增符号目录分页（`count_mib_nodes` + `search_mib_nodes` 的 `offset`/`category` 参数，`public` 只含 Standard、`private` 只含注册网络与安全厂商）、厂商选项（`list_mib_node_vendors`）与模块删除（`delete_mib`，删除前确认模块存在并提交事务）；新增 `backend/netops/monitoring` 两个 plain path 视图（`monitoring/mibs/nodes/`、`monitoring/mibs/<mib_id>/` 的 DELETE，不新增 router 前缀）；新增测试；`frontend/src/components/netops/NetopsMibRepository.vue` 增加「符号目录」页签（分类切换、厂商筛选、关键词、分页与厂商下拉）与模块删除按钮；API 封装与同提交文档。
  验收：读接口需 `netops.monitoring.view`，删除需 `netops.monitoring.manage` 并镜像事件墙，失败镜像 `mirror_failure`；`category` 仅接受 `public`/`private`，非法值 400 中文说明；`q` ≤128、`vendor` ≤64、`page` 1–100000、`page_size` 10–100，越界返回 400；`private` 分类按注册网络与安全厂商收敛，未知厂商返回空结果而非全量；删除不存在模块返回 404，删除成功返回模块名与释放节点数；响应只返回白名单字段（节点名、OID、模块、厂商、语法、访问、状态、说明、推荐方式），不透出 MIB 原文、导入运行 ID 或引擎原始异常；`monitoring/tests.py` 前缀集合断言不变、新路由可反解；测试全部 mock 引擎函数与数据库连接；`netops.monitoring.test_mib_repository` 与 `netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.monitoring.test_mib_repository` 40 + `netops.monitoring.tests` 110 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 424 个压缩变体，10 个改动文件 UTF-8 与乱码扫描无异常。

## IPAM 事件触发增量刷新

- [x] **IPAM 事件触发增量刷新（ipam_event_refresh_service）** — 已完成（提交 `9b9329e`）。
  范围：新增 `backend/netops/network/ipam_event_ops.py` 适配层，包装引擎 `ipam_event_refresh_service.classify_network_event` 与 `ingest_network_change_event`，提供事件分类、设备解析（ID / 管理 IP / 主机名）、去抖与动作映射，按 `allowed_resource_scope(asset/update)` 校验设备行范围，事件记录从引擎 `audit_events` 读取；新增 `backend/netops/network/ipam_event_views.py` 两个 plain path 视图（`ipam/events/ingest/`、`ipam/events/`，不新增 router 前缀）；新增 `backend/netops/network/test_ipam_events.py`；`frontend/src/views/netops/NetopsIpam.vue` 增加「事件增量刷新」卡片（事件类型与设备选择、原始消息、去抖时间、注入按钮、结果条与触发记录表）；API 封装与同提交文档。
  验收：接口需 `netops.ipam.manage`，注入成功后镜像事件墙，失败镜像 `mirror_failure`；`event_type` 仅接受 `config_change`/`link_state_change`/`lldp_change`/`device_reboot` 或留空/`auto`（按 `raw_message` 识别），非法值返回 400 中文说明；`device_id`/`device_ip`/`hostname` 至少一项，IP 非法、消息超过 2000 字符、去抖时间超出 0–300 返回 400；设备解析不到返回 `accepted=false` 中文原因而非 5xx；范围按 `allowed_resource_scope(asset/update)` 收敛，越权返回 403；`config_change` 失效 IPAM 前缀索引并排队接口刷新，`device_reboot` 排队拓扑与接口刷新，其余事件排队拓扑刷新；去抖命中不写审计；记录分页按可见设备收敛、扫描上限 500 行并返回截断标记；`network/tests.py` 前缀集合断言不变、两个新路由可反解；测试全部 mock 引擎函数与数据库连接；`netops.network.test_ipam_events` 与 `netops.network.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.network.test_ipam_events` 24 + `netops.network.tests` 58 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 424 个压缩变体，10 个改动文件 UTF-8 与乱码扫描无异常。

## 服务器 Web 访问入口管理

- [x] **服务器 Web 访问入口管理（pam_web_service / asset_web_access_profiles）** — 已完成（提交 `fe4c986`）。
  范围：新增 `backend/netops/inventory/web_profile_ops.py` 适配层，包装引擎 `pam_web_service.replace_asset_web_profiles` 的校验与加密落库语义，提供访问入口列表、新增、更新与删除，按 `allowed_resource_scope(asset/view|update)` 校验资产行范围，并只返回白名单字段；新增 `backend/netops/inventory/web_profile_views.py` 两个 plain path 视图（`assets/servers/<id>/web-profiles/`、`assets/servers/<id>/web-profiles/<profile_id>/`，不新增 router 前缀）；新增 `backend/netops/inventory/test_web_profiles.py`；`frontend/src/views/netops/NetopsServers.vue` 详情抽屉增加「Web 访问入口」区块（列表、新增/编辑对话框、删除确认，按 `netops.device.manage` 显示写操作）；API 封装与同提交文档。
  验收：读接口需 `netops.device.view`，写接口需 `netops.device.manage` 并镜像事件墙；协议仅 http/https、端口 1–65535、路径须以 `/` 开头且不含控制字符与双斜杠、凭据模式仅 inherit_asset/independent、入口名称 ≤100 且单资产最多 20 条，违反返回 400 中文说明；同资产协议/端口/路径重复返回 400，凭据引用不存在返回 400 中文说明，资产或入口不存在返回 404；范围按 `allowed_resource_scope(asset/view|update)` 收敛，越权返回 403；密码由引擎加密，响应只返回 `normal_password_set`/`admin_password_set`，不透出明文、密文、租户标识或引擎原始异常；`inventory/tests.py` 前缀集合断言不变、新路由可反解；测试全部 mock 引擎函数与数据库连接；`netops.inventory.test_web_profiles` 与相邻 inventory 模块带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.inventory.test_web_profiles` 33 + `netops.inventory.tests` 41 + `netops.inventory.test_server_assets` 19 + `netops.core.tests` 35 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 424 个压缩变体，10 个改动文件 UTF-8 与乱码扫描无异常。

## 设备采集计划与 NSOT 模板管理

- [x] **设备采集计划与 NSOT 模板管理（collection_plan_service / nsot_collection_preview_service）** — 已完成（提交 `f8b2074`）。
  范围：新增 `backend/netops/monitoring/collection_plan_ops.py` 适配层，包装引擎 `collection_plan_service` 的采集目录、模板目录、NSOT 模板 CRUD、批量筛选选项、批量预览与应用、按 IP 查询计划、设备计划读写与重置，以及 `nsot_collection_preview_service.build_operation_catalog` 的操作目录；新增 `collection-plans` router 前缀与 `CollectionPlanViewSet`（`catalog`、`templates`、`template-detail`、`operation-catalog`、`bulk-options`、`by-ip`、`bulk-preview`、`bulk-apply`、`device-plans`、`device-plans/<device_id>`、`device-plans/<device_id>/reset`）；新增 `backend/netops/monitoring/test_collection_plans.py`；新增 `frontend/src/views/netops/NetopsCollectionPlans.vue`（采集目录与模板、设备计划、批量应用、操作目录四个页签）、API 封装、路由与菜单；同提交文档。
  验收：读接口需 `netops.monitoring.view`，写接口需 `netops.monitoring.manage` 并镜像事件墙；范围按 `allowed_resource_scope(asset/view|update)` 收敛，受限账号无授权设备时返回空结果、写操作 fail-closed 返回 403；模板负载校验（名称必填且 ≤128、`collector_keys` 必须为数组且只接受受支持采集器、描述截断 500）返回 400 中文说明，模板不存在返回 404；批量筛选、操作与快照令牌校验返回 400，快照过期或目标变化返回 409；按 IP 查询非法地址 400、多设备 409、不存在 404；设备计划更新只接受受支持采集器与模板，忽略键单独返回，重置写回角色默认模板；操作目录无权限返回 403、平台 Profile 不存在返回 404；响应只返回白名单字段，不透出凭据、团体名、内部租户标识或引擎原始异常；`monitoring/tests.py` 前缀集合断言同步加入 `collection-plans`；测试全部 mock 引擎函数与数据库连接；`netops.monitoring.tests` 与 `netops.monitoring.test_collection_plans` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.monitoring.test_collection_plans` 35 + `netops.monitoring.tests` 110 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 424 个压缩变体，13 个改动文件 UTF-8 与乱码扫描无异常。

## 设备采集状态与熔断浏览

- [x] **设备采集状态与熔断浏览（collection_status_service）** — 已完成（提交 `c6df4dc`）。
  范围：新增 `backend/netops/monitoring/collection_status_ops.py` 适配层，包装引擎 `collection_status_service.list_collection_status` 与 `collection_status_summary`，按调用者 `allowed_resource_scope(asset/view)` 收敛站点与设备组范围，提供采集器/状态/熔断/设备/站点/关键词筛选与服务端分页，并只返回白名单字段；新增 `CollectionStatusView` 与 `CollectionStatusSummaryView` 两个 plain path 视图（`monitoring/collection-status/`、`monitoring/collection-status/summary/`，不新增 router 前缀）；`NetopsMonitoring.vue` 增加「采集状态」卡片（状态与熔断计数、扫描/队列水位、筛选与分页）；API 封装与同提交文档。
  验收：接口需 `netops.monitoring.view`；范围收敛遵循 `allowed_resource_scope`（两者均为空表示不受限，受限账号无授权设备时返回空结果）；`status` 与 `circuit` 非法值返回 400 中文说明；`page_size` 1–200、默认 50；响应丢弃引擎 `metadata` 与租户标识，错误消息截断；扫描与队列水位仅在范围不受限时返回；`monitoring/tests.py` 前缀集合断言不变、两个新路由可反解；测试全部 mock 引擎函数；`netops.monitoring.tests` 与 `netops.monitoring.test_collection_status` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.monitoring.test_collection_status` 20 + `netops.monitoring.tests` 110 个用例及相邻采集/关联模块用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 422 个压缩变体，6 个改动文件 UTF-8 与乱码扫描无异常。

## IPAM 原生模型目录

- [x] **IPAM 原生模型目录（ipam_native_models_service）** — 已完成（提交 `c380e0c`）。
  范围：新增 `backend/netops/network/ipam_native_ops.py` 适配层，包装引擎 `ipam_native_models_service` 的 VLAN 分组、路由目标与 VRF 绑定、RIR、聚合与 ASN 读写；新增 `ipam-vlan-groups`、`ipam-route-targets`、`ipam-rirs`、`ipam-aggregates`、`ipam-asns` 五个 router 前缀与 `ipam-vlan-groups/assign/`、`ipam-route-targets/vrf-targets/` 两个 action；`NetopsIpam.vue` 增加「IPAM 目录」区块（VLAN 分组、路由目标与 VRF 绑定、RIR/聚合/ASN 三个页签，按权限显示新建与删除）；API 封装与同提交文档。
  验收：读接口需 `netops.ipam.view`，写接口需 `netops.ipam.manage` 并镜像事件墙；VLAN 分组只接受全局或站点范围（站点范围必须带 `scope_id`），VID 范围限 1–4094 且最小值不大于最大值；路由目标名称必须含 `:`；VRF 绑定列表必须是数组、去重且单次上限 200；聚合前缀规范化为网络地址，非法 CIDR 返回 400；ASN 限 1–4294967295；重名、聚合重叠、RIR 仍被引用返回 409 中文提示，对象不存在返回 404；响应只返回白名单字段，不透出内部租户标识或引擎原始异常；`network/tests.py` 前缀集合断言同步加入五个新前缀；测试全部 mock 引擎函数；`netops.network.tests` 与 `netops.network.test_ipam_native` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.network.test_ipam_native` 26 + `netops.network.tests` 58 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 422 个压缩变体，7 个改动文件 UTF-8 与乱码扫描无异常。

## 终端位置漂移历史浏览

- [x] **终端位置漂移历史浏览（endpoint_history）** — 已完成（提交 `0cdaad1`）。
  范围：新增 `backend/netops/network/endpoint_history_ops.py` 适配层，只读查询引擎 `endpoint_history` 表（引擎在 ARP/终端采集检测到接入设备、端口或 VLAN 变化时写入 `drift` 记录），按调用者设备资源范围收敛，提供关键词、漂移类型与时间窗筛选及服务端分页，并把 `network_endpoints` 中同 IP 的当前接入位置作为对照；`IpLocatorViewSet` 增加 `endpoint-history`（GET）action（不新增 router 前缀）；`NetopsIpLocator.vue` 增加「位置漂移」页签（筛选条、漂移前后对照表与分页）；API 封装与同提交文档。
  验收：接口需 `netops.locate.view`；查询按 `allowed_resource_scope(asset/view)` 收敛到授权设备，受限账号无授权设备时返回空结果而不是全量；`page`/`page_size` 服务端分页（`page_size` 上限 200），`keyword` 匹配 IP/MAC/设备 ID，`drift_type` 只接受 `drift`（非法值返回 400 中文说明），`hours` 限定 1–720 的整数时间窗；响应只返回白名单字段（IP、MAC、原/新接入设备与端口、原/新 VLAN、漂移类型、检测时间）与计数，不透出设备管理地址、凭据、团体名或引擎原始异常；`network/tests.py` 前缀集合断言不变、新路由可反解；测试全部 mock 数据库连接；`netops.network.tests` 与 `netops.network.test_endpoint_history` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.network.test_endpoint_history` 16 + `netops.network.tests` 58 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 422 个压缩变体，9 个改动文件 UTF-8 与乱码扫描无异常。

## VLAN 目录观测证据浏览与目录重算

- [x] **VLAN 目录观测证据浏览与目录重算（vlan_discovery_service）** — 已完成（提交 `1bb2417`）。
  范围：新增 `backend/netops/network/vlan_discovery_ops.py` 适配层，包装引擎 `vlan_discovery_service.sync_observed_vlans` 与 `has_live_vlan_observations` 的判定语义，按调用者资源范围聚合单个 VLAN 的观测证据（接口 access/native/allowed、SVI 接口名、`arp_table`、`mac_table`、CLI VLAN 快照），并提供目录重算；`VlanViewSet` 增加 `evidence`（GET，detail）与 `reconcile`（POST，collection）两个 action（不新增 router 前缀）；`NetopsCmdb.vue` VLAN 页签增加「来源证据」抽屉与「重算目录」按钮；API 封装与同提交文档。
  验收：证据接口需 `netops.cmdb.view`，重算需 `netops.cmdb.manage` 并镜像事件墙；VLAN 不存在返回 404；证据按站点与设备资源范围收敛，受限账号只能看到授权站点/设备组的证据，越权访问返回 403；重算只允许全局账号（可选站点）或授权站点内的单站点重算，设备组授权与无授权账号返回 403 中文说明；证据响应只返回白名单字段（设备 ID、主机名、证据来源、接口名、最近观测时间）与计数，不透出设备管理地址、凭据、团体名或引擎原始异常；重算结果只返回观测/新建/更新/删除/关联前缀计数；`network/tests.py` 前缀集合断言不变、新路由可反解；测试全部 mock 引擎函数与数据库连接；`netops.network.tests` 与 `netops.network.test_vlan_discovery_ops` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.network.test_vlan_discovery_ops` 22 + `netops.network.tests` 58 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 422 个压缩变体，9 个改动文件 UTF-8 与乱码扫描无异常。

## 前缀网络类型批量分类与分类统计

- [x] **前缀网络类型批量分类与分类统计（prefix_classification）** — 已完成（提交 `05ca2b1`）。
  范围：新增 `backend/netops/network/prefix_classification_ops.py` 适配层，包装引擎 `ipam_service.batch_update_subnet_network_type` 与 `prefix_discovery_service.get_prefix_classification_summary`，按调用者资源范围收敛到可见前缀集合；`SubnetViewSet` 增加 `classification-summary`（GET）与 `batch-network-type`（POST）两个 action（不新增 router 前缀）；`NetopsIpam.vue` 前缀卡片增加分类统计条与分类筛选、选中前缀批量设置网络类型对话框，并补齐引擎支持的网络类型中文标签；API 封装与同提交文档。
  验收：统计需 `netops.ipam.view`，批量设置需 `netops.ipam.manage` 并镜像事件墙；网络类型必须是引擎 `PREFIX_NETWORK_TYPES` 之一，非法值返回 400 中文说明；`ids` 非空、去重且单次上限 200，可携带 `expected_revisions` 映射做乐观并发控制，修订过期返回 409，前缀不存在返回 404，引用未授权前缀返回 403；统计与批量结果只返回白名单字段，不透出租户内部标识或引擎原始异常；`network/tests.py` 前缀集合断言不变、新路由可反解；测试全部 mock 引擎函数与数据库连接；`netops.network.tests` 与 `netops.network.test_prefix_classification` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.network.test_prefix_classification` 18 + `netops.network.tests` 58 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 422 个压缩变体，5 个改动文件 UTF-8 与乱码扫描无异常。

## WAN 线路探测证据与证据优先 SLA 浏览

- [x] **WAN 线路探测证据与证据优先 SLA 浏览（wan_line_probe_service）** — 已完成（提交 `af52b76`）。
  范围：新增 `backend/netops/monitoring/wan_line_ops.py` 适配层，包装引擎 `wan_line_probe_service` 的 `get_wan_line_sla`、`run_wan_line_probe_once`，并只读查询 `wan_line_quality_slots`、`wan_line_probe_samples` 与 `wan_line_sla_snapshots`；`WanLinkViewSet` 增加 `line-sla`（GET）、`quality-slots`（GET）、`probe-samples`（GET）与 `probe-run`（POST）四个 action（不新增 router 前缀）；`NetopsWan.vue` 详情抽屉增加「证据优先 SLA」区块（窗口切换、SLA 达成与上下界、覆盖率与版本、质量槽表、探测样本表、手动探测）；API 封装与同提交文档。
  验收：读接口需 `netops.wan.view`，手动探测需 `netops.wan.manage` 并镜像事件墙；链路不存在返回 404；`window` 只接受 `h`/`d` 后缀或 `month`，非法窗口返回 400 中文说明；质量槽与探测样本按 `page`/`page_size` 分页（`page_size` 上限 200），样本只返回白名单字段（时间、目标、协议、路径状态、执行状态、时延、丢包、抖动、可计入 SLA 与否、错误类型），不透出 `path_evidence` 原文、结果 JSON、执行器 ID 或凭据；引擎 `RuntimeError`（非 PostgreSQL）映射为 503 中文提示，其他异常经统一边界翻译；测试全部 mock 引擎函数与数据库连接；`netops.monitoring.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.monitoring.tests` 110 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 420 个压缩变体，9 个改动文件 UTF-8 与乱码扫描无异常。

## IPAM 地址池与 DHCP 租约读写、地址冲突检测

- [x] **IPAM 地址池与 DHCP 租约读写、地址冲突检测（ipam_pools / ipam_dhcp_leases）** — 已完成（提交 `8908888`）。
  范围：新增 `backend/netops/network/ipam_pool_lease_ops.py` 适配层，包装引擎 `ipam_service` 的 `list_pools`、`create_pool`、`update_pool`、`delete_pool`、`list_leases`、`create_lease`、`update_lease`、`delete_lease` 与 `detect_conflicts`，按调用者资源范围收敛到可见前缀集合；新增 `ipam-pools`、`ipam-leases` 两个 router 前缀与 `ipam-pools/conflicts/` action；`NetopsIpam.vue` 增加「地址池与租约」区块（地址池表、DHCP 租约表、地址冲突视图）；API 封装与同提交文档。
  验收：读接口需 `netops.ipam.view`，写接口需 `netops.ipam.manage`；地址池与租约的可见范围按 `allowed_resource_scope(asset/view)` 解析的前缀集合收敛，受限账号无授权前缀时返回空结果而不是全量，写操作引用未授权前缀或地址池返回 403/404；创建与更新需校验名称、前缀、起止地址、管理方式、状态、地址与 MAC 格式，非法输入返回 400 中文说明；更新与删除必须带 `expected_revision`，修订号过期返回 409 中文提示；响应只返回白名单字段，不透出引擎原始异常、租户内部标识或凭据；`network/tests.py` 前缀集合断言同步加入 `ipam-pools`、`ipam-leases`，新路由可反解；测试全部 mock 引擎函数与数据库连接；`netops.network.tests` 与 `netops.network.test_ipam_pool_lease` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.network.test_ipam_pool_lease` 37 + `netops.network.tests` 58 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 420 个压缩变体，10 个改动文件 UTF-8 与乱码扫描无异常。

## MAC 地址接入位置定位

- [x] **MAC 地址接入位置定位（FDB 快照 + 拓扑上联 + 反向 ARP/ND 反查）** — 已完成（提交 `d6f664b`）。
  范围：新增 `backend/netops/network/mac_locate_ops.py` 适配层，按当前用户资源范围解析可见设备集合，包装引擎 `ip_locator_service.locate_mac_path`，返回 MAC 命中的交换机端口、VLAN、上联邻居、关联 IP 与追踪步骤；`IpLocatorViewSet` 增加 `locate-mac`（POST/GET）action（不新增 router 前缀）；`NetopsIpLocator.vue` 增加「MAC 定位」页签（MAC 输入、站点筛选、位置表、关联 IP 表与追踪步骤）；API 封装与同提交文档。
  验收：接口需 `netops.locate.operate`；MAC 接受冒号、短横线、点分与裸 12 位十六进制，非法输入返回 400 中文说明；查询范围按 `allowed_resource_scope(asset/view)` 与站点收敛，受限账号无授权范围时返回空结果而不是全量；响应只返回白名单字段（MAC、命中位置、端口、VLAN、上联邻居、关联 IP、追踪步骤与耗时），不透出设备管理地址、团体名、凭据或引擎原始异常；`network/tests.py` 前缀集合断言不变、新路由可反解；测试全部 mock 引擎函数与数据库连接；`netops.network.tests` 与 `netops.network.test_mac_locate` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.network.test_mac_locate` 20 + `netops.network.tests` 58 + `test_ip_locator_actions` 14 + `test_panorama_ops` 11 个用例通过（内存上限 2500 MB），`manage.py check` 无问题，`npm run build` 生成 420 个压缩变体，9 个改动文件 UTF-8 与乱码扫描无异常。

## 设备 SNMP 硬件传感器与采集覆盖浏览

- [x] **设备 SNMP 硬件传感器与采集覆盖浏览（CPU / 内存 / 温度 / 风扇 / 电源 / 光模块）** — 已完成（提交 `aeda882`）。
  范围：新增 `backend/netops/inventory/hardware_sensor_ops.py` 适配层，包装引擎 `snmp_hardware_inventory_service` 的 `list_hardware_sensors`、`list_hardware_capabilities` 与 `list_hardware_discovery_runs`，提供按设备、按部件类别的传感器清单、采集覆盖状态与最近发现记录；`DeviceViewSet` 增加 `hardware-sensors`（GET）、`hardware-capabilities`（GET）与 `hardware-discovery-runs`（GET）三个只读 action（不新增 router 前缀）；设备详情抽屉增加「硬件传感器」对话框（部件类别筛选、传感器表格、覆盖状态与最近发现记录）；API 封装与同提交文档。
  验收：三个接口需 `netops.device.view`；设备不存在返回 404；`component_class` 只接受小写部件类别，`limit` 上限 500；响应只返回白名单字段（传感器名、部件类别、测量类型、单位、最新值、质量、生命周期、发现状态、索引标签、阈值与元数据），不透出凭据、团体名、设备地址或引擎原始异常；`inventory/tests.py` 前缀集合断言不变、新路由可反解；测试全部 mock 引擎函数；`netops.inventory.test_hardware_sensors` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.inventory.test_hardware_sensors` 15 + `netops.inventory.tests` 41 + `test_interface_refresh` 14 + `test_snmp_diagnostics` 15 + `test_operational_data` 25 + `test_stack_members` 20 + `test_tags` 24 个用例通过，`manage.py check` 无问题，`npm run build` 生成 420 个压缩变体，10 个改动文件 UTF-8 与乱码扫描无异常。

## 设备接口清单与状态按需 SNMP 刷新

- [x] **设备接口清单与状态按需 SNMP 刷新（IF-MIB 名称/索引与状态/MAC）** — 已完成（提交 `5cda6af`）。
  范围：新增 `backend/netops/inventory/interface_refresh_ops.py` 适配层，包装引擎 `interface_collection_service.refresh_snmp_interface_inventory`（IF-MIB 接口名称与 ifIndex）与 `refresh_snmp_interface_status`（名称、运行状态、MAC、MTU），把引擎的 `InterfaceInventorySyncError` 稳定错误码收敛为中文 400/502；`DeviceViewSet` 增加 `interfaces/refresh-inventory`（POST）与 `interfaces/refresh-status`（POST）两个 action（不新增 router 前缀）；`NetopsDevices.vue` 设备详情抽屉接口区增加「刷新清单」「刷新状态」按钮；API 封装与同提交文档。
  验收：两个动作需 `netops.device.manage` 并写事件墙（失败写失败事件）；设备不存在返回 404；SNMP 采集关闭、凭据缺失、设备地址缺失、端口非法等配置问题返回 400 中文说明，读取或落库失败返回 502 中文提示；响应只返回设备 ID、主机名、接口数、更新数、MAC 数与截断后的跳过接口名，不含团体名、凭据、设备地址或引擎原始异常；`inventory/tests.py` 前缀集合断言不变、新路由可反解；测试全部 mock 引擎函数与数据库；`netops.inventory.tests` 与 `netops.inventory.test_interface_refresh` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.inventory.test_interface_refresh` 14 + `netops.inventory.tests` 41 + `test_snmp_diagnostics` 15 + `test_operational_data` 25 + `test_stack_members` 20 + `test_tags` 24 个用例通过（需设置 `DATABASE_URL`），`manage.py check` 无问题，`npm run build` 生成 420 个压缩变体，9 个改动文件 UTF-8 与乱码扫描无异常。

## SNMP 型号指标模板管理

- [x] **SNMP 型号指标模板管理（型号指标模板 CRUD、设备绑定与官方预置应用）** — 已完成（提交 `cf81f86`）。
  范围：新增 `backend/netops/monitoring/metric_profile_ops.py` 适配层，包装引擎 `snmp_metric_profile_service` 与 `snmp_preset_service` 的分页列表、模板详情（指标定义 / 接口定义 / 适用范围）、创建、更新、删除、设备绑定与解绑、验证结果登记、官方预置列表与应用；`TelemetryViewSet` 增加 `metric-profiles`（GET/POST）、`metric-profiles/{profile_id}`（GET/PUT/PATCH/DELETE）、`.../devices`（GET）、`.../bind`（POST）、`.../unbind`（POST）、`.../mark-test`（POST）、`official-presets`（GET）、`official-presets/{preset_id}/apply`（POST）action（不新增 router 前缀）；`NetopsSnmp.vue` 增加「指标模板」页签，含筛选、模板编辑、指标/接口定义 JSON 编辑、设备绑定与官方预置应用；API 封装与同提交文档。
  验收：读接口需 `netops.monitoring.view`，写接口需 `netops.monitoring.manage` 并写事件墙（失败写失败事件）；`page_size` 上限 100，非法页码返回 400；模板不存在返回 404，仍被设备绑定时删除返回 409；引擎错误统一翻译为中文，不透出凭据、团体名或真实主机；官方预置只读且未通过验证的预置不能应用；`monitoring/tests.py` 前缀集合断言不变、新路由可反解；测试全部 mock 连接与引擎函数；`netops.monitoring.tests` 与 `netops.monitoring.test_metric_profiles` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.monitoring.test_metric_profiles` 29 + `netops.monitoring.tests` 98 + `test_snmp_module_ops` 27 个用例通过，`manage.py check` 无问题，`npm run build` 生成 420 个压缩变体，10 个改动文件 UTF-8 与乱码扫描无异常。

## 路由邻居 SNMP 采集（BGP / OSPF）

- [x] **路由邻居 SNMP 采集（BGP / OSPF，按设备协议快照落库）** — 已完成（提交 `dc5b9cb`）。
  范围：新增 `backend/netops/network/routing_neighbor_ops.py` 适配层，包装引擎 `routing_neighbor_service.collect_device_routing_neighbors_snmp`（仅 `bgp`/`ospf`），把记录归一化为 `routing_neighbors` 行结构并按引擎语义「成功快照才替换」写入（成功协议先删同设备同协议旧行再插入，`last_updated` 取采集时间）；`IpLocatorViewSet` 增加 `routing-neighbors/collect/{device_id}`（POST）action（不新增 router 前缀）；`NetopsIpLocator.vue` 路由邻居页签增加设备远程选择、协议选择与「采集邻居」按钮；API 封装与同提交文档。
  验收：采集需 `netops.locate.operate` 并写事件墙（失败写失败事件）；`protocol` 只接受 `bgp`/`ospf`，非法值返回 400；设备不存在返回 404；引擎错误（未开启 SNMP、凭据未配置、采集不完整）统一翻译为中文 502，不透出团体名、凭据、主机地址或命令原文；只有成功快照替换事实，失败或 `no_neighbors` 之外的异常不清空已有邻居；`network/tests.py` 前缀集合断言不变、新路由可反解；测试全部 mock 连接与引擎函数；`netops.network.tests` 与 `netops.network.test_ip_locator_actions` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.network.tests` 58 + `test_ip_locator_actions` 14 + `test_routing_neighbor_ops` 22 个用例通过，`manage.py check` 无问题，`npm run build` 生成 420 个压缩变体，9 个改动文件 UTF-8 与乱码扫描无异常。

## 拓扑协议证据浏览与按设备采集

- [x] **拓扑协议证据浏览与按设备采集（OSPF / IS-IS / BGP / 路由表 / 生成树 / 接口描述）** — 已完成（提交 `7e9e0f5`）。
  范围：新增 `backend/netops/monitoring/topology_protocol_ops.py` 适配引擎 `topology_protocol_service`（浏览读 `topology_protocol_observations`，采集调用 `collect_protocol_evidence`）；`TopologyViewSet` 增加 `protocol-evidence`（GET）与 `protocol-evidence/collect/{device_id}`（POST）两个 action（不新增 router 前缀）；`NetopsTopology.vue` 增加「协议证据」抽屉；API 封装与文档同提交。
  验收：浏览需 `netops.topology.view`、采集需 `netops.topology.manage` 并写事件墙（失败写失败事件）；`protocol` 只接受六类协议或 `all`，`page_size` 上限 200，非法值返回 400；观测 JSON 只透出白名单元数据且不返回命令原文与凭据；设备不存在返回 404；`monitoring/tests.py` 前缀集合断言不变；测试全部 mock 连接与引擎函数；`netops.monitoring.test_topology_protocol` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.monitoring.tests` 98 + `test_topology_protocol` 24 + `test_topology_search` 14 个用例通过，`manage.py check` 无问题，`npm run build` 生成 420 个压缩变体，9 个改动文件 UTF-8 与乱码扫描无异常。

## 统一执行历史与执行状态汇总

- [x] **统一执行历史与执行状态汇总（巡检 / Playbook / 配置备份）** — 已完成（提交 `254b431`）。
  范围：在 `backend/netops/automation/execution_history.py` 新增适配层，包装引擎 `execution_history_service.get_execution_history` 与 `get_recent_execution_status_summary`，负责分页/关键词/来源筛选的参数收敛与可见范围翻译；`InspectionViewSet` 增加 `execution-history`、`execution-summary` 两个只读 action（不新增 router 前缀）；`NetopsInspection.vue` 增加「执行历史」页签（24 小时状态卡 + 来源/关键词筛选 + 服务端分页表格）；API 封装与文档同提交。
  验收：两个接口需 `netops.inspection.view`；Playbook 记录需 `netops.playbook.view`，配置备份记录仅网络运维管理员可见；`trigger_type` 只接受 `all|manual|plan|job`，`page_size` 上限 100，关键词上限 200 字符；`automation/tests.py` 前缀集合不变、新增路由可反解；测试全部 mock 引擎函数；`netops.automation.tests` 带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.automation.tests` 147 个用例通过，`manage.py check` 无问题，`npm run build` 生成 420 个压缩变体，9 个改动文件 UTF-8 与乱码扫描无异常。

## 变更工单实施执行联动与实施侧动作

- [x] **变更工单实施执行联动（含指派 / 验证 / 控制表 / 紧急复核 / 时间线 / 工单校验）** — 已完成（提交 `d135c67`）。
  范围：新增 `backend/netops/changeorders/snapshot.py` 承载审批快照（版本 2，覆盖内容、目标设备、命令、窗口、控制表与附件摘要）、变更窗口、执行权限配置、MFA、验证门禁与授权归档；`services.py` 在审批写入快照、进入实施校验 MFA 与独立终审人、完成/回退前校验验证记录，并新增 `assign_implementer` / `record_verification` / `record_emergency_review` / `get_timeline` / `validate_ticket` / `assignment_options`；`collaboration.py` 新增 `upload_control_sheet` 并在附件变更时作废审批、退回初审；`views.py` 暴露 `assignment-options`、`validate-ticket/{order_number}`、`timeline`、`assignment`、`verification`、`control-sheet`、`emergency-review` 七个 action；`automation/playbook_runs.py` 在启动前复核工单单次执行授权（`change_order_authorization_error` + `_consume_change_order_authorization`），并把执行/回滚事实写回 `result_detail`。前端补齐对应 API 与工单详情抽屉动作；文档同提交。
  验收：审批后修改内容/附件/实施人必须让原审批失效并退回初审；进入实施只允许指定实施人、必须 MFA、终审人不能实施；完成/回退前必须有通过的技术验证（配置业务验证时还要业务验证），技术验证人不得是实施人；Playbook 绑定工单执行前校验快照、窗口、实施人、终审独立、MFA、设备范围与冻结命令，任一不符终止执行并写回 `authorization_failed` 事实；只读动作需 `netops.change.view`，写动作需 `netops.change.manage`；`changeorders` 与 `automation` 模块测试带内存上限通过，`manage.py check` 与 `npm run build` 通过，中文源码 UTF-8 无乱码。
  结果：`netops.changeorders.tests` 77 + `netops.automation.tests` 136 + `rbac.test_permission_surface` 13 通过，`manage.py check` 无问题，`npm run build` 生成 420 个压缩变体。

## R10 · AI 分析 / 用量 / 审计（默认关闭）

- [x] **AI 分析与只读用量审计** — 已完成（提交 `09cf4f0`）。
  范围：新增 `backend/netops/knowledge/{ai_analysis_ops.py,ai_analysis_views.py}` 与 `ai/analysis/{command,config,diff,alarm}/`、`ai/usage/`、`ai/audit/`、`ai/status/` 七个 path 视图（不新增 router 前缀）；包装引擎四类异步分析服务，用量聚合 `ai_usage_daily`，审计读 `ai_outbound_audits` 与 `audit_events`；Prompt 中心页增加「AI 分析 / 用量 / 审计」区块与关闭态提示。
  验收：分析接口在 `AI_ENABLED` 未开启时直接 403 中文提示，绝不触达模型；分析权限 `aiops.chat.analyze`，用量 `aiops.chat.view`，审计 `aiops.audit.view`，状态接口不要求网络运维权限；用量按天与场景聚合、成本保留 6 位小数；审计支持 `outbound`/`events` 两种来源与分页；测试全部 mock 连接与引擎函数。
  结果：`netops.knowledge.test_ai_analysis` 24 + `test_prompt_center` 24 + `tests` 61 通过，`rbac.test_permission_surface` 13 通过，`manage.py check` 无问题，`npm run build` 生成 420 个压缩变体。

## R9 · AI Prompt 中心

- [x] **Prompt 内容维护与版本发布** — 已完成（提交 6d9913a）：`ai/prompts` 列表/详情/新建/更新/版本/发布/审计/补齐与 `/netops/prompts` 页面落地；24 + 61 个 knowledge 用例、check 与前端构建通过。
  范围：新增 `backend/netops/knowledge/{prompt_ops.py,prompt_views.py}` 与 `ai/prompts` router（引擎 Prompt Manager 无 CRUD，直接参数化 SQL 维护 `ai_prompt`/`ai_prompt_version`）；页面含统计卡、筛选条、编辑器、版本历史与发布、变更审计。
  验收：读取需 `netops.knowledge.view`、写入需 `netops.knowledge.manage`；`code` 创建后不可改、重复创建 400、`output_schema` 必须为 JSON 对象；每次保存追加版本并递增当前版本号，发布历史版本复制为新的当前版本并记录 `restored_from_version`；创建/更新/发布/补齐写事件墙；`knowledge/tests.py` 前缀集合包含 `ai/prompts`；测试全部 mock 连接。

## R8 · 服务器资产（physical_assets 读面）

- [x] **服务器资产只读台账** — 已完成（提交 752fffe）：`assets/servers` 列表/详情/选项与 `/netops/servers` 页面落地；19 + 41 个 inventory 用例、check 与前端构建通过。
  范围：新增 `backend/netops/inventory/{asset_ops.py,asset_views.py}` 与三个 path 视图（不新增 router 前缀）；查询 `physical_assets`，支持 `asset_type`（默认 server）、关键词、站点、状态、生命周期、厂商、角色、纳管标记与排序；页面 `/netops/servers` 含统计卡、筛选条、分页表格与详情抽屉。
  验收：权限 `netops.device.view`；只 SELECT 白名单列并在返回前再次裁剪，密码/团体名/Vault 路径/指纹不外泄；不存在资产返回 404；`inventory/tests.py` 前缀集合断言不变；测试全部 mock 连接，不访问数据库。

## R7 · IP 诊断 / 连通性探测 / NSOT 同步 / 路由上下文

- [x] **IP 定位扩展动作** — 已完成（提交 0da5563）：`diagnose`/`probe`/`nsot-sync`/`routing-contexts` 四个 action 与三个页签落地；14 + 58 个 network 用例、check 与前端构建通过。
  范围：`IpLocatorViewSet` 增加 `diagnose`（POST）、`probe`（POST）、`nsot-sync`（POST）、`routing-contexts`（GET）四个 action，包装 `diagnose_service.run_diagnose_async`、`connectivity_service.run_probe_async`、`ip_locator_service.run_unified_nsot_sync`、`ipam_routing_context_service.list_device_routing_contexts`；页面增加「路径诊断」「连通性探测」「路由上下文」页签。
  验收：不新增 router 前缀（`network/tests.py` 集合断言不变）；诊断与探测需 `netops.locate.operate`，NSOT 同步需 `netops.ipam.manage` 并写事件墙，路由上下文需 `netops.locate.view`；参数缺失/协议或探测类型非法/端口越界返回 400；异步引擎函数经独立线程 `asyncio.run` 桥接；测试全部 mock 引擎函数。

## R6 · 故障影响面与只读处置建议

- [x] **故障影响面 / 处置建议** — 已完成（提交 52392f3）：`impact`/`playbooks` 只读接口与抽屉区块落地；7 + 98 个 monitoring 用例、check 与前端构建通过。
  范围：`IncidentViewSet` 增加 `impact`（GET，`sync` 可选）与 `playbooks`（GET）两个 action，包装 `monitoring_incident_service.get_incident_impact`/`recommend_incident_playbooks`；详情抽屉增加「影响面」「处置建议」区块。
  验收：两个 action 复用 `netops.incident.view`，事件不存在返回 404；处置建议响应固定 `policy.automatic_execution=false` 且不提供执行按钮；测试 mock 引擎函数，不访问数据库。

## R5 · 原生指标查询

- [x] **指标可用性 / 最新值 / 区间 / 白名单** — 已完成（提交 b2b229d）：`metrics` 路由与设备抽屉指标区块落地；13 + 98 个 monitoring 用例、check 与前端构建通过。
  范围：新增 `backend/netops/monitoring/metric_views.py` 与 `metrics` router；经 `metric_provider.provider_from_environment` 暴露 `availability`/`latest`/`range`，并在无 `metric_key` 时返回 `ALLOWED_METRICS` 清单；设备详情抽屉增加指标区块。
  验收：未知指标或空 `asset_id` 返回 400；区间起止颠倒或超过 7 天返回 400；provider 构造失败返回 503；`monitoring/tests.py` 前缀集合包含 `metrics`；测试全部 mock provider，不访问 VictoriaMetrics 或数据库。

## R4 · 出向探测

- [x] **出向探测状态 / 目标 / 历史 / 执行** — 已完成（提交 868f349）：`outbound-probes` 状态/目标 CRUD/历史/出口快照/手动执行落地，新增 `/netops/outbound` 页面；22 + 98 个 monitoring 用例、check 与前端构建通过。
  范围：新增 `backend/netops/monitoring/outbound_views.py` 与 `outbound-probes` router；包装 `outbound_probe_service.get_outbound_status`/`list_outbound_targets`/`upsert_outbound_target`/`delete_outbound_target`/`get_outbound_target_history`/`record_outbound_egress_snapshot`/`detect_egress_ip`/`run_outbound_probe_once`；新增页面 `/netops/outbound` 与菜单入口。
  验收：读操作需 `netops.monitoring.view`，写操作需 `netops.monitoring.manage` 并写事件墙；目标名 1-100 字符、探测类型/分组枚举、HTTP URL 与端口范围校验失败返回 400；未启用探测节点时状态与手动执行返回 503；目标历史区间超过 7 天或起止颠倒返回 400；`monitoring/tests.py` 前缀集合包含 `outbound-probes`；目标 CRUD 测试全部 mock 引擎，不发起真实探测。

## R3 · WAN 分组与报表

- [x] **WAN 链路分组与报表** — 已完成（提交 daf8850）：`wan-link-groups` 与 `wan-reports` 路由、分组合并更新与成员校验、报表生成/详情/导出标记，页面新增两个页签；18 + 98 个 monitoring 用例、check 与前端构建通过。
  范围：新增 `wan-link-groups`（列表/详情/新建/更新，引擎无删除）与 `wan-reports`（列表/详情/生成/导出标记）两个 router；包装 `wan_p1_service.list_wan_link_groups`/`upsert_wan_link_group`/`generate_wan_report`/`list_wan_reports`/`get_wan_report`/`mark_wan_report_exported`；页面新增「链路分组」「报表」页签与生成/详情抽屉。
  验收：分组写操作需 `netops.wan.manage` 并写事件墙，非法模式/重复成员/多主成员返回 400，更新时合并未提交字段；报表生成需 manage，非法类型或区间返回 400，导出标记对未完成报表返回 404；`monitoring/tests.py` 前缀集合包含两个新前缀；只读角色 403。

## R2 · WAN 写操作（链路 / 电路 / SLA / 端点 / 归档 / 测试）

- [x] **WAN 链路与电路写操作** — 已完成（提交 1a259d1）：`wan-links` 增删改、`circuit`（GET/PUT）、`sla`（GET/PUT）、`endpoints`、`endpoint-history`、`archive`、`test-config`、`test` 全部落地，页面新增链路表单与抽屉电路/SLA/端点/历史区块；23 + 13 + 98 个 monitoring 用例、check 与前端构建通过。
  范围：包装 `wan_link_service.upsert_wan_link`/`delete_wan_link`/`test_wan_link_configuration`/`test_wan_link_collection` 与 `wan_circuit_service.save_wan_circuit`/`get_wan_circuit_sla`/`upsert_wan_circuit_sla_policy`/`replace_wan_circuit_endpoints`/`list_wan_circuit_endpoint_history`/`archive_wan_circuit`；写操作镜像事件墙，异步引擎函数经 `_run_async` 桥接。
  验收：写操作需 `netops.wan.manage`；配置版本冲突返回 400 `configuration_version_conflict`，SLA 缺版本返回 `policy_version_required`；端点替换要求整数 `expected_version`；删除/归档不存在链路返回 404；创建/更新/删除/电路/SLA/端点/归档均写事件墙；只读角色 403；页面链路表单在编辑时锁定设备与接口并提示走端点接口。

## R1 · WAN 只读分析面（选项 / 驾驶舱 / 关联事件 / 重算）

- [x] **WAN 关联分析与驾驶舱** — 已完成（本提交）：`wan-links/options`、`wan-links/cockpit`、`wan-correlations` 列表/详情与 `recompute`，页面新增「关联分析」页签与证据抽屉；13 + 98 个 monitoring 用例、check 与前端构建通过。
  范围：包装 `wan_link_service.list_wan_link_options`、`wan_p2_service.get_wan_cockpit`、`list_wan_correlation_events`、`get_wan_correlation_event`、`recompute_wan_correlations`；页面筛选、证据抽屉与重算按钮。
  验收：筛选与分页透传；事件详情带证据；重算需 `netops.wan.manage` 并写事件墙；只读角色看不到重算按钮且接口 403。

## P0 · Wave 5 剩余

- [x] **巡检报告导出** — 已完成（本提交）：Excel/HTML/JSON/PDF 接口与页面入口。
- [x] **巡检趋势图** — 已完成（本提交）：`GET .../inspection/trends/?days=` 与页面 ECharts 折线，按天取最后一次巡检。
- [x] **巡检关联规则管理** — 已完成（本提交）：`inspection_correlation_rules` 增加优先级与 5 条默认规则，规则 CRUD 接口/页面标签页，启停即时清空引擎缓存，命中结果进入详情与报告。
  范围：关联风险规则（`inspection_correlation_rules`）CRUD 接口与页面标签页；巡检执行时按规则从指标/发现生成 `correlated_risks_json`。
  验收：规则启停、优先级、命中结果进入报告与详情；权限 `netops.inspection.view/manage`；测试覆盖规则匹配与停用。
- [x] **Playbook 工单 MFA 复核与命令级比对** — 已完成（本提交）：绑定工单的非预演执行要求 TOTP 或 10 分钟最近验证，比对工单冻结命令与 `execute` 阶段渲染命令，差异拒绝并写审计，详情展示 MFA 时间与逐设备差异，启动前复核快照漂移。
- [x] **Playbook 审批快照哈希** — 已完成（提交 24042c7）：绑定工单或含审批门的执行创建时写入规范化 SHA-256，启动前重算并复核阶段/设备/变量/并发/工单命令漂移；执行详情展示哈希；118 个自动化用例与迁移验证通过。
  范围：为绑定变更工单或含审批门的执行生成规范化审批快照哈希（执行定义、设备、变量、并发与工单冻结命令），执行启动前重新计算并复核。
  验收：审批后修改阶段、设备、变量或工单命令会拒绝启动；旧执行无哈希不误伤；测试覆盖哈希稳定与漂移。

## P1 · 资产、凭据与配置管理

- [x] **交换机堆叠成员档案与 SNMP 对账** — 已完成（提交 79b9d5b）：新增成员列表/含历史、SNMP 对账、导入预览/幂等提交与同槽位更换接口，设备详情新增堆叠成员区块与导入/对账/更换交互，冲突说明中文化并镜像事件墙；41 + 12 + 15 + 24 + 20 个 inventory 用例、check 与前端构建通过。
  范围：包装引擎 `stack_member_service` 的成员列表、导入预览/提交、SNMP 对账与成员更换；设备详情新增堆叠成员区块与导入/对账/更换交互；导入复用引擎的行校验、冲突检测与幂等提交，错误信息中文化。
  验收：已关联物理资产的设备可列出活动成员与历史成员；导入预览返回新增/更新/不变/冲突计数，存在冲突时不能提交；提交成功写引擎审计并镜像事件墙；SNMP 对账区分匹配、缺失、序列号不一致与未登记机箱，且不改写人工维护字段；成员更换校验新序列号非空、不与旧序列号相同且未被其他成员占用；权限 `netops.device.view/manage`；分模块测试、check 与前端构建通过。

- [x] **设备主动发现与差异回链** — 已完成（提交 907e37b）：新增单台同步发现与批量入队接口、设备页行内发现与多选批量发现，失败时只返回通用中文提示；12 个新用例、inventory 41 个用例、check 与前端构建通过。
  范围：包装引擎 `discovery_service.DiscoveryService`（单台同步发现）与 `job_service.create_job`（批量发现入队）；`DeviceViewSet` 新增 `discover` 与 `discover-batch` 动作并写事件墙；设备页新增行内「发现」与多选批量发现；测试与文档。
  验收：单台发现校验设备存在，返回 `{success, device_id, discovery_run_id, reconciliation_run_id, observations, findings, authoritative_write}`；引擎失败时返回 `success=false` 与通用中文提示，不回显底层异常；批量发现去重后 1–50 台，创建 `discovery` 作业（步骤 connect/collect/normalize/reconcile、并发 ≤10、超时 600 秒）并返回 `{job_id,status,device_ids,device_count}`；权限 `netops.device.manage`，模块开关 `inventory`；发现只读、不修改设备权威字段，结果进入对账发现；分模块测试、check 与前端构建通过。

- [x] **设备 SNMP 系统信息与 LLDP 诊断** — 已完成（提交 84d25cd）：对已纳管设备只读读取 MIB-2 系统标量与 LLDP 邻居，逐项容错并限制 LLDP 等待约 35 秒；凭据缺失返回 `unsupported` 与中文提示且不泄露凭据；设备页新增诊断弹窗与行操作，15 个用例、check 与前端构建通过。
  范围：`inventory/snmp_diagnostics.py`（凭据归一、系统标量与 LLDP 异步采集、超时上限）、`DeviceViewSet` 的 `snmp-diagnostics` 动作与事件墙、前端 API、设备页诊断对话框、测试与文档。
  验收：只接受已纳管设备；缺少或未配置 SNMP 凭据返回 `unsupported` 与中文说明且不泄露凭据；系统标量逐项容错，LLDP 超时/失败标记 `failed`；结果包含 sysName/sysDescr/sysObjectID/位置/联系人/uptime 与邻居表；页面可发起诊断并展示系统信息与邻居；权限 `netops.device.view`；分模块测试、check 与前端构建通过。

- [x] **网络运维审计事件浏览、详情与导出** — 已完成（提交 66594f1）：新增引擎审计分页检索/详情/统计/动态选项/CSV 导出接口与「网络审计」页面，权限码 `netops.audit.view` 授予管理员、审计员与只读访客；22 个审计用例、check 与前端构建通过。
  范围：`core/audit_ops.py`（筛选校验、统计与选项查询、CSV 生成）、`NetopsAuditEventViewSet` 与路由、权限码/角色/菜单、`NetopsAudit.vue` 页面、测试与文档。
  验收：按分类/级别/状态/时间范围/关键词筛选并分页；详情返回解析后的 `details/before/after`；统计返回总数/24 小时/高风险/失败拒绝，选项接口返回动态分类、级别与状态计数；CSV 导出带 BOM 且单次上限 2000 条；菜单仅对有 `netops.audit.view` 的账号可见；不新增迁移；分模块测试、check 与前端构建通过。

- [x] **标签目录管理与使用统计** — 已完成（提交 55789f2）：标签定义详情/创建/更新/删除、使用统计与内置标签初始化接口落地，读写权限拆分；新增 `/netops/tags` 页面与菜单，统计卡、筛选、CRUD 与「平台维护」只读标识；24 个标签用例、check 与前端构建通过。
  范围：`inventory/tag_ops.py`（编码格式、文本长度与排序/优先级校验）、`TagViewSet` 的详情/CRUD/统计/初始化动作与权限、测试、`NetopsTags.vue` 页面、路由与菜单。
  验收：标签编码 1–96 位且符合小写命名规则、创建后不可改；系统标签不可编辑/删除，使用中的标签删除被拒并返回中文提示；统计返回定义/已用/未用/已分配设备与分类计数；初始化内置标签幂等；写操作镜像事件墙；分模块测试、check 与前端构建通过。
  范围：`inventory/tag_ops.py`（编码格式、文本长度与排序/优先级校验）、`TagViewSet` 的详情/CRUD/统计/初始化动作与权限、测试、`NetopsTags.vue` 页面、路由与菜单。
  验收：标签编码 1–96 位且符合小写命名规则、创建后不可改；系统标签不可编辑/删除，使用中的标签删除被拒并返回中文提示；统计返回定义/已用/未用/已分配设备与分类计数；初始化内置标签幂等；写操作镜像事件墙；分模块测试、check 与前端构建通过。
- [x] **配置合规基线与审计发现** — 已完成（提交 d3028d8、206b040）：新增 `/api/netops/compliance/` 概览、规则、发现分页/详情/跟进与执行审计接口，页面提供得分、发现筛选与跟进抽屉、规则基线与运行记录；复用 `netops.config.view/manage` 并写事件墙；修复引擎已解决发现重开与 `accepted_risk` 保持；14 个合规用例、check 与前端构建通过。
  范围：接入引擎 `compliance_service` 的内置合规规则、未关闭发现、概览与执行审计；新增 `/api/netops/compliance/` 接口与 `/netops/compliance` 页面（合规得分、未关闭问题、规则基线、发现跟进）。
  验收：规则首次访问幂等补齐；发现按级别/状态/分类/关键字分页筛选；更新状态/负责人/备注写事件墙；执行审计支持全部或指定设备；读写权限映射 `netops.config.view/manage`；分模块测试与前端构建通过。
- [x] **凭据轮换遗留任务跨进程收敛** — 已完成（提交 d1d513c）：调度器每分钟收敛 `queued/preflight/running` 轮换任务；超时排队任务自动重派，执行中断任务标记 `manual_intervention`、失败目标写说明并释放凭据锁；新增 `NETOPS_ROTATION_QUEUED_TIMEOUT` 与 `NETOPS_ROTATION_RUN_TIMEOUT`。
  范围：轮换恢复服务、调度器任务、线程入口复用、环境变量文档。
  验收：排队任务重派一次、执行中断进入人工核对、无遗留任务时不写库；37 个资产用例与 check 通过。
- [x] **配置模板直接下发** — 已完成（提交 f73a815）：新增 `POST /config-templates/{id}/push/`，仅已发布模板、≤20 台、`confirm` 必填，逐台解析凭据以配置模式执行，可选保存启动配置，单台失败隔离；下发记录落表并提供查询；模板页新增下发对话框与记录；迁移 `netops_core.0023`。
  范围：模板下发服务、权限与事件墙、下发记录表、页面入口。
  验收：未发布/未确认/敏感参数/渲染失败被拒绝；逐台成功与失败隔离；保存命令按平台执行；79 个配置用例、check 与前端构建通过。
- [x] **设备批量导入与连通性测试** — 已完成（本提交）：UTF-8 CSV 模板与导入、逐行校验/独立事务、跳过或更新重复设备、dry-run、错误清单下载；列表/详情提供 ICMP+TCP、SSH 登录与 SNMP sysName 测试，结果写审计。
- [x] **设备导入后台任务化** — 已完成（本提交）：新增 `async=true` 后台导入（25 MB/20000 行）与 `import-jobs` 列表/详情接口，任务状态、计数与错误持久化；调度器收敛排队/执行超时任务；页面新增后台导入选项并轮询结果；迁移 `netops_core.0024`。
  范围：大文件导入后台线程、任务记录与轮询、超时收敛。
  验收：同步/后台共用校验与落库逻辑；超时任务标记失败；测试与构建通过。
- [x] **凭据密码轮换** — 已完成（本提交）：凭据双阶段滚动改密与回滚、失败重试、任务历史与逐设备状态；自动轮换计划、影响预览、到期列表，调度器按本地时间每日触发并去重通知。
- [x] **配置 Diff 报告审批流** — 已完成（本提交）：报告生成冻结分析、待审批列表与统计、生成人回避的审批/驳回、30 天过期与通过后导出，权限与事件墙审计；迁移 `netops_core.0008`。
- [x] **模板下发备份与自动回滚** — 已完成（本提交）：下发前在同一会话抓取运行配置、写正式 `config_snapshots` 快照并计算 unified diff；下发/保存失败时自动回滚备份配置（≤2000 行），记录回滚状态、快照 ID 与差异计数；页面新增备份/回滚选项与结果列；迁移 `netops_core.0025`。
  范围：下发前备份、配置差异、失败自动回滚与记录展示。
  验收：备份失败拒绝下发；回滚结果可追踪；测试与构建通过。
- [x] **配置漂移与模板治理补齐** — 已完成（本提交）：漂移通知策略与发送记录、模板版本历史/审批/发布、非草稿禁改、TextFSM 删除文件名确认、搜索敏感原文管理员开关；迁移 `netops_core.0009`。
  范围：漂移告警通知（复用通知渠道）、模板版本历史/审批/下发、TextFSM 删除管理员二次确认、配置搜索敏感原文展示控制。
  验收：通知可配置开关；模板非草稿不可改；敏感原文需权限。
- [x] **备份作业独立队列** — 已完成（本提交）：手动/定时备份统一写入 `queued`，worker 原子领取执行；启动收敛、排队/执行超时、排队取消与运行中取消登记，页面显示排队/取消状态；迁移 `netops_core.0010`。
  范围：手动备份从 web 请求内移到 worker 队列，避免重启留下 `running` 记录；页面显示排队状态。
  验收：重启后状态可恢复；测试覆盖超时/取消。

## P2 · 监控、Telemetry 与告警

- [x] **SNMP 采集器配置校验** — 已完成（提交 985652e）：新增采集器最近编译配置校验接口与 SNMP 页「配置校验」入口；14 个新用例、`netops.monitoring.tests` 98 个用例、check 与前端构建通过。
  范围：包装引擎 `monitoring_compiler.validate_artifact` 与本地 `collector_compile_service`，新增 `POST /api/netops/telemetry/snmp-collectors/{id}/validate/`，校验采集器最近一次编译配置的清单版本、制品路径与文件完整性；SNMP 采集器列表新增「配置校验」入口；测试与同提交文档。
  验收：采集器不存在或尚无编译配置返回 404 中文说明；清单缺少 `schema_version` 返回 `MANIFEST_SCHEMA_MISSING`，清单版本与记录不一致返回 `MANIFEST_VERSION_MISMATCH`，制品路径为空返回 `ARTIFACT_PATH_MISSING`，制品缺失/校验失败返回引擎 `CompileError` 代码，无法读取返回 `ARTIFACT_UNREADABLE`；返回 `{collector_id,config_version,status,valid,errors,manifest_schema_version,checksum,checked_files}` 且不暴露内部文件路径；只读不写数据、不写事件墙；权限 `netops.monitoring.view`；前端可一键校验并看到中文结果；分模块测试、check 与前端构建通过。

- [x] **SNMP 模块与变体校验、测试与发布** — 已完成（提交 18c7910）：新增模块校验/测试/发布与变体测试/发布接口和 SNMP 页操作入口；27 个新用例、`netops.monitoring.tests` 98 个用例、check 与前端构建通过。
  范围：包装引擎 `monitoring_compiler.validate_oid_config` 与本地 `snmp_service`，新增模块校验/测试/发布与变体测试/发布动作（`telemetry/modules/{id}/validate|test|publish/`、`telemetry/module-variants/{id}/test|publish/`）；SNMP 页模块与变体列表新增校验、测试、发布入口并展示结果；测试与同提交文档。
  验收：模块校验汇总所有启用变体的 OID 配置，无启用变体返回 `MODULE_HAS_NO_ENABLED_VARIANT`，非法配置返回 `VARIANT_OID_CONFIG_INVALID:<variant_key>:<code>` 且不泄露 OID 原文；变体测试返回 `{variant_id,status,samples,duration_seconds,snmp_retries,oid_metric_count,error_code}`，模块测试返回 `{module_id,status,variant_count,samples,duration_seconds,error_code,errors}`；发布前要求校验通过，成功后变体写 `PUBLISHED` 且启用、模块启用并提交，失败不改写数据；不存在返回 404；校验需 `netops.monitoring.view`，测试与发布需 `netops.monitoring.manage` 并镜像事件墙；前端可校验/测试模块、测试/发布变体并看到中文结果；分模块测试、check 与前端构建通过。

- [x] **出向探测报表预览与导出** — 已完成（提交 038945a）：报表预览/导出新增 outbound 类型与监控页入口；35 + 19 个报表用例、`netops.monitoring.tests` 98 个用例、check 与前端构建通过。
  范围：在监控报表预览与导出中增加 `outbound` 类型，包装引擎 `fetch_outbound_report_data` 与 `generate_outbound_report`，新增 `GET /api/netops/monitoring/export/outbound/` 并扩展 `report-data`；报表按 `keyword`/`isp`/`target_type` 筛选，展示探测目标近期延迟、丢包、健康等级与采样状态；监控页预览对话框与导出下拉增加出向探测入口；测试与同提交文档。
  验收：`report_type=outbound` 与 `format=xlsx`/`csv` 可用；`keyword` ≤128，`isp` ≤64，`target_type` 仅接受 `ICMP`/`HTTP`/`TCP`（不区分大小写）；预览返回 `{report_type,summary,options,items,total,page,page_size,generated_at,filters}`，`options` 提供 `isps` 与 `target_types`，明细按白名单裁剪并在适配层分页，`page_size` 1–200 默认 50；导出返回文件下载与 `X-Report-Format`，文件名清洗；无探测结果时仍返回/导出目标清单，指标留空；权限 `netops.monitoring.view`，导出写事件墙 `netops.monitoring.export`；前端可切换出向探测、按 ISP/类型筛选/翻页并导出；分模块测试、check 与前端构建通过。

- [x] **SNMP MIB 资源库浏览与节点检索** — 已完成（提交 59987c9）：新增 MIB 列表/详情/节点检索/内置重建接口与 SNMP 页签；25 个新用例、`netops.monitoring.tests` 98 个用例、check 与前端构建通过。
  范围：包装引擎 `snmp_mib_service` 的分页列表、仓库统计、模块详情与跨库 OID 节点检索，复用 `snmp_preset_service` 在空库时补齐内置 MIB 并提供重置接口；SNMP 采集页新增「MIB 资源库」页签（筛选、统计、详情抽屉、节点检索与内置重建）；测试与同提交文档。
  验收：`GET /api/netops/monitoring/mibs/` 支持 `search`（≤128）、`vendor`（≤64）、`status`（`parsed`/`zero_node`/`failed`/`unresolved_oid`）、`page` ≥1 与 `page_size` 10–100（默认 40），空库自动补齐内置 MIB，返回 `{items,total,page,page_size,stats}`；列表项不含 MIB 原文；`GET .../mibs/{id}/` 返回模块元数据与按 OID 排序的符号节点（最多 500 条，含 `node_total`/`truncated`，描述截断），不存在返回 404；`GET .../mibs/nodes/search/?query=` 要求非空关键词（≤128），`scope` 取 `all`/`node`，`limit` 1–200 默认 50，返回节点名称、OID、模块、厂商、语法、访问类型与推荐采集方式；`POST .../mibs/reset-builtin/` 要求 `netops.monitoring.manage`，重建内置 MIB 并写事件墙，失败返回通用中文提示；读取权限 `netops.monitoring.view`；前端页签可筛选、翻页、查看节点树、跨库检索并重建内置库；分模块测试、check 与前端构建通过。

- [x] **监控报表预览与筛选** — 已完成（提交 a631ba0）：新增报表预览接口与监控页预览对话框；17 个新用例、`netops.monitoring.tests` 98 个用例、check 与前端构建通过。
  范围：包装引擎 `monitoring_export_service.fetch_devices_report_data` 与 `fetch_interfaces_report_data`，新增 `GET /api/netops/monitoring/report-data/`（`report_type` 取 `devices`/`interfaces`，支持与导出相同的筛选与 `page`/`page_size`）；监控总览新增「报表预览」对话框，展示 KPI、筛选条件、分页明细与同条件导出；测试与同提交文档。
  验收：`report_type` 仅接受 `devices`/`interfaces`，缺失或非法返回 400 中文说明；筛选与导出共用同一套校验（关键词 ≤128、其余文本 ≤64、`min_util` 0–100、布尔筛选）；返回 `{report_type,summary,options,items,total,page,page_size,generated_at,filters}`，`items` 按白名单裁剪字段并在适配层分页，`page` ≥1、`page_size` 1–200 默认 50，`total` 为筛选后的全量条数；`options` 返回厂商/站点/角色可选项，无 VictoriaMetrics 数据时明细仍返回且指标为空；权限 `netops.monitoring.view`，只读不写事件墙；前端可按设备/接口切换、筛选、翻页并直接按当前条件导出 Excel/CSV；分模块测试、check 与前端构建通过。

- [x] **设备与接口监控报表导出** — 已完成（提交 82e0de8）：新增设备/接口报表导出接口与监控页导出下拉；31 个新用例、`netops.monitoring.tests` 98 个用例、check 与前端构建通过。
  范围：包装引擎 `monitoring_export_service.generate_devices_report` 与 `generate_interfaces_report`，新增 `GET /api/netops/monitoring/export/devices/` 与 `GET /api/netops/monitoring/export/interfaces/`（`format` 取 `xlsx`/`csv`，支持关键词、厂商、站点、角色、状态等筛选）；监控总览设备健康工具栏新增导出入口；测试与同提交文档。
  验收：`format` 仅接受 `xlsx`/`csv`，默认 `xlsx`，非法值返回 400 中文说明；关键词 ≤128 字符、厂商/站点/角色/状态 ≤64 字符，`high_load_only`、`has_errors` 为布尔值，`min_util` 为 0–100 数字；设备报表支持 `keyword/vendor/site/role/status/high_load_only`，接口报表支持 `keyword/vendor/site/role/status/min_util/has_errors`；导出返回对应文件内容、`Content-Disposition` 与媒体类型，文件名只保留安全 basename；无 VictoriaMetrics 数据时仍可导出设备与接口清单（指标列留空），引擎异常返回通用中文提示；权限 `netops.monitoring.view`，导出写事件墙 `netops.monitoring.export`；前端可选择报表类型与格式下载，导出失败给出中文提示；分模块测试、check 与前端构建通过。

- [x] **设备采集诊断** — 已完成（提交 7994360）：新增采集链路诊断接口与监控页对话框；13 个新用例、`netops.monitoring.tests` 98 个用例、check 与前端构建通过。
  范围：包装引擎 `collection_diagnostics_service.diagnose_device_collection`，新增 `POST /api/netops/monitoring/collection-diagnostics/`（设备 ID、超时 0.5–10 秒）；监控页设备健康抽屉新增「采集诊断」对话框，展示 DNS、SSH TCP 与 SNMP 探测结果；测试与同提交文档。
  验收：`device_id` 必填，`timeout_seconds` 默认 2、范围 0.5–10，非法参数返回 400 中文说明；返回 `{device_id,hostname,ip_address,status,checks}`，`checks` 含 `dns`、`ssh_tcp`、`snmp_udp` 的状态、代码、端口、耗时与错误摘要，错误文本截断；设备不存在返回 404；权限 `netops.monitoring.manage`；诊断会写入 `device_collection_status` 的 `diagnostics` 采集记录并镜像事件墙 `netops.monitoring.collection_diagnostics`；前端可执行诊断并逐项查看结果；分模块测试、check 与前端构建通过。

- [x] **设备运营数据采集** — 已完成（提交 181b4bd）：新增分类采集接口与设备页「运营数据」对话框；25 个新用例、`netops.inventory.tests` 41 个用例、check 与前端构建通过。
  范围：包装引擎 `operational_data_service.collect_operational_data`，新增 `POST /api/netops/devices/{id}/operational-data/`（分类白名单 1–12、`auth_role` 取 auto/admin/normal、可选原始输出、记录与原始输出有上限）；设备页新增「运营数据」对话框（分组分类选择、常用预设、认证角色、逐分类状态与条数、记录表格、原始输出折叠）；测试与同提交文档。
  验收：分类仅接受引擎支持的 26 种、去重后保持顺序且共 1–12 个，非法分类返回 400 中文说明；`auth_role` 仅接受 auto/admin/normal，默认 auto；返回 `{device,collected_at,categories,summary,auth_role,include_raw}`，分类项含 key/label/success/count/record_total/truncated/records/commands/parser/parse_status/source 与可选 error；单分类记录最多 500 条、原始输出最多 3 条且每条 2000 字符；设备不存在返回 404，权限 `netops.device.view`，成功与失败都写事件墙；前端可执行采集并查看逐分类结果；分模块测试、check 与前端构建通过。

- [x] **设备健康快照采样与覆盖统计** — 已完成（提交 2a73664）：调度器按 `NETOPS_HEALTH_SAMPLE_SECONDS`（默认 60 秒，范围 30–3600）调用引擎写入 `device_health_samples`，新增覆盖查询/手动采样接口与监控页采样状态、手动采样按钮；15 个新用例、monitoring 187 个用例、check 与前端构建通过。
  范围：调度进程按固定间隔调用引擎 `device_health_service.record_device_health_snapshot`，把设备健康分、告警计数、接口异常与采集状态写入 `device_health_samples`（引擎自带 30 天保留）；新增健康采样覆盖查询与手动采样接口；监控总览显示最近采样时间与 24 小时样本数，管理权限用户可手动记录一次。
  验收：采样间隔由 `NETOPS_HEALTH_SAMPLE_SECONDS` 控制（默认 60，范围 30–3600），调度任务 `max_instances=1` 且失败不影响其他任务；`GET /monitoring/health-samples/` 返回最近采样时间、总样本数、设备数、24 小时样本数、保留天数与间隔，要求 `netops.monitoring.view`；`POST` 触发一次采样并镜像事件墙，要求 `netops.monitoring.manage`；单元测试、check 与前端构建通过。

- [x] **网络知识图谱浏览与路径追踪** — 已完成（提交 1a3bdaf）：新增图谱浏览/搜索/路径接口与「知识图谱」页面（ECharts 关系图、类型与上限筛选、节点搜索、路径高亮与属性抽屉），复用 `netops.topology.view`；15 个新用例、monitoring 98 个用例、模块可见性 6 个用例、check 与前端构建通过。
  范围：包装引擎 `graph_service.GraphService` 的设备/接口/VLAN/VRF/前缀/IP/路由/终端图谱；新增 `GET /api/netops/knowledge-graph/`（类型过滤、节点上限、计数与截断标记）、`GET /api/netops/knowledge-graph/search/`、`POST /api/netops/knowledge-graph/path/`；前端新增 `/netops/knowledge-graph` 页面（ECharts 图谱、类型/上限筛选、节点搜索、路径追踪与详情抽屉）、路由、菜单与模块注册；测试与文档。
  验收：`types` 仅接受 device/interface/vlan/vrf/prefix/ip_address/route/endpoint，逗号分隔可多选；`limit` 1–5000、默认 1000，边只保留两端节点都在返回集合内的记录，返回 `{nodes,edges,node_count,edge_count,returned_node_count,returned_edge_count,counts,types,limit,truncated}`；搜索 `q` 非空、结果上限 1–200，匹配节点 ID/名称/属性字符串；路径 `source`/`target` 非空，返回节点与边交替的 `path` 及 `hops_count`，无路径 404 中文说明，同节点返回单节点路径；只读、不修改图谱与拓扑；权限 `netops.topology.view`，模块开关 `monitoring`；分模块测试、check 与前端构建通过。

- [x] **告警批量确认与指派** — 已完成（提交 f4ec5bf）：新增批量确认/指派接口（去重后 1–200 条、跳过已恢复或不存在、逐条写处理流水、每批一条事件墙记录），告警中心支持多选与批量对话框，并修复列表响应解包与状态标签；13 个新用例、monitoring 98 个用例、check 与前端构建通过。
  范围：`POST /api/netops/alerts/batch-acknowledge/`、`POST /api/netops/alerts/batch-assign/`；服务层逐条校验、跳过已恢复或不存在告警并写 `alert_activity`；告警中心表格多选、批量操作对话框与结果提示；修正告警列表读取响应的解包；测试与文档。
  验收：单次 1–200 个告警 ID（去重后），空列表/超限/非法状态返回 400 中文说明；批量确认状态仅 `acknowledged`/`investigating`，已恢复或不存在告警计入 `skipped_count`；批量指派要求非空处理人，逐条写处理流水；返回 `{updated_count, skipped_count}`；权限 `netops.alert.operate`，每批写一条事件墙记录（含 ID 列表与计数）；页面支持多选/全选当前页、批量确认（确认/处理中）与批量指派，操作后刷新列表；分模块测试、check 与前端构建通过。

- [x] **采集分配健康视图** — 已完成（提交 e292589）：新增只读采集健康接口与监控页「采集健康」卡片，按采集器/状态筛选并分页，复用引擎分类；13 个新用例、monitoring 98 个用例、check 与前端构建通过。
  范围：`GET /api/netops/monitoring/collection-health/`（按采集器与状态筛选、分页）复用引擎 `monitoring_health_service` 对 `monitoring_collection_assignments` 与 `device_collection_status` 分类；监控总览新增「采集健康」卡片；测试与文档。
  验收：返回 `{items,total,page,page_size,summary,collectors}`；条目含分配 ID、设备、采集器、模块变体、采集间隔、最近成功/尝试时间、耗时、连续失败、状态与错误码；状态为 `OK/STALE/FAILED/DISABLED/UNKNOWN`，未知错误码归一为 `MODULE_ERROR`，采集状态失败但无错误码时归一为 `MODULE_ERROR`；`page_size` 1–200、默认 20，`status` 仅接受上述五种；只读且不修改采集分配；权限 `netops.monitoring.view`；摘要基于筛选后的全量分配（分页前）；分模块测试、check 与前端构建通过；文档说明只反映已落库的分配与采集状态，不做在线探测。

- [x] **知识检索轨迹浏览** — 已完成（提交 998fefb）：新增只读列表/详情接口与知识库「检索轨迹」页签，读取引擎进程内 200 条有界队列的脱敏元数据；12 个新用例、knowledge 61 个用例、check 与前端构建通过。
  范围：知识检索轨迹只读接口（`knowledge/retrieval-traces` 列表与详情）、前端知识库「检索轨迹」页签、测试与文档；读取引擎 worker 进程内有界队列（最多 200 条）中已按白名单投影的元数据，不落库、不发起检索。
  验收：`GET /api/netops/knowledge/retrieval-traces/?limit=&status=` 返回 `{items,total,limit,status,redacted}`，`limit` 1–200、默认 50，`status` 仅接受 `all/hit/no_match/clarification_required/not_run`；`GET .../{trace_id}/` 校验标识 3–64 位，不存在返回 404 中文说明；只读且不返回原始查询、原始分块或凭据；权限 `netops.knowledge.view`；页面可按状态筛选并查看轨迹元数据详情；分模块测试、check 与前端构建通过；文档说明轨迹仅保存在产生检索的 worker 进程内、重启即清空。

- [x] **拓扑节点搜索与路径追踪** — 已完成（提交 259a645）：新增活动拓扑节点检索与无向 BFS 路径接口，返回节点/链路交替路径与跳数；拓扑页新增搜索框与路径追踪对话框并在画布高亮；14 个新用例、monitoring 98 个用例、check 与前端构建通过。
  范围：`monitoring/topology_graph_ops.py`（节点匹配、BFS 寻路、摘要裁剪）、`TopologyViewSet` 的 `search`/`find_path` 动作与权限、前端 API、拓扑页搜索与路径对话框、测试与文档。
  验收：`GET /api/netops/topology/search/?q=` 匹配名称、canonical key、设备/站点/角色与元数据标量，空关键词返回 400，`limit` 上限 50；`POST /api/netops/topology/path/` 接收 `source`/`target`，按无向活动链路返回节点与链路交替的路径及 `hops_count`，节点不存在或无路径返回 404 中文说明；查询只读，不修改拓扑与人工确认结果；权限 `netops.topology.view`；分模块测试、check 与前端构建通过。

- [x] **宿主机资源监控与历史趋势** — 已完成（提交 47186f7）：调度进程每分钟采样 CPU/内存/磁盘/负载/进程与数据库连通性并按 30 天清理；新增当前快照/降采样历史/阈值/近期告警接口与手动采样，监控总览新增主机资源区；19 个用例、monitoring 98 个用例、check 与前端构建通过。
  范围：`monitoring/host_resources.py`（采样、阈值合并、落库与保留期、降采样、告警读取）、`HostResourceView` 与路由、`netops_scheduler` 每分钟采样、前端 API、监控总览「主机资源」区、测试与文档。
  验收：`GET /api/netops/monitoring/host-resources/?range_hours=` 返回当前快照、降采样序列、阈值与近期 `system_resource` 告警；`POST .../record/` 手动采样并写事件墙；无 psutil 时只跳过 CPU/内存并标记 `metrics_available=false`；数据库不可用标记 critical；历史最多 7 天、序列 ≤240 点；调度进程每分钟采样并按 30 天保留期清理；权限 `netops.monitoring.view` 与采样 `netops.monitoring.manage`；分模块测试、check 与前端构建通过。

- [x] **SNMP 模块变体 CRUD** — 已完成（提交 68f3841）：新增变体创建/详情/更新/删除接口与权限、模块归属与状态校验、变体键不可改、计划/分配引用删除保护；`/netops/snmp` 新增「采集变体」页签；列表不返回 OID 原文，详情返回解析后的 OID 配置。
  范围：SNMP 模块变体 CRUD 接口与页面页签，删除前检查采集计划与采集分配引用。
  验收：变体可增删改查且权限正确；非法状态、超时关系与重复键被拒绝；被引用变体不能删除；测试与构建通过。
- [x] **Telemetry/SNMP 采集配置写操作** — 已完成（本提交）：Telemetry 模板草稿/发布、订阅创建/启停/重试/删除、采集器与 TLS 档案、设备配置保存；SNMP 模块与采集计划 CRUD、模块/变体/周期校验与在线设备覆盖预览；新增 `netops.monitoring.manage` 与 `/netops/snmp` 页面。
  范围：Telemetry 模板、订阅、采集器 CRUD；SNMP 采集计划与模块选择。
  验收：配置保存后调度可见；测试覆盖校验。
- [x] **告警规则、静默与维护窗口** — 已完成（本提交）：告警规则 CRUD、通知渠道默认值与指标约束、静默创建/列表/只读命中判断/提前结束、维护窗口创建/预览/取消/删除；`netops_core.0011` 补齐默认规则设置行，新增 `netops.alert.manage` 与 `/netops/alert-config` 页面。
  范围：规则 CRUD、静默/维护窗口生效判断、告警归集去重。
  验收：窗口内不通知但保留记录；测试覆盖时间边界。
- [x] **Telemetry 采集器配置发布与任务收敛** — 已完成（提交 371f903）：新增发布任务列表、手动执行、接收器状态与配置摘要接口；`netops_worker` 注册 `telemetry_publish` 处理器，按采集器生成 `runtime/telemetry/receiver.json` 并回写订阅运行态，单条失败隔离；Telemetry 页面新增发布任务抽屉与采集器发布操作。
  范围：`monitoring/telemetry_publish_service.py`、`monitoring/jobs.py`、Telemetry 视图与页面、运行目录配置。
  验收：任务列表筛选、未知状态拒绝、失败隔离、配置摘要不含来源地址、运行文件缺失/存在两种状态；70 个监控用例、check 与前端构建通过。
- [x] **SNMP 采集计划编译与配置下发** — 已完成（提交 52a8e22）：新增采集器 CRUD 与 `compile/publish/rollback/configs/snapshot` 接口，编译在线设备 + 计划 + 模块/变体 + 凭据生成版本化配置包，写入 `monitoring_config_versions`、`monitoring_target_snapshots`；下发复制到采集器运行目录并按 `NETOPS_SNMP_EXPORTER_RELOAD_URL` 热加载，支持回滚上一版本。
  范围：`monitoring/collector_compile_service.py`、Telemetry 视图与 SNMP 采集器页签、`settings.py` 与配置文档。
  验收：空采集器编译为空配置包、启用计划生成目标、停用远程采集器拒绝编译/发布、发布后回滚恢复上一版本；64 个监控用例、check 与前端构建通过。
- [x] **拓扑节点全局布局与链路关系人工确认** — 已完成（提交 dac2dc9）：新增 `GET/PUT /topology/node-layouts/` 与 `PUT /topology/graph/edges/{id}/relation/`，节点坐标写入 `topology_nodes.layout_override_json`，关系覆盖标记 `is_manual/manual_confirmed` 并写拓扑历史；拓扑页支持应用/保存全局布局与点击链路确认关系。
  范围：`monitoring/topology_overrides.py`、拓扑视图与权限、`NetopsTopology.vue`。
  验收：空/超量/未知节点与非法坐标被拒绝；人工确认后自动采集不覆盖；58 个监控用例、check 与前端构建通过。
- [x] **拓扑、WAN 与容量历史** — 已完成（本提交）：拓扑后台采集、运行历史/证据/取消、图谱重建与历史、图标上传/默认/设备覆盖；WAN 维护窗口 CRUD 与容量建议刷新/复核；容量快照手动/每日生成、列表/详情/趋势；新增 `netops.capacity.manage`、`netops_core.0012` 与 `NETOPS_CAPACITY_SNAPSHOT_CRON`。
  范围：拓扑采集与图标布局、WAN 维护窗口与容量建议、容量快照历史与趋势。
  验收：采集失败不阻塞其他设备；页面可回看历史。
- [x] **故障事件处理流** — 已完成（本提交）：告警归并投影同步、事件列表/详情/汇总、`open→acknowledged/investigating→resolved` 显式状态机、指派与终态保护、关联告警时间线与故障工单建单；新增 `netops.incident.view/manage` 与 `/netops/incidents` 页面。
  范围：incident 创建、分派、处理与关闭；与告警/工单关联。
  验收：状态机与权限测试通过。
- [x] **全局通知渠道** — 已完成（本提交）：飞书、钉钉、企业微信 Webhook 渠道读取/保存/清除，接口只返回脱敏预览与 `has_secret`，Secret 永不回传；启用前必须有 Webhook，留空保留原值，可显式清除 Secret；`/netops/alert-config` 新增「通知渠道」页签；写操作要求 `netops.monitoring.manage`。
  范围：`global_notification_channels` 的三种平台配置与告警配置页签。
  验收：脱敏与启用校验测试通过；前端构建通过。
- [x] **全局自动通知开关页面化** — 已完成（本提交）：开关持久化到 `system_settings.platform_settings`，新增 `alert-config/notification-settings` 读写接口；引擎自动投递同时受环境变量与页面开关约束，环境变量关闭时页面禁止开启；告警配置页「通知渠道」页签显示环境变量状态与生效结果。
  范围：自动通知总开关的后端持久化、引擎读取与页面入口。
  验收：页面关闭后引擎判定为关闭；环境变量关闭时不可开启；测试与构建通过。
- [x] **故障事件聚合规则配置与通知联动** — 已完成（提交 cdad8f8）：新增 `GET/PUT /incidents/aggregation-rules/`，支持启用开关、聚合维度（设备/站点/告警类型/级别）、可达性合并、新开/恢复通知与通知渠道；引擎分组键按页面策略生成，同步返回新开/恢复/通知计数；`netops_scheduler` 按 `NETOPS_INCIDENT_SYNC_CRON` 定时同步；故障事件页新增聚合规则对话框。
  范围：`monitoring/incident_aggregation.py`、`incident_service.py`、`incident_views.py`、引擎 `monitoring_incident_service.py`、调度器与 `NetopsIncidents.vue`。
  验收：规则默认值/校验/持久化、策略分组键、可达性合并开关、通知开关与渠道筛选、自动通知关闭跳过、通知失败不中断投影；86 个监控用例、35 个核心用例、check 与前端构建通过。
- [x] **WAN 告警处理流与探测绑定** — 已完成（提交 c759a35）：新增 `GET /wan-links/alerts/` 与 `POST /alerts/{id}/workflow/`（确认/关闭，处理说明写入 `workflow_note` 与审计表）；新增 `GET /wan-links/probe-targets/` 与探测绑定 CRUD（用途、默认/源地址路由、优先级、启停），绑定返回解析后的路由证据；WAN 页面新增「告警事件」「探测绑定」页签。
  范围：`monitoring/wan_ops.py`、WAN 视图与权限、`NetopsWan.vue`。
  验收：告警筛选与状态校验、工作流动作与说明校验、绑定必填/用途/源地址/优先级校验、引擎委派参数与缺失事件处理；98 个监控用例、check 与前端构建通过。

## P3 · CMDB、IPAM 与对账

- [x] **设备全息视图** — 已完成（提交 f0442d6）：新增五维全景接口与设备页「全息视图」对话框；11 个新用例、`netops.network.tests` 58 个用例、check 与前端构建通过。
  范围：包装引擎 `ipam_panorama_service.get_device_holographic_panorama`，新增 `GET /api/netops/ipam/device-panorama/{device_id}/`（端口高亮、ARP/MAC 关键词与服务端分页）；设备页新增「全息视图」对话框（概览、L3 接口、端口诊断、ARP/MAC、拓扑邻居五个页签）；测试与同提交文档。
  验收：返回 `{asset_identity,l3_interfaces,target_port_diagnostics,arp_mac_preview,topology_neighbors}`；`arp_page`/`mac_page` ≥1，页大小 1–100，非法参数返回 400 中文说明；`q` 匹配 IP/MAC/接口/VLAN，`highlight_port` 高亮并返回端口诊断；L3 接口最多返回 1000 条并给出 `l3_total`/`l3_truncated`；设备不存在返回 404；权限 `netops.locate.view`；只读不修改任何表；前端可切换页签、过滤与翻页 ARP/MAC、按端口查询；分模块测试、check 与前端构建通过。

- [x] **虚拟 IP 管理与前缀绑定** — 已完成（提交 5b827ff）：新增虚拟 IP 分页/创建/更新/删除接口，校验主机地址、前缀、主备设备与状态，更新/删除要求修订号，删除仍被冗余组引用时返回 409；新增「虚拟 IP」页面（关键词/类型/状态/前缀筛选、分页、详情抽屉、增删改）；24 个虚拟 IP 用例与本次 3 个网络测试模块共 107 个用例、check 与前端构建通过。
  范围：包装引擎 `ipam_service` 的虚拟 IP 列表、创建、更新与删除，提供按关键词、类型、状态与前缀筛选；新增「虚拟 IP」页面，支持前缀、主备设备、接口与真实服务器维护；删除仍被冗余组引用的 VIP 返回 409。
  验收：列表分页并返回前缀、地址空间与主备设备名称；创建校验地址为不带掩码的主机地址、前缀必填、主备设备不同且设备存在、状态合法；更新要求 `expected_revision`，过期返回 409；删除要求修订号且关联冗余组时拒绝；权限 `netops.ipam.view/manage`；写操作镜像事件墙；分模块测试、check 与前端构建通过。

- [x] **FHRP 冗余组与虚拟 IP 关联** — 已完成（提交 da93115）：新增冗余组分页/详情/CRUD、成员增删与 VIP 候选/挂接/解绑接口，新增「冗余组」页面（筛选、分页、详情抽屉、成员与 VIP 维护），修订号冲突与引擎错误中文化并镜像事件墙；184 个网络用例、check 与前端构建通过。
  范围：包装引擎 `ipam_fhrp_group_service`，提供冗余组列表/详情/创建/更新/删除、成员增删与虚拟 IP 挂接/解绑接口；新增「冗余组」页面，支持按地址空间与关键词筛选、组详情抽屉、成员与 VIP 维护；写操作写事件墙，修订号冲突返回 409。
  验收：列表按安全租户与地址空间过滤并分页；详情返回成员与 VIP；创建校验组类型与协议组合（HSRP/VRRP/Anycast）、地址族与组号；更新/删除/成员/VIP 操作要求 `expected_revision`，过期修订返回 409；成员要求设备存在于同租户，VIP 要求同租户且同地址空间；权限 `netops.ipam.view/manage`；分模块测试、check 与前端构建通过。

- [x] **站点批量导入与导出** — 已完成（提交 5cd408a）：新增站点 CSV 全量导出、导入模板与行级校验的批量导入，预检失败不写入，创建阶段逐行隔离错误并写事件墙；站点页签新增导出、模板与导入入口。
  范围：`network/site_io.py`（CSV 列映射、字段长度/状态/邮箱校验、重复预检与导出内容）、`SiteViewSet` 的 `export`、`import-template`、`import` 动作与权限、测试、`NetopsCmdb.vue` 站点页签导入/导出入口。
  验收：导出带 UTF-8 BOM 且遵守站点关键字筛选；模板可直接回填导入；文件内与已有站点重名被拒绝且不写入；`dry_run` 不落库；单次 ≤2000 行、5 MB；导入结果可下载错误清单；写操作镜像事件墙；分模块测试、check 与前端构建通过。
- [x] **机架批量创建** — 已完成（提交 c3a4f0d）：新增 `POST /cmdb-racks/batch/`，单事务批量建机柜与 `dry_run` 回滚，逐行校验并返回行号；CMDB 机架页签新增批量新建对话框。
  范围：`network/rack_ops_service.py`（行校验与批量事务）、`RackViewSet` 的 `batch` 动作与测试、`NetopsCmdb.vue` 机架页签批量新建对话框。
  验收：单次 ≤50 条、名称与站点必填、U 数/功率/尺寸范围与挂载策略校验、任一行失败整体回滚并返回行号、`dry_run` 不落库、写操作镜像事件墙；19 个批量用例、58 个网络用例、check 与前端构建通过。
- [x] **机架类型目录 CRUD** — 已完成（提交 e35e262）：`rack_types` 表与引擎 CRUD 已存在，本次补齐分页检索、创建、更新、删除与机架类型选择。
  范围：`network/rack_type_ops.py`（字段白名单、名称必填、数值范围与挂载策略枚举）、`RackTypeViewSet` 与路由、测试、`NetopsCmdb.vue`「机架类型」页签与机架对话框类型选择。
  验收：名称必填、数值范围与挂载策略校验、被机架引用时删除被拒并返回中文提示、写操作镜像事件墙；21 个机架类型用例、58 个网络用例、check 与前端构建通过。
- [x] **VLAN 业务归属绑定** — 已完成（提交 52808df）：新增业务归属分页、创建、更新与删除接口，字段白名单校验等级/状态/VLAN 范围与文本长度，站点/VRF/VLAN 归属与唯一性由引擎校验；CMDB 页新增「业务归属」页签。
  范围：`network/vlan_binding_ops.py`（字段白名单与校验）、`VlanBusinessBindingViewSet`、路由与测试、`NetopsCmdb.vue` 页签与对话框。
  验收：业务系统必填、VLAN 1-4094、等级/状态枚举与文本长度校验；不存在返回 404、引擎校验冲突返回 400；写操作镜像事件墙；91 个网络用例、check 与前端构建通过。
- [x] **机架数据质量审计与问题处置** — 已完成（提交 160f4c4）：新增问题列表（机架/状态/级别/类型筛选、分页与对象名称回填）、全量/单机架只读审计与标记解决；CMDB 页新增「数据质量」页签，机架布局抽屉可跳转与审计本机架。
  范围：`network/rack_quality_ops.py`（过滤校验与对象名称回填）、`RackQualityViewSet`、机架 `quality-issues` 动作、路由与测试、`NetopsCmdb.vue` 页签与抽屉入口。
  验收：非法状态/级别/对象类型被拒；缺失机架与问题返回 404；审计只写质量表不改业务数据；问题处置校验说明长度并写事件墙；74 个网络用例、check 与前端构建通过。
- [x] **机架与 ODF 深化** — 已完成（本提交）：机架 U 位拖拽与只读校验、批量上架/调整/下架（单连接回滚、`dry_run`、`asset_id` 幂等、409 逐条错误）、端口档案；ODF 端子登记/释放/双芯绑定、设备与接口候选、链路追踪、页面绑定与追踪对话框。
  范围：机架批量上架与拖拽调整、机架端口档案、ODF 端子登记/跳纤绑定与链路追踪。
  验收：冲突检测与批量操作幂等；页面构建通过。
- [x] **ODF 熔配盘元数据维护与跳纤拓扑可视化** — 已完成（提交 324d6b0）：新增 `PUT/PATCH /cmdb-odf/{id}/trays/{tray_id}/`，白名单更新标签/光纤模式/接口类型/状态/备注，校验枚举、长度与托盘归属；ODF 详情熔配盘表格新增状态列与编辑对话框；链路追踪新增设备—端子—对端关系图。
  范围：`network/odf_ops.py`、ODF 视图与权限、`NetopsOdf.vue`。
  验收：路由与权限映射、字段白名单与校验、托盘归属 404、引擎委派参数；51 个网络用例、check 与前端构建通过。
- [x] **机架三维编排与跨机架迁移批次** — 已完成（提交 2ba7fe2）：新增 `GET /cmdb-racks/hall/` 多机架布局读模型（显式 IDs 或按站点/机房/关键词，最多 12 个，跳过端口档案）；机架页新增「三维编排」抽屉，以 CSS 透视机柜并排展示，跨机架拖拽加入迁移批次，已支持移除/重置、`dry_run` 校验与批量 `move` 一次提交。
  范围：`network/rack_ops_service.py`、机架视图与权限、`NetopsCmdb.vue`。
  验收：机架数量上限与去重、显式 ID 缺失 404、站点/机房/关键词筛选、截断标记；58 个网络用例、check 与前端构建通过。
  说明：三维视图为 CSS 透视渲染，不加载 GLB/Three.js 模型。
- [x] **三维机房项目设备对象解析与导出** — 已完成（提交 141fb5e）：新增 `GET /datacenter/twin/projects/{id}/objects/` 与 `/objects/export/`，解析机柜/PDU/UPS 等设备对象（名称、坐标、尺寸、U 数与监控绑定），过滤墙体等结构件，导出带 BOM 的 UTF-8 CSV；`/datacenter/twin` 页面新增「设备清单」对话框。
  范围：`datacenter/objects.py`、三维项目视图与权限、`DatacenterTwin.vue`。
  验收：结构件过滤、监控绑定清洗、数值容错、CSV 表头与 BOM、路由与权限映射；63 个数据中心用例、check 与前端构建通过。
  说明：不自动映射到 CMDB 台账/网络设备，机柜布设方案 JSON 未纳入。
- [x] **地址空间与前缀操作** — 已完成（本提交）：单前缀迁移/归位与批量归位（预览影响、修订校验、阻断项）、网关候选证据、接口前缀候选分页/预览/生成；页面新增迁空间、批量归位、接口前缀导入与网关候选对话框。
  范围：地址空间迁移与批量归位、前缀网关候选、接口前缀预览导入。
  验收：迁移前后数量/关联一致；测试覆盖。
- [x] **对账与 IP 定位补齐** — 已完成（本提交）：处理动作分页与审批/驳回、忽略规则 CRUD、“忽略此类”落规则与发现标注；IP 定位新增路由表/BGP 路由/路由邻居/MAC 变更页签，服务端分页、关键词/协议/设备筛选与 5 秒语句超时（504）。
  范围：对账处理动作列表与忽略规则管理、IP 定位路由/BGP/邻居视图、MAC 变更页面。
  验收：动作需审批；查询有分页与超时保护。
- [x] **与现有 CMDB 台账映射** — 已完成（本提交）：`cmdb_device_mappings` 双向唯一映射表；按主机名/管理 IP/序列号匹配，preview dry-run、冲突与孤岛报告、`confirmed` 导入、确定 ID 幂等创建设备与解除映射；页面 `/netops/cmdb/mapping`。
  范围：`cmdb`/`datacenter` 与 `nexora.devices` 映射表、一次性导入与对账报告。
  验收：导入 dry-run、冲突清单；不删除现有模型。

## P4 · 工单、服务与 PAM

- [x] **Windows 资产 WinRM 管理** — 已完成（提交 164b544）：新增 `pam/windows` 资产清单、连通性测试、系统概览、服务分页与受控启停接口，PAM 页新增「Windows 资产」页签；服务启停校验动作/确认/原因并保护关键服务，操作写审计与事件墙；`pywinrm` 加入依赖。
  范围：`backend/netops/pam/windows.py`（Windows 资产查询）、`windows_views.py`（5 个接口与权限）、路由与测试、`PamWindowsAssets.vue` 与 PAM 页签、依赖与文档。
  验收：非 Windows/未启用 WinRM/缺管理地址被拒；测试与服务变更写审计并镜像事件墙；服务启停校验动作、确认与原因，关键服务保护；接口不返回凭据与指纹；100 个 PAM 用例、check 与前端构建通过。
- [x] **SLA 通知全局投递状态可见** — 已完成（提交 7a8f376）：通知设置返回 `automatic_enabled`/`delivery_enabled`/`blocked_reason`，扫描结果带全局开关状态，SLA 页面在全局自动通知关闭时明确提示不会投递。
  范围：SLA 通知设置返回字段、扫描结果、页面提示。
  验收：开关组合状态正确；全局关闭时页面可见阻断提示；47 个工单用例与前端构建通过。
- [x] **服务申请批量操作与导出** — 已完成（提交 388137d）：新增 `POST /service-requests/batch-actions/`（≤100 个、逐条独立提交、申请人/管理动作动态权限）与按筛选流式 CSV 导出（≤50000 行、BOM、公式转义与截断头）；工单页新增服务申请页签，支持多选、批量通过/认领/开始/指派/取消与导出。
  范围：服务申请批量动作、导出、页面页签。
  验收：不支持关联变更单的批量操作；逐条失败不影响其余申请；45 个工单用例、check 与前端构建通过。
- [x] **故障工单批量操作与导出** — 已完成（提交 d51bbcb）：新增批量动作接口（指派/认领/开始/提交恢复确认/确认关闭/取消，单次 ≤100 张、逐张独立提交并返回逐条结果）与按筛选分页流式 CSV 导出（≤50000 行、BOM、公式转义与截断头）；故障工单页新增多选、批量按钮与导出。
  范围：故障工单批量动作与 CSV 导出接口、页面多选与批量操作。
  验收：批量逐条校验权限与状态，单条失败不影响其余；导出遵守筛选与上限；测试与构建通过。
- [x] **批量操作整批回滚** — 已完成（本提交）：故障工单与服务申请批量请求新增 `rollback_on_failure`，在同一连接事务内执行，任一条失败即整批回滚并返回 `rolled_back=true`；成功条目标记 `rolled_back`，页面新增「失败回滚」勾选项与整批回滚提示。
  范围：两类批量操作的整批事务语义与页面开关。
  验收：失败时无部分提交、成功时只提交一次；测试与构建通过。
- [x] **工单协作补齐** — 已完成（本提交）：附件上传/下载/删除（类型白名单与 10 MB 上限）、审批意见时间线与流转意见、两阶段实施复核、模板套用与存为模板、服务端收藏过滤与提醒汇总、批量流转与 CSV 导出；迁移 `netops_core.0015`，全部写操作镜像事件墙。
- [x] **变更工单附件在线预览** — 已完成（提交 36c0428）：`GET .../attachments/{id}/preview/` 对 PDF/图片/文本内联返回并强制内容类型、`nosniff`、CSP 沙箱与 `no-store`；Office/zip 提示下载；页面附件行新增预览按钮与对话框；25 个用例、构建与迁移检查通过。
  范围：为 PDF、图片与文本类附件提供内联预览接口和页面预览对话框；Office/zip 继续下载；响应强制内容类型、`nosniff` 与沙箱策略。
  验收：PDF/图片/文本可在页面预览；其他类型提示下载；未授权与路径逃逸仍被拒绝；测试与构建通过。
- [x] **站内消息中心** — 已完成（提交 841ab93）：`netops_user_notifications` 表与消息接口/页面，变更工单流转、Playbook 待审批与 SLA 违约写入站内消息；支持分类筛选、未读统计、单条与全部已读，按账号隔离并以非空去重键幂等；30 个核心用例、26 个变更工单用例、34 个工单用例、118 个自动化用例与 128 个 RBAC 用例通过，迁移与构建验证完成。
  范围：站内消息表、服务、接口与页面；变更工单流转、Playbook 待审批与 SLA 违约写入消息；分类筛选、未读统计、单条/全部已读。
  验收：消息按账号隔离且幂等去重；事件触发与权限正确；后端测试、迁移与前端构建通过。
- [x] **变更工单分页流式导出** — 已完成（提交 2bc3f3c）：导出改为每页 100 条分页读取 + `StreamingHttpResponse`，单次上限提升至 50000 行，响应头返回行数与截断标记；29 个变更工单用例、`manage.py check` 与前端构建通过。
  范围：`GET /api/netops/change-orders/export/` 改为分页读取并流式输出，单次上限提升至 50000 行，响应头返回导出行数与截断标记；页面导出按钮提示上限。
  验收：超过 5000 行的结果可完整导出；按每页 100 条分页读取；CSV 仍带 UTF-8 BOM 与公式转义；测试与构建通过。
- [x] **SLA 违约报表分页导出** — 已完成（提交 0b769c0）：导出明细按每页 1000 条分页读取，单次上限提升至 50000 条，CSV/HTML/JSON 格式与截断标注不变，页面导出入口补充上限提示；35 个工单用例、`manage.py check` 与前端构建通过。
  范围：SLA 违约报表导出明细改为分页读取，单次上限提升至 50000 条，保持 CSV/HTML/JSON 格式与截断标注；页面导出入口提示上限。
  验收：超过 5000 行的违约明细可完整导出；按页读取且责任组统计不变；CSV 仍带 UTF-8 BOM 与公式转义；测试与构建通过。
- [x] **设备批量导入 Excel 模板** — 已完成（提交 85bb69d）：模板接口支持 `format=xlsx`（表头样式与样例行），导入接受 `.xlsx` 并复用 CSV 的 5 MB/2000 行、字段、IP/端口、重复与凭据校验；页面模板下载改为 CSV/Excel 下拉；35 个设备用例、`manage.py check` 与前端构建通过。
  范围：设备导入模板支持 `format=xlsx`，导入接口接受 `.xlsx` 并复用 CSV 的行数、字段、IP/端口、重复与凭据校验；页面模板下载改为 CSV/Excel 下拉。
  验收：Excel 模板可下载并包含表头与示例；`.xlsx` 能按行导入并返回同样的错误清单；损坏文件或缺列返回 400；测试与构建通过。
- [x] **站内消息清理与未读角标** — 已完成（提交 a3d3ad4）：新增单条删除与 `scope=read|all` 批量清理接口，页面提供删除/清理已读；菜单项展示未读角标并随 60 秒轮询刷新；35 个核心用例、check 与前端构建通过。
  范围：新增单条删除与批量清理接口，页面提供删除/清理已读；站内消息菜单项展示未读角标并随轮询刷新。
  验收：只能删除自己的消息；清理范围只影响当前账号；角标与未读数一致；测试与构建通过。
- [x] **服务目录与 SLA 补齐** — 已完成（本提交）：服务目录停用/启用/删除（停用保留历史申请、已发布目录禁止删除）、责任组成员从 Django 用户表搜索并同步 nexora 用户、SLA 违约报表与可分页筛选、每分钟 SLA 扫描与可关闭的违约通知；迁移 `netops_core.0016`。
- [x] **SLA 报表导出与责任组统计** — 已完成（提交 e58b0db）：违约报表 CSV/HTML/JSON 导出（沿用筛选、≤5000 条、公式转义与截断标注）、明细责任组列与按责任组汇总；页面新增导出下拉与统计表；34 个用例、构建与临时库冒烟通过。
  范围：SLA 违约报表 CSV/HTML/JSON 文件导出（沿用当前筛选，单次最多 5000 条），违约明细补充责任组列，并按责任组汇总违约、计时中、达标与暂停/停止数量。
  验收：三种格式可下载且中文不乱码；导出遵守筛选与行数上限；责任组统计与列表口径一致；测试与构建通过。
- [x] **PAM 回放与干预** — 已完成（本提交）：服务端解析 `.cast`/`.guac` 时间线并在浏览器回放（不返回录像原文）、会话消息/暂停/恢复/终止/接管与全量干预审计、接管输入写入命令审计、SFTP 浏览/下载/上传与传输审计、批量操作登记与进度收敛、TACACS 手动对账、启用 MFA 账号的登录二次验证。
  范围：浏览器内 `.cast`/`.guac` 回放器、会话实时消息/接管、文件传输与批量操作、TACACS 对账、MFA 登录二次验证。
  验收：回放不下载原文；干预动作全量审计。
- [x] **PAM 命令风险解释与行为分析** — 已完成（提交 0c88a85）：新增 `GET /pam/sessions/{id}/command-risk/`，把引擎已算好的动作分类、风险等级、策略判定与风险维度翻译成中文解释，并识别阻断、凭据输入、破坏性变更、待确认、配置密集、完整配置读取、重复执行、未分类与高风险占比等发现；会话详情新增风险汇总、发现与高风险命令明细。
  范围：`pam/risk.py`、会话视图与权限、`NetopsPam.vue`。
  验收：等级/策略计数、发现规则与严重度排序、维度解析容错、空命令跳过、路由与权限映射；64 个 PAM 用例、check 与前端构建通过。
  说明：只读聚合已落库命令，不回溯重新分类。
- [x] **PAM 文件传输断点续传与目录上传** — 已完成（提交 81172fd）：新增 `pam_upload_sessions` 与 `files/upload/init`、`files/upload/chunk`、`files/upload/status` 三个接口，5 MB 分片、令牌哈希校验、偏移续传、完成时整文件 SHA-256 校验并写传输审计；敏感文件策略在创建上传会话时校验 MFA；会话详情支持分片上传、按相对路径上传目录（单次 ≤200 个文件）与进度显示。
  范围：分片上传表与迁移、三个上传接口与权限、SFTP 远端目录递归创建、断点续传与校验、页面目录选择与进度。
  验收：文件名/大小/偏移/令牌校验、策略阻断、复用活会话与大小变化重建、完成与校验失败路径、路由与权限映射；77 个 PAM 用例、check 与前端构建通过。
- [x] **TACACS 记账日志自动采集与对账** — 已完成（提交 e6c4eb7）：新增 tac_plus 记账日志增量采集（偏移续读、截断重置、行哈希去重），±10 分钟窗口匹配 `pam_command_events` 后调用引擎写对账结果，未命中与对账异常保留记录；新增 `collector`、`collect`、`records` 接口与 `netops_scheduler` 定时任务，页面 TACACS 页签支持立即采集、采集源提示与记录筛选；迁移 `netops_core.0027`。
  范围：记账日志解析与增量采集、命令匹配、采集/记录/状态接口与权限、调度任务、页面入口。
  验收：解析、匹配、未命中、去重、dry-run、偏移续读与日志截断路径；路由与权限映射；89 个 PAM 用例、check 与前端构建通过。

## P5 · 报表、对象存储与 AI

- [x] **存储用途历史对象批量盘点** — 已完成（提交 fdae2ec）：新增 `POST /storage/usages/{purpose}/audit/`，按当前用途路由列出对象并与 `config_snapshots`/`pam_sessions` 引用对账，输出孤儿、缺失、旧路由引用、体积与可选 SHA-256 不一致；单次 ≤5000 个对象与引用，盘点只读并写事件墙；存储页用途行新增盘点对话框。
  范围：`storage/audit.py`、用途视图与权限、存储页入口与结果对话框。
  验收：路由默认值与覆盖、前缀过滤、四类异常分类与截断、SHA-256 复核、权限映射；46 个存储用例、check 与前端构建通过。
- [x] **自定义报表定义、运行与导出** — 已完成（提交 6ff87cf）：新增 `netops_custom_reports` 与 `/custom-reports/` 资源，提供数据集目录、定义 CRUD、运行取数与 CSV/JSON 导出；数据集固定为设备、告警事件、变更工单与容量快照，列与筛选值按服务端白名单校验并参数绑定，单次最多 5000 行；运行报表页新增定义列表、构建对话框与动态结果表；迁移 `netops_core.0028`。
  范围：报表定义表与迁移、数据集目录、定义 CRUD、运行与导出接口及权限、页面构建与结果展示。
  验收：定义校验（名称/数据集/列/筛选）、列投影、公式转义与 BOM、路由与权限映射；22 个报表用例、check 与前端构建通过。
- [x] **存储用途批量切换与按用途迁移** — 已完成（提交 4c7c31c）：新增 `POST /storage/usages/bulk/` 单事务切换多个用途，可选按用途自动创建迁移任务；迁移任务新增 `source_bucket`/`target_bucket`，支持跨桶迁移；存储页新增批量切换对话框；迁移 `netops_core.0022`。
  范围：用途批量路由写入、按用途迁移任务、迁移 Bucket 字段、页面批量对话框。
  验收：同 Provider 跳过、旧路由不可解析可回退；跨桶迁移读写正确；41 个存储用例、check 与前端构建通过。
- [x] **平台动作参数模板与批量执行** — 已完成（提交 70f0847）：新增动作参数模板 CRUD（名称、动作/平台编码、参数 JSON、说明，名称唯一，参数 ≤20000 字节）与批量执行接口（≤50 台、逐台独立执行并返回结果）；页面支持套用/保存/管理模板与批量执行对话框；迁移 `netops_core.0021`。
  范围：参数模板表、CRUD 接口与页面，批量执行接口与页面。
  验收：模板校验与删除权限正确；批量单台失败不影响其余设备；迁移与临时库冒烟通过。
- [x] **报表导出与订阅** — 已完成（提交 1353e38）：CSV/HTML/JSON 报表导出、按日/周订阅与通知渠道推送、失败自动/手动重试、本地文件系统 Provider 浏览/上传、Provider 间对象迁移与 SHA-256 校验。
  范围：报表导出、订阅推送、对象存储非 S3 后端浏览/上传、对象迁移任务。
  验收：订阅失败可重试；迁移有进度与校验。
- [x] **LibreNMS 无线控制器同步** — 已完成（提交 520fa90）：实例无线控制器同步与失败重试（幂等 upsert、`wireless_sync_status`）、绑定批量绑定/停用与逐条错误清单、实例强制删除；迁移 `netops_core.0018`。
  范围：无线控制器实例同步、绑定批量操作、实例删除。
  验收：同步幂等、失败可重试。
- [x] **AI 中心补齐** — 已完成（提交 bd0d5ba）：SSE 流式问答与停止、澄清追问与补充值、对话模型选择、回答反馈与诊断案例状态流转、Provider/模型管理与安全评估（默认停用、密钥掩码、无密钥明确提示）、UAT 查看/签核/历史；57 个后端用例与前端构建通过。
  范围：流式输出、澄清追问、模型选择、反馈/诊断案例流转、知识库文档导入/重新解析/索引、向量化与模型 Provider 配置、UAT。
  验收：模型默认关闭；无密钥时明确提示；安全评估记录。
- [x] **知识库文档直接上传** — 已完成（提交 0bcb951）：`POST /knowledge/documents/upload/` 单文件上传，UTF-8/8 MB/扩展名白名单校验、默认或指定知识库、厂商/平台/目录元数据、引擎解析分块与本地向量降级；页面新增上传对话框；61 个后端用例与前端构建通过。
  范围：单文件直接上传（Markdown/文本/日志/HTML/JSON/YAML/CSV/XML/Conf/INI），可选知识库、厂商、平台与目录路径；服务端校验 UTF-8、大小与扩展名，未配置外部向量模型时走引擎本地确定性向量。
  验收：上传后生成文档与分块，可在文档库查看并重建索引；非 UTF-8、超限与不支持的扩展名被明确拒绝；单元测试与前端构建通过。

## P6 · 账号、权限与资源范围

- [x] **账号资源范围管理** — 已完成（提交 c0a2ac2）：新增账号范围列表、详情与整体替换接口（`netops.admin`），字段校验后调用引擎 `replace_user_scopes`，保存后账号进入受限模式并镜像事件墙；页面新增「资源范围」菜单。
  范围：`netops/core/access_scope_ops.py`（用户清单、范围目录与字段校验）、`AccessScopeViewSet` 与路由、测试、`NetopsAccessScopes.vue` 页面与菜单。
  验收：仅 `netops.admin` 可访问；范围类型/范围 ID/动作校验、全局范围不携带 ID、单次条目上限、保存后进入受限模式并镜像事件墙；18 个范围用例、35 个核心用例、check 与前端构建通过。
