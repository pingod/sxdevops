<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Promotion /></el-icon></span>
          <h2>出向探测</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ currentStatusLabel }}</div>
        <div class="stat-label">出口连通性</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ availabilityText }}</div>
        <div class="stat-label">可用率</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ latencyText }}</div>
        <div class="stat-label">平均时延</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ targets.length }}</div>
        <div class="stat-label">探测目标</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ publicIpText }}</div>
        <div class="stat-label">出口 IP</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">出向探测</span>
          <span class="toolbar-desc">按目标分组展示 ICMP、TCP、DNS 与 HTTP 探测结果，用于判断公网出口质量。</span>
        </div>
        <div class="workbench-card-actions">
          <el-select v-model="historyHours" style="width: 130px" @change="load">
            <el-option label="最近 6 小时" :value="6" />
            <el-option label="最近 24 小时" :value="24" />
            <el-option label="最近 7 天" :value="168" />
          </el-select>
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" :loading="running" @click="runProbe">立即探测</el-button>
        </div>
      </div>

      <el-alert
        v-if="unavailableMessage"
        type="warning"
        :closable="false"
        show-icon
        :title="unavailableMessage"
        style="margin-bottom: 12px"
      />
      <el-alert
        v-else-if="schedulerHint"
        type="info"
        :closable="false"
        show-icon
        :title="schedulerHint"
        style="margin-bottom: 12px"
      />

      <el-tabs v-model="activeTab">
        <el-tab-pane label="探测目标" name="targets">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="targetGroupFilter" clearable placeholder="分组" style="width: 130px">
                <el-option v-for="group in groupOptions" :key="group" :label="groupLabel(group)" :value="group" />
              </el-select>
              <el-input v-model="targetKeyword" clearable placeholder="搜索目标 / 地址" style="width: 200px" />
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" type="primary" @click="openTargetDialog()">
                <el-icon><Plus /></el-icon>
                新建目标
              </el-button>
            </div>
          </div>

          <el-table v-loading="loading" :data="filteredTargets" stripe @row-click="openHistory">
            <el-table-column label="目标" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.target_name }}</span>
                  <span class="netops-device-sub">{{ row.host }}:{{ row.port }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="分组" width="110">
              <template #default="{ row }">{{ groupLabel(row.group_name) }}</template>
            </el-table-column>
            <el-table-column label="类型" width="130">
              <template #default="{ row }">{{ probeTypeLabel(row.probe_type) }}</template>
            </el-table-column>
            <el-table-column label="最近状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="targetStatusTag(row)">{{ targetStatusLabel(row) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="时延" width="110">
              <template #default="{ row }">{{ latencyOf(row) }}</template>
            </el-table-column>
            <el-table-column label="启用" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled || row.is_active ? 'success' : 'info'">
                  {{ row.enabled || row.is_active ? '启用' : '停用' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click.stop="openTargetDialog(row)">编辑</el-button>
                <el-button link type="danger" @click.stop="removeTarget(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无出向探测目标" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="探测历史" name="history">
          <div class="netops-trend-canvas" ref="historyChartRef" />
          <el-table :data="historyRows" size="small" stripe max-height="320">
            <el-table-column label="时间" width="180">
              <template #default="{ row }">{{ formatTime(row.checked_at || row.finished_at) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="可用率" width="100">
              <template #default="{ row }">{{ row.availability_percent == null ? '-' : Number(row.availability_percent).toFixed(2) + '%' }}</template>
            </el-table-column>
            <el-table-column label="成功 / 总数" width="120">
              <template #default="{ row }">{{ row.success_count ?? '-' }} / {{ row.total_count ?? row.total_targets ?? '-' }}</template>
            </el-table-column>
            <el-table-column label="平均时延" width="110">
              <template #default="{ row }">{{ row.average_latency_ms == null ? '-' : Number(row.average_latency_ms).toFixed(1) + ' ms' }}</template>
            </el-table-column>
            <el-table-column label="出口 IP" min-width="140">
              <template #default="{ row }">{{ row.public_ip || '-' }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无探测历史" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="出口 IP 历史" name="egress">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="egressLimit" style="width: 130px" @change="loadEgressEvents">
                <el-option label="最近 20 条" :value="20" />
                <el-option label="最近 50 条" :value="50" />
                <el-option label="最近 100 条" :value="100" />
                <el-option label="最近 200 条" :value="200" />
              </el-select>
              <span class="netops-device-sub">共 {{ egressTotal }} 条出口 IP 观测记录</span>
            </div>
            <div class="workbench-card-actions">
              <el-button :loading="egressLoading" @click="loadEgressEvents">
                <el-icon><RefreshRight /></el-icon>
                刷新
              </el-button>
            </div>
          </div>
          <el-table v-loading="egressLoading" :data="egressEvents" size="small" stripe max-height="420">
            <el-table-column label="观测时间" width="180">
              <template #default="{ row }">{{ formatTime(row.observed_at) }}</template>
            </el-table-column>
            <el-table-column label="节点" min-width="140">
              <template #default="{ row }">{{ row.node_name || row.node_id || '-' }}</template>
            </el-table-column>
            <el-table-column label="确认出口 IP" min-width="140">
              <template #default="{ row }">{{ row.confirmed_ip || '-' }}</template>
            </el-table-column>
            <el-table-column label="上一出口 IP" min-width="140">
              <template #default="{ row }">{{ row.previous_ip || '-' }}</template>
            </el-table-column>
            <el-table-column label="变更" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.changed ? 'warning' : 'info'">{{ row.changed ? '已变更' : '未变更' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="来源 A / B" min-width="200">
              <template #default="{ row }">{{ row.source_a_ip || '-' }} / {{ row.source_b_ip || '-' }}</template>
            </el-table-column>
            <el-table-column label="一致性" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.consistent ? 'success' : 'danger'">{{ row.consistent ? '一致' : '不一致' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="公网来源" width="110">
              <template #default="{ row }">{{ egressSourceLabel(row.public_ip_source) }}</template>
            </el-table-column>
            <el-table-column label="错误" min-width="160">
              <template #default="{ row }">{{ row.error_message || '-' }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无出口 IP 观测记录" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="historyVisible" :title="`目标历史 · ${activeTarget?.target_name || ''}`" size="58%">
      <div v-loading="historyLoading">
        <template v-if="activeTarget">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="地址">{{ activeTarget.host }}:{{ activeTarget.port }}</el-descriptions-item>
            <el-descriptions-item label="类型">{{ probeTypeLabel(activeTarget.probe_type) }}</el-descriptions-item>
            <el-descriptions-item label="分组">{{ groupLabel(activeTarget.group_name) }}</el-descriptions-item>
          </el-descriptions>
          <div class="netops-detail-toolbar" style="margin-top: 16px">
            <el-select v-model="targetHistoryHours" style="width: 140px" @change="loadTargetHistory">
              <el-option label="最近 6 小时" :value="6" />
              <el-option label="最近 24 小时" :value="24" />
              <el-option label="最近 7 天" :value="168" />
            </el-select>
            <span class="netops-device-sub">
              采样点 {{ (targetHistory.samples || []).length }} · 可用率 {{ targetAvailabilityText }}
            </span>
          </div>
          <div ref="targetChartRef" class="netops-trend-canvas" />
        </template>
      </div>
    </el-drawer>

    <el-dialog
      v-model="targetDialogVisible"
      :title="targetForm.id ? '编辑出向探测目标' : '新建出向探测目标'"
      width="560px"
    >
      <el-form label-width="110px">
        <el-form-item label="目标名称" required>
          <el-input v-model="targetForm.target_name" maxlength="100" />
        </el-form-item>
        <el-form-item label="主机" required>
          <el-input v-model="targetForm.host" placeholder="域名或 IP" />
        </el-form-item>
        <el-form-item label="探测类型">
          <el-select v-model="targetForm.probe_type" style="width: 100%">
            <el-option label="TCP 连接" value="TCP_CONNECT" />
            <el-option label="HTTP GET" value="HTTP_GET" />
            <el-option label="HTTPS GET" value="HTTPS_GET" />
            <el-option label="DNS 解析" value="DNS_RESOLVE" />
            <el-option label="ICMP Ping" value="ICMP_PING" />
          </el-select>
        </el-form-item>
        <el-form-item label="端口">
          <el-input-number v-model="targetForm.port" :min="0" :max="65535" />
        </el-form-item>
        <el-form-item label="分组">
          <el-select v-model="targetForm.group_name" style="width: 100%">
            <el-option label="国内" value="domestic" />
            <el-option label="国际" value="international" />
            <el-option label="DNS" value="dns" />
            <el-option label="Web" value="web" />
            <el-option label="业务" value="business" />
          </el-select>
        </el-form-item>
        <el-form-item label="URL">
          <el-input v-model="targetForm.url" placeholder="HTTP 探测可留空，自动按主机拼接" />
        </el-form-item>
        <el-form-item label="超时">
          <el-input-number v-model="targetForm.timeout_ms" :min="100" :max="10000" :step="100" />
          <span class="netops-device-sub" style="margin-left: 8px">ms</span>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="targetForm.enabled" />
        </el-form-item>
        <div class="netops-form-hint">
          探测只从平台侧主动发起，目标地址需符合出口安全策略；HTTP 探测可配置期望状态码与关键字。
        </div>
      </el-form>
      <template #footer>
        <el-button @click="targetDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="targetSaving" @click="saveTarget">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Promotion, RefreshRight } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import {
  createOutboundTarget,
  deleteOutboundTarget,
  getOutboundEgressEvents,
  getOutboundStatus,
  getOutboundTargetHistory,
  runOutboundProbe,
  updateOutboundTarget,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.monitoring.manage'))

const activeTab = ref('targets')
const loading = ref(false)
const running = ref(false)
const historyHours = ref(24)
const status = ref({})
const targets = ref([])
const unavailableMessage = ref('')
const schedulerHint = ref('')
const egressEvents = ref([])
const egressLoading = ref(false)
const egressLimit = ref(50)
const egressTotal = ref(0)

const targetGroupFilter = ref('')
const targetKeyword = ref('')

const targetDialogVisible = ref(false)
const targetSaving = ref(false)
const targetForm = reactive({
  id: '',
  target_name: '',
  host: '',
  port: 443,
  probe_type: 'TCP_CONNECT',
  group_name: 'business',
  url: '',
  expected_status_code: 200,
  expected_keyword: '',
  timeout_ms: 2000,
  enabled: true,
})

const historyVisible = ref(false)
const historyLoading = ref(false)
const activeTarget = ref(null)
const targetHistory = ref({ samples: [] })
const targetHistoryHours = ref(24)
const targetChartRef = ref(null)
let targetChart = null
const historyChartRef = ref(null)
let historyChart = null

const current = computed(() => status.value?.current || null)
const historyRows = computed(() => (status.value?.history || []).slice().reverse())
const groupOptions = ['domestic', 'international', 'dns', 'web', 'business']

const currentStatusLabel = computed(() => statusLabel(current.value?.status))
const availabilityText = computed(() => {
  const value = current.value?.availability_percent
  return value == null ? '-' : `${Number(value).toFixed(2)}%`
})
const latencyText = computed(() => {
  const value = current.value?.average_latency_ms
  return value == null ? '-' : `${Number(value).toFixed(1)} ms`
})
const publicIpText = computed(() => current.value?.public_ip || '-')
const targetAvailabilityText = computed(() => {
  const value = targetHistory.value?.summary?.availability_percent
  return value == null ? '-' : `${Number(value).toFixed(2)}%`
})

const filteredTargets = computed(() => {
  const keyword = targetKeyword.value.trim().toLowerCase()
  return targets.value.filter((row) => {
    if (targetGroupFilter.value && row.group_name !== targetGroupFilter.value) return false
    if (!keyword) return true
    return `${row.target_name || ''} ${row.host || ''}`.toLowerCase().includes(keyword)
  })
})

function statusLabel(value) {
  return {
    healthy: '正常',
    degraded: '降级',
    critical: '中断',
    unknown: '未知',
  }[value] || value || '未知'
}

function statusTagType(value) {
  return { healthy: 'success', degraded: 'warning', critical: 'danger' }[value] || 'info'
}

function groupLabel(value) {
  return {
    domestic: '国内',
    international: '国际',
    dns: 'DNS',
    web: 'Web',
    business: '业务',
  }[value] || value || '-'
}

function probeTypeLabel(value) {
  return {
    TCP_CONNECT: 'TCP 连接',
    HTTP_GET: 'HTTP GET',
    HTTPS_GET: 'HTTPS GET',
    DNS_RESOLVE: 'DNS 解析',
    ICMP_PING: 'ICMP Ping',
  }[value] || value || '-'
}

function egressSourceLabel(value) {
  return {
    detected: '自动检测',
    static_override: '静态配置',
    cached: '缓存',
    unknown: '未知',
  }[value] || value || '未知'
}

function targetResult(row) {
  const list = current.value?.targets || []
  return list.find(item => item.target_id === row.id || item.id === row.id) || null
}

function targetStatusLabel(row) {
  const result = targetResult(row)
  if (!result) return '未探测'
  return result.success ? '成功' : '失败'
}

function targetStatusTag(row) {
  const result = targetResult(row)
  if (!result) return 'info'
  return result.success ? 'success' : 'danger'
}

function latencyOf(row) {
  const result = targetResult(row)
  if (!result || result.latency_ms == null) return '-'
  return `${Number(result.latency_ms).toFixed(1)} ms`
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function errorText(error, fallback) {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  return error?.message || fallback
}

async function load() {
  loading.value = true
  unavailableMessage.value = ''
  try {
    const data = await getOutboundStatus({ history_hours: historyHours.value })
    status.value = data || {}
    targets.value = data?.targets || []
    const currentNode = data?.current
    if (currentNode && currentNode.scheduler_is_running === false) {
      schedulerHint.value = `调度已中断约 ${currentNode.scheduler_interrupted_minutes || 0} 分钟，最近一次探测时间 ${formatTime(currentNode.checked_at)}。`
    } else {
      schedulerHint.value = ''
    }
    await nextTick()
    renderHistory()
  } catch (error) {
    status.value = {}
    targets.value = []
    if (error?.response?.status === 503) {
      unavailableMessage.value = errorText(error, '出向探测节点未启用，暂无可展示的探测结果。')
    } else {
      ElMessage.error(errorText(error, '加载出向探测状态失败'))
    }
  } finally {
    loading.value = false
  }
}

function renderHistory() {
  if (!historyChartRef.value) return
  if (!historyChart) historyChart = echarts.init(historyChartRef.value)
  const rows = historyRows.value.slice().reverse()
  historyChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['可用率', '平均时延'], bottom: 0 },
    grid: { left: 52, right: 56, top: 24, bottom: 48 },
    xAxis: {
      type: 'category',
      data: rows.map(item => formatTime(item.checked_at || item.finished_at)),
      boundaryGap: false,
    },
    yAxis: [
      { type: 'value', name: '%', max: 100 },
      { type: 'value', name: 'ms' },
    ],
    series: [
      {
        name: '可用率',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: rows.map(item => item.availability_percent == null ? null : Number(item.availability_percent)),
      },
      {
        name: '平均时延',
        type: 'line',
        smooth: true,
        showSymbol: false,
        yAxisIndex: 1,
        data: rows.map(item => item.average_latency_ms == null ? null : Number(item.average_latency_ms)),
      },
    ],
  }, true)
}

async function openHistory(row) {
  historyVisible.value = true
  activeTarget.value = row
  targetHistoryHours.value = 24
  await loadTargetHistory()
}

async function loadTargetHistory() {
  if (!activeTarget.value) return
  historyLoading.value = true
  try {
    const data = await getOutboundTargetHistory(activeTarget.value.id, {
      history_hours: targetHistoryHours.value,
    })
    targetHistory.value = data || { samples: [] }
    await nextTick()
    renderTargetHistory()
  } catch (error) {
    ElMessage.error(errorText(error, '加载目标历史失败'))
  } finally {
    historyLoading.value = false
  }
}

function renderTargetHistory() {
  if (!targetChartRef.value) return
  if (!targetChart) targetChart = echarts.init(targetChartRef.value)
  const samples = (targetHistory.value?.samples || []).slice()
  targetChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['时延', '丢包率'], bottom: 0 },
    grid: { left: 52, right: 56, top: 24, bottom: 48 },
    xAxis: {
      type: 'category',
      data: samples.map(item => formatTime(item.sampled_at)),
      boundaryGap: false,
    },
    yAxis: [
      { type: 'value', name: 'ms' },
      { type: 'value', name: '%', max: 100 },
    ],
    series: [
      {
        name: '时延',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: samples.map(item => item.latency_ms == null ? null : Number(item.latency_ms)),
      },
      {
        name: '丢包率',
        type: 'line',
        smooth: true,
        showSymbol: false,
        yAxisIndex: 1,
        data: samples.map(item => item.packet_loss_percent == null ? null : Number(item.packet_loss_percent)),
      },
    ],
  }, true)
}

