<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><SetUp /></el-icon></span>
          <h2>告警配置</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ rules.total }}</div>
        <div class="stat-label">规则总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ enabledRules }}</div>
        <div class="stat-label">启用规则</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ silences.length }}</div>
        <div class="stat-label">生效静默</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ activeWindows }}</div>
        <div class="stat-label">进行中维护窗口</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">告警规则与抑制</span>
          <span class="toolbar-desc">静默只抑制通知、保留告警记录；维护窗口按资源或条件匹配并抑制窗口内的通知。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading || insights.loading" @click="refreshCurrent">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage && activeTab === 'rules'" type="primary" @click="openRuleDialog()">
            <el-icon><Plus /></el-icon>
            新建规则
          </el-button>
          <el-button v-if="canManage && activeTab === 'silences'" type="primary" @click="openSilenceDialog">
            <el-icon><Plus /></el-icon>
            新建静默
          </el-button>
          <el-button v-if="canManage && activeTab === 'windows'" type="primary" @click="openWindowDialog">
            <el-icon><Plus /></el-icon>
            新建维护窗口
          </el-button>
        </div>
      </div>

      <el-alert
        v-if="errorMessage"
        type="info"
        :closable="false"
        show-icon
        :title="errorMessage"
        style="margin-bottom: 12px"
      />

      <el-tabs v-model="activeTab">
        <el-tab-pane label="告警规则" name="rules">
          <div v-if="canManage" class="rule-batch-bar">
            <span class="netops-muted">已选 {{ ruleSelection.length }} 条</span>
            <el-button size="small" :disabled="!ruleSelection.length || ruleBatchLoading" @click="batchToggleRules(true)">批量启用</el-button>
            <el-button size="small" :disabled="!ruleSelection.length || ruleBatchLoading" @click="batchToggleRules(false)">批量停用</el-button>
            <el-button size="small" type="danger" plain :disabled="!ruleSelection.length || ruleBatchLoading" @click="batchDeleteRules">批量删除</el-button>
          </div>
          <el-table v-loading="loading" :data="rules.items" stripe @selection-change="handleRuleSelection">
            <el-table-column v-if="canManage" type="selection" width="42" />
            <el-table-column prop="name" label="规则" min-width="200" />
            <el-table-column prop="metric_type" label="指标" min-width="150" />
            <el-table-column label="级别" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="severityTag(row.severity)">{{ severityLabel(row.severity) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="阈值" width="90">
              <template #default="{ row }">{{ row.threshold ?? '-' }}</template>
            </el-table-column>
            <el-table-column label="范围" min-width="160">
              <template #default="{ row }">{{ row.scope_type }} {{ row.scope_value || '' }}</template>
            </el-table-column>
            <el-table-column label="持续" width="90">
              <template #default="{ row }">{{ row.for_duration_seconds || 0 }}s</template>
            </el-table-column>
            <el-table-column label="启用" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '是' : '否' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="120" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openRuleDialog(row)">编辑</el-button>
                <el-button link type="danger" size="small" @click="removeRule(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无告警规则" :image-size="80" />
            </template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="rulePage"
              :page-size="20"
              :total="rules.total"
              layout="total, prev, pager, next"
              @current-change="loadRules"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="通知静默" name="silences">
          <el-table v-loading="loading" :data="silences" stripe>
            <el-table-column prop="reason" label="原因" min-width="200" />
            <el-table-column label="范围" min-width="220">
              <template #default="{ row }">{{ scopeText(row.scope) }}</template>
            </el-table-column>
            <el-table-column label="开始" width="170">
              <template #default="{ row }">{{ formatTime(row.starts_at) }}</template>
            </el-table-column>
            <el-table-column label="结束" width="170">
              <template #default="{ row }">{{ formatTime(row.ends_at) }}</template>
            </el-table-column>
            <el-table-column prop="created_by" label="创建人" width="120" />
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">{{ row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="100" fixed="right">
              <template #default="{ row }">
                <el-button link type="danger" size="small" :disabled="row.status !== 'active'" @click="expireSilence(row)">结束</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无生效中的静默" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="维护窗口" name="windows">
          <el-table v-loading="loading" :data="windows" stripe>
            <el-table-column prop="name" label="窗口" min-width="200" />
            <el-table-column label="资源" min-width="200">
              <template #default="{ row }">{{ (row.target_ips || []).join(', ') || row.target_ip || '-' }}</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="windowTag(row.runtime_status)">{{ windowLabel(row.runtime_status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="开始" width="170">
              <template #default="{ row }">{{ formatTime(row.starts_at) }}</template>
            </el-table-column>
            <el-table-column label="结束" width="170">
              <template #default="{ row }">{{ formatTime(row.ends_at) }}</template>
            </el-table-column>
            <el-table-column prop="last_match_count" label="命中" width="80" />
            <el-table-column v-if="canManage" label="操作" width="130" fixed="right">
              <template #default="{ row }">
                <el-button link type="warning" size="small" :disabled="row.runtime_status === 'cancelled'" @click="cancelWindow(row)">取消</el-button>
                <el-button link type="danger" size="small" @click="removeWindow(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无维护窗口" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="通知渠道" name="channels">
          <div class="notification-switch">
            <div>
              <div class="notification-switch-title">自动通知总开关</div>
              <div class="notification-switch-hint">
                关闭后告警、SLA、密码轮换等后台自动投递全部停止，页面手动操作不受影响。
              </div>
            </div>
            <el-switch
              v-model="notificationSettings.automatic_enabled"
              :loading="notificationSettingsSaving"
              :disabled="!canManageChannels || !notificationSettings.env_enabled"
              @change="saveNotificationSettings"
            />
          </div>
          <el-alert
            v-if="notificationSettings.env_configured && !notificationSettings.env_enabled"
            type="warning"
            :closable="false"
            show-icon
            :title="`环境变量 ${notificationSettings.env_variable} 已关闭自动通知，页面开关无法开启。`"
            style="margin-bottom: 12px"
          />
          <el-alert
            type="info"
            :closable="false"
            show-icon
            title="全局通知渠道用于告警通知出站；Webhook 地址与 Secret 只保存不完整回显，留空表示保持原值。"
            style="margin-bottom: 12px"
          />
          <el-table v-loading="loading" :data="channels" stripe>
            <el-table-column prop="label" label="渠道" min-width="160" />
            <el-table-column label="启用" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '已启用' : '未启用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="Webhook" min-width="240">
              <template #default="{ row }">
                <span v-if="row.webhook_configured">{{ row.webhook_preview }}</span>
                <span v-else class="netops-muted">未配置</span>
              </template>
            </el-table-column>
            <el-table-column label="Secret" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.has_secret ? 'warning' : 'info'">{{ row.has_secret ? '已配置' : '无' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="updated_by" label="更新人" width="120" />
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canManageChannels" label="操作" width="130" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openChannelDialog(row)">配置</el-button>
                <el-button link type="danger" size="small" :disabled="!row.webhook_configured" @click="removeChannel(row)">清除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无通知渠道" :image-size="80" />
            </template>
          </el-table>

          <div class="email-section-head">
            <div class="email-section-title">邮件（SMTP）通道</div>
            <el-button
              v-if="canManage"
              type="primary"
              size="small"
              :loading="emailLoading"
              @click="openEmailDialog()"
            >
              新建邮件通道
            </el-button>
          </div>
          <el-alert
            type="info"
            :closable="false"
            show-icon
            title="邮件通道用于告警邮件通知；登录密码只保存不回显，留空表示保持原值。收件对象取平台活跃账号与用户组，测试发信只由管理员手动触发。"
            style="margin-bottom: 12px"
          />
          <el-table v-loading="emailLoading" :data="emailProfiles" stripe>
            <el-table-column prop="display_name" label="名称" min-width="150" />
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-switch
                  v-model="row.enabled"
                  size="small"
                  :disabled="!canManage || emailSaving"
                  @change="toggleEmailEnabled(row, $event)"
                />
              </template>
            </el-table-column>
            <el-table-column label="服务器" min-width="200">
              <template #default="{ row }">
                <span v-if="row.host">{{ row.host }}:{{ row.port }}</span>
                <span v-else class="netops-muted">未配置</span>
                <el-tag size="small" style="margin-left: 6px">{{ emailSecurityLabel(row.security) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="from_address" label="发件人" min-width="200">
              <template #default="{ row }">
                <span v-if="row.from_address">{{ row.from_address }}</span>
                <span v-else class="netops-muted">未配置</span>
              </template>
            </el-table-column>
            <el-table-column label="收件对象" width="130">
              <template #default="{ row }">
                <el-tag size="small" type="info">{{ emailTargetCount(row) }} 项</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="密码" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.has_password ? 'warning' : 'info'">{{ row.has_password ? '已配置' : '无' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="260" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openEmailDialog(row)">编辑</el-button>
                <el-button link type="success" size="small" :disabled="emailTestingId === row.id" @click="testEmailConnection(row)">测试连接</el-button>
                <el-button link type="warning" size="small" :disabled="emailTestingId === row.id" @click="testEmailSend(row)">测试发信</el-button>
                <el-button link type="danger" size="small" @click="removeEmailProfile(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无邮件通道" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="Webhook 接入" name="webhook">
          <el-alert
            type="info"
            :closable="false"
            show-icon
            title="Grafana 统一告警可通过 Webhook 写入平台告警中心；接口只记录告警生命周期，不投递通知，也不返回任何凭据。"
            style="margin-bottom: 12px"
          />
          <div class="webhook-grid">
            <div class="webhook-card">
              <div class="webhook-card-title">接入地址</div>
              <div class="webhook-value-row">
                <code>{{ webhookEndpoint }}</code>
                <el-button link type="primary" size="small" @click="copyWebhookText(webhookEndpoint)">复制</el-button>
              </div>
              <div class="webhook-card-title">鉴权请求头</div>
              <div class="webhook-value-row">
                <code>X-Netops-Webhook-Token: &lt;平台令牌&gt;</code>
              </div>
              <div class="webhook-hint netops-muted">
                令牌由服务端环境变量 NETOPS_GRAFANA_WEBHOOK_TOKEN 配置；未配置时接口返回 503，令牌不会在页面回显。
              </div>
            </div>
            <div class="webhook-card">
              <div class="webhook-card-title">请求示例</div>
              <pre class="webhook-payload">{{ webhookPayloadExample }}</pre>
              <el-button size="small" @click="copyWebhookText(webhookPayloadExample)">复制示例</el-button>
            </div>
          </div>
          <el-descriptions :column="2" border size="small" class="webhook-fields">
            <el-descriptions-item label="alerts">Grafana 统一告警数组，最多 500 条；也支持单条 title / ruleName 载荷。</el-descriptions-item>
            <el-descriptions-item label="labels.severity">critical / warning 映射平台级别，其余归为 major。</el-descriptions-item>
            <el-descriptions-item label="labels.hostname / device_id / ip">按设备 ID、主机名或 IP 关联 CMDB 设备。</el-descriptions-item>
            <el-descriptions-item label="status">firing 新增或刷新告警，resolved / ok 关闭告警。</el-descriptions-item>
            <el-descriptions-item label="fingerprint">去重键；缺失时按告警名 + 对象 + IP 生成。</el-descriptions-item>
            <el-descriptions-item label="startsAt">首次发生时间，缺省使用接收时间。</el-descriptions-item>
          </el-descriptions>
        </el-tab-pane>

        <el-tab-pane label="规则洞察" name="insights">
          <div v-loading="insights.loading">
            <div class="audit-grid insights-stats">
              <div class="audit-card audit-card--inline">
                <div class="stat-value">{{ insights.preview.alerts_24h }}</div>
                <div class="stat-label">近 24 小时告警</div>
              </div>
              <div class="audit-card audit-card--inline audit-card--success">
                <div class="stat-value">{{ insights.preview.resolved_24h }}</div>
                <div class="stat-label">近 24 小时恢复</div>
              </div>
              <div class="audit-card audit-card--inline audit-card--warning">
                <div class="stat-value">{{ insights.preview.repeated_key_count }}</div>
                <div class="stat-label">重复告警组</div>
              </div>
              <div class="audit-card audit-card--inline audit-card--danger">
                <div class="stat-value">{{ insights.notificationGroups.length }}</div>
                <div class="stat-label">通知分组</div>
              </div>
            </div>

            <div class="insights-columns">
              <div class="insights-section">
                <div class="insights-section-head">
                  <span class="insights-section-title">重复告警</span>
                  <span class="netops-muted">近 24 小时按去重键聚合</span>
                </div>
                <el-table :data="insights.preview.top_repeated_alerts" size="small" stripe>
                  <el-table-column prop="title" label="告警" min-width="180" show-overflow-tooltip />
                  <el-table-column label="级别" width="86">
                    <template #default="{ row }">
                      <el-tag size="small" :type="severityTag(row.severity)">{{ severityLabel(row.severity) }}</el-tag>
                    </template>
                  </el-table-column>
                  <el-table-column prop="event_count" label="次数" width="70" />
                  <el-table-column label="最近发生" width="160">
                    <template #default="{ row }">{{ formatTime(row.last_seen) }}</template>
                  </el-table-column>
                  <template #empty>
                    <el-empty description="近 24 小时没有重复告警" :image-size="60" />
                  </template>
                </el-table>
              </div>

              <div class="insights-section">
                <div class="insights-section-head">
                  <span class="insights-section-title">未关闭告警与通知分组</span>
                </div>
                <el-table :data="insights.preview.open_alert_groups" size="small" stripe>
                  <el-table-column prop="title" label="告警" min-width="160" show-overflow-tooltip />
                  <el-table-column label="级别" width="86">
                    <template #default="{ row }">
                      <el-tag size="small" :type="severityTag(row.severity)">{{ severityLabel(row.severity) }}</el-tag>
                    </template>
                  </el-table-column>
                  <el-table-column prop="open_count" label="未关闭" width="80" />
                  <template #empty>
                    <el-empty description="没有未关闭告警" :image-size="60" />
                  </template>
                </el-table>
                <div class="insights-options">
                  <el-tag
                    v-for="group in insights.notificationGroups"
                    :key="group.name"
                    size="small"
                    type="info"
                  >{{ group.name }} · {{ group.member_count }}</el-tag>
                  <span v-if="!insights.notificationGroups.length" class="netops-muted">暂无通知分组</span>
                </div>
              </div>
            </div>

            <div class="insights-section">
              <div class="insights-section-head">
                <span class="insights-section-title">规则变更历史</span>
                <div class="insights-filters">
                  <el-select
                    v-model="insights.historyRuleId"
                    placeholder="全部规则"
                    clearable
                    filterable
                    size="small"
                    class="insights-select"
                    @change="loadInsightHistory"
                  >
                    <el-option
                      v-for="rule in rules.items"
                      :key="rule.id"
                      :label="rule.name"
                      :value="rule.id"
                    />
                  </el-select>
                  <el-select
                    v-model="insights.historyLimit"
                    size="small"
                    class="insights-limit"
                    @change="loadInsightHistory"
                  >
                    <el-option v-for="size in [10, 20, 50, 100]" :key="size" :label="`最近 ${size} 条`" :value="size" />
                  </el-select>
                </div>
              </div>
              <el-table :data="insights.history.items" size="small" stripe>
                <el-table-column label="时间" width="170">
                  <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
                </el-table-column>
                <el-table-column prop="snapshot.name" label="规则" min-width="180" show-overflow-tooltip />
                <el-table-column prop="snapshot.metric_type" label="指标" min-width="140" />
                <el-table-column label="级别" width="86">
                  <template #default="{ row }">
                    <el-tag size="small" :type="severityTag(row.snapshot.severity)">{{ severityLabel(row.snapshot.severity) }}</el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="阈值" width="80">
                  <template #default="{ row }">{{ row.snapshot.threshold ?? '-' }}</template>
                </el-table-column>
                <el-table-column label="启用" width="70">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.snapshot.enabled ? 'success' : 'info'">{{ row.snapshot.enabled ? '是' : '否' }}</el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="changed_by" label="操作人" width="110" />
                <template #empty>
                  <el-empty description="暂无规则变更历史" :image-size="60" />
                </template>
              </el-table>
            </div>

            <div class="insights-section">
              <div class="insights-section-head">
                <span class="insights-section-title">授权范围目录</span>
                <div class="insights-filters">
                  <el-input
                    v-model="insights.scopeSearch"
                    placeholder="按名称 / IP / 序列号检索设备"
                    clearable
                    size="small"
                    class="insights-search"
                    @keyup.enter="loadInsightScope"
                  />
                  <el-button size="small" :loading="insights.scopeLoading" @click="loadInsightScope">检索</el-button>
                </div>
              </div>
              <el-alert
                v-if="insights.scope.missing_device_ids.length"
                type="warning"
                :closable="false"
                show-icon
                :title="`以下设备不在授权范围内或不存在：${insights.scope.missing_device_ids.join('、')}`"
                style="margin-bottom: 10px"
              />
              <div class="insights-options">
                <el-tag v-for="item in insights.scope.sites" :key="`site-${item.value}`" size="small" type="info">站点 {{ item.value }} · {{ item.count }}</el-tag>
                <el-tag v-for="item in insights.scope.roles" :key="`role-${item.value}`" size="small" type="info">角色 {{ item.value }} · {{ item.count }}</el-tag>
                <el-tag v-for="item in insights.scope.categories" :key="`category-${item.value}`" size="small" type="info">类别 {{ item.value }} · {{ item.count }}</el-tag>
                <el-tag v-for="item in insights.scope.platforms" :key="`platform-${item.value}`" size="small" type="info">平台 {{ item.value }} · {{ item.count }}</el-tag>
                <span v-if="!insights.scope.sites.length && !insights.scope.roles.length && !insights.scope.platforms.length" class="netops-muted">暂无范围候选</span>
              </div>
              <el-table :data="insights.scope.devices" size="small" stripe>
                <el-table-column prop="hostname" label="设备" min-width="170" show-overflow-tooltip />
                <el-table-column prop="ip_address" label="IP" width="140" />
                <el-table-column prop="platform" label="平台" width="110" />
                <el-table-column prop="role" label="角色" width="110" />
                <el-table-column prop="site" label="站点" min-width="120" />
                <el-table-column prop="status" label="状态" width="90" />
                <template #empty>
                  <el-empty description="输入关键词检索授权范围内的设备" :image-size="60" />
                </template>
              </el-table>
              <div class="insights-footnote">共 {{ insights.scope.device_total }} 台匹配设备，最多展示前 50 台。</div>
            </div>
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="ruleDialogVisible" :title="ruleEditing ? '编辑告警规则' : '新建告警规则'" width="680px">
      <el-form label-width="120px">
        <el-form-item label="名称" required>
          <el-input v-model="ruleForm.name" maxlength="160" />
        </el-form-item>
        <el-form-item label="指标类型" required>
          <el-select v-model="ruleForm.metric_type" filterable style="width: 100%">
            <el-option v-for="item in metricTypes" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="严重级别" required>
          <el-select v-model="ruleForm.severity" style="width: 100%">
            <el-option label="严重" value="critical" />
            <el-option label="重要" value="major" />
            <el-option label="警告" value="warning" />
          </el-select>
        </el-form-item>
        <el-form-item label="阈值">
          <el-input-number v-model="ruleForm.threshold" :precision="2" style="width: 100%" />
        </el-form-item>
        <el-form-item label="范围类型">
          <el-select v-model="ruleForm.scope_type" style="width: 100%">
            <el-option v-for="item in scopeTypes" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="范围值">
          <el-input v-model="ruleForm.scope_value" :disabled="ruleForm.scope_type === 'global'" placeholder="设备 ID、站点、角色或 JSON 条件" />
        </el-form-item>
        <el-form-item label="持续秒数">
          <el-input-number v-model="ruleForm.for_duration_seconds" :min="0" />
        </el-form-item>
        <el-form-item label="通知渠道">
          <el-select v-model="ruleForm.notification_channels" multiple style="width: 100%">
            <el-option v-for="item in channelOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <div class="netops-field-hint">{{ channelHint }}</div>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="ruleForm.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="ruleDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="ruleSaving" @click="saveRule">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="silenceDialogVisible" title="新建通知静默" width="620px">
      <el-form label-width="110px">
        <el-form-item label="原因" required>
          <el-input v-model="silenceForm.reason" maxlength="200" />
        </el-form-item>
        <el-form-item label="开始时间" required>
          <el-date-picker v-model="silenceForm.starts_at" type="datetime" style="width: 100%" />
        </el-form-item>
        <el-form-item label="结束时间" required>
          <el-date-picker v-model="silenceForm.ends_at" type="datetime" style="width: 100%" />
        </el-form-item>
        <el-form-item label="设备 ID">
          <el-input v-model="silenceForm.deviceIds" placeholder="多个用逗号分隔" />
        </el-form-item>
        <el-form-item label="站点 ID">
          <el-input v-model="silenceForm.siteIds" placeholder="多个用逗号分隔" />
        </el-form-item>
        <el-form-item label="告警类型">
          <el-input v-model="silenceForm.alertTypes" placeholder="多个用逗号分隔" />
        </el-form-item>
        <div class="netops-form-hint">范围全部留空表示静默所有告警；静默期间告警仍会生成并保留记录。</div>
      </el-form>
      <template #footer>
        <el-button @click="silenceDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="silenceSaving" @click="saveSilence">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="windowDialogVisible" title="新建维护窗口" width="640px">
      <el-form label-width="120px">
        <el-form-item label="名称" required>
          <el-input v-model="windowForm.name" maxlength="160" />
        </el-form-item>
        <el-form-item label="资源 IP" required>
          <el-input v-model="windowForm.targetIps" placeholder="多个 IP 用逗号分隔" />
        </el-form-item>
        <el-form-item label="开始时间" required>
          <el-date-picker v-model="windowForm.starts_at" type="datetime" style="width: 100%" />
        </el-form-item>
        <el-form-item label="结束时间" required>
          <el-date-picker v-model="windowForm.ends_at" type="datetime" style="width: 100%" />
        </el-form-item>
        <el-form-item label="原因">
          <el-input v-model="windowForm.reason" />
        </el-form-item>
        <el-form-item label="标题匹配">
          <el-input v-model="windowForm.title_pattern" placeholder="可选，用于条件模式" />
        </el-form-item>
        <div class="netops-form-hint">按资源匹配时填写 IP；窗口内命中的告警会被抑制通知，记录仍然保留。</div>
      </el-form>
      <template #footer>
        <el-button @click="windowDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="windowSaving" @click="saveWindow">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="channelDialogVisible" :title="`配置${channelForm.label || '通知渠道'}`" width="600px">
      <el-form label-width="110px">
        <el-form-item label="Webhook 地址">
          <el-input
            v-model="channelForm.webhook_url"
            :placeholder="channelForm.webhook_configured ? '已配置，留空保持不变' : 'https://...'"
            maxlength="2000"
          />
          <div class="netops-field-hint">{{ channelForm.webhook_preview || '尚未配置 Webhook' }}</div>
        </el-form-item>
        <el-form-item label="Secret">
          <el-input
            v-model="channelForm.secret"
            :placeholder="channelForm.has_secret ? '已配置，留空保持不变' : '可选，用于签名校验'"
            maxlength="512"
            show-password
          />
        </el-form-item>
        <el-form-item label="清除 Secret">
          <el-switch v-model="channelForm.clear_secret" :disabled="!channelForm.has_secret" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="channelForm.enabled" />
        </el-form-item>
        <div class="netops-form-hint">启用前必须配置 Webhook 地址；接口不会回显完整地址与 Secret。</div>
      </el-form>
      <template #footer>
        <el-button @click="channelDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="channelSaving" @click="saveChannel">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="emailDialogVisible"
      :title="emailEditingId ? '编辑邮件通道' : '新建邮件通道'"
      width="640px"
    >
      <el-form :model="emailForm" label-width="110px">
        <el-form-item label="显示名称">
          <el-input v-model="emailForm.display_name" maxlength="120" placeholder="如：值班邮件通道" />
        </el-form-item>
        <el-form-item label="SMTP 服务器">
          <el-input v-model="emailForm.host" placeholder="smtp.example.com" />
        </el-form-item>
        <el-form-item label="端口">
          <el-input-number v-model="emailForm.port" :min="1" :max="65535" />
          <span class="netops-field-hint" style="margin-left: 8px">SSL 常用 465，STARTTLS 常用 587。</span>
        </el-form-item>
        <el-form-item label="加密方式">
          <el-select v-model="emailForm.security" style="width: 220px">
            <el-option label="STARTTLS" value="starttls" />
            <el-option label="SSL" value="ssl" />
            <el-option label="不加密" value="none" />
          </el-select>
        </el-form-item>
        <el-form-item label="登录账号">
          <el-input v-model="emailForm.username" placeholder="可选" />
        </el-form-item>
        <el-form-item label="登录密码">
          <el-input
            v-model="emailForm.password"
            type="password"
            show-password
            :placeholder="emailForm.has_password ? '已配置，留空保持不变' : '可选，保存后不回显'"
          />
        </el-form-item>
        <el-form-item label="清除密码">
          <el-switch v-model="emailForm.clear_password" :disabled="!emailForm.has_password" />
        </el-form-item>
        <el-form-item label="发件人地址">
          <el-input v-model="emailForm.from_address" placeholder="netops@example.com" />
        </el-form-item>
        <el-form-item label="发件人名称">
          <el-input v-model="emailForm.from_name" maxlength="120" />
        </el-form-item>
        <el-form-item label="回信地址">
          <el-input v-model="emailForm.reply_to" placeholder="可选" />
        </el-form-item>
        <el-form-item label="连接超时">
          <el-input-number v-model="emailForm.connect_timeout_seconds" :min="1" :max="120" />
          <span class="netops-field-hint" style="margin-left: 8px">秒</span>
        </el-form-item>
        <el-form-item label="发送超时">
          <el-input-number v-model="emailForm.send_timeout_seconds" :min="1" :max="120" />
          <span class="netops-field-hint" style="margin-left: 8px">秒</span>
        </el-form-item>
        <el-form-item label="每分钟上限">
          <el-input-number v-model="emailForm.rate_limit_per_minute" :min="1" :max="10000" />
        </el-form-item>
        <el-form-item label="用户组">
          <el-select v-model="emailForm.group_names" multiple filterable style="width: 100%" placeholder="选择收件用户组">
            <el-option
              v-for="group in emailRecipients.groups"
              :key="group.name"
              :label="`${group.name}（${group.member_count} 人）`"
              :value="group.name"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="指定账号">
          <el-select v-model="emailForm.user_ids" multiple filterable style="width: 100%" placeholder="选择收件账号">
            <el-option
              v-for="user in emailRecipients.users"
              :key="user.id"
              :label="`${user.display_name || user.username}（${user.email || '未配置邮箱'}）`"
              :value="user.id"
              :disabled="!user.email"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="emailForm.enabled" />
        </el-form-item>
        <div class="netops-form-hint">至少要选择一个用户组或账号；启用只代表该档案参与告警投递，不会自动发送测试邮件。</div>
      </el-form>
      <template #footer>
        <el-button @click="emailDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="emailSaving" @click="saveEmailProfile">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, RefreshRight, SetUp } from '@element-plus/icons-vue'
import {
  cancelAlertMaintenanceWindow,
  batchDeleteAlertRules,
  batchToggleAlertRules,
  createAlertMaintenanceWindow,
  createAlertRule,
  createAlertSilence,
  deleteAlertMaintenanceWindow,
  deleteAlertRule,
  createAlertEmailProfile,
  deleteAlertEmailProfile,
  deleteNotificationChannel,
  expireAlertSilence,
  getAlertNotificationSettings,
  getAlertRulePreview,
  getAlertRuleScopeCatalog,
  listAlertEmailProfiles,
  listAlertEmailRecipients,
  listAlertMaintenanceWindows,
  listAlertRuleHistory,
  listAlertRuleNotificationGroups,
  listAlertRules,
  listAlertSilences,
  listNotificationChannels,
  saveAlertNotificationSettings,
  saveNotificationChannel,
  setAlertEmailProfileEnabled,
  testAlertEmailProfileConnection,
  testAlertEmailProfileSend,
  updateAlertEmailProfile,
  updateAlertRule,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.alert.manage'))
const canManageChannels = computed(() => authStore.hasPermission('netops.monitoring.manage'))

const loading = ref(false)
const errorMessage = ref('')
const activeTab = ref('rules')

const webhookEndpoint = 'POST /api/netops/alerts/webhook/grafana/'
const webhookPayloadExample = `{
  "alerts": [
    {
      "status": "firing",
      "fingerprint": "demo-fingerprint",
      "startsAt": "2026-01-01T00:00:00Z",
      "labels": {
        "alertname": "HighCPU",
        "severity": "critical",
        "hostname": "<设备主机名>"
      },
      "annotations": {
        "summary": "CPU 使用率过高",
        "description": "5 分钟平均 CPU 使用率超过 90%"
      }
    }
  ]
}`

async function copyWebhookText(text) {
  try {
    await navigator.clipboard.writeText(String(text || ''))
    ElMessage.success('已复制')
  } catch {
    ElMessage.warning('浏览器不支持自动复制，请手动选择文本')
  }
}
const rules = ref({ items: [], total: 0, supported_metric_types: [] })
const rulePage = ref(1)
const silences = ref([])
const windows = ref([])
const channels = ref([])
const notificationSettingsSaving = ref(false)
const notificationSettings = reactive({
  automatic_enabled: true,
  env_configured: false,
  env_enabled: true,
  effective_enabled: true,
  env_variable: 'NEXORA_AUTOMATIC_NOTIFICATIONS_ENABLED',
})

const emptyInsightScope = () => ({
  sites: [], roles: [], categories: [], platforms: [],
  devices: [], device_total: 0, missing_device_ids: [],
})
const insights = reactive({
  loading: false,
  preview: {
    alerts_24h: 0,
    resolved_24h: 0,
    repeated_key_count: 0,
    top_repeated_alerts: [],
    open_alert_groups: [],
  },
  notificationGroups: [],
  history: { items: [] },
  historyRuleId: '',
  historyLimit: 20,
  scopeSearch: '',
  scopeLoading: false,
  scope: emptyInsightScope(),
})

const ruleSelection = ref([])
const ruleBatchLoading = ref(false)
const ruleDialogVisible = ref(false)
const ruleSaving = ref(false)
const ruleEditing = ref(null)
const ruleForm = reactive({
  name: '',
  metric_type: '',
  severity: 'major',
  threshold: null,
  scope_type: 'global',
  scope_value: '',
  for_duration_seconds: 0,
  notification_channels: ['feishu'],
  enabled: true,
})

const silenceDialogVisible = ref(false)
const silenceSaving = ref(false)
const silenceForm = reactive({
  reason: '',
  starts_at: '',
  ends_at: '',
  deviceIds: '',
  siteIds: '',
  alertTypes: '',
})

const windowDialogVisible = ref(false)
const windowSaving = ref(false)
const windowForm = reactive({
  name: '',
  targetIps: '',
  starts_at: '',
  ends_at: '',
  reason: '',
  title_pattern: '',
})

const channelDialogVisible = ref(false)
const channelSaving = ref(false)
const channelForm = reactive({
  platform: '',
  label: '',
  webhook_url: '',
  secret: '',
  clear_secret: false,
  enabled: false,
  webhook_configured: false,
  webhook_preview: '',
  has_secret: false,
})

const emailLoading = ref(false)
const emailSaving = ref(false)
const emailTestingId = ref('')
const emailProfiles = ref([])
const emailRecipients = reactive({ groups: [], users: [] })
const emailDialogVisible = ref(false)
const emailEditingId = ref('')
const emailForm = reactive({
  display_name: '',
  host: '',
  port: 587,
  security: 'starttls',
  username: '',
  password: '',
  clear_password: false,
  has_password: false,
  from_address: '',
  from_name: 'Nexora',
  reply_to: '',
  connect_timeout_seconds: 10,
  send_timeout_seconds: 20,
  rate_limit_per_minute: 60,
  group_names: [],
  user_ids: [],
  enabled: false,
})

const metricTypes = computed(() => {
  const supported = rules.value.supported_metric_types
  if (Array.isArray(supported) && supported.length) return supported
  return Object.keys(rules.value.collection_catalog || {})
})
const scopeTypes = ['global', 'site', 'device', 'devices', 'interface', 'role', 'composite', 'ip', 'tag']
const hostMetric = computed(() => String(ruleForm.metric_type || '').startsWith('host_'))
const channelOptions = computed(() => {
  const options = [
    { value: 'feishu', label: '飞书 Webhook' },
    { value: 'email', label: '邮件' },
  ]
  if (hostMetric.value) options.unshift({ value: 'workspace', label: '站内通知' })
  return options
})
const channelHint = computed(() => (
  hostMetric.value
    ? '主机类指标可用站内通知、飞书或邮件；留空时默认站内通知。'
    : '网络指标使用飞书 Webhook 或邮件；留空时默认飞书。'
))
const defaultChannels = computed(() => (hostMetric.value ? ['workspace'] : ['feishu']))
const allowedChannels = computed(() => channelOptions.value.map(item => item.value))
const enabledRules = computed(() => (rules.value.items || []).filter(item => item.enabled).length)
const activeWindows = computed(() => (windows.value || []).filter(item => item.runtime_status === 'active').length)

function severityTag(value) {
  return { critical: 'danger', major: 'warning', warning: 'info' }[value] || 'info'
}

function severityLabel(value) {
  return { critical: '严重', major: '重要', warning: '警告' }[value] || value || '-'
}

function windowTag(status) {
  return { active: 'danger', scheduled: 'warning', expired: 'info', cancelled: 'info' }[status] || 'info'
}

function windowLabel(status) {
  return { active: '进行中', scheduled: '待开始', expired: '已结束', cancelled: '已取消' }[status] || status || '-'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function scopeText(scope) {
  if (!scope || !Object.keys(scope).length) return '全部告警'
  return Object.entries(scope)
    .map(([key, value]) => `${key}: ${Array.isArray(value) ? value.join(', ') : value}`)
    .join('；')
}

function splitIds(value) {
  return String(value || '')
    .split(',')
    .map(item => item.trim())
    .filter(Boolean)
}

function errorText(error, fallback) {
  const data = error?.response?.data
  if (typeof data === 'string' && data) return data
  if (Array.isArray(data) && data.length) return data.join('；')
  if (data?.detail) return data.detail
  return fallback
}

function handleRuleSelection(rows) {
  ruleSelection.value = Array.isArray(rows) ? rows : []
}

function selectedRuleIds() {
  return ruleSelection.value.map(row => row.id).filter(Boolean)
}

async function batchToggleRules(enabled) {
  const ids = selectedRuleIds()
  if (!ids.length) return
  ruleBatchLoading.value = true
  try {
    const data = await batchToggleAlertRules({ rule_ids: ids, enabled })
    ElMessage.success(
      `${enabled ? '批量启用' : '批量停用'}完成：更新 ${data?.updated_count ?? 0} 条，`
      + `跳过 ${data?.skipped_count ?? 0} 条`,
    )
    ruleSelection.value = []
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, enabled ? '批量启用告警规则失败' : '批量停用告警规则失败'))
  } finally {
    ruleBatchLoading.value = false
  }
}

async function batchDeleteRules() {
  const ids = selectedRuleIds()
  if (!ids.length) return
  try {
    await ElMessageBox.confirm(
      `删除选中的 ${ids.length} 条告警规则？删除前的规则快照会保留在变更历史中。`,
      '批量删除告警规则',
      { type: 'warning' },
    )
  } catch {
    return
  }
  ruleBatchLoading.value = true
  try {
    const data = await batchDeleteAlertRules({ rule_ids: ids })
    ElMessage.success(
      `已删除 ${data?.deleted_count ?? 0} 条，跳过 ${data?.skipped_count ?? 0} 条`,
    )
    ruleSelection.value = []
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '批量删除告警规则失败'))
  } finally {
    ruleBatchLoading.value = false
  }
}

async function loadRules() {
  const data = await listAlertRules({ page: rulePage.value, page_size: 20 })
  rules.value = data || { items: [], total: 0, supported_metric_types: [] }
}

async function loadChannels() {
  const data = await listNotificationChannels()
  channels.value = data?.items || []
}

async function loadNotificationSettings() {
  const data = await getAlertNotificationSettings()
  Object.assign(notificationSettings, data || {})
}

async function saveNotificationSettings(value) {
  notificationSettingsSaving.value = true
  try {
    const data = await saveAlertNotificationSettings({ automatic_enabled: Boolean(value) })
    Object.assign(notificationSettings, data || {})
    ElMessage.success(data?.effective_enabled ? '自动通知已开启' : '自动通知已关闭')
  } catch (error) {
    notificationSettings.automatic_enabled = !value
    ElMessage.error(errorText(error, '保存自动通知开关失败'))
  } finally {
    notificationSettingsSaving.value = false
  }
}

async function loadInsightHistory() {
  const data = await listAlertRuleHistory({
    limit: insights.historyLimit,
    rule_id: insights.historyRuleId || '',
  })
  insights.history = { items: data?.items || [] }
}

async function loadInsightScope() {
  insights.scopeLoading = true
  try {
    const data = await getAlertRuleScopeCatalog({ search: insights.scopeSearch.trim() })
    insights.scope = { ...emptyInsightScope(), ...(data || {}) }
  } finally {
    insights.scopeLoading = false
  }
}

async function loadInsights() {
  insights.loading = true
  errorMessage.value = ''
  const results = await Promise.allSettled([
    getAlertRulePreview(),
    listAlertRuleNotificationGroups(),
    loadInsightHistory(),
    loadInsightScope(),
  ])
  if (results[0].status === 'fulfilled') {
    insights.preview = {
      ...insights.preview,
      ...(results[0].value || {}),
    }
  }
  if (results[1].status === 'fulfilled') {
    insights.notificationGroups = results[1].value?.items || []
  }
  if (results.some(item => item.status === 'rejected')) {
    errorMessage.value = '部分规则洞察读取失败，请确认引擎与数据库可用。'
  }
  insights.loading = false
}

watch(activeTab, (tab) => {
  if (tab === 'insights') loadInsights()
})

function refreshCurrent() {
  if (activeTab.value === 'insights') {
    loadInsights()
    return
  }
  loadAll()
}

async function loadAll() {
  loading.value = true
  errorMessage.value = ''
  const results = await Promise.allSettled([
    loadRules(),
    listAlertSilences({ status: 'active', limit: 200 }),
    listAlertMaintenanceWindows({ status: 'all', page: 1, page_size: 100 }),
    loadChannels(),
    loadNotificationSettings(),
    loadEmailProfiles(),
  ])
  if (results[1].status === 'fulfilled') {
    silences.value = results[1].value?.items || []
  }
  if (results[2].status === 'fulfilled') {
    windows.value = results[2].value?.items || []
  }
  if (results.some(item => item.status === 'rejected')) {
    errorMessage.value = '部分告警配置读取失败，请确认引擎与数据库可用。'
  }
  loading.value = false
}

function openRuleDialog(row = null) {
  ruleEditing.value = row?.id || null
  Object.assign(ruleForm, {
    name: row?.name || '',
    metric_type: row?.metric_type || metricTypes.value[0] || '',
    severity: row?.severity || 'major',
    threshold: row?.threshold ?? null,
    scope_type: row?.scope_type || 'global',
    scope_value: row?.scope_value || '',
    for_duration_seconds: row?.for_duration_seconds || 0,
    notification_channels: row?.notification_channels?.length
      ? [...row.notification_channels]
      : (String(row?.metric_type || metricTypes.value[0] || '').startsWith('host_') ? ['workspace'] : ['feishu']),
    enabled: row?.enabled !== false,
  })
  ruleDialogVisible.value = true
}

async function saveRule() {
  if (!ruleForm.name.trim()) {
    ElMessage.warning('请输入规则名称')
    return
  }
  if (!ruleForm.metric_type) {
    ElMessage.warning('请选择指标类型')
    return
  }
  const channels = (ruleForm.notification_channels || []).filter(item => allowedChannels.value.includes(item))
  if (!channels.length) channels.push(...defaultChannels.value)
  const payload = {
    name: ruleForm.name.trim(),
    metric_type: ruleForm.metric_type,
    severity: ruleForm.severity,
    threshold: ruleForm.threshold,
    scope_type: ruleForm.scope_type,
    scope_value: ruleForm.scope_type === 'global' ? '' : ruleForm.scope_value,
    for_duration_seconds: ruleForm.for_duration_seconds,
    notification_channels: channels,
    enabled: ruleForm.enabled,
  }
  ruleSaving.value = true
  try {
    if (ruleEditing.value) {
      await updateAlertRule(ruleEditing.value, payload)
      ElMessage.success('告警规则已更新')
    } else {
      await createAlertRule(payload)
      ElMessage.success('告警规则已创建')
    }
    ruleDialogVisible.value = false
    await loadRules()
  } catch (error) {
    ElMessage.error(errorText(error, '保存告警规则失败'))
  } finally {
    ruleSaving.value = false
  }
}

async function removeRule(row) {
  try {
    await ElMessageBox.confirm(`删除告警规则 ${row.name}？`, '删除规则', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteAlertRule(row.id)
    ElMessage.success('告警规则已删除')
    await loadRules()
  } catch (error) {
    ElMessage.error(errorText(error, '删除告警规则失败'))
  }
}

function openSilenceDialog() {
  const now = new Date()
  const end = new Date(now.getTime() + 60 * 60 * 1000)
  Object.assign(silenceForm, {
    reason: '',
    starts_at: now,
    ends_at: end,
    deviceIds: '',
    siteIds: '',
    alertTypes: '',
  })
  silenceDialogVisible.value = true
}

async function saveSilence() {
  if (!silenceForm.reason.trim()) {
    ElMessage.warning('请输入静默原因')
    return
  }
  if (!silenceForm.starts_at || !silenceForm.ends_at) {
    ElMessage.warning('请选择静默时间范围')
    return
  }
  const scope = {}
  const deviceIds = splitIds(silenceForm.deviceIds)
  const siteIds = splitIds(silenceForm.siteIds)
  const alertTypes = splitIds(silenceForm.alertTypes)
  if (deviceIds.length) scope.device_ids = deviceIds
  if (siteIds.length) scope.site_ids = siteIds
  if (alertTypes.length) scope.alert_types = alertTypes
  silenceSaving.value = true
  try {
    await createAlertSilence({
      reason: silenceForm.reason.trim(),
      starts_at: new Date(silenceForm.starts_at).toISOString(),
      ends_at: new Date(silenceForm.ends_at).toISOString(),
      scope,
    })
    ElMessage.success('通知静默已创建')
    silenceDialogVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '创建静默失败'))
  } finally {
    silenceSaving.value = false
  }
}

async function expireSilence(row) {
  try {
    await ElMessageBox.confirm(`结束静默「${row.reason}」？`, '结束静默', { type: 'warning' })
  } catch {
    return
  }
  try {
    await expireAlertSilence(row.id)
    ElMessage.success('静默已结束')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '结束静默失败'))
  }
}

