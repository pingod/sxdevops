<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Document /></el-icon></span>
          <h2>网络审计</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.total || 0 }}</div>
        <div class="stat-label">事件总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ summary.last_24h || 0 }}</div>
        <div class="stat-label">最近 24 小时</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ summary.high_risk || 0 }}</div>
        <div class="stat-label">高风险事件</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ summary.failed || 0 }}</div>
        <div class="stat-label">失败或拒绝</div>
      </div>
    </div>

    <div class="netops-hint-strip">
      <span class="netops-hint-dot"></span>
      审计事件来自网络运维引擎审计表，与平台事件墙独立；页面只读，单次导出最多 2000 条。
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head audit-filters">
          <el-input
            v-model="filters.search"
            size="small"
            clearable
            placeholder="摘要、目标或操作人"
            style="width: 200px"
            @keyup.enter="applyFilters"
            @clear="applyFilters"
          />
          <el-select v-model="filters.category" size="small" clearable placeholder="分类" style="width: 150px" @change="applyFilters">
            <el-option v-for="item in categoryOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-select v-model="filters.severity" size="small" clearable placeholder="级别" style="width: 130px" @change="applyFilters">
            <el-option v-for="item in severityOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-select v-model="filters.status" size="small" clearable placeholder="状态" style="width: 130px" @change="applyFilters">
            <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-select v-model="filters.time_range" size="small" placeholder="时间范围" style="width: 140px" @change="applyFilters">
            <el-option label="全部时间" value="all" />
            <el-option label="最近 24 小时" value="24h" />
            <el-option label="最近 7 天" value="7d" />
            <el-option label="最近 30 天" value="30d" />
          </el-select>
          <el-button size="small" @click="applyFilters">查询</el-button>
          <el-button size="small" @click="resetFilters">重置</el-button>
        </div>
        <div class="workbench-card-actions">
          <el-button size="small" :loading="loading" @click="refreshAll">刷新</el-button>
          <el-button size="small" type="primary" :loading="exporting" @click="exportCsv">导出 CSV</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="摘要" min-width="260">
          <template #default="{ row }">
            <div class="audit-summary">{{ row.summary || '-' }}</div>
            <div class="audit-event-type">{{ row.event_type || '-' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="分类" width="120">
          <template #default="{ row }">{{ categoryLabel(row.category) }}</template>
        </el-table-column>
        <el-table-column label="目标" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.target_name || row.target_id || '-' }}</template>
        </el-table-column>
        <el-table-column label="操作人" width="130">
          <template #default="{ row }">
            <div>{{ row.actor_username || 'system' }}</div>
            <div class="audit-event-type">{{ row.actor_role || '-' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="级别" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="severityTagType(row.severity)">{{ severityLabel(row.severity) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="80" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无审计事件" :image-size="80" /></template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="applyFilters"
        />
      </div>
    </div>

    <el-drawer v-model="detail.visible" :title="`审计详情 · ${detail.event?.summary || ''}`" size="60%">
      <div v-loading="detail.loading">
        <template v-if="detail.event">
          <div class="netops-detail-toolbar">
            <el-tag :type="severityTagType(detail.event.severity)">{{ severityLabel(detail.event.severity) }}</el-tag>
            <el-tag :type="statusTagType(detail.event.status)">{{ statusLabel(detail.event.status) }}</el-tag>
            <span class="netops-device-sub">{{ formatTime(detail.event.created_at) }}</span>
          </div>

          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="事件 ID">{{ detail.event.id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="事件类型">{{ detail.event.event_type || '-' }}</el-descriptions-item>
            <el-descriptions-item label="分类">{{ categoryLabel(detail.event.category) }}</el-descriptions-item>
            <el-descriptions-item label="操作人">{{ detail.event.actor_username || 'system' }}</el-descriptions-item>
            <el-descriptions-item label="角色">{{ detail.event.actor_role || '-' }}</el-descriptions-item>
            <el-descriptions-item label="来源 IP">{{ detail.event.source_ip || '-' }}</el-descriptions-item>
            <el-descriptions-item label="目标类型">{{ detail.event.target_type || '-' }}</el-descriptions-item>
            <el-descriptions-item label="目标">{{ detail.event.target_name || detail.event.target_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="设备 ID">{{ detail.event.device_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="作业 ID">{{ detail.event.job_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="执行 ID">{{ detail.event.execution_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="请求 ID">{{ detail.event.request_id || '-' }}</el-descriptions-item>
          </el-descriptions>

          <template v-if="hasJson(detail.event.details)">
            <h4 class="netops-drawer-title">事件详情</h4>
            <pre class="audit-json">{{ prettyJson(detail.event.details) }}</pre>
          </template>
          <template v-if="hasJson(detail.event.before)">
            <h4 class="netops-drawer-title">变更前</h4>
            <pre class="audit-json">{{ prettyJson(detail.event.before) }}</pre>
          </template>
          <template v-if="hasJson(detail.event.after)">
            <h4 class="netops-drawer-title">变更后</h4>
            <pre class="audit-json">{{ prettyJson(detail.event.after) }}</pre>
          </template>
          <el-empty
            v-if="!hasJson(detail.event.details) && !hasJson(detail.event.before) && !hasJson(detail.event.after)"
            description="该事件没有附加详情"
            :image-size="70"
          />
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  exportNetopsAuditEvents,
  getNetopsAuditEvent,
  getNetopsAuditOptions,
  getNetopsAuditSummary,
  listNetopsAuditEvents,
} from '@/api/modules/netops'

const CATEGORY_LABELS = {
  access: '身份认证',
  asset: '资产管理',
  assistant: '智能助手',
  change_control: '变更管控',
  cmdb: '网络 CMDB',
  compliance: '配置合规',
  config: '配置管理',
  gateway: '网关',
  integration: '集成',
  ipam: 'IPAM',
  ip_interfaces: '接口采集',
  job: '作业',
  knowledge: '知识库',
  knowledge_catalog: '知识目录',
  knowledge_document: '知识文档',
  knowledge_pollution: '知识污染',
  knowledge_source: '知识来源',
  monitoring: '监控',
  network: '网络',
  pam: '会话审计',
  reconciliation: 'IP 对账',
  security: '安全',
  system_auto: '系统自动',
  topology: '拓扑',
  web: '平台操作',
}
const SEVERITY_LABELS = {
  critical: '严重', high: '高', major: '重要', medium: '中', low: '低',
  warning: '警告', info: '提示', error: '错误',
}
const STATUS_LABELS = {
  success: '成功', succeeded: '已完成', completed: '已完成', failed: '失败',
  denied: '拒绝', blocked: '阻止', error: '错误', warning: '警告',
  pending: '待处理', skipped: '跳过', unsupported: '不支持', conflict: '冲突',
  active: '进行中', resolved: '已解决', parsed: '已解析',
}
const FALLBACK_CATEGORIES = [
  'access', 'asset', 'change_control', 'cmdb', 'compliance', 'config',
  'integration', 'ipam', 'ip_interfaces', 'job', 'knowledge', 'monitoring',
  'network', 'pam', 'reconciliation', 'security', 'system_auto', 'topology', 'web',
]
const FALLBACK_SEVERITIES = ['critical', 'high', 'medium', 'low', 'warning', 'info', 'error']
const FALLBACK_STATUSES = [
  'success', 'failed', 'denied', 'blocked', 'error', 'warning',
  'pending', 'completed', 'skipped', 'unsupported', 'conflict',
]

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const exporting = ref(false)
const summary = ref({})
const options = reactive({ categories: [], severities: [], statuses: [] })
const filters = reactive({
  category: '', severity: '', status: '', time_range: 'all', search: '',
})
const detail = reactive({ visible: false, loading: false, event: null })

function optionList(apiItems, fallback, labeler) {
  const source = apiItems?.length ? apiItems : fallback.map((value) => ({ value, count: null }))
  return source.map((item) => ({
    value: item.value,
    label: item.count == null ? labeler(item.value) : `${labeler(item.value)}（${item.count}）`,
  }))
}

const categoryOptions = computed(() => optionList(options.categories, FALLBACK_CATEGORIES, categoryLabel))
const severityOptions = computed(() => optionList(options.severities, FALLBACK_SEVERITIES, severityLabel))
const statusOptions = computed(() => optionList(options.statuses, FALLBACK_STATUSES, statusLabel))

function categoryLabel(value) {
  const key = String(value || '').toLowerCase()
  return CATEGORY_LABELS[key] || value || '-'
}

function severityLabel(value) {
  const key = String(value || '').toLowerCase()
  return SEVERITY_LABELS[key] || value || '-'
}

function statusLabel(value) {
  const key = String(value || '').toLowerCase()
  return STATUS_LABELS[key] || value || '-'
}

function severityTagType(value) {
  const key = String(value || '').toLowerCase()
  if (['critical', 'error'].includes(key)) return 'danger'
  if (['high', 'major', 'warning', 'medium'].includes(key)) return 'warning'
  return 'info'
}

function statusTagType(value) {
  const key = String(value || '').toLowerCase()
  if (['failed', 'denied', 'blocked', 'error'].includes(key)) return 'danger'
  if (['warning', 'pending'].includes(key)) return 'warning'
  if (['success', 'succeeded', 'completed', 'resolved'].includes(key)) return 'success'
  return 'info'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function queryParams() {
  const params = { time_range: filters.time_range || 'all' }
  if (filters.category) params.category = filters.category
  if (filters.severity) params.severity = filters.severity
  if (filters.status) params.status = filters.status
  if (filters.search.trim()) params.search = filters.search.trim()
  return params
}

async function load() {
  loading.value = true
  try {
    const data = await listNetopsAuditEvents({
      ...queryParams(),
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = data?.items || []
    total.value = Number(data?.total || 0)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载审计事件失败')
  } finally {
    loading.value = false
  }
}

async function loadSummary() {
  try {
    summary.value = (await getNetopsAuditSummary()) || {}
  } catch {
    summary.value = {}
  }
}

async function loadOptions() {
  try {
    const data = (await getNetopsAuditOptions()) || {}
    options.categories = data.categories || []
    options.severities = data.severities || []
    options.statuses = data.statuses || []
  } catch {
    options.categories = []
    options.severities = []
    options.statuses = []
  }
}

async function refreshAll() {
  await Promise.all([load(), loadSummary(), loadOptions()])
}

function applyFilters() {
  page.value = 1
  load()
}

function resetFilters() {
  filters.category = ''
  filters.severity = ''
  filters.status = ''
  filters.time_range = 'all'
  filters.search = ''
  applyFilters()
}

async function openDetail(row) {
  detail.event = row
  detail.visible = true
  detail.loading = true
  try {
    detail.event = (await getNetopsAuditEvent(row.id)) || row
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载审计详情失败')
  } finally {
    detail.loading = false
  }
}

function prettyJson(value) {
  if (value == null || value === '') return '{}'
  if (typeof value === 'string') {
    try {
      return JSON.stringify(JSON.parse(value), null, 2)
    } catch {
      return value
    }
  }
  return JSON.stringify(value, null, 2)
}

function hasJson(value) {
  const text = prettyJson(value).trim()
  return Boolean(text) && text !== '{}' && text !== '[]' && text !== '""'
}

function downloadBlob(blob, filename) {
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.URL.revokeObjectURL(url)
}

async function exportCsv() {
  exporting.value = true
  try {
    const blob = await exportNetopsAuditEvents(queryParams())
    const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, '')
    downloadBlob(blob, `netops-audit-events-${stamp}.csv`)
    ElMessage.success('审计事件已导出')
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '导出审计事件失败')
  } finally {
    exporting.value = false
  }
}

onMounted(refreshAll)
</script>

<style scoped>
.audit-filters {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.audit-summary {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.audit-event-type {
  margin-top: 2px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  font-family: var(--el-font-family-mono, monospace);
}

.audit-json {
  margin: 0;
  padding: 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 320px;
  overflow: auto;
}

.netops-hint-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.netops-hint-dot {
  flex: 0 0 auto;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--el-color-primary);
}
</style>