function openTargetDialog(row = null) {
  targetForm.id = row?.id || ''
  targetForm.target_name = row?.target_name || ''
  targetForm.host = row?.host || ''
  targetForm.port = Number(row?.port ?? 443)
  targetForm.probe_type = row?.probe_type || 'TCP_CONNECT'
  targetForm.group_name = row?.group_name || 'business'
  targetForm.url = row?.url || ''
  targetForm.expected_status_code = Number(row?.expected_status_code ?? 200)
  targetForm.expected_keyword = row?.expected_keyword || ''
  targetForm.timeout_ms = Number(row?.timeout_ms ?? 2000)
  targetForm.enabled = row ? Boolean(row.enabled || row.is_active) : true
  targetDialogVisible.value = true
}

async function saveTarget() {
  if (!targetForm.target_name.trim() || !targetForm.host.trim()) {
    ElMessage.warning('请填写目标名称与主机')
    return
  }
  targetSaving.value = true
  try {
    const payload = {
      target_name: targetForm.target_name.trim(),
      host: targetForm.host.trim(),
      port: targetForm.port,
      probe_type: targetForm.probe_type,
      group_name: targetForm.group_name,
      url: targetForm.url,
      expected_status_code: targetForm.expected_status_code,
      expected_keyword: targetForm.expected_keyword,
      timeout_ms: targetForm.timeout_ms,
      enabled: targetForm.enabled,
    }
    if (targetForm.id) await updateOutboundTarget(targetForm.id, payload)
    else await createOutboundTarget(payload)
    ElMessage.success('探测目标已保存')
    targetDialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '保存探测目标失败'))
  } finally {
    targetSaving.value = false
  }
}

