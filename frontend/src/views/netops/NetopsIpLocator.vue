<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Guide /></el-icon></span>
          <h2>IP 定位</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ endpointStats.total }}</div>
        <div class="stat-label">活跃终端</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ arpStats.total }}</div>
        <div class="stat-label">ARP 条目</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ arpStats.out_of_scope_total || 0 }}</div>
        <div class="stat-label">域外采集设备</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--danger': locateResult && !locateResult.found }">
        <div class="stat-value">{{ locateResult ? (locateResult.found ? '已定位' : '未命中') : '-' }}</div>
        <div class="stat-label">最近定位</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane label="IP 定位" name="locate">
          <div class="netops-locate-bar">
            <el-input
              v-model="targetIp"
              placeholder="输入 IPv4 / IPv6 地址，例如 10.20.0.15"
              clearable
              style="max-width: 360px"
              @keyup.enter="locate"
            />
            <el-checkbox v-model="forceRefresh">强制刷新</el-checkbox>
            <el-button v-if="canLocate" type="primary" :loading="locating" @click="locate">开始定位</el-button>
            <span class="netops-device-sub">定位会优先读取事实库缓存，未命中时按需连接网络设备采集 ARP / MAC 表。</span>
          </div>

          <template v-if="locateResult">
            <el-descriptions :column="4" border size="small">
              <el-descriptions-item label="目标 IP">{{ locateResult.target_ip }}</el-descriptions-item>
              <el-descriptions-item label="命中">{{ locateResult.found ? '是' : '否' }}</el-descriptions-item>
              <el-descriptions-item label="MAC">{{ locateResult.mac_display || locateResult.mac || '-' }}</el-descriptions-item>
              <el-descriptions-item label="ARP 来源">{{ locateResult.arp_source?.device_name || locateResult.arp_source?.device || '-' }}</el-descriptions-item>
              <el-descriptions-item label="接入设备">{{ locateResult.context?.l2?.switch_name || '-' }}</el-descriptions-item>
              <el-descriptions-item label="端口">{{ locateResult.context?.l2?.port || '-' }}</el-descriptions-item>
              <el-descriptions-item label="VLAN">{{ locateResult.context?.l2?.vlan || '-' }}</el-descriptions-item>
              <el-descriptions-item label="端口可信度">{{ locateResult.context?.l2?.port_confidence || '-' }}</el-descriptions-item>
              <el-descriptions-item label="地址类型">{{ locateResult.context?.address?.network_type || locateResult.address_role || '-' }}</el-descriptions-item>
              <el-descriptions-item label="前缀">{{ locateResult.prefix_info?.prefix || locateResult.context?.address?.prefix || '-' }}</el-descriptions-item>
              <el-descriptions-item label="缓存命中">{{ locateResult.cache?.arp_cache_hit ? '是' : '否' }}</el-descriptions-item>
              <el-descriptions-item label="定位时间">{{ formatTime(locateResult.timestamp) }}</el-descriptions-item>
            </el-descriptions>

            <h4 class="netops-drawer-title">定位位置</h4>
            <el-table :data="locateResult.locations || []" size="small" stripe>
              <el-table-column label="设备" min-width="180">
                <template #default="{ row }">{{ row.switch_name || row.switch_id || '-' }}</template>
              </el-table-column>
              <el-table-column prop="port" label="端口" width="160" />
              <el-table-column prop="vlan" label="VLAN" width="100" />
              <el-table-column label="类型" width="160">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.is_uplink ? 'info' : 'success'">{{ row.type || '-' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="note" label="说明" min-width="260" />
              <template #empty><el-empty description="未发现接入位置" :image-size="70" /></template>
            </el-table>

            <div v-if="locateResult.errors?.length" class="netops-locate-errors">
              <el-alert
                v-for="(item, index) in locateResult.errors"
                :key="index"
                :title="typeof item === 'string' ? item : (item.message || JSON.stringify(item))"
                type="warning"
                :closable="false"
                show-icon
              />
            </div>
          </template>
          <el-empty v-else description="输入 IP 地址开始定位" :image-size="90" />
        </el-tab-pane>

        <el-tab-pane label="终端清单" name="endpoints">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="endpointKeyword" clearable placeholder="搜索 IP / MAC / 主机名" style="width: 260px" />
              <span class="netops-device-sub">共 {{ endpointStats.total }} 个活跃终端</span>
            </div>
            <div class="workbench-card-actions">
              <el-button :loading="loading.endpoints" @click="loadEndpoints">刷新</el-button>
            </div>
          </div>
          <el-table v-loading="loading.endpoints" :data="filteredEndpoints" size="small" stripe max-height="560">
            <el-table-column prop="ip" label="IP" width="150" />
            <el-table-column prop="mac" label="MAC" width="160" />
            <el-table-column label="主机名 / 厂商" min-width="190">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.hostname || '-' }}</span>
                  <span class="netops-device-sub">{{ [row.vendor, row.os_type].filter(Boolean).join(' / ') || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="接入设备 / 端口" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.device_name || row.switch_id || '-' }}</span>
                  <span class="netops-device-sub">{{ row.switch_port || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="VLAN / VRF" width="140">
              <template #default="{ row }">{{ [row.vlan, row.vrf].filter(Boolean).join(' / ') || '-' }}</template>
            </el-table-column>
            <el-table-column label="站点" min-width="140">
              <template #default="{ row }">{{ row.site_name || row.site || '-' }}</template>
            </el-table-column>
            <el-table-column prop="confidence" label="置信度" width="100" />
            <el-table-column label="最近发现" width="170">
              <template #default="{ row }">{{ formatTime(row.last_seen) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无终端事实" :image-size="70" /></template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="ARP 表" name="arp">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="arpKeyword" clearable placeholder="搜索 IP / MAC / 设备" style="width: 260px" />
              <span class="netops-device-sub">共 {{ arpStats.total }} 条，TTL {{ arpStats.ttl_seconds || '-' }} 秒</span>
            </div>
            <div class="workbench-card-actions">
              <el-button :loading="loading.arp" @click="loadArp">刷新</el-button>
            </div>
          </div>
          <el-table v-loading="loading.arp" :data="filteredArp" size="small" stripe max-height="560">
            <el-table-column prop="ip" label="IP" width="150" />
            <el-table-column prop="mac" label="MAC" width="160" />
            <el-table-column label="设备 / 接口" min-width="210">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.device_name || row.device_id || '-' }}</span>
                  <span class="netops-device-sub">{{ row.interface || row.interface_name || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="vlan_id" label="VLAN" width="100" />
            <el-table-column prop="source" label="来源" width="120" />
            <el-table-column label="采集范围" width="120">
              <template #default="{ row }">
                <el-tag size="small" :type="row.collection_scope === 'out_of_scope' ? 'warning' : 'info'">{{ row.collection_scope || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at || row.last_seen || row.cached_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无 ARP 事实" :image-size="70" /></template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Guide } from '@element-plus/icons-vue'
import { getArpTable, listNetworkEndpoints, locateIp } from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canLocate = computed(() => authStore.hasPermission('netops.locate.operate'))

const activeTab = ref('locate')
const targetIp = ref('')
const forceRefresh = ref(false)
const locating = ref(false)
const locateResult = ref(null)
const loading = reactive({ endpoints: false, arp: false })
const loaded = reactive({ endpoints: false, arp: false })
const endpointStats = reactive({ total: 0 })
const arpStats = reactive({ total: 0, out_of_scope_total: 0, ttl_seconds: 0 })
const endpoints = ref([])
const arpEntries = ref([])
const endpointKeyword = ref('')
const arpKeyword = ref('')

const filteredEndpoints = computed(() => {
  const keyword = endpointKeyword.value.trim().toLowerCase()
  if (!keyword) return endpoints.value
  return endpoints.value.filter((row) => ['ip', 'mac', 'hostname', 'device_name', 'site_name']
    .some((key) => String(row[key] || '').toLowerCase().includes(keyword)))
})

const filteredArp = computed(() => {
  const keyword = arpKeyword.value.trim().toLowerCase()
  if (!keyword) return arpEntries.value
  return arpEntries.value.filter((row) => ['ip', 'mac', 'device_name', 'device_id', 'interface']
    .some((key) => String(row[key] || '').toLowerCase().includes(keyword)))
})

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function locate() {
  if (!targetIp.value.trim()) return ElMessage.warning('请输入目标 IP')
  locating.value = true
  try {
    const { data } = await locateIp({
      target_ip: targetIp.value.trim(),
      force_refresh: forceRefresh.value,
    })
    locateResult.value = data
    if (!data?.found) ElMessage.warning('未定位到该 IP 的接入位置')
  } catch (error) {
    ElMessage.error(errorMessage(error, 'IP 定位失败'))
  } finally {
    locating.value = false
  }
}

async function loadEndpoints() {
  loading.endpoints = true
  try {
    const { data } = await listNetworkEndpoints()
    endpoints.value = data?.entries || []
    endpointStats.total = data?.total ?? endpoints.value.length
    loaded.endpoints = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载终端清单失败'))
  } finally {
    loading.endpoints = false
  }
}

async function loadArp() {
  loading.arp = true
  try {
    const { data } = await getArpTable()
    arpEntries.value = data?.entries || []
    arpStats.total = data?.total ?? arpEntries.value.length
    arpStats.out_of_scope_total = data?.out_of_scope_total || 0
    arpStats.ttl_seconds = data?.ttl_seconds || 0
    loaded.arp = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 ARP 表失败'))
  } finally {
    loading.arp = false
  }
}

function onTabChange(name) {
  if (name === 'endpoints' && !loaded.endpoints) loadEndpoints()
  if (name === 'arp' && !loaded.arp) loadArp()
}

onMounted(() => {
  loadEndpoints()
})
</script>

<style scoped>
.netops-device-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.netops-device-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-locate-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 0 16px;
  flex-wrap: wrap;
}

.netops-drawer-title {
  margin: 20px 0 12px;
}

.netops-locate-errors {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 16px;
}
</style>