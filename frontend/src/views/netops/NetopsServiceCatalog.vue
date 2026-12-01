<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Files /></el-icon></span>
          <h2>服务目录</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ catalog.length }}</div>
        <div class="stat-label">服务目录项</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ approvalCount }}</div>
        <div class="stat-label">需要审批</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ summary.service_request }}</div>
        <div class="stat-label">服务申请总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ pageActive }}</div>
        <div class="stat-label">进行中申请</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">服务目录与服务申请</span>
          <span class="toolbar-desc">服务目录版本发布后即可提交申请；需要审批的目录项先由审批责任组处理。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.catalog || loading.requests" @click="reloadActive">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openCreateCatalog">新建服务项目</el-button>
        </div>
      </div>

      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane label="服务目录" name="catalog">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-checkbox v-model="includeInactive" @change="loadCatalog">显示停用目录</el-checkbox>
              <span class="netops-catalog-hint">停用后不再允许新申请，历史申请不受影响。</span>
            </div>
          </div>
          <el-table v-loading="loading.catalog" :data="catalog" stripe>
            <el-table-column label="服务" min-width="240">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ row.key }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="版本" width="80">
              <template #default="{ row }">v{{ row.current_version }}</template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.active ? 'success' : 'info'">{{ row.active ? '启用' : '停用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="审批" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.requires_approval ? 'warning' : 'info'">{{ row.requires_approval ? '需审批' : '直接受理' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="履约 / 审批组" min-width="180">
              <template #default="{ row }">
                <span>{{ row.assignment_group_name || '未指定履约组' }}</span>
                <span class="netops-device-sub">{{ row.approval_group_name || '无审批组' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="申请字段" width="100">
              <template #default="{ row }">{{ (row.request_schema?.fields || []).length }} 项</template>
            </el-table-column>
            <el-table-column label="操作" width="260" fixed="right">
              <template #default="{ row }">
                <el-button v-if="row.active" link type="primary" size="small" @click="openRequestDialog(row)">申请</el-button>
                <el-button v-if="canManage" link type="primary" size="small" @click="openPublishDialog(row)">发布版本</el-button>
                <el-button v-if="canManage" link :type="row.active ? 'warning' : 'success'" size="small" @click="toggleCatalogItem(row)">
                  {{ row.active ? '停用' : '启用' }}
                </el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeCatalogItem(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无服务目录项" :image-size="80" /></template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="服务申请" name="requests">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="requestFilters.search" clearable placeholder="搜索申请号 / 标题 / 申请人" style="width: 260px" @keyup.enter="resetRequests" />
              <el-select v-model="requestFilters.status" clearable placeholder="状态" style="width: 150px">
                <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-checkbox v-model="requestFilters.my_todo">我的待办</el-checkbox>
              <el-button type="primary" @click="resetRequests">查询</el-button>
            </div>
          </div>
          <el-table v-loading="loading.requests" :data="requests.items" stripe @row-click="openRequestDetail">
            <el-table-column label="申请" min-width="260">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.title }}</span>
                  <span class="netops-device-sub">{{ row.request_number || row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="130">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="优先级" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="priorityTagType(row.priority)">{{ row.priority || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="requester_username" label="申请人" min-width="120" />
            <el-table-column label="责任组 / 处理人" min-width="170">
              <template #default="{ row }">
                <span>{{ row.assignment_group_name || '未指派' }}</span>
                <span class="netops-device-sub">{{ row.assignee_username || '' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="更新时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无服务申请" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="requestFilters.page" v-model:page-size="requestFilters.page_size" :total="requests.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadRequests" @size-change="resetRequests" />
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="detail.visible" :title="`申请详情 · ${detail.request?.request_number || ''}`" size="62%">
      <div v-loading="detail.loading">
        <template v-if="detail.request">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="申请标题">{{ detail.request.title }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag size="small" :type="statusTagType(detail.request.status)">{{ statusLabel(detail.request.status) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="优先级">{{ detail.request.priority || '-' }}</el-descriptions-item>
            <el-descriptions-item label="申请人">{{ detail.request.requester_username || '-' }}</el-descriptions-item>
            <el-descriptions-item label="责任组">{{ detail.request.assignment_group_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="处理人">{{ detail.request.assignee_username || '未指派' }}</el-descriptions-item>
            <el-descriptions-item label="创建时间">{{ formatTime(detail.request.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="更新时间">{{ formatTime(detail.request.updated_at) }}</el-descriptions-item>
            <el-descriptions-item label="下一步">{{ detail.request.next_step || '-' }}</el-descriptions-item>
          </el-descriptions>

          <div class="netops-drawer-section-title">申请内容</div>
          <el-descriptions v-if="detailFields.length" :column="2" border size="small">
            <el-descriptions-item v-for="item in detailFields" :key="item.key" :label="item.label">{{ item.value }}</el-descriptions-item>
          </el-descriptions>
          <el-empty v-else description="没有填写申请内容" :image-size="60" />

          <div class="netops-drawer-section-title">SLA</div>
          <el-table v-if="detail.sla?.clocks?.length" :data="detail.sla.clocks" size="small" stripe>
            <el-table-column label="计时" width="110">
              <template #default="{ row }">{{ slaKindLabel(row.kind) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.configured ? (row.status === 'completed' ? 'success' : 'warning') : 'info'">{{ slaStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="剩余" width="120">
              <template #default="{ row }">{{ row.remaining_seconds == null ? '-' : formatMinutes(row.remaining_seconds) }}</template>
            </el-table-column>
            <el-table-column label="截止时间" min-width="180">
              <template #default="{ row }">{{ formatTime(row.deadline_at) }}</template>
            </el-table-column>
          </el-table>
          <el-empty v-else description="未配置 SLA 计时" :image-size="60" />

          <template v-if="detail.request.allowed_actions?.length">
            <div class="netops-drawer-section-title">可执行操作</div>
            <div class="netops-ticket-actions">
              <el-button v-for="actionName in detail.request.allowed_actions" :key="actionName" size="small" @click="openAction(actionName)">
                {{ actionLabel(actionName) }}
              </el-button>
            </div>
          </template>

          <div class="netops-drawer-section-title">流转记录</div>
          <el-timeline v-if="detail.events.length">
            <el-timeline-item v-for="event in detail.events" :key="event.id" :timestamp="formatTime(event.created_at)">
              <span>{{ actionLabel(event.event_type) }}</span>
              <span class="netops-ticket-event-actor">{{ event.actor_username || 'system' }}</span>
              <div v-if="event.summary" class="netops-device-sub">{{ event.summary }}</div>
            </el-timeline-item>
          </el-timeline>
          <el-empty v-else description="暂无流转记录" :image-size="60" />

          <template v-if="detail.linkedOrders.length">
            <div class="netops-drawer-section-title">关联变更单</div>
            <el-table :data="detail.linkedOrders" size="small" stripe>
              <el-table-column prop="order_number" label="变更单号" min-width="150" />
              <el-table-column prop="title" label="标题" min-width="200" />
              <el-table-column prop="status" label="状态" width="110" />
            </el-table>
          </template>
        </template>
        <el-empty v-else description="未加载到申请详情" :image-size="70" />
      </div>
    </el-drawer>

    <el-dialog v-model="createDialog.visible" title="新建服务目录项" width="520px">
      <el-form label-width="100px">
        <el-form-item label="标识 key">
          <el-input v-model="createDialog.form.key" placeholder="如 vlan_open，字母开头，仅字母数字下划线" />
        </el-form-item>
        <el-form-item label="名称">
          <el-input v-model="createDialog.form.name" placeholder="如 VLAN 开通" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="createDialog.form.description" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="createDialog.saving" @click="submitCreateCatalog">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="publishDialog.visible" :title="`发布服务目录版本 · ${publishDialog.item?.name || ''}`" width="680px">
      <el-form label-width="120px">
        <el-form-item label="需要审批">
          <el-switch v-model="publishDialog.form.requires_approval" />
        </el-form-item>
        <el-form-item label="履约责任组">
          <el-select v-model="publishDialog.form.assignment_group_id" clearable placeholder="选择履约责任组" style="width: 100%">
            <el-option v-for="group in groups" :key="group.id" :label="group.name" :value="group.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="publishDialog.form.requires_approval" label="审批责任组">
          <el-select v-model="publishDialog.form.approval_group_id" clearable placeholder="选择审批责任组" style="width: 100%">
            <el-option v-for="group in groups" :key="group.id" :label="group.name" :value="group.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="SLA 策略">
          <el-select v-model="publishDialog.form.sla_policy_version_id" clearable placeholder="选择 SLA 策略版本" style="width: 100%">
            <el-option v-for="policy in slaPolicies" :key="policy.version_id" :label="`${policy.name} v${policy.version} · ${policy.priority}`" :value="policy.version_id" />
          </el-select>
        </el-form-item>
        <el-form-item label="申请字段">
          <el-input v-model="publishDialog.form.request_schema_text" type="textarea" :rows="6" placeholder='{"fields":[{"key":"vlan_id","label":"VLAN ID","type":"number","required":true}]}' />
          <div class="netops-form-hint">JSON 对象，fields[].type 支持 text / textarea / number / select / boolean。</div>
        </el-form-item>
        <el-form-item label="履约说明">
          <el-input v-model="publishDialog.form.fulfillment_instructions" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="验收标准">
          <el-input v-model="publishDialog.form.acceptance_criteria" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="publishDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="publishDialog.saving" @click="submitPublish">发布</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="requestDialog.visible" :title="`提交申请 · ${requestDialog.item?.name || ''}`" width="620px">
      <el-form label-width="110px">
        <el-form-item label="申请标题">
          <el-input v-model="requestDialog.form.title" placeholder="简要描述本次申请" />
        </el-form-item>
        <el-form-item v-for="field in requestDialog.fields" :key="field.key" :label="field.label" :required="field.required">
          <el-input v-if="['text', 'textarea'].includes(field.type)" v-model="requestDialog.form.details[field.key]" :type="field.type" :rows="field.type === 'textarea' ? 2 : undefined" />
          <el-input-number v-else-if="field.type === 'number'" v-model="requestDialog.form.details[field.key]" :controls="false" style="width: 100%" />
          <el-switch v-else-if="field.type === 'boolean'" v-model="requestDialog.form.details[field.key]" />
          <el-select v-else-if="field.type === 'select'" v-model="requestDialog.form.details[field.key]" clearable placeholder="请选择" style="width: 100%">
            <el-option v-for="option in field.options || []" :key="option" :label="option" :value="option" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="requestDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="requestDialog.saving" @click="submitRequest">提交</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="actionDialog.visible" :title="`申请操作 · ${actionLabel(actionDialog.action)}`" width="520px">
      <el-form label-width="110px">
        <el-form-item v-if="['assign', 'claim', 'start'].includes(actionDialog.action)" label="责任组">
          <el-select v-model="actionDialog.form.assignment_group_id" clearable placeholder="选择责任组" style="width: 100%">
            <el-option v-for="group in groups" :key="group.id" :label="group.name" :value="group.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="['assign', 'claim'].includes(actionDialog.action)" label="处理人 ID">
          <el-input v-model="actionDialog.form.assignee_id" placeholder="网络运维用户 ID，如 sx-zhangsan" />
        </el-form-item>
        <el-form-item v-if="actionDialog.action === 'link_change_order'" label="变更单号">
          <el-input v-model="actionDialog.form.change_order_number" placeholder="填写要关联的变更单编号" />
        </el-form-item>
        <el-form-item v-if="['deliver'].includes(actionDialog.action)" label="交付说明">
          <el-input v-model="actionDialog.form.summary" type="textarea" :rows="3" placeholder="填写交付内容与验证结果" />
        </el-form-item>
        <el-form-item v-if="['reject', 'return', 'cancel'].includes(actionDialog.action)" label="原因">
          <el-input v-model="actionDialog.form.reason" type="textarea" :rows="2" placeholder="填写原因" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="actionDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="actionDialog.saving" @click="submitAction">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Files, RefreshRight } from '@element-plus/icons-vue'
import {
  activateServiceCatalogItem,
  createServiceCatalogItem,
  createServiceRequest,
  deactivateServiceCatalogItem,
  deleteServiceCatalogItem,
  getServiceRequest,
  getTicketSummary,
  listServiceCatalog,
  listServiceRequests,
  listTicketAssignmentGroups,
  listTicketSlaPolicies,
  performServiceRequestAction,
  publishServiceCatalogVersion,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.service.manage'))
const canRequest = computed(
  () => authStore.hasPermission('netops.service.request') || canManage.value
)

const statusOptions = [
  { value: 'pending_approval', label: '待审批' },
  { value: 'accepted', label: '已受理' },
  { value: 'in_progress', label: '办理中' },
  { value: 'waiting_external', label: '等待外部' },
  { value: 'pending_confirmation', label: '待确认' },
  { value: 'completed', label: '已完成' },
  { value: 'rejected', label: '已拒绝' },
  { value: 'cancelled', label: '已取消' },
]
const statusLabels = Object.fromEntries(statusOptions.map((item) => [item.value, item.label]))
const actionLabels = {
  approve: '审批通过',
  reject: '审批拒绝',
  assign: '指派',
  claim: '认领',
  acknowledge: '响应申请',
  start: '开始办理',
  wait_external: '等待外部资源',
  resume: '恢复办理',
  deliver: '提交交付',
  confirm_complete: '确认完成',
  return: '退回补充',
  cancel: '取消申请',
  link_change_order: '关联变更单',
  created: '创建申请',
  submitted: '提交申请',
  accepted: '受理',
  delivered: '提交交付',
}
const activeStatuses = ['pending_approval', 'accepted', 'in_progress', 'waiting_external', 'pending_confirmation']

const activeTab = ref('catalog')
const loading = reactive({ catalog: false, requests: false })
const summary = reactive({ service_request: 0 })
const catalog = ref([])
const includeInactive = ref(false)
const groups = ref([])
const slaPolicies = ref([])
const requestFilters = reactive({ search: '', status: '', my_todo: false, page: 1, page_size: 20 })
const requests = reactive({ items: [], total: 0 })

const detail = reactive({ visible: false, loading: false, request: null, events: [], linkedOrders: [], sla: null })
const createDialog = reactive({ visible: false, saving: false, form: { key: '', name: '', description: '' } })
const publishDialog = reactive({ visible: false, saving: false, item: null, form: {} })
const requestDialog = reactive({ visible: false, saving: false, item: null, fields: [], form: { title: '', details: {} } })
const actionDialog = reactive({ visible: false, saving: false, action: '', form: {} })

const approvalCount = computed(() => catalog.value.filter((item) => item.requires_approval).length)
const pageActive = computed(() => requests.value.items.filter((item) => activeStatuses.includes(item.status)).length)
const detailFields = computed(() => {
  const fields = detail.request?.catalog_snapshot?.request_schema?.fields || []
  const details = detail.request?.details || {}
  if (!fields.length) {
    return Object.entries(details).map(([key, value]) => ({ key, label: key, value: String(value) }))
  }
  return fields
    .filter((field) => details[field.key] !== undefined && details[field.key] !== '')
    .map((field) => ({ key: field.key, label: field.label, value: String(details[field.key]) }))
})

function statusLabel(value) {
  return statusLabels[value] || value || '-'
}
function statusTagType(value) {
  if (value === 'completed') return 'success'
  if (['cancelled', 'rejected'].includes(value)) return 'info'
  if (['pending_approval', 'pending_confirmation', 'waiting_external'].includes(value)) return 'warning'
  return 'primary'
}
function priorityTagType(value) {
  const text = String(value || '').toUpperCase()
  if (text.startsWith('P1')) return 'danger'
  if (text.startsWith('P2')) return 'warning'
  return 'info'
}
function actionLabel(value) {
  return actionLabels[value] || value || '-'
}
function slaKindLabel(value) {
  if (value === 'response') return '响应时限'
  if (value === 'fulfillment') return '履约时限'
  return value || '-'
}
function slaStatusLabel(value) {
  const labels = { running: '计时中', paused: '已暂停', completed: '已完成', breached: '已超时', not_configured: '未配置' }
  return labels[value] || value || '-'
}
function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function formatMinutes(seconds) {
  const minutes = Math.round(Number(seconds || 0) / 60)
  if (minutes >= 60) {
    const hours = Math.floor(minutes / 60)
    const rest = minutes % 60
    return `${hours} 小时${rest ? ` ${rest} 分` : ''}`
  }
  return `${minutes} 分钟`
}
function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

async function loadSummary() {
  try {
    const data = await getTicketSummary()
    summary.service_request = data?.totals?.service_request || 0
  } catch {
    // 统计失败不阻塞目录与申请列表
  }
}

async function loadCatalog() {
  loading.catalog = true
  try {
    const data = await listServiceCatalog(includeInactive.value ? { include_inactive: 1 } : {})
    catalog.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载服务目录失败'))
  } finally {
    loading.catalog = false
  }
}

async function toggleCatalogItem(row) {
  try {
    await ElMessageBox.confirm(
      row.active
        ? `停用「${row.name}」后不再允许新申请，历史申请不受影响。`
        : `启用「${row.name}」后重新允许提交申请。`,
      row.active ? '停用服务目录' : '启用服务目录',
      { type: 'warning' },
    )
  } catch (error) {
    return
  }
  try {
    if (row.active) {
      await deactivateServiceCatalogItem(row.id)
    } else {
      await activateServiceCatalogItem(row.id)
    }
    ElMessage.success(row.active ? '服务目录已停用' : '服务目录已启用')
    await loadCatalog()
  } catch (error) {
    ElMessage.error(errorMessage(error, row.active ? '停用失败' : '启用失败'))
  }
}

async function removeCatalogItem(row) {
  try {
    await ElMessageBox.confirm(
      `删除「${row.name}」后不可恢复；已发布版本或已有历史申请的服务目录只能停用。`,
      '删除服务目录',
      { type: 'warning' },
    )
  } catch (error) {
    return
  }
  try {
    await deleteServiceCatalogItem(row.id)
    ElMessage.success('服务目录已删除')
    await loadCatalog()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除失败'))
  }
}

async function loadRequests() {
  loading.requests = true
  try {
    const params = { ...requestFilters }
    if (!params.search) delete params.search
    if (!params.status) delete params.status
    if (!params.my_todo) delete params.my_todo
    const data = await listServiceRequests(params)
    requests.items = data?.items || []
    requests.total = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载服务申请失败'))
  } finally {
    loading.requests = false
  }
}

async function loadGroups() {
  if (!canManage.value) return
  try {
    const data = await listTicketAssignmentGroups()
    groups.value = data?.items || []
  } catch {
    groups.value = []
  }
}

async function loadSlaPolicies() {
  if (!canManage.value) return
  try {
    const data = await listTicketSlaPolicies()
    slaPolicies.value = data?.items || []
  } catch {
    slaPolicies.value = []
  }
}

function resetRequests() {
  requestFilters.page = 1
  loadRequests()
}
function reloadActive() {
  loadSummary()
  if (activeTab.value === 'catalog') loadCatalog()
  else loadRequests()
}
function onTabChange(name) {
  if (name === 'requests' && !requests.items.length) loadRequests()
  if (name === 'catalog' && !catalog.value.length) loadCatalog()
}

function openCreateCatalog() {
  createDialog.form = { key: '', name: '', description: '' }
  createDialog.visible = true
}
async function submitCreateCatalog() {
  const form = createDialog.form
  if (!form.key.trim() || !form.name.trim()) {
    ElMessage.warning('请填写标识与名称')
    return
  }
  createDialog.saving = true
  try {
    await createServiceCatalogItem({ key: form.key.trim(), name: form.name.trim(), description: form.description })
    ElMessage.success('服务目录项已创建')
    createDialog.visible = false
    await loadCatalog()
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建服务目录项失败'))
  } finally {
    createDialog.saving = false
  }
}

function openPublishDialog(item) {
  publishDialog.item = item
  publishDialog.form = {
    requires_approval: Boolean(item.requires_approval),
    assignment_group_id: item.assignment_group_id || '',
    approval_group_id: item.approval_group_id || '',
    sla_policy_version_id: item.sla_policy_version_id || '',
    request_schema_text: JSON.stringify(item.request_schema || { fields: [] }, null, 2),
    fulfillment_instructions: item.fulfillment_instructions || '',
    acceptance_criteria: item.acceptance_criteria || '',
  }
  publishDialog.visible = true
  if (!groups.value.length) loadGroups()
  if (!slaPolicies.value.length) loadSlaPolicies()
}
async function submitPublish() {
  const form = publishDialog.form
  let schema
  try {
    schema = JSON.parse(form.request_schema_text || '{"fields":[]}')
  } catch {
    ElMessage.warning('申请字段不是合法 JSON')
    return
  }
  if (form.requires_approval && !form.approval_group_id) {
    ElMessage.warning('启用审批时必须选择审批责任组')
    return
  }
  publishDialog.saving = true
  try {
    await publishServiceCatalogVersion(publishDialog.item.id, {
      request_schema: schema,
      requires_approval: form.requires_approval,
      assignment_group_id: form.assignment_group_id,
      approval_group_id: form.approval_group_id,
      sla_policy_version_id: form.sla_policy_version_id,
      fulfillment_instructions: form.fulfillment_instructions,
      acceptance_criteria: form.acceptance_criteria,
    })
    ElMessage.success('新版本已发布')
    publishDialog.visible = false
    await loadCatalog()
  } catch (error) {
    ElMessage.error(errorMessage(error, '发布服务目录版本失败'))
  } finally {
    publishDialog.saving = false
  }
}

function openRequestDialog(item) {
  if (!canRequest.value) {
    ElMessage.warning('当前账号没有提交服务申请的权限')
    return
  }
  requestDialog.item = item
  requestDialog.fields = item.request_schema?.fields || []
  requestDialog.form = {
    title: `${item.name}申请`,
    details: Object.fromEntries(requestDialog.fields.map((field) => [field.key, field.type === 'boolean' ? false : ''])),
  }
  requestDialog.visible = true
}
async function submitRequest() {
  const form = requestDialog.form
  if (!form.title.trim()) {
    ElMessage.warning('请填写申请标题')
    return
  }
  requestDialog.saving = true
  try {
    const details = {}
    for (const field of requestDialog.fields) {
      const value = form.details[field.key]
      if (value === '' || value === undefined || value === null) {
        if (field.required) {
          ElMessage.warning(`请填写必填项：${field.label}`)
          requestDialog.saving = false
          return
        }
        continue
      }
      details[field.key] = value
    }
    await createServiceRequest({
      catalog_item_id: requestDialog.item.id,
      version: requestDialog.item.current_version,
      title: form.title.trim(),
      details,
    })
    ElMessage.success('服务申请已提交')
    requestDialog.visible = false
    activeTab.value = 'requests'
    await Promise.all([loadSummary(), loadRequests()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '提交服务申请失败'))
  } finally {
    requestDialog.saving = false
  }
}

async function openRequestDetail(row) {
  detail.visible = true
  detail.loading = true
  detail.request = null
  detail.events = []
  detail.linkedOrders = []
  detail.sla = null
  try {
    const data = await getServiceRequest(row.id)
    detail.request = data?.request || null
    detail.events = data?.events || []
    detail.linkedOrders = data?.linked_change_orders || []
    detail.sla = data?.sla || null
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载申请详情失败'))
  } finally {
    detail.loading = false
  }
}

function openAction(actionName) {
  actionDialog.action = actionName
  actionDialog.form = {
    assignment_group_id: detail.request?.assignment_group_id || '',
    assignee_id: '',
    reason: '',
    summary: '',
    change_order_number: '',
  }
  actionDialog.visible = true
  if (!groups.value.length && canManage.value) loadGroups()
}
async function submitAction() {
  const form = actionDialog.form
  if (actionDialog.action === 'link_change_order' && !form.change_order_number.trim()) {
    ElMessage.warning('请填写变更单号')
    return
  }
  actionDialog.saving = true
  try {
    await performServiceRequestAction(detail.request.id, {
      action: actionDialog.action,
      assignment_group_id: form.assignment_group_id || '',
      assignee_id: form.assignee_id || '',
      reason: form.reason || '',
      summary: form.summary || '',
      change_order_number: form.change_order_number || '',
    })
    ElMessage.success('操作已提交')
    actionDialog.visible = false
    await Promise.all([loadSummary(), loadRequests()])
    await openRequestDetail(detail.request)
  } catch (error) {
    ElMessage.error(errorMessage(error, '提交操作失败'))
  } finally {
    actionDialog.saving = false
  }
}

onMounted(() => {
  loadSummary()
  loadCatalog()
  loadGroups()
  loadSlaPolicies()
})
</script>

<style scoped>
.netops-catalog-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.netops-ticket-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.netops-ticket-event-actor {
  margin-left: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.netops-form-hint {
  margin-top: 6px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>