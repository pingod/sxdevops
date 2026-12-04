<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Connection /></el-icon></span>
          <h2>冗余组</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ total }}</div>
        <div class="stat-label">冗余组总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ stats.active }}</div>
        <div class="stat-label">本页启用</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ stats.hsrp }}</div>
        <div class="stat-label">本页 HSRP</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ stats.other }}</div>
        <div class="stat-label">本页 VRRP / Anycast</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">FHRP / Anycast 组</span>
          <span class="toolbar-desc">
            冗余组绑定地址空间与成员设备，虚拟 IP 需与组处于同一地址空间；成员与 VIP 变更按修订号并发控制。
          </span>
        </div>
        <div class="workbench-card-actions">
          <el-input
            v-model="filters.q"
            clearable
            placeholder="搜索组号 / 名称 / 地址空间"
            style="width: 240px"
            @keyup.enter="reload"
            @clear="reload"
          />
          <el-select
            v-model="filters.addressSpaceId"
            clearable
            filterable
            placeholder="全部地址空间"
            style="width: 200px"
            @change="reload"
          >
            <el-option
              v-for="space in addressSpaces"
              :key="space.id"
              :label="space.name"
              :value="space.id"
            />
          </el-select>
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openCreate">新建冗余组</el-button>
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
        <el-table-column label="名称" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.display_name || row.group_id }}</template>
        </el-table-column>
        <el-table-column prop="group_id" label="组号" width="110" />
        <el-table-column label="协议" width="100">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ protocolLabel(row.protocol) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="address_space_name" label="地址空间" min-width="140" show-overflow-tooltip />
        <el-table-column label="地址族" width="86">
          <template #default="{ row }">IPv{{ row.address_family }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small" effect="plain">
              {{ row.status === 'active' ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="revision" label="修订" width="76" />
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <template v-if="canManage">
              <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
              <el-button link type="danger" size="small" @click="removeGroup(row)">删除</el-button>
            </template>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!loading && !rows.length" description="暂无冗余组数据" :image-size="80" />

      <div class="netops-fhrp-pagination">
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
      :title="editingId ? '编辑冗余组' : '新建冗余组'"
      width="620px"
      destroy-on-close
    >
      <el-form :model="form" label-width="100px">
        <el-form-item label="地址空间" required>
          <el-select v-model="form.address_space_id" filterable :disabled="!!editingId" style="width: 100%">
            <el-option
              v-for="space in addressSpaces"
              :key="space.id"
              :label="space.name"
              :value="space.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="组类型" required>
          <el-radio-group v-model="form.group_type" @change="onGroupTypeChange">
            <el-radio value="fhrp">FHRP</el-radio>
            <el-radio value="anycast">Anycast</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="协议" required>
          <el-select v-model="form.protocol" style="width: 100%">
            <el-option
              v-for="item in protocolOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="组号" required>
          <el-input v-model="form.group_id" placeholder="HSRP/VRRP 组号或 Anycast 标识" />
        </el-form-item>
        <el-form-item label="地址族">
          <el-radio-group v-model="form.address_family">
            <el-radio :value="4">IPv4</el-radio>
            <el-radio :value="6">IPv6</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="显示名称">
          <el-input v-model="form.display_name" placeholder="可选，便于识别" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" style="width: 100%">
            <el-option label="启用" value="active" />
            <el-option label="停用" value="disabled" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" :title="detailTitle" size="720px">
      <template v-if="activeGroup">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="组号">{{ activeGroup.group_id }}</el-descriptions-item>
          <el-descriptions-item label="协议">{{ protocolLabel(activeGroup.protocol) }}</el-descriptions-item>
          <el-descriptions-item label="地址空间">{{ activeGroup.address_space_name || activeGroup.address_space_id }}</el-descriptions-item>
          <el-descriptions-item label="地址族">IPv{{ activeGroup.address_family }}</el-descriptions-item>
          <el-descriptions-item label="状态">{{ activeGroup.status === 'active' ? '启用' : '停用' }}</el-descriptions-item>
          <el-descriptions-item label="修订">{{ activeGroup.revision }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatTime(activeGroup.created_at) }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatTime(activeGroup.updated_at) }}</el-descriptions-item>
        </el-descriptions>

        <div class="netops-fhrp-section">
          <div class="netops-fhrp-head">
            <span>当前状态（{{ currentData.items?.length || 0 }}）</span>
            <el-button
              link
              type="primary"
              size="small"
              :loading="currentLoading"
              @click="loadCurrent(activeGroup.id)"
            >
              刷新
            </el-button>
          </div>
          <el-alert
            v-if="currentError"
            type="warning"
            :closable="false"
            show-icon
            :title="currentError"
            style="margin-bottom: 8px"
          />
          <el-table v-loading="currentLoading" :data="currentData.items || []" size="small" max-height="240">
            <el-table-column prop="device_name" label="设备" min-width="110" show-overflow-tooltip />
            <el-table-column prop="interface_name" label="接口" min-width="100" show-overflow-tooltip />
            <el-table-column prop="state" label="状态" width="90" />
            <el-table-column prop="priority" label="优先级" width="78" />
            <el-table-column prop="virtual_ip" label="虚拟 IP" min-width="130" show-overflow-tooltip />
            <el-table-column prop="master_address" label="Master" min-width="130" show-overflow-tooltip />
            <el-table-column label="采集" width="90">
              <template #default="{ row }">
                <el-tag v-if="row.coverage_complete" type="success" size="small">完整</el-tag>
                <el-tag v-else type="warning" size="small">{{ row.collection_status || '待采集' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="观测时间" width="170">
              <template #default="{ row }">{{ formatTime(row.observed_at) }}</template>
            </el-table-column>
          </el-table>
          <el-empty
            v-if="!currentLoading && !(currentData.items || []).length"
            description="暂无当前 FHRP 观测"
            :image-size="60"
          />
          <el-table
            v-if="(currentData.collection_states || []).length"
            :data="currentData.collection_states"
            size="small"
            style="margin-top: 8px"
          >
            <el-table-column prop="device_name" label="成员采集" min-width="110" show-overflow-tooltip />
            <el-table-column prop="latest_status" label="最近状态" width="100" />
            <el-table-column prop="last_success_generation" label="成功代次" width="90" />
            <el-table-column label="最近成功" width="170">
              <template #default="{ row }">{{ formatTime(row.last_success_at) }}</template>
            </el-table-column>
            <el-table-column prop="last_error_code" label="错误码" min-width="120" show-overflow-tooltip />
          </el-table>
        </div>

        <div class="netops-fhrp-section">
          <div class="netops-fhrp-head">
            <span>成员（{{ activeGroup.members?.length || 0 }}）</span>
            <el-button v-if="canManage" link type="primary" size="small" @click="openMember">添加成员</el-button>
          </div>
          <el-table :data="activeGroup.members || []" size="small" max-height="260">
            <el-table-column prop="device_name" label="设备" min-width="120" show-overflow-tooltip />
            <el-table-column prop="interface_name" label="接口" min-width="120" show-overflow-tooltip />
            <el-table-column prop="role" label="角色" width="90" />
            <el-table-column prop="priority" label="优先级" width="78" />
            <el-table-column label="状态" width="80">
              <template #default="{ row }">{{ row.status === 'active' ? '活动' : '停用' }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="72">
              <template #default="{ row }">
                <el-button link type="danger" size="small" @click="removeMember(row)">移除</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-empty
            v-if="!activeGroup.members?.length"
            description="暂无组成员"
            :image-size="60"
          />
        </div>

        <div class="netops-fhrp-section">
          <div class="netops-fhrp-head">
            <span>虚拟 IP（{{ activeGroup.vips?.length || 0 }}）</span>
            <el-button v-if="canManage" link type="primary" size="small" @click="openVip">挂接虚拟 IP</el-button>
          </div>
          <el-table :data="activeGroup.vips || []" size="small" max-height="240">
            <el-table-column prop="address" label="地址" min-width="150" show-overflow-tooltip />
            <el-table-column prop="vip_type" label="类型" width="90" />
            <el-table-column label="状态" width="90">
              <template #default="{ row }">{{ row.status || '-' }}</template>
            </el-table-column>
            <el-table-column prop="prefix_id" label="前缀 ID" min-width="120" show-overflow-tooltip />
            <el-table-column label="挂接时间" width="170">
              <template #default="{ row }">{{ formatTime(row.linked_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="72">
              <template #default="{ row }">
                <el-button link type="danger" size="small" @click="detachVip(row)">解绑</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-empty
            v-if="!activeGroup.vips?.length"
            description="暂无虚拟 IP"
            :image-size="60"
          />
        </div>
      </template>
    </el-drawer>

    <el-dialog v-model="memberVisible" title="添加组成员" width="560px" destroy-on-close>
      <el-form :model="memberForm" label-width="90px">
        <el-form-item label="设备" required>
          <el-select
            v-model="memberForm.device_id"
            filterable
            placeholder="选择设备"
            style="width: 100%"
            @change="loadMemberInterfaces"
          >
            <el-option
              v-for="device in devices"
              :key="device.id"
              :label="`${device.hostname || device.id}${device.ip_address ? ` (${device.ip_address})` : ''}`"
              :value="device.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="接口" required>
          <el-select
            v-model="memberForm.interface_name"
            filterable
            allow-create
            default-first-option
            placeholder="选择或输入接口名称"
            style="width: 100%"
            @change="fillInterfaceId"
          >
            <el-option
              v-for="item in memberInterfaces"
              :key="item.id"
              :label="item.interface_name"
              :value="item.interface_name"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="角色">
          <el-input v-model="memberForm.role" placeholder="如 master / backup" />
        </el-form-item>
        <el-form-item label="优先级">
          <el-input-number v-model="memberForm.priority" :min="0" :max="255" :controls="false" style="width: 100%" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="memberForm.status" style="width: 100%">
            <el-option label="活动" value="active" />
            <el-option label="停用" value="disabled" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="memberVisible = false">取消</el-button>
        <el-button type="primary" :loading="memberSaving" @click="submitMember">添加</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="vipVisible" title="挂接虚拟 IP" width="520px" destroy-on-close>
      <el-form label-width="90px">
        <el-form-item label="虚拟 IP" required>
          <el-select
            v-model="vipForm.vip_id"
            filterable
            placeholder="选择同地址空间的虚拟 IP"
            style="width: 100%"
          >
            <el-option
              v-for="item in vipCandidates"
              :key="item.id"
              :label="`${item.address} · ${item.vip_type || 'vip'} · ${item.status || '-'}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <div class="netops-fhrp-hint">
        仅列出当前冗余组地址空间内、未释放的虚拟 IP；每个 Anycast 组只能挂接一个虚拟 IP。
      </div>
      <template #footer>
        <el-button @click="vipVisible = false">取消</el-button>
        <el-button type="primary" :loading="vipSaving" @click="submitVip">挂接</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Connection, RefreshRight } from '@element-plus/icons-vue'
import {
  addFhrpGroupMember,
  attachFhrpGroupVip,
  createFhrpGroup,
  deleteFhrpGroup,
  detachFhrpGroupVip,
  getFhrpGroup,
  getFhrpGroupCurrent,
  listDeviceInterfaces,
  listDevices,
  listFhrpGroups,
  listFhrpVipCandidates,
  listIpamAddressSpaces,
  removeFhrpGroupMember,
  updateFhrpGroup,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.ipam.manage'))

const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const errorMessage = ref('')
const filters = ref({ q: '', addressSpaceId: '' })
const addressSpaces = ref([])

const stats = computed(() => ({
  active: rows.value.filter((row) => row.status === 'active').length,
  hsrp: rows.value.filter((row) => row.protocol === 'hsrp').length,
  other: rows.value.filter((row) => row.protocol !== 'hsrp').length,
}))

const formVisible = ref(false)
const editingId = ref('')
const editingRevision = ref(0)
const saving = ref(false)
const form = ref(defaultForm())

const detailVisible = ref(false)
const activeGroup = ref(null)
const currentLoading = ref(false)
const currentError = ref('')
const currentData = ref({ items: [], collection_states: [] })
const detailTitle = computed(() => {
  if (!activeGroup.value) return '冗余组详情'
  return `${protocolLabel(activeGroup.value.protocol)} · ${activeGroup.value.display_name || activeGroup.value.group_id}`
})

const devices = ref([])
const memberInterfaces = ref([])
const memberVisible = ref(false)
const memberSaving = ref(false)
const memberForm = ref(defaultMemberForm())

const vipVisible = ref(false)
const vipSaving = ref(false)
const vipCandidates = ref([])
const vipForm = ref({ vip_id: '' })

const protocolOptions = computed(() => (
  form.value.group_type === 'anycast'
    ? [{ label: 'Anycast', value: 'anycast' }]
    : [{ label: 'HSRP', value: 'hsrp' }, { label: 'VRRP', value: 'vrrp' }]
))

function defaultForm() {
  return {
    address_space_id: '',
    group_type: 'fhrp',
    protocol: 'vrrp',
    group_id: '',
    address_family: 4,
    display_name: '',
    status: 'active',
  }
}

function defaultMemberForm() {
  return {
    device_id: '',
    interface_name: '',
    interface_id: '',
    role: '',
    priority: null,
    status: 'active',
  }
}

function protocolLabel(protocol) {
  return { hsrp: 'HSRP', vrrp: 'VRRP', anycast: 'Anycast' }[protocol] || protocol || '-'
}

function formatTime(value) {
  if (!value) return '-'
  return String(value).replace('T', ' ').replace(/\+.*$/, '').slice(0, 19)
}

async function loadAddressSpaces() {
  const data = await listIpamAddressSpaces({})
  addressSpaces.value = data?.items || []
}

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await listFhrpGroups({
      q: filters.value.q,
      address_space_id: filters.value.addressSpaceId,
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = data?.items || []
    total.value = data?.total || 0
  } catch (error) {
    rows.value = []
    total.value = 0
    errorMessage.value = error?.response?.data?.detail || '冗余组加载失败'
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
}

async function openEdit(row) {
  const detail = await getFhrpGroup(row.id)
  editingId.value = detail.id
  editingRevision.value = detail.revision
  form.value = {
    address_space_id: detail.address_space_id,
    group_type: detail.group_type,
    protocol: detail.protocol,
    group_id: detail.group_id,
    address_family: detail.address_family,
    display_name: detail.display_name || '',
    status: detail.status,
  }
  formVisible.value = true
}

function onGroupTypeChange(value) {
  if (value === 'anycast') {
    form.value.protocol = 'anycast'
  } else if (!['hsrp', 'vrrp'].includes(form.value.protocol)) {
    form.value.protocol = 'vrrp'
  }
}

async function submitForm() {
  if (!form.value.address_space_id) {
    ElMessage.warning('请选择地址空间。')
    return
  }
  if (!form.value.group_id.trim()) {
    ElMessage.warning('请输入组号。')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await updateFhrpGroup(editingId.value, {
        ...form.value,
        expected_revision: editingRevision.value,
      })
      ElMessage.success('冗余组已更新。')
    } else {
      await createFhrpGroup(form.value)
      ElMessage.success('冗余组已创建。')
    }
    formVisible.value = false
    await load()
    if (detailVisible.value && activeGroup.value) {
      await openDetail(activeGroup.value)
    }
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '冗余组保存失败')
  } finally {
    saving.value = false
  }
}

async function removeGroup(row) {
  await ElMessageBox.confirm(
    `确认删除冗余组「${row.display_name || row.group_id}」？需先移除成员与虚拟 IP 关联。`,
    '删除冗余组',
    { type: 'warning' },
  )
  try {
    await deleteFhrpGroup(row.id, row.revision)
    ElMessage.success('冗余组已删除。')
    if (activeGroup.value?.id === row.id) detailVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '冗余组删除失败')
  }
}

