<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><DataAnalysis /></el-icon></span>
          <h2>运行报表</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--success': dashboard.sla_availability >= 99.9, 'audit-card--warning': dashboard.sla_availability > 0 && dashboard.sla_availability < 99.9 }">
        <div class="stat-value">{{ formatPercent(dashboard.sla_availability) }}</div>
        <div class="stat-label">SLA 可用率</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ formatMinutes(dashboard.avg_mttr_minutes) }}</div>
        <div class="stat-label">平均 MTTR</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ formatMinutes(dashboard.avg_mtta_minutes) }}</div>
        <div class="stat-label">平均 MTTA</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ trendIncidents }}</div>
        <div class="stat-label">近 14 天事件</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">运行质量趋势</span>
          <span class="toolbar-desc">趋势图固定展示最近 14 天的严重事件数与平均恢复时长，可切换统计区间。</span>
        </div>
        <div class="workbench-card-actions">
          <el-select v-model="range" style="width: 120px" @change="load">
            <el-option label="近 7 天" value="7d" />
            <el-option label="近 30 天" value="30d" />
          </el-select>
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>
      <div ref="trendRef" v-loading="loading" class="netops-report-chart"></div>
    </div>

    <div class="netops-report-grid">
      <div class="workbench-card release-content-card">
        <div class="section-toolbar">
          <div class="toolbar-head">
            <span class="toolbar-title">告警热点设备</span>
            <span class="toolbar-desc">近 7 天告警数量 Top 5，右侧为每日告警分布。</span>
          </div>
        </div>
        <el-table v-loading="loading" :data="dashboard.top_alerting" empty-text="近 7 天暂无告警">
          <el-table-column label="设备" min-width="180">
            <template #default="{ row }">
              <div class="netops-device-cell">
                <span class="netops-device-name">{{ row.name || '-' }}</span>
                <span class="netops-device-sub">{{ row.ip || '未登记 IP' }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="alerts" label="告警数" width="90" />
          <el-table-column prop="owner" label="负责人" min-width="120" />
          <el-table-column label="7 日分布" width="120">
            <template #default="{ row }">
              <div class="netops-report-spark">
                <span
                  v-for="(value, index) in sparkBars(row.spark)"
                  :key="index"
                  :style="{ height: `${value}%` }"
                ></span>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div class="workbench-card release-content-card">
        <div class="section-toolbar">
          <div class="toolbar-head">
            <span class="toolbar-title">资源消费 Top 5</span>
            <span class="toolbar-desc">在线设备 CPU / 内存使用率与近 24 小时接口带宽峰值。</span>
          </div>
        </div>
        <el-table v-loading="loading" :data="dashboard.top_consumers" empty-text="暂无资源指标">
          <el-table-column label="设备" min-width="180">
            <template #default="{ row }">
              <div class="netops-device-cell">
                <span class="netops-device-name">{{ row.name || '-' }}</span>
                <span class="netops-device-sub">{{ row.ip || '未登记 IP' }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="指标" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="metricTagType(row.metric)">{{ metricLabel(row.metric) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="利用率" min-width="180">
            <template #default="{ row }">
              <div class="netops-report-usage">
                <div class="bar"><i :style="{ width: `${Math.min(100, Number(row.value) || 0)}%` }"></i></div>
                <span>{{ Number(row.value || 0).toFixed(row.metric === 'BW' ? 2 : 1) }}{{ row.unit || '%' }}</span>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { DataAnalysis, RefreshRight } from '@element-plus/icons-vue'
import { getReportsDashboard } from '@/api/modules/netops'
import echarts from '@/lib/echarts'

const range = ref('7d')
const loading = ref(false)
const trendRef = ref(null)
let chart = null

const dashboard = reactive({
  sla_availability: 0,
  avg_mttr_minutes: 0,
  avg_mtta_minutes: 0,
  incident_trend: [],
  top_alerting: [],
  top_consumers: [],
})

const trendIncidents = computed(() => dashboard.incident_trend.reduce((total, item) => total + (Number(item.incidents) || 0), 0))

function formatPercent(value) {
  return `${Number(value || 0).toFixed(2)}%`
}
function formatMinutes(value) {
  const minutes = Number(value || 0)
  if (minutes >= 60) return `${(minutes / 60).toFixed(1)} 小时`
  return `${minutes.toFixed(1)} 分钟`
}
function metricLabel(metric) {
  const labels = { CPU: 'CPU', MEM: '内存', BW: '带宽' }
  return labels[metric] || metric || '-'
}
function metricTagType(metric) {
  const types = { CPU: 'primary', MEM: 'success', BW: 'warning' }
  return types[metric] || 'info'
}
function sparkBars(spark) {
  const values = Array.isArray(spark) ? spark.map((item) => Number(item) || 0) : []
  const max = Math.max(1, ...values)
  return values.map((item) => (item ? Math.max(12, Math.round((item / max) * 100)) : 4))
}

function renderChart() {
  if (!chart) return
  const dates = dashboard.incident_trend.map((item) => item.date)
  const incidents = dashboard.incident_trend.map((item) => Number(item.incidents) || 0)
  const mttr = dashboard.incident_trend.map((item) => Number(item.mttr) || 0)
  chart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['事件数', 'MTTR (分钟)'], top: 0, right: 0 },
    grid: { left: 48, right: 56, top: 44, bottom: 32 },
    xAxis: {
      type: 'category',
      data: dates,
      axisTick: { show: false },
      axisLabel: { formatter: (value) => String(value || '').slice(5) },
    },
    yAxis: [
      { type: 'value', name: '事件数', minInterval: 1 },
      { type: 'value', name: 'MTTR (分钟)' },
    ],
    series: [
      {
        name: '事件数',
        type: 'bar',
        barMaxWidth: 18,
        itemStyle: { color: '#3370ff', borderRadius: [4, 4, 0, 0] },
        data: incidents,
      },
      {
        name: 'MTTR (分钟)',
        type: 'line',
        yAxisIndex: 1,
        smooth: true,
        symbolSize: 6,
        itemStyle: { color: '#ff8800' },
        areaStyle: { color: 'rgba(255, 136, 0, 0.08)' },
        data: mttr,
      },
    ],
  }, true)
}

function handleResize() {
  chart?.resize()
}

async function load() {
  loading.value = true
  try {
    const data = await getReportsDashboard({ range: range.value })
    Object.assign(dashboard, {
      sla_availability: Number(data?.sla_availability || 0),
      avg_mttr_minutes: Number(data?.avg_mttr_minutes || 0),
      avg_mtta_minutes: Number(data?.avg_mtta_minutes || 0),
      incident_trend: Array.isArray(data?.incident_trend) ? data.incident_trend : [],
      top_alerting: Array.isArray(data?.top_alerting) ? data.top_alerting : [],
      top_consumers: Array.isArray(data?.top_consumers) ? data.top_consumers : [],
    })
    await nextTick()
    renderChart()
  } catch (error) {
    // 错误提示由请求层统一处理，这里保留上一次成功数据。
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  if (trendRef.value) {
    chart = echarts.init(trendRef.value)
  }
  window.addEventListener('resize', handleResize)
  load()
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
.netops-report-chart {
  width: 100%;
  height: 320px;
}

.netops-report-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
  gap: 16px;
  margin-top: 16px;
}

.netops-report-spark {
  display: flex;
  align-items: flex-end;
  gap: 2px;
  height: 26px;
}

.netops-report-spark span {
  flex: 1;
  min-width: 3px;
  background: #ff8800;
  border-radius: 2px 2px 0 0;
  opacity: 0.85;
}

.netops-report-usage {
  display: flex;
  align-items: center;
  gap: 10px;
}

.netops-report-usage .bar {
  flex: 1;
  height: 6px;
  background: var(--el-fill-color-light);
  border-radius: 999px;
  overflow: hidden;
}

.netops-report-usage .bar i {
  display: block;
  height: 100%;
  background: #3370ff;
  border-radius: 999px;
}

.netops-report-usage span {
  min-width: 60px;
  text-align: right;
  color: var(--el-text-color-regular);
}
</style>