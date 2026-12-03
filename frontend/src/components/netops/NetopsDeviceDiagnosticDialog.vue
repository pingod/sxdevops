<template>
  <el-dialog
    v-model="visible"
    :title="`只读诊断 · ${device.hostname || device.ip_address || ''}`"
    width="860px"
    destroy-on-close
  >
    <el-alert
      type="info"
      :closable="false"
      show-icon
      title="只读诊断按设备台账的厂商与平台生成命令契约，只执行已勾选的只读检查；不会下发任何写命令。"
    />

    <el-tabs v-model="tab" class="diag-tabs">
      <el-tab-pane label="计划与执行" name="plan">
        <div class="diag-toolbar">
          <el-select v-model="form.playbook" size="small" style="width: 180px" @change="onPlaybookChange">
            <el-option
              v-for="item in playbookOptions"
              :key="item.code"
              :label="playbookLabel(item)"
              :value="item.code"
              :disabled="!item.supported"
            />
          </el-select>
          <el-button size="small" :loading="planLoading" @click="loadPlan">生成计划</el-button>
          <el-button
            v-if="canManage"
            type="primary"
            size="small"
            :disabled="!plan || !authorizedSteps.length"
            :loading="runLoading"
            @click="runPlan"
          >
            执行已授权步骤
          </el-button>
          <span class="diag-hint">未勾选的步骤在执行时会标记为跳过。</span>
        </div>

        <el-form label-width="80px" label-position="right" size="small">
          <el-form-item label="故障现象" required>
            <el-input
              v-model="form.symptom"
              type="textarea"
              :rows="2"
              maxlength="1000"
              show-word-limit
              placeholder="如：核心交换机上联口丢包，业务偶发中断"
            />
          </el-form-item>
          <el-form-item label="诊断目标">
            <el-input v-model="form.target" placeholder="留空则使用设备主机名" style="width: 260px" />
          </el-form-item>
        </el-form>

        <template v-if="plan">
          <div class="diag-meta">
            <el-tag size="small" effect="plain">剧本 {{ plan.playbook }}</el-tag>
            <el-tag size="small" effect="plain">厂商 {{ plan.identity?.vendor || '-' }}</el-tag>
            <el-tag size="small" effect="plain">平台 {{ plan.identity?.platform || '-' }}</el-tag>
            <el-tag size="small" type="success" effect="plain">只读</el-tag>
          </div>
          <el-table :data="plan.steps || []" size="small" border class="diag-table">
            <el-table-column width="56">
              <template #header>
                <el-checkbox
                  :model-value="allChecked"
                  :indeterminate="partChecked"
                  @change="toggleAll"
                />
              </template>
              <template #default="{ row }">
                <el-checkbox v-model="authorizedSteps" :value="row.step_no" />
              </template>
            </el-table-column>
            <el-table-column prop="step_no" label="步骤" width="64" />
            <el-table-column prop="purpose" label="检查项" width="160" />
            <el-table-column label="命令" min-width="220" show-overflow-tooltip>
              <template #default="{ row }">{{ row.command || '本地连通性检查' }}</template>
            </el-table-column>
          </el-table>
        </template>

        <template v-if="runResult">
          <el-alert
            class="diag-alert"
            :type="runResult.state === 'conclusion' ? 'success' : 'warning'"
            :closable="false"
            show-icon
            :title="runResult.state === 'conclusion' ? '已获得只读证据' : '未获得足够只读证据'"
            :description="runResult.conclusion || ''"
          />
          <el-table :data="runResult.steps || []" size="small" border class="diag-table">
            <el-table-column prop="step_no" label="步骤" width="64" />
            <el-table-column prop="purpose" label="检查项" width="150" />
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="stepTagType(row.status)">{{ stepLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="error_code" label="结果代码" width="180" show-overflow-tooltip />
            <el-table-column label="耗时" width="90">
              <template #default="{ row }">{{ row.duration_ms != null ? `${row.duration_ms} ms` : '-' }}</template>
            </el-table-column>
            <el-table-column label="证据" min-width="200" show-overflow-tooltip>
              <template #default="{ row }">{{ evidenceText(row.evidence) }}</template>
            </el-table-column>
          </el-table>
          <div v-if="runResult.hypotheses?.length" class="diag-section">
            <div class="diag-section-title">可能原因</div>
            <div v-for="item in runResult.hypotheses" :key="item.hypothesis" class="diag-hypothesis">
              <span>{{ item.hypothesis }}</span>
              <el-tag size="small" effect="plain">{{ item.status }}</el-tag>
            </div>
          </div>
          <div v-if="runResult.next_checks?.length" class="diag-section">
            <div class="diag-section-title">后续建议</div>
            <ul class="diag-list">
              <li v-for="item in runResult.next_checks" :key="item">{{ item }}</li>
            </ul>
          </div>
        </template>

        <el-empty
          v-else-if="!plan && !planLoading"
          description="选择剧本并生成计划后，可勾选需要执行的只读检查"
          :image-size="70"
        />
      </el-tab-pane>

      <el-tab-pane label="粘贴输出解析" name="paste">
        <div class="diag-toolbar">
          <el-select v-model="paste.purpose" size="small" style="width: 180px">
            <el-option
              v-for="item in cliPurposes"
              :key="item"
              :label="item"
              :value="item"
            />
          </el-select>
          <el-button size="small" :loading="pasteLoading" @click="parsePaste">解析输出</el-button>
          <span class="diag-hint">解析完全在本地完成，不调用任何模型，也不会回显原始输出。</span>
        </div>
        <el-input
          v-model="paste.output"
          type="textarea"
          :rows="8"
          maxlength="200000"
          placeholder="粘贴设备命令输出，如 show ip interface brief"
        />
        <template v-if="pasteResult">
          <el-alert
            class="diag-alert"
            :type="pasteResult.status === 'parsed' ? 'success' : 'warning'"
            :closable="false"
            show-icon
            :title="pasteResult.status === 'parsed' ? `已解析 ${pasteResult.evidence?.length || 0} 条证据` : (pasteResult.user_message || '输出无法解析')"
          />
          <el-table v-if="pasteResult.evidence?.length" :data="pasteResult.evidence" size="small" border class="diag-table">
            <el-table-column
              v-for="key in pasteColumns"
              :key="key"
              :prop="key"
              :label="key"
              min-width="140"
              show-overflow-tooltip
            />
          </el-table>
        </template>
      </el-tab-pane>
    </el-tabs>

    <template #footer>
      <span class="diag-footer">诊断结果不改变设备配置，也不会写入工单或知识库。</span>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  getDeviceDiagnosticOptions,
  parseDeviceDiagnosticOutput,
  planDeviceDiagnostic,
  runDeviceDiagnostic,
} from '@/api/modules/netops'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  device: { type: Object, default: () => ({}) },
  canManage: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const tab = ref('plan')
const options = ref({ playbooks: [], cli_purposes: [], local_purposes: [] })
const optionsLoaded = ref(false)
const form = ref({ playbook: 'interface_down', symptom: '', target: '' })
const plan = ref(null)
const planLoading = ref(false)
const runLoading = ref(false)
const runResult = ref(null)
const authorizedSteps = ref([])
const paste = ref({ purpose: 'interface_status', output: '' })
const pasteLoading = ref(false)
const pasteResult = ref(null)

const playbookOptions = computed(() => options.value.playbooks || [])
const cliPurposes = computed(() => options.value.cli_purposes || [])
const allChecked = computed(
  () => Boolean(plan.value?.steps?.length) && authorizedSteps.value.length === plan.value.steps.length,
)
const partChecked = computed(
  () => authorizedSteps.value.length > 0 && !allChecked.value,
)
const pasteColumns = computed(() => {
  const first = pasteResult.value?.evidence?.[0]
  return first && typeof first === 'object' ? Object.keys(first) : []
})

function playbookLabel(item) {
  return item.supported ? item.code : `${item.code}（当前平台不支持）`
}

function toggleAll(value) {
  const steps = plan.value?.steps || []
  authorizedSteps.value = value ? steps.map((step) => step.step_no) : []
}

function stepTagType(status) {
  return { passed: 'success', failed: 'danger', skipped: 'info' }[status] || 'info'
}

function stepLabel(status) {
  return { passed: '通过', failed: '失败', skipped: '跳过', planned: '未执行' }[status] || status || '-'
}

function evidenceText(evidence) {
  if (!Array.isArray(evidence) || !evidence.length) return '-'
  return evidence
    .map((item) => {
      if (item && typeof item === 'object') {
        return Object.entries(item).map(([key, value]) => `${key}=${value}`).join(' ')
      }
      return String(item)
    })
    .join('；')
}

function reset() {
  tab.value = 'plan'
  form.value = { playbook: 'interface_down', symptom: '', target: '' }
  plan.value = null
  runResult.value = null
  authorizedSteps.value = []
  paste.value = { purpose: 'interface_status', output: '' }
  pasteResult.value = null
}

async function loadOptions() {
  if (optionsLoaded.value) return
  try {
    options.value = await getDeviceDiagnosticOptions()
    optionsLoaded.value = true
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '诊断选项加载失败')
  }
}

