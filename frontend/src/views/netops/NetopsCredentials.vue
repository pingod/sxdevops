<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Key /></el-icon></span>
          <h2>网络凭据</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <button type="button" class="audit-card audit-card--inline audit-card--action" :class="{ 'is-active': !typeFilter }" @click="applyTypeFilter('')">
        <div class="stat-value">{{ allRows.length }}</div>
        <div class="stat-label">凭据总数</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action" :class="{ 'is-active': typeFilter === 'ssh_password' }" @click="applyTypeFilter('ssh_password')">
        <div class="stat-value">{{ sshCount }}</div>
        <div class="stat-label">SSH 凭据</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action" :class="{ 'is-active': snmpActive }" @click="applyTypeFilter(typeFilter === 'snmpv2' ? '' : 'snmpv2')">
        <div class="stat-value">{{ snmpCount }}</div>
        <div class="stat-label">SNMP 凭据</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ boundDeviceCount }}</div>
        <div class="stat-label">绑定设备</div>
      </button>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">凭据列表</span>
          <span class="toolbar-desc">凭据只以密文保存，接口返回时不会回传密码。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openDialog()">
            <el-icon><Plus /></el-icon>
            新建凭据
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="search" clearable placeholder="搜索凭据名称或账号" style="width: 240px" @keyup.enter="load" @clear="load" />
          <el-select v-model="typeFilter" clearable placeholder="凭据类型" style="width: 150px" @change="load">
            <el-option v-for="item in CREDENTIAL_TYPES" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-button @click="load">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column prop="credential_name" label="凭据名称" min-width="180" />
        <el-table-column label="类型" width="130">
          <template #default="{ row }">
            <el-tag size="small" :type="typeTag(row.credential_type)">{{ typeLabel(row.credential_type) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="username" label="账号" min-width="140" />
        <el-table-column label="账号角色" width="110">
          <template #default="{ row }">{{ accountRoleLabel(row.account_role) }}</template>
        </el-table-column>
        <el-table-column label="绑定设备" width="100">
          <template #default="{ row }">{{ row.device_count || 0 }}</template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="180" />
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDevices(row)">设备</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openDialog(row)">编辑</el-button>
            <el-button v-if="canManage" link type="danger" size="small" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无凭据" :image-size="80" />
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

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑凭据' : '新建凭据'" width="640px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="110px">
        <el-form-item label="凭据名称" prop="credential_name">
          <el-input v-model="form.credential_name" maxlength="80" />
        </el-form-item>
        <el-form-item label="凭据类型" prop="credential_type">
          <el-select v-model="form.credential_type" style="width: 100%">
            <el-option v-for="item in CREDENTIAL_TYPES" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>
        <template v-if="isSnmp">
          <el-form-item v-if="form.credential_type === 'snmpv2'" label="Community" prop="snmp_community">
            <el-input v-model="form.snmp_community" type="password" show-password :placeholder="editingId ? '留空表示不修改' : ''" />
          </el-form-item>
          <template v-else>
            <el-form-item label="SNMP 服务" prop="snmp_server">
              <el-input v-model="form.snmp_server" placeholder="可选，snmp-server host" />
            </el-form-item>
            <el-form-item label="安全级别" prop="snmp_security_level">
              <el-select v-model="form.snmp_security_level" style="width: 100%">
                <el-option label="noAuthNoPriv" value="noauthnopriv" />
                <el-option label="authNoPriv" value="authnopriv" />
                <el-option label="authPriv" value="authpriv" />
              </el-select>
            </el-form-item>
            <el-form-item label="认证协议">
              <el-select v-model="form.snmp_auth_protocol" style="width: 100%">
                <el-option label="SHA" value="SHA" />
                <el-option label="MD5" value="MD5" />
              </el-select>
            </el-form-item>
            <el-form-item label="认证密码">
              <el-input v-model="form.snmp_auth_password" type="password" show-password :placeholder="editingId ? '留空表示不修改' : ''" />
            </el-form-item>
            <el-form-item label="加密协议">
              <el-select v-model="form.snmp_priv_protocol" style="width: 100%">
                <el-option label="AES" value="AES" />
                <el-option label="DES" value="DES" />
              </el-select>
            </el-form-item>
            <el-form-item label="加密密码">
              <el-input v-model="form.snmp_priv_password" type="password" show-password :placeholder="editingId ? '留空表示不修改' : ''" />
            </el-form-item>
          </template>
        </template>
        <template v-else>
          <el-form-item label="登录账号" prop="username">
            <el-input v-model="form.username" maxlength="80" />
          </el-form-item>
          <el-form-item :label="form.credential_type === 'ssh_key' ? '私钥' : '登录密码'">
            <el-input
              v-if="form.credential_type === 'ssh_key'"
              v-model="form.private_key"
              type="textarea"
              :rows="5"
              :placeholder="editingId ? '留空表示不修改' : '粘贴 PEM 私钥'"
            />
            <el-input v-else v-model="form.password" type="password" show-password :placeholder="editingId ? '留空表示不修改' : ''" />
          </el-form-item>
          <el-form-item label="Enable 密码">
            <el-input v-model="form.enable_password" type="password" show-password :placeholder="editingId ? '留空表示不修改' : '可选'" />
          </el-form-item>
        </template>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="devicesVisible" title="绑定设备" size="480px">
      <el-table :data="credentialDevices" size="small">
        <el-table-column prop="hostname" label="主机名" min-width="140" />
        <el-table-column prop="ip_address" label="管理 IP" min-width="130" />
        <el-table-column prop="platform" label="平台" width="110" />
      </el-table>
      <el-empty v-if="!credentialDevices.length" description="尚未绑定设备" :image-size="70" />
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Key, Plus, RefreshRight } from '@element-plus/icons-vue'
import {
  createCredential,
  deleteCredential,
  listCredentialDevices,
  listCredentials,
  updateCredential,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const CREDENTIAL_TYPES = [
  { value: 'ssh_password', label: 'SSH 密码' },
  { value: 'ssh_key', label: 'SSH 私钥' },
  { value: 'snmpv2', label: 'SNMP v2c' },
  { value: 'snmpv3', label: 'SNMP v3' },
]

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.credential.manage'))

const loading = ref(false)
const saving = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const search = ref('')
const typeFilter = ref('')
const allRows = ref([])

const dialogVisible = ref(false)
const editingId = ref('')
const formRef = ref(null)
const form = ref(defaultForm())
const rules = {
  credential_name: [{ required: true, message: '请输入凭据名称', trigger: 'blur' }],
  credential_type: [{ required: true, message: '请选择凭据类型', trigger: 'change' }],
}
const devicesVisible = ref(false)
const credentialDevices = ref([])

const isSnmp = computed(() => form.value.credential_type.startsWith('snmp'))
const snmpActive = computed(() => typeFilter.value === 'snmpv2' || typeFilter.value === 'snmpv3')
const sshCount = computed(() => allRows.value.filter((row) => String(row.credential_type || '').startsWith('ssh')).length)
const snmpCount = computed(() => allRows.value.filter((row) => String(row.credential_type || '').startsWith('snmp')).length)
const boundDeviceCount = computed(() => allRows.value.reduce((sum, row) => sum + Number(row.device_count || 0), 0))

function defaultForm() {
  return {
    credential_name: '',
    credential_type: 'ssh_password',
    username: '',
    password: '',
    enable_password: '',
    private_key: '',
    snmp_community: '',
    snmp_server: '',
    snmp_security_level: 'authpriv',
    snmp_auth_protocol: 'SHA',
    snmp_auth_password: '',
    snmp_priv_protocol: 'AES',
    snmp_priv_password: '',
  }
}

const typeLabel = (type) => CREDENTIAL_TYPES.find((item) => item.value === type)?.label || type || '-'
const typeTag = (type) => (String(type || '').startsWith('snmp') ? 'warning' : 'primary')
const accountRoleLabel = (role) => ({ normal: '普通账号', admin: '管理员', unbound: '未绑定' }[role] || role || '-')

async function load() {
  loading.value = true
  try {
    const [data, all] = await Promise.all([
      listCredentials({
        search: search.value,
        credential_type: typeFilter.value,
        page: page.value,
        page_size: pageSize.value,
      }),
      listCredentials({ page: 1, page_size: 200 }),
    ])
    rows.value = data?.items || []
    total.value = data?.total || 0
    allRows.value = all?.items || []
  } finally {
    loading.value = false
  }
}

function applyTypeFilter(value) {
  typeFilter.value = value
  page.value = 1
  load()
}

function openDialog(row = null) {
  editingId.value = row?.id || ''
  form.value = row
    ? {
        credential_name: row.credential_name || '',
        credential_type: row.credential_type || 'ssh_password',
        username: row.username || '',
        password: '',
        enable_password: '',
        private_key: '',
        snmp_community: '',
        snmp_server: row.snmp_server || '',
        snmp_security_level: row.snmp_security_level || 'authpriv',
        snmp_auth_protocol: row.snmp_auth_protocol || 'SHA',
        snmp_auth_password: '',
        snmp_priv_protocol: row.snmp_priv_protocol || 'AES',
        snmp_priv_password: '',
      }
    : defaultForm()
  dialogVisible.value = true
}

function buildPayload() {
  const payload = { ...form.value }
  if (editingId.value) {
    for (const key of ['password', 'enable_password', 'private_key', 'snmp_community', 'snmp_auth_password', 'snmp_priv_password']) {
      if (!payload[key]) delete payload[key]
    }
  }
  return payload
}

async function submit() {
  await formRef.value?.validate()
  saving.value = true
  try {
    if (editingId.value) {
      await updateCredential(editingId.value, buildPayload())
      ElMessage.success('凭据已更新')
    } else {
      await createCredential(buildPayload())
      ElMessage.success('凭据已创建')
    }
    dialogVisible.value = false
    await load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除凭据「${row.credential_name}」？`, '删除凭据', { type: 'warning' })
  await deleteCredential(row.id)
  ElMessage.success('凭据已删除')
  await load()
}

async function openDevices(row) {
  const data = await listCredentialDevices(row.id)
  credentialDevices.value = data?.items || []
  devicesVisible.value = true
}

onMounted(load)
</script>

<style scoped>
.workbench-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>