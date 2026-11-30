<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Monitor /></el-icon></span>
          <h2>网络设备</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <button type="button" class="audit-card audit-card--inline audit-card--action" @click="applyStatusFilter('')">
        <div class="stat-value">{{ summary.total }}</div>
        <div class="stat-label">设备总数</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--success audit-card--action" @click="applyStatusFilter('online')">
        <div class="stat-value">{{ summary.online }}</div>
        <div class="stat-label">在线</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--danger audit-card--action" @click="applyStatusFilter('offline')">
        <div class="stat-value">{{ summary.offline }}</div>
        <div class="stat-label">离线</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ summary.platforms.length }}</div>
        <div class="stat-label">平台类型</div>
      </button>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">设备台账</span>
          <span class="toolbar-desc">设备凭据从凭据中心引用，不在设备记录中保存明文密码。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openDialog()">
            <el-icon><Plus /></el-icon>
            新增设备
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.search" clearable placeholder="搜索主机名、IP、型号或序列号" style="width: 260px" @keyup.enter="reload" @clear="reload" />
          <el-select v-model="filters.platform" clearable placeholder="平台" style="width: 130px" @change="reload">
            <el-option v-for="item in summary.platforms" :key="item.platform" :label="item.platform || '未标注'" :value="item.platform" />
          </el-select>
          <el-select v-model="filters.status" clearable placeholder="状态" style="width: 120px" @change="reload">
            <el-option label="在线" value="online" />
            <el-option label="离线" value="offline" />
          </el-select>
          <el-select v-model="filters.vendor" clearable placeholder="厂商" style="width: 120px" @change="reload">
            <el-option v-for="item in vendorOptions" :key="item" :label="item" :value="item" />
          </el-select>
          <el-button @click="reload">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column prop="hostname" label="主机名" min-width="160">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">{{ row.hostname || '-' }}</el-button>
          </template>
        </el-table-column>
        <el-table-column prop="ip_address" label="管理 IP" width="140" />
        <el-table-column label="平台/厂商" min-width="150">
          <template #default="{ row }">{{ [row.platform, row.vendor].filter(Boolean).join(' / ') || '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'online' ? 'success' : 'info'">{{ row.status || '未知' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="site" label="站点" min-width="120" />
        <el-table-column label="登录凭据" min-width="150">
          <template #default="{ row }">{{ credentialName(row.credential_id) }}</template>
        </el-table-column>
        <el-table-column prop="lifecycle_status" label="生命周期" width="110" />
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openDialog(row)">编辑</el-button>
            <el-button v-if="canManage" link type="danger" size="small" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无网络设备" :image-size="80" />
        </template>
      </el-table>

      <div class="workbench-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="load"
        />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑设备' : '新增设备'" width="720px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="110px">
        <div class="netops-form-grid">
          <el-form-item label="主机名" prop="hostname">
            <el-input v-model="form.hostname" maxlength="120" />
          </el-form-item>
          <el-form-item label="管理 IP" prop="ip_address">
            <el-input v-model="form.ip_address" maxlength="64" />
          </el-form-item>
          <el-form-item label="平台">
            <el-input v-model="form.platform" placeholder="如 cisco_ios / huawei_vrp" />
          </el-form-item>
          <el-form-item label="厂商">
            <el-input v-model="form.vendor" />
          </el-form-item>
          <el-form-item label="型号">
            <el-input v-model="form.model" />
          </el-form-item>
          <el-form-item label="序列号">
            <el-input v-model="form.sn" />
          </el-form-item>
          <el-form-item label="角色">
            <el-input v-model="form.role" placeholder="如 core / access / firewall" />
          </el-form-item>
          <el-form-item label="站点">
            <el-input v-model="form.site" />
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="form.status" style="width: 100%">
              <el-option label="在线" value="online" />
              <el-option label="离线" value="offline" />
              <el-option label="未知" value="" />
            </el-select>
          </el-form-item>
          <el-form-item label="生命周期">
            <el-select v-model="form.lifecycle_status" style="width: 100%">
              <el-option label="规划" value="planned" />
              <el-option label="上线中" value="staging" />
              <el-option label="生产中" value="production" />
              <el-option label="维护" value="maintenance" />
              <el-option label="下线" value="retired" />
            </el-select>
          </el-form-item>
          <el-form-item label="登录凭据">
            <el-select v-model="form.credential_id" clearable filterable style="width: 100%" placeholder="选择 SSH 凭据">
              <el-option v-for="item in sshCredentials" :key="item.id" :label="item.credential_name" :value="item.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="管理员凭据">
            <el-select v-model="form.admin_credential_id" clearable filterable style="width: 100%">
              <el-option v-for="item in sshCredentials" :key="item.id" :label="item.credential_name" :value="item.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="SNMP 凭据">
            <el-select v-model="form.snmp_credential_id" clearable filterable style="width: 100%">
              <el-option v-for="item in snmpCredentials" :key="item.id" :label="item.credential_name" :value="item.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="管理端口">
            <el-input-number v-model="form.management_port" :min="1" :max="65535" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="SNMP 端口">
            <el-input-number v-model="form.snmp_port" :min="1" :max="65535" controls-position="right" style="width: 100%" />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" :title="detail.hostname || '设备详情'" size="640px">
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="管理 IP">{{ detail.ip_address || '-' }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ detail.status || '-' }}</el-descriptions-item>
        <el-descriptions-item label="平台">{{ detail.platform || '-' }}</el-descriptions-item>
        <el-descriptions-item label="厂商">{{ detail.vendor || '-' }}</el-descriptions-item>
        <el-descriptions-item label="型号">{{ detail.model || '-' }}</el-descriptions-item>
        <el-descriptions-item label="序列号">{{ detail.sn || detail.serial_number || '-' }}</el-descriptions-item>
        <el-descriptions-item label="站点">{{ detail.site || '-' }}</el-descriptions-item>
        <el-descriptions-item label="生命周期">{{ detail.lifecycle_status || '-' }}</el-descriptions-item>
      </el-descriptions>

      <div class="netops-detail-section">
        <div class="netops-detail-head">
          <span>接口（{{ interfaceTotal }}）</span>
        </div>
        <el-table :data="interfaces" size="small" max-height="280">
          <el-table-column prop="interface_name" label="接口" min-width="130" />
          <el-table-column prop="description" label="描述" min-width="150" show-overflow-tooltip />
          <el-table-column label="状态" width="110">
            <template #default="{ row }">{{ row.admin_status }} / {{ row.oper_status }}</template>
          </el-table-column>
          <el-table-column prop="primary_ip" label="主 IP" width="130" />
        </el-table>
        <el-empty v-if="!interfaces.length" description="暂无接口数据" :image-size="70" />
      </div>

      <div class="netops-detail-section">
        <div class="netops-detail-head">
          <span>标签</span>
          <el-button v-if="canManageTags" link type="primary" size="small" :loading="tagSaving" @click="saveTags">保存标签</el-button>
        </div>
        <el-select v-model="selectedTagIds" multiple filterable style="width: 100%" placeholder="选择设备标签">
          <el-option v-for="item in tagDefinitions" :key="item.id" :label="`${item.category} / ${item.label}`" :value="item.id" />
        </el-select>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Monitor, Plus, RefreshRight } from '@element-plus/icons-vue'
