<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Monitor /></el-icon></span>
          <h2>监控总览</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ overview.health.total_devices || 0 }}</div>
        <div class="stat-label">纳管设备</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ overview.health.online_devices || 0 }}</div>
        <div class="stat-label">在线设备</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ overview.health.average_score ?? '-' }}</div>
        <div class="stat-label">平均健康分</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ overview.alerts.open_total || 0 }}</div>
        <div class="stat-label">开放告警</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">设备健康</span>
          <span class="toolbar-desc">
            接口 {{ overview.interfaces.up }}/{{ overview.interfaces.total }} 在线，
            高利用率 {{ overview.interfaces.high_utilization }} 个，采集异常 {{ overview.health.collection_anomaly_devices || 0 }} 台。
          </span>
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
          <el-input v-model="search" clearable placeholder="搜索设备 / IP / 平台" style="width: 240px" />
          <el-select v-model="healthFilter" clearable placeholder="健康状态" style="width: 140px">
            <el-option label="健康" value="healthy" />
            <el-option label="关注" value="warning" />
            <el-option label="严重" value="critical" />
            <el-option label="未知" value="unknown" />
          </el-select>
          <el-select v-model="availabilityFilter" clearable placeholder="可用性" style="width: 130px">
            <el-option label="在线" value="online" />
            <el-option label="离线" value="offline" />
            <el-option label="未知" value="unknown" />
          </el-select>
        </div>
      </div>

      <el-table v-loading="loading" :data="filteredDevices" stripe @row-click="openDevice">
        <el-table-column label="设备" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.hostname || row.id }}</span>
              <span class="netops-device-sub">{{ row.ip_address || '-' }} · {{ row.platform || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="可用性" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.availability_status === 'online' ? 'success' : 'info'">
              {{ availabilityLabel(row.availability_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="健康" width="150">
          <template #default="{ row }">
            <el-tag size="small" :type="healthTagType(row.health_status)">
              {{ healthLabel(row.health_status) }}
            </el-tag>
            <span class="netops-score">{{ row.health_score ?? '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="开放告警" width="150">
          <template #default="{ row }">
            <span class="netops-alert-counts">
              <span class="is-critical">{{ row.critical_open_alerts }}</span>
              <span class="is-major">{{ row.major_open_alerts }}</span>
              <span class="is-warning">{{ row.warning_open_alerts }}</span>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="接口" width="120">
          <template #default="{ row }">
            {{ row.interface_total - row.interface_down }}/{{ row.interface_total }}
          </template>
        </el-table-column>
        <el-table-column label="采集" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="row.collection_status === 'healthy' ? 'success' : 'warning'">
              {{ collectionLabel(row.collection_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="health_summary" label="摘要" min-width="200" show-overflow-tooltip />
        <template #empty>
          <el-empty description="暂无监控数据" :image-size="80" />
        </template>
      </el-table>
    </div>

    <el-drawer v-model="detailVisible" :title="`设备健康 · ${detail.device?.hostname || ''}`" size="62%">
      <div v-loading="detailLoading">
        <div class="netops-detail-toolbar">
          <el-tag :type="healthTagType(detail.device?.health_status)">
            {{ healthLabel(detail.device?.health_status) }}
          </el-tag>
          <span class="netops-score">健康分 {{ detail.device?.health_score ?? '-' }}</span>
          <span class="netops-device-sub">
            {{ detail.device?.ip_address || '-' }} · {{ detail.device?.platform || '-' }} · {{ detail.device?.site || '-' }}
          </span>
        </div>

        <el-alert
          v-if="detail.device?.health_summary"
          type="info"
          :closable="false"
          show-icon
          :title="detail.device.health_summary"
          style="margin-bottom: 12px"
        />

        <div v-if="(detail.device?.health_reasons || []).length" class="netops-reason-list">
          <span v-for="reason in detail.device.health_reasons" :key="reason" class="netops-reason">
            {{ reason }}
          </span>
        </div>

        <h4 class="netops-drawer-title">接口状态</h4>
        <el-table :data="detail.interfaces || []" size="small" stripe max-height="320">
          <el-table-column prop="name" label="接口" min-width="160" />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="row.status === 'up' ? 'success' : 'info'">{{ row.status || '-' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="入方向利用率" width="130">
            <template #default="{ row }">{{ Number(row.bw_in_pct || 0).toFixed(1) }}%</template>
          </el-table-column>
          <el-table-column label="出方向利用率" width="130">
            <template #default="{ row }">{{ Number(row.bw_out_pct || 0).toFixed(1) }}%</template>
          </el-table-column>
          <el-table-column label="速率" width="140">
            <template #default="{ row }">{{ formatBps(row.in_bps) }} / {{ formatBps(row.out_bps) }}</template>
          </el-table-column>
        </el-table>

        <h4 class="netops-drawer-title">健康趋势</h4>
        <el-table :data="(detail.trend?.series || []).slice(-24)" size="small" stripe max-height="260">
          <el-table-column label="时间" width="170">
            <template #default="{ row }">{{ formatTime(row.ts) }}</template>
          </el-table-column>
          <el-table-column prop="health_status" label="状态" width="100" />
          <el-table-column prop="health_score" label="健康分" width="90" />
          <el-table-column prop="open_alert_count" label="告警" width="80" />
          <el-table-column prop="health_summary" label="摘要" min-width="180" show-overflow-tooltip />
        </el-table>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { Monitor, RefreshRight } from '@element-plus/icons-vue'
import { getMonitoringDevice, getMonitoringOverview } from '@/api/modules/netops'

const loading = ref(false)
const overview = ref({
  health: {},
  interfaces: {},
  alerts: {},
  devices: [],
})
const search = ref('')
const healthFilter = ref('')
const availabilityFilter = ref('')

const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref({ device: null, interfaces: [], trend: { series: [] } })

const filteredDevices = computed(() => {
  const keyword = search.value.trim().toLowerCase()
  return (overview.value.devices || []).filter((row) => {
    if (healthFilter.value && row.health_status !== healthFilter.value) return false
    if (availabilityFilter.value && row.availability_status !== availabilityFilter.value) return false
    if (!keyword) return true
    return [row.hostname, row.ip_address, row.platform, row.site]
      .some(value => String(value || '').toLowerCase().includes(keyword))
  })
})

function healthTagType(status) {
  return {
    healthy: 'success',
    warning: 'warning',
    critical: 'danger',
    unknown: 'info',
  }[status] || 'info'
}

function healthLabel(status) {
  return {
    healthy: '健康',
    warning: '关注',
    critical: '严重',
    unknown: '未知',
  }[status] || '未知'
}

function availabilityLabel(status) {
  return { online: '在线', offline: '离线', unknown: '未知' }[status] || '未知'
}

function collectionLabel(status) {
  return {
    healthy: '正常',
    failed: '失败',
    partial_failed: '部分失败',
    stale: '过期',
    unconfigured: '未配置',
    unknown: '未知',
  }[status] || status || '未知'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function formatBps(value) {
  const number = Number(value || 0)
  if (number >= 1e9) return `${(number / 1e9).toFixed(2)} Gbps`
  if (number >= 1e6) return `${(number / 1e6).toFixed(2)} Mbps`
  if (number >= 1e3) return `${(number / 1e3).toFixed(2)} Kbps`
  return `${number.toFixed(0)} bps`
}

async function load() {
  loading.value = true
  try {
    const { data } = await getMonitoringOverview()
    overview.value = data || {}
  } finally {
    loading.value = false
  }
}

async function openDevice(row) {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = { device: row, interfaces: [], trend: { series: [] } }
  try {
    const { data } = await getMonitoringDevice(row.id)
    detail.value = data || detail.value
  } finally {
    detailLoading.value = false
  }
}

onMounted(load)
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

.netops-score {
  margin-left: 8px;
  font-weight: 600;
}

.netops-alert-counts {
  display: inline-flex;
  gap: 10px;
  font-weight: 600;
}

.netops-alert-counts .is-critical { color: var(--el-color-danger); }
.netops-alert-counts .is-major { color: var(--el-color-warning); }
.netops-alert-counts .is-warning { color: var(--el-color-primary); }

.netops-detail-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.netops-reason-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.netops-reason {
  padding: 4px 10px;
  border-radius: 12px;
  background: var(--el-fill-color-light);
  font-size: 12px;
}

.netops-drawer-title {
  margin: 18px 0 10px;
}
</style>