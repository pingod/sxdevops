<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Document /></el-icon></span>
          <h2>脚本库</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.total }}</div>
        <div class="stat-label">脚本总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ statusCount('released') }}</div>
        <div class="stat-label">已发布</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--warning': statusCount('pending_audit') > 0 }">
        <div class="stat-value">{{ statusCount('pending_audit') }}</div>
        <div class="stat-label">待审批</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ statusCount('draft') + statusCount('rejected') }}</div>
        <div class="stat-label">草稿 / 驳回</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">脚本目录</span>
          <span class="toolbar-desc">脚本必须先保存草稿并提交独立审批；已发布版本不可修改，请以新标识提交新版本。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="reload">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openCreate">新建脚本</el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.q" clearable placeholder="搜索名称 / ID / 描述" style="width: 240px" @keyup.enter="applyFilters" />
          <el-select v-model="filters.platform" clearable placeholder="平台" style="width: 140px">
            <el-option v-for="item in platformOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-select v-model="filters.status" clearable placeholder="状态" style="width: 130px">
            <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-select v-model="filters.script_type" clearable placeholder="类型" style="width: 130px">
            <el-option v-for="item in typeOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-button type="primary" @click="applyFilters">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="scripts" stripe @row-click="openDetail">
        <el-table-column label="脚本" min-width="240">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.name || '-' }}</span>
              <span class="netops-device-sub">{{ row.id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="平台" width="130">
          <template #default="{ row }">{{ row.platform || '-' }}</template>
        </el-table-column>
        <el-table-column label="类型" width="110">
          <template #default="{ row }">{{ row.script_type_label || row.script_type || '-' }}</template>
        </el-table-column>
        <el-table-column label="分类" width="110">
          <template #default="{ row }">{{ row.category || '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTagType(row.status)">{{ row.status_label || row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="风险" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="riskTagType(row.risk_level)" effect="plain">{{ riskLabel(row.risk_level) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="提交 / 审批" min-width="180">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span>{{ row.submitter_name || row.author || '-' }}</span>
              <span class="netops-device-sub">{{ row.approver_username || '未指定审批人' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="240" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openDetail(row)">详情</el-button>
            <el-button v-if="canExecute && row.status === 'released'" link type="success" size="small" @click.stop="openRun(row)">执行</el-button>
            <el-button v-if="canManage && ['draft', 'rejected'].includes(row.status)" link type="primary" size="small" @click.stop="openEdit(row)">编辑</el-button>
            <el-button v-if="canApprove && row.status === 'pending_audit'" link type="warning" size="small" @click.stop="openReview(row)">审批</el-button>
            <el-button v-if="canManage && row.status !== 'released'" link type="danger" size="small" @click.stop="removeScript(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无脚本" :image-size="80" /></template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination v-model:current-page="filters.page" v-model:page-size="filters.page_size" :total="total" :page-sizes="[10, 20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="load" @size-change="applyFilters" />
      </div>
    </div>

    <el-drawer v-model="detail.visible" :title="`脚本详情 · ${detail.script?.name || ''}`" size="70%">
      <div v-loading="detail.loading">
        <template v-if="detail.script">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="标识">{{ detail.script.id }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag size="small" :type="statusTagType(detail.script.status)">{{ detail.script.status_label || detail.script.status }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="风险">
              <el-tag size="small" :type="riskTagType(detail.script.risk_level)" effect="plain">{{ riskLabel(detail.script.risk_level) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="平台">{{ detail.script.platform || '-' }}</el-descriptions-item>
            <el-descriptions-item label="类型">{{ detail.script.script_type_label || detail.script.script_type }}</el-descriptions-item>
            <el-descriptions-item label="分类">{{ detail.script.category || '-' }}</el-descriptions-item>
            <el-descriptions-item label="版本">{{ detail.script.version || '-' }}</el-descriptions-item>
            <el-descriptions-item label="提交人">{{ detail.script.submitter_name || detail.script.author || '-' }}</el-descriptions-item>
            <el-descriptions-item label="审批人">{{ detail.script.approver_username || '-' }}</el-descriptions-item>
            <el-descriptions-item label="创建时间">{{ formatTime(detail.script.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="更新时间">{{ formatTime(detail.script.updated_at) }}</el-descriptions-item>
            <el-descriptions-item label="内容摘要">{{ detail.script.content_sha256 ? `${detail.script.content_sha256.slice(0, 16)}…` : '-' }}</el-descriptions-item>
          </el-descriptions>

          <el-alert
            v-if="detail.script.status === 'rejected' && detail.script.rejected_reason"
            class="script-alert"
            type="error"
            :closable="false"
            :title="`驳回原因：${detail.script.rejected_reason}`"
          />
          <el-alert
            v-if="detail.script.risk_findings?.length"
            class="script-alert"
            :type="detail.script.risk_level === 'high' ? 'error' : 'warning'"
            :closable="false"
            title="风险提示"
          >
            <div v-for="finding in detail.script.risk_findings" :key="finding">{{ finding }}</div>
          </el-alert>

          <div class="netops-drawer-section-title">脚本内容</div>
          <pre class="script-content">{{ detail.script.content || '（空）' }}</pre>

          <div v-if="detail.script.status === 'released' && canExecute" class="workbench-card-actions script-drawer-actions">
            <el-button type="success" @click="openRun(detail.script)">执行脚本</el-button>
          </div>

          <div v-if="detail.script.status === 'pending_audit' && canApprove" class="workbench-card-actions script-drawer-actions">
            <el-button v-if="canManage" @click="openEdit(detail.script)">编辑草稿</el-button>
            <el-button type="success" @click="openReview(detail.script)">审批</el-button>
          </div>
        </template>
      </div>
    </el-drawer>

    <el-dialog v-model="editor.visible" :title="editor.mode === 'create' ? '新建脚本' : `编辑脚本 · ${editor.form.id}`" width="820px" destroy-on-close>
      <el-form label-width="96px" size="small">
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="标识">
              <el-input v-model="editor.form.id" :disabled="editor.mode === 'edit'" placeholder="英文、数字、下划线或短横线" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="名称">
              <el-input v-model="editor.form.name" placeholder="脚本名称" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="平台">
              <el-input v-model="editor.form.platform" placeholder="如 cisco_ios / linux" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="类型">
              <el-select v-model="editor.form.script_type" style="width: 100%">
                <el-option v-for="item in typeOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="分类">
              <el-input v-model="editor.form.category" placeholder="custom / inspection / system" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="版本">
              <el-input v-model="editor.form.version" placeholder="v1.0.0" />
            </el-form-item>
          </el-col>
          <el-col :span="16">
            <el-form-item label="审批人">
              <el-select v-model="editor.form.approver_username" clearable filterable placeholder="提交审批时必选" style="width: 100%">
                <el-option v-for="item in approvers" :key="item.id" :label="item.username" :value="item.username" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="24">
            <el-form-item label="描述">
              <el-input v-model="editor.form.description" placeholder="用途与执行前置条件" />
            </el-form-item>
          </el-col>
          <el-col :span="24">
            <el-form-item label="内容">
              <el-input v-model="editor.form.content" type="textarea" :rows="16" class="script-editor" placeholder="脚本正文" />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>

      <el-alert v-if="editor.validation" class="script-alert" :type="editor.validation.valid ? 'success' : 'error'" :closable="false" title="校验结果">
        <div>语法错误：{{ editor.validation.syntax_errors.length ? editor.validation.syntax_errors.join('；') : '无' }}</div>
        <div v-if="editor.validation.syntax_warnings.length">提示：{{ editor.validation.syntax_warnings.join('；') }}</div>
        <div>风险等级：{{ riskLabel(editor.validation.risk_level) }}</div>
        <div v-if="editor.validation.risk_findings.length">风险项：{{ editor.validation.risk_findings.join('；') }}</div>
      </el-alert>

      <template #footer>
        <el-button @click="editor.visible = false">取消</el-button>
        <el-button :loading="editor.checking" @click="checkContent">校验内容</el-button>
        <el-button :loading="editor.saving" @click="saveScript('draft')">保存草稿</el-button>
        <el-button type="primary" :loading="editor.saving" @click="saveScript('pending_audit')">提交审批</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="review.visible" :title="`审批脚本 · ${review.script?.name || ''}`" width="520px">
      <div class="review-meta">
        <span>提交人：{{ review.script?.submitter_name || '-' }}</span>
        <span>审批人：{{ review.script?.approver_username || '-' }}</span>
      </div>
      <el-input v-model="review.reason" type="textarea" :rows="4" placeholder="驳回时必须填写原因，批准可选填" />
      <template #footer>
        <el-button @click="review.visible = false">取消</el-button>
        <el-button type="danger" :loading="review.saving" @click="submitReview('reject')">驳回</el-button>
        <el-button type="success" :loading="review.saving" @click="submitReview('approve')">批准</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="run.visible" :title="`执行脚本 · ${run.script?.name || ''}`" width="600px" destroy-on-close>
      <el-form label-width="96px" size="small">
        <el-form-item label="脚本">
          <div class="script-binding-hint">
            <span>{{ run.script?.name || '-' }} · {{ run.script?.platform || '通用平台' }} · {{ run.script?.script_type_label || run.script?.script_type }}</span>
            <span class="script-binding-sub">{{ run.script?.content_sha256 ? `绑定版本 ${run.script.content_sha256.slice(0, 16)}…` : '' }}</span>
          </div>
        </el-form-item>
        <el-form-item label="作业名称">
          <el-input v-model="run.form.task_name" maxlength="120" placeholder="留空则使用脚本名称" />
        </el-form-item>
        <el-form-item label="目标设备">
          <el-select
            v-model="run.form.targets"
            multiple
            filterable
            remote
            reserve-keyword
            collapse-tags
            collapse-tags-tooltip
            :remote-method="searchRunDevices"
            :loading="runDeviceLoading"
            style="width: 100%"
            placeholder="搜索平台兼容的设备"
          >
            <el-option
              v-for="item in runDevices"
              :key="item.id"
              :label="`${item.hostname || item.name || item.ip_address || item.id} · ${item.platform || '-'}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="并发目标">
          <el-input-number v-model="run.form.concurrency_limit" :min="1" :max="50" />
        </el-form-item>
        <el-form-item v-if="run.script?.script_type === 'cli'" label="下发配置">
          <el-switch v-model="run.form.is_config" />
          <span class="script-binding-hint-inline">开启后按配置模式下发（需设备支持配置会话）</span>
        </el-form-item>
      </el-form>
      <el-alert
        class="script-alert"
        type="info"
        :closable="false"
        title="执行说明"
      >
        <div>脚本执行会创建作业并进入作业中心，按设备的并发与站点/厂商限制排队执行，逐目标输出实时回传。</div>
      </el-alert>
      <template #footer>
        <el-button @click="run.visible = false">取消</el-button>
        <el-button type="primary" :loading="run.saving" @click="submitRun">创建并执行</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Document, RefreshRight } from '@element-plus/icons-vue'
import {
  createAutomationJob,
  createAutomationScript,
  deleteAutomationScript,
  getAutomationScript,
  getAutomationScriptSummary,
  listAutomationScriptApprovers,
  listAutomationScripts,
  listDevices,
  reviewAutomationScript,
  updateAutomationScript,
  validateAutomationScript,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const router = useRouter()
const canManage = computed(() => authStore.hasPermission('netops.script.manage'))
const canApprove = computed(() => authStore.hasPermission('netops.script.approve'))
const canExecute = computed(() => authStore.hasPermission('netops.job.manage'))

const statusOptions = [
  { value: 'draft', label: '草稿' },
  { value: 'pending_audit', label: '待审批' },
  { value: 'released', label: '已发布' },
  { value: 'rejected', label: '已驳回' },
]
const typeOptions = [
  { value: 'shell', label: 'Shell' },
  { value: 'python', label: 'Python' },
  { value: 'cli', label: 'CLI 命令集' },
]
const platformOptions = [
  { value: 'linux', label: 'Linux' },
  { value: 'cisco', label: 'Cisco' },
  { value: 'huawei', label: 'Huawei' },
  { value: 'h3c', label: 'H3C' },
  { value: 'juniper', label: 'Juniper' },
  { value: 'arista', label: 'Arista' },
  { value: 'ruijie', label: 'Ruijie' },
]

const loading = ref(false)
const scripts = ref([])
const total = ref(0)
const summary = reactive({ total: 0, by_status: {} })
const filters = reactive({ q: '', platform: '', status: '', script_type: '', page: 1, page_size: 20 })

const detail = reactive({ visible: false, loading: false, script: null })
const approvers = ref([])
const editor = reactive({
  visible: false,
  mode: 'create',
  saving: false,
  checking: false,
  validation: null,
  form: emptyForm(),
})
const review = reactive({ visible: false, saving: false, script: null, reason: '' })
const run = reactive({
  visible: false,
  saving: false,
  script: null,
  form: emptyRunForm(),
})
const runDevices = ref([])
const runDeviceLoading = ref(false)
const runDeviceCache = new Map()

function emptyRunForm() {
  return { task_name: '', targets: [], is_config: false, concurrency_limit: 5 }
}

function emptyForm() {
  return {
    id: '',
    name: '',
    platform: '',
    script_type: 'shell',
    category: 'custom',
    version: 'v1.0.0',
    description: '',
    approver_username: '',
    content: '',
  }
}

function statusCount(status) {
  return Number(summary.by_status?.[status] || 0)
}

function statusTagType(value) {
  if (value === 'released') return 'success'
  if (value === 'pending_audit') return 'warning'
  if (value === 'rejected') return 'danger'
  return 'info'
}

function riskTagType(value) {
  if (value === 'high') return 'danger'
  if (value === 'medium') return 'warning'
  return 'success'
}

function riskLabel(value) {
  if (value === 'high') return '高'
  if (value === 'medium') return '中'
  if (value === 'low') return '低'
  return value || '-'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

async function load() {
  loading.value = true
  try {
    const params = { ...filters }
    if (!params.q) delete params.q
    if (!params.platform) delete params.platform
    if (!params.status) delete params.status
    if (!params.script_type) delete params.script_type
    const [data, stats] = await Promise.all([
      listAutomationScripts(params),
      getAutomationScriptSummary(),
    ])
    scripts.value = data?.items || []
    total.value = data?.total || 0
    summary.total = stats?.total || 0
    summary.by_status = stats?.by_status || {}
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载脚本失败'))
  } finally {
    loading.value = false
  }
}

function reload() {
  load()
}

function applyFilters() {
  filters.page = 1
  load()
}

async function loadApprovers() {
  if (approvers.value.length) return
  try {
    const data = await listAutomationScriptApprovers()
    approvers.value = data?.items || []
  } catch {
    approvers.value = []
  }
}

async function openDetail(row) {
  detail.visible = true
  detail.loading = true
  detail.script = null
  try {
    detail.script = await getAutomationScript(row.id)
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载脚本详情失败'))
  } finally {
    detail.loading = false
  }
}

function openCreate() {
  editor.mode = 'create'
  editor.form = emptyForm()
  editor.validation = null
  editor.visible = true
  loadApprovers()
}

async function openEdit(row) {
  try {
    const data = await getAutomationScript(row.id)
    editor.mode = 'edit'
    editor.form = {
      id: data.id,
      name: data.name || '',
      platform: data.platform || '',
      script_type: data.script_type || 'shell',
      category: data.category || 'custom',
      version: data.version || 'v1.0.0',
      description: data.description || '',
      approver_username: data.approver_username || '',
      content: data.content || '',
    }
    editor.validation = null
    editor.visible = true
    detail.visible = false
    loadApprovers()
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载脚本失败'))
  }
}

async function checkContent() {
  if (!editor.form.content.trim()) {
    ElMessage.warning('请填写脚本内容')
    return false
  }
  editor.checking = true
  try {
    editor.validation = await validateAutomationScript({
      content: editor.form.content,
      script_type: editor.form.script_type,
    })
    if (!editor.validation.valid) {
      ElMessage.warning('校验未通过，请查看错误信息')
    }
    return editor.validation.valid
  } catch (error) {
    ElMessage.error(errorMessage(error, '校验脚本失败'))
    return false
  } finally {
    editor.checking = false
  }
}

async function saveScript(status) {
  const form = editor.form
  if (!form.id.trim()) {
    ElMessage.warning('请填写脚本标识')
    return
  }
  if (!form.name.trim()) {
    ElMessage.warning('请填写脚本名称')
    return
  }
  if (status === 'pending_audit' && !form.approver_username) {
    ElMessage.warning('提交审批前请选择审批人')
    return
  }
  if (status === 'pending_audit') {
    const ok = await checkContent()
    if (!ok) return
  }
  editor.saving = true
  try {
    const payload = {
      name: form.name.trim(),
      platform: form.platform.trim(),
      script_type: form.script_type,
      category: form.category.trim() || 'custom',
      version: form.version.trim() || 'v1.0.0',
      description: form.description.trim(),
      approver_username: form.approver_username,
      content: form.content,
      status,
    }
    if (editor.mode === 'create') {
      await createAutomationScript({ ...payload, id: form.id.trim() })
    } else {
      await updateAutomationScript(form.id, payload)
    }
    ElMessage.success(status === 'pending_audit' ? '已提交审批' : '草稿已保存')
    editor.visible = false
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存脚本失败'))
  } finally {
    editor.saving = false
  }
}

function openReview(row) {
  review.script = row
  review.reason = ''
  review.visible = true
  detail.visible = false
}

async function submitReview(action) {
  if (!review.script) return
  if (action === 'reject' && !review.reason.trim()) {
    ElMessage.warning('驳回必须填写原因')
    return
  }
  review.saving = true
  try {
    await reviewAutomationScript(review.script.id, { action, reason: review.reason.trim() })
    ElMessage.success(action === 'approve' ? '脚本已批准发布' : '脚本已驳回')
    review.visible = false
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '审批脚本失败'))
  } finally {
    review.saving = false
  }
}

async function removeScript(row) {
  try {
    await ElMessageBox.confirm(`确认删除脚本「${row.name || row.id}」？该操作不可恢复。`, '删除脚本', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteAutomationScript(row.id)
    ElMessage.success('脚本已删除')
    if (detail.script?.id === row.id) detail.visible = false
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除脚本失败'))
  }
}

function openRun(row) {
  detail.visible = false
  run.script = row
  run.form = emptyRunForm()
  run.form.task_name = `${row.name || row.id} · 执行`
  run.visible = true
  loadRunDevices()
}

async function loadRunDevices(search = '') {
  runDeviceLoading.value = true
  try {
    const params = { page: 1, page_size: 50 }
    if (search) params.search = search
    const data = await listDevices(params)
    const items = data?.items || []
    items.forEach((item) => runDeviceCache.set(item.id, item))
    const selected = (run.form.targets || []).map((id) => runDeviceCache.get(id)).filter(Boolean)
    const selectedIds = new Set(selected.map((item) => item.id))
    runDevices.value = [...selected, ...items.filter((item) => !selectedIds.has(item.id))]
  } catch {
    if (!search) runDevices.value = []
  } finally {
    runDeviceLoading.value = false
  }
}

function searchRunDevices(keyword) {
  loadRunDevices(String(keyword || '').trim())
}

async function submitRun() {
  const script = run.script
  if (!script) return
  if (!run.form.targets.length) {
    ElMessage.warning('请选择执行目标设备')
    return
  }
  run.saving = true
  try {
    const payload = await createAutomationJob({
      task_name: String(run.form.task_name || '').trim() || `${script.name || script.id} · 执行`,
      job_type: 'script_run',
      targets: run.form.targets,
      script_id: script.id,
      is_config: script.script_type === 'cli' ? !!run.form.is_config : false,
      concurrency_limit: Number(run.form.concurrency_limit) || 5,
    })
    ElMessage.success(`脚本作业已创建：${payload?.id || ''}`)
    run.visible = false
    router.push('/netops/jobs')
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建脚本作业失败'))
  } finally {
    run.saving = false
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
.script-alert {
  margin-top: 14px;
}
.script-content {
  margin: 0;
  padding: 16px;
  max-height: 420px;
  overflow: auto;
  border-radius: 10px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-primary);
  font-family: 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
}
.script-editor :deep(textarea) {
  font-family: 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace;
  font-size: 12px;
  line-height: 1.6;
}
.script-drawer-actions {
  margin-top: 18px;
  justify-content: flex-end;
}
.review-meta {
  display: flex;
  gap: 24px;
  margin-bottom: 12px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
.script-binding-hint {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 13px;
  color: var(--el-text-color-primary);
}
.script-binding-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.script-binding-hint-inline {
  margin-left: 10px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>