import {
  createDevice,
  deleteDevice,
  getDevice,
  getDeviceSummary,
  getDeviceTags,
  listCredentials,
  listDeviceInterfaces,
  listDevices,
  listTagDefinitions,
  setDeviceTags,
  updateDevice,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.device.manage'))
const canManageTags = computed(() => authStore.hasPermission('netops.tag.manage'))

const loading = ref(false)
const saving = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const filters = ref({ search: '', platform: '', status: '', vendor: '' })
const summary = ref({ total: 0, online: 0, offline: 0, platforms: [] })
const vendorOptions = computed(() => [...new Set(rows.value.map((row) => row.vendor).filter(Boolean))])

const credentials = ref([])
const sshCredentials = computed(() => credentials.value.filter((item) => String(item.credential_type || '').startsWith('ssh')))
const snmpCredentials = computed(() => credentials.value.filter((item) => String(item.credential_type || '').startsWith('snmp')))

const dialogVisible = ref(false)
const editingId = ref('')
const formRef = ref(null)
const form = ref(defaultForm())
const rules = {
  hostname: [{ required: true, message: '请输入主机名', trigger: 'blur' }],
  ip_address: [{ required: true, message: '请输入管理 IP', trigger: 'blur' }],
}

const detailVisible = ref(false)
const detail = ref({})
const interfaces = ref([])
const interfaceTotal = ref(0)
const tagDefinitions = ref([])
const selectedTagIds = ref([])
const tagSaving = ref(false)

function defaultForm() {
  return {
    hostname: '',
    ip_address: '',
    platform: '',
    vendor: '',
    model: '',
    sn: '',
    role: '',
    site: '',
    status: 'online',
    lifecycle_status: 'staging',
    credential_id: '',
    admin_credential_id: '',
    snmp_credential_id: '',
    management_port: 22,
    snmp_port: 161,
  }
}

function credentialName(id) {
  if (!id) return '-'
  return credentials.value.find((item) => item.id === id)?.credential_name || id
}

async function load() {
  loading.value = true
  try {
    const data = await listDevices({ ...filters.value, page: page.value, page_size: pageSize.value })
    rows.value = data?.items || []
    total.value = data?.total || 0
    const stats = await getDeviceSummary()
    summary.value = stats || summary.value
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function applyStatusFilter(status) {
  filters.value.status = status
  reload()
}

async function loadOptions() {
  const [credentialData, tagData] = await Promise.all([
    listCredentials({ page: 1, page_size: 200 }),
    listTagDefinitions(),
  ])
  credentials.value = credentialData?.items || []
  tagDefinitions.value = tagData?.items || []
}

function openDialog(row = null) {
  editingId.value = row?.id || ''
  form.value = row
    ? {
        hostname: row.hostname || '',
        ip_address: row.ip_address || '',
        platform: row.platform || '',
        vendor: row.vendor || '',
        model: row.model || '',
        sn: row.sn || row.serial_number || '',
        role: row.role || '',
        site: row.site || '',
        status: row.status || '',
        lifecycle_status: row.lifecycle_status || 'staging',
        credential_id: row.credential_id || '',
        admin_credential_id: row.admin_credential_id || '',
        snmp_credential_id: row.snmp_credential_id || '',
        management_port: row.management_port || 22,
        snmp_port: row.snmp_port || 161,
      }
    : defaultForm()
  dialogVisible.value = true
}

async function submit() {
  await formRef.value?.validate()
  saving.value = true
  try {
    if (editingId.value) {
      await updateDevice(editingId.value, form.value)
      ElMessage.success('设备已更新')
    } else {
      await createDevice(form.value)
      ElMessage.success('设备已创建')
    }
    dialogVisible.value = false
    await load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除设备「${row.hostname}」？`, '删除设备', { type: 'warning' })
  await deleteDevice(row.id)
  ElMessage.success('设备已删除')
  await load()
}

async function openDetail(row) {
  detail.value = await getDevice(row.id)
  selectedTagIds.value = (detail.value.tags || []).map((item) => item.id)
  const data = await listDeviceInterfaces(row.id, { page: 1, page_size: 200 })
  interfaces.value = data?.items || []
  interfaceTotal.value = data?.total || 0
  detailVisible.value = true
}

async function saveTags() {
  tagSaving.value = true
  try {
    await setDeviceTags(detail.value.id, selectedTagIds.value)
    ElMessage.success('标签已保存')
  } finally {
    tagSaving.value = false
  }
}

onMounted(async () => {
  await Promise.all([load(), loadOptions()])
})
</script>

<style scoped>
.netops-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 12px;
}

.netops-detail-section {
  margin-top: 18px;
}

.netops-detail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}
</style>