async function openDetail(row) {
  try {
    activeGroup.value = await getFhrpGroup(row.id)
    detailVisible.value = true
    loadCurrent(row.id)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '冗余组详情加载失败')
  }
}

async function loadCurrent(id) {
  if (!id) return
  currentLoading.value = true
  currentError.value = ''
  try {
    currentData.value = await getFhrpGroupCurrent(id)
  } catch (error) {
    currentData.value = { items: [], collection_states: [] }
    currentError.value = error?.response?.data?.detail || '当前 FHRP 观测加载失败'
  } finally {
    currentLoading.value = false
  }
}

async function loadDevices() {
  if (devices.value.length) return
  const data = await listDevices({ page: 1, page_size: 200 })
  devices.value = data?.items || []
}

async function openMember() {
  memberForm.value = defaultMemberForm()
  memberInterfaces.value = []
  memberVisible.value = true
  try {
    await loadDevices()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '设备列表加载失败')
  }
}

async function loadMemberInterfaces(deviceId) {
  memberForm.value.interface_id = ''
  memberInterfaces.value = []
  if (!deviceId) return
  try {
    const data = await listDeviceInterfaces(deviceId, { page: 1, page_size: 200 })
    memberInterfaces.value = data?.items || []
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '设备接口加载失败')
  }
}

