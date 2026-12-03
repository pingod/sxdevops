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
      <el-tabs v-model="activeTab" class="netops-alert-tabs" @tab-change="onTabChange">
        <el-tab-pane label="告警列表" name="list">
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
        </el-tab-pane>

        <el-tab-pane label="关联分析" name="analysis">
          <div class="section-toolbar">
            <div class="toolbar-head">
              <span class="toolbar-title">关联分析与风暴</span>
              <span class="toolbar-desc">只读计算：按关联键聚类、依赖抑制、风暴判定与 RCA 候选，不修改告警状态。</span>
            </div>
            <div class="workbench-card-actions">
              <el-button :loading="analysisLoading" @click="loadAnalysis">
                <el-icon><RefreshRight /></el-icon>
                刷新
              </el-button>
            </div>
          </div>

          <div v-if="analysisError" class="analysis-error">{{ analysisError }}</div>

          <div class="analysis-grid" v-loading="analysisLoading">
            <div class="analysis-card">
              <div class="analysis-card-head">
                <span>风暴判定</span>
                <el-tag size="small" :type="analysis.storm?.is_storm ? 'danger' : 'success'">
                  {{ analysis.storm?.is_storm ? '检测到风暴' : '未触发' }}
                </el-tag>
              </div>
              <div class="analysis-metrics">
                <div><b>{{ analysis.storm?.alert_count ?? 0 }}</b><span>告警数</span></div>
                <div><b>{{ analysis.storm?.site_count ?? 0 }}</b><span>站点数</span></div>
                <div><b>{{ analysis.storm?.type_count ?? 0 }}</b><span>类型数</span></div>
              </div>
              <div class="analysis-sub">
                <span v-if="analysis.storm?.top_sites?.length">
                  高发站点：{{ analysis.storm.top_sites.map((item) => `${item.site_id}(${item.count})`).join('、') }}
                </span>
                <span v-else>当前时间窗内无聚合告警</span>
              </div>
            </div>

            <div class="analysis-card">
              <div class="analysis-card-head">
                <span>依赖抑制</span>
                <el-tag size="small" type="info">{{ suppressedAlerts.length }} 条</el-tag>
              </div>
              <el-empty v-if="!suppressedAlerts.length" description="无被抑制告警" :image-size="60" />
              <ul v-else class="analysis-list">
                <li v-for="item in suppressedAlerts" :key="item.id">
                  <span class="analysis-list-title">{{ item.title || item.id }}</span>
                  <span class="analysis-list-sub">
                    上游 {{ item.root_alert_id }} · {{ item.suppression_type_label }}
                  </span>
                </li>
              </ul>
            </div>
          </div>

          <h4 class="netops-drawer-title">关联关系</h4>
          <el-table :data="analysis.correlations || []" stripe size="small">
            <el-table-column prop="alert_id" label="告警" min-width="160" />
            <el-table-column prop="root_alert_id" label="根告警" min-width="160" />
            <el-table-column label="类型" width="130">
              <template #default="{ row }">
                <el-tag size="small" type="primary">{{ row.correlation_label }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="置信度" width="100">
              <template #default="{ row }">{{ (row.confidence * 100).toFixed(0) }}%</template>
            </el-table-column>
            <el-table-column label="证据" min-width="240">
              <template #default="{ row }">{{ (row.evidence || []).join(' / ') }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="当前时间窗内没有关联告警" :image-size="70" />
            </template>
          </el-table>

          <h4 class="netops-drawer-title">RCA 候选</h4>
          <el-table :data="analysis.rca_candidates || []" stripe size="small">
            <el-table-column prop="alert_id" label="告警" min-width="180" />
            <el-table-column label="置信度" width="110">
              <template #default="{ row }">{{ (row.confidence * 100).toFixed(1) }}%</template>
            </el-table-column>
            <el-table-column label="证据" min-width="240">
              <template #default="{ row }">{{ (row.evidence || []).join(' / ') }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="没有 RCA 候选" :image-size="70" />
            </template>
          </el-table>

          <h4 class="netops-drawer-title">告警风暴快照</h4>
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="stormStatus" style="width: 140px" @change="loadStorms">
                <el-option label="进行中" value="open" />
                <el-option label="已收敛" value="closed" />
                <el-option label="全部" value="all" />
              </el-select>
            </div>
          </div>
          <el-table v-loading="stormsLoading" :data="storms" stripe size="small">
            <el-table-column prop="fingerprint" label="指纹" min-width="200" />
            <el-table-column prop="alert_count" label="告警数" width="90" />
            <el-table-column prop="site_count" label="站点" width="80" />
            <el-table-column prop="type_count" label="类型" width="80" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'open' ? 'danger' : 'success'">
                  {{ row.status_label }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="窗口开始" width="170">
              <template #default="{ row }">{{ formatTime(row.window_start) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无风暴快照" :image-size="70" />
            </template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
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

          <div class="alert-note-block">
            <div class="alert-note-head">
              <span>告警备注</span>
              <span v-if="!canOperate" class="netops-muted">只读</span>
            </div>
            <div v-if="activeAlert.note" class="alert-note-text">{{ activeAlert.note }}</div>
            <div v-else-if="!canOperate" class="netops-muted">暂无备注</div>
            <template v-if="canOperate">
              <el-input
                v-model="noteDraft"
                type="textarea"
                :rows="2"
                maxlength="2000"
                show-word-limit
                placeholder="记录处置备注，保存后写入告警与处理流水"
              />
              <div class="alert-note-actions">
                <el-button
                  size="small"
                  type="primary"
                  plain
                  :disabled="!noteDirty"
                  :loading="noteSaving"
                  @click="saveNote"
                >
                  保存备注
                </el-button>
              </div>
            </template>
          </div>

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

          <h4 class="netops-drawer-title">关联关系</h4>
          <el-table :data="detailCorrelations" size="small" stripe>
            <el-table-column prop="root_alert_id" label="根告警" min-width="160" />
            <el-table-column label="类型" width="130">
              <template #default="{ row }">
                <el-tag size="small" type="primary">{{ row.correlation_label }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="置信度" width="100">
              <template #default="{ row }">{{ (row.confidence * 100).toFixed(0) }}%</template>
            </el-table-column>
            <el-table-column label="证据" min-width="220">
              <template #default="{ row }">{{ (row.evidence || []).join(' / ') || '-' }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无关联记录" :image-size="60" />
            </template>
          </el-table>

          <h4 class="netops-drawer-title">通知投递</h4>
          <div v-if="Object.keys(detailDeliverySummary).length" class="analysis-sub">
            渠道概览：{{ Object.entries(detailDeliverySummary)
              .map(([channel, info]) => `${channel} ${info.status_label}`)
              .join('；') }}
          </div>
          <el-table :data="detailDeliveries" size="small" stripe>
            <el-table-column prop="channel" label="渠道" width="110" />
            <el-table-column prop="event_kind" label="事件" width="110" />
            <el-table-column prop="attempt_no" label="次数" width="80" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'succeeded' ? 'success' : 'danger'">
                  {{ row.status_label }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="接收人" width="90">
              <template #default="{ row }">{{ row.recipient_count ?? 0 }}</template>
            </el-table-column>
            <el-table-column label="错误" min-width="180">
              <template #default="{ row }">{{ row.error_summary || row.error_code || '-' }}</template>
            </el-table-column>
            <el-table-column label="时间" width="170">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无投递记录" :image-size="60" />
            </template>
          </el-table>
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
  updateAlertNote,
  analyzeAlertBatch,
  batchAcknowledgeAlerts,
  batchAssignAlerts,
  getAlert,
  getAlertCorrelations,
  getAlertDeliveries,
  getAlertSummary,
  listAlertStorms,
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
const noteDraft = ref('')
const noteSaving = ref(false)
const actionNote = ref('')

const alertTableRef = ref(null)
const selectedAlerts = ref([])
const batchAckVisible = ref(false)
const batchAssignVisible = ref(false)
const batchSubmitting = ref(false)
const batchAckForm = ref({ status: 'acknowledged', note: '' })
const batchAssignForm = ref({ assignee: '', note: '' })

const activeTab = ref('list')
const analysisLoading = ref(false)
const analysisError = ref('')
const analysis = ref({ alerts: [], correlations: [], rca_candidates: [], storm: null })
const storms = ref([])
const stormsLoading = ref(false)
const stormStatus = ref('open')
const detailCorrelations = ref([])
const detailDeliveries = ref([])
const detailDeliverySummary = ref({})

const suppressedAlerts = computed(
  () => (analysis.value.alerts || []).filter((item) => item.is_suppressed),
)

function analysisPayload() {
  return {
    alerts: items.value.map((row) => ({
      id: row.id,
      device_id: row.device_id || '',
      site_id: row.site_id || '',
      type: row.type || '',
      title: row.title || '',
      severity: row.severity || '',
      source: row.source || '',
      created_at: row.created_at || '',
      correlation_key: row.correlation_key || row.site_id || row.device_id || '',
    })),
  }
}

async function loadAnalysis() {
  if (!items.value.length) {
    analysis.value = { alerts: [], correlations: [], rca_candidates: [], storm: null }
    analysisError.value = '当前页没有告警，先调整筛选条件。'
    return
  }
  analysisLoading.value = true
  analysisError.value = ''
  try {
    const data = await analyzeAlertBatch(analysisPayload())
    analysis.value = {
      alerts: data?.alerts || [],
      correlations: data?.correlations || [],
      rca_candidates: data?.rca_candidates || [],
      storm: data?.storm || null,
    }
  } catch (error) {
    analysisError.value = error?.response?.data?.detail || '关联分析失败'
  } finally {
    analysisLoading.value = false
  }
}

async function loadStorms() {
  stormsLoading.value = true
  try {
    const data = await listAlertStorms({ status: stormStatus.value, limit: 50 })
    storms.value = data?.items || []
  } catch (error) {
    storms.value = []
    ElMessage.error(error?.response?.data?.detail || '读取风暴快照失败')
  } finally {
    stormsLoading.value = false
  }
}

function onTabChange(name) {
  if (name === 'analysis') {
    loadAnalysis()
    loadStorms()
  }
}

async function loadAlertAnalysis(alertId) {
  detailCorrelations.value = []
  detailDeliveries.value = []
  detailDeliverySummary.value = {}
  if (!alertId) return
  const [correlations, deliveries] = await Promise.allSettled([
    getAlertCorrelations(alertId),
    getAlertDeliveries(alertId),
  ])
  if (correlations.status === 'fulfilled') {
    detailCorrelations.value = correlations.value?.items || []
  }
  if (deliveries.status === 'fulfilled') {
    detailDeliveries.value = deliveries.value?.items || []
    detailDeliverySummary.value = deliveries.value?.summary || {}
  }
}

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

const noteDirty = computed(() => {
  const current = String(activeAlert.value?.note || '')
  return noteDraft.value !== current
})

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
    noteDraft.value = String(activeAlert.value?.note || '')
  } finally {
    detailLoading.value = false
  }
  loadAlertAnalysis(row.id)
}

async function saveNote() {
  if (!activeAlert.value?.id) return
  noteSaving.value = true
  try {
    const alert = await updateAlertNote(activeAlert.value.id, noteDraft.value)
    activeAlert.value = alert
    noteDraft.value = String(alert?.note || '')
    const detail = await getAlert(activeAlert.value.id)
    activeAlert.value = detail?.alert || activeAlert.value
    activity.value = detail?.activity || []
    ElMessage.success('备注已保存')
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '保存备注失败')
  } finally {
    noteSaving.value = false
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
.alert-note-block {
  margin: 12px 0;
  padding: 12px 16px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-blank);
}

.alert-note-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
  margin-bottom: 8px;
}

.alert-note-text {
  color: var(--el-text-color-regular);
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
  margin-bottom: 8px;
}

.alert-note-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}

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

.analysis-error {
  margin: 12px 0;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--el-color-danger-light-9);
  color: var(--el-color-danger);
  font-size: 13px;
}

.analysis-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 12px;
  margin: 12px 0 4px;
}

.analysis-card {
  padding: 14px 16px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 10px;
  background: var(--el-fill-color-blank);
}

.analysis-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
  margin-bottom: 10px;
}

.analysis-metrics {
  display: flex;
  gap: 24px;
  margin-bottom: 8px;
}

.analysis-metrics > div {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.analysis-metrics b {
  font-size: 20px;
  line-height: 1.2;
}

.analysis-metrics span {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.analysis-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.analysis-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 180px;
  overflow: auto;
}

.analysis-list-title {
  display: block;
  font-size: 13px;
}

.analysis-list-sub {
  display: block;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-alert-tabs :deep(.el-tabs__header) {
  margin-bottom: 12px;
}
</style>