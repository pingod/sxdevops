<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><CircleCheck /></el-icon></span>
          <h2>配置合规</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline" :class="scoreCardClass">
        <div class="stat-value">{{ overview.score }}</div>
        <div class="stat-label">合规得分</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--warning': overview.open_findings > 0 }">
        <div class="stat-value">{{ overview.open_findings }}</div>
        <div class="stat-label">未关闭问题</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--danger': overview.critical_findings > 0 }">
        <div class="stat-value">{{ overview.critical_findings }}</div>
        <div class="stat-label">严重问题</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--warning': overview.high_findings > 0 }">
        <div class="stat-value">{{ overview.high_findings }}</div>
        <div class="stat-label">高风险问题</div>
      </div>
    </div>

    <div class="netops-hint-strip">
      <span class="netops-hint-dot"></span>
      合规规则与发现由内置基线对照设备运行配置生成；每次审计会按设备与规则指纹更新或消解发现，接受风险的问题不会被自动重开。
    </div>

    <div class="workbench-card release-content-card">
      <el-tabs v-model="activeTab">
        <el-tab-pane label="审计发现" name="findings">
          <div class="section-toolbar">
            <div class="toolbar-head compliance-filters">
              <el-select v-model="filters.severity" size="small" style="width: 120px" @change="applyFilters">
                <el-option label="全部级别" value="all" />
                <el-option v-for="item in severityOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-select v-model="filters.status" size="small" style="width: 130px" @change="applyFilters">
                <el-option label="全部状态" value="all" />
                <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-select v-model="filters.category" size="small" style="width: 150px" @change="applyFilters">
                <el-option label="全部分类" value="all" />
                <el-option v-for="item in categories" :key="item" :label="categoryLabel(item)" :value="item" />
              </el-select>
              <el-input
                v-model="filters.search"
                size="small"
                clearable
                placeholder="规则、主机名或 IP"
                style="width: 200px"
                @keyup.enter="applyFilters"
                @clear="applyFilters"
              />
              <el-button size="small" @click="resetFilters">重置</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button size="small" :loading="loading.findings" @click="loadFindings">刷新</el-button>
              <el-button v-if="canManage" type="primary" size="small" :loading="running" @click="runAudit">执行审计</el-button>
            </div>
          </div>
          <el-table
            v-loading="loading.findings"
            :data="findings.items"
            size="small"
            empty-text="当前筛选条件下没有合规问题"
            @row-click="openFinding"
          >
            <el-table-column label="规则" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.title || row.rule_id }}</span>
                  <span class="netops-device-sub">{{ row.rule_id || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="设备" min-width="180">
              <template #default="{ row }">
                <span>{{ row.hostname || row.device_id || '-' }}</span>
                <span class="netops-device-sub">{{ row.ip_address || '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="级别" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="severityType(row.severity)">{{ severityLabel(row.severity) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="分类" width="130">
              <template #default="{ row }">{{ categoryLabel(row.category) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="statusType(row.status)">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="负责人" width="120">
              <template #default="{ row }">{{ row.owner || '-' }}</template>
            </el-table-column>
            <el-table-column label="最近出现" min-width="160">
              <template #default="{ row }">{{ formatTime(row.last_seen_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="100" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openFinding(row)">详情</el-button>
              </template>
            </el-table-column>
          </el-table>
          <div class="compliance-pager">
            <el-pagination
              v-model:current-page="pager.page"
              :page-size="pager.pageSize"
              :total="findings.total"
              layout="total, prev, pager, next"
              background
              @current-change="loadFindings"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="规则基线" name="rules">
          <div class="section-toolbar">
            <div class="toolbar-head">
              <span class="toolbar-title">内置规则</span>
              <span class="toolbar-desc">规则按平台匹配设备运行配置；接受风险的问题保持状态，不再重复提醒。</span>
            </div>
            <div class="workbench-card-actions">
              <el-button size="small" :loading="loading.rules" @click="loadRules">刷新</el-button>
            </div>
          </div>
          <el-table v-loading="loading.rules" :data="rules" size="small" empty-text="尚未加载合规规则">
            <el-table-column label="规则" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="分类" width="140">
              <template #default="{ row }">{{ categoryLabel(row.category) }}</template>
            </el-table-column>
            <el-table-column label="级别" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="severityType(row.severity)">{{ severityLabel(row.severity) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="适用平台" min-width="160">
              <template #default="{ row }">
                <el-tag
                  v-for="platform in (row.platforms || [])"
                  :key="platform"
                  size="small"
                  class="compliance-platform-tag"
                >
                  {{ platform === '*' ? '全部平台' : platform }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="检查说明" min-width="240" show-overflow-tooltip>
              <template #default="{ row }">{{ row.description || '-' }}</template>
            </el-table-column>
            <el-table-column label="修复建议" min-width="220" show-overflow-tooltip>
              <template #default="{ row }">{{ row.remediation || '-' }}</template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="运行记录" name="runs">
          <div class="section-toolbar">
            <div class="toolbar-head">
              <span class="toolbar-title">最近审计</span>
              <span class="toolbar-desc">趋势取最近 8 次审计的得分与未关闭问题数。</span>
            </div>
            <div class="workbench-card-actions">
              <el-button size="small" :loading="loading.overview" @click="loadOverview">刷新</el-button>
            </div>
          </div>
          <el-table :data="overview.recent_runs || []" size="small" empty-text="尚未执行合规审计">
            <el-table-column label="运行 ID" min-width="220">
              <template #default="{ row }"><span class="compliance-mono">{{ row.run_id }}</span></template>
            </el-table-column>
            <el-table-column label="开始时间" min-width="170">
              <template #default="{ row }">{{ formatTime(row.started_at) }}</template>
            </el-table-column>
            <el-table-column prop="score" label="得分" width="90" />
            <el-table-column prop="open_findings" label="未关闭问题" width="120" />
            <el-table-column prop="total_devices" label="设备数" width="100" />
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="findingDrawer.visible" :title="findingDrawer.item.title || '合规发现'" size="560px">
      <div v-loading="findingDrawer.loading" class="compliance-detail">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="规则编号">{{ findingDrawer.item.rule_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="级别">
            <el-tag size="small" :type="severityType(findingDrawer.item.severity)">
              {{ severityLabel(findingDrawer.item.severity) }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="设备">{{ findingDrawer.item.hostname || findingDrawer.item.device_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="管理 IP">{{ findingDrawer.item.ip_address || '-' }}</el-descriptions-item>
          <el-descriptions-item label="分类">{{ categoryLabel(findingDrawer.item.category) }}</el-descriptions-item>
          <el-descriptions-item label="站点">{{ findingDrawer.item.site || '-' }}</el-descriptions-item>
          <el-descriptions-item label="首次发现">{{ formatTime(findingDrawer.item.first_seen_at) }}</el-descriptions-item>
          <el-descriptions-item label="最近发现">{{ formatTime(findingDrawer.item.last_seen_at) }}</el-descriptions-item>
        </el-descriptions>

        <div class="compliance-detail-block">
          <div class="compliance-detail-label">问题描述</div>
          <p>{{ findingDrawer.item.description || '-' }}</p>
        </div>
        <div class="compliance-detail-block">
          <div class="compliance-detail-label">观察值</div>
          <p>{{ findingDrawer.item.observed_value || '-' }}</p>
        </div>
        <div class="compliance-detail-block">
          <div class="compliance-detail-label">证据</div>
          <pre class="compliance-evidence">{{ findingDrawer.item.evidence || '-' }}</pre>
        </div>
        <div class="compliance-detail-block">
          <div class="compliance-detail-label">修复建议</div>
          <p>{{ findingDrawer.item.remediation || '-' }}</p>
        </div>

        <el-form v-if="canManage" label-width="80px" class="compliance-detail-form">
          <el-form-item label="状态">
            <el-select v-model="findingDrawer.form.status" style="width: 100%">
              <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
          </el-form-item>
          <el-form-item label="负责人">
            <el-input v-model="findingDrawer.form.owner" maxlength="128" placeholder="例如：NOC / SecOps" />
          </el-form-item>
          <el-form-item label="备注">
            <el-input v-model="findingDrawer.form.note" type="textarea" :rows="3" maxlength="2000" show-word-limit />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="findingDrawer.saving" @click="saveFinding">保存</el-button>
            <el-button @click="findingDrawer.visible = false">关闭</el-button>
          </el-form-item>
        </el-form>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CircleCheck } from '@element-plus/icons-vue'
import {
  getComplianceFinding,
  getComplianceOverview,
  listComplianceFindings,
  listComplianceRules,
  runComplianceAudit,
  updateComplianceFinding,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.config.manage'))

const activeTab = ref('findings')
const loading = reactive({ overview: false, findings: false, rules: false })
const running = ref(false)
const overview = reactive({
  score: 100,
  open_findings: 0,
  critical_findings: 0,
  high_findings: 0,
  category_counts: {},
  recent_runs: [],
})
const rules = ref([])
const findings = reactive({ items: [], total: 0 })
const filters = reactive({ severity: 'all', status: 'open', category: 'all', search: '' })
const pager = reactive({ page: 1, pageSize: 20 })

const severityOptions = [
  { value: 'critical', label: '严重' },
  { value: 'high', label: '高' },
  { value: 'medium', label: '中' },
  { value: 'low', label: '低' },
]
const statusOptions = [
  { value: 'open', label: '未处理' },
  { value: 'in_progress', label: '处理中' },
  { value: 'accepted_risk', label: '接受风险' },
  { value: 'resolved', label: '已解决' },
]
const CATEGORY_LABELS = {
  'Management Plane': '管理面',
  'Identity and Access': '身份与访问',
  'Logging and Time': '日志与时间',
  'Layer2 Security': '二层安全',
  'Change Control': '变更控制',
}
const STATUS_LABELS = {
  open: '未处理',
  in_progress: '处理中',
  accepted_risk: '接受风险',
  accepted: '接受风险',
  resolved: '已解决',
}
const STATUS_TYPES = {
  open: 'danger',
  in_progress: 'warning',
  accepted_risk: 'info',
  accepted: 'info',
  resolved: 'success',
}
const SEVERITY_LABELS = { critical: '严重', high: '高', medium: '中', low: '低' }
const SEVERITY_TYPES = { critical: 'danger', high: 'warning', medium: 'primary', low: 'info' }

const categories = computed(() => {
  const values = new Set()
  rules.value.forEach((item) => { if (item.category) values.add(item.category) })
  Object.keys(overview.category_counts || {}).forEach((item) => values.add(item))
  return [...values].sort()
})
const scoreCardClass = computed(() => {
  if (overview.score >= 90) return 'audit-card--success'
  if (overview.score >= 70) return 'audit-card--warning'
  return 'audit-card--danger'
})

const findingDrawer = reactive({
  visible: false,
  loading: false,
  saving: false,
  item: {},
  form: { status: 'open', owner: '', note: '' },
})

function categoryLabel(value) {
  return CATEGORY_LABELS[value] || value || '-'
}
function severityLabel(value) {
  return SEVERITY_LABELS[value] || value || '-'
}
function severityType(value) {
  return SEVERITY_TYPES[value] || 'info'
}
function statusLabel(value) {
  return STATUS_LABELS[value] || value || '-'
}
function statusType(value) {
  return STATUS_TYPES[value] || 'info'
}
function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function loadOverview() {
  loading.overview = true
  try {
    const data = await getComplianceOverview()
    Object.assign(overview, data || {})
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.overview = false
  }
}

async function loadRules() {
  loading.rules = true
  try {
    const data = await listComplianceRules()
    rules.value = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    rules.value = []
  } finally {
    loading.rules = false
  }
}

async function loadFindings() {
  loading.findings = true
  try {
    const params = { page: pager.page, page_size: pager.pageSize }
    if (filters.severity && filters.severity !== 'all') params.severity = filters.severity
    if (filters.status && filters.status !== 'all') params.status = filters.status
    if (filters.category && filters.category !== 'all') params.category = filters.category
    if (filters.search.trim()) params.search = filters.search.trim()
    const data = await listComplianceFindings(params)
    findings.items = Array.isArray(data?.items) ? data.items : []
    findings.total = Number(data?.total || 0)
  } catch (error) {
    findings.items = []
    findings.total = 0
  } finally {
    loading.findings = false
  }
}

function applyFilters() {
  pager.page = 1
  loadFindings()
}

function resetFilters() {
  Object.assign(filters, { severity: 'all', status: 'open', category: 'all', search: '' })
  applyFilters()
}

async function runAudit() {
  try {
    await ElMessageBox.confirm(
      '将对全部网络设备执行配置合规审计，设备较多时可能需要一段时间。是否继续？',
      '执行合规审计',
      { type: 'warning', confirmButtonText: '执行', cancelButtonText: '取消' },
    )
  } catch (error) {
    return
  }
  running.value = true
  try {
    const result = await runComplianceAudit({})
    ElMessage.success(
      `审计完成：设备 ${result?.total_devices || 0} 台，得分 ${result?.score ?? '-'}，未通过检查 ${result?.failed_checks || 0} 项`,
    )
    await Promise.all([loadOverview(), loadFindings()])
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    running.value = false
  }
}

async function openFinding(row) {
  if (!row?.id) return
  Object.assign(findingDrawer, {
    visible: true,
    loading: true,
    item: { ...row },
    form: { status: row.status || 'open', owner: row.owner || '', note: row.note || '' },
  })
  try {
    const item = await getComplianceFinding(row.id)
    findingDrawer.item = item || row
    Object.assign(findingDrawer.form, {
      status: item?.status || 'open',
      owner: item?.owner || '',
      note: item?.note || '',
    })
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    findingDrawer.loading = false
  }
}

async function saveFinding() {
  const id = findingDrawer.item?.id
  if (!id) return
  findingDrawer.saving = true
  try {
    const item = await updateComplianceFinding(id, {
      status: findingDrawer.form.status,
      owner: findingDrawer.form.owner,
      note: findingDrawer.form.note,
    })
    findingDrawer.item = item || findingDrawer.item
    ElMessage.success('合规发现已更新')
    findingDrawer.visible = false
    await Promise.all([loadOverview(), loadFindings()])
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    findingDrawer.saving = false
  }
}

function loadAll() {
  loadOverview()
  loadRules()
  loadFindings()
}

onMounted(loadAll)
</script>

<style scoped>
.netops-hint-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-regular);
  font-size: 13px;
}

.netops-hint-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--el-color-primary);
  flex: none;
}

.compliance-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.compliance-pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.compliance-platform-tag {
  margin-right: 4px;
}

.compliance-mono {
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
}

.compliance-detail-block {
  margin-top: 16px;
}

.compliance-detail-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-bottom: 6px;
}

.compliance-evidence {
  margin: 0;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 240px;
  overflow: auto;
}

.compliance-detail-form {
  margin-top: 20px;
}
</style>