function openWindowDialog() {
  const now = new Date()
  const end = new Date(now.getTime() + 60 * 60 * 1000)
  Object.assign(windowForm, {
    name: '',
    targetIps: '',
    starts_at: now,
    ends_at: end,
    reason: '',
    title_pattern: '',
  })
  windowDialogVisible.value = true
}

async function saveWindow() {
  if (!windowForm.name.trim()) {
    ElMessage.warning('请输入窗口名称')
    return
  }
  const targetIps = splitIds(windowForm.targetIps)
  if (!targetIps.length) {
    ElMessage.warning('请填写至少一个资源 IP')
    return
  }
  if (!windowForm.starts_at || !windowForm.ends_at) {
    ElMessage.warning('请选择维护时间范围')
    return
  }
  windowSaving.value = true
  try {
    await createAlertMaintenanceWindow({
      name: windowForm.name.trim(),
      target_ips: targetIps,
      target_ip: targetIps[0],
      starts_at: new Date(windowForm.starts_at).toISOString(),
      ends_at: new Date(windowForm.ends_at).toISOString(),
      reason: windowForm.reason,
      title_pattern: windowForm.title_pattern,
    })
    ElMessage.success('维护窗口已创建')
    windowDialogVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '创建维护窗口失败'))
  } finally {
    windowSaving.value = false
  }
}

