<template>
  <el-dialog
    :model-value="modelValue"
    :title="execution ? 'Playbook 实时执行' : '执行 Playbook'"
    width="920px"
    top="5vh"
    destroy-on-close
    class="playbook-run-dialog"
    @update:model-value="emit('update:modelValue', $event)"
    @closed="teardown"
  >
    <div v-if="!execution" v-loading="loading">
      <el-form label-width="92px" size="small">
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="执行来源">
              <el-radio-group v-model="form.source" :disabled="Boolean(scenarioId)">
                <el-radio-button label="version">已发布版本</el-radio-button>
                <el-radio-button label="scenario">场景模板</el-radio-button>
              </el-radio-group>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item v-if="form.source === 'version'" label="版本">
              <el-select v-model="form.playbook_version_id" placeholder="选择已发布版本" style="width: 100%">
                <el-option
                  v-for="item in versions"
                  :key="item.id"
                  :label="`${item.playbook_id} · v${item.version_number} ${item.name || ''}`"
                  :value="item.id"
                />
              </el-select>
            </el-form-item>
            <el-form-item v-else label="场景">
              <el-select v-model="form.scenario_id" placeholder="选择场景模板" filterable style="width: 100%" :disabled="Boolean(scenarioId)">
                <el-option
                  v-for="item in scenarios"
                  :key="item.id"
                  :label="item.name_zh || item.name || item.id"
                  :value="item.id"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="24">
            <el-form-item label="目标设备">
              <el-select
                v-model="form.device_ids"
                multiple
                filterable
                remote
                reserve-keyword
                :disabled="Boolean(scenarioId)"
                :remote-method="searchDevices"
                :loading="deviceLoading"
                placeholder="搜索主机名或管理 IP"
                style="width: 100%"
              >
                <el-option
                  v-for="item in deviceOptions"
                  :key="item.id"
                  :label="`${item.hostname} · ${item.ip_address || '-'}`"
                  :value="item.id"
                >
                  <span>{{ item.hostname }}</span>
                  <span class="playbook-device-option-sub">{{ item.ip_address || '-' }} · {{ item.platform || '未识别' }}</span>
                </el-option>
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="变更工单">
              <el-select
                v-model="form.change_order_id"
                clearable
                filterable
                placeholder="可选：关联实施中的配置变更单"
                style="width: 100%"
                @change="onChangeOrderSelected"
              >
                <el-option
                  v-for="item in changeOrders"
                  :key="item.id"
                  :label="`${item.order_number} · ${item.title}`"
                  :value="item.id"
                />
              </el-select>
              <div v-if="selectedChangeOrderTargets.length" class="playbook-form-hint">
                工单目标设备 {{ selectedChangeOrderTargets.length }} 台，执行设备必须与之一致。
              </div>
            </el-form-item>
          </el-col>
          <el-col v-if="form.change_order_id && !form.dry_run" :span="12">
            <el-form-item label="MFA 动态码">
              <el-input
                v-model="form.mfa_code"
                maxlength="6"
                placeholder="6 位动态码"
                autocomplete="one-time-code"
              />
              <div class="playbook-form-hint">关联变更工单的实际执行需服务端校验；10 分钟内验证过可留空。</div>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="并发数">
              <el-input-number v-model="form.concurrency" :min="1" :max="20" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="预演">
              <el-switch v-model="form.dry_run" />
              <span class="playbook-form-hint">开启后只生成命令，不连接设备。</span>
            </el-form-item>
          </el-col>
          <el-col v-if="requireApproval" :span="24">
            <el-form-item label="执行说明">
              <el-input
                v-model="form.reason"
                maxlength="200"
                placeholder="说明本次联动执行的原因与影响范围"
              />
            </el-form-item>
          </el-col>
          <el-col v-if="requireApproval" :span="24">
            <el-form-item label="二次确认">
              <el-checkbox v-model="form.confirmed">
                我已确认执行设备与变更工单，并知悉执行结果会写入审计
              </el-checkbox>
            </el-form-item>
          </el-col>
          <el-col :span="24">
            <el-form-item label="变量 JSON">
              <el-input
                v-model="form.variables"
                type="textarea"
                :rows="5"
                class="playbook-variable-editor"
                placeholder='例如 {"vlan_id": 100, "description": "demo"}'
              />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <el-alert v-if="error" :closable="false" type="error" :title="error" />
    </div>

    <div v-else class="playbook-run-live">
      <div class="playbook-run-summary">
        <el-tag :type="statusTagType(execution.status)" effect="dark">
          {{ execution.status_label || execution.status }}
        </el-tag>
        <span class="playbook-run-name">{{ execution.scenario_name }}</span>
        <span class="playbook-run-meta">
          设备 {{ doneCount }}/{{ execution.total_devices }}
          · 成功 {{ execution.success_count }}
          · 失败 {{ execution.failed_count }}
          <template v-if="execution.partial_count"> · 检查失败 {{ execution.partial_count }}</template>
          <template v-if="execution.dry_run"> · 预演</template>
          <template v-if="execution.change_order_number"> · 变更单 {{ execution.change_order_number }}</template>
        </span>
        <span class="playbook-live-dot" :class="{ active: isRunning }"></span>
        <span class="playbook-run-meta">{{ liveHint }}</span>
      </div>
      <div v-if="approvals.length" class="playbook-approval-panel">
        <div class="playbook-approval-head">
          <span class="playbook-approval-title">执行审批</span>
          <span class="playbook-run-meta">
            已批 {{ approvedCount }}/{{ approvals.length }}
            <template v-if="pendingCount"> · 待批 {{ pendingCount }}</template>
            <template v-if="rejectedCount"> · 已驳回 {{ rejectedCount }}</template>
          </span>
        </div>
        <div v-for="item in approvals" :key="item.id" class="playbook-approval-item">
          <div class="playbook-approval-item-main">
            <el-tag size="small" :type="approvalTagType(item.status)">{{ approvalStatusLabel(item.status) }}</el-tag>
            <span class="playbook-approval-item-title">{{ item.title || item.step_path }}</span>
            <span class="playbook-run-meta">{{ item.step_path }} · 申请人 {{ item.requested_by_username || '-' }}</span>
          </div>
          <div v-if="item.message" class="playbook-approval-item-message">{{ item.message }}</div>
          <div v-if="item.status !== 'PENDING' && item.decided_by_username" class="playbook-run-meta">
            审批人 {{ item.decided_by_username }}
            <template v-if="item.decision_reason"> · 说明：{{ item.decision_reason }}</template>
          </div>
          <div class="playbook-approval-item-actions">
            <template v-if="item.status === 'PENDING' && execution.status === 'awaiting_approval'">
              <el-button
                v-if="wasRequestedByMe(item)"
                size="small"
                disabled
              >
                执行人不能自批
              </el-button>
              <template v-else-if="canApprove">
                <el-button size="small" type="success" :loading="decidingId === item.id" @click="decideApproval(item, 'approve')">
                  批准
                </el-button>
                <el-button size="small" type="danger" plain :loading="decidingId === item.id" @click="decideApproval(item, 'reject')">
                  驳回
                </el-button>
              </template>
              <span v-else class="playbook-run-meta">等待具备审批权限的账号处理</span>
            </template>
          </div>
        </div>
      </div>
      <div ref="logRef" class="playbook-run-log">
        <pre v-for="(item, index) in events" :key="index" class="playbook-run-line" :class="`tone-${item.tone}`">{{ item.text }}</pre>
        <div v-if="!events.length" class="playbook-run-empty">等待执行事件...</div>
      </div>
    </div>

    <template #footer>
      <template v-if="!execution">
        <el-button @click="close">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">开始执行</el-button>
      </template>
      <template v-else>
        <el-button v-if="canCancel" type="warning" plain :loading="cancelling" @click="cancelRun">取消执行</el-button>
        <el-button type="primary" @click="close">关闭</el-button>
      </template>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  approvePlaybookExecutionApproval,
  cancelPlaybookExecution,
  createPlaybookExecution,
  executeIncidentPlaybook,
  getChangeOrder,
  listChangeOrders,
  listDevices,
  listPlaybookExecutionApprovals,
  listPlaybookScenarios,
  listPlaybookVersions,
  rejectPlaybookExecutionApproval,
} from '@/api/modules/netops'
import { fetchWebSocketTicket } from '@/api/modules/rbac'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  playbookId: { type: String, default: '' },
  scenarioId: { type: String, default: '' },
  deviceIds: { type: Array, default: () => [] },
  incidentId: { type: String, default: '' },
  requireApproval: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'started'])

