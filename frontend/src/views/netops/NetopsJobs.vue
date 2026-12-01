<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><SetUp /></el-icon></span>
          <h2>自动化作业</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ total }}</div>
        <div class="stat-label">作业总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ pageRunning }}</div>
        <div class="stat-label">执行中</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ pageSucceeded }}</div>
        <div class="stat-label">成功</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ pageFailed }}</div>
        <div class="stat-label">失败</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">作业队列</span>
          <span class="toolbar-desc">作业由网络运维 worker 领取执行；设备发现与接口采集按目标设备并发执行。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openCreateDialog">新建作业</el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.q" clearable placeholder="搜索作业名称 / ID" style="width: 240px" @keyup.enter="applyFilters" />
          <el-select v-model="filters.status" clearable placeholder="状态" style="width: 140px">
            <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-select v-model="filters.job_type" clearable placeholder="类型" style="width: 150px">
            <el-option v-for="item in typeOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-button type="primary" @click="applyFilters">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="jobs" stripe @row-click="openDetail">
        <el-table-column label="作业" min-width="240">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.task_name || '-' }}</span>
              <span class="netops-device-sub">{{ row.id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="120">
          <template #default="{ row }">{{ typeLabel(row.job_type) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="进度" min-width="170">
          <template #default="{ row }">
            <el-progress :percentage="Math.min(100, Number(row.progress || 0))" :stroke-width="8" />
            <span class="netops-device-sub">{{ row.success_count || 0 }} 成功 / {{ row.failed_count || 0 }} 失败 / {{ row.total_targets || 0 }} 目标</span>
          </template>
        </el-table-column>
        <el-table-column label="创建" min-width="170">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span>{{ row.created_by || '-' }}</span>
              <span class="netops-device-sub">{{ formatTime(row.created_at) }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openDetail(row)">详情</el-button>
            <el-button v-if="canManage && ['queued', 'running'].includes(row.status)" link type="warning" size="small" @click.stop="cancelJob(row)">取消</el-button>
            <el-button v-if="canManage && ['failed', 'partially_failed', 'timeout'].includes(row.status)" link type="primary" size="small" @click.stop="retryJob(row)">重试</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无自动化作业" :image-size="80" /></template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination v-model:current-page="filters.page" v-model:page-size="filters.page_size" :total="total" :page-sizes="[10, 20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="load" @size-change="applyFilters" />
      </div>
    </div>

    <el-drawer v-model="detail.visible" :title="`作业详情 · ${detail.job?.task_name || ''}`" size="75%" @closed="closeLive">
      <div v-loading="detail.loading">
        <el-descriptions v-if="detail.job" :column="3" border size="small">
          <el-descriptions-item label="作业 ID">{{ detail.job.id }}</el-descriptions-item>
          <el-descriptions-item label="类型">{{ typeLabel(detail.job.job_type) }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag size="small" :type="statusTagType(detail.job.status)">{{ statusLabel(detail.job.status) }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="创建人">{{ detail.job.created_by || '-' }}</el-descriptions-item>
          <el-descriptions-item label="并发 / 重试">{{ detail.job.concurrency_limit || '-' }} / {{ detail.job.retry_limit || 0 }}</el-descriptions-item>
          <el-descriptions-item label="开始时间">{{ formatTime(detail.job.started_at) }}</el-descriptions-item>
          <el-descriptions-item label="结束时间">{{ formatTime(detail.job.finished_at) }}</el-descriptions-item>
          <el-descriptions-item label="成功 / 失败">{{ detail.job.success_count || 0 }} / {{ detail.job.failed_count || 0 }}</el-descriptions-item>
          <el-descriptions-item label="范围">{{ scopeLabel(detail.job.scope_json) }}</el-descriptions-item>
          <el-descriptions-item v-if="detail.job.script_id" label="绑定脚本">{{ detail.job.script_name || detail.job.script_id }}</el-descriptions-item>
        </el-descriptions>

        <div class="netops-drawer-section-title">
          并发队列
          <el-tag v-if="live.queue" size="small" effect="plain">{{ queueStatusLabel }}</el-tag>
        </div>
        <div v-if="live.queue" class="job-queue-panel">
          <div class="job-queue-stats">
            <div class="job-queue-stat">
              <span>运行中</span>
              <b>{{ live.queue.slots.running }}</b>
              <em>/ {{ live.queue.slots.job }}</em>
            </div>
            <div class="job-queue-stat">
              <span>可用槽位</span>
              <b>{{ live.queue.slots.available }}</b>
            </div>
            <div class="job-queue-stat">
              <span>排队</span>
              <b>{{ live.queue.queued.total }}</b>
            </div>
            <div class="job-queue-stat job-queue-stat--success">
              <span>可调度</span>
              <b>{{ live.queue.queued.dispatchable }}</b>
            </div>
            <div class="job-queue-stat job-queue-stat--warning">
              <span>设备占用</span>
              <b>{{ live.queue.queued.blocked_device }}</b>
            </div>
            <div class="job-queue-stat job-queue-stat--warning">
              <span>站点受限</span>
              <b>{{ live.queue.queued.blocked_site }}</b>
            </div>
            <div class="job-queue-stat job-queue-stat--warning">
              <span>厂商受限</span>
              <b>{{ live.queue.queued.blocked_vendor }}</b>
            </div>
          </div>
          <div v-if="queueRows.length" class="job-queue-lanes">
            <div v-for="lane in queueRows" :key="lane.key" class="job-queue-lane">
              <div class="job-queue-lane-head">
                <span>{{ lane.label }}</span>
                <span class="netops-device-sub">{{ lane.queued }} 排队 · 运行 {{ lane.global_running }} / {{ lane.limit }}</span>
              </div>
              <el-progress :percentage="lane.percent" :stroke-width="6" :status="lane.blocked ? 'exception' : undefined" />
            </div>
          </div>
          <div v-if="live.queue.running.length" class="job-queue-running">
            <span v-for="item in live.queue.running" :key="item.target_row_id" class="job-queue-chip">
              {{ item.target_hostname || item.target_id }}
              <em>{{ elapsedText(item.started_at) }}</em>
            </span>
          </div>
        </div>
        <el-empty v-else description="暂无队列数据" :image-size="70" />

        <div class="netops-drawer-section-title job-log-title">
          实时日志
          <span class="job-log-status" :class="`is-${live.status}`">{{ liveStatusLabel }}</span>
          <div class="job-log-actions">
            <el-select v-model="live.targetFilter" clearable size="small" placeholder="全部目标" style="width: 200px">
              <el-option v-for="item in targetOptions" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
            <el-switch v-model="live.autoScroll" size="small" active-text="自动滚动" />
            <el-button v-if="live.status === 'closed'" size="small" @click="connectLive(detail.job?.id)">重新连接</el-button>
          </div>
        </div>
        <div ref="logBox" class="job-log-stream">
          <div v-for="line in filteredLogs" :key="line.seq" class="job-log-line" :class="`is-${line.level}`">
            <span class="job-log-time">{{ formatClock(line.created_at) }}</span>
            <span class="job-log-target">{{ targetName(line.target_id) }}</span>
            <span class="job-log-message">{{ line.message }}</span>
          </div>
          <div v-if="!filteredLogs.length" class="job-log-empty">
            暂无日志。目标开始执行后，worker 会在此逐条写入开始、完成与失败记录。
          </div>
        </div>

        <div class="netops-drawer-section-title">目标设备</div>
        <el-table :data="detail.job?.targets || []" size="small" stripe>
          <el-table-column label="设备" min-width="200">
            <template #default="{ row }">
              <div class="netops-device-cell">
                <span>{{ row.target_hostname || row.target_id }}</span>
                <span class="netops-device-sub">{{ row.target_ip || row.target_id }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="attempt_count" label="尝试" width="80" />
          <el-table-column label="耗时" min-width="150">
            <template #default="{ row }">{{ formatTime(row.started_at) }} → {{ formatTime(row.finished_at) }}</template>
          </el-table-column>
          <el-table-column prop="error_message" label="错误" min-width="220" show-overflow-tooltip />
          <template #empty><el-empty description="暂无目标" :image-size="70" /></template>
        </el-table>

        <div class="netops-drawer-section-title">事件流水</div>
        <el-timeline v-if="detail.job?.events?.length">
          <el-timeline-item v-for="event in detail.job.events" :key="event.id" :timestamp="formatTime(event.created_at)" :type="event.severity === 'error' ? 'danger' : event.severity === 'warning' ? 'warning' : 'primary'">
            {{ event.message }}
          </el-timeline-item>
        </el-timeline>
        <el-empty v-else description="暂无事件" :image-size="70" />
      </div>
    </el-drawer>

    <el-dialog v-model="createDialog.visible" title="新建自动化作业" width="640px">
      <el-form label-width="110px">
        <el-form-item label="作业名称">
          <el-input v-model="createDialog.form.task_name" placeholder="如 核心交换机接口采集" />
        </el-form-item>
        <el-form-item label="作业类型">
          <el-select v-model="createDialog.form.job_type" style="width: 100%" @change="onJobTypeChange">
            <el-option label="设备发现" value="discovery" />
            <el-option label="接口采集" value="interface_collection" />
            <el-option label="脚本执行" value="script_run" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="createDialog.form.job_type === 'script_run'" label="已发布脚本">
          <el-select v-model="createDialog.form.script_id" filterable remote reserve-keyword :remote-method="searchScripts" :loading="scriptLoading" style="width: 100%" placeholder="搜索并选择已发布脚本">
            <el-option v-for="item in scripts" :key="item.id" :label="`${item.name} · ${item.platform || '通用'} · ${item.script_type_label || item.script_type}`" :value="item.id">
              <div class="netops-device-cell">
                <span>{{ item.name }}</span>
                <span class="netops-device-sub">{{ item.id }} · {{ item.platform || '通用' }} · {{ item.script_type_label || item.script_type }}</span>
              </div>
            </el-option>
          </el-select>
          <div v-if="selectedScript" class="script-binding-hint">
            风险 {{ riskLabel(selectedScript.risk_level) }} · {{ selectedScript.description || '已发布脚本' }}
          </div>
        </el-form-item>
        <el-form-item v-if="createDialog.form.job_type === 'script_run' && selectedScript?.script_type === 'cli'" label="配置变更">
          <el-switch v-model="createDialog.form.is_config" />
          <span class="netops-form-hint">以配置模式下发 CLI 命令（仅网络设备）</span>
        </el-form-item>
        <el-form-item label="目标设备">
          <el-select v-model="createDialog.form.targets" multiple filterable remote reserve-keyword :remote-method="searchDevices" :loading="deviceLoading" collapse-tags style="width: 100%" placeholder="搜索并选择设备">
            <el-option v-for="item in devices" :key="item.id" :label="`${item.hostname || item.ip_address}${item.ip_address ? ' · ' + item.ip_address : ''}`" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="createDialog.form.job_type === 'interface_collection'" label="采集方式">
          <el-switch v-model="createDialog.form.cmdb_cli_only" />
          <span class="netops-form-hint">仅使用 CLI 采集接口状态，不依赖 SNMP</span>
        </el-form-item>
        <el-form-item label="并发 / 重试">
          <el-input-number v-model="createDialog.form.concurrency_limit" :min="1" :max="50" />
          <span class="netops-form-gap" />
          <el-input-number v-model="createDialog.form.retry_limit" :min="0" :max="10" />
        </el-form-item>
        <el-form-item label="站点 / 厂商并发">
          <el-input-number v-model="createDialog.form.site_concurrency" :min="1" :max="50" />
          <span class="netops-form-gap" />
          <el-input-number v-model="createDialog.form.vendor_concurrency" :min="1" :max="50" />
        </el-form-item>
        <el-form-item label="单目标超时">
          <el-input-number v-model="createDialog.form.timeout_seconds" :min="10" :max="86400" />
          <span class="netops-form-hint">秒</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="createDialog.saving" @click="submitCreate">创建并执行</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { RefreshRight, SetUp } from '@element-plus/icons-vue'
import {
  cancelAutomationJob,
  createAutomationJob,
  getAutomationJob,
  getAutomationJobQueue,
  getAutomationScript,
  listAutomationJobLogs,
  listAutomationJobs,
  listAutomationScripts,
  listDevices,
  retryAutomationJob,
} from '@/api/modules/netops'
import { fetchWebSocketTicket } from '@/api/modules/rbac'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.job.manage'))

const statusOptions = [
  { value: 'queued', label: '排队中' },
  { value: 'running', label: '执行中' },
  { value: 'succeeded', label: '成功' },
  { value: 'partially_failed', label: '部分失败' },
  { value: 'failed', label: '失败' },
  { value: 'cancelled', label: '已取消' },
  { value: 'timeout', label: '超时' },
]
const typeOptions = [
  { value: 'discovery', label: '设备发现' },
  { value: 'interface_collection', label: '接口采集' },
  { value: 'script_run', label: '脚本执行' },
  { value: 'credential_password_sync', label: '凭据同步' },
]
const riskLabels = { high: '高', medium: '中', low: '低' }
const statusLabels = Object.fromEntries(statusOptions.map((item) => [item.value, item.label]))
const typeLabels = Object.fromEntries(typeOptions.map((item) => [item.value, item.label]))

const loading = ref(false)
const jobs = ref([])
const total = ref(0)
const devices = ref([])
const deviceLoading = ref(false)
const deviceCache = new Map()
const scripts = ref([])
const scriptLoading = ref(false)
const scriptCache = new Map()
const filters = reactive({ q: '', status: '', job_type: '', page: 1, page_size: 20 })

const detail = reactive({ visible: false, loading: false, job: null })

const ACTIVE_STATUSES = ['queued', 'running']
const liveStatusLabels = {
  idle: '未连接',
  connecting: '连接中',
  connected: '实时',
  reconnecting: '重连中',
  closed: '已结束',
  denied: '无权限',
  error: '连接异常',
}
const logBox = ref(null)
const live = reactive({
  ws: null,
  status: 'idle',
  logs: [],
  cursor: 0,
  targetFilter: '',
  autoScroll: true,
  queue: null,
  reconnectTimer: null,
  clockTimer: null,
  nowTs: Date.now(),
})

const liveStatusLabel = computed(() => liveStatusLabels[live.status] || live.status)
const queueStatusLabel = computed(() => (live.queue?.status ? statusLabel(live.queue.status) : ''))
const targetOptions = computed(() => (detail.job?.targets || []).map((item) => ({
  value: item.target_id,
  label: item.target_hostname || item.target_ip || item.target_id,
})))
const filteredLogs = computed(() => (live.targetFilter
  ? live.logs.filter((line) => line.target_id === live.targetFilter)
  : live.logs))
const queueRows = computed(() => {
  const queue = live.queue
  if (!queue) return []
  const percentage = (value, limit) => {
    const capped = Number(limit) > 0 ? Math.min(100, Math.round((Number(value || 0) / Number(limit)) * 100)) : 0
    return Math.max(0, capped)
  }
  return [
    ...(queue.sites || []).map((item) => ({
      key: `site:${item.site_id}`,
      label: `站点 ${item.site_id}`,
      queued: item.queued,
      global_running: item.global_running,
      limit: item.limit,
      blocked: item.blocked,
      percent: percentage(item.global_running, item.limit),
    })),
    ...(queue.vendors || []).map((item) => ({
      key: `vendor:${item.vendor}`,
      label: `厂商 ${item.vendor}`,
      queued: item.queued,
      global_running: item.global_running,
      limit: item.limit,
      blocked: item.blocked,
      percent: percentage(item.global_running, item.limit),
    })),
  ]
})
const createDialog = reactive({
  visible: false,
  saving: false,
  form: {
    task_name: '',
    job_type: 'discovery',
    targets: [],
    concurrency_limit: 5,
    retry_limit: 0,
    timeout_seconds: 300,
    site_concurrency: 5,
    vendor_concurrency: 5,
    cmdb_cli_only: false,
    script_id: '',
    is_config: false,
  },
})

const selectedScript = computed(() => scriptCache.get(createDialog.form.script_id) || null)

function riskLabel(value) {
  return riskLabels[value] || value || '-'
}

const pageRunning = computed(() => jobs.value.filter((row) => row.status === 'running').length)
const pageSucceeded = computed(() => jobs.value.filter((row) => row.status === 'succeeded').length)
const pageFailed = computed(() => jobs.value.filter((row) => ['failed', 'partially_failed', 'timeout'].includes(row.status)).length)

function statusLabel(value) {
  return statusLabels[value] || value || '-'
}

function typeLabel(value) {
  return typeLabels[value] || value || '-'
}

function statusTagType(value) {
  if (value === 'succeeded') return 'success'
  if (value === 'failed' || value === 'timeout') return 'danger'
  if (value === 'running' || value === 'partially_failed') return 'warning'
  return 'info'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function scopeLabel(value) {
  if (!value) return '默认'
  try {
    const scope = typeof value === 'string' ? JSON.parse(value) : value
    const parts = []
    if (scope.site_concurrency) parts.push(`站点并发 ${scope.site_concurrency}`)
    if (scope.vendor_concurrency) parts.push(`厂商并发 ${scope.vendor_concurrency}`)
    if (scope.cmdb_cli_only) parts.push('仅 CLI')
    return parts.join(' · ') || '默认'
  } catch {
    return '默认'
  }
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

async function load() {
  loading.value = true
  try {
    const params = { ...filters }
    if (!params.q) delete params.q
    if (!params.status) delete params.status
    if (!params.job_type) delete params.job_type
    const data = await listAutomationJobs(params)
    jobs.value = data?.items || []
    total.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载作业失败'))
  } finally {
    loading.value = false
  }
}

function applyFilters() {
  filters.page = 1
  load()
}

async function loadDevices(search = '') {
  deviceLoading.value = true
  try {
    const params = { page: 1, page_size: 50 }
    if (search) params.search = search
    const data = await listDevices(params)
    const items = data?.items || []
    items.forEach((item) => deviceCache.set(item.id, item))
    const selected = (createDialog.form.targets || [])
      .map((id) => deviceCache.get(id))
      .filter(Boolean)
    const selectedIds = new Set(selected.map((item) => item.id))
    devices.value = [...selected, ...items.filter((item) => !selectedIds.has(item.id))]
  } catch {
    if (!search) devices.value = []
  } finally {
    deviceLoading.value = false
  }
}

function searchDevices(keyword) {
  loadDevices(String(keyword || '').trim())
}

async function loadScripts(search = '') {
  scriptLoading.value = true
  try {
    const params = { status: 'released', page: 1, page_size: 50 }
    if (search) params.q = search
    const data = await listAutomationScripts(params)
    const items = data?.items || []
    items.forEach((item) => scriptCache.set(item.id, item))
    scripts.value = items
  } catch {
    if (!search) scripts.value = []
  } finally {
    scriptLoading.value = false
  }
}

function searchScripts(keyword) {
  loadScripts(String(keyword || '').trim())
}

function onJobTypeChange(value) {
  if (value === 'script_run' && !scripts.value.length) loadScripts()
}

function targetName(targetId) {
  const target = (detail.job?.targets || []).find((item) => item.target_id === targetId)
  return target?.target_hostname || target?.target_ip || targetId || '-'
}

function formatClock(value) {
  if (!value) return '--:--:--'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleTimeString('zh-CN', { hour12: false })
}

function elapsedText(startedAt) {
  if (!startedAt) return '-'
  const started = new Date(startedAt).getTime()
  if (Number.isNaN(started)) return '-'
  const seconds = Math.max(0, Math.round((live.nowTs - started) / 1000))
  if (seconds < 60) return `${seconds}s`
  return `${Math.floor(seconds / 60)}m${String(seconds % 60).padStart(2, '0')}s`
}

function startClock() {
  stopClock()
  live.clockTimer = setInterval(() => {
    live.nowTs = Date.now()
  }, 1000)
}

function stopClock() {
  if (live.clockTimer) {
    clearInterval(live.clockTimer)
    live.clockTimer = null
  }
}

function scrollLogBox() {
  if (logBox.value) logBox.value.scrollTop = logBox.value.scrollHeight
}

function mergeLogs(items, cursor) {
  const incoming = (items || []).filter((item) => Number(item.seq) > live.cursor)
  if (incoming.length) {
    live.logs = [...live.logs, ...incoming].slice(-800)
    if (live.autoScroll) nextTick(scrollLogBox)
  }
  const next = Number(cursor)
  if (Number.isFinite(next) && next > live.cursor) live.cursor = next
}

function applyLiveState(payload) {
  if (payload.job) {
    detail.job = {
      ...(detail.job || {}),
      ...payload.job,
      targets: payload.targets || detail.job?.targets || [],
      events: payload.events || detail.job?.events || [],
    }
  }
  if (payload.queue) live.queue = payload.queue
}

function handleLiveMessage(event) {
  let payload
  try {
    payload = JSON.parse(event.data)
  } catch {
    return
  }
  if (!payload || typeof payload !== 'object') return
  if (payload.type === 'snapshot' || payload.type === 'update') {
    applyLiveState(payload)
    mergeLogs(payload.logs?.items || [], payload.logs?.cursor)
    if (payload.type === 'snapshot') live.status = 'connected'
    return
  }
  if (payload.type === 'error') {
    ElMessage.warning(payload.message || '实时日志连接异常')
    live.status = 'closed'
  }
}

function closeSocket() {
  if (live.reconnectTimer) {
    clearTimeout(live.reconnectTimer)
    live.reconnectTimer = null
  }
  const socket = live.ws
  live.ws = null
  if (socket) {
    socket.__intentional = true
    try {
      socket.close()
    } catch {
      // 已经关闭的 socket 不重复处理
    }
  }
  live.status = 'idle'
}

function closeLive() {
  closeSocket()
  stopClock()
}

async function connectLive(jobId) {
  if (!jobId) return
  closeSocket()
  live.status = 'connecting'
  try {
    const ticket = await fetchWebSocketTicket()
    if (!detail.visible || detail.job?.id !== jobId) return
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const socket = new WebSocket(
      `${protocol}//${window.location.host}/ws/netops/jobs/${jobId}/?ticket=${encodeURIComponent(ticket?.ticket || '')}`,
    )
    live.ws = socket
    socket.onopen = () => {
      if (live.ws === socket) live.status = 'connected'
    }
    socket.onmessage = (event) => {
      if (live.ws === socket) handleLiveMessage(event)
    }
    socket.onerror = () => {
      if (live.ws === socket) live.status = 'error'
    }
    socket.onclose = (event) => {
      if (live.ws !== socket) return
      live.ws = null
      if (socket.__intentional) {
        live.status = 'idle'
        return
      }
      if (event.code === 4401 || event.code === 4403) {
        live.status = 'denied'
        return
      }
      live.status = 'closed'
      if (!detail.visible || !ACTIVE_STATUSES.includes(detail.job?.status)) return
      live.status = 'reconnecting'
      live.reconnectTimer = setTimeout(() => {
        if (detail.visible && ACTIVE_STATUSES.includes(detail.job?.status)) {
          connectLive(detail.job?.id)
        }
      }, 2000)
    }
  } catch {
    live.status = 'error'
  }
}

async function refreshQueue(jobId) {
  try {
    live.queue = await getAutomationJobQueue(jobId)
  } catch {
    // 队列快照失败不阻塞详情展示
  }
}

async function loadJobLogs(jobId) {
  try {
    const payload = await listAutomationJobLogs(jobId, { limit: 200, tail: 1 })
    mergeLogs(payload?.items || [], payload?.cursor)
  } catch {
    // 日志读取失败不阻塞详情展示
  }
}

async function loadScriptName(scriptId) {
  try {
    const script = await getAutomationScript(scriptId)
    if (detail.job && detail.job.script_id === scriptId) {
      detail.job.script_name = script?.name || ''
    }
  } catch {
    // 脚本可能已被删除，详情仍展示脚本 ID
  }
}

async function openDetail(row) {
  closeLive()
  detail.visible = true
  detail.loading = true
  detail.job = null
  live.logs = []
  live.cursor = 0
  live.targetFilter = ''
  live.queue = null
  live.nowTs = Date.now()
  startClock()
  try {
    detail.job = await getAutomationJob(row.id)
    if (detail.job?.script_id) loadScriptName(detail.job.script_id)
    refreshQueue(row.id)
    if (ACTIVE_STATUSES.includes(detail.job?.status)) {
      connectLive(row.id)
    } else {
      loadJobLogs(row.id)
    }
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载作业详情失败'))
  } finally {
    detail.loading = false
  }
}

function openCreateDialog() {
  createDialog.form = {
    task_name: '',
    job_type: 'discovery',
    targets: [],
    concurrency_limit: 5,
    retry_limit: 0,
    timeout_seconds: 300,
    site_concurrency: 5,
    vendor_concurrency: 5,
    cmdb_cli_only: false,
    script_id: '',
    is_config: false,
  }
  createDialog.visible = true
  if (!devices.value.length) loadDevices()
  if (!scripts.value.length) loadScripts()
}

async function submitCreate() {
  const form = createDialog.form
  if (!form.task_name.trim()) {
    ElMessage.warning('请填写作业名称')
    return
  }
  if (!form.targets.length) {
    ElMessage.warning('请选择目标设备')
    return
  }
  if (form.job_type === 'script_run' && !form.script_id) {
    ElMessage.warning('请选择已发布脚本')
    return
  }
  createDialog.saving = true
  try {
    const scope = {
      site_concurrency: form.site_concurrency,
      vendor_concurrency: form.vendor_concurrency,
    }
    if (form.job_type === 'interface_collection' && form.cmdb_cli_only) {
      scope.cmdb_cli_only = true
    }
    const payload = await createAutomationJob({
      task_name: form.task_name.trim(),
      job_type: form.job_type,
      targets: form.targets,
      concurrency_limit: form.concurrency_limit,
      retry_limit: form.retry_limit,
      timeout_seconds: form.timeout_seconds,
      scope,
      script_id: form.job_type === 'script_run' ? form.script_id : undefined,
      is_config: form.job_type === 'script_run' ? form.is_config : undefined,
    })
    ElMessage.success(`作业已创建：${payload?.id || ''}`)
    createDialog.visible = false
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建作业失败'))
  } finally {
    createDialog.saving = false
  }
}

async function cancelJob(row) {
  try {
    await ElMessageBox.confirm(`确认取消作业「${row.task_name || row.id}」？`, '取消作业', { type: 'warning' })
  } catch {
    return
  }
  try {
    await cancelAutomationJob(row.id)
    ElMessage.success('已请求取消')
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '取消作业失败'))
  }
}

async function retryJob(row) {
  try {
    const payload = await retryAutomationJob(row.id)
    ElMessage.success(`已重新入队 ${payload?.queued || 0} 个目标`)
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '重试作业失败'))
  }
}

onMounted(load)
onBeforeUnmount(closeLive)
</script>

<style scoped>
.netops-drawer-section-title {
  margin: 18px 0 10px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}
.netops-form-hint {
  margin-left: 10px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.netops-form-gap {
  display: inline-block;
  width: 14px;
}
.script-binding-hint {
  margin-top: 6px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.job-queue-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px 16px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  background: var(--el-fill-color-blank);
}
.job-queue-stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(104px, 1fr));
  gap: 8px;
}
.job-queue-stat {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
}
.job-queue-stat span {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.job-queue-stat b {
  font-size: 20px;
  line-height: 1.1;
  color: var(--el-text-color-primary);
  font-variant-numeric: tabular-nums;
}
.job-queue-stat em {
  font-style: normal;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.job-queue-stat--success b {
  color: var(--el-color-success);
}
.job-queue-stat--warning b {
  color: var(--el-color-warning);
}
.job-queue-lanes {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px 18px;
}
.job-queue-lane-head {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 4px;
  font-size: 12px;
  color: var(--el-text-color-regular);
}
.job-queue-running {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.job-queue-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 8px;
  border-radius: 999px;
  font-size: 12px;
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
}
.job-queue-chip em {
  font-style: normal;
  color: var(--el-color-primary-light-3);
  font-variant-numeric: tabular-nums;
}
.job-log-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.job-log-status {
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 12px;
  background: var(--el-fill-color);
  color: var(--el-text-color-secondary);
}
.job-log-status.is-connected {
  background: var(--el-color-success-light-9);
  color: var(--el-color-success);
}
.job-log-status.is-connecting,
.job-log-status.is-reconnecting {
  background: var(--el-color-warning-light-9);
  color: var(--el-color-warning);
}
.job-log-status.is-denied,
.job-log-status.is-error {
  background: var(--el-color-danger-light-9);
  color: var(--el-color-danger);
}
.job-log-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}
.job-log-stream {
  height: 260px;
  overflow: auto;
  padding: 10px 12px;
  border-radius: 10px;
  background: #0f172a;
  color: #e2e8f0;
  font-family: "SFMono-Regular", "JetBrains Mono", Consolas, monospace;
  font-size: 12px;
  line-height: 1.65;
}
.job-log-line {
  display: flex;
  gap: 10px;
  white-space: pre-wrap;
  word-break: break-word;
}
.job-log-time {
  flex: none;
  color: #64748b;
}
.job-log-target {
  flex: none;
  max-width: 180px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  color: #38bdf8;
}
.job-log-message {
  flex: 1;
}
.job-log-line.is-error .job-log-message {
  color: #fda4af;
}
.job-log-line.is-warning .job-log-message {
  color: #fcd34d;
}
.job-log-line.is-debug .job-log-message {
  color: #94a3b8;
}
.job-log-empty {
  padding: 36px 0;
  text-align: center;
  color: #64748b;
}
</style>