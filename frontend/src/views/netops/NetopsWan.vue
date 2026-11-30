<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Connection /></el-icon></span>
          <h2>WAN 链路</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.total_links || 0 }}</div>
        <div class="stat-label">WAN 链路</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ summary.healthy_links || 0 }}</div>
        <div class="stat-label">健康链路</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ summary.active_alerts || 0 }}</div>
        <div class="stat-label">活跃告警</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ summary.max_util_pct == null ? '-' : Number(summary.max_util_pct).toFixed(1) + '%' }}</div>
        <div class="stat-label">最高利用率</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">WAN 链路列表</span>
          <span class="toolbar-desc">链路状态与利用率来自最近的 WAN 采集结果；点击行查看历史趋势与告警事件。</span>
        </div>
        <div class="workbench-card-actions">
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
            placeholder="搜索链路 / 接口 / 站点"
            style="width: 240px"
            @keyup.enter="applyFilters"
          />
          <el-input v-model="filters.provider" clearable placeholder="运营商" style="width: 150px" @keyup.enter="applyFilters" />
          <el-select v-model="filters.health_status" clearable placeholder="健康状态" style="width: 140px">
            <el-option label="健康" value="healthy" />
            <el-option label="异常" value="degraded" />
            <el-option label="中断" value="down" />
            <el-option label="未知" value="unknown" />
          </el-select>
          <el-button type="primary" @click="applyFilters">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="items" stripe @row-click="openLink">
        <el-table-column label="链路" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.link_name }}</span>
              <span class="netops-device-sub">{{ row.site_name || row.site_id || '-' }} · {{ row.interface_name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="provider" label="运营商" width="120" />
        <el-table-column label="角色" width="110">
          <template #default="{ row }">{{ linkRoleLabel(row.link_role) }}</template>
        </el-table-column>
        <el-table-column label="健康" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="healthTagType(row.health_status)">
              {{ healthLabel(row.health_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="下行 / 上行利用率" width="160">
          <template #default="{ row }">
            {{ formatPercent(row.download_util_pct) }} / {{ formatPercent(row.upload_util_pct) }}
          </template>
        </el-table-column>
        <el-table-column label="下行 / 上行速率" width="170">
          <template #default="{ row }">
            {{ formatBps(row.download_bps) }} / {{ formatBps(row.upload_bps) }}
          </template>
        </el-table-column>
        <el-table-column prop="active_alert_count" label="告警" width="80" />
        <el-table-column label="采样时间" width="170">
          <template #default="{ row }">{{ formatTime(row.sampled_at) }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无 WAN 链路" :image-size="80" />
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

    <el-drawer v-model="detailVisible" :title="`WAN 链路 · ${activeLink?.link_name || ''}`" size="68%" @opened="renderHistory">
      <div v-loading="detailLoading">
        <template v-if="activeLink">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="站点">{{ activeLink.site_name || activeLink.site_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="接口">{{ activeLink.interface_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="运营商">{{ activeLink.provider || '-' }}</el-descriptions-item>
            <el-descriptions-item label="类型">{{ activeLink.link_type || '-' }}</el-descriptions-item>
            <el-descriptions-item label="角色">{{ linkRoleLabel(activeLink.link_role) }}</el-descriptions-item>
            <el-descriptions-item label="公网 IP">{{ activeLink.public_ip || '-' }}</el-descriptions-item>
            <el-descriptions-item label="合同下行">{{ formatBps(activeLink.contracted_download_bps) }}</el-descriptions-item>
            <el-descriptions-item label="合同上行">{{ formatBps(activeLink.contracted_upload_bps) }}</el-descriptions-item>
            <el-descriptions-item label="健康">{{ healthLabel(activeLink.health_status) }}</el-descriptions-item>
          </el-descriptions>

          <div class="netops-detail-toolbar" style="margin-top: 16px">
            <el-select v-model="historyHours" style="width: 140px" @change="loadHistory">
              <el-option label="最近 6 小时" :value="6" />
              <el-option label="最近 24 小时" :value="24" />
              <el-option label="最近 7 天" :value="168" />
            </el-select>
            <span class="netops-device-sub">
              分辨率 {{ historyResolution }} · 采样点 {{ (history.history || []).length }}
            </span>
          </div>

          <div ref="historyChartRef" class="netops-trend-canvas" />

          <h4 class="netops-drawer-title">告警事件</h4>
          <el-table :data="history.events || []" size="small" stripe max-height="260">
            <el-table-column label="级别" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="severityTagType(row.severity)">{{ row.severity || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="code" label="类型" width="140" />
            <el-table-column prop="message" label="消息" min-width="220" show-overflow-tooltip />
            <el-table-column label="开始" width="170">
              <template #default="{ row }">{{ formatTime(row.started_at) }}</template>
            </el-table-column>
            <el-table-column label="结束" width="170">
              <template #default="{ row }">{{ formatTime(row.ended_at) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无告警事件" :image-size="60" />
            </template>
          </el-table>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { Connection, RefreshRight } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import { getWanLinkHistory, listWanLinks } from '@/api/modules/netops'

const loading = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const summary = ref({})
const filters = ref({ keyword: '', provider: '', health_status: '' })

const detailVisible = ref(false)
const detailLoading = ref(false)
const activeLink = ref(null)
const historyHours = ref(24)
const history = ref({ history: [], events: [] })
const historyChartRef = ref(null)
let historyChart = null

const historyResolution = computed(() => {
  const minutes = Number(history.value?.history_minutes || 0)
  if (!minutes) return '-'
  return minutes <= 60 ? '1 分钟' : minutes <= 1440 ? '5 分钟' : '15 分钟'
})

function healthTagType(status) {
  return {
    healthy: 'success',
    degraded: 'warning',
    down: 'danger',
    unknown: 'info',
  }[status] || 'info'
}

function healthLabel(status) {
  return {
    healthy: '健康',
    degraded: '异常',
    down: '中断',
    unknown: '未知',
  }[status] || status || '未知'
}

function linkRoleLabel(role) {
  return {
    standalone: '单链路',
    primary: '主链路',
    backup: '备份链路',
    load_balanced: '负载均衡',
  }[role] || role || '-'
}

function severityTagType(severity) {
  return {
    critical: 'danger',
    major: 'warning',
    warning: 'primary',
    info: 'info',
  }[severity] || 'info'
}

function formatPercent(value) {
  if (value == null) return '-'
  return `${Number(value).toFixed(1)}%`
}

function formatBps(value) {
  const number = Number(value || 0)
  if (number >= 1e9) return `${(number / 1e9).toFixed(2)} Gbps`
  if (number >= 1e6) return `${(number / 1e6).toFixed(2)} Mbps`
  if (number >= 1e3) return `${(number / 1e3).toFixed(2)} Kbps`
  return `${number.toFixed(0)} bps`
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function load() {
  loading.value = true
  try {
    const { data } = await listWanLinks({
      ...filters.value,
      page: page.value,
      page_size: pageSize.value,
    })
    items.value = data?.items || []
    total.value = data?.total || 0
    summary.value = data?.summary || {}
  } finally {
    loading.value = false
  }
}

function applyFilters() {
  page.value = 1
  load()
}

async function openLink(row) {
  detailVisible.value = true
  activeLink.value = row
  historyHours.value = 24
  await loadHistory()
}

async function loadHistory() {
  if (!activeLink.value) return
  detailLoading.value = true
  try {
    const { data } = await getWanLinkHistory(activeLink.value.id, {
      history_hours: historyHours.value,
    })
    history.value = data || { history: [], events: [] }
    await nextTick()
    renderHistory()
  } finally {
    detailLoading.value = false
  }
}

function renderHistory() {
  if (!historyChartRef.value) return
  if (!historyChart) historyChart = echarts.init(historyChartRef.value)
  const rows = history.value.history || []
  historyChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['下行利用率', '上行利用率'], bottom: 0 },
    grid: { left: 48, right: 24, top: 24, bottom: 48 },
    xAxis: {
      type: 'category',
      data: rows.map(row => formatTime(row.sampled_at)),
      boundaryGap: false,
    },
    yAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%' } },
    dataZoom: [{ type: 'inside', start: 0, end: 100 }],
    series: [
      {
        name: '下行利用率',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: rows.map(row => Number(row.download_util_pct || 0)),
      },
      {
        name: '上行利用率',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: rows.map(row => Number(row.upload_util_pct || 0)),
      },
    ],
  }, true)
}

function handleResize() {
  historyChart?.resize()
}

onMounted(() => {
  load()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  historyChart?.dispose()
  historyChart = null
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
  height: 320px;
}

.netops-drawer-title {
  margin: 18px 0 10px;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>