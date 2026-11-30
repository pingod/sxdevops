<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><DocumentChecked /></el-icon></span>
          <h2>变更工单</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.total }}</div>
        <div class="stat-label">工单总数</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--warning': summary.my_todo_count > 0 }">
        <div class="stat-value">{{ summary.my_todo_count }}</div>
        <div class="stat-label">我的待办</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ activeCount }}</div>
        <div class="stat-label">审批完成/实施中</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.group_todo_count }}</div>
        <div class="stat-label">组待办</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">网络变更</span>
          <span class="toolbar-desc">申请人不能审批自己的工单；最终审批只授予管理员。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.list" @click="reload">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openCreate">新建变更</el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.search" clearable placeholder="搜索工单号 / 标题" style="width: 220px" @keyup.enter="resetList" />
          <el-select v-model="filters.status" clearable placeholder="状态" style="width: 140px">
            <el-option v-for="(label, value) in statusLabels" :key="value" :label="label" :value="value" />
          </el-select>
          <el-select v-model="filters.priority" clearable placeholder="优先级" style="width: 120px">
            <el-option label="高" value="high" />
            <el-option label="中" value="medium" />
            <el-option label="低" value="low" />
          </el-select>
          <el-button type="primary" :loading="loading.list" @click="resetList">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading.list" :data="orders.items" stripe empty-text="没有符合条件的变更工单">
        <el-table-column label="工单" min-width="280">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.title }}</span>
              <span class="netops-device-sub">{{ row.order_number }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="类型 / 优先级" min-width="150">
          <template #default="{ row }">
            <span>{{ typeLabel(row.order_type) }}</span>
            <span class="netops-device-sub">{{ priorityLabel(row.priority) }} · 风险 {{ riskLabel(row.risk_level) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="申请人" width="130">
          <template #default="{ row }">{{ row.requester_username || '-' }}</template>
        </el-table-column>
        <el-table-column label="计划窗口" min-width="190">
          <template #default="{ row }">
            <span>{{ formatTime(row.scheduled_start) }}</span>
            <span class="netops-device-sub">{{ formatTime(row.scheduled_end) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openTransition(row)">流转</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="netops-change-pager">
        <el-pagination
          background
          layout="total, prev, pager, next"
          :total="orders.total"
          :current-page="orders.page"
          :page-size="orders.pageSize"
          @current-change="changePage"
        />
      </div>
    </div>

    <el-drawer v-model="detail.visible" size="62%" :destroy-on-close="true">
      <template #header>
        <div class="netops-drawer-title">
          <span>{{ detail.order?.title || '变更详情' }}</span>
          <el-tag v-if="detail.order" size="small" :type="statusTagType(detail.order.status)">
            {{ statusLabel(detail.order.status) }}
          </el-tag>
        </div>
      </template>
      <div v-loading="loading.detail">
        <template v-if="detail.order">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="工单号">{{ detail.order.order_number }}</el-descriptions-item>
            <el-descriptions-item label="类型">{{ typeLabel(detail.order.order_type) }}</el-descriptions-item>
            <el-descriptions-item label="优先级">{{ priorityLabel(detail.order.priority) }}</el-descriptions-item>
            <el-descriptions-item label="风险等级">{{ riskLabel(detail.order.risk_level) }}</el-descriptions-item>
            <el-descriptions-item label="申请人">{{ detail.order.requester_username || '-' }}</el-descriptions-item>
            <el-descriptions-item label="实施窗口">
              {{ formatTime(detail.order.scheduled_start) }} ~ {{ formatTime(detail.order.scheduled_end) }}
            </el-descriptions-item>
            <el-descriptions-item label="初审人">{{ detail.order.assigned_initial_reviewer_username || '-' }}</el-descriptions-item>
            <el-descriptions-item label="终审人">{{ detail.order.assigned_final_approver_username || '-' }}</el-descriptions-item>
            <el-descriptions-item label="创建时间">{{ formatTime(detail.order.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="说明" :span="3">{{ detail.order.description || '-' }}</el-descriptions-item>
            <el-descriptions-item label="回滚方案" :span="3">{{ detail.order.rollback_plan || '-' }}</el-descriptions-item>
          </el-descriptions>

          <div class="netops-change-section">
            <div class="netops-platform-section-head"><span class="title">目标设备</span></div>
            <pre class="netops-change-json">{{ prettyJson(detail.order.target_devices) }}</pre>
          </div>
          <div class="netops-change-section">
            <div class="netops-platform-section-head"><span class="title">变更命令</span></div>
            <pre class="netops-change-json">{{ prettyJson(detail.order.commands) }}</pre>
          </div>
        </template>
      </div>
      <template #footer>
        <el-button @click="detail.visible = false">关闭</el-button>
        <el-button v-if="canManage && detail.order" type="primary" @click="openTransition(detail.order)">状态流转</el-button>
      </template>
    </el-drawer>

    <el-dialog v-model="createDialog.visible" title="新建变更工单" width="680px">
      <el-form label-width="100px">
        <el-form-item label="标题" required>
          <el-input v-model="createDialog.title" maxlength="256" placeholder="一句话描述本次变更" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="createDialog.description" type="textarea" :rows="3" placeholder="变更背景、影响范围与验证方式" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="createDialog.orderType" style="width: 100%">
            <el-option label="配置变更" value="config_change" />
            <el-option label="紧急变更" value="emergency" />
            <el-option label="例行维护" value="maintenance" />
          </el-select>
        </el-form-item>
        <el-form-item label="优先级">
          <el-select v-model="createDialog.priority" style="width: 100%">
            <el-option label="高" value="high" />
            <el-option label="中" value="medium" />
            <el-option label="低" value="low" />
          </el-select>
        </el-form-item>
        <el-form-item label="风险等级">
          <el-select v-model="createDialog.riskLevel" style="width: 100%">
            <el-option label="高" value="high" />
            <el-option label="中" value="medium" />
            <el-option label="低" value="low" />
          </el-select>
        </el-form-item>
        <el-form-item label="初审人">
          <el-input v-model="createDialog.initialReviewer" maxlength="128" placeholder="初审人用户名（提交初审前必填）" />
        </el-form-item>
        <el-form-item label="终审人">
          <el-input v-model="createDialog.finalApprover" maxlength="128" placeholder="终审人用户名（可选）" />
        </el-form-item>
        <el-form-item label="计划开始">
          <el-date-picker v-model="createDialog.scheduledStart" type="datetime" value-format="YYYY-MM-DDTHH:mm:ssZ" placeholder="可选" style="width: 100%" />
        </el-form-item>
        <el-form-item label="计划结束">
          <el-date-picker v-model="createDialog.scheduledEnd" type="datetime" value-format="YYYY-MM-DDTHH:mm:ssZ" placeholder="可选" style="width: 100%" />
        </el-form-item>
        <el-form-item label="回滚方案">
          <el-input v-model="createDialog.rollbackPlan" type="textarea" :rows="2" placeholder="失败时的回滚步骤" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="createDialog.saving" @click="submitCreate">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="transitionDialog.visible" title="状态流转" width="440px">
      <el-form label-width="90px">
        <el-form-item label="当前状态">
          <el-tag size="small" :type="statusTagType(transitionDialog.current)">{{ statusLabel(transitionDialog.current) }}</el-tag>
        </el-form-item>
        <el-form-item label="目标状态">
          <el-select v-model="transitionDialog.next" style="width: 100%" placeholder="选择目标状态">
            <el-option v-for="value in nextStatuses" :key="value" :label="statusLabels[value] || value" :value="value" />
          </el-select>
        </el-form-item>
      </el-form>
      <el-alert
        v-if="!nextStatuses.length"
        type="info"
        :closable="false"
        show-icon
        title="当前状态没有可用的通用流转；实施复核请走后续版本。"
      />
      <template #footer>
        <el-button @click="transitionDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="transitionDialog.saving" :disabled="!transitionDialog.next" @click="submitTransition">确认流转</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { DocumentChecked, RefreshRight } from '@element-plus/icons-vue'
import {
  createChangeOrder,
  getChangeOrder,
  getChangeOrderSummary,
  listChangeOrders,
  transitionChangeOrder,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.change.manage'))

const statusLabels = {
  draft: '草稿',
  initial_review: '初审中',
  final_review: '终审中',
  approved: '审批完成',
  implementing: '实施中',
  implementation_review: '实施复核中',
  implementation_result_review: '实施结果初审中',
  completed: '完成',
  rollback_in_progress: '回溯中',
  rolled_back: '已回溯',
  rejected: '已驳回',
  failed: '执行失败',
  cancelled: '已取消',
}
const allowedTransitions = {
  draft: ['initial_review', 'cancelled'],
  initial_review: ['final_review', 'rejected', 'cancelled'],
  final_review: ['approved', 'rejected', 'cancelled', 'initial_review'],
  approved: ['implementing', 'cancelled'],
  implementing: ['completed', 'implementation_review', 'failed', 'rollback_in_progress', 'cancelled'],
  rollback_in_progress: ['rolled_back', 'failed'],
  failed: ['implementation_review', 'rollback_in_progress', 'cancelled'],
  implementation_review: ['completed', 'implementation_result_review'],
  implementation_result_review: ['completed', 'failed'],
  rejected: ['draft', 'cancelled'],
  pending: ['approved', 'rejected', 'cancelled'],
  executing: ['completed', 'failed', 'rollback_in_progress', 'cancelled'],
}

const loading = reactive({ list: false, detail: false })
const summary = reactive({ total: 0, my_todo_count: 0, group_todo_count: 0, by_status: {} })
const orders = reactive({ items: [], total: 0, page: 1, pageSize: 20 })
const filters = reactive({ search: '', status: '', priority: '' })
const detail = reactive({ visible: false, order: null })
const createDialog = reactive({
  visible: false,
  saving: false,
  title: '',
  description: '',
  orderType: 'config_change',
  priority: 'medium',
  riskLevel: 'low',
  initialReviewer: '',
  finalApprover: '',
  scheduledStart: '',
  scheduledEnd: '',
  rollbackPlan: '',
})
const transitionDialog = reactive({ visible: false, saving: false, orderId: '', current: '', next: '' })
const nextStatuses = computed(() => allowedTransitions[transitionDialog.current] || [])
const activeCount = computed(() => Number(summary.by_status?.approved || 0) + Number(summary.by_status?.implementing || 0))

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function statusLabel(value) {
  return statusLabels[value] || value || '-'
}
function statusTagType(value) {
  if (value === 'completed') return 'success'
  if (value === 'approved' || value === 'implementing') return 'primary'
  if (value === 'rejected' || value === 'failed') return 'danger'
  if (value === 'cancelled' || value === 'rolled_back') return 'info'
  if (value === 'rollback_in_progress' || value === 'implementation_review' || value === 'implementation_result_review') return 'warning'
  return 'warning'
}
function typeLabel(value) {
  return { config_change: '配置变更', emergency: '紧急变更', maintenance: '例行维护' }[value] || value || '-'
}
function priorityLabel(value) {
  return { high: '高', medium: '中', low: '低' }[value] || value || '-'
}
function riskLabel(value) {
  return { high: '高', medium: '中', low: '低' }[value] || value || '-'
}
function prettyJson(value) {
  try {
    return JSON.stringify(value ?? [], null, 2)
  } catch (error) {
    return String(value ?? '')
  }
}

async function loadSummary() {
  try {
    const data = await getChangeOrderSummary()
    Object.assign(summary, {
      total: Number(data?.total || 0),
      my_todo_count: Number(data?.my_todo_count || 0),
      group_todo_count: Number(data?.group_todo_count || 0),
      by_status: data?.by_status || {},
    })
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function loadOrders(page = orders.page) {
  loading.list = true
  try {
    const data = await listChangeOrders({
      page,
      page_size: orders.pageSize,
      search: filters.search.trim(),
      status: filters.status || undefined,
      priority: filters.priority || undefined,
    })
    orders.items = Array.isArray(data?.items) ? data.items : []
    orders.total = Number(data?.total || 0)
    orders.page = page
  } catch (error) {
    orders.items = []
    orders.total = 0
  } finally {
    loading.list = false
  }
}

async function reload() {
  await Promise.all([loadSummary(), loadOrders()])
}
function resetList() {
  loadOrders(1)
}
function changePage(page) {
  loadOrders(page)
}

async function openDetail(row) {
  detail.visible = true
  loading.detail = true
  detail.order = row
  try {
    detail.order = await getChangeOrder(row.id)
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.detail = false
  }
}

function openCreate() {
  Object.assign(createDialog, {
    visible: true,
    saving: false,
    title: '',
    description: '',
    orderType: 'config_change',
    priority: 'medium',
    riskLevel: 'low',
    initialReviewer: '',
    finalApprover: '',
    scheduledStart: '',
    scheduledEnd: '',
    rollbackPlan: '',
  })
}

async function submitCreate() {
  if (!createDialog.title.trim()) {
    ElMessage.warning('请填写标题')
    return
  }
  createDialog.saving = true
  try {
    await createChangeOrder({
      title: createDialog.title.trim(),
      description: createDialog.description.trim() || undefined,
      order_type: createDialog.orderType,
      priority: createDialog.priority,
      risk_level: createDialog.riskLevel,
      assigned_initial_reviewer_username: createDialog.initialReviewer.trim() || undefined,
      assigned_initial_reviewer_id: createDialog.initialReviewer.trim() || undefined,
      assigned_final_approver_username: createDialog.finalApprover.trim() || undefined,
      assigned_final_approver_id: createDialog.finalApprover.trim() || undefined,
      scheduled_start: createDialog.scheduledStart || undefined,
      scheduled_end: createDialog.scheduledEnd || undefined,
      rollback_plan: createDialog.rollbackPlan.trim() || undefined,
    })
    createDialog.visible = false
    ElMessage.success('变更工单已创建')
    await reload()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    createDialog.saving = false
  }
}

function openTransition(row) {
  Object.assign(transitionDialog, {
    visible: true,
    saving: false,
    orderId: row.id,
    current: row.status || 'draft',
    next: '',
  })
}

async function submitTransition() {
  transitionDialog.saving = true
  try {
    await transitionChangeOrder(transitionDialog.orderId, { status: transitionDialog.next })
    transitionDialog.visible = false
    ElMessage.success('状态已更新')
    await reload()
    if (detail.visible && detail.order?.id === transitionDialog.orderId) await openDetail({ id: transitionDialog.orderId })
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    transitionDialog.saving = false
  }
}

onMounted(reload)
</script>

<style scoped>
.netops-change-pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.netops-change-section {
  margin-top: 16px;
}

.netops-change-json {
  max-height: 260px;
  overflow: auto;
  margin: 8px 0 0;
  padding: 12px 14px;
  background: var(--el-fill-color-lighter);
  border-radius: 8px;
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>