function fillInterfaceId(name) {
  const matched = memberInterfaces.value.find((item) => item.interface_name === name)
  memberForm.value.interface_id = matched?.id || ''
}

async function submitMember() {
  if (!activeGroup.value) return
  if (!memberForm.value.device_id) {
    ElMessage.warning('请选择设备。')
    return
  }
  if (!memberForm.value.interface_name.trim()) {
    ElMessage.warning('请选择或输入接口名称。')
    return
  }
  memberSaving.value = true
  try {
    await addFhrpGroupMember(activeGroup.value.id, {
      expected_revision: activeGroup.value.revision,
      device_id: memberForm.value.device_id,
      interface_name: memberForm.value.interface_name,
      interface_id: memberForm.value.interface_id || undefined,
      role: memberForm.value.role || undefined,
      priority: memberForm.value.priority,
      status: memberForm.value.status,
    })
    ElMessage.success('成员已添加。')
    memberVisible.value = false
    await openDetail(activeGroup.value)
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '成员添加失败')
  } finally {
    memberSaving.value = false
  }
}

async function removeMember(member) {
  if (!activeGroup.value) return
  await ElMessageBox.confirm(
    `确认移除成员「${member.device_name || member.device_id} / ${member.interface_name}」？`,
    '移除成员',
    { type: 'warning' },
  )
  try {
    await removeFhrpGroupMember(
      activeGroup.value.id,
      member.id,
      activeGroup.value.revision,
    )
    ElMessage.success('成员已移除。')
    await openDetail(activeGroup.value)
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '成员移除失败')
  }
}

