<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><DocumentCopy /></el-icon></span>
          <h2>配置备份</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ snapshotTotal }}</div>
        <div class="stat-label">配置快照</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ runTotal }}</div>
        <div class="stat-label">备份运行</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action" :class="latestRunClass">
        <div class="stat-value">{{ latestRun?.status || '暂无' }}</div>
        <div class="stat-label">最近运行</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ policyTotal }}</div>
        <div class="stat-label">备份策略</div>
      </button>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">配置快照与备份记录</span>
          <span class="toolbar-desc">快照内容从对象存储读取，备份按策略由 worker 定时执行。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="reloadAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canBackup" type="primary" :loading="running" @click="runNow">
            <el-icon><VideoPlay /></el-icon>
            立即备份
          </el-button>
        </div>
      </div>

      <el-tabs v-model="activeTab">
        <el-tab-pane label="配置快照" name="snapshots">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="snapshotFilters.search" clearable placeholder="搜索主机名或管理 IP" style="width: 240px" @keyup.enter="loadSnapshots" @clear="reloadSnapshots" />
              <el-select v-model="snapshotFilters.config_type" clearable placeholder="配置类型" style="width: 130px" @change="reloadSnapshots">
                <el-option label="运行配置" value="running" />
                <el-option label="启动配置" value="startup" />
              </el-select>
              <el-button @click="reloadSnapshots">查询</el-button>
            </div>
          </div>

          <el-table v-loading="snapshotLoading" :data="snapshots" stripe>
            <el-table-column prop="hostname" label="设备" min-width="150" />
            <el-table-column prop="ip_address" label="管理 IP" width="140" />
            <el-table-column prop="platform" label="平台" width="130" />
            <el-table-column label="类型" width="100">
              <template #default="{ row }">{{ row.config_type === 'startup' ? '启动配置' : '运行配置' }}</template>
            </el-table-column>
            <el-table-column prop="trigger" label="触发" width="100" />
            <el-table-column prop="timestamp" label="采集时间" width="190" />
            <el-table-column label="大小" width="100">
              <template #default="{ row }">{{ formatSize(row.size) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="200" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openContent(row)">查看</el-button>
                <el-button link type="primary" size="small" @click="download(row)">下载</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeSnapshot(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无配置快照" :image-size="80" />
            </template>
          </el-table>

          <div class="workbench-pagination">
            <el-pagination
              v-model:current-page="snapshotPage"
              v-model:page-size="snapshotPageSize"
              :total="snapshotTotal"
              :page-sizes="[10, 20, 50, 100]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadSnapshots"
              @size-change="reloadSnapshots"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="备份运行" name="runs">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="runFilters.status" clearable placeholder="状态" style="width: 130px" @change="reloadRuns">
                <el-option label="排队中" value="queued" />
                <el-option label="运行中" value="running" />
                <el-option label="成功" value="completed" />
                <el-option label="部分失败" value="partial" />
                <el-option label="失败" value="failed" />
                <el-option label="已取消" value="cancelled" />
              </el-select>
              <el-button @click="reloadRuns">查询</el-button>
            </div>
          </div>

          <el-table v-loading="runLoading" :data="runs" stripe>
            <el-table-column prop="id" label="运行 ID" min-width="170" />
            <el-table-column prop="trigger" label="触发" width="100" />
            <el-table-column prop="author" label="执行人" width="120" />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="runTag(row.status)">{{ runStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="设备" width="170">
              <template #default="{ row }">{{ row.success_count }} 成功 / {{ row.failed_count }} 失败 / {{ row.skipped_count }} 跳过</template>
            </el-table-column>
            <el-table-column prop="started_at" label="开始时间" width="190" />
            <el-table-column prop="finished_at" label="结束时间" width="190" />
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openRun(row)">详情</el-button>
                <el-button
                  v-if="canBackup && ['queued', 'running'].includes(row.status)"
                  link
                  type="danger"
                  size="small"
                  @click="cancelRun(row)"
                >
                  取消
                </el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无备份运行记录" :image-size="80" />
            </template>
          </el-table>

          <div class="workbench-pagination">
            <el-pagination
              v-model:current-page="runPage"
              v-model:page-size="runPageSize"
              :total="runTotal"
              :page-sizes="[10, 20, 50]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadRuns"
              @size-change="reloadRuns"
            />
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="contentVisible" :title="`配置内容 · ${contentMeta.hostname || ''}`" size="720px">
      <pre class="netops-config-content">{{ contentText }}</pre>
    </el-drawer>

    <el-drawer v-model="runVisible" :title="`备份运行 · ${currentRun.id || ''}`" size="760px">
      <el-descriptions :column="3" border size="small">
        <el-descriptions-item label="状态">{{ runStatusLabel(currentRun.status) }}</el-descriptions-item>
        <el-descriptions-item label="开始">{{ currentRun.started_at || '-' }}</el-descriptions-item>
        <el-descriptions-item label="结束">{{ currentRun.finished_at || '-' }}</el-descriptions-item>
      </el-descriptions>
      <el-table :data="currentRun.devices || []" size="small" class="netops-run-devices">
        <el-table-column prop="hostname" label="设备" min-width="140" />
        <el-table-column prop="ip_address" label="管理 IP" width="130" />
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column prop="reason" label="说明" min-width="180" show-overflow-tooltip />
        <el-table-column prop="duration_ms" label="耗时(ms)" width="100" />
      </el-table>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DocumentCopy, RefreshRight, VideoPlay } from '@element-plus/icons-vue'
import {
  cancelBackupRun,
  deleteSnapshot,
  downloadSnapshot,
  getBackupRun,
  getSnapshotContent,
  listBackupPolicies,
  listBackupRuns,
  listSnapshots,
  runBackupNow,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canBackup = computed(() => authStore.hasPermission('netops.config.backup'))
const canManage = computed(() => authStore.hasPermission('netops.config.manage'))

const activeTab = ref('snapshots')
const loading = ref(false)
const running = ref(false)

const snapshots = ref([])
const snapshotTotal = ref(0)
const snapshotPage = ref(1)
const snapshotPageSize = ref(20)
const snapshotLoading = ref(false)
const snapshotFilters = ref({ search: '', config_type: '' })

const runs = ref([])
const runTotal = ref(0)
const runPage = ref(1)
const runPageSize = ref(20)
const runLoading = ref(false)
const runFilters = ref({ status: '' })
const policyTotal = ref(0)

const contentVisible = ref(false)
const contentText = ref('')
const contentMeta = ref({})

const runVisible = ref(false)
const currentRun = ref({})

const latestRun = computed(() => runs.value[0] || null)
const latestRunClass = computed(() => {
  if (!latestRun.value) return ''
  if (latestRun.value.status === 'completed') return 'audit-card--success'
  if (latestRun.value.status === 'failed') return 'audit-card--danger'
  return 'audit-card--warning'
})

const RUN_STATUS = {
  queued: '排队中',
  running: '运行中',
  completed: '成功',
  partial: '部分失败',
  failed: '失败',
  cancelled: '已取消',
  skipped: '已跳过',
}

const runStatusLabel = (status) => RUN_STATUS[status] || status || '-'
const runTag = (status) => {
  if (status === 'completed') return 'success'
  if (status === 'failed') return 'danger'
  if (status === 'cancelled') return 'info'
  return 'warning'
}

function formatSize(size) {
  const value = Number(size || 0)
  if (!value) return '-'
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / 1024 / 1024).toFixed(2)} MB`
}

async function loadSnapshots() {
  snapshotLoading.value = true
  try {
    const data = await listSnapshots({
      q: snapshotFilters.value.search,
      config_type: snapshotFilters.value.config_type,
      page: snapshotPage.value,
      page_size: snapshotPageSize.value,
    })
    snapshots.value = data?.items || []
    snapshotTotal.value = data?.total || 0
  } finally {
    snapshotLoading.value = false
  }
}

function reloadSnapshots() {
  snapshotPage.value = 1
  loadSnapshots()
}

async function loadRuns() {
  runLoading.value = true
  try {
    const data = await listBackupRuns({
      status: runFilters.value.status,
      page: runPage.value,
      page_size: runPageSize.value,
    })
    runs.value = data?.items || []
    runTotal.value = data?.total || 0
  } finally {
    runLoading.value = false
  }
}

function reloadRuns() {
  runPage.value = 1
  loadRuns()
}

async function loadSummary() {
  const data = await listBackupPolicies({ page: 1, page_size: 1 })
  policyTotal.value = data?.total || 0
}

async function reloadAll() {
  loading.value = true
  try {
    await Promise.all([loadSnapshots(), loadRuns(), loadSummary()])
  } finally {
    loading.value = false
  }
}

async function runNow() {
  await ElMessageBox.confirm('将立即备份所有在线网络设备，可能持续数分钟，确认开始？', '立即备份', { type: 'warning' })
  running.value = true
  try {
    const data = await runBackupNow()
    ElMessage.success(`备份已进入队列：${data?.run_id || ''}`)
    setTimeout(() => {
      loadRuns()
    }, 1500)
  } finally {
    running.value = false
  }
}

async function cancelRun(row) {
  await ElMessageBox.confirm(
    `确认取消备份「${row.id}」？排队中的记录立即取消，运行中的记录会在当前执行结束后停止。`,
    '取消备份',
    { type: 'warning' },
  )
  const result = await cancelBackupRun(row.id)
  ElMessage.success(result?.status === 'cancelling' ? '已登记取消请求' : '备份已取消')
  await loadRuns()
}

async function openContent(row) {
  const data = await getSnapshotContent(row.id)
  contentText.value = data?.content || ''
  contentMeta.value = data || {}
  contentVisible.value = true
}

async function download(row) {
  const blob = await downloadSnapshot(row.id)
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${row.hostname || 'config'}_${row.timestamp || row.id}.cfg`
  link.click()
  URL.revokeObjectURL(url)
}

async function removeSnapshot(row) {
  await ElMessageBox.confirm(`确认删除「${row.hostname}」的配置快照？`, '删除快照', { type: 'warning' })
  await deleteSnapshot(row.id)
  ElMessage.success('快照已删除')
  await loadSnapshots()
}

async function openRun(row) {
  currentRun.value = await getBackupRun(row.id)
  runVisible.value = true
}

onMounted(reloadAll)
</script>

<style scoped>
.netops-config-content {
  margin: 0;
  padding: 12px 14px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: calc(100vh - 160px);
  overflow: auto;
}

.netops-run-devices {
  margin-top: 14px;
}
</style>