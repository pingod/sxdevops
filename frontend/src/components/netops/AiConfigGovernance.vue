<template>
  <div class="governance-panel">
    <div class="section-toolbar">
      <div class="toolbar-head">
        <span class="toolbar-title">AI 配置生成与变更草稿</span>
        <span class="toolbar-desc">用自然语言描述变更意图，生成厂商配置、验证与回滚命令；方案经服务端签发计划令牌后才能转变更草稿</span>
      </div>
      <el-button size="small" @click="loadStatus">刷新</el-button>
    </div>

    <el-alert
      v-if="!aiEnabled"
      type="info"
      :closable="false"
      show-icon
      title="AI 默认关闭：未开启 AI_ENABLED，不会调用任何模型。请先完成模型 Provider 与安全评估配置。"
      style="margin-bottom: 10px"
    />

    <div class="governance-form">
      <el-input
        v-model="form.intent"
        type="textarea"
        :rows="3"
        maxlength="2000"
        show-word-limit
        placeholder="描述变更意图，例如：给核心交换机上联口增加描述并放行 VLAN 200，要求可回滚。"
      />
      <div class="governance-form-row">
        <span class="governance-label">厂商</span>
        <el-select v-model="form.vendor" size="small" style="width: 140px">
          <el-option label="Huawei" value="Huawei" />
          <el-option label="H3C" value="H3C" />
          <el-option label="Cisco" value="Cisco" />
          <el-option label="Ruijie" value="Ruijie" />
        </el-select>
        <span class="governance-label">平台</span>
        <el-input v-model="form.platform" size="small" style="width: 180px" placeholder="例如 huawei_vrp" />
        <el-button
          size="small"
          type="primary"
          :loading="generating"
          :disabled="!canManage || !aiEnabled || !form.intent.trim()"
          @click="generate"
        >生成配置方案</el-button>
      </div>
    </div>

    <template v-if="plan">
      <el-divider content-position="left">生成结果</el-divider>
      <div class="governance-plan-meta">
        <span>厂商 / 平台：{{ plan.vendor }} / {{ plan.platform }}</span>
        <span>请求标识：{{ plan.request_id || '-' }}</span>
        <span>计划令牌：{{ plan.plan_token ? '已签发（30 分钟内有效）' : '未签发' }}</span>
      </div>
      <el-alert
        v-if="plan.summary"
        type="success"
        :closable="false"
        show-icon
        :title="plan.summary"
        style="margin-bottom: 10px"
      />
      <el-alert
        v-if="plan.safety_warnings?.length"
        type="warning"
        :closable="false"
        show-icon
        title="方案包含高危命令告警，提交草稿前必须确认风险"
        style="margin-bottom: 10px"
      >
        <div v-for="(warning, index) in plan.safety_warnings" :key="index" class="governance-warning">
          {{ warning.command }} — {{ warning.reason || warning.risk }}
        </div>
      </el-alert>

      <div class="governance-command-grid">
        <div class="governance-command-card">
          <div class="governance-section-title">变更命令（{{ plan.commands?.length || 0 }}）</div>
          <pre class="governance-pre">{{ (plan.commands || []).join('\n') || '-' }}</pre>
        </div>
        <div class="governance-command-card">
          <div class="governance-section-title">验证命令（{{ plan.verification_commands?.length || 0 }}）</div>
          <pre class="governance-pre">{{ (plan.verification_commands || []).join('\n') || '-' }}</pre>
        </div>
        <div class="governance-command-card">
          <div class="governance-section-title">回滚命令（{{ plan.rollback_commands?.length || 0 }}）</div>
          <pre class="governance-pre">{{ (plan.rollback_commands || []).join('\n') || '-' }}</pre>
        </div>
      </div>

      <el-divider content-position="left">转变更工单草稿</el-divider>
      <div class="governance-form">
        <div class="governance-form-row">
          <span class="governance-label">草稿标题</span>
          <el-input v-model="draft.title" size="small" maxlength="200" style="width: 320px" placeholder="例如：核心交换机上联口描述与 VLAN 放行" />
          <span class="governance-label">目标设备 ID</span>
          <el-input v-model="draft.deviceId" size="small" maxlength="128" style="width: 220px" placeholder="CMDB 设备 ID" />
        </div>
        <div class="governance-form-row">
          <el-checkbox v-model="draft.riskAcknowledged" :disabled="!plan.safety_warnings?.length">
            已确认方案中的高危命令告警与回滚风险
          </el-checkbox>
          <el-button
            size="small"
            type="primary"
            :loading="creating"
            :disabled="!canManage || !canCreateDraft"
            @click="createDraft"
          >创建变更草稿</el-button>
        </div>
        <div class="governance-hint">草稿只接受本次生成且未被修改的方案；创建后仍需按变更工单流程评审与审批。</div>
      </div>

      <el-alert
        v-if="created"
        type="success"
        :closable="false"
        show-icon
        :title="`已创建变更草稿：${created.order_number || created.change_id}（状态：${created.status}）`"
        style="margin-top: 10px"
      />
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  createAiConfigDraft,
  generateAiConfig,
  getAIStatus,
} from '@/api/modules/netops'