const loading = ref(false)
const submitting = ref(false)
const cancelling = ref(false)
const error = ref('')
const deviceLoading = ref(false)
const versions = ref([])
const scenarios = ref([])
const deviceOptions = ref([])
const deviceCache = new Map()
const changeOrders = ref([])
const selectedChangeOrderTargets = ref([])

const form = reactive({
  source: 'scenario',
  playbook_version_id: '',
  scenario_id: '',
  device_ids: [],
  change_order_id: '',
  mfa_code: '',
  concurrency: 1,
  dry_run: false,
  variables: '{}',
  reason: '',
  confirmed: false,
})

const execution = ref(null)
const events = ref([])
const deviceStatuses = ref({})
const decidingId = ref('')
const logRef = ref(null)
let ws = null

const isRunning = computed(() => ['pending', 'running'].includes(execution.value?.status))
const canCancel = computed(() =>
  ['pending', 'running', 'awaiting_approval'].includes(execution.value?.status),
)
const canApprove = computed(() => authStore.hasPermission('netops.playbook.approve'))
const currentUsername = computed(() => authStore.currentUser?.username || '')
const doneCount = computed(() => Object.keys(deviceStatuses.value).length)
const approvals = computed(() => execution.value?.approvals || [])
const pendingCount = computed(() => approvals.value.filter((item) => item.status === 'PENDING').length)
const approvedCount = computed(() => approvals.value.filter((item) => item.status === 'APPROVED').length)
const rejectedCount = computed(() => approvals.value.filter((item) => item.status === 'REJECTED').length)
const liveHint = computed(() => {
  if (isRunning.value) return '实时接收中'
  if (execution.value?.status === 'awaiting_approval') return '等待审批，通过后自动开始'
  return '执行已结束'
})

