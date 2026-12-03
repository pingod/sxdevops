<template>
  <el-dialog
    v-model="visible"
    :title="`设备入网 · ${device.hostname || device.ip_address || ''}`"
    width="620px"
    destroy-on-close
    class="netops-onboard-dialog"
  >
    <el-steps :active="activeStep" finish-status="success" simple class="onboard-steps">
      <el-step title="配置凭据" />
      <el-step title="验证连通" />
      <el-step title="启用设备" />
    </el-steps>

    <div class="onboard-status">
      <span class="onboard-label">当前状态</span>
      <el-tag :type="statusTagType" size="small">{{ statusLabel }}</el-tag>
      <span class="onboard-hint">{{ statusHint }}</span>
    </div>

    <div v-if="status === 'pending_credentials'" class="onboard-block">
      <el-select
        v-model="credentialId"
        placeholder="选择要绑定的 SSH 凭据"
        style="width: 100%"
        filterable
      >
        <el-option
          v-for="item in credentials"
          :key="item.id"
          :label="item.credential_name || item.id"
          :value="item.id"
        />
      </el-select>
      <div class="onboard-tip">口令保存在凭据中心，入网只建立设备与凭据的绑定。</div>
    </div>

    <el-alert
      v-if="error"
      type="error"
      :closable="false"
      show-icon
      :title="error"
      class="onboard-error"
    />

    <template #footer>
      <el-button @click="visible = false">关闭</el-button>
      <el-button
        v-if="status === 'pending_credentials'"
        type="primary"
        :loading="submitting"
        :disabled="!credentialId"
        @click="submit('set_credentials')"
      >
        绑定凭据
      </el-button>
      <template v-else-if="status === 'credentials_set'">
        <el-button :loading="submitting" @click="submit('reset')">重置</el-button>
        <el-button type="primary" :loading="submitting" @click="submit('verify')">
          验证连通性
        </el-button>
      </template>
      <template v-else-if="status === 'verified'">
        <el-button :loading="submitting" @click="submit('reset')">重置</el-button>
        <el-button type="primary" :loading="submitting" @click="submit('activate')">
          启用设备
        </el-button>
      </template>
      <el-button
        v-else
        :loading="submitting"
        @click="submit('reset')"
      >
        重新入网
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { onboardDevice } from '@/api/modules/netops'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  device: { type: Object, default: () => ({}) },
  credentials: { type: Array, default: () => [] },
})
const emit = defineEmits(['update:modelValue', 'done'])

const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const LABELS = {
  pending_credentials: '待配置凭据',
  credentials_set: '凭据已配置',
  verified: '已验证',
  active: '已启用',
}
const HINTS = {
  pending_credentials: '绑定一个已存在的 SSH 凭据后继续。',
  credentials_set: '执行一次只读 SSH 登录校验，通过后即可启用。',
  verified: '启用后设备状态将置为在线。',
  active: '设备已启用；如需更换凭据可重新入网。',
}
const STEP_INDEX = {
  pending_credentials: 1,
  credentials_set: 1,
  verified: 2,
  active: 3,
}

const status = ref('pending_credentials')
const credentialId = ref('')
const submitting = ref(false)
const error = ref('')

watch(
  () => [props.modelValue, props.device],
  ([open]) => {
    if (!open) return
    status.value = props.device?.onboarding_status || 'active'
    credentialId.value = props.device?.credential_id || ''
    error.value = ''
  },
  { immediate: true },
)

const statusLabel = computed(() => LABELS[status.value] || status.value)
const statusHint = computed(() => HINTS[status.value] || '')
const activeStep = computed(() => STEP_INDEX[status.value] || 0)
const statusTagType = computed(() => {
  if (status.value === 'active') return 'success'
  if (status.value === 'verified') return 'primary'
  if (status.value === 'pending_credentials') return 'warning'
  return 'info'
})

async function submit(action) {
  submitting.value = true
  error.value = ''
  try {
    const result = await onboardDevice(props.device.id, {
      action,
      ...(action === 'set_credentials' ? { credential_id: credentialId.value } : {}),
    })
    status.value = result.onboarding_status || status.value
    ElMessage.success(`设备状态已更新为${LABELS[status.value] || status.value}`)
    emit('done', result)
  } catch (err) {
    error.value = err?.response?.data?.detail
      || err?.response?.data?.message
      || '入网操作失败，请检查凭据与当前状态。'
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.onboard-steps {
  margin-bottom: 16px;
}
.onboard-status {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}
.onboard-label {
  font-size: 13px;
  color: var(--el-text-color-secondary);
}
.onboard-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.onboard-block {
  margin-bottom: 8px;
}
.onboard-tip {
  margin-top: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.onboard-error {
  margin-top: 12px;
}
</style>