async function cancelWindow(row) {
  try {
    await ElMessageBox.confirm(`取消维护窗口 ${row.name}？`, '取消窗口', { type: 'warning' })
  } catch {
    return
  }
  try {
    await cancelAlertMaintenanceWindow(row.id)
    ElMessage.success('维护窗口已取消')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '取消维护窗口失败'))
  }
}

async function removeWindow(row) {
  try {
    await ElMessageBox.confirm(`删除维护窗口 ${row.name}？`, '删除窗口', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteAlertMaintenanceWindow(row.id)
    ElMessage.success('维护窗口已删除')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '删除维护窗口失败'))
  }
}

function openChannelDialog(row) {
  Object.assign(channelForm, {
    platform: row.platform,
    label: row.label,
    webhook_url: '',
    secret: '',
    clear_secret: false,
    enabled: Boolean(row.enabled),
    webhook_configured: Boolean(row.webhook_configured),
    webhook_preview: row.webhook_preview || '',
    has_secret: Boolean(row.has_secret),
  })
  channelDialogVisible.value = true
}

async function saveChannel() {
  if (!channelForm.platform) return
  if (channelForm.enabled && !channelForm.webhook_configured && !channelForm.webhook_url.trim()) {
    ElMessage.warning('启用通知渠道前必须配置 Webhook 地址')
    return
  }
  channelSaving.value = true
  try {
    const payload = {
      enabled: channelForm.enabled,
      clear_secret: channelForm.clear_secret,
    }
    if (channelForm.webhook_url.trim()) payload.webhook_url = channelForm.webhook_url.trim()
    if (channelForm.secret.trim()) payload.secret = channelForm.secret.trim()
    await saveNotificationChannel(channelForm.platform, payload)
    ElMessage.success('通知渠道已保存')
    channelDialogVisible.value = false
    await loadChannels()
  } catch (error) {
    ElMessage.error(errorText(error, '保存通知渠道失败'))
  } finally {
    channelSaving.value = false
  }
}