function statusTagType(status) {
  if (status === 'success') return 'success'
  if (status === 'partial_failure') return 'warning'
  if (status === 'dry_run_complete') return 'info'
  if (status === 'failed' || status === 'approval_rejected') return 'danger'
  if (status === 'cancelled') return 'info'
  return 'warning'
}

function approvalStatusLabel(status) {
  return { PENDING: '待审批', APPROVED: '已批准', REJECTED: '已驳回' }[status] || status
}

function approvalTagType(status) {
  if (status === 'APPROVED') return 'success'
  if (status === 'REJECTED') return 'danger'
  return 'warning'
}

function wasRequestedByMe(item) {
  return Boolean(currentUsername.value) && item.requested_by_username === currentUsername.value
}

function close() {
  emit('update:modelValue', false)
}

function teardown() {
  if (ws) {
    try {
      ws.close()
    } catch {
      /* ignore */
    }
    ws = null
  }
}

function pushEvent(text, tone = 'info') {
  events.value.push({ text, tone })
  if (events.value.length > 1200) events.value.splice(0, events.value.length - 1200)
  nextTick(() => {
    if (logRef.value) logRef.value.scrollTop = logRef.value.scrollHeight
  })
}

async function searchDevices(keyword = '') {
  deviceLoading.value = true
  try {
    const params = { page_size: 50 }
    if (keyword) params.search = keyword
    const data = await listDevices(params)
    const items = data?.items || []
    for (const item of items) deviceCache.set(String(item.id), item)
    const selected = form.device_ids
      .map((id) => deviceCache.get(String(id)))
      .filter(Boolean)
    deviceOptions.value = Array.from(
      new Map([...selected, ...items].map((item) => [String(item.id), item])).values(),
    )
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '加载设备列表失败')
  } finally {
    deviceLoading.value = false
  }
}

async function loadChangeOrders() {
  try {
    const data = await listChangeOrders({
      status: 'implementing',
      order_type: 'config_change',
      page_size: 50,
    })
    changeOrders.value = data?.items || []
  } catch {
    /* 没有变更工单查看权限时保持空列表，绑定为可选能力 */
    changeOrders.value = []
  }
}

function normalizeTargetIds(value) {
  if (!Array.isArray(value)) return []
  return value
    .map((item) => {
      if (item && typeof item === 'object') return item.id || item.device_id || ''
      return String(item || '')
    })
    .filter(Boolean)
}

async function onChangeOrderSelected(id) {
  selectedChangeOrderTargets.value = []
  if (!id) return
  try {
    const order = await getChangeOrder(id)
    selectedChangeOrderTargets.value = normalizeTargetIds(order?.target_devices)
  } catch (err) {
    ElMessage.warning(err?.response?.data?.detail || '加载变更工单失败')
  }
}

