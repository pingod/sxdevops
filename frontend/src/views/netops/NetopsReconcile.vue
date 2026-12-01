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
        <div class="stat-label">当前页高风险</div>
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
          <el-select v-model="findingFilters.status" clearable placeholder="状态" style="width: 130px" @change="applyFindingFilters">
            <el-option label="开放" value="open" />
            <el-option label="已采纳" value="accepted" />
            <el-option label="已解决" value="resolved" />
            <el-option label="已忽略" value="ignored" />
          </el-select>
          <el-select v-model="findingFilters.risk_level" clearable placeholder="风险" style="width: 120px" @change="applyFindingFilters">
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
              <span v-if="row.rule_ignored" class="netops-rule-tag">规则忽略{{ row.ignore_reason ? ` · ${row.ignore_reason}` : '' }}</span>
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
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <template v-if="canOperate && ['open', 'accepted'].includes(row.status)">
              <el-button link type="primary" size="small" @click="suggestAction(row)">处理</el-button>
              <el-button link type="info" size="small" @click="ignoreFinding(row)">忽略一次</el-button>
              <el-button link type="warning" size="small" @click="ignoreFindingRule(row)">忽略此类</el-button>
            </template>
            <span v-else class="netops-device-sub">-</span>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无差异发现" :image-size="70" /></template>
      </el-table>
      <div class="netops-pagination">
        <el-pagination v-model:current-page="findingFilters.page" v-model:page-size="findingFilters.page_size" :total="findingTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadFindings" @size-change="applyFindingFilters" />
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">处理动作</span>
          <span class="toolbar-desc">动作提交后进入待审批；审批通过才会写回 IPAM、设备或接口。</span>
        </div>
        <div class="workbench-card-actions">
          <el-select v-model="actionFilters.status" clearable placeholder="状态" style="width: 140px" @change="applyActionFilters">
            <el-option label="待审批" value="pending" />
            <el-option label="已执行" value="applied" />
            <el-option label="执行失败" value="failed" />
            <el-option label="已驳回" value="rejected" />
          </el-select>
          <el-button :loading="loading.actions" @click="loadActions">刷新</el-button>
        </div>
      </div>
      <el-table v-loading="loading.actions" :data="actions" size="small" stripe>
        <el-table-column label="动作" min-width="170">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ actionTypeLabel(row.action_type) }}</span>
              <span class="netops-device-sub">{{ row.action_type }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="发现" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span>{{ findLabel(row.finding_type) }}</span>
              <span class="netops-device-sub">{{ row.target_id || row.finding_id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="actionStatusType(row.status)">{{ actionStatusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="requested_by" label="申请人" width="130" />
        <el-table-column prop="approved_by" label="审批人" width="130" />
        <el-table-column label="创建时间" width="180">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <template v-if="canOperate && row.status === 'pending'">
              <el-button link type="primary" size="small" @click="approvePending(row)">审批通过</el-button>
              <el-button link type="danger" size="small" @click="rejectPending(row)">驳回</el-button>
            </template>
            <span v-else class="netops-device-sub">-</span>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无处理动作" :image-size="70" /></template>
      </el-table>
      <div class="netops-pagination">
        <el-pagination v-model:current-page="actionFilters.page" v-model:page-size="actionFilters.page_size" :total="actionTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadActions" @size-change="applyActionFilters" />
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">忽略规则</span>
          <span class="toolbar-desc">命中规则的发现会标注“规则忽略”；动作审批通过“忽略此类”时会自动生成规则。</span>
        </div>
        <div class="workbench-card-actions">
          <el-select v-model="ruleFilters.status" clearable placeholder="状态" style="width: 130px" @change="loadRules">
            <el-option label="启用" value="active" />
            <el-option label="停用" value="disabled" />
          </el-select>
          <el-button :loading="loading.rules" @click="loadRules">刷新</el-button>
          <el-button v-if="canOperate" type="primary" @click="openRuleDialog">新建规则</el-button>
        </div>
      </div>
      <el-table v-loading="loading.rules" :data="rules" size="small" stripe>
        <el-table-column label="发现类型" min-width="170">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ findingLabel(row.finding_type) }}</span>
              <span class="netops-device-sub">{{ row.finding_type }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="匹配目标" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span>{{ row.target_id || '任意目标' }}</span>
              <span class="netops-device-sub">{{ row.target_type || '任意类型' }} · {{ row.site_id || '任意站点' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="reason" label="原因" min-width="200" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">{{ row.status === 'active' ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_by" label="创建人" width="130" />
        <el-table-column label="创建时间" width="180">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <template v-if="canOperate">
              <el-button link type="primary" size="small" @click="toggleRule(row)">{{ row.status === 'active' ? '停用' : '启用' }}</el-button>
              <el-button link type="danger" size="small" @click="removeRule(row)">删除</el-button>
            </template>
            <span v-else class="netops-device-sub">-</span>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无忽略规则" :image-size="70" /></template>
      </el-table>
    </div>

    <el-dialog v-model="ruleDialog.visible" title="新建忽略规则" width="560px">
      <el-form label-width="100px">
        <el-form-item label="发现类型">
          <el-select v-model="ruleDialog.form.finding_type" allow-create filterable style="width: 100%">
            <el-option label="未登记终端" value="undocumented_endpoint" />
            <el-option label="过期地址" value="stale_ip_address" />
            <el-option label="MAC 不一致" value="mac_mismatch" />
            <el-option label="主机名不一致" value="hostname_mismatch" />
          </el-select>
        </el-form-item>
        <el-form-item label="目标类型"><el-input v-model="ruleDialog.form.target_type" placeholder="留空表示任意类型" /></el-form-item>
        <el-form-item label="目标 ID"><el-input v-model="ruleDialog.form.target_id" placeholder="留空表示任意目标" /></el-form-item>
        <el-form-item label="站点 ID"><el-input v-model="ruleDialog.form.site_id" placeholder="留空表示任意站点" /></el-form-item>
        <el-form-item label="租户"><el-input v-model="ruleDialog.form.tenant_id" placeholder="tenant-default" /></el-form-item>
        <el-form-item label="原因"><el-input v-model="ruleDialog.form.reason" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="ruleDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="ruleDialog.saving" @click="saveRule">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Aim, RefreshRight } from '@element-plus/icons-vue'
import {
  approveReconciliationAction,
  createReconciliationIgnoreRule,
  deleteReconciliationIgnoreRule,
  listReconciliationActions,
  listReconciliationFindings,
  listReconciliationIgnoreRules,
  listReconciliationRuns,
  materializeReconciliation,
  rejectReconciliationAction,
  requestReconciliationAction,
  updateReconciliationIgnoreRule,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canOperate = computed(() => authStore.hasPermission('netops.reconcile.operate'))

const loading = reactive({ runs: false, findings: false, actions: false, rules: false })
const materializing = ref(false)
const runs = ref([])
const runTotal = ref(0)
const openRunCount = ref(0)
const findings = ref([])
const findingTotal = ref(0)
const actions = ref([])
const actionTotal = ref(0)
const rules = ref([])
const selectedRun = ref(null)
const runFilters = reactive({ status: '', page: 1, page_size: 20 })
const findingFilters = reactive({ status: 'open', risk_level: '', page: 1, page_size: 20 })
const actionFilters = reactive({ status: '', page: 1, page_size: 20 })
const ruleFilters = reactive({ status: '' })
const ruleDialog = reactive({ visible: false, saving: false, form: {} })

const emptyRuleForm = () => ({
  finding_type: 'undocumented_endpoint',
  target_type: '',
  target_id: '',
  site_id: '',
  tenant_id: authStore.user?.tenant_id || '',
  reason: '',
})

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

const findLabel = findingLabel

function actionTypeLabel(value) {
  return {
    register_ip: '登记地址',
    update_ip_metadata: '更新地址元数据',
    release_ip: '释放地址',
    mark_stale: '标记过期',
    ignore_once: '忽略一次',
    ignore_rule: '忽略此类',
    create_ticket: '创建工单',
    update_device: '更新设备',
    upsert_interface: '写入接口',
    register_topology: '写入拓扑',
  }[value] || value || '-'
}

function actionStatusLabel(value) {
  return { pending: '待审批', applied: '已执行', failed: '执行失败', rejected: '已驳回' }[value] || value || '-'
}

function actionStatusType(value) {
  return { pending: 'warning', applied: 'success', failed: 'danger', rejected: 'info' }[value] || 'info'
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
    const data = await listReconciliationRuns({ ...runFilters })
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
    const data = await listReconciliationFindings(params)
    findings.value = data?.items || []
    findingTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载差异发现失败'))
  } finally {
    loading.findings = false
  }
}

function applyFindingFilters() {
  findingFilters.page = 1
  loadFindings()
}

async function loadActions() {
  loading.actions = true
  try {
    const params = { ...actionFilters }
    if (!params.status) delete params.status
    const data = await listReconciliationActions(params)
    actions.value = data?.items || []
    actionTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载处理动作失败'))
  } finally {
    loading.actions = false
  }
}

function applyActionFilters() {
  actionFilters.page = 1
  loadActions()
}

async function approvePending(row) {
  try {
    await ElMessageBox.confirm(`审批通过“${actionTypeLabel(row.action_type)}”并立即执行？`, '审批动作', {
      type: 'warning',
      confirmButtonText: '审批执行',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await approveReconciliationAction(row.id)
    ElMessage.success('处理动作已执行')
    await Promise.all([loadActions(), loadFindings(), loadRules()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '审批处理动作失败'))
  }
}

async function rejectPending(row) {
  let reason = ''
  try {
    const result = await ElMessageBox.prompt('请输入驳回原因（可选）', '驳回动作', {
      confirmButtonText: '驳回',
      cancelButtonText: '取消',
      inputPlaceholder: '例如：目标地址已人工核对',
    })
    reason = result.value || ''
  } catch {
    return
  }
  try {
    await rejectReconciliationAction(row.id, { reason })
    ElMessage.success('处理动作已驳回')
    await loadActions()
  } catch (error) {
    ElMessage.error(errorMessage(error, '驳回处理动作失败'))
  }
}

async function loadRules() {
  loading.rules = true
  try {
    const params = {}
    if (ruleFilters.status) params.status = ruleFilters.status
    const data = await listReconciliationIgnoreRules(params)
    rules.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载忽略规则失败'))
  } finally {
    loading.rules = false
  }
}

function openRuleDialog() {
  ruleDialog.form = emptyRuleForm()
  ruleDialog.visible = true
}

async function saveRule() {
  const form = ruleDialog.form
  if (!form.finding_type) {
    ElMessage.warning('请选择发现类型')
    return
  }
  ruleDialog.saving = true
  try {
    await createReconciliationIgnoreRule({
      finding_type: form.finding_type,
      target_type: form.target_type,
      target_id: form.target_id,
      site_id: form.site_id,
      tenant_id: form.tenant_id,
      reason: form.reason,
    })
    ElMessage.success('忽略规则已创建')
    ruleDialog.visible = false
    await Promise.all([loadRules(), loadFindings()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建忽略规则失败'))
  } finally {
    ruleDialog.saving = false
  }
}

async function toggleRule(row) {
  const next = row.status === 'active' ? 'disabled' : 'active'
  try {
    await updateReconciliationIgnoreRule(row.id, { status: next })
    ElMessage.success(next === 'active' ? '规则已启用' : '规则已停用')
    await Promise.all([loadRules(), loadFindings()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '更新忽略规则失败'))
  }
}

async function removeRule(row) {
  try {
    await ElMessageBox.confirm('删除该忽略规则？已忽略的发现不会自动恢复。', '删除规则', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteReconciliationIgnoreRule(row.id)
    ElMessage.success('忽略规则已删除')
    await Promise.all([loadRules(), loadFindings()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除忽略规则失败'))
  }
}

function suggestedActionType(row) {
  if (row.finding_type === 'undocumented_endpoint') return 'register_ip'
  if (row.finding_type === 'stale_ip_address') return 'update_ip_metadata'
  return 'update_ip_metadata'
}

async function applyAction(row, actionType) {
  try {
    const data = await requestReconciliationAction(row.id, { action_type: actionType })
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
    await Promise.all([loadFindings(), loadActions(), loadRules()])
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

function ignoreFindingRule(row) {
  applyAction(row, 'ignore_rule')
}

async function materialize() {
  materializing.value = true
  try {
    const data = await materializeReconciliation()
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
  await Promise.all([loadRuns(), loadFindings(), loadActions(), loadRules()])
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

.netops-rule-tag {
  display: inline-flex;
  width: fit-content;
  padding: 0 6px;
  border-radius: 4px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 18px;
}
</style>