defineProps({
  canManage: { type: Boolean, default: false },
})

const aiEnabled = ref(false)
const generating = ref(false)
const creating = ref(false)
const plan = ref(null)
const created = ref(null)

const form = reactive({
  intent: '',
  vendor: 'Huawei',
  platform: 'huawei_vrp',
})

const draft = reactive({
  title: '',
  deviceId: '',
  riskAcknowledged: false,
})

const canCreateDraft = computed(() => {
  if (!plan.value?.plan_token) return false
  if (!draft.title.trim() || !draft.deviceId.trim()) return false
  if (plan.value.safety_warnings?.length && !draft.riskAcknowledged) return false
  return true
})

function errorMessage(error, fallback) {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) return detail.message
  return error?.response?.data?.message || error?.message || fallback
}

async function loadStatus() {
  try {
    const data = await getAIStatus()
    aiEnabled.value = Boolean(data?.ai_enabled)
  } catch {
    aiEnabled.value = false
  }
}

async function generate() {
  if (!form.intent.trim()) return
  generating.value = true
  plan.value = null
  created.value = null
  try {
    const data = await generateAiConfig({
      intent: form.intent.trim(),
      vendor: form.vendor,
      platform: form.platform.trim() || 'huawei_vrp',
    })
    plan.value = data || null
    draft.title = ''
    draft.deviceId = ''
    draft.riskAcknowledged = false
    if (!data?.commands?.length) {
      ElMessage.warning('未生成可执行的变更命令，请调整意图后重试')
    } else {
      ElMessage.success('配置方案已生成')
    }
  } catch (error) {
    ElMessage.error(errorMessage(error, '生成配置方案失败'))
  } finally {
    generating.value = false
  }
}

async function createDraft() {
  if (!plan.value?.plan_token || !canCreateDraft.value) return
  creating.value = true
  try {
    const data = await createAiConfigDraft({
      title: draft.title.trim(),
      device_id: draft.deviceId.trim(),
      commands: plan.value.commands || [],
      verification_commands: plan.value.verification_commands || [],
      rollback_commands: plan.value.rollback_commands || [],
      plan_token: plan.value.plan_token,
      risk_acknowledged: Boolean(draft.riskAcknowledged),
    })
    created.value = data || null
    ElMessage.success('变更草稿已创建')
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建变更草稿失败'))
  } finally {
    creating.value = false
  }
}

onMounted(loadStatus)

defineExpose({ reload: loadStatus })
</script>

<style scoped>
.governance-panel {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.governance-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.governance-form-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.governance-label {
  white-space: nowrap;
}

.governance-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.governance-plan-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-bottom: 10px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.governance-warning {
  font-size: 12px;
  line-height: 1.7;
}

.governance-command-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
}

.governance-command-card {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 10px 12px;
  background: var(--el-fill-color-lighter);
}

.governance-section-title {
  margin-bottom: 6px;
  font-size: 13px;
  font-weight: 600;
}

.governance-pre {
  margin: 0;
  font-size: 12px;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 220px;
  overflow: auto;
}
</style>