async function prepare() {
  loading.value = true
  error.value = ''
  execution.value = null
  events.value = []
  deviceStatuses.value = {}
  form.device_ids = []
  form.concurrency = 1
  form.dry_run = false
  form.variables = '{}'
  form.reason = ''
  form.confirmed = false
  form.playbook_version_id = ''
  form.scenario_id = ''
  form.change_order_id = ''
  form.mfa_code = ''
  versions.value = []
  scenarios.value = []
  changeOrders.value = []
  selectedChangeOrderTargets.value = []
  try {
    const [scenarioData] = await Promise.all([
      listPlaybookScenarios(),
      searchDevices(''),
      loadChangeOrders(),
    ])
    scenarios.value = scenarioData?.items || []
    if (props.playbookId) {
      const data = await listPlaybookVersions(props.playbookId, { include_snapshots: false })
      versions.value = (data?.items || []).filter((item) => item.status === 'PUBLISHED')
      if (versions.value.length) {
        form.source = 'version'
        form.playbook_version_id = versions.value[0].id
      }
    }
    if (props.scenarioId) {
      form.source = 'scenario'
      form.scenario_id = props.scenarioId
    } else if (form.source !== 'version' && scenarios.value.length) {
      form.scenario_id = scenarios.value[0].id
    }
    if (Array.isArray(props.deviceIds) && props.deviceIds.length) {
      form.device_ids = props.deviceIds.map((item) => String(item))
    }
  } catch (err) {
    error.value = err?.response?.data?.detail || '加载执行选项失败'
  } finally {
    loading.value = false
  }
}

function parseVariables() {
  const text = String(form.variables || '').trim()
  if (!text) return {}
  let value
  try {
    value = JSON.parse(text)
  } catch (err) {
    throw new Error(`变量不是合法 JSON：${err.message}`)
  }
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error('变量必须是 JSON 对象')
  }
  return value
}

async function submit() {
  error.value = ''
  if (!form.device_ids.length) {
    ElMessage.warning('请选择至少一台目标设备')
    return
  }
  if (form.source === 'version' && !form.playbook_version_id) {
    ElMessage.warning('请选择已发布的 Playbook 版本')
    return
  }
  if (form.source === 'scenario' && !form.scenario_id) {
    ElMessage.warning('请选择场景模板')
    return
  }
  if (props.incidentId && !form.change_order_id) {
    ElMessage.warning('请选择实施中的配置变更工单')
    return
  }
  if (props.requireApproval && !String(form.reason || '').trim()) {
    ElMessage.warning('请填写执行说明')
    return
  }
  if (props.requireApproval && !form.confirmed) {
    ElMessage.warning('请确认执行影响')
    return
  }
  let variables
  try {
    variables = parseVariables()
  } catch (err) {
    error.value = err.message
    return
  }
  submitting.value = true
  try {
    const payload = {
      device_ids: form.device_ids,
      variables,
      concurrency: form.concurrency,
      dry_run: form.dry_run,
    }
    if (form.source === 'version') payload.playbook_version_id = form.playbook_version_id
    else payload.scenario_id = form.scenario_id
    if (form.change_order_id) payload.change_order_id = form.change_order_id
    if (form.change_order_id && !form.dry_run && String(form.mfa_code || '').trim()) {
      payload.mfa_code = String(form.mfa_code).trim()
    }
    if (props.incidentId) {
      payload.reason = String(form.reason || '').trim()
      payload.confirmed = Boolean(form.confirmed)
    }
    const result = props.incidentId
      ? await executeIncidentPlaybook(props.incidentId, form.scenario_id, payload)
      : await createPlaybookExecution(payload)
    execution.value = result
    events.value = []
    deviceStatuses.value = {}
    emit('started', result)
    await connect(result.id)
  } catch (err) {
    error.value = err?.response?.data?.detail || '启动 Playbook 执行失败'
    ElMessage.error(error.value)
  } finally {
    submitting.value = false
  }
}

async function connect(executionId) {
  teardown()
  pushEvent(`执行已创建：${executionId}`, 'info')
  try {
    const ticket = await fetchWebSocketTicket()
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const url = `${protocol}//${window.location.host}/ws/netops/playbook-executions/${executionId}/?ticket=${encodeURIComponent(ticket.ticket)}`
    ws = new WebSocket(url)
    ws.onmessage = (message) => {
      try {
        handleEvent(JSON.parse(message.data))
      } catch {
        /* ignore malformed frames */
      }
    }
    ws.onerror = () => pushEvent('实时通道连接失败，可关闭后重新打开执行记录。', 'warning')
    ws.onclose = () => pushEvent('实时通道已关闭。', 'info')
  } catch (err) {
    pushEvent(`实时通道票据获取失败：${err?.response?.data?.detail || err.message}`, 'warning')
  }
}

