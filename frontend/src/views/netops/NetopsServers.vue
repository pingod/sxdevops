<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Cpu /></el-icon></span>
          <h2>服务器资产</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ total }}</div>
        <div class="stat-label">资产总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ managedCount }}</div>
        <div class="stat-label">已纳管</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ siteCount }}</div>
        <div class="stat-label">覆盖站点</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ vendorCount }}</div>
        <div class="stat-label">厂商数量</div>
      </div>
    </div>

    <div class="netops-hint-strip">
      <span class="netops-hint-dot"></span>
      服务器资产为只读视图，数据来自物理资产台账；凭据、密码与指纹字段不会在此页面返回。
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">服务器台账</span>
          <span class="toolbar-desc">按资产类型、站点、生命周期与关键词检索物理服务器。</span>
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
            placeholder="搜索主机名、资产编号、序列号或 IP"
            style="width: 280px"
            @keyup.enter="reload"
            @clear="reload"
          />
          <el-select v-model="filters.asset_type" style="width: 140px" @change="reload">
            <el-option label="服务器" value="server" />
            <el-option label="网络设备" value="network_device" />
            <el-option label="全部类型" value="all" />
          </el-select>
          <el-select v-model="filters.site_id" clearable filterable placeholder="站点" style="width: 160px" @change="reload">
            <el-option
              v-for="site in options.sites"
              :key="site.id"
              :label="site.site_name || site.site_code || site.id"
              :value="site.id"
            />
          </el-select>
          <el-select v-model="filters.lifecycle_status" clearable placeholder="生命周期" style="width: 140px" @change="reload">
            <el-option v-for="item in options.lifecycle_statuses" :key="item" :label="item" :value="item" />
          </el-select>
          <el-select v-model="filters.vendor" clearable filterable placeholder="厂商" style="width: 130px" @change="reload">
            <el-option v-for="item in options.vendors" :key="item" :label="item" :value="item" />
          </el-select>
          <el-button @click="reload">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" row-key="id" stripe @row-click="openDetail">
        <el-table-column label="主机名 / 资产编号" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.hostname || row.asset_tag || row.id }}</span>
              <span class="netops-device-sub">{{ row.asset_tag || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="厂商 / 型号" min-width="160">
          <template #default="{ row }">{{ [row.vendor, row.model].filter(Boolean).join(' / ') || '-' }}</template>
        </el-table-column>
        <el-table-column prop="management_ip" label="管理 IP" width="140">
          <template #default="{ row }">{{ row.management_ip || '-' }}</template>
        </el-table-column>
        <el-table-column label="站点" min-width="140">
          <template #default="{ row }">{{ row.site_name || row.site_code || '-' }}</template>
        </el-table-column>
        <el-table-column label="机架" width="130">
          <template #default="{ row }">{{ rackText(row) }}</template>
        </el-table-column>
        <el-table-column label="生命周期" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="lifecycleTag(row.lifecycle_status)">{{ row.lifecycle_status || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="纳管" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.is_managed ? 'success' : 'info'">{{ row.is_managed ? '已纳管' : '未纳管' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openDetail(row)">详情</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无服务器资产" :image-size="80" />
        </template>
      </el-table>

      <div class="workbench-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @size-change="reload"
          @current-change="load"
        />
      </div>
    </div>

    <el-drawer v-model="detailVisible" title="服务器资产详情" size="520px">
      <div v-if="detail" class="server-detail">
        <div class="server-detail-head">
          <div>
            <div class="server-detail-title">{{ detail.hostname || detail.asset_tag || detail.id }}</div>
            <div class="server-detail-sub">{{ detail.asset_tag || '-' }}</div>
          </div>
          <el-tag :type="lifecycleTag(detail.lifecycle_status)">{{ detail.lifecycle_status || '-' }}</el-tag>
        </div>

        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="资产类型">{{ detail.asset_type || '-' }}</el-descriptions-item>
          <el-descriptions-item label="厂商 / 型号">{{ [detail.vendor, detail.model].filter(Boolean).join(' / ') || '-' }}</el-descriptions-item>
          <el-descriptions-item label="序列号">{{ detail.serial_number || '-' }}</el-descriptions-item>
          <el-descriptions-item label="管理 IP">{{ detail.management_ip || '-' }}</el-descriptions-item>
          <el-descriptions-item label="业务 IP">{{ detail.business_ip || '-' }}</el-descriptions-item>
          <el-descriptions-item label="站点">{{ detail.site_name || detail.site_code || '-' }}</el-descriptions-item>
          <el-descriptions-item label="机架">{{ rackText(detail) }}</el-descriptions-item>
          <el-descriptions-item label="角色 / 分类">{{ [detail.device_role, detail.device_category].filter(Boolean).join(' / ') || '-' }}</el-descriptions-item>
          <el-descriptions-item label="平台">{{ detail.platform || '-' }}</el-descriptions-item>
          <el-descriptions-item label="连接方式">{{ detail.connection_method || '-' }}</el-descriptions-item>
          <el-descriptions-item label="纳管状态">{{ detail.is_managed ? '已纳管' : '未纳管' }}</el-descriptions-item>
          <el-descriptions-item label="功率 / 高度">{{ powerText(detail) }}</el-descriptions-item>
          <el-descriptions-item label="维保到期">{{ detail.warranty_expiry || '-' }}</el-descriptions-item>
          <el-descriptions-item label="最近确认">{{ formatTime(detail.last_confirmed_at) }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatTime(detail.updated_at) }}</el-descriptions-item>
          <el-descriptions-item label="备注">{{ detail.notes || '-' }}</el-descriptions-item>
        </el-descriptions>

        <div class="server-detail-section">
          <div class="server-detail-section-title">关联设备</div>
          <div v-if="detail.device_id" class="server-detail-muted">设备 ID：{{ detail.device_id }}</div>
          <div v-else class="server-detail-muted">该资产尚未关联到网络设备记录。</div>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Cpu, RefreshRight } from '@element-plus/icons-vue'
import { getServerAsset, getServerAssetOptions, listServerAssets } from '@/api/modules/netops'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const options = ref({ asset_types: [], statuses: [], lifecycle_statuses: [], vendors: [], sites: [] })
const filters = ref({ keyword: '', asset_type: 'server', site_id: '', lifecycle_status: '', vendor: '' })

const detailVisible = ref(false)
const detail = ref(null)

const managedCount = computed(() => rows.value.filter((row) => row.is_managed).length)
const siteCount = computed(() => new Set(rows.value.map((row) => row.site_id).filter(Boolean)).size)
const vendorCount = computed(() => new Set(rows.value.map((row) => row.vendor).filter(Boolean)).size)

function errorText(error, fallback) {
  const detailText = error?.response?.data?.detail
  if (typeof detailText === 'string') return detailText
  return error?.message || fallback
}

function lifecycleTag(value) {
  return {
    production: 'success',
    staging: 'warning',
    maintenance: 'warning',
    retired: 'info',
    decommissioned: 'info',
  }[value] || 'info'
}

function rackText(row) {
  if (!row) return '-'
  const rack = row.rack || row.rack_id || ''
  const unit = row.rack_unit || row.rack_position || ''
  if (!rack && !unit) return '-'
  return [rack, unit].filter(Boolean).join(' / ')
}

function powerText(row) {
  if (!row) return '-'
  const power = row.power_watts ? `${row.power_watts} W` : ''
  const height = row.u_height ? `${row.u_height}U` : ''
  return [power, height].filter(Boolean).join(' / ') || '-'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function loadOptions() {
  try {
    const data = await getServerAssetOptions()
    options.value = {
      asset_types: data?.asset_types || [],
      statuses: data?.statuses || [],
      lifecycle_statuses: data?.lifecycle_statuses || [],
      vendors: data?.vendors || [],
      sites: data?.sites || [],
    }
  } catch (error) {
    ElMessage.error(errorText(error, '加载筛选选项失败'))
  }
}

async function load() {
  loading.value = true
  try {
    const params = {
      page: page.value,
      page_size: pageSize.value,
      offset: (page.value - 1) * pageSize.value,
      keyword: filters.value.keyword || '',
      asset_type: filters.value.asset_type || 'server',
      site_id: filters.value.site_id || '',
      lifecycle_status: filters.value.lifecycle_status || '',
      vendor: filters.value.vendor || '',
    }
    const data = await listServerAssets(params)
    rows.value = data?.items || []
    total.value = data?.total || 0
  } catch (error) {
    rows.value = []
    total.value = 0
    ElMessage.error(errorText(error, '加载服务器资产失败'))
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

async function openDetail(row) {
  if (!row?.id) return
  detail.value = row
  detailVisible.value = true
  try {
    const data = await getServerAsset(row.id)
    if (data) detail.value = data
  } catch (error) {
    ElMessage.error(errorText(error, '加载资产详情失败'))
  }
}

onMounted(() => {
  loadOptions()
  load()
})
</script>

<style scoped>
.netops-hint-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.netops-hint-dot {
  flex: 0 0 auto;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--el-color-primary);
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

.server-detail {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.server-detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.server-detail-title {
  font-size: 16px;
  font-weight: 600;
}

.server-detail-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.server-detail-section {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.server-detail-section-title {
  font-weight: 600;
}

.server-detail-muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>
