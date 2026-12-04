<template>
  <div class="agent-console">
    <div class="section-toolbar">
      <div class="toolbar-head">
        <span class="toolbar-title">AI Agent 智能诊断</span>
        <span class="toolbar-desc">多步只读工具循环：查询资产、指标与日志后给出排障结论，不会执行任何写操作</span>
      </div>
      <el-button size="small" @click="reload">刷新</el-button>
    </div>

    <el-alert
      v-if="!aiEnabled"
      type="info"
      :closable="false"
      show-icon
      title="AI 默认关闭：未开启 AI_ENABLED，不会调用任何模型。请先完成模型 Provider 与安全评估配置。"
      style="margin-bottom: 10px"
    />

    <div class="agent-run-form">
      <div class="agent-form-row">
        <span class="agent-form-label">诊断 Agent</span>
        <el-select v-model="form.agentCode" size="small" style="width: 220px" placeholder="选择 Agent">
          <el-option
            v-for="agent in agents"
            :key="agent.code"
            :label="agent.name || agent.code"
            :value="agent.code"
            :disabled="!agent.enabled"
          />
        </el-select>
        <span class="agent-form-label">步数上限</span>
        <el-input-number v-model="form.maxSteps" size="small" :min="1" :max="20" controls-position="right" />
        <span class="agent-form-label">工具调用上限</span>
        <el-input-number v-model="form.maxToolCalls" size="small" :min="1" :max="50" controls-position="right" />
        <span class="agent-form-label">超时（秒）</span>
        <el-input-number v-model="form.timeoutSeconds" size="small" :min="5" :max="900" :step="30" controls-position="right" />
      </div>
      <el-input
        v-model="form.question"
        type="textarea"
        :rows="3"
        maxlength="2000"
        show-word-limit
        placeholder="描述要诊断的现象，例如：某业务访问 10.0.0.1 间歇性超时，请结合资产、链路与日志给出可能原因。"
      />
      <div class="agent-form-actions">
        <span class="agent-hint">诊断只读取现有数据；结论需人工复核，不会自动执行变更。</span>
        <el-button
          size="small"
          type="primary"
          :loading="running"
          :disabled="!canRun || !aiEnabled || !form.question.trim()"
          @click="submitRun"
        >开始诊断</el-button>
      </div>
    </div>

    <template v-if="currentRun">
      <el-divider content-position="left">本次运行</el-divider>
      <div class="agent-run-summary">
        <div class="agent-summary-item">
          <span>状态</span>
          <el-tag size="small" :type="statusTagType(currentRun.status)">{{ statusLabel(currentRun.status) }}</el-tag>
        </div>
        <div class="agent-summary-item">
          <span>Agent</span>
          <strong>{{ currentRun.agent_code || form.agentCode || '-' }}</strong>
        </div>
        <div class="agent-summary-item">
          <span>运行 ID</span>
          <strong>{{ currentRun.run_id || '-' }}</strong>
        </div>
        <el-button
          v-if="currentRun.run_id"
          size="small"
          :loading="loadingTrace"
          @click="loadTrace(currentRun.run_id)"
        >加载轨迹</el-button>
        <el-button
          v-if="currentRun.run_id && isActive(currentRun.status)"
          size="small"
          type="warning"
          plain
          :loading="cancelling"
          :disabled="!canRun"
          @click="cancelCurrent"
        >取消运行</el-button>
      </div>
      <div v-if="currentRun.final_result" class="agent-final-result">
        <div class="agent-section-title">诊断结论</div>
        <pre class="agent-pre">{{ currentRun.final_result }}</pre>
      </div>
      <el-alert
        v-if="currentRun.error_code"
        type="warning"
        :closable="false"
        show-icon
        :title="`终止原因：${currentRun.error_code}`"
        style="margin-top: 8px"
      />
    </template>

    <template v-if="trace">
      <el-divider content-position="left">执行轨迹</el-divider>
      <div class="agent-trace-meta">
        <span>问题：{{ trace.question || '-' }}</span>
        <span>开始：{{ trace.started_at || '-' }}</span>
        <span>结束：{{ trace.finished_at || '-' }}</span>
      </div>
      <el-table v-loading="loadingTrace" :data="trace.steps" stripe size="small" class="console-table">
        <el-table-column prop="step_no" label="步骤" width="70" />
        <el-table-column prop="step_type" label="类型" width="100" />
        <el-table-column prop="tool_name" label="工具" min-width="140" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="输入 / 输出" min-width="280">
          <template #default="{ row }">
            <div class="agent-json-line">入：{{ summarize(row.tool_input) }}</div>
            <div class="agent-json-line">出：{{ summarize(row.tool_output) }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="finished_at" label="完成时间" width="170" />
      </el-table>

      <el-table v-if="trace.tool_calls.length" :data="trace.tool_calls" stripe size="small" class="console-table" style="margin-top: 10px">
        <el-table-column prop="step_no" label="步骤" width="70" />
        <el-table-column prop="tool_name" label="工具" min-width="150" />
        <el-table-column prop="status" label="结果" width="100" />
        <el-table-column prop="policy_decision" label="策略" width="110" />
        <el-table-column prop="source" label="数据源" min-width="120" />
        <el-table-column prop="freshness" label="新鲜度" width="110" />
      </el-table>

      <el-table v-if="trace.evidence.length" :data="trace.evidence" stripe size="small" class="console-table" style="margin-top: 10px">
        <el-table-column prop="citation" label="引用" min-width="180" />
        <el-table-column prop="source_type" label="类型" width="110" />
        <el-table-column prop="source_id" label="来源 ID" min-width="150" />
        <el-table-column prop="confidence" label="置信度" width="90" />
        <el-table-column prop="collected_at" label="采集时间" width="170" />
      </el-table>
    </template>

    <el-divider content-position="left">只读工具目录</el-divider>
    <el-table v-loading="loadingTools" :data="tools" stripe size="small" class="console-table">
      <el-table-column label="工具" min-width="200">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.display_name || row.name }}</span>
            <span class="netops-device-sub">{{ row.name }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="category" label="分类" width="120" />
      <el-table-column label="风险" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="row.risk_level === 'R0' ? 'success' : 'warning'">{{ row.risk_level || '-' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="只读" width="90">
        <template #default="{ row }">{{ row.read_only ? '是' : '否' }}</template>
      </el-table-column>
      <el-table-column prop="permission_code" label="所需权限" min-width="140" />
      <el-table-column prop="description" label="说明" min-width="240" show-overflow-tooltip />
    </el-table>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  cancelAiAgentRun,
  getAiAgentTrace,
  getAIStatus,
  listAiAgents,
  listAiAgentTools,
  runAiAgent,
} from '@/api/modules/netops'

const props = defineProps({
  canRun: { type: Boolean, default: false },
})

const agents = ref([])
const tools = ref([])
const aiEnabled = ref(false)
const loadingTools = ref(false)
const running = ref(false)
const cancelling = ref(false)
const loadingTrace = ref(false)
const currentRun = ref(null)
const trace = ref(null)

const form = reactive({
  agentCode: '',
  question: '',
  maxSteps: 6,
  maxToolCalls: 12,
  timeoutSeconds: 180,
})

const selectedAgent = computed(() => agents.value.find((item) => item.code === form.agentCode))

const ACTIVE_STATUSES = ['queued', 'planning', 'running', 'cancelling']

const STATUS_LABELS = {
  queued: '排队中',
  planning: '规划中',
  running: '运行中',
  cancelling: '取消中',
  finished: '已完成',
  success: '成功',
  error: '失败',
  failed: '失败',
  cancelled: '已取消',
  timeout: '超时',
  budget_exceeded: '预算超限',
  step_limit: '步骤上限',
  blocked: '已阻断',
}

function statusLabel(status) {
  return STATUS_LABELS[status] || status || '-'
}

function statusTagType(status) {
  if (['finished', 'success', 'succeeded'].includes(status)) return 'success'
  if (['error', 'failed', 'timeout', 'budget_exceeded', 'blocked'].includes(status)) return 'danger'
  if (['running', 'planning', 'cancelling', 'step_limit'].includes(status)) return 'warning'
  return 'info'
}

function isActive(status) {
  return ACTIVE_STATUSES.includes(status)
}

function summarize(value) {
  if (value === null || value === undefined || value === '') return '-'
  const text = typeof value === 'string' ? value : JSON.stringify(value)
  return text.length > 180 ? `${text.slice(0, 180)}…` : text
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || error?.response?.data?.message || error?.message || fallback
}

async function loadAgents() {
  try {
    const data = await listAiAgents()
    agents.value = data?.items || []
    if (!form.agentCode) {
      const first = agents.value.find((item) => item.enabled) || agents.value[0]
      if (first) form.agentCode = first.code
    }
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载诊断 Agent 失败'))
  }
}

async function loadTools() {
  loadingTools.value = true
  try {
    const data = await listAiAgentTools()
    tools.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载只读工具目录失败'))
  } finally {
    loadingTools.value = false
  }
}

async function loadStatus() {
  try {
    const data = await getAIStatus()
    aiEnabled.value = Boolean(data?.ai_enabled)
  } catch {
    aiEnabled.value = false
  }
}

async function loadTrace(runId) {
  if (!runId) return
  loadingTrace.value = true
  try {
    const data = await getAiAgentTrace(runId)
    trace.value = {
      ...data,
      steps: data?.steps || [],
      tool_calls: data?.tool_calls || [],
      evidence: data?.evidence || [],
    }
    if (data?.status) currentRun.value = { ...(currentRun.value || {}), ...data, run_id: data.run_id || runId }
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载执行轨迹失败'))
  } finally {
    loadingTrace.value = false
  }
}

async function submitRun() {
  if (!form.question.trim()) return
  running.value = true
  trace.value = null
  try {
    const data = await runAiAgent({
      agent_code: form.agentCode || undefined,
      question: form.question.trim(),
      max_steps: form.maxSteps,
      max_tool_calls: form.maxToolCalls,
      timeout_seconds: form.timeoutSeconds,
    })
    currentRun.value = data || null
    if (data?.run_id) await loadTrace(data.run_id)
    if (['finished', 'success'].includes(data?.status)) {
      ElMessage.success('诊断已完成')
    } else if (data?.status && data.status !== 'running') {
      ElMessage.warning(`诊断结束：${statusLabel(data.status)}`)
    }
  } catch (error) {
    ElMessage.error(errorMessage(error, '启动智能诊断失败'))
  } finally {
    running.value = false
  }
}

async function cancelCurrent() {
  if (!currentRun.value?.run_id) return
  cancelling.value = true
  try {
    const data = await cancelAiAgentRun(currentRun.value.run_id)
    currentRun.value = { ...currentRun.value, ...data }
    ElMessage.success(data?.cancel_requested ? '已请求取消' : '运行已结束')
  } catch (error) {
    ElMessage.error(errorMessage(error, '取消运行失败'))
  } finally {
    cancelling.value = false
  }
}

async function reload() {
  await Promise.all([loadStatus(), loadAgents(), loadTools()])
}

onMounted(reload)

defineExpose({ reload })
</script>

<style scoped>
.agent-console {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.agent-run-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 6px;
}

.agent-form-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.agent-form-label {
  white-space: nowrap;
}

.agent-form-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.agent-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.agent-run-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.agent-summary-item {
  display: flex;
  align-items: center;
  gap: 6px;
}

.agent-summary-item strong {
  color: var(--el-text-color-primary);
  font-weight: 600;
}

.agent-section-title {
  margin: 10px 0 6px;
  font-size: 13px;
  font-weight: 600;
}

.agent-pre {
  margin: 0;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  font-size: 12px;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 280px;
  overflow: auto;
}

.agent-trace-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-bottom: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.agent-json-line {
  font-size: 12px;
  color: var(--el-text-color-regular);
  line-height: 1.5;
  word-break: break-all;
}
</style>