function handleEvent(event) {
  if (!event || typeof event !== 'object') return
  const type = event.type
  const host = event.hostname || event.device_id || ''
  if (type === 'snapshot') {
    execution.value = {
      ...(execution.value || {}),
      ...event,
      status_label: event.status_label || execution.value?.status_label,
    }
    pushEvent(`当前状态：${event.status_label || event.status}`, 'info')
    return
  }
  if (type === 'start') {
    if (execution.value) {
      execution.value = {
        ...execution.value,
        status: 'running',
        status_label: statusLabel('running'),
      }
    }
    pushEvent(`开始执行：${event.total_devices} 台设备，并发 ${event.concurrency || 1}${event.dry_run ? '（预演）' : ''}。`, 'info')
    return
  }
  if (type === 'approval_required') {
    if (execution.value) {
      execution.value = {
        ...execution.value,
        status: event.status || 'awaiting_approval',
        status_label: event.status_label || statusLabel('awaiting_approval'),
        approvals: event.approvals || execution.value.approvals,
      }
    }
    pushEvent(`已提交审批：${(event.approvals || []).length} 项门禁待批准，通过后自动开始执行。`, 'warning')
    return
  }
  if (type === 'approval_decided') {
    if (execution.value) {
      execution.value = {
        ...execution.value,
        status: event.execution_status || execution.value.status,
        status_label: event.status_label || execution.value.status_label,
      }
    }
    const verb = event.decision === 'APPROVED' ? '批准' : '驳回'
    const suffix = event.execution_started ? '，执行已启动' : ''
    const tone = event.decision === 'APPROVED' ? 'success' : 'warning'
    pushEvent(`审批${verb}：${event.approval_id}${suffix}`, event.execution_start_error ? 'error' : tone)
    refreshApprovals()
    return
  }
  if (type === 'device_start') {
    deviceStatuses.value = { ...deviceStatuses.value, [event.device_id]: { status: 'running', hostname: host } }
    pushEvent(`▶ ${host} 开始执行`, 'info')
    return
  }
  if (type === 'phase_start') {
    const bits = []
    if ((event.commands || []).length) bits.push(`${event.commands.length} 条命令`)
    if ((event.actions || []).length) bits.push(`动作 ${event.actions.join(', ')}`)
    if ((event.notifications || []).length) bits.push(`${event.notifications.length} 条通知`)
    pushEvent(`  · ${host} [${event.phase}] ${bits.join('；') || '开始'}`, 'info')
    return
  }
  if (type === 'command_output') {
    const header = event.dry_run ? `$ ${event.command}（预演，未下发）` : `$ ${event.command}`
    pushEvent(`${host} ${header}\n${event.output || ''}`, event.success ? 'success' : 'error')
    return
  }
  if (type === 'action_output') {
    pushEvent(`${host} [动作] ${event.action_code} ${event.success ? '成功' : `失败：${event.error || ''}`}`, event.success ? 'success' : 'error')
    return
  }
  if (type === 'notification') {
    pushEvent(`${host} [通知/${event.severity}] ${event.title} ${event.message || ''}`.trim(), 'info')
    return
  }
  if (type === 'phase_done') {
    const ok = event.output?.success !== false
    pushEvent(`  · ${host} [${event.phase}] ${ok ? '完成' : '失败'}`, ok ? 'success' : 'error')
    return
  }
  if (type === 'snapshot') {
    pushEvent(`${host} 变更前快照：${event.status === 'saved' ? '已保存' : '保存失败'}`, event.status === 'saved' ? 'info' : 'warning')
    return
  }
  if (type === 'device_error') {
    pushEvent(`${host} 错误：${event.error || '未知错误'}`, 'error')
    return
  }
  if (type === 'rollback_start') {
    pushEvent(`${host} 开始回滚`, 'warning')
    return
  }
  if (type === 'rollback') {
    pushEvent(`${host} 回滚：${event.status}`, event.success ? 'warning' : 'error')
    return
  }
  if (type === 'device_done') {
    const statusLabel = event.status === 'success' ? '成功' : event.status
    deviceStatuses.value = { ...deviceStatuses.value, [event.device_id]: { status: event.status, hostname: host } }
    pushEvent(`✔ ${host} 完成：${statusLabel}`, event.status === 'success' ? 'success' : 'error')
    return
  }
  if (type === 'notice') {
    pushEvent(event.message || '提示', event.level === 'warning' ? 'warning' : 'info')
    return
  }
  if (type === 'complete') {
    if (execution.value) {
      execution.value = {
        ...execution.value,
        status: event.status,
        status_label: statusLabel(event.status),
        success_count: event.summary?.success ?? execution.value.success_count,
        failed_count: event.summary?.failed ?? execution.value.failed_count,
        partial_count: event.summary?.partial ?? execution.value.partial_count,
      }
    }
    pushEvent(`执行结束：${statusLabel(event.status)}`, event.status === 'success' ? 'success' : event.status === 'cancelled' ? 'warning' : 'error')
    teardown()
  }
}

