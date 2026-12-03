<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><TrendCharts /></el-icon></span>
          <h2>设备健康</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.total_devices }}</div>
        <div class="stat-label">纳管设备</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ scoreText }}</div>
        <div class="stat-label">平均健康分</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning is-clickable" @click="drillDown('critical')">
        <div class="stat-value">{{ summary.critical || 0 }}</div>
        <div class="stat-label">严重设备</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.collection_anomaly_devices || 0 }}</div>
        <div class="stat-label">采集异常</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ onlineRateText }}</div>
        <div class="stat-label">在线率</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">设备健康</span>
          <span class="toolbar-desc">复用引擎健康评分展示风险设备、健康分布与历史趋势，不重新计算评分。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" :loading="sampling" @click="sampleNow">立即采样</el-button>
        </div>
      </div>

      <el-alert
        v-if="unavailableMessage"
        type="warning"
        :closable="false"
        show-icon
        :title="unavailableMessage"
        style="margin-bottom: 12px"
      />
      <el-alert
        v-else-if="scopeLimited"
        type="info"
        :closable="false"
        show-icon
        title="当前账号受资源范围限制，仅展示授权站点与设备组内的健康数据。"
        style="margin-bottom: 12px"
      />
      <el-alert
        v-else-if="sampleHint"
        type="info"
        :closable="false"
        show-icon
        :title="sampleHint"
        style="margin-bottom: 12px"
      />

      <el-tabs v-model="activeTab">
        <el-tab-pane label="健康总览" name="overview">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-tag type="success">健康 {{ summary.healthy || 0 }}</el-tag>
              <el-tag type="warning">警告 {{ summary.warning || 0 }}</el-tag>
              <el-tag type="danger">严重 {{ summary.critical || 0 }}</el-tag>
              <el-tag type="info">未知 {{ summary.unknown || 0 }}</el-tag>
            </div>
            <div class="workbench-card-actions">
              <span class="netops-muted">最近采集 {{ formatTime(summary.last_collection_at) }}</span>
            </div>
          </div>

          <el-table
            v-loading="loading"
            :data="topRiskyDevices"
            stripe
            empty-text="暂无设备健康数据"
            @row-click="openDetail"
          >
            <el-table-column label="设备" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.hostname || row.id }}</span>
                  <span class="netops-device-sub">{{ row.ip_address || row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="站点" min-width="120">
              <template #default="{ row }">{{ row.site || '-' }}</template>
            </el-table-column>
            <el-table-column label="健康状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="healthTagType(row.health_status)">
                  {{ healthLabel(row.health_status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="健康分" width="180">
              <template #default="{ row }">
                <el-progress
                  :percentage="healthPercent(row)"
                  :status="healthProgressStatus(row.health_status)"
                  :stroke-width="8"
                />
              </template>
            </el-table-column>
            <el-table-column label="开放告警" width="110">
              <template #default="{ row }">{{ row.open_alert_count || 0 }}</template>
            </el-table-column>
            <el-table-column label="采集状态" width="120">
              <template #default="{ row }">
                <el-tag size="small" :type="collectionTagType(row.collection_status)">
                  {{ collectionLabel(row.collection_status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="可用性" width="100">
              <template #default="{ row }">{{ availabilityLabel(row.availability_status) }}</template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="设备明细" name="devices">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="deviceFilters.health_status" style="width: 120px" @change="reloadDevices">
                <el-option label="全部健康状态" value="all" />
                <el-option label="健康" value="healthy" />
                <el-option label="警告" value="warning" />
                <el-option label="严重" value="critical" />
                <el-option label="未知" value="unknown" />
              </el-select>
              <el-select v-model="deviceFilters.availability_status" style="width: 110px" @change="reloadDevices">
                <el-option label="全部可用性" value="all" />
                <el-option label="在线" value="online" />
                <el-option label="离线" value="offline" />
                <el-option label="未知" value="unknown" />
              </el-select>
              <el-select v-model="deviceFilters.collection_status" style="width: 120px" @change="reloadDevices">
                <el-option label="全部采集状态" value="all" />
                <el-option label="正常" value="healthy" />
                <el-option label="失败" value="failed" />
                <el-option label="部分失败" value="partial_failed" />
                <el-option label="过期" value="stale" />
                <el-option label="未配置" value="unconfigured" />
                <el-option label="未知" value="unknown" />
              </el-select>
              <el-select v-model="deviceFilters.severity" style="width: 120px" @change="reloadDevices">
                <el-option label="全部告警级别" value="all" />
                <el-option label="严重告警" value="critical" />
                <el-option label="重要告警" value="major" />
                <el-option label="警告告警" value="warning" />
              </el-select>
              <el-input
                v-model="deviceFilters.problem_type"
                placeholder="问题类型，如 cpu / timeout"
                clearable
                style="width: 200px"
                @keyup.enter="reloadDevices"
                @clear="reloadDevices"
              />
            </div>
            <div class="workbench-card-actions">
              <el-button :loading="devicesLoading" @click="loadDevices">
                <el-icon><RefreshRight /></el-icon>
                查询
              </el-button>
            </div>
          </div>

          <el-table
            v-loading="devicesLoading"
            :data="healthDevices"
            stripe
            empty-text="没有符合筛选条件的设备"
            @row-click="openDetail"
          >
            <el-table-column label="设备" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.hostname || row.id }}</span>
                  <span class="netops-device-sub">{{ row.ip_address || row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="站点 / 角色" min-width="140">
              <template #default="{ row }">{{ row.site || '-' }} / {{ row.role || '-' }}</template>
            </el-table-column>
            <el-table-column label="健康状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="healthTagType(row.health_status)">
                  {{ healthLabel(row.health_status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="健康分" width="170">
              <template #default="{ row }">
                <el-progress
                  :percentage="healthPercent(row)"
                  :status="healthProgressStatus(row.health_status)"
                  :stroke-width="8"
                />
              </template>
            </el-table-column>
            <el-table-column label="开放告警" width="130">
              <template #default="{ row }">
                严重 {{ row.critical_open_alerts || 0 }} / 重要 {{ row.major_open_alerts || 0 }} / 警告 {{ row.warning_open_alerts || 0 }}
              </template>
            </el-table-column>
            <el-table-column label="采集状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="collectionTagType(row.collection_status)">
                  {{ collectionLabel(row.collection_status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="可用性" width="90">
              <template #default="{ row }">{{ availabilityLabel(row.availability_status) }}</template>
            </el-table-column>
            <el-table-column label="健康摘要" min-width="220">
              <template #default="{ row }">{{ row.health_summary || '-' }}</template>
            </el-table-column>
          </el-table>

          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="devicePage"
              :page-size="deviceLimit"
              :total="deviceTotal"
              layout="total, prev, pager, next"
              @current-change="loadDevices"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="历史趋势" name="history">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="historyHours" style="width: 140px" @change="loadHistory">
                <el-option label="最近 6 小时" :value="6" />
                <el-option label="最近 24 小时" :value="24" />
                <el-option label="最近 3 天" :value="72" />
                <el-option label="最近 7 天" :value="168" />
                <el-option label="最近 30 天" :value="720" />
              </el-select>
              <span class="netops-muted">样本点 {{ history.sample_count || 0 }}</span>
            </div>
            <div class="workbench-card-actions">
              <span class="netops-muted">新增告警 {{ history.new_alerts || 0 }} · 恢复 {{ history.recovered_alerts || 0 }} · 平均 MTTR {{ mttrText }}</span>
            </div>
          </div>
          <div v-show="historySeries.length" ref="historyChartRef" class="netops-trend-canvas" />
          <el-empty v-if="!historySeries.length" description="暂无健康样本，可点「立即采样」生成快照" />
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="detailVisible" size="720px" :title="detailTitle">
      <div v-loading="detailLoading">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="设备">{{ detailDevice.hostname || '-' }}</el-descriptions-item>
          <el-descriptions-item label="地址">{{ detailDevice.ip_address || '-' }}</el-descriptions-item>
          <el-descriptions-item label="站点">{{ detailDevice.site || '-' }}</el-descriptions-item>
          <el-descriptions-item label="平台 / 角色">{{ detailDevice.platform || '-' }} / {{ detailDevice.role || '-' }}</el-descriptions-item>
          <el-descriptions-item label="健康状态">
            <el-tag size="small" :type="healthTagType(detailDevice.health_status)">
              {{ healthLabel(detailDevice.health_status) }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="健康分">{{ detailDevice.health_score ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="可用性">{{ availabilityLabel(detailDevice.availability_status) }}</el-descriptions-item>
          <el-descriptions-item label="采集状态">{{ collectionLabel(detailDevice.collection_status) }}</el-descriptions-item>
          <el-descriptions-item label="开放告警">{{ detailDevice.open_alert_count || 0 }}</el-descriptions-item>
          <el-descriptions-item label="数据置信度">{{ detailDevice.data_confidence ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="健康摘要" :span="2">{{ detailDevice.health_summary || '-' }}</el-descriptions-item>
        </el-descriptions>

        <div class="netops-detail-toolbar">
          <span class="netops-detail-title">健康趋势</span>
          <el-select v-model="detailHours" style="width: 140px" @change="loadDetailTrend">
            <el-option label="最近 24 小时" :value="24" />
            <el-option label="最近 3 天" :value="72" />
            <el-option label="最近 7 天" :value="168" />
          </el-select>
        </div>
        <div v-show="trendSeries.length" ref="detailChartRef" class="netops-trend-canvas" />
        <el-empty v-if="!trendSeries.length" description="暂无该设备的健康样本" />

        <div class="netops-detail-toolbar">
          <span class="netops-detail-title">最近未恢复告警</span>
        </div>
        <el-table :data="recentAlerts" size="small" empty-text="暂无未恢复告警">
          <el-table-column label="级别" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="severityTagType(row.severity)">{{ severityLabel(row.severity) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="title" label="标题" min-width="160" />
          <el-table-column prop="interface_name" label="接口" width="110" />
          <el-table-column label="发生时间" width="170">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
        </el-table>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RefreshRight, TrendCharts } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import { ElMessage } from 'element-plus'
import {
  getDeviceHealthDetail,
  getDeviceHealthHistory,
  getDeviceHealthOverview,
  getDeviceHealthTrend,
  getMonitoringHealthDevices,
  recordHealthSample,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.monitoring.manage'))

const activeTab = ref('overview')
const loading = ref(false)
const sampling = ref(false)
const unavailableMessage = ref('')
const sampleHint = ref('')
const summary = ref({})
const topRiskyDevices = ref([])
const scopeLimited = ref(false)

const deviceFilters = ref({
  health_status: 'all',
  availability_status: 'all',
  collection_status: 'all',
  severity: 'all',
  problem_type: '',
})
const healthDevices = ref([])
const devicesLoading = ref(false)
const deviceTotal = ref(0)
const devicePage = ref(1)
const deviceLimit = 20

const historyHours = ref(24)
const history = ref({})
const historySeries = ref([])
const historyChartRef = ref(null)
let historyChart = null

const detailVisible = ref(false)
const detailLoading = ref(false)
const detailDevice = ref({})
const recentAlerts = ref([])
const detailHours = ref(24)
const trendSeries = ref([])
const detailChartRef = ref(null)
let detailChart = null
const detailTitle = computed(() => `设备健康 · ${detailDevice.value.hostname || detailDevice.value.id || ''}`)

const scoreText = computed(() => {
  const value = summary.value.average_score
  return value == null ? '-' : Number(value).toFixed(1)
})
const onlineRateText = computed(() => {
  const total = Number(summary.value.total_devices || 0)
  if (!total) return '-'
  return `${Math.round((Number(summary.value.online_devices || 0) / total) * 100)}%`
})
const mttrText = computed(() => {
  const value = history.value.avg_mttr_minutes
  return value == null ? '-' : `${value} 分钟`
})

function healthLabel(value) {
  return { healthy: '健康', warning: '警告', critical: '严重', unknown: '未知' }[value] || '未知'
}

function healthTagType(value) {
  return { healthy: 'success', warning: 'warning', critical: 'danger', unknown: 'info' }[value] || 'info'
}

function healthProgressStatus(value) {
  if (value === 'critical') return 'exception'
  if (value === 'warning') return 'warning'
  if (value === 'healthy') return 'success'
  return undefined
}

function healthPercent(row) {
  if (!row || row.health_score == null || row.health_score_available === false) return 0
  return Math.max(0, Math.min(100, Number(row.health_score)))
}

function collectionLabel(value) {
  return {
    healthy: '正常', failed: '失败', partial_failed: '部分失败', stale: '过期',
    unconfigured: '未配置', unknown: '未知',
  }[value] || value || '未知'
}

function collectionTagType(value) {
  if (value === 'healthy') return 'success'
  if (['failed', 'partial_failed', 'stale'].includes(value)) return 'warning'
  return 'info'
}

function availabilityLabel(value) {
  return { online: '在线', offline: '离线', unknown: '未知' }[value] || value || '未知'
}

function severityLabel(value) {
  return { critical: '严重', major: '重要', warning: '警告', info: '提示' }[value] || value || '未知'
}

function severityTagType(value) {
  return { critical: 'danger', major: 'warning', warning: 'warning', info: 'info' }[value] || 'info'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function errorText(error, fallback) {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  return error?.message || fallback
}

async function load() {
  loading.value = true
  unavailableMessage.value = ''
  try {
    const data = await getDeviceHealthOverview()
    summary.value = data?.summary || {}
    topRiskyDevices.value = data?.top_risky_devices || []
    scopeLimited.value = Boolean(data?.scope_limited)
    if (!Number(summary.value.total_devices || 0)) {
      sampleHint.value = canManage.value
        ? '当前范围内暂无设备健康数据，可点击「立即采样」生成快照。'
        : '当前范围内暂无设备健康数据。'
    } else {
      sampleHint.value = ''
    }
  } catch (error) {
    summary.value = {}
    topRiskyDevices.value = []
    if (error?.response?.status === 503) {
      unavailableMessage.value = errorText(error, '健康评分引擎暂不可用。')
    } else {
      ElMessage.error(errorText(error, '加载设备健康总览失败'))
    }
  } finally {
    loading.value = false
  }
}

async function loadDevices() {
  devicesLoading.value = true
  try {
    const params = {
      limit: deviceLimit,
      offset: (devicePage.value - 1) * deviceLimit,
    }
    const filters = deviceFilters.value
    if (filters.health_status && filters.health_status !== 'all') {
      params.health_status = filters.health_status
    }
    if (filters.availability_status && filters.availability_status !== 'all') {
      params.availability_status = filters.availability_status
    }
    if (filters.collection_status && filters.collection_status !== 'all') {
      params.collection_status = filters.collection_status
    }
    if (filters.severity && filters.severity !== 'all') {
      params.severity = filters.severity
    }
    if (filters.problem_type && filters.problem_type.trim()) {
      params.problem_type = filters.problem_type.trim()
    }
    const data = await getMonitoringHealthDevices(params)
    healthDevices.value = data?.items || []
    deviceTotal.value = Number(data?.total || 0)
  } catch (error) {
    healthDevices.value = []
    deviceTotal.value = 0
    ElMessage.error(errorText(error, '加载设备明细失败'))
  } finally {
    devicesLoading.value = false
  }
}

async function reloadDevices() {
  devicePage.value = 1
  await loadDevices()
}

function drillDown(healthStatus) {
  deviceFilters.value.health_status = healthStatus || 'all'
  if (activeTab.value === 'devices') {
    reloadDevices()
  } else {
    activeTab.value = 'devices'
  }
}

async function loadHistory() {
  try {
    const data = await getDeviceHealthHistory({ range_hours: historyHours.value })
    history.value = data || {}
    historySeries.value = data?.series || []
    await nextTick()
    renderHistory()
  } catch (error) {
    history.value = {}
    historySeries.value = []
    ElMessage.error(errorText(error, '加载健康历史失败'))
  }
}

function renderHistory() {
  if (!historyChartRef.value) return
  if (!historyChart) historyChart = echarts.init(historyChartRef.value)
  const rows = historySeries.value
  historyChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['平均健康分', '在线率', '采集成功率'], bottom: 0 },
    grid: { left: 52, right: 56, top: 24, bottom: 56 },
    xAxis: {
      type: 'category',
      data: rows.map(item => formatTime(item.ts)),
      boundaryGap: false,
    },
    yAxis: [
      { type: 'value', name: '分', max: 100 },
      { type: 'value', name: '%', max: 100 },
    ],
    series: [
      {
        name: '平均健康分',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: rows.map(item => item.average_score),
      },
      {
        name: '在线率',
        type: 'line',
        smooth: true,
        showSymbol: false,
        yAxisIndex: 1,
        data: rows.map(item => item.online_rate),
      },
      {
        name: '采集成功率',
        type: 'line',
        smooth: true,
        showSymbol: false,
        yAxisIndex: 1,
        data: rows.map(item => item.collection_success_rate),
      },
    ],
  }, true)
}

function renderDetailTrend() {
  if (!detailChartRef.value) return
  if (!detailChart) detailChart = echarts.init(detailChartRef.value)
  const rows = trendSeries.value
  detailChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['健康分', '开放告警'], bottom: 0 },
    grid: { left: 52, right: 56, top: 24, bottom: 56 },
    xAxis: {
      type: 'category',
      data: rows.map(item => formatTime(item.ts)),
      boundaryGap: false,
    },
    yAxis: [
      { type: 'value', name: '分', max: 100 },
      { type: 'value', name: '条' },
    ],
    series: [
      {
        name: '健康分',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: rows.map(item => item.health_score),
      },
      {
        name: '开放告警',
        type: 'line',
        smooth: true,
        showSymbol: false,
        yAxisIndex: 1,
        data: rows.map(item => item.open_alert_count),
      },
    ],
  }, true)
}

async function openDetail(row) {
  detailVisible.value = true
  detailDevice.value = row || {}
  recentAlerts.value = []
  trendSeries.value = []
  detailLoading.value = true
  try {
    const data = await getDeviceHealthDetail(row.id)
    detailDevice.value = data?.device || row || {}
    recentAlerts.value = data?.recent_open_alerts || []
    await loadDetailTrend()
  } catch (error) {
    ElMessage.error(errorText(error, '加载设备健康详情失败'))
  } finally {
    detailLoading.value = false
  }
}

async function loadDetailTrend() {
  const deviceId = detailDevice.value.id
  if (!deviceId) return
  try {
    const data = await getDeviceHealthTrend(deviceId, { range_hours: detailHours.value })
    trendSeries.value = data?.series || []
    await nextTick()
    renderDetailTrend()
  } catch (error) {
    trendSeries.value = []
    ElMessage.error(errorText(error, '加载设备健康趋势失败'))
  }
}

async function sampleNow() {
  sampling.value = true
  try {
    const result = await recordHealthSample()
    ElMessage.success(`已采样 ${result?.sample_count ?? 0} 台设备`)
    await Promise.all([load(), activeTab.value === 'history' ? loadHistory() : Promise.resolve()])
  } catch (error) {
    ElMessage.error(errorText(error, '采样失败'))
  } finally {
    sampling.value = false
  }
}

watch(activeTab, async (tab) => {
  if (tab === 'devices') {
    await loadDevices()
  }
  if (tab === 'history') {
    if (!historySeries.value.length) await loadHistory()
    await nextTick()
    renderHistory()
  }
})

function handleResize() {
  historyChart?.resize()
  detailChart?.resize()
}

onMounted(() => {
  load()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  historyChart?.dispose()
  historyChart = null
  detailChart?.dispose()
  detailChart = null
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

.netops-muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-detail-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 18px 0 10px;
}

.netops-detail-title {
  font-weight: 600;
}

.netops-trend-canvas {
  width: 100%;
  height: 320px;
}

.audit-card.is-clickable {
  cursor: pointer;
  transition: box-shadow 0.2s ease;
}

.audit-card.is-clickable:hover {
  box-shadow: 0 0 0 1px var(--el-color-warning-light-5) inset;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>
