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
          <el-button @click="openPolicy">
            <el-icon><Timer /></el-icon>
            轮换计划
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
        <el-table-column label="操作" width="330" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDevices(row)">设备</el-button>
            <el-button v-if="row.credential_type === 'ssh_password'" link type="primary" size="small" @click="openRotationHistory(row)">轮换记录</el-button>
            <el-button v-if="canManage && row.credential_type === 'ssh_password'" link type="primary" size="small" @click="openRotate(row)">轮换</el-button>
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

    <el-dialog v-model="rotationVisible" :title="rotationTitle" width="760px" destroy-on-close @closed="closeRotation">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="双密码滚动：逐台设备改密并验证，全部成功后才提交凭据库；任一台失败会回滚已改设备。"
        class="netops-rotation-alert"
      />
      <el-form label-width="100px">
        <el-form-item label="当前密码" required>
          <el-input v-model="rotationForm.old_password" type="password" show-password placeholder="用于确认操作并供设备登录" />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="rotationForm.new_password" type="password" show-password placeholder="留空由系统生成 20 位随机密码" />
        </el-form-item>
      </el-form>
      <div v-if="rotationJob" class="netops-rotation-progress">
        <div class="netops-rotation-head">
          <span>轮换进度</span>
          <el-button link type="primary" size="small" :loading="rotationLoading" @click="refreshRotationJob">刷新</el-button>
        </div>
        <el-alert
          :type="rotationJob.status === 'succeeded' ? 'success' : ['failed', 'manual_intervention'].includes(rotationJob.status) ? 'error' : 'warning'"
          :closable="false"
          show-icon
          :title="`${statusLabel(rotationJob.status)} · 凭据提交：${centralLabel(rotationJob.central_commit_status)}`"
        />
        <el-table :data="rotationJob.targets" size="small" max-height="240" class="netops-rotation-targets">
          <el-table-column prop="hostname" label="设备" min-width="140" />
          <el-table-column prop="role" label="角色" width="90" />
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="statusTag(row.status)">{{ statusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="error_message" label="错误" min-width="200" show-overflow-tooltip />
        </el-table>
      </div>
      <template #footer>
        <el-button @click="rotationVisible = false">关闭</el-button>
        <el-button type="primary" :loading="rotationSubmitting" @click="submitRotation">开始轮换</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="rotationHistoryVisible" :title="`轮换记录 · ${historyCredential.credential_name || ''}`" width="920px" destroy-on-close>
      <div class="netops-rotation-history-head">
        <span class="netops-rotation-hint">记录只展示设备与状态，不包含任何密码。</span>
        <el-button size="small" :loading="historyLoading" @click="loadRotationHistory">刷新</el-button>
      </div>
      <el-table
        v-loading="historyLoading"
        :data="rotationJobs"
        row-key="job_id"
        size="small"
        max-height="480"
        @expand-change="onRotationExpand"
      >
        <el-table-column type="expand">
          <template #default="{ row }">
            <el-table v-if="rotationTargets[row.job_id]" :data="rotationTargets[row.job_id]" size="small">
              <el-table-column prop="hostname" label="设备" min-width="140" />
              <el-table-column prop="role" label="角色" width="90" />
              <el-table-column label="状态" width="100">
                <template #default="{ row: target }">
                  <el-tag size="small" :type="statusTag(target.status)">{{ statusLabel(target.status) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="attempt_count" label="尝试" width="70" />
              <el-table-column prop="error_message" label="错误" min-width="220" show-overflow-tooltip />
            </el-table>
            <el-empty v-else description="加载中" :image-size="50" />
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="发起时间" width="170" />
        <el-table-column prop="actor_username" label="操作人" width="110" />
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTag(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="凭据提交" width="110">
          <template #default="{ row }">{{ centralLabel(row.central_commit_status) }}</template>
        </el-table-column>
        <el-table-column label="设备" width="130">
          <template #default="{ row }">{{ row.succeeded_count }} / {{ row.target_count }} 成功</template>
        </el-table-column>
        <el-table-column label="操作" width="100">
          <template #default="{ row }">
            <el-button
              v-if="canManage && row.status === 'failed' && ['unchanged', 'blocked'].includes(row.central_commit_status)"
              link
              type="primary"
              size="small"
              @click="retryRotation(row)"
            >重试</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无轮换记录" :image-size="70" />
        </template>
      </el-table>
    </el-dialog>

    <el-drawer v-model="policyVisible" title="凭据轮换计划" size="720px">
      <el-form label-width="120px" class="netops-policy-form">
        <el-form-item label="自动轮换">
          <el-switch v-model="policy.auto_rotate_enabled" :disabled="!canManage" />
        </el-form-item>
        <el-form-item label="轮换周期（天）">
          <el-input-number v-model="policy.interval_days" :min="1" :max="3650" :disabled="!canManage" />
        </el-form-item>
        <el-form-item label="提前提醒（天）">
          <el-input-number v-model="policy.notify_days" :min="1" :max="365" :disabled="!canManage" />
        </el-form-item>
        <el-form-item label="执行时间">
          <div class="netops-policy-time">
            <el-input-number v-model="policy.schedule_hour" :min="0" :max="23" :disabled="!canManage" />
            <span>:</span>
            <el-input-number v-model="policy.schedule_minute" :min="0" :max="59" :disabled="!canManage" />
          </div>
        </el-form-item>
        <el-form-item label="轮换角色">
          <el-checkbox-group v-model="policy.included_roles" :disabled="!canManage">
            <el-checkbox value="normal">普通账号</el-checkbox>
            <el-checkbox value="admin">管理员</el-checkbox>
            <el-checkbox value="enable">Enable</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
      </el-form>
      <div v-if="canManage" class="netops-policy-actions">
        <el-button :loading="policyImpactLoading" @click="previewPolicyImpact">预览影响</el-button>
        <el-button type="primary" :loading="policySaving" @click="savePolicy">保存计划</el-button>
      </div>
      <el-alert
        v-if="policyImpact"
        type="info"
        :closable="false"
        show-icon
        :title="`影响 ${policyImpact.total_devices ?? 0} 台设备：已过期 ${policyImpact.expired_accounts_count ?? 0} 个账号，即将到期 ${policyImpact.expiring_soon_accounts_count ?? 0} 个，未配置到期时间 ${policyImpact.unconfigured_accounts_count ?? 0} 个`"
        class="netops-policy-impact"
      />
      <template v-if="canManage">
        <el-divider content-position="left">即将到期</el-divider>
        <el-table v-loading="expiringLoading" :data="expiringItems" size="small" max-height="260">
          <el-table-column prop="hostname" label="设备" min-width="140" />
          <el-table-column prop="role" label="角色" width="90" />
          <el-table-column prop="password_expires_at" label="到期时间" min-width="170" />
          <el-table-column prop="days_remaining" label="剩余天数" width="100" />
          <template #empty>
            <el-empty description="没有即将到期的账号" :image-size="60" />
          </template>
        </el-table>
      </template>
    </el-drawer>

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
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Key, Plus, RefreshRight, Timer } from '@element-plus/icons-vue'
import {
  createCredential,
  deleteCredential,
  getCredentialRotation,
  getCredentialRotationExpiring,
  getCredentialRotationPolicy,
  getCredentialRotationPolicyImpact,
  listCredentialDevices,
  listCredentialRotations,
  listCredentials,
  retryCredentialRotation,
  rotateCredential,
  updateCredential,
  updateCredentialRotationPolicy,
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

const rotationVisible = ref(false)
const rotationCredential = ref({})
const retryJobId = ref('')
const rotationForm = ref({ old_password: '', new_password: '' })
const rotationSubmitting = ref(false)
const rotationLoading = ref(false)
const rotationJob = ref(null)
let rotationPollTimer = null
const rotationTitle = computed(() => {
  const name = rotationCredential.value.credential_name || ''
  return retryJobId.value ? `重试轮换 · ${name}` : `密码轮换 · ${name}`
})

const rotationHistoryVisible = ref(false)
const historyCredential = ref({})
const rotationJobs = ref([])
const rotationTargets = ref({})
const historyLoading = ref(false)

const policyVisible = ref(false)
const policy = ref(defaultPolicy())
const policyImpact = ref(null)
const policyImpactLoading = ref(false)
const policySaving = ref(false)
const expiringItems = ref([])
const expiringLoading = ref(false)

const STATUS_LABELS = {
  queued: '排队中',
  preflight: '预检',
  running: '执行中',
  succeeded: '成功',
  failed: '失败',
  manual_intervention: '需人工处理',
  cancelled: '已取消',
  timeout: '超时',
}
const CENTRAL_LABELS = {
  pending: '待提交',
  committed: '已提交',
  unchanged: '未变更',
  blocked: '已阻断',
  commit_failed: '提交失败',
  manual_intervention: '需人工处理',
}
const TERMINAL_STATUSES = ['succeeded', 'failed', 'manual_intervention', 'cancelled', 'timeout']

function defaultPolicy() {
  return {
    auto_rotate_enabled: false,
    interval_days: 90,
    notify_days: 14,
    schedule_hour: 2,
    schedule_minute: 0,
    included_roles: ['admin'],
  }
}

function statusLabel(value) {
  return STATUS_LABELS[value] || value || '-'
}

function centralLabel(value) {
  return CENTRAL_LABELS[value] || value || '-'
}

function statusTag(value) {
  if (value === 'succeeded' || value === 'committed') return 'success'
  if (['failed', 'timeout', 'manual_intervention', 'commit_failed'].includes(value)) return 'danger'
  if (['running', 'preflight'].includes(value)) return 'warning'
  return 'info'
}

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

function stopRotationPolling() {
  if (rotationPollTimer) {
    clearInterval(rotationPollTimer)
    rotationPollTimer = null
  }
}

function startRotationPolling() {
  stopRotationPolling()
  rotationPollTimer = setInterval(() => refreshRotationJob(true), 2000)
}

async function refreshRotationJob(silent = false) {
  if (!rotationJob.value?.job_id || !rotationCredential.value.id) return
  if (!silent) rotationLoading.value = true
  try {
    rotationJob.value = await getCredentialRotation(
      rotationCredential.value.id,
      rotationJob.value.job_id,
    )
    if (TERMINAL_STATUSES.includes(rotationJob.value.status)) {
      stopRotationPolling()
      if (rotationHistoryVisible.value) await loadRotationHistory()
    }
  } finally {
    rotationLoading.value = false
  }
}

function resetRotationDialog(row, retryId = '') {
  rotationCredential.value = row || {}
  retryJobId.value = retryId
  rotationForm.value = { old_password: '', new_password: '' }
  rotationJob.value = null
  rotationVisible.value = true
}

function openRotate(row) {
  resetRotationDialog(row)
}

function retryRotation(row) {
  resetRotationDialog(historyCredential.value, row.job_id)
}

function closeRotation() {
  stopRotationPolling()
  rotationJob.value = null
  rotationForm.value = { old_password: '', new_password: '' }
  retryJobId.value = ''
}

async function submitRotation() {
  if (!rotationForm.value.old_password) {
    ElMessage.warning('请输入当前密码以确认轮换')
    return
  }
  if (!rotationCredential.value.id) return
  rotationSubmitting.value = true
  try {
    const payload = { old_password: rotationForm.value.old_password }
    if (rotationForm.value.new_password) payload.new_password = rotationForm.value.new_password
    rotationJob.value = retryJobId.value
      ? await retryCredentialRotation(rotationCredential.value.id, retryJobId.value, payload)
      : await rotateCredential(rotationCredential.value.id, payload)
    ElMessage.success('轮换任务已启动')
    if (!TERMINAL_STATUSES.includes(rotationJob.value.status)) startRotationPolling()
    if (rotationHistoryVisible.value) await loadRotationHistory()
  } finally {
    rotationSubmitting.value = false
  }
}

async function openRotationHistory(row) {
  historyCredential.value = row
  rotationJobs.value = []
  rotationTargets.value = {}
  rotationHistoryVisible.value = true
  await loadRotationHistory()
}

async function loadRotationHistory() {
  if (!historyCredential.value.id) return
  historyLoading.value = true
  try {
    const data = await listCredentialRotations(historyCredential.value.id, { page: 1, page_size: 100 })
    rotationJobs.value = data?.items || []
  } finally {
    historyLoading.value = false
  }
}

async function onRotationExpand(row, expandedRows) {
  const expanded = (expandedRows || []).some((item) => item.job_id === row.job_id)
  if (!expanded || rotationTargets.value[row.job_id]) return
  const data = await getCredentialRotation(historyCredential.value.id, row.job_id)
  rotationTargets.value = { ...rotationTargets.value, [row.job_id]: data?.targets || [] }
}

async function openPolicy() {
  policyVisible.value = true
  policyImpact.value = null
  expiringItems.value = []
  await loadPolicy()
  if (canManage.value) await loadExpiring()
}

async function loadPolicy() {
  const data = await getCredentialRotationPolicy()
  policy.value = {
    ...defaultPolicy(),
    ...(data || {}),
    included_roles: data?.included_roles?.length ? data.included_roles : ['admin'],
  }
}

async function loadExpiring() {
  expiringLoading.value = true
  try {
    const data = await getCredentialRotationExpiring()
    expiringItems.value = data?.items || []
  } finally {
    expiringLoading.value = false
  }
}

async function previewPolicyImpact() {
  policyImpactLoading.value = true
  try {
    policyImpact.value = await getCredentialRotationPolicyImpact({
      roles: (policy.value.included_roles || []).join(','),
    })
  } finally {
    policyImpactLoading.value = false
  }
}

async function savePolicy() {
  policySaving.value = true
  try {
    await updateCredentialRotationPolicy({ ...policy.value })
    ElMessage.success('轮换计划已保存')
    await Promise.all([loadPolicy(), loadExpiring(), previewPolicyImpact()])
  } finally {
    policySaving.value = false
  }
}

onMounted(load)
onUnmounted(stopRotationPolling)
</script>

<style scoped>
.workbench-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.netops-rotation-alert {
  margin-bottom: 14px;
}

.netops-rotation-progress {
  margin-top: 8px;
}

.netops-rotation-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  font-weight: 600;
}

.netops-rotation-targets {
  margin-top: 10px;
}

.netops-rotation-history-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.netops-rotation-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-policy-form {
  margin-top: 6px;
}

.netops-policy-time {
  display: flex;
  align-items: center;
  gap: 8px;
}

.netops-policy-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-bottom: 12px;
}

.netops-policy-impact {
  margin-bottom: 8px;
}
</style>