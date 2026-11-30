<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Connection /></el-icon></span>
          <h2>LibreNMS 兼容</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ instances.items.length }}</div>
        <div class="stat-label">实例总数</div>
      </div>
      <div class="audit-card audit-card--inline" :class="healthyCount ? 'audit-card--success' : 'audit-card--warning'">
        <div class="stat-value">{{ healthyCount }}</div>
        <div class="stat-label">健康实例</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ enabledCount }}</div>
        <div class="stat-label">已启用</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ bindings.items.length }}</div>
        <div class="stat-label">设备绑定</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">LibreNMS 实例</span>
          <span class="toolbar-desc">新建实例默认停用；通过健康检查后才能启用。API Token 来自凭据中心的 api_token 凭据。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="instances.loading" @click="loadAll">刷新</el-button>
          <el-button v-if="canManage" type="primary" @click="openInstanceDialog()">新建实例</el-button>
        </div>
      </div>

      <el-table v-loading="instances.loading" :data="instances.items" stripe empty-text="尚未配置 LibreNMS 实例">
        <el-table-column label="实例" min-width="220">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.display_name }}</span>
              <span class="netops-device-sub">{{ row.base_url }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="健康" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="healthTagType(row.health_state)">
              {{ healthLabel(row.health_state) }}
            </el-tag>
            <span class="netops-device-sub">{{ row.health_checked_at ? formatTime(row.health_checked_at) : '未检查' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="版本" min-width="150">
          <template #default="{ row }">
            <span>{{ row.engine_version || '-' }}</span>
            <span class="netops-device-sub">{{ row.engine_commit || '' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="凭据" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="row.has_token ? 'success' : 'danger'">
              {{ row.has_token ? '已配置' : '缺失' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column v-if="canManage" label="操作" width="240" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :loading="instances.checkingId === row.id" @click="checkHealth(row)">健康检查</el-button>
            <el-button link type="primary" size="small" @click="viewNativeDevices(row)">设备</el-button>
            <el-button link type="primary" size="small" @click="openInstanceDialog(row)">编辑</el-button>
            <el-button link :type="row.enabled ? 'warning' : 'success'" size="small" @click="toggleInstance(row)">
              {{ row.enabled ? '停用' : '启用' }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">设备绑定</span>
          <span class="toolbar-desc">绑定前会向 LibreNMS 校验原生设备 ID；需要已启用且健康的实例。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button v-if="canManage" type="primary" @click="openBindingDialog">新建绑定</el-button>
        </div>
      </div>

      <el-table v-loading="bindings.loading" :data="bindings.items" stripe empty-text="尚未绑定设备">
        <el-table-column label="网络设备" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.hostname || row.device_id }}</span>
              <span class="netops-device-sub">{{ row.device_id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="LibreNMS 设备" min-width="200">
          <template #default="{ row }">
            <span>{{ row.librenms_hostname || row.librenms_device_id || '-' }}</span>
            <span class="netops-device-sub">{{ row.instance_name || row.instance_id }}</span>
          </template>
        </el-table-column>
        <el-table-column label="期望 / 同步" width="160">
          <template #default="{ row }">
            <el-tag size="small" :type="row.desired_state === 'enabled' ? 'success' : 'info'">
              {{ row.desired_state === 'enabled' ? '启用' : '停用' }}
            </el-tag>
            <span class="netops-device-sub">{{ syncLabel(row.sync_status) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="最近同步" min-width="160">
          <template #default="{ row }">{{ formatTime(row.last_sync_at) }}</template>
        </el-table-column>
        <el-table-column label="错误" min-width="160">
          <template #default="{ row }">{{ row.last_error_code || '-' }}</template>
        </el-table-column>
        <el-table-column v-if="canManage" label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button
              link
              type="danger"
              size="small"
              :disabled="row.desired_state === 'disabled'"
              @click="disableBinding(row)"
            >停用</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="instanceDialog.visible" :title="instanceDialog.id ? '编辑 LibreNMS 实例' : '新建 LibreNMS 实例'" width="560px">
      <el-form label-width="120px">
        <el-form-item label="名称" required>
          <el-input v-model="instanceDialog.displayName" maxlength="128" />
        </el-form-item>
        <el-form-item label="Base URL" required>
          <el-input v-model="instanceDialog.baseUrl" maxlength="512" placeholder="http://librenms:8000" />
        </el-form-item>
        <el-form-item label="API Token 凭据" required>
          <el-select v-model="instanceDialog.tokenCredentialId" filterable style="width: 100%" placeholder="选择 api_token 凭据">
            <el-option
              v-for="item in credentials.items"
              :key="item.id"
              :label="item.credential_name || item.id"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-if="instanceDialog.id" label="启用">
          <el-switch v-model="instanceDialog.enabled" :disabled="instanceDialog.healthState !== 'healthy'" />
          <span class="netops-device-sub">仅健康实例可启用</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="instanceDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="instanceDialog.saving" @click="saveInstance">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="bindingDialog.visible" title="新建设备绑定" width="600px">
      <el-form label-width="120px">
        <el-form-item label="网络设备" required>
          <el-select v-model="bindingDialog.deviceId" filterable style="width: 100%" placeholder="选择设备">
            <el-option
              v-for="item in devices.items"
              :key="item.id"
              :label="`${item.hostname || item.id} (${item.ip_address || item.management_ip || '-'})`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="LibreNMS 实例" required>
          <el-select v-model="bindingDialog.instanceId" style="width: 100%" placeholder="选择已启用且健康的实例">
            <el-option
              v-for="item in bindableInstances"
              :key="item.id"
              :label="item.display_name"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="原生设备 ID" required>
          <el-input v-model="bindingDialog.nativeDeviceId" maxlength="128" placeholder="LibreNMS device_id" />
        </el-form-item>
        <el-form-item label="原生主机名">
          <el-input v-model="bindingDialog.nativeHostname" maxlength="255" placeholder="可选，留空取 LibreNMS 返回值" />
        </el-form-item>
        <el-form-item label="采集器">
          <el-input v-model="bindingDialog.collectorId" maxlength="128" placeholder="可选" />
        </el-form-item>
        <el-form-item label="Poller 组">
          <el-input v-model="bindingDialog.pollerGroup" maxlength="128" placeholder="可选" />
        </el-form-item>
        <el-form-item label="期望状态">
          <el-radio-group v-model="bindingDialog.desiredState">
            <el-radio value="enabled">启用</el-radio>
            <el-radio value="disabled">停用</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="bindingDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="bindingDialog.saving" @click="saveBinding">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="nativeDrawer.visible" :title="`LibreNMS 原生设备 · ${nativeDrawer.instanceName}`" size="58%">
      <div v-loading="nativeDrawer.loading">
        <el-table :data="nativeDrawer.items" size="small" empty-text="没有返回设备">
          <el-table-column prop="device_id" label="设备 ID" width="100" />
          <el-table-column prop="hostname" label="主机名" min-width="180" />
          <el-table-column prop="ip" label="IP" min-width="140" />
          <el-table-column prop="os" label="系统" width="120" />
          <el-table-column prop="status" label="状态" width="100" />
        </el-table>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Connection } from '@element-plus/icons-vue'
import {
  checkLibrenmsHealth,
  createLibrenmsInstance,
  disableLibrenmsBinding,
  listCredentials,
  listDevices,
  listLibrenmsBindings,
  listLibrenmsInstances,
  listLibrenmsNativeDevices,
  updateLibrenmsInstance,
  upsertLibrenmsBinding,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.platform.manage'))

const instances = reactive({ items: [], loading: false, checkingId: '' })
const bindings = reactive({ items: [], loading: false })
const credentials = reactive({ items: [] })
const devices = reactive({ items: [] })
const healthyCount = computed(() => instances.items.filter((item) => item.health_state === 'healthy').length)
const enabledCount = computed(() => instances.items.filter((item) => item.enabled).length)
const bindableInstances = computed(() => instances.items.filter((item) => item.enabled && item.health_state === 'healthy'))

const instanceDialog = reactive({
  visible: false,
  saving: false,
  id: '',
  displayName: '',
  baseUrl: '',
  tokenCredentialId: '',
  enabled: false,
  healthState: 'unknown',
})
const bindingDialog = reactive({
  visible: false,
  saving: false,
  deviceId: '',
  instanceId: '',
  nativeDeviceId: '',
  nativeHostname: '',
  collectorId: '',
  pollerGroup: '',
  desiredState: 'enabled',
})
const nativeDrawer = reactive({ visible: false, loading: false, instanceName: '', items: [] })

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function healthLabel(value) {
  return { healthy: '健康', unavailable: '不可达', error: '错误', unknown: '未检查' }[value] || value || '未检查'
}
function healthTagType(value) {
  if (value === 'healthy') return 'success'
  if (value === 'error' || value === 'unavailable') return 'danger'
  return 'info'
}
function syncLabel(value) {
  return { pending: '待同步', synced: '已同步', failed: '失败', disabled: '已停用' }[value] || value || '-'
}

async function loadInstances() {
  instances.loading = true
  try {
    const data = await listLibrenmsInstances()
    instances.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    instances.items = []
  } finally {
    instances.loading = false
  }
}

async function loadBindings() {
  bindings.loading = true
  try {
    const data = await listLibrenmsBindings()
    bindings.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    bindings.items = []
  } finally {
    bindings.loading = false
  }
}

async function loadOptions() {
  if (!canManage.value) return
  try {
    const [credentialData, deviceData] = await Promise.all([
      listCredentials({ credential_type: 'api_token', page_size: 100 }),
      listDevices({ page_size: 200 }),
    ])
    credentials.items = Array.isArray(credentialData?.items) ? credentialData.items : []
    devices.items = Array.isArray(deviceData?.items) ? deviceData.items : []
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function loadAll() {
  await Promise.all([loadInstances(), loadBindings()])
}

function openInstanceDialog(row = null) {
  Object.assign(instanceDialog, {
    visible: true,
    saving: false,
    id: row?.id || '',
    displayName: row?.display_name || '',
    baseUrl: row?.base_url || '',
    tokenCredentialId: row?.token_credential_id || '',
    enabled: Boolean(row?.enabled),
    healthState: row?.health_state || 'unknown',
  })
  loadOptions()
}

async function saveInstance() {
  if (!instanceDialog.displayName.trim() || !instanceDialog.baseUrl.trim() || !instanceDialog.tokenCredentialId) {
    ElMessage.warning('请填写名称、Base URL 与 API Token 凭据')
    return
  }
  instanceDialog.saving = true
  try {
    if (instanceDialog.id) {
      await updateLibrenmsInstance(instanceDialog.id, {
        display_name: instanceDialog.displayName.trim(),
        base_url: instanceDialog.baseUrl.trim(),
        token_credential_id: instanceDialog.tokenCredentialId,
        enabled: instanceDialog.enabled,
      })
    } else {
      await createLibrenmsInstance({
        display_name: instanceDialog.displayName.trim(),
        base_url: instanceDialog.baseUrl.trim(),
        token_credential_id: instanceDialog.tokenCredentialId,
      })
    }
    instanceDialog.visible = false
    ElMessage.success('LibreNMS 实例已保存')
    await loadInstances()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    instanceDialog.saving = false
  }
}

async function checkHealth(row) {
  instances.checkingId = row.id
  try {
    const result = await checkLibrenmsHealth(row.id)
    if (result?.ok) ElMessage.success('健康检查通过')
    else ElMessage.warning(result?.message || '实例不可用')
    await loadInstances()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    instances.checkingId = ''
  }
}

async function toggleInstance(row) {
  const enable = !row.enabled
  if (enable && row.health_state !== 'healthy') {
    ElMessage.warning('请先通过健康检查')
    return
  }
  try {
    await updateLibrenmsInstance(row.id, { enabled: enable })
    ElMessage.success(enable ? '实例已启用' : '实例已停用')
    await loadInstances()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function viewNativeDevices(row) {
  nativeDrawer.visible = true
  nativeDrawer.loading = true
  nativeDrawer.instanceName = row.display_name
  nativeDrawer.items = []
  try {
    const data = await listLibrenmsNativeDevices(row.id)
    nativeDrawer.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    nativeDrawer.loading = false
  }
}

function openBindingDialog() {
  Object.assign(bindingDialog, {
    visible: true,
    saving: false,
    deviceId: '',
    instanceId: '',
    nativeDeviceId: '',
    nativeHostname: '',
    collectorId: '',
    pollerGroup: '',
    desiredState: 'enabled',
  })
  loadOptions()
}

async function saveBinding() {
  if (!bindingDialog.deviceId || !bindingDialog.instanceId || !bindingDialog.nativeDeviceId.trim()) {
    ElMessage.warning('请选择设备、实例并填写原生设备 ID')
    return
  }
  bindingDialog.saving = true
  try {
    await upsertLibrenmsBinding({
      device_id: bindingDialog.deviceId,
      instance_id: bindingDialog.instanceId,
      native_device_id: bindingDialog.nativeDeviceId.trim(),
      native_hostname: bindingDialog.nativeHostname.trim(),
      collector_id: bindingDialog.collectorId.trim(),
      poller_group: bindingDialog.pollerGroup.trim(),
      desired_state: bindingDialog.desiredState,
    })
    bindingDialog.visible = false
    ElMessage.success('设备绑定已保存')
    await loadBindings()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    bindingDialog.saving = false
  }
}

async function disableBinding(row) {
  try {
    await ElMessageBox.confirm(`确定停用设备 ${row.hostname || row.device_id} 的 LibreNMS 绑定？`, '停用绑定', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await disableLibrenmsBinding({ device_id: row.device_id })
    ElMessage.success('绑定已停用')
    await loadBindings()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

onMounted(async () => {
  await loadAll()
  loadOptions()
})
</script>

<style scoped>
.workbench-card.release-content-card + .workbench-card.release-content-card {
  margin-top: 16px;
}
</style>