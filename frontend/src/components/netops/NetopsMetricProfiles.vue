<template>
  <div class="metric-profile">
    <div class="mp-toolbar">
      <el-input
        v-model="search"
        clearable
        size="small"
        placeholder="模板名称 / 厂商 / 型号 / 平台"
        style="width: 240px"
        @keyup.enter="reload"
        @clear="reload"
      />
      <el-button size="small" @click="reload">查询</el-button>
      <el-button size="small" :loading="loading" @click="load">刷新</el-button>
      <el-button size="small" @click="openPresets">官方预置</el-button>
      <el-button v-if="canManage" size="small" type="primary" @click="openEditor()">
        新建模板
      </el-button>
    </div>

    <el-alert
      v-if="errorMessage"
      type="info"
      :closable="false"
      show-icon
      :title="errorMessage"
      style="margin-bottom: 10px"
    />

    <div class="mp-summary">
      共 {{ total }} 个型号 · 已保存 {{ savedCount }} · 已绑定设备 {{ boundDeviceTotal }} 台
    </div>

    <el-table v-loading="loading" :data="items" stripe @row-click="openDetail">
      <el-table-column label="模板" min-width="230">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.template_name || `${row.vendor || ''} ${row.model || ''}` }}</span>
            <span class="netops-device-sub">{{ row.vendor || '-' }} · {{ row.model || '未登记型号' }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="来源" width="100">
        <template #default="{ row }">
          <el-tag size="small" :type="sourceTagType(row.source)">{{ sourceLabel(row.source) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="指标" min-width="160">
        <template #default="{ row }">
          <span v-if="row.metric_keys?.length">{{ row.metric_keys.join(', ') }}</span>
          <span v-else class="mp-muted">未配置</span>
        </template>
      </el-table-column>
      <el-table-column label="验证" width="110">
        <template #default="{ row }">
          <el-tag size="small" :type="verificationTagType(row.verification_status)">
            {{ verificationLabel(row.verification_status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="绑定设备" width="100">
        <template #default="{ row }">{{ row.bound_device_count || 0 }} / {{ row.inventory_device_count || 0 }}</template>
      </el-table-column>
      <el-table-column label="采集状态" width="120">
        <template #default="{ row }">
          <el-tag size="small" :type="collectorTagType(row.collector_status)">
            {{ collectorLabel(row.collector_status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="更新时间" width="170">
        <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="170" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click.stop="openDetail(row)">详情</el-button>
          <template v-if="canManage && row.profile_id">
            <el-button link type="primary" size="small" @click.stop="openEditor(row)">编辑</el-button>
            <el-button
              link
              type="danger"
              size="small"
              :disabled="row.source === 'official'"
              @click.stop="removeProfile(row)"
            >
              删除
            </el-button>
          </template>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="暂无型号指标模板，可新建或应用官方预置" :image-size="80" />
      </template>
    </el-table>

    <div class="mp-footer">
      <el-pagination
        :total="total"
        :current-page="page"
        :page-size="pageSize"
        layout="total, prev, pager, next"
        small
        @current-change="onPageChange"
      />
    </div>

    <el-drawer v-model="detailVisible" :title="detailTitle" size="64%" destroy-on-close>
      <div v-loading="detailLoading">
        <el-descriptions :column="2" size="small" border>
          <el-descriptions-item label="厂商">{{ detail.vendor || '-' }}</el-descriptions-item>
          <el-descriptions-item label="型号">{{ detail.model || '-' }}</el-descriptions-item>
          <el-descriptions-item label="来源">{{ sourceLabel(detail.source) }}</el-descriptions-item>
          <el-descriptions-item label="官方预置">{{ detail.official_preset_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="适用范围">{{ (detail.platforms || []).join(', ') || '通用' }}</el-descriptions-item>
          <el-descriptions-item label="型号匹配">{{ detail.model_pattern || '-' }}</el-descriptions-item>
          <el-descriptions-item label="硬件验证">
            <el-tag size="small" :type="verificationTagType(detail.verification_status)">
              {{ verificationLabel(detail.verification_status) }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="接口验证">
            <el-tag size="small" :type="verificationTagType(detail.interface_verification_status)">
              {{ verificationLabel(detail.interface_verification_status) }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="绑定设备">
            {{ detail.mapping?.bound_device_count ?? detail.bound_device_count ?? 0 }}
          </el-descriptions-item>
          <el-descriptions-item label="范围内设备">
            {{ detail.mapping?.inventory_device_count ?? detail.inventory_device_count ?? 0 }}
          </el-descriptions-item>
          <el-descriptions-item label="最近验证">{{ formatTime(detail.last_test_at) }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatTime(detail.updated_at) }}</el-descriptions-item>
        </el-descriptions>

        <el-alert
          v-if="detail.last_test_message"
          :type="detail.verification_status === 'failed' ? 'error' : 'info'"
          :closable="false"
          show-icon
          :title="detail.last_test_message"
          style="margin-top: 12px"
        />

        <div class="mp-section-title">指标定义</div>
        <pre class="mp-json">{{ metricDefinitionsText }}</pre>

        <div class="mp-section-title">接口定义</div>
        <pre class="mp-json">{{ interfaceConfigText }}</pre>

        <div class="mp-section-title">
          已绑定设备（{{ (detail.devices || []).length }}）
          <span v-if="detail.mapping?.truncated" class="mp-muted">· 仅展示前 100 台</span>
        </div>
        <el-table :data="detail.devices || []" size="small" stripe max-height="260">
          <el-table-column prop="hostname" label="设备" min-width="160" show-overflow-tooltip />
          <el-table-column prop="ip_address" label="管理地址" width="150" />
          <el-table-column prop="platform" label="平台" width="140" />
          <el-table-column prop="version" label="版本" width="140" />
          <el-table-column prop="status" label="状态" width="90" />
        </el-table>

        <div v-if="canManage && detail.profile_id" class="mp-drawer-actions">
          <el-button size="small" @click="openBindDialog(detail)">绑定设备</el-button>
          <el-button size="small" @click="openTestDialog(detail)">登记验证结果</el-button>
        </div>
      </div>
    </el-drawer>

    <el-dialog
      v-model="editorVisible"
      :title="editorEditing ? '编辑 SNMP 指标模板' : '新建 SNMP 指标模板'"
      width="820px"
      destroy-on-close
    >
      <el-form label-width="110px">
        <el-form-item label="模板名称">
          <el-input v-model="editorForm.template_name" maxlength="160" placeholder="留空时按厂商 / 型号生成" />
        </el-form-item>
        <el-form-item label="厂商" required>
          <el-input v-model="editorForm.vendor" maxlength="64" placeholder="例如 H3C、Huawei" />
        </el-form-item>
        <el-form-item label="型号" required>
          <el-input v-model="editorForm.model" maxlength="128" placeholder="例如 S5560" />
        </el-form-item>
        <el-form-item label="适用范围">
          <el-input v-model="editorForm.platforms" placeholder="平台键，逗号分隔，留空表示不限平台" />
        </el-form-item>
        <el-form-item label="型号匹配">
          <el-input v-model="editorForm.model_pattern" maxlength="256" placeholder="可选，支持通配符，留空时使用型号" />
        </el-form-item>
        <el-form-item label="优先级">
          <el-input-number v-model="editorForm.scope_priority" :min="0" :max="1000" controls-position="right" />
        </el-form-item>
        <el-form-item label="指标定义" required>
          <el-input
            v-model="editorForm.metric_definitions"
            type="textarea"
            :rows="10"
            placeholder='例如 {"cpu": {"mode": "direct_percent", "oid": "1.3.6.1..."}}'
          />
          <div class="netops-form-hint">
            指标键支持 cpu、memory、temperature、fan、power_supply、uptime 等；mode 与 OID 语义由引擎校验。
          </div>
        </el-form-item>
        <el-form-item label="接口定义">
          <el-input
            v-model="editorForm.interface_config"
            type="textarea"
            :rows="4"
            placeholder='可选，例如 {"counter_mode": "auto"}'
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editorVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveEditor">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="bindVisible" title="绑定设备到指标模板" width="720px" destroy-on-close>
      <div class="mp-bind-toolbar">
        <el-select
          v-model="bindForm.device_id"
          filterable
          remote
          reserve-keyword
          :remote-method="searchDevices"
          :loading="deviceLoading"
          placeholder="搜索并选择设备"
          style="width: 320px"
        >
          <el-option
            v-for="device in deviceOptions"
            :key="device.id"
            :label="`${device.hostname || device.id} · ${device.model || device.platform || ''}`"
            :value="device.id"
          />
        </el-select>
        <el-button size="small" :disabled="!bindForm.device_id" @click="addBindDevice">加入</el-button>
      </div>
      <div class="mp-bind-list">
        <el-tag
          v-for="deviceId in bindForm.device_ids"
          :key="deviceId"
          closable
          size="small"
          @close="removeBindDevice(deviceId)"
        >
          {{ deviceId }}
        </el-tag>
        <span v-if="!bindForm.device_ids.length" class="mp-muted">尚未选择设备</span>
      </div>
      <div class="netops-form-hint">
        绑定会替换设备原有模板选择；设备型号或平台与模板适用范围不匹配时引擎会拒绝。
      </div>
      <template #footer>
        <el-button @click="bindVisible = false">取消</el-button>
        <el-button type="primary" :loading="binding" :disabled="!bindForm.device_ids.length" @click="submitBind">
          绑定
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="testVisible" title="登记验证结果" width="520px" destroy-on-close>
      <el-form label-width="90px">
        <el-form-item label="验证设备">
          <el-input v-model="testForm.device_id" placeholder="设备 ID，可留空" />
        </el-form-item>
        <el-form-item label="硬件指标">
          <el-radio-group v-model="testForm.hardware_passed">
            <el-radio-button value="passed">通过</el-radio-button>
            <el-radio-button value="failed">失败</el-radio-button>
            <el-radio-button value="skip">不登记</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="接口定义">
          <el-radio-group v-model="testForm.interface_passed">
            <el-radio-button value="passed">通过</el-radio-button>
            <el-radio-button value="failed">失败</el-radio-button>
            <el-radio-button value="skip">不登记</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="testForm.message" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="testVisible = false">取消</el-button>
        <el-button type="primary" :loading="testing" @click="submitTest">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="presetVisible" title="官方型号指标预置" width="860px" destroy-on-close>
      <el-table v-loading="presetLoading" :data="presets" size="small" stripe max-height="440">
        <el-table-column label="预置" min-width="220">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.vendor }} {{ row.model }}</span>
              <span class="netops-device-sub">{{ row.category || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="指标" min-width="160">
          <template #default="{ row }">{{ (row.metric_keys || []).join(', ') || '无' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="row.testable ? 'success' : 'info'">
              {{ row.testable ? '可应用' : '待验证' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="110">
          <template #default="{ row }">
            <el-button
              v-if="canManage"
              link
              type="primary"
              size="small"
              :disabled="!row.testable"
              @click="applyPreset(row)"
            >
              应用
            </el-button>
            <span v-else class="mp-muted">只读</span>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无官方预置" :image-size="70" />
        </template>
      </el-table>
      <template #footer>
        <el-button @click="presetVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  applySnmpOfficialPreset,
  bindSnmpMetricProfileDevices,
  createSnmpMetricProfile,
  deleteSnmpMetricProfile,
  getSnmpMetricProfile,
  listDevices,
  listSnmpMetricProfiles,
  listSnmpOfficialPresets,
  markSnmpMetricProfileTest,
  updateSnmpMetricProfile,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.monitoring.manage'))

const search = ref('')
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const errorMessage = ref('')
const items = ref([])
const total = ref(0)

const savedCount = computed(() => items.value.filter((item) => item.profile_id).length)
const boundDeviceTotal = computed(
  () => items.value.reduce((sum, item) => sum + Number(item.bound_device_count || 0), 0),
)

const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref({})
const detailTitle = ref('指标模板详情')

const editorVisible = ref(false)
const saving = ref(false)
const editorEditing = ref(null)
const editorForm = reactive({
  template_name: '',
  vendor: '',
  model: '',
  platforms: '',
  model_pattern: '',
  scope_priority: 0,
  metric_definitions: '',
  interface_config: '',
})

const bindVisible = ref(false)
const binding = ref(false)
const bindProfileId = ref('')
const bindForm = reactive({ device_id: '', device_ids: [] })
const deviceOptions = ref([])
const deviceLoading = ref(false)

const testVisible = ref(false)
const testing = ref(false)
const testProfileId = ref('')
const testForm = reactive({
  device_id: '',
  hardware_passed: 'passed',
  interface_passed: 'skip',
  message: '',
})

const presetVisible = ref(false)
const presetLoading = ref(false)
const presets = ref([])

const metricDefinitionsText = computed(
  () => JSON.stringify(detail.value.metric_definitions || {}, null, 2),
)
const interfaceConfigText = computed(
  () => JSON.stringify(detail.value.interface_config || {}, null, 2),
)

function errorText(error, fallback) {
  const data = error?.response?.data
  if (typeof data === 'string' && data) return data
  if (Array.isArray(data) && data.length) return String(data[0])
  if (data?.detail) return data.detail
  return fallback
}

function sourceLabel(value) {
  return {
    official: '官方',
    custom: '自定义',
    legacy: '历史',
    inventory: '未保存',
  }[value] || value || '-'
}

function sourceTagType(value) {
  return {
    official: 'warning',
    custom: 'success',
    legacy: 'info',
    inventory: 'info',
  }[value] || 'info'
}

function verificationLabel(value) {
  return {
    verified: '已验证',
    failed: '验证失败',
    unverified: '未验证',
  }[value] || value || '未验证'
}

function verificationTagType(value) {
  return {
    verified: 'success',
    failed: 'danger',
    unverified: 'info',
  }[value] || 'info'
}

function collectorLabel(value) {
  return {
    active: '采集中',
    blocked_unverified: '待验证',
    blocked_failed: '验证失败',
    template_required: '待配置',
  }[value] || value || '-'
}

function collectorTagType(value) {
  return {
    active: 'success',
    blocked_unverified: 'warning',
    blocked_failed: 'danger',
    template_required: 'info',
  }[value] || 'info'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const params = { page: page.value, page_size: pageSize.value }
    const keyword = search.value.trim()
    if (keyword) params.search = keyword
    const result = await listSnmpMetricProfiles(params)
    items.value = Array.isArray(result?.items) ? result.items : []
    total.value = Number(result?.total || 0)
  } catch (error) {
    errorMessage.value = errorText(error, '指标模板加载失败')
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function onPageChange(value) {
  page.value = value
  load()
}

async function openDetail(row) {
  if (!row?.profile_id) {
    ElMessage.info('该型号还没有保存模板，可新建模板后绑定设备')
    return
  }
  detailTitle.value = row.template_name || row.profile_id
  detail.value = { ...row, devices: [] }
  detailVisible.value = true
  detailLoading.value = true
  try {
    detail.value = await getSnmpMetricProfile(row.profile_id)
  } catch (error) {
    ElMessage.error(errorText(error, '指标模板详情加载失败'))
  } finally {
    detailLoading.value = false
  }
}

async function openEditor(row = null) {
  let source = row
  if (row?.profile_id && !row.metric_definitions) {
    try {
      source = await getSnmpMetricProfile(row.profile_id)
    } catch (error) {
      ElMessage.error(errorText(error, '指标模板详情加载失败'))
      return
    }
  }
  editorEditing.value = source?.profile_id ? source : null
  editorForm.template_name = source?.template_name || ''
  editorForm.vendor = source?.vendor || ''
  editorForm.model = source?.model || ''
  editorForm.platforms = (source?.platforms || []).join(', ')
  editorForm.model_pattern = source?.model_pattern || ''
  editorForm.scope_priority = Number(source?.scope_priority || 0)
  editorForm.metric_definitions = source?.profile_id
    ? JSON.stringify(source.metric_definitions || {}, null, 2)
    : ''
  editorForm.interface_config = source?.profile_id
    ? JSON.stringify(source.interface_config || {}, null, 2)
    : ''
  editorVisible.value = true
}

function parseJsonField(text, label) {
  const value = String(text || '').trim()
  if (!value) return {}
  try {
    const parsed = JSON.parse(value)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      throw new Error('not object')
    }
    return parsed
  } catch (error) {
    throw new Error(`${label}必须是合法的 JSON 对象`)
  }
}

async function saveEditor() {
  if (!editorForm.vendor.trim() || !editorForm.model.trim()) {
    ElMessage.warning('请填写厂商与型号')
    return
  }
  let metricDefinitions
  let interfaceConfig
  try {
    metricDefinitions = parseJsonField(editorForm.metric_definitions, '指标定义')
    interfaceConfig = parseJsonField(editorForm.interface_config, '接口定义')
  } catch (error) {
    ElMessage.warning(error.message)
    return
  }
  const payload = {
    template_name: editorForm.template_name.trim(),
    vendor: editorForm.vendor.trim(),
    model: editorForm.model.trim(),
    platforms: editorForm.platforms.split(',').map((item) => item.trim()).filter(Boolean),
    model_pattern: editorForm.model_pattern.trim(),
    scope_priority: editorForm.scope_priority,
    metric_definitions: metricDefinitions,
    interface_config: interfaceConfig,
  }
  saving.value = true
  try {
    if (editorEditing.value) {
      await updateSnmpMetricProfile(editorEditing.value.profile_id, payload)
      ElMessage.success('模板已更新，需重新验证后才会采集')
    } else {
      await createSnmpMetricProfile(payload)
      ElMessage.success('模板已创建')
    }
    editorVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '保存指标模板失败'))
  } finally {
    saving.value = false
  }
}

async function removeProfile(row) {
  try {
    await ElMessageBox.confirm(
      `删除模板「${row.template_name || row.profile_id}」？仍绑定设备时需先解绑。`,
      '删除指标模板',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch (error) {
    return
  }
  try {
    await deleteSnmpMetricProfile(row.profile_id)
    ElMessage.success('模板已删除')
    detailVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '删除指标模板失败'))
  }
}

async function searchDevices(keyword = '') {
  deviceLoading.value = true
  try {
    const result = await listDevices({ search: keyword, page_size: 50 })
    deviceOptions.value = result?.items || []
  } catch (error) {
    ElMessage.error(errorText(error, '加载设备列表失败'))
  } finally {
    deviceLoading.value = false
  }
}

function openBindDialog(profile) {
  bindProfileId.value = profile.profile_id
  bindForm.device_id = ''
  bindForm.device_ids = []
  bindVisible.value = true
  if (!deviceOptions.value.length) searchDevices('')
}

function addBindDevice() {
  const deviceId = bindForm.device_id
  if (!deviceId || bindForm.device_ids.includes(deviceId)) return
  bindForm.device_ids.push(deviceId)
  bindForm.device_id = ''
}

function removeBindDevice(deviceId) {
  bindForm.device_ids = bindForm.device_ids.filter((item) => item !== deviceId)
}

async function submitBind() {
  binding.value = true
  try {
    const result = await bindSnmpMetricProfileDevices(bindProfileId.value, {
      device_ids: bindForm.device_ids,
    })
    ElMessage.success(`已绑定，当前共 ${result?.bound_device_count ?? 0} 台设备`)
    bindVisible.value = false
    await load()
    if (detailVisible.value) await openDetail({ profile_id: bindProfileId.value })
  } catch (error) {
    ElMessage.error(errorText(error, '绑定设备失败'))
  } finally {
    binding.value = false
  }
}

function openTestDialog(profile) {
  testProfileId.value = profile.profile_id
  testForm.device_id = ''
  testForm.hardware_passed = 'passed'
  testForm.interface_passed = 'skip'
  testForm.message = ''
  testVisible.value = true
}

function verdictValue(value) {
  if (value === 'passed') return true
  if (value === 'failed') return false
  return null
}

async function submitTest() {
  const payload = {
    device_id: testForm.device_id.trim(),
    message: testForm.message.trim(),
  }
  const hardware = verdictValue(testForm.hardware_passed)
  const interfaceVerdict = verdictValue(testForm.interface_passed)
  if (hardware === null && interfaceVerdict === null) {
    ElMessage.warning('请至少登记一项验证结果')
    return
  }
  if (hardware !== null) payload.hardware_passed = hardware
  if (interfaceVerdict !== null) payload.interface_passed = interfaceVerdict
  testing.value = true
  try {
    await markSnmpMetricProfileTest(testProfileId.value, payload)
    ElMessage.success('验证结果已登记')
    testVisible.value = false
    await load()
    if (detailVisible.value) await openDetail({ profile_id: testProfileId.value })
  } catch (error) {
    ElMessage.error(errorText(error, '登记验证结果失败'))
  } finally {
    testing.value = false
  }
}

async function openPresets() {
  presetVisible.value = true
  presetLoading.value = true
  try {
    const result = await listSnmpOfficialPresets()
    presets.value = Array.isArray(result?.items) ? result.items : []
  } catch (error) {
    ElMessage.error(errorText(error, '官方预置加载失败'))
  } finally {
    presetLoading.value = false
  }
}

async function applyPreset(row) {
  try {
    await ElMessageBox.confirm(
      `应用「${row.vendor} ${row.model}」官方预置？将创建或更新对应型号模板。`,
      '应用官方预置',
      { type: 'warning', confirmButtonText: '应用', cancelButtonText: '取消' },
    )
  } catch (error) {
    return
  }
  try {
    const result = await applySnmpOfficialPreset(row.id)
    ElMessage.success(
      `${result?.template_name || row.id} 已${result?.applied_mode === 'updated' ? '更新' : '创建'}`,
    )
    presetVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '应用官方预置失败'))
  }
}

onMounted(load)
</script>

<style scoped>
.mp-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 10px;
}

.mp-summary {
  margin-bottom: 10px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.mp-footer {
  display: flex;
  justify-content: flex-end;
  margin-top: 10px;
}

.mp-muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.mp-section-title {
  margin: 16px 0 8px;
  font-size: 13px;
  font-weight: 600;
}

.mp-json {
  margin: 0;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  font-size: 12px;
  line-height: 1.6;
  max-height: 220px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
}

.mp-drawer-actions {
  display: flex;
  gap: 8px;
  margin-top: 14px;
}

.mp-bind-toolbar {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 10px;
}

.mp-bind-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  min-height: 30px;
  margin-bottom: 8px;
}
</style>
