<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Location /></el-icon></span>
          <h2>虚拟 IP</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ total }}</div>
        <div class="stat-label">虚拟 IP 总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ stats.active }}</div>
        <div class="stat-label">本页启用</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ stats.fhrp }}</div>
        <div class="stat-label">本页冗余 IP</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ stats.other }}</div>
        <div class="stat-label">本页其他类型</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">虚拟 IP 清单</span>
          <span class="toolbar-desc">
            虚拟 IP 必须归属具体前缀，地址为不带掩码的主机地址；主备设备不可相同，删除仍被冗余组引用的地址会被拒绝。
          </span>
        </div>
        <div class="workbench-card-actions">
          <el-input
            v-model="filters.q"
            clearable
            placeholder="搜索地址 / 描述 / 真实服务器"
            style="width: 240px"
            @keyup.enter="reload"
            @clear="reload"
          />
          <el-select
            v-model="filters.vipType"
            clearable
            filterable
            allow-create
            default-first-option
            placeholder="全部类型"
            style="width: 150px"
            @change="reload"
          >
            <el-option
              v-for="item in typeOptions"
              :key="item"
              :label="item"
              :value="item"
            />
          </el-select>
          <el-select
            v-model="filters.status"
            clearable
            placeholder="全部状态"
            style="width: 130px"
            @change="reload"
          >
            <el-option
              v-for="item in statusOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
          <el-select
            v-model="filters.prefixId"
            clearable
            filterable
            placeholder="全部前缀"
            style="width: 220px"
            @change="reload"
          >
            <el-option
              v-for="prefix in prefixes"
              :key="prefix.id"
              :label="prefixLabel(prefix)"
              :value="prefix.id"
            />
          </el-select>
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openCreate">新建虚拟 IP</el-button>
        </div>
      </div>

      <el-alert
        v-if="errorMessage"
        type="warning"
        :closable="false"
        show-icon
        :title="errorMessage"
        style="margin-bottom: 12px"
      />

      <el-table v-loading="loading" :data="rows" row-key="id" size="small">
        <el-table-column prop="address" label="地址" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="netops-vip-address">{{ row.address }}</span>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="100">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ row.vip_type || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="前缀" min-width="170" show-overflow-tooltip>
          <template #default="{ row }">
            {{ row.prefix_cidr ? `${row.prefix_cidr}${row.prefix_name ? ` · ${row.prefix_name}` : ''}` : '未绑定前缀' }}
          </template>
        </el-table-column>
        <el-table-column prop="address_space_name" label="地址空间" min-width="130" show-overflow-tooltip />
        <el-table-column label="主用设备" min-width="130" show-overflow-tooltip>
          <template #default="{ row }">{{ row.device_name || '-' }}</template>
        </el-table-column>
        <el-table-column label="备用设备" min-width="130" show-overflow-tooltip>
          <template #default="{ row }">{{ row.backup_device_name || '-' }}</template>
        </el-table-column>
        <el-table-column prop="interface_name" label="接口" min-width="110" show-overflow-tooltip />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small" effect="plain">
              {{ statusLabel(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="revision" label="修订" width="72" />
        <el-table-column label="更新时间" width="168">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" :width="canManage ? 130 : 70" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <template v-if="canManage">
              <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
              <el-button link type="danger" size="small" @click="removeVip(row)">删除</el-button>
            </template>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!loading && !rows.length" description="暂无虚拟 IP 数据" :image-size="80" />

      <div class="netops-vip-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="reload"
        />
      </div>
    </div>

    <el-dialog
      v-model="formVisible"
      :title="editingId ? '编辑虚拟 IP' : '新建虚拟 IP'"
      width="640px"
      destroy-on-close
    >
      <el-form :model="form" label-width="100px">
        <el-form-item label="地址" required>
          <el-input v-model="form.address" placeholder="主机地址，例如 10.0.0.100（不带掩码）" />
        </el-form-item>
        <el-form-item label="类型" required>
          <el-select
            v-model="form.vip_type"
            filterable
            allow-create
            default-first-option
            placeholder="选择或输入类型"
            style="width: 100%"
          >
            <el-option
              v-for="item in typeOptions"
              :key="item"
              :label="item"
              :value="item"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="前缀" required>
          <el-select v-model="form.prefix_id" filterable placeholder="选择所属前缀" style="width: 100%">
            <el-option
              v-for="prefix in prefixes"
              :key="prefix.id"
              :label="prefixLabel(prefix)"
              :value="prefix.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" style="width: 100%">
            <el-option
              v-for="item in statusOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="主用设备">
          <el-select
            v-model="form.device_id"
            clearable
            filterable
            placeholder="可选"
            style="width: 100%"
            @open="loadDevices"
          >
            <el-option
              v-for="device in devices"
              :key="device.id"
              :label="deviceLabel(device)"
              :value="device.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="备用设备">
          <el-select
            v-model="form.backup_device_id"
            clearable
            filterable
            placeholder="可选，且不能与主用设备相同"
            style="width: 100%"
            @open="loadDevices"
          >
            <el-option
              v-for="device in devices"
              :key="device.id"
              :label="deviceLabel(device)"
              :value="device.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="接口">
          <el-input v-model="form.interface_name" placeholder="可选，例如 Vlan10" />
        </el-form-item>
        <el-form-item label="真实服务器">
          <el-input v-model="form.real_servers" placeholder="可选，多个可用逗号分隔" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" placeholder="可选" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" title="虚拟 IP 详情" size="560px">
      <template v-if="activeVip">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="地址" :span="2">{{ activeVip.address }}</el-descriptions-item>
          <el-descriptions-item label="类型">{{ activeVip.vip_type || '-' }}</el-descriptions-item>
          <el-descriptions-item label="状态">{{ statusLabel(activeVip.status) }}</el-descriptions-item>
          <el-descriptions-item label="前缀">{{ activeVip.prefix_cidr || '-' }}</el-descriptions-item>
          <el-descriptions-item label="前缀名称">{{ activeVip.prefix_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="地址空间">{{ activeVip.address_space_name || activeVip.address_space_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="主用设备">{{ activeVip.device_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="备用设备">{{ activeVip.backup_device_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="接口">{{ activeVip.interface_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="真实服务器" :span="2">{{ activeVip.real_servers || '-' }}</el-descriptions-item>
          <el-descriptions-item label="描述" :span="2">{{ activeVip.description || '-' }}</el-descriptions-item>
          <el-descriptions-item label="修订">{{ activeVip.revision }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatTime(activeVip.updated_at) }}</el-descriptions-item>
        </el-descriptions>
        <div class="netops-vip-hint">
          删除虚拟 IP 需要携带当前修订号；若仍被冗余组引用，请先在冗余组中解绑。
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Location, RefreshRight } from '@element-plus/icons-vue'
import {
  createIpamVip,
  deleteIpamVip,
  listDevices,
  listIpamSubnets,
  listIpamVips,
  updateIpamVip,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.ipam.manage'))

const typeOptions = ['fhrp', 'anycast', 'virtual', 'vrrp']
const statusOptions = [
  { label: '启用', value: 'active' },
  { label: '停用', value: 'disabled' },
  { label: '已释放', value: 'released' },
  { label: '已弃用', value: 'deprecated' },
]

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const errorMessage = ref('')
const filters = ref({ q: '', vipType: '', status: '', prefixId: '' })

const prefixes = ref([])
const devices = ref([])

const stats = computed(() => ({
  active: rows.value.filter((row) => row.status === 'active').length,
  fhrp: rows.value.filter((row) => row.vip_type === 'fhrp').length,
  other: rows.value.filter((row) => row.vip_type !== 'fhrp').length,
}))

const formVisible = ref(false)
const editingId = ref('')
const editingRevision = ref(0)
const saving = ref(false)
const form = ref(defaultForm())

const detailVisible = ref(false)
const activeVip = ref(null)

function defaultForm() {
  return {
    address: '',
    vip_type: 'fhrp',
    prefix_id: '',
    status: 'active',
    device_id: '',
    backup_device_id: '',
    interface_name: '',
    real_servers: '',
    description: '',
  }
}

function statusLabel(status) {
  return {
    active: '启用', disabled: '停用', released: '已释放', deprecated: '已弃用',
  }[status] || status || '-'
}

function statusTagType(status) {
  if (status === 'active') return 'success'
  if (status === 'released' || status === 'deprecated') return 'info'
  return 'warning'
}

function prefixLabel(prefix) {
  return `${prefix.prefix || prefix.id}${prefix.name ? ` · ${prefix.name}` : ''}`
}

function deviceLabel(device) {
  return `${device.hostname || device.id}${device.ip_address ? ` (${device.ip_address})` : ''}`
}

function formatTime(value) {
  if (!value) return '-'
  return String(value).replace('T', ' ').replace(/\+.*$/, '').slice(0, 19)
}

async function loadPrefixes() {
  const data = await listIpamSubnets({ page: 1, page_size: 200 })
  prefixes.value = data?.items || []
}

async function loadDevices() {
  if (devices.value.length) return
  try {
    const data = await listDevices({ page: 1, page_size: 200 })
    devices.value = data?.items || []
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '设备列表加载失败')
  }
}

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await listIpamVips({
      q: filters.value.q,
      vip_type: filters.value.vipType,
      status: filters.value.status,
      prefix_id: filters.value.prefixId,
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = data?.items || []
    total.value = data?.total || 0
  } catch (error) {
    rows.value = []
    total.value = 0
    errorMessage.value = error?.response?.data?.detail || '虚拟 IP 加载失败'
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function openCreate() {
  editingId.value = ''
  editingRevision.value = 0
  form.value = defaultForm()
  formVisible.value = true
  loadDevices()
}

function openEdit(row) {
  editingId.value = row.id
  editingRevision.value = row.revision
  form.value = {
    address: row.address || '',
    vip_type: row.vip_type || 'fhrp',
    prefix_id: row.prefix_id || '',
    status: row.status || 'active',
    device_id: row.device_id || '',
    backup_device_id: row.backup_device_id || '',
    interface_name: row.interface_name || '',
    real_servers: row.real_servers || '',
    description: row.description || '',
  }
  formVisible.value = true
  loadDevices()
}

function openDetail(row) {
  activeVip.value = row
  detailVisible.value = true
}

function validateForm() {
  const address = form.value.address.trim()
  if (!address) {
    ElMessage.warning('请输入虚拟 IP 地址。')
    return false
  }
  if (address.includes('/')) {
    ElMessage.warning('虚拟 IP 地址不能带掩码前缀。')
    return false
  }
  if (!form.value.vip_type.trim()) {
    ElMessage.warning('请选择或输入虚拟 IP 类型。')
    return false
  }
  if (!form.value.prefix_id) {
    ElMessage.warning('请选择所属前缀。')
    return false
  }
  if (
    form.value.device_id
    && form.value.backup_device_id
    && form.value.device_id === form.value.backup_device_id
  ) {
    ElMessage.warning('主用与备用设备不能相同。')
    return false
  }
  return true
}

async function submitForm() {
  if (!validateForm()) return
  saving.value = true
  try {
    const payload = {
      address: form.value.address.trim(),
      vip_type: form.value.vip_type.trim(),
      prefix_id: form.value.prefix_id,
      status: form.value.status,
      device_id: form.value.device_id || '',
      backup_device_id: form.value.backup_device_id || '',
      interface_name: form.value.interface_name,
      real_servers: form.value.real_servers,
      description: form.value.description,
    }
    if (editingId.value) {
      await updateIpamVip(editingId.value, {
        ...payload,
        expected_revision: editingRevision.value,
      })
      ElMessage.success('虚拟 IP 已更新。')
    } else {
      await createIpamVip(payload)
      ElMessage.success('虚拟 IP 已创建。')
    }
    formVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '虚拟 IP 保存失败')
  } finally {
    saving.value = false
  }
}

async function removeVip(row) {
  await ElMessageBox.confirm(
    `确认删除虚拟 IP「${row.address}」？仍被冗余组引用时将无法删除。`,
    '删除虚拟 IP',
    { type: 'warning' },
  )
  try {
    await deleteIpamVip(row.id, row.revision)
    ElMessage.success('虚拟 IP 已删除。')
    if (activeVip.value?.id === row.id) detailVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '虚拟 IP 删除失败')
  }
}

onMounted(async () => {
  await Promise.all([loadPrefixes(), load()])
})
</script>

<style scoped>
.netops-vip-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}

.netops-vip-address {
  font-family: var(--el-font-family-mono, monospace);
  font-weight: 600;
}

.netops-vip-hint {
  margin-top: 16px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}
</style>