<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><BellFilled /></el-icon></span>
          <h2>配置漂移</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.total }}</div>
        <div class="stat-label">已检测设备</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ stats.drifted }}</div>
        <div class="stat-label">存在漂移</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ stats.compliant }}</div>
        <div class="stat-label">与基线一致</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ stats.no_baseline }}</div>
        <div class="stat-label">无可用基线</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">漂移扫描结果</span>
          <span class="toolbar-desc">按设备最近配置与指定基线（未指定时使用上一份快照）做归一化比较，扫描在后台线程执行。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" @click="openPolicy">
            <el-icon><Bell /></el-icon>
            通知设置
          </el-button>
          <el-button v-if="canBackup" type="primary" :loading="scanning" @click="runScan">
            <el-icon><Search /></el-icon>
            立即扫描
          </el-button>
        </div>
      </div>

      <el-alert
        v-if="stats.scan_error"
        type="error"
        :closable="false"
        show-icon
        :title="`最近一次扫描失败：${stats.scan_error}`"
        style="margin-bottom: 12px"
      />
      <el-alert
        v-else-if="stats.scan_in_progress"
        type="info"
        :closable="false"
        show-icon
        title="后台扫描进行中，稍后刷新即可看到最新结果。"
        style="margin-bottom: 12px"
      />

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="search" clearable placeholder="搜索设备名称 / 管理 IP" style="width: 260px" />
          <el-select v-model="statusFilter" clearable placeholder="漂移状态" style="width: 150px">
            <el-option label="存在漂移" value="drifted" />
            <el-option label="与基线一致" value="compliant" />
            <el-option label="无可用基线" value="no_baseline" />
            <el-option label="读取失败" value="error" />
          </el-select>
          <el-button @click="load">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="filteredItems" stripe>
        <el-table-column label="设备" min-width="180">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.hostname || row.device_id }}</span>
              <span class="netops-device-sub">{{ row.ip_address || '-' }} · {{ row.platform || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="漂移状态" width="130">
          <template #default="{ row }">
            <el-tag size="small" :type="driftTagType(row.drift_status)">{{ driftLabel(row.drift_status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="变化行" width="190">
          <template #default="{ row }">
            <span class="netops-drift-add">+{{ row.added_lines }}</span>
            <span class="netops-drift-remove">-{{ row.removed_lines }}</span>
            <span class="netops-drift-changed">~{{ row.changed_lines }}</span>
          </template>
        </el-table-column>
        <el-table-column label="基线来源" width="120">
          <template #default="{ row }">{{ baselineSourceLabel(row.baseline_source) }}</template>
        </el-table-column>
        <el-table-column prop="diff_mode" label="比较模式" width="110" />
        <el-table-column label="最近检查" width="170">
          <template #default="{ row }">{{ formatTime(row.last_checked) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">差异详情</el-button>
            <el-button link type="primary" size="small" @click="loadHistory(row)">历史</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无漂移检测结果" :image-size="80" />
        </template>
      </el-table>
    </div>

    <el-drawer v-model="detailVisible" :title="`漂移详情 · ${activeDevice?.hostname || activeDevice?.device_id || ''}`" size="66%">
      <div v-loading="detailLoading">
        <div class="netops-detail-toolbar">
          <el-select v-model="baselineSnapshotId" placeholder="基线快照" style="width: 260px" @change="loadDiff">
            <el-option v-for="item in deviceSnapshots" :key="item.id" :label="snapshotLabel(item)" :value="item.id" />
          </el-select>
          <el-select v-model="currentSnapshotId" placeholder="当前快照" style="width: 260px" @change="loadDiff">
            <el-option v-for="item in deviceSnapshots" :key="item.id" :label="snapshotLabel(item)" :value="item.id" />
          </el-select>
          <el-select v-model="compareMode" style="width: 120px" @change="loadDiff">
            <el-option label="归一化" value="normalized" />
            <el-option label="原始文本" value="raw" />
          </el-select>
          <el-button v-if="canManage" type="primary" :disabled="!baselineSnapshotId" @click="setBaseline">设为基线</el-button>
          <el-button v-if="canManage" :disabled="!activeDevice" @click="clearBaseline">清除基线</el-button>
          <el-button :disabled="!baselineSnapshotId" @click="openRollbackPreview">回滚预览</el-button>
        </div>

        <el-table :data="deviceSnapshots" stripe size="small" max-height="240">
          <el-table-column label="时间" width="170">
            <template #default="{ row }">{{ formatTime(row.timestamp) }}</template>
          </el-table-column>
          <el-table-column prop="config_type" label="类型" width="90" />
          <el-table-column prop="trigger" label="触发" width="100" />
          <el-table-column prop="author" label="操作人" width="120" />
          <el-table-column prop="line_count" label="行数" width="80" />
          <el-table-column label="基线" width="80">
            <template #default="{ row }">
              <el-tag v-if="row.is_baseline" size="small" type="success">是</el-tag>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="该设备暂无快照" :image-size="70" />
          </template>
        </el-table>

        <div class="netops-section-title">
          差异（+{{ diff.added || 0 }} / -{{ diff.removed || 0 }}）
          <el-tag v-if="diff.has_drift" size="small" type="warning" style="margin-left: 8px">存在漂移</el-tag>
          <el-tag v-else-if="diff.blocks" size="small" type="success" style="margin-left: 8px">一致</el-tag>
        </div>
        <pre v-if="diff.blocks?.length" class="netops-drift-pre"><code><template
          v-for="(block, blockIndex) in diff.blocks"
          :key="blockIndex"
        ><span class="is-hunk">{{ block.header }}
</span><span
          v-for="(line, lineIndex) in block.lines"
          :key="lineIndex"
          :class="`is-${line.type}`"
        >{{ line.type === 'add' ? '+' : line.type === 'remove' ? '-' : ' ' }}{{ line.content }}
</span></template></code></pre>
        <el-empty v-else description="暂无差异内容" :image-size="80" />
      </div>
    </el-drawer>

    <el-dialog v-model="rollbackVisible" title="配置回滚预览" width="820px">
      <el-alert
        type="warning"
        :closable="false"
        show-icon
        title="回滚预览只生成候选命令与风险守卫结果，不写库、不连接设备、不下发配置；正式恢复必须走变更工单与厂商恢复驱动。"
        style="margin-bottom: 14px"
      />
      <el-form label-width="120px">
        <el-form-item label="目标快照">
          <span class="netops-rollback-meta">{{ rollbackSnapshotText || '-' }}</span>
        </el-form-item>
        <el-form-item label="命令行号">
          <el-input
            v-model="rollbackSelectedLines"
            placeholder="留空为全量预览；填写差异新增行号，如 1,3,5"
            clearable
          />
          <div class="netops-rollback-hint">行号按差异中新增行的顺序编号，留空时返回全量配置且不可直接执行。</div>
        </el-form-item>
      </el-form>
      <div v-loading="rollbackLoading">
        <template v-if="rollbackResult">
          <div class="netops-detail-toolbar">
            <el-tag size="small" :type="rollbackResult.mode === 'full' ? 'info' : 'primary'">
              {{ rollbackResult.mode === 'full' ? '全量预览' : '按行预览' }}
            </el-tag>
            <el-tag size="small" :type="rollbackResult.executable ? 'success' : 'danger'">
              {{ rollbackResult.executable ? '可进入执行审批' : '不可执行' }}
            </el-tag>
            <el-tag size="small" :type="rollbackRiskType(rollbackResult.guard?.max_risk)">
              风险 {{ rollbackRiskLabel(rollbackResult.guard?.max_risk) }}
            </el-tag>
            <el-tag size="small" type="info">命令 {{ rollbackResult.line_count }} 条</el-tag>
          </div>
          <el-alert
            v-if="rollbackResult.warning"
            type="warning"
            :closable="false"
            show-icon
            :title="rollbackResult.warning"
            style="margin-bottom: 12px"
          />
          <el-alert
            v-for="(item, index) in rollbackResult.blockers || []"
            :key="`blocker-${index}`"
            type="error"
            :closable="false"
            show-icon
            :title="item"
            style="margin-bottom: 8px"
          />
          <div v-if="rollbackResult.guard?.findings?.length" class="netops-section-title">风险命中</div>
          <el-table
            v-if="rollbackResult.guard?.findings?.length"
            :data="rollbackResult.guard.findings"
            size="small"
            stripe
            max-height="200"
          >
            <el-table-column prop="line" label="行" width="70" />
            <el-table-column prop="reason" label="原因" width="170" />
            <el-table-column label="等级" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="rollbackRiskType(row.risk)">{{ rollbackRiskLabel(row.risk) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="command" label="命令" min-width="240" show-overflow-tooltip />
          </el-table>
          <div class="netops-section-title">候选命令</div>
          <pre v-if="rollbackResult.commands?.length" class="netops-drift-pre"><code>{{ (rollbackResult.commands || []).join('\n') }}</code></pre>
          <el-empty v-else description="没有匹配的候选命令" :image-size="70" />
        </template>
        <el-empty v-else description="填写行号后生成预览" :image-size="80" />
      </div>
      <template #footer>
        <el-button @click="rollbackVisible = false">关闭</el-button>
        <el-button type="primary" :loading="rollbackLoading" @click="submitRollbackPreview">生成预览</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="historyVisible" :title="`漂移历史 · ${historyDeviceName}`" width="880px">
      <el-table v-loading="historyLoading" :data="historyRows" stripe size="small" max-height="460">
        <el-table-column label="检查时间" width="170">
          <template #default="{ row }">{{ formatTime(row.checked_at) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="driftTagType(row.drift_status)">{{ driftLabel(row.drift_status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="变化" width="170">
          <template #default="{ row }">+{{ row.added_lines }} / -{{ row.removed_lines }} / ~{{ row.changed_lines }}</template>
        </el-table-column>
        <el-table-column prop="baseline_source" label="基线来源" width="120" />
        <el-table-column prop="baseline_snapshot_id" label="基线快照" min-width="180" show-overflow-tooltip />
        <template #empty>
          <el-empty description="暂无历史记录" :image-size="70" />
        </template>
      </el-table>
    </el-dialog>

    <el-drawer v-model="policyVisible" title="配置漂移通知设置" size="600px">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="仅在新出现漂移或恢复时发送；同设备同类型在冷却时间内不重复通知。复用平台已配置的通知渠道。"
        style="margin-bottom: 14px"
      />
      <el-form label-width="120px">
        <el-form-item label="启用漂移通知">
          <el-switch v-model="policy.enabled" />
        </el-form-item>
        <el-form-item label="冷却时间">
          <el-input-number v-model="policy.cooldown_minutes" :min="5" :max="10080" :step="30" />
          <span class="netops-policy-unit">分钟</span>
        </el-form-item>
        <el-form-item label="恢复时通知">
          <el-switch v-model="policy.notify_on_recovery" />
        </el-form-item>
      </el-form>
      <div class="netops-detail-toolbar">
        <el-button type="primary" :loading="policySaving" @click="savePolicy">保存策略</el-button>
        <el-button :loading="logLoading" @click="loadNotificationLog">
          <el-icon><RefreshRight /></el-icon>
          刷新记录
        </el-button>
      </div>
      <div class="netops-section-title">最近通知</div>
      <el-table v-loading="logLoading" :data="notificationLog" stripe size="small" max-height="380">
        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ formatTime(row.notified_at) }}</template>
        </el-table-column>
        <el-table-column label="设备" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.hostname || row.device_id }}</template>
        </el-table-column>
        <el-table-column label="类型" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.event_type === 'recovered' ? 'success' : 'warning'">
              {{ row.event_type === 'recovered' ? '恢复' : '漂移' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="发送结果" min-width="180">
          <template #default="{ row }">
            <span v-if="!row.results?.length" class="netops-policy-muted">未返回渠道结果</span>
            <el-tag
              v-for="(result, index) in row.results"
              :key="index"
              size="small"
              :type="result.success ? 'success' : 'danger'"
              style="margin-right: 6px"
            >{{ result.platform || 'channel' }}{{ result.success ? '成功' : '失败' }}</el-tag>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无通知记录" :image-size="70" />
        </template>
      </el-table>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Bell, BellFilled, RefreshRight, Search } from '@element-plus/icons-vue'
import {
  clearDriftDeviceBaseline,
  getConfigDrift,
  getConfigDriftHistory,
  getConfigDriftNotificationPolicy,
  getDriftDeviceDiff,
  listConfigDriftNotifications,
  listDriftDeviceSnapshots,
  previewConfigRollback,
  scanConfigDrift,
  setDriftDeviceBaseline,
  updateConfigDriftNotificationPolicy,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canBackup = computed(() => authStore.hasPermission('netops.config.backup'))
const canManage = computed(() => authStore.hasPermission('netops.config.manage'))

const loading = ref(false)
const scanning = ref(false)
const stats = ref({ total: 0, drifted: 0, compliant: 0, no_baseline: 0, items: [] })
const search = ref('')
const statusFilter = ref('')
let pollTimer = null
let pollCount = 0

const detailVisible = ref(false)
const detailLoading = ref(false)
const activeDevice = ref(null)
const deviceSnapshots = ref([])
const baselineSnapshotId = ref('')
const currentSnapshotId = ref('')
const compareMode = ref('normalized')
const diff = ref({})

const rollbackVisible = ref(false)
const rollbackLoading = ref(false)
const rollbackSelectedLines = ref('')
const rollbackResult = ref(null)
const rollbackSnapshotText = computed(() => {
  const item = deviceSnapshots.value.find((snapshot) => snapshot.id === baselineSnapshotId.value)
  return item ? snapshotLabel(item) : baselineSnapshotId.value
})

const historyVisible = ref(false)
const historyLoading = ref(false)
const historyRows = ref([])
const historyDeviceName = ref('')

const policyVisible = ref(false)
const policySaving = ref(false)
const policy = ref({ enabled: false, cooldown_minutes: 360, notify_on_recovery: false })
const notificationLog = ref([])
const logLoading = ref(false)

const DRIFT_LABELS = { drifted: '存在漂移', compliant: '一致', no_baseline: '无基线', error: '读取失败', unknown: '未知' }
const SOURCE_LABELS = { designated: '指定基线', previous: '上一份快照', explicit: '手动选择' }

const filteredItems = computed(() => {
  const keyword = search.value.trim().toLowerCase()
  return (stats.value.items || []).filter((item) => {
    if (statusFilter.value && item.drift_status !== statusFilter.value) return false
    if (!keyword) return true
    return [item.hostname, item.ip_address, item.device_id]
      .filter(Boolean)
      .some((value) => String(value).toLowerCase().includes(keyword))
  })
})

function driftLabel(value) {
  return DRIFT_LABELS[value] || value || '未知'
}

function driftTagType(value) {
  return { drifted: 'danger', compliant: 'success', no_baseline: 'warning', error: 'danger' }[value] || 'info'
}

function baselineSourceLabel(value) {
  return SOURCE_LABELS[value] || value || '-'
}

function formatTime(value) {
  if (!value) return '-'
  return String(value).replace('T', ' ').replace(/\.\d+/, '').replace(/(Z|[+-]\d{2}:?\d{2})$/, '')
}

function snapshotLabel(item) {
  return `${formatTime(item.timestamp)} · ${item.config_type || 'running'}${item.is_baseline ? ' · 基线' : ''}`
}

async function load() {
  loading.value = true
  try {
    stats.value = await getConfigDrift()
    if (stats.value.scan_in_progress && pollCount < 5) {
      pollCount += 1
      schedulePoll()
    }
  } finally {
    loading.value = false
  }
}

function schedulePoll() {
  clearTimeout(pollTimer)
  pollTimer = setTimeout(load, 3000)
}

async function runScan() {
  scanning.value = true
  try {
    const data = await scanConfigDrift({ force: true })
    stats.value = data
    ElMessage.success('漂移扫描已启动')
    pollCount = 0
    schedulePoll()
  } finally {
    scanning.value = false
  }
}

async function openDetail(row) {
  activeDevice.value = row
  detailVisible.value = true
  detailLoading.value = true
  diff.value = {}
  try {
    const data = await listDriftDeviceSnapshots(row.device_id)
    deviceSnapshots.value = data?.items || []
    const current = deviceSnapshots.value.find((item) => item.id === row.current_snapshot_id) || deviceSnapshots.value[0]
    const baseline = deviceSnapshots.value.find((item) => item.id === row.baseline_snapshot_id)
      || deviceSnapshots.value.find((item) => item.is_baseline)
      || deviceSnapshots.value[1]
    baselineSnapshotId.value = baseline?.id || ''
    currentSnapshotId.value = current?.id || ''
    await loadDiff()
  } finally {
    detailLoading.value = false
  }
}

async function loadDiff() {
  if (!activeDevice.value || !baselineSnapshotId.value || !currentSnapshotId.value) {
    diff.value = {}
    return
  }
  diff.value = await getDriftDeviceDiff(activeDevice.value.device_id, {
    baseline_id: baselineSnapshotId.value,
    current_id: currentSnapshotId.value,
    mode: compareMode.value,
  })
}

function parseLineNumbers(value) {
  const text = String(value || '').trim()
  if (!text) return []
  return text
    .split(/[,\s]+/)
    .filter(Boolean)
    .map((item) => Number(item))
    .filter((item) => Number.isInteger(item) && item > 0)
}

function rollbackRiskLabel(value) {
  return { low: '低', high: '高', critical: '严重' }[value] || '低'
}

function rollbackRiskType(value) {
  return { low: 'success', high: 'warning', critical: 'danger' }[value] || 'info'
}

function openRollbackPreview() {
  rollbackSelectedLines.value = ''
  rollbackResult.value = null
  rollbackVisible.value = true
}

async function submitRollbackPreview() {
  if (!activeDevice.value || !baselineSnapshotId.value) {
    ElMessage.warning('请先选择目标快照')
    return
  }
  rollbackLoading.value = true
  try {
    rollbackResult.value = await previewConfigRollback({
      device_id: activeDevice.value.device_id,
      snapshot_id: baselineSnapshotId.value,
      selected_lines: parseLineNumbers(rollbackSelectedLines.value),
    })
  } finally {
    rollbackLoading.value = false
  }
}

async function setBaseline() {
  await ElMessageBox.confirm('将选中的快照设为该设备的漂移基线？', '设置基线', { type: 'warning' })
  await setDriftDeviceBaseline(activeDevice.value.device_id, { snapshot_id: baselineSnapshotId.value })
  ElMessage.success('基线已更新')
  await openDetail(activeDevice.value)
  await load()
}

async function clearBaseline() {
  await ElMessageBox.confirm('清除指定基线后将回退为与上一份快照比较。', '清除基线', { type: 'warning' })
  await clearDriftDeviceBaseline(activeDevice.value.device_id)
  ElMessage.success('基线已清除')
  await openDetail(activeDevice.value)
  await load()
}

async function loadHistory(row) {
  historyDeviceName.value = row.hostname || row.device_id
  historyVisible.value = true
  historyLoading.value = true
  try {
    const data = await getConfigDriftHistory({ device_id: row.device_id, limit: 200 })
    historyRows.value = data?.items || []
  } finally {
    historyLoading.value = false
  }
}

async function openPolicy() {
  policyVisible.value = true
  policy.value = await getConfigDriftNotificationPolicy()
  await loadNotificationLog()
}

async function savePolicy() {
  policySaving.value = true
  try {
    policy.value = await updateConfigDriftNotificationPolicy({
      enabled: policy.value.enabled,
      cooldown_minutes: policy.value.cooldown_minutes,
      notify_on_recovery: policy.value.notify_on_recovery,
    })
    ElMessage.success('漂移通知策略已保存')
  } finally {
    policySaving.value = false
  }
}

async function loadNotificationLog() {
  logLoading.value = true
  try {
    const data = await listConfigDriftNotifications({ limit: 50 })
    notificationLog.value = data?.items || []
  } finally {
    logLoading.value = false
  }
}

onMounted(load)
onUnmounted(() => clearTimeout(pollTimer))
</script>

<style scoped>
.netops-device-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.netops-device-name {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-device-sub {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.netops-drift-add,
.netops-drift-remove,
.netops-drift-changed {
  display: inline-block;
  min-width: 52px;
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
}

.netops-drift-add {
  color: var(--el-color-success);
}

.netops-drift-remove {
  color: var(--el-color-danger);
}

.netops-drift-changed {
  color: var(--el-color-warning);
}

.netops-detail-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 14px;
}

.netops-section-title {
  margin: 18px 0 10px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-drift-pre {
  max-height: 420px;
  margin: 0;
  padding: 14px 16px;
  overflow: auto;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  background: var(--el-fill-color-lighter);
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
  line-height: 1.6;
}

.netops-drift-pre code {
  display: block;
  white-space: pre;
}

.netops-drift-pre .is-add {
  color: var(--el-color-success);
}

.netops-drift-pre .is-remove {
  color: var(--el-color-danger);
}

.netops-drift-pre .is-hunk {
  color: var(--el-color-primary);
}

.netops-policy-unit {
  margin-left: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.netops-policy-muted {
  font-size: 12px;
  color: var(--el-text-color-placeholder);
}

.netops-rollback-meta {
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.netops-rollback-hint {
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}
</style>