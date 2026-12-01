<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><BellFilled /></el-icon></span>
          <h2>告警中心</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.open_total }}</div>
        <div class="stat-label">开放告警</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ summary.critical }}</div>
        <div class="stat-label">严重</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ summary.major }}</div>
        <div class="stat-label">重要</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ summary.device_count }}</div>
        <div class="stat-label">涉及设备</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">告警列表</span>
          <span class="toolbar-desc">按严重级别与处理状态筛选，确认、指派与恢复会写入处理流水。</span>
        </div>
        <div class="workbench-card-actions">
          <span v-if="selectedAlerts.length" class="netops-selection-hint">
            已选 {{ selectedAlerts.length }} 条
          </span>
          <el-button
            :disabled="!canOperate || !selectedAlerts.length"
            @click="openBatchAck"
          >
            批量确认
          </el-button>
          <el-button
            :disabled="!canOperate || !selectedAlerts.length"
            @click="openBatchAssign"
          >
            批量指派
          </el-button>
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input
            v-model="filters.keyword"
            clearable
            placeholder="搜索标题 / 设备 / 去重键"
            style="width: 240px"
            @keyup.enter="applyFilters"
          />
          <el-select v-model="filters.severity" clearable placeholder="严重级别" style="width: 130px">
            <el-option label="严重" value="critical" />
            <el-option label="重要" value="major" />
            <el-option label="警告" value="warning" />
            <el-option label="提示" value="info" />
          </el-select>
          <el-select v-model="filters.status" clearable placeholder="处理状态" style="width: 130px">
            <el-option label="未恢复" value="open" />
            <el-option label="已确认" value="acknowledged" />
            <el-option label="调查中" value="investigating" />
            <el-option label="已恢复" value="resolved" />
          </el-select>
          <el-button type="primary" @click="applyFilters">查询</el-button>
        </div>
      </div>

      <el-table
        ref="alertTableRef"
        v-loading="loading"
        :data="items"
        row-key="id"
        stripe
        @row-click="handleRowClick"
        @selection-change="handleSelectionChange"
      >
        <el-table-column type="selection" width="44" reserve-selection />
        <el-table-column label="级别" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="severityTagType(row.severity)">
              {{ severityLabel(row.severity) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="告警" min-width="260">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.title }}</span>
              <span class="netops-device-sub">
                {{ row.device_hostname || row.device_id || '-' }}
                <template v-if="row.interface_name"> · {{ row.interface_name }}</template>
              </span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTagType(row)">
              {{ statusLabel(row) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="source" label="来源" width="120" />
        <el-table-column label="处理人" width="130">
          <template #default="{ row }">{{ row.assignee || row.ack_by || '-' }}</template>
        </el-table-column>
        <el-table-column label="发生时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openAlert(row)">详情</el-button>
            <el-button
              v-if="canOperate && !row.resolved_at && !row.ack_at"
              link
              type="primary"
              size="small"
              @click.stop="acknowledge(row)"
            >
              确认
            </el-button>
            <el-button
              v-if="canOperate && !row.resolved_at"
              link
              type="success"
              size="small"
              @click.stop="resolve(row)"
            >
              恢复
            </el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无告警" :image-size="80" />
        </template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="applyFilters"
        />
      </div>
    </div>

    <el-dialog v-model="batchAckVisible" title="批量确认告警" width="440px">
      <el-form label-width="84px">
        <el-form-item label="目标状态">
          <el-radio-group v-model="batchAckForm.status">
            <el-radio value="acknowledged">已确认</el-radio>
            <el-radio value="investigating">调查中</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="处理备注">
          <el-input
            v-model="batchAckForm.note"
            type="textarea"
            :rows="3"
            maxlength="200"
            show-word-limit
            placeholder="可选，写入每条告警的处理流水"
          />
        </el-form-item>
      </el-form>
      <p class="netops-batch-tip">
        已选择 {{ selectedAlerts.length }} 条告警；已恢复或不存在的告警会自动跳过。
      </p>
      <template #footer>
        <el-button @click="batchAckVisible = false">取消</el-button>
        <el-button type="primary" :loading="batchSubmitting" @click="submitBatchAck">
          确认处理
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="batchAssignVisible" title="批量指派处理人" width="440px">
      <el-form label-width="84px">
        <el-form-item label="处理人" required>
          <el-input v-model="batchAssignForm.assignee" maxlength="64" placeholder="请输入处理人" />
        </el-form-item>
        <el-form-item label="处理备注">
          <el-input
            v-model="batchAssignForm.note"
            type="textarea"
            :rows="3"
            maxlength="200"
            show-word-limit
            placeholder="可选，默认记录为“指派给 <处理人>”"
          />
        </el-form-item>
      </el-form>
      <p class="netops-batch-tip">
        已选择 {{ selectedAlerts.length }} 条告警；不存在的告警会自动跳过。
      </p>
      <template #footer>
        <el-button @click="batchAssignVisible = false">取消</el-button>
        <el-button type="primary" :loading="batchSubmitting" @click="submitBatchAssign">
          确认指派
        </el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" :title="`告警详情 · ${activeAlert?.title || ''}`" size="60%">
      <div v-loading="detailLoading">
        <template v-if="activeAlert">
          <div class="netops-detail-toolbar">
            <el-tag :type="severityTagType(activeAlert.severity)">
              {{ severityLabel(activeAlert.severity) }}
            </el-tag>
            <el-tag :type="statusTagType(activeAlert)">{{ statusLabel(activeAlert) }}</el-tag>
            <span class="netops-device-sub">
              {{ activeAlert.device_hostname || activeAlert.device_id || '-' }}
              · {{ formatTime(activeAlert.created_at) }}
            </span>
          </div>

          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="来源">{{ activeAlert.source || '-' }}</el-descriptions-item>
            <el-descriptions-item label="去重键">{{ activeAlert.dedupe_key || '-' }}</el-descriptions-item>
            <el-descriptions-item label="接口">{{ activeAlert.interface_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="处理人">{{ activeAlert.assignee || '-' }}</el-descriptions-item>
            <el-descriptions-item label="确认人">{{ activeAlert.ack_by || '-' }}</el-descriptions-item>
            <el-descriptions-item label="恢复时间">{{ formatTime(activeAlert.resolved_at) }}</el-descriptions-item>
            <el-descriptions-item label="消息" :span="2">{{ activeAlert.message || '-' }}</el-descriptions-item>
          </el-descriptions>

          <div v-if="canOperate && !activeAlert.resolved_at" class="netops-drawer-actions">
            <el-input v-model="actionNote" type="textarea" :rows="2" placeholder="处理备注（可选）" style="flex: 1" />
            <el-button v-if="!activeAlert.ack_at" @click="acknowledge(activeAlert)">确认</el-button>
            <el-button type="primary" @click="resolve(activeAlert)">恢复</el-button>
          </div>

          <h4 class="netops-drawer-title">处理流水</h4>
          <el-timeline>
            <el-timeline-item
              v-for="item in activity"
              :key="item.id"
              :timestamp="formatTime(item.created_at)"
            >
              <strong>{{ activityLabel(item.event_type) }}</strong>
              <span v-if="item.actor_id" class="netops-device-sub"> · {{ item.actor_id }}</span>
              <div v-if="item.note" class="netops-device-sub">{{ item.note }}</div>
            </el-timeline-item>
          </el-timeline>
          <el-empty v-if="!activity.length" description="暂无处理记录" :image-size="70" />
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { BellFilled, RefreshRight } from '@element-plus/icons-vue'
import {
  acknowledgeAlert,
  batchAcknowledgeAlerts,
  batchAssignAlerts,
  getAlert,
  getAlertSummary,
  listAlerts,
  resolveAlert,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canOperate = computed(() => authStore.hasPermission('netops.alert.operate'))

const loading = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const summary = ref({ open_total: 0, critical: 0, major: 0, warning: 0, device_count: 0 })
const filters = ref({ keyword: '', severity: '', status: '' })

const detailVisible = ref(false)
const detailLoading = ref(false)
const activeAlert = ref(null)
const activity = ref([])
const actionNote = ref('')

const alertTableRef = ref(null)
const selectedAlerts = ref([])
const batchAckVisible = ref(false)
const batchAssignVisible = ref(false)
const batchSubmitting = ref(false)
const batchAckForm = ref({ status: 'acknowledged', note: '' })
const batchAssignForm = ref({ assignee: '', note: '' })

function severityTagType(severity) {
  return {
    critical: 'danger',
    major: 'warning',
    warning: 'primary',
    info: 'info',
  }[severity] || 'info'
}

function severityLabel(severity) {
  return {
    critical: '严重',
    major: '重要',
    warning: '警告',
    info: '提示',
  }[severity] || severity || '-'
}

function alertStatus(row) {
  if (row.resolved_at) return 'resolved'
  return row.workflow_status || row.status || (row.ack_at ? 'acknowledged' : 'open')
}

function statusLabel(row) {
  return {
    resolved: '已恢复',
    acknowledged: '已确认',
    investigating: '调查中',
    open: '未恢复',
  }[alertStatus(row)] || alertStatus(row)
}

function statusTagType(row) {
  return {
    resolved: 'success',
    acknowledged: 'warning',
    investigating: 'primary',
    open: 'danger',
  }[alertStatus(row)] || 'info'
}

function activityLabel(eventType) {
  return {
    acknowledged: '确认告警',
    investigating: '开始调查',
    assigned: '指派处理人',
    resolved: '恢复告警',
    reopened: '告警重开',
  }[eventType] || eventType || '-'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function refreshSummary() {
  try {
    const data = await getAlertSummary()
    summary.value = data || summary.value
  } catch {
    // 摘要失败不影响列表。
  }
}

async function load() {
  loading.value = true
  try {
    const requests = [listAlerts({ ...filters.value, page: page.value, page_size: pageSize.value })]
    if (page.value === 1) requests.push(getAlertSummary())
    const results = await Promise.all(requests)
    const data = results[0] || {}
    items.value = data.items || []
    total.value = data.total || 0
    if (results[1]) summary.value = results[1] || summary.value
  } finally {
    loading.value = false
  }
}

function applyFilters() {
  page.value = 1
  load()
}

function handleSelectionChange(rows) {
  selectedAlerts.value = rows
}

function handleRowClick(row, column) {
  if (column?.type === 'selection') return
  openAlert(row)
}

function clearSelection() {
  selectedAlerts.value = []
  alertTableRef.value?.clearSelection()
}

function openBatchAck() {
  batchAckForm.value = { status: 'acknowledged', note: '' }
  batchAckVisible.value = true
}

function openBatchAssign() {
  batchAssignForm.value = { assignee: '', note: '' }
  batchAssignVisible.value = true
}

async function submitBatchAck() {
  const alertIds = selectedAlerts.value.map((row) => row.id)
  if (!alertIds.length) {
    ElMessage.warning('请先选择告警')
    return
  }
  batchSubmitting.value = true
  try {
    const data = await batchAcknowledgeAlerts({
      alert_ids: alertIds,
      status: batchAckForm.value.status,
      note: batchAckForm.value.note,
    })
    ElMessage.success(`已处理 ${data?.updated_count || 0} 条，跳过 ${data?.skipped_count || 0} 条`)
    batchAckVisible.value = false
    clearSelection()
    await load()
    if (page.value !== 1) await refreshSummary()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '批量确认失败')
  } finally {
    batchSubmitting.value = false
  }
}

async function submitBatchAssign() {
  const assignee = batchAssignForm.value.assignee.trim()
  if (!assignee) {
    ElMessage.warning('请输入处理人')
    return
  }
  const alertIds = selectedAlerts.value.map((row) => row.id)
  if (!alertIds.length) {
    ElMessage.warning('请先选择告警')
    return
  }
  batchSubmitting.value = true
  try {
    const data = await batchAssignAlerts({
      alert_ids: alertIds,
      assignee,
      note: batchAssignForm.value.note,
    })
    ElMessage.success(`已指派 ${data?.updated_count || 0} 条，跳过 ${data?.skipped_count || 0} 条`)
    batchAssignVisible.value = false
    clearSelection()
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '批量指派失败')
  } finally {
    batchSubmitting.value = false
  }
}

async function openAlert(row) {
  detailVisible.value = true
  detailLoading.value = true
  actionNote.value = ''
  try {
    const data = await getAlert(row.id)
    activeAlert.value = data?.alert || row
    activity.value = data?.activity || []
  } finally {
    detailLoading.value = false
  }
}

async function acknowledge(row) {
  try {
    await acknowledgeAlert(row.id, { note: actionNote.value })
    ElMessage.success('告警已确认')
    detailVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '确认告警失败')
  }
}

async function resolve(row) {
  try {
    await ElMessageBox.confirm('确认将该告警标记为已恢复？', '恢复告警', { type: 'warning' })
  } catch {
    return
  }
  try {
    await resolveAlert(row.id, { note: actionNote.value })
    ElMessage.success('告警已恢复')
    detailVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '恢复告警失败')
  }
}

onMounted(async () => {
  await load()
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

.netops-detail-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.netops-drawer-actions {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 16px;
}

.netops-drawer-title {
  margin: 20px 0 12px;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.netops-selection-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  margin-right: 4px;
}

.netops-batch-tip {
  margin: 0;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}
</style>