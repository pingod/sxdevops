<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Aim /></el-icon></span>
          <h2>IPAM 对账</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ runTotal }}</div>
        <div class="stat-label">对账运行</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ findingTotal }}</div>
        <div class="stat-label">差异发现</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ highRiskCount }}</div>
        <div class="stat-label">高风险</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ openRunCount }}</div>
        <div class="stat-label">待处理运行</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">对账运行</span>
          <span class="toolbar-desc">基于当前 IPAM 记录与网络发现事实生成差异，处理动作需审批后执行。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.runs" @click="loadRuns">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canOperate" type="primary" :loading="materializing" @click="materialize">
            生成对账发现
          </el-button>
        </div>
      </div>

      <el-table v-loading="loading.runs" :data="runs" stripe highlight-current-row @row-click="selectRun">
        <el-table-column label="运行" min-width="240">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.id }}</span>
              <span class="netops-device-sub">{{ row.requested_by || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="runStatusType(row.status)">{{ runStatusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="total_findings" label="发现" width="90" />
        <el-table-column prop="open_findings" label="待处理" width="90" />
        <el-table-column label="开始时间" width="180">
          <template #default="{ row }">{{ formatTime(row.started_at) }}</template>
        </el-table-column>
        <el-table-column label="完成时间" width="180">
          <template #default="{ row }">{{ formatTime(row.completed_at) }}</template>
        </el-table-column>
        <template #empty><el-empty description="暂无对账运行" :image-size="80" /></template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination v-model:current-page="runFilters.page" v-model:page-size="runFilters.page_size" :total="runTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadRuns" @size-change="loadRuns" />
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">差异发现</span>
          <span class="toolbar-desc">{{ selectedRun ? `运行 ${selectedRun.id}` : '选择上方运行查看发现，或查看全部待处理发现' }}</span>
        </div>
        <div class="workbench-card-actions">
          <el-select v-model="findingFilters.status" clearable placeholder="状态" style="width: 130px" @change="loadFindings">
            <el-option label="开放" value="open" />
            <el-option label="已采纳" value="accepted" />
            <el-option label="已解决" value="resolved" />
            <el-option label="已忽略" value="ignored" />
          </el-select>
          <el-select v-model="findingFilters.risk_level" clearable placeholder="风险" style="width: 120px" @change="loadFindings">
            <el-option label="高" value="high" />
            <el-option label="中" value="medium" />
            <el-option label="低" value="low" />
          </el-select>
          <el-button :loading="loading.findings" @click="loadFindings">刷新</el-button>
        </div>
      </div>

      <el-table v-loading="loading.findings" :data="findings" size="small" stripe>
        <el-table-column label="类型" min-width="170">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ findingLabel(row.finding_type) }}</span>
              <span class="netops-device-sub">{{ row.finding_type }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="风险" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="riskType(row.risk_level)">{{ riskLabel(row.risk_level) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="目标" min-width="170">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span>{{ row.target_id || '-' }}</span>
              <span class="netops-device-sub">{{ row.target_type || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="观测" min-width="220">
          <template #default="{ row }">
            <span class="netops-json">{{ summarize(row.observed) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="建议" min-width="220">
          <template #default="{ row }">
            <span class="netops-json">{{ summarize(row.proposed) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'open' ? 'warning' : 'info'">{{ row.status || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <template v-if="canOperate && ['open', 'accepted'].includes(row.status)">
              <el-button link type="primary" size="small" @click="suggestAction(row)">处理</el-button>
              <el-button link type="info" size="small" @click="ignoreFinding(row)">忽略</el-button>
            </template>
            <span v-else class="netops-device-sub">-</span>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无差异发现" :image-size="70" /></template>
      </el-table>
      <div class="netops-pagination">
        <span class="netops-device-sub">共 {{ findingTotal }} 条</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Aim, RefreshRight } from '@element-plus/icons-vue'
import {
  approveReconciliationAction,
  listReconciliationFindings,
  listReconciliationRuns,
  materializeReconciliation,
  requestReconciliationAction,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canOperate = computed(() => authStore.hasPermission('netops.reconcile.operate'))

const loading = reactive({ runs: false, findings: false })
const materializing = ref(false)
const runs = ref([])
const runTotal = ref(0)
const openRunCount = ref(0)
const findings = ref([])
const findingTotal = ref(0)
const selectedRun = ref(null)
const runFilters = reactive({ status: '', page: 1, page_size: 20 })
const findingFilters = reactive({ status: 'open', risk_level: '' })

const highRiskCount = computed(() => findings.value.filter((row) => row.risk_level === 'high').length)

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function runStatusLabel(value) {
  return { open: '待处理', resolved: '已解决', failed: '失败' }[value] || value || '-'
}

function runStatusType(value) {
  return { open: 'warning', resolved: 'success', failed: 'danger' }[value] || 'info'
}

function findingLabel(value) {
  return {
    undocumented_endpoint: '未登记终端',
    stale_ip_address: '过期地址',
    mac_mismatch: 'MAC 不一致',
    hostname_mismatch: '主机名不一致',
  }[value] || value || '-'
}

function riskLabel(value) {
  return { high: '高', medium: '中', low: '低' }[value] || value || '-'
}

function riskType(value) {
  return { high: 'danger', medium: 'warning', low: 'info' }[value] || 'info'
}

function summarize(value) {
  if (!value || typeof value !== 'object') return '-'
  const keys = Object.keys(value).slice(0, 3)
  if (!keys.length) return '-'
  return keys.map((key) => `${key}=${value[key] ?? ''}`).join(' · ')
}

async function loadRuns() {
  loading.runs = true
  try {
    const { data } = await listReconciliationRuns({ ...runFilters })
    runs.value = data?.items || []
    runTotal.value = data?.total || 0
    openRunCount.value = runs.value.filter((row) => row.status === 'open').length
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载对账运行失败'))
  } finally {
    loading.runs = false
  }
}

function selectRun(row) {
  selectedRun.value = row
  loadFindings()
}

async function loadFindings() {
  loading.findings = true
  try {
    const params = { ...findingFilters }
    if (!params.status) delete params.status
    if (!params.risk_level) delete params.risk_level
    if (selectedRun.value) params.run_id = selectedRun.value.id
    const { data } = await listReconciliationFindings(params)
    findings.value = data?.items || []
    findingTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载差异发现失败'))
  } finally {
    loading.findings = false
  }
}

function suggestedActionType(row) {
  if (row.finding_type === 'undocumented_endpoint') return 'register_ip'
  if (row.finding_type === 'stale_ip_address') return 'update_ip_metadata'
  return 'update_ip_metadata'
}

async function applyAction(row, actionType) {
  try {
    const { data } = await requestReconciliationAction(row.id, { action_type: actionType })
    ElMessage.success('处理动作已提交')
    if (data?.id) {
      try {
        await ElMessageBox.confirm('立即审批并执行该处理动作？', '审批动作', {
          type: 'warning',
          confirmButtonText: '审批执行',
          cancelButtonText: '稍后',
        })
      } catch {
        await loadFindings()
        return
      }
      await approveReconciliationAction(data.id)
      ElMessage.success('处理动作已执行')
    }
    await loadFindings()
  } catch (error) {
    ElMessage.error(errorMessage(error, '提交处理动作失败'))
  }
}

function suggestAction(row) {
  applyAction(row, suggestedActionType(row))
}

function ignoreFinding(row) {
  applyAction(row, 'ignore_once')
}

async function materialize() {
  materializing.value = true
  try {
    const { data } = await materializeReconciliation()
    ElMessage.success(`已生成 ${data?.total_findings ?? 0} 条差异发现`)
    selectedRun.value = null
    await Promise.all([loadRuns(), loadFindings()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '生成对账发现失败'))
  } finally {
    materializing.value = false
  }
}

onMounted(async () => {
  await Promise.all([loadRuns(), loadFindings()])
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

.netops-json {
  color: var(--el-text-color-regular);
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  word-break: break-all;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>