async function loadPlan() {
  if (!props.device?.id || planLoading.value) return
  if (!form.value.symptom.trim()) {
    ElMessage.warning('请填写故障现象')
    return
  }
  planLoading.value = true
  runResult.value = null
  try {
    const payload = await planDeviceDiagnostic(props.device.id, {
      symptom: form.value.symptom,
      playbook: form.value.playbook,
      target: form.value.target || undefined,
    })
    plan.value = payload.plan
    authorizedSteps.value = (payload.plan?.steps || []).map((step) => step.step_no)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '诊断计划生成失败')
  } finally {
    planLoading.value = false
  }
}

async function runPlan() {
  if (!props.device?.id || runLoading.value) return
  runLoading.value = true
  try {
    runResult.value = await runDeviceDiagnostic(props.device.id, {
      symptom: form.value.symptom,
      playbook: form.value.playbook,
      target: form.value.target || undefined,
      authorized_steps: authorizedSteps.value,
    })
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '诊断执行失败')
  } finally {
    runLoading.value = false
  }
}

async function parsePaste() {
  if (!props.device?.id || pasteLoading.value) return
  if (!paste.value.output.trim()) {
    ElMessage.warning('请粘贴需要解析的命令输出')
    return
  }
  pasteLoading.value = true
  try {
    pasteResult.value = await parseDeviceDiagnosticOutput(props.device.id, {
      output: paste.value.output,
      purpose: paste.value.purpose,
    })
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '输出解析失败')
  } finally {
    pasteLoading.value = false
  }
}

function onPlaybookChange() {
  plan.value = null
  runResult.value = null
  authorizedSteps.value = []
}

watch(
  () => props.modelValue,
  (value) => {
    if (!value) return
    reset()
    loadOptions()
  },
)
</script>

<style scoped>
.diag-tabs {
  margin-top: 12px;
}

.diag-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.diag-hint,
.diag-footer {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.diag-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 8px 0;
}

.diag-table {
  margin-top: 10px;
}

.diag-alert {
  margin-top: 12px;
}

.diag-section {
  margin-top: 12px;
}

.diag-section-title {
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 6px;
}

.diag-hypothesis {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 0;
  font-size: 13px;
}

.diag-list {
  margin: 0;
  padding-left: 18px;
  color: var(--el-text-color-regular);
  font-size: 13px;
}
</style>