async function removeChannel(row) {
  try {
    await ElMessageBox.confirm(`清除 ${row.label} 的 Webhook 与 Secret？`, '清除通知渠道', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteNotificationChannel(row.platform)
    ElMessage.success('通知渠道已清除')
    await loadChannels()
  } catch (error) {
    ElMessage.error(errorText(error, '清除通知渠道失败'))
  }
}

function emailSecurityLabel(value) {
  return { ssl: 'SSL', starttls: 'STARTTLS', none: '不加密' }[value] || value || '-'
}

function emailTargetCount(row) {
  return Array.isArray(row?.recipient_targets) ? row.recipient_targets.length : 0
}

async function loadEmailProfiles() {
  emailLoading.value = true
  try {
    const data = await listAlertEmailProfiles()
    emailProfiles.value = data?.items || []
  } finally {
    emailLoading.value = false
  }
}

async function loadEmailRecipients() {
  const data = await listAlertEmailRecipients()
  emailRecipients.groups = data?.groups || []
  emailRecipients.users = data?.users || []
}

async function openEmailDialog(row = null) {
  emailEditingId.value = row?.id || ''
  const targets = Array.isArray(row?.recipient_targets) ? row.recipient_targets : []
  Object.assign(emailForm, {
    display_name: row?.display_name || '',
    host: row?.host || '',
    port: row?.port || 587,
    security: row?.security || 'starttls',
    username: row?.username || '',
    password: '',
    clear_password: false,
    has_password: Boolean(row?.has_password),
    from_address: row?.from_address || '',
    from_name: row?.from_name || 'Nexora',
    reply_to: row?.reply_to || '',
    connect_timeout_seconds: row?.connect_timeout_seconds || 10,
    send_timeout_seconds: row?.send_timeout_seconds || 20,
    rate_limit_per_minute: row?.rate_limit_per_minute || 60,
    group_names: targets.filter(item => item.kind === 'group').map(item => item.group_name),
    user_ids: targets.filter(item => item.kind === 'user').map(item => item.user_id),
    enabled: Boolean(row?.enabled),
  })
  emailDialogVisible.value = true
  try {
    await loadEmailRecipients()
  } catch (error) {
    ElMessage.error(errorText(error, '读取收件人目录失败'))
  }
}

async function saveEmailProfile() {
  if (!emailForm.host.trim()) {
    ElMessage.warning('请填写 SMTP 服务器地址')
    return
  }
  if (!emailForm.from_address.trim()) {
    ElMessage.warning('请填写发件人地址')
    return
  }
  if (!emailForm.group_names.length && !emailForm.user_ids.length) {
    ElMessage.warning('至少要选择一个用户组或收件账号')
    return
  }
  const payload = {
    display_name: emailForm.display_name.trim(),
    host: emailForm.host.trim(),
    port: Number(emailForm.port) || 587,
    security: emailForm.security,
    username: emailForm.username.trim(),
    clear_password: Boolean(emailForm.clear_password),
    from_address: emailForm.from_address.trim(),
    from_name: emailForm.from_name.trim(),
    reply_to: emailForm.reply_to.trim(),
    connect_timeout_seconds: Number(emailForm.connect_timeout_seconds) || 10,
    send_timeout_seconds: Number(emailForm.send_timeout_seconds) || 20,
    rate_limit_per_minute: Number(emailForm.rate_limit_per_minute) || 60,
    enabled: Boolean(emailForm.enabled),
    recipient_targets: [
      ...emailForm.group_names.map(name => ({ kind: 'group', group_name: name })),
      ...emailForm.user_ids.map(id => ({ kind: 'user', user_id: id })),
    ],
  }
  if (emailForm.password.trim()) payload.password = emailForm.password.trim()
  emailSaving.value = true
  try {
    if (emailEditingId.value) {
      await updateAlertEmailProfile(emailEditingId.value, payload)
    } else {
      await createAlertEmailProfile(payload)
    }
    ElMessage.success('邮件通道已保存')
    emailDialogVisible.value = false
    await loadEmailProfiles()
  } catch (error) {
    ElMessage.error(errorText(error, '保存邮件通道失败'))
  } finally {
    emailSaving.value = false
  }
}

async function toggleEmailEnabled(row, value) {
  try {
    await setAlertEmailProfileEnabled(row.id, Boolean(value))
    ElMessage.success(value ? '邮件通道已启用' : '邮件通道已停用')
  } catch (error) {
    row.enabled = !value
    ElMessage.error(errorText(error, '切换邮件通道状态失败'))
  }
}

async function testEmailConnection(row) {
  emailTestingId.value = row.id
  try {
    const data = await testAlertEmailProfileConnection(row.id)
    ElMessage.success(data?.authenticated ? 'SMTP 连接与认证成功' : 'SMTP 连接成功（未认证）')
  } catch (error) {
    ElMessage.error(errorText(error, 'SMTP 连接测试失败'))
  } finally {
    emailTestingId.value = ''
  }
}

async function testEmailSend(row) {
  let recipient = ''
  try {
    const result = await ElMessageBox.prompt(
      '填写收件邮箱；留空则发送到当前账号邮箱。',
      '测试发送邮件',
      { inputPlaceholder: '可选', confirmButtonText: '发送', cancelButtonText: '取消' },
    )
    recipient = String(result?.value || '').trim()
  } catch {
    return
  }
  emailTestingId.value = row.id
  try {
    const data = await testAlertEmailProfileSend(row.id, recipient)
    ElMessage.success(`测试邮件已发送（${data?.recipient_count || 1} 位收件人）`)
  } catch (error) {
    ElMessage.error(errorText(error, '测试发信失败'))
  } finally {
    emailTestingId.value = ''
  }
}

async function removeEmailProfile(row) {
  try {
    await ElMessageBox.confirm(
      `删除邮件通道「${row.display_name}」？删除后该档案不再参与告警投递。`,
      '删除邮件通道',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await deleteAlertEmailProfile(row.id)
    ElMessage.success('邮件通道已删除')
    await loadEmailProfiles()
  } catch (error) {
    ElMessage.error(errorText(error, '删除邮件通道失败'))
  }
}

onMounted(loadAll)
</script>

<style scoped>
.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.netops-form-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
  margin-left: 110px;
}

.netops-field-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
  margin-top: 4px;
}

