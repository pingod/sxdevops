<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Bell /></el-icon></span>
          <h2>站内消息</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ summary.unread }}</div>
        <div class="stat-label">未读消息</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.total }}</div>
        <div class="stat-label">全部消息</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ categoryUnread('change_order') }}</div>
        <div class="stat-label">变更工单</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ categoryUnread('playbook') + categoryUnread('sla') }}</div>
        <div class="stat-label">审批与 SLA</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">我的消息</span>
          <span class="toolbar-desc">变更工单流转、Playbook 审批与 SLA 违约会推送到当前账号；消息按账号隔离。</span>
        </div>
        <div class="workbench-card-actions">
          <el-select v-model="filters.category" clearable placeholder="消息类型" style="width: 140px" @change="resetList">
            <el-option v-for="item in categoryOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-switch v-model="filters.unread" active-text="仅未读" @change="resetList" />
          <el-button :loading="loading" @click="loadAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button :disabled="summary.total <= summary.unread" :loading="clearing" @click="clearRead">
            清理已读
          </el-button>
          <el-button type="primary" :disabled="!summary.unread" :loading="markingAll" @click="markAllRead">
            全部已读
          </el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="list.items" stripe>
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="row.read ? 'info' : 'warning'">{{ row.read ? '已读' : '未读' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="categoryTagType(row.category)">{{ categoryLabel(row.category) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="消息" min-width="320">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.title }}</span>
              <span v-if="row.body" class="netops-device-sub notification-body">{{ row.body }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="关联对象" width="180">
          <template #default="{ row }">
            <span>{{ refTypeLabel(row.ref_type) }}</span>
            <span v-if="row.ref_id" class="netops-device-sub">{{ row.ref_id }}</span>
          </template>
        </el-table-column>
        <el-table-column label="时间" width="180">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button v-if="row.link" link type="primary" size="small" @click="openLink(row)">查看</el-button>
            <el-button v-if="!row.read" link type="primary" size="small" @click="markRead(row)">标为已读</el-button>
            <el-button link type="danger" size="small" @click="removeNotification(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无消息" :image-size="80" /></template>
      </el-table>
      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="filters.page"
          v-model:page-size="filters.page_size"
          :total="list.total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="loadList"
          @size-change="resetList"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Bell, RefreshRight } from '@element-plus/icons-vue'
import { useRouter } from 'vue-router'
import {
  clearNetopsNotifications,
  deleteNetopsNotification,
  getNetopsNotificationSummary,
  listNetopsNotifications,
  markAllNetopsNotificationsRead,
  markNetopsNotificationRead,
} from '@/api/modules/netops'

const router = useRouter()
const loading = ref(false)
const markingAll = ref(false)
const clearing = ref(false)
const filters = reactive({ category: '', unread: false, page: 1, page_size: 20 })
const list = reactive({ items: [], total: 0, unread: 0 })
const summary = reactive({ total: 0, unread: 0, categories: [] })

const categoryOptions = [
  { value: 'change_order', label: '变更工单' },
  { value: 'playbook', label: 'Playbook 审批' },
  { value: 'sla', label: 'SLA 通知' },
  { value: 'system', label: '系统消息' },
]
const categoryLabels = Object.fromEntries(categoryOptions.map((item) => [item.value, item.label]))
const refTypeLabels = {
  change_order: '变更工单',
  playbook_execution: 'Playbook 执行',
  ticket_notification: '工单通知',
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}
function categoryLabel(value) {
  return categoryLabels[value] || value || '系统消息'
}
function categoryTagType(value) {
  return { change_order: 'warning', playbook: 'primary', sla: 'danger', system: 'info' }[value] || 'info'
}
function refTypeLabel(value) {
  return refTypeLabels[value] || value || '-'
}
function categoryUnread(category) {
  const item = (summary.categories || []).find((entry) => entry.category === category)
  return Number(item?.unread || 0)
}
function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function loadSummary() {
  try {
    const data = await getNetopsNotificationSummary()
    summary.total = Number(data?.total || 0)
    summary.unread = Number(data?.unread || 0)
    summary.categories = Array.isArray(data?.categories) ? data.categories : []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载消息汇总失败'))
  }
}

async function loadList() {
  loading.value = true
  try {
    const data = await listNetopsNotifications({
      category: filters.category || undefined,
      unread: filters.unread ? 1 : undefined,
      page: filters.page,
      page_size: filters.page_size,
    })
    list.items = Array.isArray(data?.items) ? data.items : []
    list.total = Number(data?.total || 0)
    list.unread = Number(data?.unread || 0)
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载站内消息失败'))
  } finally {
    loading.value = false
  }
}

function loadAll() {
  loadSummary()
  loadList()
}
function resetList() {
  filters.page = 1
  loadList()
}

async function markRead(row) {
  try {
    await markNetopsNotificationRead(row.id)
    row.read = true
    loadSummary()
  } catch (error) {
    ElMessage.error(errorMessage(error, '标记已读失败'))
  }
}

async function removeNotification(row) {
  try {
    await ElMessageBox.confirm('删除后无法恢复，确定删除这条消息？', '删除消息', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteNetopsNotification(row.id)
    ElMessage.success('消息已删除')
    loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除消息失败'))
  }
}

async function clearRead() {
  try {
    await ElMessageBox.confirm('将删除当前账号全部已读消息，确定继续？', '清理已读消息', {
      type: 'warning', confirmButtonText: '清理', cancelButtonText: '取消',
    })
  } catch {
    return
  }
  clearing.value = true
  try {
    const data = await clearNetopsNotifications('read')
    ElMessage.success(`已清理 ${Number(data?.deleted || 0)} 条已读消息`)
    loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error, '清理已读消息失败'))
  } finally {
    clearing.value = false
  }
}

async function markAllRead() {
  markingAll.value = true
  try {
    const data = await markAllNetopsNotificationsRead()
    ElMessage.success(`已标记 ${Number(data?.updated || 0)} 条消息为已读`)
    loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error, '全部已读失败'))
  } finally {
    markingAll.value = false
  }
}

function openLink(row) {
  const link = String(row.link || '')
  if (!link) return
  if (link.startsWith('/')) {
    router.push(link)
  } else if (/^https?:\/\//i.test(link)) {
    window.open(link, '_blank', 'noopener,noreferrer')
  }
}

onMounted(loadAll)
</script>

<style scoped>
.notification-body {
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