function statusLabel(status) {
  return {
    awaiting_approval: '等待审批',
    approval_rejected: '审批驳回',
    success: '成功',
    partial_failure: '部分失败',
    failed: '失败',
    cancelled: '已取消',
    dry_run_complete: '预演完成',
    pending: '等待执行',
    running: '执行中',
  }[status] || status
}

async function refreshApprovals() {
  if (!execution.value?.id) return
  try {
    const data = await listPlaybookExecutionApprovals(execution.value.id)
    execution.value = { ...execution.value, approvals: data?.items || [] }
  } catch {
    /* 审批状态刷新失败不阻断实时日志 */
  }
}

async function decideApproval(item, action) {
  if (!execution.value) return
  let reason = ''
  if (action === 'reject') {
    try {
      const { value } = await ElMessageBox.prompt('填写驳回原因', '驳回执行审批', {
        confirmButtonText: '驳回',
        cancelButtonText: '取消',
        inputType: 'textarea',
        inputValidator: (value) => (String(value || '').trim() ? true : '请填写驳回原因'),
      })
      reason = String(value || '').trim()
    } catch {
      return
    }
  }
  decidingId.value = item.id
  try {
    const call = action === 'approve'
      ? approvePlaybookExecutionApproval
      : rejectPlaybookExecutionApproval
    const payload = await call(execution.value.id, item.id, reason ? { reason } : {})
    execution.value = payload
    emit('started', payload)
    ElMessage.success(action === 'approve' ? '已批准' : '已驳回')
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '审批操作失败')
  } finally {
    decidingId.value = ''
  }
}

async function cancelRun() {
  if (!execution.value) return
  cancelling.value = true
  try {
    const payload = await cancelPlaybookExecution(execution.value.id)
    if (payload) execution.value = payload
    ElMessage.warning('取消请求已提交')
    refreshApprovals()
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || '取消执行失败')
  } finally {
    cancelling.value = false
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) prepare()
    else teardown()
  },
)
</script>

<style scoped>
.playbook-form-hint {
  margin-left: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.playbook-device-option-sub {
  margin-left: 10px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.playbook-variable-editor :deep(textarea) {
  font-family: 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace;
  font-size: 12px;
  line-height: 1.6;
}
.playbook-run-summary {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.playbook-run-name {
  font-weight: 600;
}
.playbook-run-meta {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.playbook-live-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--el-border-color);
}
.playbook-live-dot.active {
  background: var(--el-color-success);
  box-shadow: 0 0 0 4px var(--el-color-success-light-8);
}
.playbook-approval-panel {
  margin-bottom: 12px;
  padding: 12px 14px;
  border: 1px solid var(--el-color-warning-light-5);
  border-radius: 12px;
  background: var(--el-color-warning-light-9);
}
.playbook-approval-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}
.playbook-approval-title {
  font-weight: 600;
}
.playbook-approval-item {
  padding: 8px 0;
  border-top: 1px dashed var(--el-border-color-lighter);
}
.playbook-approval-item:first-of-type {
  border-top: none;
  padding-top: 0;
}
.playbook-approval-item-main {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.playbook-approval-item-title {
  font-weight: 500;
}
.playbook-approval-item-message {
  margin: 6px 0 0;
  color: var(--el-text-color-regular);
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-word;
}
.playbook-approval-item-actions {
  margin-top: 8px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.playbook-run-log {
  height: 58vh;
  overflow: auto;
  padding: 14px 16px;
  border-radius: 12px;
  background: #0f172a;
  color: #e2e8f0;
  font-family: 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace;
  font-size: 12px;
  line-height: 1.65;
}
.playbook-run-line {
  margin: 0 0 10px;
  white-space: pre-wrap;
  word-break: break-word;
}
.playbook-run-line.tone-success {
  color: #86efac;
}
.playbook-run-line.tone-error {
  color: #fca5a5;
}
.playbook-run-line.tone-warning {
  color: #fcd34d;
}
.playbook-run-empty {
  color: #94a3b8;
}
</style>