async function removeTarget(row) {
  try {
    await ElMessageBox.confirm(`确认删除探测目标「${row.target_name}」？`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteOutboundTarget(row.id)
    ElMessage.success('探测目标已删除')
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '删除探测目标失败'))
  }
}

async function runProbe() {
  running.value = true
  try {
    const result = await runOutboundProbe({ include_egress_ip: true })
    ElMessage.success(`探测完成：${statusLabel(result?.status)}，成功 ${result?.success_count ?? 0}/${result?.total_count ?? 0}`)
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '手动探测失败'))
  } finally {
    running.value = false
  }
}

async function loadEgressEvents() {
  egressLoading.value = true
  try {
    const data = await getOutboundEgressEvents({ limit: egressLimit.value })
    egressEvents.value = data?.items || []
    egressTotal.value = data?.total ?? egressEvents.value.length
  } catch (error) {
    egressEvents.value = []
    egressTotal.value = 0
    ElMessage.error(errorText(error, '加载出口 IP 历史失败'))
  } finally {
    egressLoading.value = false
  }
}

watch(activeTab, async (tab) => {
  if (tab === 'history') {
    await nextTick()
    renderHistory()
  } else if (tab === 'egress') {
    await loadEgressEvents()
  }
})

function handleResize() {
  historyChart?.resize()
  targetChart?.resize()
}

onMounted(() => {
  load()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  historyChart?.dispose()
  historyChart = null
  targetChart?.dispose()
  targetChart = null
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

.netops-trend-canvas {
  width: 100%;
  height: 320px;
}

.netops-form-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
  margin-left: 110px;
}
</style>