async function openVip() {
  vipForm.value = { vip_id: '' }
  vipCandidates.value = []
  vipVisible.value = true
  try {
    const data = await listFhrpVipCandidates(activeGroup.value.id, {})
    vipCandidates.value = data?.items || []
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '虚拟 IP 列表加载失败')
  }
}

async function submitVip() {
  if (!activeGroup.value) return
  if (!vipForm.value.vip_id) {
    ElMessage.warning('请选择虚拟 IP。')
    return
  }
  vipSaving.value = true
  try {
    await attachFhrpGroupVip(activeGroup.value.id, {
      expected_revision: activeGroup.value.revision,
      vip_id: vipForm.value.vip_id,
    })
    ElMessage.success('虚拟 IP 已挂接。')
    vipVisible.value = false
    await openDetail(activeGroup.value)
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '虚拟 IP 挂接失败')
  } finally {
    vipSaving.value = false
  }
}

async function detachVip(vip) {
  if (!activeGroup.value) return
  await ElMessageBox.confirm(
    `确认解绑虚拟 IP「${vip.address}」？`,
    '解绑虚拟 IP',
    { type: 'warning' },
  )
  try {
    await detachFhrpGroupVip(
      activeGroup.value.id,
      vip.vip_id,
      activeGroup.value.revision,
    )
    ElMessage.success('虚拟 IP 已解绑。')
    await openDetail(activeGroup.value)
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '虚拟 IP 解绑失败')
  }
}

onMounted(async () => {
  await Promise.all([loadAddressSpaces(), load()])
})
</script>

<style scoped>
.netops-fhrp-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}

.netops-fhrp-section {
  margin-top: 18px;
}

.netops-fhrp-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-fhrp-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}
</style>