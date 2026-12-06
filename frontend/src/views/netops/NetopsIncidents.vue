<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><WarningFilled /></el-icon></span>
          <h2>故障事件</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.active_total }}</div>
        <div class="stat-label">活动事件</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ summary.critical }}</div>
        <div class="stat-label">严重</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ summary.investigating }}</div>
        <div class="stat-label">处理中</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ summary.impact_device_count }}</div>
        <div class="stat-label">影响设备</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">事件列表</span>
          <span class="toolbar-desc">事件由活动告警归并生成；确认、处理、解决会同步关联告警，并可转入故障工单。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" :loading="syncing" @click="syncProjection">
            <el-icon><Connection /></el-icon>
            同步事件
          </el-button>
          <el-button @click="openRules">
            <el-icon><Setting /></el-icon>
            {{ canManage ? '聚合规则' : '查看规则' }}
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-select v-model="filters.status" placeholder="状态" style="width: 130px" @change="applyFilters">
            <el-option label="活动事件" value="active" />
            <el-option label="待处理" value="open" />
            <el-option label="已确认" value="acknowledged" />
            <el-option label="处理中" value="investigating" />
            <el-option label="已解决" value="resolved" />
            <el-option label="全部" value="all" />
          </el-select>
          <el-select v-model="filters.severity" clearable placeholder="严重级别" style="width: 130px">
            <el-option label="严重" value="critical" />
            <el-option label="重要" value="major" />
            <el-option label="警告" value="warning" />
            <el-option label="提示" value="info" />
          </el-select>
          <el-button type="primary" @click="applyFilters">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="items" stripe @row-click="openIncident">
        <el-table-column label="级别" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="severityTagType(row.severity)">
              {{ severityLabel(row.severity) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="事件" min-width="280">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.title }}</span>
              <span class="netops-device-sub">
                {{ row.hostname || row.primary_device_id || '-' }}
                <template v-if="row.site"> · {{ row.site }}</template>
              </span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTagType(row.status)">
              {{ statusLabel(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="影响" width="120">
          <template #default="{ row }">
            <span class="netops-device-sub">
              {{ row.impact_device_count || 0 }} 台 / {{ row.related_alert_count || row.impact_alert_count || 0 }} 告警
            </span>
          </template>
        </el-table-column>
        <el-table-column label="处理人" width="130">
          <template #default="{ row }">{{ row.assigned_to || row.acknowledged_by || '-' }}</template>
        </el-table-column>
        <el-table-column label="最后发生" width="170">
          <template #default="{ row }">{{ formatTime(row.last_seen_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openIncident(row)">详情</el-button>
            <template v-if="canManage && row.status !== 'resolved'">
              <el-button
                v-if="row.status === 'open'"
                link
                type="primary"
                size="small"
                @click.stop="runAction(row, 'acknowledge')"
              >
                确认
              </el-button>
              <el-button
                v-if="row.status === 'open' || row.status === 'acknowledged'"
                link
                type="warning"
                size="small"
                @click.stop="runAction(row, 'investigate')"
              >
                处理
              </el-button>
              <el-button link type="success" size="small" @click.stop="runAction(row, 'resolve')">
                解决
              </el-button>
            </template>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无故障事件" :image-size="80" />
        </template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="applyFilters"
        />
      </div>
    </div>

    <el-drawer v-model="detailVisible" :title="`故障事件 · ${activeIncident?.title || ''}`" size="64%">
      <div v-loading="detailLoading">
        <template v-if="activeIncident">
          <div class="netops-detail-toolbar">
            <el-tag :type="severityTagType(activeIncident.severity)">
              {{ severityLabel(activeIncident.severity) }}
            </el-tag>
            <el-tag :type="statusTagType(activeIncident.status)">
              {{ statusLabel(activeIncident.status) }}
            </el-tag>
            <span class="netops-device-sub">
              {{ activeIncident.hostname || activeIncident.primary_device_id || '-' }}
              · 最后发生 {{ formatTime(activeIncident.last_seen_at) }}
            </span>
          </div>

          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="站点">{{ activeIncident.site || '-' }}</el-descriptions-item>
            <el-descriptions-item label="首次发生">{{ formatTime(activeIncident.first_seen_at) }}</el-descriptions-item>
            <el-descriptions-item label="确认人">{{ activeIncident.acknowledged_by || '-' }}</el-descriptions-item>
            <el-descriptions-item label="确认时间">{{ formatTime(activeIncident.acknowledged_at) }}</el-descriptions-item>
            <el-descriptions-item label="处理人">{{ activeIncident.assigned_to || '-' }}</el-descriptions-item>
            <el-descriptions-item label="解决时间">{{ formatTime(activeIncident.resolved_at) }}</el-descriptions-item>
            <el-descriptions-item label="摘要" :span="2">{{ activeIncident.summary || '-' }}</el-descriptions-item>
          </el-descriptions>

          <div v-if="canManage" class="netops-drawer-actions">
            <el-input
              v-model="assignee"
              placeholder="处理人账号"
              style="width: 200px"
              :disabled="activeIncident.status === 'resolved'"
            />
            <el-button :disabled="activeIncident.status === 'resolved'" @click="assignActive">指派</el-button>
            <el-button
              v-if="activeIncident.status === 'open'"
              @click="runAction(activeIncident, 'acknowledge')"
            >
              确认
            </el-button>
            <el-button
              v-if="activeIncident.status === 'open' || activeIncident.status === 'acknowledged'"
              type="warning"
              @click="runAction(activeIncident, 'investigate')"
            >
              开始处理
            </el-button>
            <el-button
              v-if="activeIncident.status !== 'resolved'"
              type="success"
              @click="runAction(activeIncident, 'resolve')"
            >
              解决
            </el-button>
            <el-button v-if="canTicket" type="primary" @click="openTicket">转入故障工单</el-button>
          </div>

          <h4 class="netops-drawer-title">关联告警</h4>
          <el-table :data="activeIncident.alerts || []" size="small" stripe>
            <el-table-column label="级别" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="severityTagType(row.severity)">
                  {{ severityLabel(row.severity) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="title" label="告警" min-width="220" />
            <el-table-column label="设备" width="150">
              <template #default="{ row }">{{ row.hostname || row.device_id || '-' }}</template>
            </el-table-column>
            <el-table-column label="发生时间" width="170">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
          </el-table>
          <el-empty v-if="!(activeIncident.alerts || []).length" description="暂无关联告警" :image-size="70" />

          <h4 class="netops-drawer-title">影响面</h4>
          <div v-loading="impactLoading">
            <template v-if="impact">
              <div class="netops-device-sub" style="margin-bottom: 8px">
                节点 {{ (impact.nodes || []).length }} ·
                链路 {{ (impact.links || []).length }} ·
                邻居 {{ (impact.neighbors || []).length }}
              </div>
              <el-table :data="impact.nodes || []" size="small" stripe max-height="220">
                <el-table-column prop="hostname" label="节点" min-width="160" />
                <el-table-column prop="ip_address" label="地址" width="150" />
                <el-table-column prop="site" label="站点" width="140" />
                <el-table-column prop="role" label="角色" width="110" />
                <template #empty>
                  <el-empty description="暂无受影响节点" :image-size="60" />
                </template>
              </el-table>
              <el-table
                v-if="(impact.links || []).length"
                :data="impact.links || []"
                size="small"
                stripe
                max-height="200"
                style="margin-top: 8px"
              >
                <el-table-column label="链路" min-width="240">
                  <template #default="{ row }">
                    {{ row.source_hostname || row.source_device_id }} → {{ row.target_hostname || row.target_device_id }}
                  </template>
                </el-table-column>
                <el-table-column prop="status" label="状态" width="100" />
                <el-table-column label="置信度" width="100">
                  <template #default="{ row }">{{ row.confidence == null ? '-' : Number(row.confidence).toFixed(2) }}</template>
                </el-table-column>
              </el-table>
            </template>
            <el-empty v-else-if="!impactLoading" description="暂无影响面数据" :image-size="60" />
          </div>

          <h4 class="netops-drawer-title">处置建议</h4>
          <div v-loading="playbooksLoading">
            <el-alert
              v-if="playbooks"
              type="info"
              :closable="false"
              show-icon
              title="以下为只读建议，平台不会自动执行；联动执行需选择实施中的变更工单并经 MFA 校验。"
              style="margin-bottom: 10px"
            />
            <el-table :data="playbooks?.items || []" size="small" stripe max-height="240">
              <el-table-column label="场景" min-width="200">
                <template #default="{ row }">{{ row.name_zh || row.name || row.scenario_id }}</template>
              </el-table-column>
              <el-table-column label="分类" width="120">
                <template #default="{ row }">{{ row.category || '-' }}</template>
              </el-table-column>
              <el-table-column label="风险" width="90">
                <template #default="{ row }">{{ row.risk || '-' }}</template>
              </el-table-column>
              <el-table-column label="检查命令" width="100">
                <template #default="{ row }">{{ row.command_count ?? 0 }}</template>
              </el-table-column>
              <el-table-column label="只读" width="80">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.read_only ? 'success' : 'info'">{{ row.read_only ? '是' : '否' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column v-if="canExecutePlaybook" label="操作" width="90">
                <template #default="{ row }">
                  <el-button
                    v-if="row.manual_execution_allowed"
                    link
                    type="primary"
                    @click="openIncidentPlaybook(row)"
                  >
                    执行
                  </el-button>
                </template>
              </el-table-column>
              <template #empty>
                <el-empty description="暂无匹配的只读 Playbook" :image-size="60" />
              </template>
            </el-table>
          </div>

          <h4 class="netops-drawer-title">关联工单</h4>
          <el-table :data="linkedTickets" size="small" stripe>
            <el-table-column prop="ticket_number" label="工单号" width="170" />
            <el-table-column prop="title" label="标题" min-width="220" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">{{ row.status || '-' }}</template>
            </el-table-column>
            <el-table-column prop="assignee_username" label="处理人" width="130" />
            <el-table-column label="创建时间" width="170">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
          </el-table>
          <el-empty v-if="!linkedTickets.length" description="尚未创建故障工单" :image-size="70" />

          <h4 class="netops-drawer-title">处理时间线</h4>
          <el-timeline>
            <el-timeline-item
              v-for="item in activeIncident.timeline || []"
              :key="item.id"
              :timestamp="formatTime(item.created_at)"
            >
              <strong>{{ timelineLabel(item.event_type) }}</strong>
              <span v-if="item.actor" class="netops-device-sub"> · {{ item.actor }}</span>
              <div v-if="item.message" class="netops-device-sub">{{ item.message }}</div>
            </el-timeline-item>
          </el-timeline>
          <el-empty v-if="!(activeIncident.timeline || []).length" description="暂无处理记录" :image-size="70" />
        </template>
      </div>
    </el-drawer>

    <el-dialog v-model="rulesVisible" title="故障事件聚合规则" width="600px" destroy-on-close>
      <div v-loading="rulesLoading" class="incident-rules">
        <div class="incident-rules-row">
          <div>
            <div class="incident-rules-label">启用页面聚合规则</div>
            <div class="incident-rules-hint">关闭后按引擎默认规则归并：同设备可达性告警合并，其余按告警类型。</div>
          </div>
          <el-switch v-model="rules.enabled" :disabled="!canManage" />
        </div>

        <div class="incident-rules-block">
          <div class="incident-rules-label">聚合维度</div>
          <div class="incident-rules-hint">同一维度组合内的活动告警归并为一个故障事件。</div>
          <el-checkbox-group v-model="rules.group_by" :disabled="!canManage || !rules.enabled">
            <el-checkbox value="device">设备</el-checkbox>
            <el-checkbox value="site">站点</el-checkbox>
            <el-checkbox value="alert_type">告警类型</el-checkbox>
            <el-checkbox value="severity">级别</el-checkbox>
          </el-checkbox-group>
        </div>

        <div class="incident-rules-row">
          <div>
            <div class="incident-rules-label">可达性告警合并</div>
            <div class="incident-rules-hint">同一设备的 Ping / SNMP / SSH 可达性告警合并为一个事件。</div>
          </div>
          <el-switch v-model="rules.reachability_merge" :disabled="!canManage || !rules.enabled" />
        </div>

        <el-divider content-position="left">通知联动</el-divider>

        <div class="incident-rules-row">
          <div>
            <div class="incident-rules-label">新开事件通知</div>
            <div class="incident-rules-hint">同步产生新故障事件时推送全局通知渠道。</div>
          </div>
          <el-switch v-model="rules.notify_on_open" :disabled="!canManage || !rules.enabled" />
        </div>
        <div class="incident-rules-row">
          <div>
            <div class="incident-rules-label">恢复事件通知</div>
            <div class="incident-rules-hint">故障事件恢复时推送恢复通知。</div>
          </div>
          <el-switch v-model="rules.notify_on_resolve" :disabled="!canManage || !rules.enabled" />
        </div>

        <div class="incident-rules-block">
          <div class="incident-rules-label">通知渠道</div>
          <div class="incident-rules-hint">不选择表示使用全部已启用的全局通知渠道；自动通知总开关关闭时不投递。</div>
          <el-checkbox-group v-model="rules.notify_channels" :disabled="!canManage || !rules.enabled">
            <el-checkbox value="feishu">飞书</el-checkbox>
            <el-checkbox value="dingtalk">钉钉</el-checkbox>
            <el-checkbox value="wechat">企业微信</el-checkbox>
          </el-checkbox-group>
        </div>

        <div v-if="rules.updated_at" class="incident-rules-hint">
          最近更新：{{ formatTime(rules.updated_at) }}
          <template v-if="rules.updated_by"> · {{ rules.updated_by }}</template>
        </div>
      </div>
      <template #footer>
        <el-button @click="rulesVisible = false">关闭</el-button>
        <el-button v-if="canManage" type="primary" :loading="rulesSaving" @click="saveRules">保存规则</el-button>
      </template>
    </el-dialog>
    <PlaybookRunDialog
      v-model="playbookRun.visible"
      :scenario-id="playbookRun.scenarioId"
      :device-ids="playbookRun.deviceIds"
      :incident-id="String(activeIncident?.id || '')"
      require-approval
    />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Connection, RefreshRight, Setting, WarningFilled } from '@element-plus/icons-vue'
import {
  acknowledgeIncident,
  assignIncident,
  createIncidentTicket,
  getIncident,
  getIncidentAggregationRules,
  getIncidentImpact,
  getIncidentPlaybooks,
  getIncidentSummary,
  investigateIncident,
  listIncidents,
  resolveIncident,
  saveIncidentAggregationRules,
  syncIncidents,
} from '@/api/modules/netops'
import PlaybookRunDialog from '@/components/netops/PlaybookRunDialog.vue'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.incident.manage'))
const canTicket = computed(() => authStore.hasPermission('netops.ticket.manage'))
const canExecutePlaybook = computed(() => authStore.hasPermission('netops.playbook.execute'))

const loading = ref(false)
const syncing = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const filters = ref({ status: 'active', severity: '' })
const summary = ref({
  active_total: 0,
  open: 0,
  acknowledged: 0,
  investigating: 0,
  critical: 0,
  major: 0,
  warning: 0,
  info: 0,
  impact_device_count: 0,
})

const detailVisible = ref(false)
const detailLoading = ref(false)
const activeIncident = ref(null)
const linkedTickets = ref([])
const assignee = ref('')
const impact = ref(null)
const impactLoading = ref(false)
const playbooks = ref(null)
const playbooksLoading = ref(false)
const playbookRun = ref({ visible: false, scenarioId: '', deviceIds: [] })

function openIncidentPlaybook(row) {
  playbookRun.value = {
    visible: true,
    scenarioId: String(row?.scenario_id || ''),
    deviceIds: row?.device_id ? [String(row.device_id)] : [],
  }
}

const rulesVisible = ref(false)
const rulesLoading = ref(false)
const rulesSaving = ref(false)
const rules = ref(defaultRules())

function defaultRules() {
  return {
    enabled: true,
    group_by: ['alert_type'],
    reachability_merge: true,
    notify_on_open: true,
    notify_on_resolve: true,
    notify_channels: [],
    updated_by: '',
    updated_at: '',
  }
}

const ACTIONS = {
  acknowledge: { request: acknowledgeIncident, label: '确认' },
  investigate: { request: investigateIncident, label: '开始处理' },
  resolve: { request: resolveIncident, label: '解决' },
}

function severityTagType(severity) {
  return {
    critical: 'danger',
    major: 'warning',
    warning: 'primary',
    info: 'info',
  }[severity] || 'info'
}

function severityLabel(severity) {
  return {
    critical: '严重',
    major: '重要',
    warning: '警告',
    info: '提示',
  }[severity] || severity || '-'
}

function statusLabel(status) {
  return {
    open: '待处理',
    acknowledged: '已确认',
    investigating: '处理中',
    resolved: '已解决',
  }[status] || status || '-'
}

function statusTagType(status) {
  return {
    open: 'danger',
    acknowledged: 'warning',
    investigating: 'primary',
    resolved: 'success',
  }[status] || 'info'
}

function timelineLabel(eventType) {
  if (!eventType || eventType === 'alert') return '关联告警'
  return {
    incident_opened: '事件创建',
    incident_acknowledged: '确认事件',
    incident_investigating: '开始处理',
    incident_resolved: '解决事件',
    incident_assigned: '指派处理人',
  }[eventType] || eventType
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function loadSummary() {
  try {
    const data = await getIncidentSummary()
    summary.value = { ...summary.value, ...(data || {}) }
  } catch {
    // 汇总失败不影响列表展示。
  }
}

async function load() {
  loading.value = true
  try {
    const params = { status: filters.value.status || 'active', page: page.value, page_size: pageSize.value }
    if (filters.value.severity) params.severity = filters.value.severity
    const data = await listIncidents(params)
    items.value = data?.items || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}

function applyFilters() {
  page.value = 1
  load()
}

async function syncProjection() {
  syncing.value = true
  try {
    const data = await syncIncidents()
    const opened = data?.opened ?? 0
    const resolved = data?.resolved ?? 0
    const parts = [`活动事件 ${data?.active_total ?? 0} 个`]
    if (opened) parts.push(`新开 ${opened} 个`)
    if (resolved) parts.push(`恢复 ${resolved} 个`)
    ElMessage.success(`事件已同步：${parts.join('，')}`)
    await Promise.all([load(), loadSummary()])
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '同步故障事件失败')
  } finally {
    syncing.value = false
  }
}

async function openRules() {
  rulesVisible.value = true
  rulesLoading.value = true
  try {
    const data = await getIncidentAggregationRules()
    rules.value = { ...defaultRules(), ...(data || {}) }
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载聚合规则失败')
  } finally {
    rulesLoading.value = false
  }
}

async function saveRules() {
  if (!rules.value.group_by.length) {
    ElMessage.warning('至少选择一个聚合维度')
    return
  }
  rulesSaving.value = true
  try {
    const payload = {
      enabled: rules.value.enabled,
      group_by: rules.value.group_by,
      reachability_merge: rules.value.reachability_merge,
      notify_on_open: rules.value.notify_on_open,
      notify_on_resolve: rules.value.notify_on_resolve,
      notify_channels: rules.value.notify_channels,
    }
    const data = await saveIncidentAggregationRules(payload)
    rules.value = { ...defaultRules(), ...(data || {}) }
    ElMessage.success('聚合规则已保存')
    rulesVisible.value = false
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '保存聚合规则失败')
  } finally {
    rulesSaving.value = false
  }
}

async function openIncident(row) {
  detailVisible.value = true
  detailLoading.value = true
  assignee.value = row.assigned_to || ''
  try {
    const data = await getIncident(row.id)
    activeIncident.value = data?.incident || row
    linkedTickets.value = data?.tickets || []
    assignee.value = activeIncident.value?.assigned_to || ''
    await Promise.all([loadImpact(row.id), loadPlaybooks(row.id)])
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载事件详情失败')
  } finally {
    detailLoading.value = false
  }
}

async function loadImpact(incidentId) {
  impactLoading.value = true
  impact.value = null
  try {
    impact.value = (await getIncidentImpact(incidentId)) || null
  } catch {
    impact.value = null
  } finally {
    impactLoading.value = false
  }
}

async function loadPlaybooks(incidentId) {
  playbooksLoading.value = true
  playbooks.value = null
  try {
    playbooks.value = (await getIncidentPlaybooks(incidentId)) || null
  } catch {
    playbooks.value = null
  } finally {
    playbooksLoading.value = false
  }
}

async function runAction(row, action) {
  const config = ACTIONS[action]
  if (!config) return
  if (action === 'resolve') {
    try {
      await ElMessageBox.confirm('确认将该故障事件标记为已解决？关联告警会被同步解决。', '解决事件', {
        type: 'warning',
      })
    } catch {
      return
    }
  }
  try {
    await config.request(row.id)
    ElMessage.success(`事件已${config.label}`)
    const openDetail = detailVisible.value
    await Promise.all([load(), loadSummary()])
    if (openDetail) {
      await openIncident({ id: row.id })
    }
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || `${config.label}事件失败`)
  }
}

async function assignActive() {
  if (!activeIncident.value) return
  try {
    await assignIncident(activeIncident.value.id, { assignee: assignee.value.trim() })
    ElMessage.success('处理人已更新')
    await load()
    await openIncident({ id: activeIncident.value.id })
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '指派失败')
  }
}

async function openTicket() {
  if (!activeIncident.value) return
  try {
    const payload = await createIncidentTicket(activeIncident.value.id)
    const ticket = payload?.ticket || {}
    ElMessage.success(payload?.created ? `已创建工单 ${ticket.ticket_number || ''}` : `工单 ${ticket.ticket_number || ''} 已存在`)
    await openIncident({ id: activeIncident.value.id })
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '创建故障工单失败')
  }
}

onMounted(async () => {
  await Promise.all([load(), loadSummary()])
})
</script>

<style scoped>
.netops-device-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.netops-device-name {
  font-weight: 600;
}

.netops-device-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-detail-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.netops-drawer-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 16px;
}

.netops-drawer-title {
  margin: 20px 0 12px;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.incident-rules {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.incident-rules-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.incident-rules-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.incident-rules-label {
  font-weight: 600;
}

.incident-rules-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
}
</style>
