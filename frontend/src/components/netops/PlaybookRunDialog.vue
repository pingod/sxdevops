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
              <el-radio-group v-model="form.source">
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
              <el-select v-model="form.scenario_id" placeholder="选择场景模板" filterable style="width: 100%">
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
        </span>
        <span class="playbook-live-dot" :class="{ active: isRunning }"></span>
        <span class="playbook-run-meta">{{ isRunning ? '实时接收中' : '执行已结束' }}</span>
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
        <el-button v-if="isRunning" type="warning" plain :loading="cancelling" @click="cancelRun">取消执行</el-button>
        <el-button type="primary" @click="close">关闭</el-button>
      </template>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  cancelPlaybookExecution,
  createPlaybookExecution,
  listDevices,
  listPlaybookScenarios,
  listPlaybookVersions,
} from '@/api/modules/netops'
import { fetchWebSocketTicket } from '@/api/modules/rbac'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  playbookId: { type: String, default: '' },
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

const form = reactive({
  source: 'scenario',
  playbook_version_id: '',
  scenario_id: '',
  device_ids: [],
  concurrency: 1,
  dry_run: false,
  variables: '{}',
})

const execution = ref(null)
const events = ref([])
const deviceStatuses = ref({})
const logRef = ref(null)
let ws = null

const isRunning = computed(() => ['pending', 'running'].includes(execution.value?.status))
const doneCount = computed(() => Object.keys(deviceStatuses.value).length)

function statusTagType(status) {
  if (status === 'success') return 'success'
  if (status === 'partial_failure') return 'warning'
  if (status === 'dry_run_complete') return 'info'
  if (status === 'failed') return 'danger'
  if (status === 'cancelled') return 'info'
  return 'warning'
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
  form.playbook_version_id = ''
  form.scenario_id = ''
  versions.value = []
  scenarios.value = []
  try {
    const [scenarioData] = await Promise.all([
      listPlaybookScenarios(),
      searchDevices(''),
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
    if (form.source !== 'version' && scenarios.value.length) {
      form.scenario_id = scenarios.value[0].id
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
    const result = await createPlaybookExecution(payload)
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
    pushEvent(`开始执行：${event.total_devices} 台设备，并发 ${event.concurrency || 1}${event.dry_run ? '（预演）' : ''}。`, 'info')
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
    success: '成功',
    partial_failure: '部分失败',
    failed: '失败',
    cancelled: '已取消',
    dry_run_complete: '预演完成',
    pending: '等待执行',
    running: '执行中',
  }[status] || status
}

async function cancelRun() {
  if (!execution.value) return
  cancelling.value = true
  try {
    await cancelPlaybookExecution(execution.value.id)
    ElMessage.warning('取消请求已提交')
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