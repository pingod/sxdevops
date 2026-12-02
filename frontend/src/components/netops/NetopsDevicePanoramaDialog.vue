<template>
  <el-dialog
    v-model="visible"
    :title="`设备全息视图 · ${device.hostname || device.ip_address || ''}`"
    width="1100px"
    top="6vh"
    destroy-on-close
  >
    <div class="panorama-toolbar">
      <el-input
        v-model="keyword"
        clearable
        placeholder="按 IP / MAC / 接口 / VLAN 过滤"
        style="width: 260px"
        @keyup.enter="search"
        @clear="search"
      />
      <el-input
        v-model="highlightPort"
        clearable
        placeholder="端口，如 Gi0/1"
        style="width: 170px"
        @keyup.enter="search"
        @clear="search"
      />
      <el-button :loading="loading" @click="search">查询</el-button>
      <el-button @click="load">刷新</el-button>
      <span class="panorama-hint">只读查询，不修改设备、接口或 IPAM 数据。</span>
    </div>

    <el-alert
      v-if="error"
      type="error"
      :title="error"
      :closable="false"
      show-icon
      class="panorama-alert"
    />

    <el-tabs v-model="activeTab" v-loading="loading">
      <el-tab-pane label="概览" name="overview">
        <el-descriptions v-if="identity" :column="3" border size="small">
          <el-descriptions-item label="主机名">{{ identity.hostname || '-' }}</el-descriptions-item>
          <el-descriptions-item label="管理 IP">{{ identity.canonical_mgmt_ip || '-' }}</el-descriptions-item>
          <el-descriptions-item label="状态">{{ identity.status || '-' }}</el-descriptions-item>
          <el-descriptions-item label="厂商 / 平台">{{ [identity.vendor, identity.platform].filter(Boolean).join(' / ') || '-' }}</el-descriptions-item>
          <el-descriptions-item label="型号">{{ identity.model || '-' }}</el-descriptions-item>
          <el-descriptions-item label="序列号">{{ identity.serial_number || '-' }}</el-descriptions-item>
          <el-descriptions-item label="角色">{{ identity.role || '-' }}</el-descriptions-item>
          <el-descriptions-item label="站点">{{ identity.site_name || identity.site_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="运行时长">{{ identity.uptime || '-' }}</el-descriptions-item>
          <el-descriptions-item label="VSYS">{{ identity.vsys_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="HA 角色">{{ identity.ha_role || '-' }}</el-descriptions-item>
          <el-descriptions-item label="HA 集群">{{ identity.ha_cluster_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="基础 MAC">{{ identity.base_mac || '-' }}</el-descriptions-item>
          <el-descriptions-item label="实体唯一键" :span="2">{{ identity.entity_uid || '-' }}</el-descriptions-item>
        </el-descriptions>

        <div class="panorama-stats">
          <div class="panorama-stat">
            <div class="panorama-stat-value">{{ data?.l3_total ?? 0 }}</div>
            <div class="panorama-stat-label">L3 接口</div>
          </div>
          <div class="panorama-stat">
            <div class="panorama-stat-value">{{ arpPreview.arp_total || 0 }}</div>
            <div class="panorama-stat-label">ARP 记录</div>
          </div>
          <div class="panorama-stat">
            <div class="panorama-stat-value">{{ arpPreview.mac_total || 0 }}</div>
            <div class="panorama-stat-label">MAC 记录</div>
          </div>
          <div class="panorama-stat">
            <div class="panorama-stat-value">{{ neighbors.length }}</div>
            <div class="panorama-stat-label">拓扑邻居</div>
          </div>
        </div>

        <el-empty v-if="!identity" description="暂无设备身份数据" :image-size="70" />
      </el-tab-pane>

      <el-tab-pane label="L3 接口" name="l3">
        <el-alert
          v-if="data?.l3_truncated"
          type="warning"
          :closable="false"
          show-icon
          :title="`仅展示前 ${l3Interfaces.length} 条，共 ${data.l3_total} 条。`"
          class="panorama-alert"
        />
        <el-table
          :data="l3Interfaces"
          size="small"
          max-height="520"
          border
          :row-class-name="l3RowClass"
        >
          <el-table-column prop="interface_name" label="接口" min-width="130" />
          <el-table-column label="IP / 掩码" min-width="160">
            <template #default="{ row }">
              {{ row.prefix_length != null ? `${row.ip_address}/${row.prefix_length}` : row.ip_address }}
            </template>
          </el-table-column>
          <el-table-column prop="vrf" label="VRF" width="110" />
          <el-table-column prop="encap_vlan_id" label="VLAN" width="80" />
          <el-table-column label="状态" width="120">
            <template #default="{ row }">
              <el-tag size="small" :type="statusTagType(row)">{{ row.admin_status }}/{{ row.oper_status }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="interface_type" label="类型" width="110" show-overflow-tooltip />
          <el-table-column prop="duplex" label="双工" width="80" />
          <el-table-column prop="description" label="描述" min-width="150" show-overflow-tooltip />
          <el-table-column prop="source" label="来源" width="110" />
          <template #empty>
            <el-empty description="暂无 L3 接口数据" :image-size="70" />
          </template>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="端口诊断" name="port">
        <template v-if="diagnostics">
          <el-descriptions :column="4" border size="small">
            <el-descriptions-item label="命中端口">{{ diagnostics.interface_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="管理 / 协议">{{ diagnostics.admin_status }} / {{ diagnostics.oper_status }}</el-descriptions-item>
            <el-descriptions-item label="协商速率">{{ formatSpeed(diagnostics.speed_bps) }}</el-descriptions-item>
            <el-descriptions-item label="双工">{{ diagnostics.duplex || '-' }}</el-descriptions-item>
            <el-descriptions-item label="端口模式">{{ diagnostics.switchport_mode || '-' }}</el-descriptions-item>
            <el-descriptions-item label="Access VLAN">{{ diagnostics.access_vlan ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="封装 VLAN">{{ diagnostics.encap_vlan_id ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="聚合组">{{ diagnostics.channel_group ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="描述" :span="4">{{ diagnostics.description || '-' }}</el-descriptions-item>
          </el-descriptions>
        </template>
        <el-empty
          v-else
          description="输入端口名称后点击查询，可查看该端口的扩展诊断信息"
          :image-size="70"
        />
      </el-tab-pane>

      <el-tab-pane label="ARP/MAC" name="arp_mac">
        <div class="panorama-section-head">
          <span>ARP 表（{{ arpPreview.arp_total || 0 }}）</span>
        </div>
        <el-table :data="arpPreview.arp || []" size="small" max-height="260" border>
          <el-table-column prop="ip" label="IP" min-width="130" />
          <el-table-column prop="mac" label="MAC" min-width="150" />
          <el-table-column prop="interface" label="接口" min-width="120" />
          <el-table-column prop="vlan" label="VLAN" width="80" />
          <el-table-column label="观测时间" min-width="160">
            <template #default="{ row }">{{ formatTime(row.observed_at) }}</template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无 ARP 记录" :image-size="60" />
          </template>
        </el-table>
        <div class="panorama-pagination">
          <el-pagination
            layout="total, sizes, prev, pager, next"
            :total="arpPreview.arp_total || 0"
            :current-page="arpPage"
            :page-size="pageSize"
            :page-sizes="[10, 20, 50, 100]"
            @current-change="changeArpPage"
            @size-change="changePageSize"
          />
        </div>

        <div class="panorama-section-head">
          <span>MAC 表（{{ arpPreview.mac_total || 0 }}）</span>
        </div>
        <el-table :data="arpPreview.mac || []" size="small" max-height="260" border>
          <el-table-column prop="mac" label="MAC" min-width="150" />
          <el-table-column prop="interface" label="接口" min-width="120" />
          <el-table-column prop="vlan" label="VLAN" width="80" />
          <el-table-column prop="type" label="类型" width="100" />
          <el-table-column label="更新时间" min-width="160">
            <template #default="{ row }">{{ formatTime(row.last_updated) }}</template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无 MAC 记录" :image-size="60" />
          </template>
        </el-table>
        <div class="panorama-pagination">
          <el-pagination
            layout="total, sizes, prev, pager, next"
            :total="arpPreview.mac_total || 0"
            :current-page="macPage"
            :page-size="pageSize"
            :page-sizes="[10, 20, 50, 100]"
            @current-change="changeMacPage"
            @size-change="changePageSize"
          />
        </div>
      </el-tab-pane>

      <el-tab-pane label="拓扑邻居" name="neighbors">
        <el-table :data="neighbors" size="small" max-height="520" border>
          <el-table-column prop="local_port" label="本端端口" min-width="130" />
          <el-table-column prop="peer_hostname" label="邻居设备" min-width="160" show-overflow-tooltip />
          <el-table-column prop="peer_port" label="邻居端口" min-width="130" />
          <el-table-column prop="protocol" label="发现协议" width="110" />
          <el-table-column label="最近发现" min-width="160">
            <template #default="{ row }">{{ formatTime(row.last_seen) }}</template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无拓扑邻居" :image-size="60" />
          </template>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <template #footer>
      <span class="panorama-footer">数据来自已落库接口、ARP/MAC 观测与拓扑链路，不发起在线探测。</span>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { getDevicePanorama } from '@/api/modules/netops'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  device: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const activeTab = ref('overview')
const loading = ref(false)
const error = ref('')
const data = ref(null)
const keyword = ref('')
const highlightPort = ref('')
const arpPage = ref(1)
const macPage = ref(1)
const pageSize = ref(10)

const identity = computed(() => data.value?.asset_identity || null)
const l3Interfaces = computed(() => data.value?.l3_interfaces || [])
const diagnostics = computed(() => data.value?.target_port_diagnostics || null)
const arpPreview = computed(() => data.value?.arp_mac_preview || {})
const neighbors = computed(() => data.value?.topology_neighbors || [])

watch(
  () => props.modelValue,
  (value) => {
    if (!value) return
    activeTab.value = 'overview'
    keyword.value = ''
    highlightPort.value = ''
    arpPage.value = 1
    macPage.value = 1
    data.value = null
    error.value = ''
    load()
  },
)

async function load() {
  if (!props.device?.id || loading.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = await getDevicePanorama(props.device.id, {
      highlight_port: highlightPort.value.trim(),
      q: keyword.value.trim(),
      arp_page: arpPage.value,
      arp_page_size: pageSize.value,
      mac_page: macPage.value,
      mac_page_size: pageSize.value,
    })
  } catch (err) {
    error.value = err?.response?.data?.detail || '设备全息视图加载失败'
    data.value = null
  } finally {
    loading.value = false
  }
}

function search() {
  arpPage.value = 1
  macPage.value = 1
  load()
}

function changeArpPage(page) {
  arpPage.value = page
  load()
}

function changeMacPage(page) {
  macPage.value = page
  load()
}

function changePageSize(size) {
  pageSize.value = size
  arpPage.value = 1
  macPage.value = 1
  load()
}

function l3RowClass({ row }) {
  const port = highlightPort.value.trim().toLowerCase()
  if (!port) return ''
  return String(row.interface_name || '').toLowerCase() === port ? 'panorama-row-hit' : ''
}

function statusTagType(row) {
  if (row.admin_status === 'down' || row.oper_status === 'down') return 'danger'
  return 'success'
}

function formatSpeed(bps) {
  if (!bps) return '-'
  const value = Number(bps)
  if (Number.isNaN(value)) return '-'
  if (value >= 1e9) return `${Math.round(value / 1e8) / 10} Gbps`
  return `${Math.round(value / 1e6)} Mbps`
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { hour12: false })
}
</script>

<style scoped>
.panorama-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.panorama-hint,
.panorama-footer {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.panorama-alert {
  margin-bottom: 8px;
}

.panorama-stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  margin-top: 12px;
}

.panorama-stat {
  padding: 10px 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
}

.panorama-stat-value {
  font-size: 20px;
  font-weight: 600;
}

.panorama-stat-label {
  margin-top: 2px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.panorama-section-head {
  margin: 10px 0 6px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.panorama-pagination {
  display: flex;
  justify-content: flex-end;
  margin: 8px 0 14px;
}

:deep(.panorama-row-hit) {
  background: var(--el-color-primary-light-9);
}
</style>