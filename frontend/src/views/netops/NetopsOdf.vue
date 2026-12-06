<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Cpu /></el-icon></span>
          <h2>ODF 光配</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.total_frames || 0 }}</div>
        <div class="stat-label">配线架</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.total_cores || 0 }}</div>
        <div class="stat-label">总芯数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ stats.occupied_cores || 0 }}</div>
        <div class="stat-label">占用芯数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ stats.utilization_pct || 0 }}%</div>
        <div class="stat-label">利用率</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">配线架清单</span>
          <span class="toolbar-desc">托盘与端子按芯管理；占用、预留与故障芯数来自端子状态。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.frames" @click="loadAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button @click="openTrace()">
            <el-icon><Search /></el-icon>
            链路追踪
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openDialog()">新建 ODF</el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.q" clearable placeholder="搜索名称 / 编码 / 机房" style="width: 240px" @keyup.enter="loadFrames" />
          <el-select v-model="filters.site_id" clearable filterable placeholder="站点" style="width: 180px">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
          </el-select>
          <el-button type="primary" @click="loadFrames">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading.frames" :data="frames" stripe @row-click="openDetail">
        <el-table-column label="配线架" min-width="220">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.name }}</span>
              <span class="netops-device-sub">{{ row.frame_code || row.id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="站点" min-width="150">
          <template #default="{ row }">{{ row.site_name || row.site_code || '-' }}</template>
        </el-table-column>
        <el-table-column label="位置" min-width="150">
          <template #default="{ row }">{{ [row.floor, row.room, row.row].filter(Boolean).join(' / ') || '-' }}</template>
        </el-table-column>
        <el-table-column label="托盘 / 芯数" width="160">
          <template #default="{ row }">{{ row.tray_count || 0 }} 盘 / {{ row.total_cores || 0 }} 芯</template>
        </el-table-column>
        <el-table-column label="使用" width="180">
          <template #default="{ row }">
            <el-progress :percentage="Math.min(100, Number(row.utilization_pct || 0))" :stroke-width="8" />
            <span class="netops-device-sub">占用 {{ row.occupied_cores || 0 }} · 预留 {{ row.reserved_cores || 0 }} · 故障 {{ row.fault_cores || 0 }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">{{ row.status || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openDetail(row)">端子</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click.stop="openDialog(row)">编辑</el-button>
            <el-button v-if="canManage" link type="danger" size="small" @click.stop="removeFrame(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无 ODF 配线架" :image-size="80" /></template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination v-model:current-page="filters.page" v-model:page-size="filters.page_size" :total="frameTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadFrames" @size-change="loadFrames" />
      </div>
    </div>

    <el-dialog v-model="dialog.visible" :title="dialog.id ? '编辑 ODF' : '新建 ODF'" width="620px">
      <el-form label-width="110px">
        <el-form-item label="名称"><el-input v-model="dialog.form.name" /></el-form-item>
        <el-form-item label="配线架编码"><el-input v-model="dialog.form.frame_code" placeholder="留空自动生成" /></el-form-item>
        <el-form-item label="所属站点">
          <el-select v-model="dialog.form.site_id" clearable filterable style="width: 100%">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="楼层"><el-input v-model="dialog.form.floor" /></el-form-item>
        <el-form-item label="机房"><el-input v-model="dialog.form.room" /></el-form-item>
        <el-form-item label="列"><el-input v-model="dialog.form.row" /></el-form-item>
        <el-form-item label="厂商 / 型号">
          <div class="netops-form-pair">
            <el-input v-model="dialog.form.vendor" placeholder="厂商" />
            <el-input v-model="dialog.form.model" placeholder="型号" />
          </div>
        </el-form-item>
        <el-form-item v-if="!dialog.id" label="托盘 / 每盘端口">
          <div class="netops-form-pair">
            <el-input-number v-model="dialog.form.tray_count" :min="1" :max="24" />
            <el-input-number v-model="dialog.form.ports_per_tray" :min="12" :max="96" :step="12" />
          </div>
        </el-form-item>
        <el-form-item label="接口 / 光纤">
          <div class="netops-form-pair">
            <el-input v-model="dialog.form.connector_type" placeholder="LC/UPC" />
            <el-input v-model="dialog.form.fiber_mode" placeholder="OS2" />
          </div>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="dialog.form.status" style="width: 100%">
            <el-option label="启用" value="active" />
            <el-option label="停用" value="inactive" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="dialog.form.remarks" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="dialog.saving" @click="saveFrame">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detail.visible" :title="`ODF 端子 · ${detail.frame?.name || ''}`" size="70%">
      <div v-loading="detail.loading">
        <template v-if="detail.frame">
          <el-descriptions :column="4" border size="small">
            <el-descriptions-item label="编码">{{ detail.frame.frame_code || '-' }}</el-descriptions-item>
            <el-descriptions-item label="站点">{{ detail.frame.site_name || detail.frame.site_code || '-' }}</el-descriptions-item>
            <el-descriptions-item label="总芯数">{{ detail.frame.total_cores || 0 }}</el-descriptions-item>
            <el-descriptions-item label="利用率">{{ detail.frame.utilization_pct || 0 }}%</el-descriptions-item>
            <el-descriptions-item label="占用">{{ detail.frame.occupied_cores || 0 }}</el-descriptions-item>
            <el-descriptions-item label="预留">{{ detail.frame.reserved_cores || 0 }}</el-descriptions-item>
            <el-descriptions-item label="故障">{{ detail.frame.fault_cores || 0 }}</el-descriptions-item>
            <el-descriptions-item label="空闲">{{ detail.frame.idle_cores || 0 }}</el-descriptions-item>
          </el-descriptions>

          <h4 class="netops-drawer-title">熔配盘</h4>
          <el-table :data="detail.frame.trays || []" size="small" stripe>
            <el-table-column type="expand">
              <template #default="{ row }">
                <div class="netops-port-grid">
                  <span
                    v-for="port in row.ports || []"
                    :key="port.port_code"
                    class="netops-port"
                    :class="[`netops-port--${port.status}`, { 'netops-port--action': canManage }]"
                    :title="portTooltip(port)"
                    @click.stop="canManage && openPortBind(row, port)"
                  >
                    {{ port.port_no }}
                  </span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="tray_code" label="托盘" width="100" />
            <el-table-column prop="label" label="标签" min-width="140" />
            <el-table-column prop="fiber_mode" label="光纤" width="90" />
            <el-table-column prop="connector_type" label="接口" width="110" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="trayStatusTag(row.status)">{{ trayStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="占用 / 预留 / 故障" width="170">
              <template #default="{ row }">{{ row.occupied_count || 0 }} / {{ row.reserved_count || 0 }} / {{ row.fault_count || 0 }}</template>
            </el-table-column>
            <el-table-column prop="idle_count" label="空闲" width="80" />
            <el-table-column v-if="canManage" label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openTrayDialog(row)">编辑</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无托盘" :image-size="70" /></template>
          </el-table>
        </template>
      </div>
    </el-drawer>

    <el-dialog v-model="bindDialog.visible" :title="`端子登记 · ${bindDialog.port?.port_code || ''}`" width="820px">
      <el-form label-width="110px" :disabled="bindDialog.releasing">
        <el-form-item label="状态">
          <el-radio-group v-model="bindDialog.form.status">
            <el-radio value="occupied">占用</el-radio>
            <el-radio value="reserved">预留</el-radio>
            <el-radio value="fault">故障</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="光纤 / 接口">
          <div class="netops-form-pair">
            <el-input v-model="bindDialog.form.fiber_type" placeholder="OS2" />
            <el-input v-model="bindDialog.form.connector_type" placeholder="LC/UPC" />
          </div>
        </el-form-item>
        <el-divider content-position="left">A 端</el-divider>
        <el-form-item label="设备">
          <el-select
            v-model="bindDialog.form.a_device_id"
            clearable
            filterable
            remote
            :remote-method="searchBindDevices"
            :loading="bindDialog.deviceLoading"
            placeholder="搜索主机名 / IP / 机架"
            style="width: 100%"
            @change="(value) => onBindDeviceChange('a', value)"
          >
            <el-option
              v-for="item in bindDialog.devices"
              :key="item.id"
              :label="`${item.hostname || item.id}${item.rack_name ? ` · ${item.rack_name}` : ''}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="接口">
          <el-select v-model="bindDialog.form.a_interface_name" clearable filterable placeholder="选择接口" style="width: 100%">
            <el-option v-for="item in bindDialog.aInterfaces" :key="item.interface_name" :label="item.interface_name" :value="item.interface_name" />
          </el-select>
        </el-form-item>
        <el-form-item label="机架"><el-input v-model="bindDialog.form.a_rack_name" placeholder="自动带出，可手工修正" /></el-form-item>
        <el-divider content-position="left">Z 端</el-divider>
        <el-form-item label="类型">
          <el-select v-model="bindDialog.form.z_endpoint_type" style="width: 100%">
            <el-option label="设备" value="device" />
            <el-option label="ODF" value="odf" />
            <el-option label="其他 / 对端标签" value="other" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="bindDialog.form.z_endpoint_type === 'device'" label="设备">
          <el-select
            v-model="bindDialog.form.z_device_id"
            clearable
            filterable
            remote
            :remote-method="searchBindDevices"
            :loading="bindDialog.deviceLoading"
            placeholder="搜索主机名 / IP / 机架"
            style="width: 100%"
            @change="(value) => onBindDeviceChange('z', value)"
          >
            <el-option
              v-for="item in bindDialog.devices"
              :key="item.id"
              :label="`${item.hostname || item.id}${item.rack_name ? ` · ${item.rack_name}` : ''}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-if="bindDialog.form.z_endpoint_type === 'device'" label="接口">
          <el-select v-model="bindDialog.form.z_interface_name" clearable filterable placeholder="选择接口" style="width: 100%">
            <el-option v-for="item in bindDialog.zInterfaces" :key="item.interface_name" :label="item.interface_name" :value="item.interface_name" />
          </el-select>
        </el-form-item>
        <template v-else-if="bindDialog.form.z_endpoint_type === 'odf'">
          <el-form-item label="对端 ODF">
            <el-select v-model="bindDialog.form.z_odf_frame_id" clearable filterable placeholder="选择配线架" style="width: 100%">
              <el-option v-for="item in frames" :key="item.id" :label="item.name" :value="item.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="对端端口"><el-input v-model="bindDialog.form.z_odf_port_code" placeholder="如 T01-P01" /></el-form-item>
        </template>
        <el-form-item v-else label="对端标签"><el-input v-model="bindDialog.form.z_peer_label" placeholder="外部链路 / 对端标识" /></el-form-item>
        <el-form-item label="缆标 / 电路">
          <div class="netops-form-pair">
            <el-input v-model="bindDialog.form.cable_tag" placeholder="光缆标识" />
            <el-input v-model="bindDialog.form.circuit_id" placeholder="电路编号" />
          </div>
        </el-form-item>
        <el-form-item label="衰减 / 备注">
          <div class="netops-form-pair">
            <el-input-number v-model="bindDialog.form.attenuation_db" :precision="2" :step="0.1" :min="0" controls-position="right" style="width: 160px" />
            <el-input v-model="bindDialog.form.remarks" placeholder="备注" />
          </div>
        </el-form-item>
        <el-form-item label="双芯登记">
          <el-checkbox v-model="bindDialog.form.pair_next">同时登记下一芯（TX/RX）</el-checkbox>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button v-if="bindDialog.port?.status && bindDialog.port.status !== 'idle'" :loading="bindDialog.releasing" @click="releasePort">释放端子</el-button>
        <el-button @click="bindDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="bindDialog.saving" @click="savePortBind">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="trayDialog.visible" :title="`熔配盘 · ${trayDialog.form.tray_code || ''}`" width="520px">
      <el-form label-width="100px">
        <el-form-item label="标签">
          <el-input v-model="trayDialog.form.label" maxlength="80" placeholder="如 A 区 1 盘" />
        </el-form-item>
        <el-form-item label="光纤模式">
          <el-select v-model="trayDialog.form.fiber_mode" style="width: 100%">
            <el-option label="OS2" value="OS2" />
            <el-option label="OM4" value="OM4" />
            <el-option label="OM3" value="OM3" />
          </el-select>
        </el-form-item>
        <el-form-item label="接口类型">
          <el-select v-model="trayDialog.form.connector_type" style="width: 100%">
            <el-option v-for="item in CONNECTOR_TYPES" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="trayDialog.form.status" style="width: 100%">
            <el-option label="在用" value="active" />
            <el-option label="规划" value="planned" />
            <el-option label="维护" value="maintenance" />
            <el-option label="退役" value="retired" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="trayDialog.form.remarks" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="trayDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="trayDialog.saving" @click="saveTray">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="traceDialog.visible" title="ODF 链路追踪" width="960px">
      <div class="trace-toolbar">
        <el-input
          v-model="traceDialog.keyword"
          clearable
          placeholder="端子编码 / 设备 / 接口 / 光缆 / 电路"
          style="width: 360px"
          @keyup.enter="runTrace"
        />
        <el-button type="primary" :loading="traceDialog.loading" @click="runTrace">追踪</el-button>
      </div>
      <div v-if="traceDialog.items.length" ref="traceGraphRef" class="trace-graph" />
      <el-table v-loading="traceDialog.loading" :data="traceDialog.items" size="small" stripe max-height="460">
        <el-table-column label="配线架 / 端子" min-width="170">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.frame_name }}</span>
              <span class="netops-device-sub">{{ row.port_code }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="portTagType(row.status)">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="A 端" min-width="200">
          <template #default="{ row }">
            {{ [row.a_device_name, row.a_interface_name].filter(Boolean).join(' · ') || '-' }}
            <div v-if="row.a_rack_name" class="netops-device-sub">{{ row.a_rack_name }}</div>
          </template>
        </el-table-column>
        <el-table-column label="Z 端" min-width="200">
          <template #default="{ row }">
            {{ [row.z_device_name, row.z_interface_name].filter(Boolean).join(' · ') || row.z_peer_label || row.z_odf_port_code || '-' }}
          </template>
        </el-table-column>
        <el-table-column prop="cable_tag" label="光缆" width="120" />
        <el-table-column prop="circuit_id" label="电路" width="130" />
        <el-table-column label="衰减" width="80">
          <template #default="{ row }">{{ row.attenuation_db ?? '-' }}</template>
        </el-table-column>
        <template #empty><el-empty description="未找到匹配的端子链路" :image-size="70" /></template>
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Cpu, RefreshRight, Search } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import {
  createOdfFrame,
  deleteOdfFrame,
  getOdfFrame,
  getOdfStats,
  listCmdbSites,
  listOdfBindableDevices,
  listOdfDeviceInterfaces,
  listOdfFrames,
  traceOdfLinks,
  updateOdfFrame,
  updateOdfTray,
  upsertOdfPort,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.cmdb.manage'))

const loading = reactive({ frames: false })
const frames = ref([])
const frameTotal = ref(0)
const sites = ref([])
const stats = ref({})
const filters = reactive({ q: '', site_id: '', page: 1, page_size: 50 })
const dialog = reactive({ visible: false, id: '', saving: false, form: {} })
const detail = reactive({ visible: false, loading: false, frame: null })
const bindDialog = reactive({
  visible: false,
  saving: false,
  releasing: false,
  tray: null,
  port: null,
  devices: [],
  deviceLoading: false,
  aInterfaces: [],
  zInterfaces: [],
  form: {},
})
const traceDialog = reactive({ visible: false, loading: false, keyword: '', items: [] })
const trayDialog = reactive({ visible: false, saving: false, tray: null, form: {} })
const traceGraphRef = ref(null)
let traceChart = null

const CONNECTOR_TYPES = ['LC/UPC', 'LC/APC', 'SC/UPC', 'SC/APC', 'MPO-12', 'MPO-24', 'FC/UPC']

function trayStatusLabel(status) {
  return {
    active: '在用',
    planned: '规划',
    maintenance: '维护',
    retired: '退役',
  }[status] || status || '-'
}

function trayStatusTag(status) {
  return {
    active: 'success',
    planned: 'info',
    maintenance: 'warning',
    retired: 'info',
  }[status] || 'info'
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

function portTooltip(port) {
  const parts = [port.port_code, port.status]
  if (port.cable_tag) parts.push(`缆标 ${port.cable_tag}`)
  if (port.a_device_name) parts.push(`A: ${port.a_device_name} ${port.a_interface_name || ''}`)
  if (port.z_peer_label) parts.push(`Z: ${port.z_peer_label}`)
  return parts.filter(Boolean).join(' · ')
}

function portTagType(status) {
  return { occupied: 'success', reserved: 'warning', fault: 'danger' }[status] || 'info'
}

async function searchBindDevices(keyword = '') {
  bindDialog.deviceLoading = true
  try {
    const data = await listOdfBindableDevices({ q: keyword || '' })
    bindDialog.devices = data?.items || []
  } catch {
    bindDialog.devices = []
  } finally {
    bindDialog.deviceLoading = false
  }
}

async function loadBindInterfaces(side, deviceId) {
  if (!deviceId) {
    if (side === 'a') bindDialog.aInterfaces = []
    else bindDialog.zInterfaces = []
    return
  }
  try {
    const data = await listOdfDeviceInterfaces({ device_id: deviceId })
    const items = data?.items || []
    if (side === 'a') bindDialog.aInterfaces = items
    else bindDialog.zInterfaces = items
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载设备接口失败'))
  }
}

function onBindDeviceChange(side, deviceId) {
  const device = bindDialog.devices.find((item) => item.id === deviceId)
  if (side === 'a') {
    bindDialog.form.a_device_name = device?.hostname || ''
    bindDialog.form.a_rack_name = device?.rack_name || ''
    bindDialog.form.a_interface_name = ''
    loadBindInterfaces('a', deviceId)
  } else {
    bindDialog.form.z_device_name = device?.hostname || ''
    bindDialog.form.z_interface_name = ''
    loadBindInterfaces('z', deviceId)
  }
}

function openPortBind(tray, port) {
  if (!canManage.value || !detail.frame?.id) return
  bindDialog.tray = tray
  bindDialog.port = port
  bindDialog.form = {
    tray_no: port.tray_no,
    port_no: port.port_no,
    status: port.status === 'idle' ? 'occupied' : port.status,
    fiber_type: port.fiber_type || tray?.fiber_mode || 'OS2',
    connector_type: port.connector_type || tray?.connector_type || 'LC/UPC',
    a_device_id: port.a_device_id || '',
    a_device_name: port.a_device_name || '',
    a_interface_name: port.a_interface_name || '',
    a_rack_name: port.a_rack_name || '',
    z_endpoint_type: port.z_endpoint_type || 'device',
    z_device_id: port.z_device_id || '',
    z_device_name: port.z_device_name || '',
    z_interface_name: port.z_interface_name || '',
    z_odf_frame_id: port.z_odf_frame_id || '',
    z_odf_port_code: port.z_odf_port_code || '',
    z_peer_label: port.z_peer_label || '',
    cable_tag: port.cable_tag || '',
    circuit_id: port.circuit_id || '',
    attenuation_db: port.attenuation_db ?? undefined,
    remarks: port.remarks || '',
    pair_next: false,
  }
  bindDialog.visible = true
  searchBindDevices('')
  if (bindDialog.form.a_device_id) loadBindInterfaces('a', bindDialog.form.a_device_id)
  if (bindDialog.form.z_device_id) loadBindInterfaces('z', bindDialog.form.z_device_id)
}

async function savePortBind() {
  const frameId = detail.frame?.id
  if (!frameId) return
  const form = bindDialog.form
  const payload = {
    ...form,
    attenuation_db: form.attenuation_db === '' || form.attenuation_db == null
      ? null
      : Number(form.attenuation_db),
  }
  if (payload.z_endpoint_type !== 'device') {
    payload.z_device_id = ''
    payload.z_device_name = ''
    payload.z_interface_name = ''
  }
  if (payload.z_endpoint_type !== 'odf') {
    payload.z_odf_frame_id = ''
    payload.z_odf_port_code = ''
  }
  if (payload.z_endpoint_type !== 'other') payload.z_peer_label = ''
  bindDialog.saving = true
  try {
    await upsertOdfPort(frameId, payload)
    ElMessage.success('端子已登记')
    bindDialog.visible = false
    await Promise.all([openDetail({ id: frameId }), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '登记端子失败'))
  } finally {
    bindDialog.saving = false
  }
}

async function releasePort() {
  const frameId = detail.frame?.id
  if (!frameId || !bindDialog.form) return
  try {
    await ElMessageBox.confirm('释放后该端子的 A/Z 端绑定信息将被清空，是否继续？', '释放端子', { type: 'warning' })
  } catch {
    return
  }
  bindDialog.releasing = true
  try {
    await upsertOdfPort(frameId, {
      tray_no: bindDialog.form.tray_no,
      port_no: bindDialog.form.port_no,
      status: 'idle',
    })
    ElMessage.success('端子已释放')
    bindDialog.visible = false
    await Promise.all([openDetail({ id: frameId }), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '释放端子失败'))
  } finally {
    bindDialog.releasing = false
  }
}

function openTrace(keyword = '') {
  traceDialog.keyword = keyword
  traceDialog.items = []
  traceDialog.visible = true
}

async function runTrace() {
  const keyword = String(traceDialog.keyword || '').trim()
  if (!keyword) return ElMessage.warning('请输入查询条件')
  traceDialog.loading = true
  try {
    const data = await traceOdfLinks({ q: keyword, limit: 200 })
    traceDialog.items = data?.items || []
    if (!traceDialog.items.length) {
      ElMessage.info('未找到匹配的端子链路')
      disconnectTraceGraph()
    } else {
      await nextTick()
      renderTraceGraph()
    }
  } catch (error) {
    ElMessage.error(errorMessage(error, '链路追踪失败'))
  } finally {
    traceDialog.loading = false
  }
}

async function loadFrames() {
  loading.frames = true
  try {
    const params = { ...filters }
    if (!params.site_id) delete params.site_id
    const data = await listOdfFrames(params)
    frames.value = data?.items || []
    frameTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 ODF 列表失败'))
  } finally {
    loading.frames = false
  }
}

async function loadAll() {
  await Promise.all([loadFrames(), loadStats()])
}

async function loadStats() {
  try {
    const data = await getOdfStats()
    stats.value = data || {}
  } catch {
    // 统计失败不影响列表。
  }
}

async function loadSites() {
  try {
    const data = await listCmdbSites({ page: 1, page_size: 200 })
    sites.value = data?.items || []
  } catch {
    // 站点下拉失败不阻塞列表。
  }
}

function openDialog(row = null) {
  dialog.id = row?.id || ''
  dialog.form = {
    name: row?.name || '',
    frame_code: row?.frame_code || '',
    site_id: row?.site_id || '',
    floor: row?.floor || '',
    room: row?.room || '',
    row: row?.row || '',
    vendor: row?.vendor || 'Huawei',
    model: row?.model || 'GPX147-576F',
    tray_count: row?.tray_count || 12,
    ports_per_tray: row?.ports_per_tray || 48,
    connector_type: row?.connector_type || 'LC/UPC',
    fiber_mode: row?.fiber_mode || 'OS2',
    status: row?.status || 'active',
    remarks: row?.remarks || '',
  }
  dialog.visible = true
}

async function saveFrame() {
  if (!dialog.form.name) return ElMessage.warning('请填写 ODF 名称')
  dialog.saving = true
  try {
    const payload = { ...dialog.form }
    if (!payload.site_id) delete payload.site_id
    if (dialog.id) {
      delete payload.tray_count
      delete payload.ports_per_tray
      await updateOdfFrame(dialog.id, payload)
    } else {
      await createOdfFrame(payload)
    }
    ElMessage.success('ODF 已保存')
    dialog.visible = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存 ODF 失败'))
  } finally {
    dialog.saving = false
  }
}

async function openDetail(row) {
  detail.visible = true
  detail.loading = true
  detail.frame = row
  try {
    const data = await getOdfFrame(row.id)
    detail.frame = data
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 ODF 端子失败'))
  } finally {
    detail.loading = false
  }
}

function openTrayDialog(tray) {
  trayDialog.tray = tray
  trayDialog.form = {
    tray_code: tray?.tray_code || '',
    label: tray?.label || '',
    fiber_mode: tray?.fiber_mode || 'OS2',
    connector_type: tray?.connector_type || 'LC/UPC',
    status: tray?.status || 'active',
    remarks: tray?.remarks || '',
  }
  trayDialog.visible = true
}

async function saveTray() {
  const frameId = detail.frame?.id
  const trayId = trayDialog.tray?.id
  if (!frameId || !trayId) return
  trayDialog.saving = true
  try {
    await updateOdfTray(frameId, trayId, {
      label: trayDialog.form.label,
      fiber_mode: trayDialog.form.fiber_mode,
      connector_type: trayDialog.form.connector_type,
      status: trayDialog.form.status,
      remarks: trayDialog.form.remarks,
    })
    ElMessage.success('熔配盘已更新')
    trayDialog.visible = false
    await openDetail({ id: frameId })
  } catch (error) {
    ElMessage.error(errorMessage(error, '更新熔配盘失败'))
  } finally {
    trayDialog.saving = false
  }
}

function buildTraceGraph(items) {
  const nodes = new Map()
  const links = []
  const addNode = (id, name, category, detail = '') => {
    if (!nodes.has(id)) nodes.set(id, { id, name: name || '-', category, detail })
    return id
  }
  ;(items || []).forEach((row) => {
    const portId = `port:${row.id || row.port_code}`
    addNode(portId, row.port_code || '端子', 1, `${row.frame_name || ''} ${row.cable_tag || ''}`.trim())
    const aName = [row.a_device_name, row.a_interface_name].filter(Boolean).join(' · ')
    if (aName || row.a_rack_name) {
      const aId = `a:${row.a_device_id || aName}`
      addNode(aId, aName || row.a_rack_name, 0, row.a_rack_name || '')
      links.push({
        source: aId,
        target: portId,
        label: { show: Boolean(row.cable_tag), formatter: row.cable_tag || '' },
      })
    }
    const zName = row.z_endpoint_type === 'odf'
      ? (row.z_odf_port_code || row.z_peer_label)
      : [row.z_device_name, row.z_interface_name].filter(Boolean).join(' · ') || row.z_peer_label
    if (zName) {
      const zId = `z:${row.z_device_id || row.z_odf_frame_id || zName}:${row.z_interface_name || ''}`
      addNode(zId, zName, row.z_endpoint_type === 'odf' ? 1 : 2, row.circuit_id || '')
      links.push({
        source: portId,
        target: zId,
        label: { show: Boolean(row.cable_tag), formatter: row.cable_tag || '' },
      })
    }
  })
  return { nodes: [...nodes.values()], links }
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function renderTraceGraph() {
  if (!traceGraphRef.value) return
  if (!traceChart) traceChart = echarts.init(traceGraphRef.value)
  const graph = buildTraceGraph(traceDialog.items)
  traceChart.setOption({
    tooltip: {
      formatter: (params) => {
        if (params.dataType !== 'node') return ''
        return `${escapeHtml(params.data.name)}${params.data.detail ? `<br/>${escapeHtml(params.data.detail)}` : ''}`
      },
    },
    legend: { data: ['设备', 'ODF', '对端'], bottom: 0 },
    series: [{
      type: 'graph',
      layout: 'force',
      roam: true,
      draggable: true,
      categories: [{ name: '设备' }, { name: 'ODF' }, { name: '对端' }],
      data: graph.nodes,
      links: graph.links,
      label: { show: true, position: 'right', fontSize: 11 },
      edgeSymbol: ['none', 'arrow'],
      edgeSymbolSize: 8,
      force: { repulsion: 240, edgeLength: [90, 170] },
      lineStyle: { color: 'source', curveness: 0.08, width: 1.2 },
      emphasis: { focus: 'adjacency', lineStyle: { width: 2 } },
    }],
  }, true)
  traceChart.resize()
}

function disconnectTraceGraph() {
  traceChart?.dispose()
  traceChart = null
}

async function removeFrame(row) {
  try {
    await ElMessageBox.confirm(`确认删除 ODF「${row.name}」？`, '删除 ODF', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteOdfFrame(row.id)
    ElMessage.success('ODF 已删除')
    await loadAll()
  } catch (error) {
    if (error?.response?.status === 400) {
      try {
        await ElMessageBox.confirm(
          errorMessage(error, '该 ODF 仍有在用端子，是否强制删除？'),
          '强制删除 ODF',
          { type: 'warning', confirmButtonText: '强制删除' },
        )
      } catch {
        return
      }
      try {
        await deleteOdfFrame(row.id, { force: true })
        ElMessage.success('ODF 已强制删除')
        await loadAll()
      } catch (forceError) {
        ElMessage.error(errorMessage(forceError, '强制删除 ODF 失败'))
      }
      return
    }
    ElMessage.error(errorMessage(error, '删除 ODF 失败'))
  }
}

onMounted(async () => {
  await Promise.all([loadSites(), loadAll()])
})

onBeforeUnmount(() => {
  disconnectTraceGraph()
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

.netops-form-pair {
  display: flex;
  gap: 8px;
  width: 100%;
}

.netops-drawer-title {
  margin: 20px 0 12px;
}

.trace-graph {
  width: 100%;
  height: 260px;
  margin-bottom: 12px;
}

.netops-port-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 8px 16px;
}

.netops-port {
  align-items: center;
  background: var(--el-fill-color-light);
  border-radius: 3px;
  color: var(--el-text-color-secondary);
  display: inline-flex;
  font-size: 11px;
  height: 22px;
  justify-content: center;
  width: 28px;
}

.netops-port--occupied {
  background: var(--el-color-success-light-7);
  color: var(--el-color-success-dark-2);
}

.netops-port--reserved {
  background: var(--el-color-warning-light-7);
  color: var(--el-color-warning-dark-2);
}

.netops-port--fault {
  background: var(--el-color-danger-light-7);
  color: var(--el-color-danger-dark-2);
}

.netops-port--action {
  cursor: pointer;
}

.netops-port--action:hover {
  outline: 2px solid var(--el-color-primary);
  outline-offset: 1px;
}

.trace-toolbar {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>