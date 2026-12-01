<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><TrendCharts /></el-icon></span>
          <h2>容量规划</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ overview.total_devices || 0 }}</div>
        <div class="stat-label">在线设备</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ overview.avg_cpu ?? '-' }}%</div>
        <div class="stat-label">平均 CPU</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ overview.avg_memory ?? '-' }}%</div>
        <div class="stat-label">平均内存</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ forecast.total_warnings || 0 }}</div>
        <div class="stat-label">容量风险设备</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">容量规划</span>
          <span class="toolbar-desc">基于接口遥测 P95 利用率、CPU、内存、错误与丢包计算容量评分。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <el-alert
        v-if="forecast.telemetry_available === false"
        type="info"
        :closable="false"
        show-icon
        title="接口遥测汇总表暂无数据，趋势与风险评分需要先完成接口采集。"
        style="margin-bottom: 12px"
      />

      <el-tabs v-model="activeTab">
        <el-tab-pane label="风险设备" name="risk">
          <el-table v-loading="loading" :data="forecast.items || []" stripe @row-click="openTrend">
            <el-table-column label="设备" min-width="190">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.hostname || row.device_id }}</span>
                  <span class="netops-device-sub">{{ row.ip_address || '-' }} · {{ row.platform || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="风险" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="riskTagType(row.risk_level)">{{ riskLabel(row.risk_level) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="capacity_score" label="评分" width="80" />
            <el-table-column label="CPU / 内存" width="130">
              <template #default="{ row }">{{ row.cpu }}% / {{ row.memory }}%</template>
            </el-table-column>
            <el-table-column label="最高 P95" width="110">
              <template #default="{ row }">{{ row.peak_link_util }}%</template>
            </el-table-column>
            <el-table-column prop="worst_interface" label="瓶颈接口" min-width="150" />
            <el-table-column label="原因" min-width="220">
              <template #default="{ row }">{{ (row.reasons || []).join('；') }}</template>
            </el-table-column>
            <el-table-column label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openTrend(row)">趋势</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无容量风险" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="接口热点" name="hot">
          <el-table :data="overview.hot_interfaces || []" stripe>
            <el-table-column label="设备" min-width="170">
              <template #default="{ row }">{{ row.hostname || row.device_id }}</template>
            </el-table-column>
            <el-table-column prop="interface_name" label="接口" min-width="160" />
            <el-table-column label="平均入 / 出" width="140">
              <template #default="{ row }">
                {{ Number(row.avg_in_util || 0).toFixed(1) }}% / {{ Number(row.avg_out_util || 0).toFixed(1) }}%
              </template>
            </el-table-column>
            <el-table-column label="峰值入 / 出" width="140">
              <template #default="{ row }">
                {{ Number(row.peak_in_util || 0).toFixed(1) }}% / {{ Number(row.peak_out_util || 0).toFixed(1) }}%
              </template>
            </el-table-column>
            <el-table-column label="带宽" width="120">
              <template #default="{ row }">{{ Number(row.bandwidth_mbps || 0).toFixed(0) }} Mbps</template>
            </el-table-column>
            <template #empty>
              <el-empty description="近 1 小时没有高利用率接口" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="高负载设备" name="devices">
          <div class="netops-two-column">
            <div>
              <h4 class="netops-drawer-title">CPU ≥ 80%</h4>
              <el-table :data="overview.high_cpu_devices || []" size="small" stripe>
                <el-table-column prop="hostname" label="设备" min-width="150" />
                <el-table-column prop="cpu_usage" label="CPU" width="80" />
                <el-table-column prop="platform" label="平台" width="120" />
              </el-table>
            </div>
            <div>
              <h4 class="netops-drawer-title">内存 ≥ 80%</h4>
              <el-table :data="overview.high_memory_devices || []" size="small" stripe>
                <el-table-column prop="hostname" label="设备" min-width="150" />
                <el-table-column prop="memory_usage" label="内存" width="80" />
                <el-table-column prop="platform" label="平台" width="120" />
              </el-table>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane label="快照历史" name="snapshots">
          <div class="netops-detail-toolbar">
            <el-select v-model="snapshotDays" style="width: 140px" @change="loadSnapshotTrend">
              <el-option label="最近 7 天" :value="7" />
              <el-option label="最近 30 天" :value="30" />
              <el-option label="最近 90 天" :value="90" />
            </el-select>
            <el-button v-if="canManage" type="primary" :loading="snapshotSaving" @click="captureSnapshot">
              立即生成快照
            </el-button>
            <span class="netops-device-sub">调度器每天 02:17 自动生成一次；同一日期只保留一条自动快照。</span>
          </div>
          <div ref="snapshotChartRef" class="netops-trend-canvas" />
          <el-table v-loading="snapshotLoading" :data="snapshots" stripe style="margin-top: 12px">
            <el-table-column type="expand">
              <template #default="{ row }">
                <div class="netops-snapshot-detail">
                  <span>风险分布：{{ riskSummaryText(row.summary) }}</span>
                  <span>热点接口：{{ row.summary?.hot_interface_count ?? 0 }}</span>
                  <span>Top 风险：{{ topRiskText(row.summary) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="snapshot_date" label="日期" width="120" />
            <el-table-column label="生成时间" width="180">
              <template #default="{ row }">{{ formatTime(row.captured_at) }}</template>
            </el-table-column>
            <el-table-column label="来源" width="100">
              <template #default="{ row }">{{ row.source === 'scheduled' ? '自动' : '手动' }}</template>
            </el-table-column>
            <el-table-column label="在线设备" width="100">
              <template #default="{ row }">{{ row.summary?.total_devices ?? '-' }}</template>
            </el-table-column>
            <el-table-column label="平均 CPU / 内存" width="150">
              <template #default="{ row }">{{ row.summary?.avg_cpu ?? '-' }}% / {{ row.summary?.avg_memory ?? '-' }}%</template>
            </el-table-column>
            <el-table-column label="高负载设备" width="130">
              <template #default="{ row }">{{ (row.summary?.high_cpu_count || 0) + (row.summary?.high_memory_count || 0) }}</template>
            </el-table-column>
            <el-table-column label="风险设备" width="110">
              <template #default="{ row }">{{ row.summary?.risk_device_count ?? 0 }}</template>
            </el-table-column>
            <el-table-column prop="created_by" label="创建人" width="120" />
            <template #empty>
              <el-empty description="暂无容量快照" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="trendVisible" :title="`容量趋势 · ${trend.hostname || ''}`" size="70%" @opened="renderTrend">
      <div v-loading="trendLoading">
        <div class="netops-detail-toolbar">
          <el-select v-model="activeInterface" style="width: 300px" @change="renderTrend">
            <el-option
              v-for="item in trend.interfaces || []"
              :key="item.interface_name"
              :label="item.interface_name"
              :value="item.interface_name"
            />
          </el-select>
          <el-tag v-if="activeEntry" :type="riskTagType(activeEntry.risk_level)">
            {{ riskLabel(activeEntry.risk_level) }}
          </el-tag>
          <span v-if="activeEntry" class="netops-device-sub">
            评分 {{ activeEntry.capacity_score }} · 当前 P95 {{ activeEntry.current_p95_util }}%
            · 80% 预计 {{ activeEntry.days_to_80 ?? '未触发' }} 天
          </span>
        </div>

        <div ref="trendChartRef" class="netops-trend-canvas" />

        <el-descriptions v-if="trend.chassis_spec" :column="3" border size="small" style="margin-top: 12px">
          <el-descriptions-item label="端口数">{{ trend.chassis_spec.ports_count }}</el-descriptions-item>
          <el-descriptions-item label="端口带宽">{{ trend.chassis_spec.ports_bandwidth_gbps }} Gbps</el-descriptions-item>
          <el-descriptions-item label="交换容量">{{ trend.chassis_spec.switching_capacity_gbps }} Gbps</el-descriptions-item>
          <el-descriptions-item label="最大转发容量">{{ trend.chassis_spec.max_forwarding_capacity_gbps }} Gbps</el-descriptions-item>
          <el-descriptions-item label="收敛比">{{ trend.chassis_spec.oversubscription_ratio }}</el-descriptions-item>
          <el-descriptions-item label="瓶颈">{{ trend.chassis_spec.bottleneck_type }}</el-descriptions-item>
        </el-descriptions>

        <el-table :data="trend.interfaces || []" size="small" stripe style="margin-top: 12px">
          <el-table-column prop="interface_name" label="接口" min-width="220" />
          <el-table-column prop="current_p95_util" label="当前 P95" width="100" />
          <el-table-column prop="capacity_score" label="评分" width="80" />
          <el-table-column label="风险" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="riskTagType(row.risk_level)">{{ riskLabel(row.risk_level) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="days_to_80" label="到 80%" width="90" />
          <el-table-column prop="days_to_95" label="到 95%" width="90" />
          <el-table-column prop="packet_loss_rate" label="丢包率" width="100" />
        </el-table>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { RefreshRight, TrendCharts } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import {
  createCapacitySnapshot,
  getCapacityDeviceTrend,
  getCapacityForecast,
  getCapacityOverview,
  getCapacitySnapshotTrend,
  listCapacitySnapshots,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.capacity.manage'))

const loading = ref(false)
const activeTab = ref('risk')
const overview = ref({})
const forecast = ref({ items: [], total_warnings: 0 })

const trendVisible = ref(false)
const trendLoading = ref(false)
const trend = ref({ interfaces: [] })
const activeInterface = ref('')
const trendChartRef = ref(null)
let trendChart = null

const snapshotDays = ref(30)
const snapshots = ref([])
const snapshotLoading = ref(false)
const snapshotSaving = ref(false)
const snapshotChartRef = ref(null)
let snapshotChart = null

const activeEntry = computed(
  () => (trend.value.interfaces || []).find(item => item.interface_name === activeInterface.value),
)

function riskTagType(level) {
  return {
    healthy: 'success',
    warning: 'warning',
    high: 'warning',
    critical: 'danger',
  }[level] || 'info'
}

function riskLabel(level) {
  return {
    healthy: '健康',
    warning: '关注',
    high: '高风险',
    critical: '严重',
  }[level] || level || '-'
}

async function load() {
  loading.value = true
  try {
    const [overviewResult, forecastResult] = await Promise.all([
      getCapacityOverview(),
      getCapacityForecast(),
    ])
    overview.value = overviewResult.data || {}
    forecast.value = forecastResult.data || { items: [] }
  } finally {
    loading.value = false
  }
}

async function openTrend(row) {
  trendVisible.value = true
  trendLoading.value = true
  activeInterface.value = ''
  try {
    const data = await getCapacityDeviceTrend(row.device_id, { days: 30, top_n: 5 })
    trend.value = data || { interfaces: [] }
    activeInterface.value = data?.interfaces?.[0]?.interface_name || ''
    await nextTick()
    renderTrend()
  } finally {
    trendLoading.value = false
  }
}

function renderTrend() {
  if (!trendChartRef.value || !activeEntry.value) return
  if (!trendChart) trendChart = echarts.init(trendChartRef.value)
  const entry = activeEntry.value
  const historyDates = (entry.trends || []).map(item => item.date)
  const forecastDates = (entry.forecast_30d || []).map(item => item.date)
  const rawValues = (entry.trends || []).map(item => Number(item.avg_in_util || 0))
  const smoothValues = (entry.trends || []).map(item => Number(item.avg_out_util || 0))
  const predicted = new Array(historyDates.length - 1).fill(null)
  predicted.push(rawValues[rawValues.length - 1] ?? 0)
  ;(entry.forecast_30d || []).forEach(item => predicted.push(Number(item.predicted_util || 0)))
  trendChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['实际 P95', '平滑趋势', '预测利用率'], bottom: 0 },
    grid: { left: 48, right: 24, top: 24, bottom: 48 },
    xAxis: {
      type: 'category',
      data: [...historyDates, ...forecastDates],
      boundaryGap: false,
    },
    yAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%' } },
    series: [
      { name: '实际 P95', type: 'line', smooth: true, showSymbol: false, data: rawValues },
      { name: '平滑趋势', type: 'line', smooth: true, showSymbol: false, data: smoothValues },
      {
        name: '预测利用率',
        type: 'line',
        smooth: true,
        showSymbol: false,
        lineStyle: { type: 'dashed' },
        data: predicted,
      },
    ],
  }, true)
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function riskSummaryText(summary) {
  const counts = summary?.risk_counts || {}
  const parts = Object.entries(counts).map(([key, value]) => `${riskLabel(key)} ${value}`)
  return parts.length ? parts.join(' / ') : '无'
}

function topRiskText(summary) {
  const items = summary?.top_risk_devices || []
  if (!items.length) return '无'
  return items.map(item => `${item.hostname || item.device_id}（${item.capacity_score}）`).join('、')
}

async function loadSnapshots() {
  snapshotLoading.value = true
  try {
    const data = await listCapacitySnapshots({ limit: 60 })
    snapshots.value = data?.items || []
  } finally {
    snapshotLoading.value = false
  }
}

async function loadSnapshotTrend() {
  const data = await getCapacitySnapshotTrend({ days: snapshotDays.value })
  await nextTick()
  renderSnapshotTrend(data)
}

function renderSnapshotTrend(payload) {
  if (!snapshotChartRef.value) return
  if (!snapshotChart) snapshotChart = echarts.init(snapshotChartRef.value)
  const rows = payload?.items || []
  snapshotChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['平均 CPU', '平均内存', '风险设备'], bottom: 0 },
    grid: { left: 48, right: 48, top: 24, bottom: 48 },
    xAxis: { type: 'category', data: rows.map(item => item.snapshot_date), boundaryGap: false },
    yAxis: [
      { type: 'value', name: '%', max: 100 },
      { type: 'value', name: '设备', minInterval: 1 },
    ],
    dataZoom: [{ type: 'inside', start: 0, end: 100 }],
    series: [
      { name: '平均 CPU', type: 'line', smooth: true, showSymbol: false, data: rows.map(item => item.avg_cpu) },
      { name: '平均内存', type: 'line', smooth: true, showSymbol: false, data: rows.map(item => item.avg_memory) },
      { name: '风险设备', type: 'bar', yAxisIndex: 1, data: rows.map(item => item.risk_device_count) },
    ],
  }, true)
}

async function captureSnapshot() {
  snapshotSaving.value = true
  try {
    await createCapacitySnapshot()
    ElMessage.success('容量快照已生成')
    await Promise.all([loadSnapshots(), loadSnapshotTrend()])
  } catch (error) {
    const detail = error?.response?.data?.detail
    ElMessage.error(detail || '生成容量快照失败')
  } finally {
    snapshotSaving.value = false
  }
}

watch(activeTab, (tab) => {
  if (tab === 'snapshots') {
    loadSnapshots()
    loadSnapshotTrend()
  }
})

function handleResize() {
  trendChart?.resize()
  snapshotChart?.resize()
}

onMounted(() => {
  load()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  trendChart?.dispose()
  trendChart = null
  snapshotChart?.dispose()
  snapshotChart = null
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

.netops-trend-canvas {
  width: 100%;
  height: 360px;
}

.netops-two-column {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.netops-drawer-title {
  margin: 0 0 10px;
}

.netops-snapshot-detail {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  padding: 4px 12px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>