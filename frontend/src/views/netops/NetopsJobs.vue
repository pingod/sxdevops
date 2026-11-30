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

    <el-drawer v-model="detail.visible" :title="`作业详情 · ${detail.job?.task_name || ''}`" size="70%">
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
        </el-descriptions>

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
          <el-select v-model="createDialog.form.job_type" style="width: 100%">
            <el-option label="设备发现" value="discovery" />
            <el-option label="接口采集" value="interface_collection" />
          </el-select>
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
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { RefreshRight, SetUp } from '@element-plus/icons-vue'
import {
  cancelAutomationJob,
  createAutomationJob,
  getAutomationJob,
  listAutomationJobs,
  listDevices,
  retryAutomationJob,
} from '@/api/modules/netops'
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
  { value: 'credential_password_sync', label: '凭据同步' },
]
const statusLabels = Object.fromEntries(statusOptions.map((item) => [item.value, item.label]))
const typeLabels = Object.fromEntries(typeOptions.map((item) => [item.value, item.label]))

const loading = ref(false)
const jobs = ref([])
const total = ref(0)
const devices = ref([])
const deviceLoading = ref(false)
const deviceCache = new Map()
const filters = reactive({ q: '', status: '', job_type: '', page: 1, page_size: 20 })

const detail = reactive({ visible: false, loading: false, job: null })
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
  },
})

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

async function openDetail(row) {
  detail.visible = true
  detail.loading = true
  detail.job = null
  try {
    detail.job = await getAutomationJob(row.id)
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
  }
  createDialog.visible = true
  if (!devices.value.length) loadDevices()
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
</style>