.netops-muted {
  color: var(--el-text-color-secondary);
}

.notification-switch {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 16px;
  margin-bottom: 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-blank);
}

.notification-switch-title {
  font-weight: 600;
}

.notification-switch-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
  margin-top: 2px;
}

.rule-batch-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}

.email-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 20px 0 12px;
}

.email-section-title {
  font-weight: 600;
}

.insights-stats {
  margin-bottom: 16px;
}

.insights-columns {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.insights-section {
  margin-bottom: 16px;
}

.insights-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}

.insights-section-title {
  font-weight: 600;
}

.insights-filters {
  display: flex;
  align-items: center;
  gap: 8px;
}

.insights-select {
  width: 200px;
}

.insights-limit {
  width: 120px;
}

.insights-search {
  width: 240px;
}

.insights-options {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 10px 0;
}

.insights-footnote {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  margin-top: 8px;
}

.webhook-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}

.webhook-card {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 14px;
  background: var(--el-fill-color-blank);
}

.webhook-card-title {
  font-weight: 600;
  margin-bottom: 6px;
}

.webhook-value-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.webhook-value-row code {
  padding: 2px 6px;
  border-radius: 4px;
  background: var(--el-fill-color-light);
  word-break: break-all;
}

.webhook-hint {
  font-size: 12px;
  line-height: 1.5;
}

.webhook-payload {
  margin: 0 0 10px;
  padding: 10px;
  border-radius: 6px;
  background: var(--el-fill-color-light);
  font-size: 12px;
  line-height: 1.5;
  overflow: auto;
  max-height: 220px;
}

.webhook-fields {
  margin-top: 4px;
}
</style>
