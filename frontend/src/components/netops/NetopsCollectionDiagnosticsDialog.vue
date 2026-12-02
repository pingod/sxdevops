<template>
  <el-dialog
    v-model="visible"
    :title="`采集诊断 · ${device.hostname || device.ip_address || ''}`"
    width="760px"
    destroy-on-close
  >
    <div class="diag-toolbar">
      <span class="diag-label">探测超时</span>
      <el-select v-model="timeout" size="small" style="width: 110px">
        <el-option label="2 秒" :value="2" />
        <el-option label="5 秒" :value="5" />
        <el-option label="10 秒" :value="10" />
      </el-select>
      <el-button type="primary" size="small" :loading="loading" @click="run">开始诊断</el-button>
      <span class="diag-hint">只做 DNS、管理端口 TCP 与 SNMP 探测，并写入 diagnostics 采集记录。</span>
    </div>

    <el-alert
      v-if="result"
      :type="result.status === 'success' ? 'success' : 'error'"
      :closable="false"
      show-icon
      :title="summary"
    />

    <el-table v-if="result" :data="rows" size="small" border class="diag-table">
      <el-table-column prop="label" label="检查项" width="130" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag size="small" :type="statusType(row.status)">{{ statusLabel(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="code" label="结果代码" min-width="170" show-overflow-tooltip />
      <el-table-column prop="port" label="端口" width="80" />
      <el-table-column label="耗时" width="90">
        <template #default="{ row }">{{ row.duration_ms != null ? `${row.duration_ms} ms` : '-' }}</template>
      </el-table-column>
      <el-table-column prop="detail" label="说明" min-width="220" show-overflow-tooltip />
    </el-table>

    <el-empty
      v-else-if="!loading"
      description="点击开始诊断检查 DNS、SSH 管理端口与 SNMP 采集链路"
      :image-size="70"
    />

    <template #footer>
      <span class="diag-footer">诊断结果不改变设备配置；仅更新 diagnostics 采集状态。</span>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { runCollectionDiagnostics } from '@/api/modules/netops'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  device: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const labels = {
  dns: 'DNS 解析',
  ssh_tcp: 'SSH 管理端口',
  snmp_udp: 'SNMP 探测',
}

const timeout = ref(2)
const loading = ref(false)
const result = ref(null)

const rows = computed(() => {
  const checks = result.value?.checks || {}
  return Object.keys(labels).map((key) => {
    const item = checks[key] || {}
    return {
      key,
      label: labels[key],
      status: item.status || 'unknown',
      code: item.code || '-',
      port: item.port ?? (key === 'ssh_tcp' ? 22 : key === 'snmp_udp' ? 161 : '-'),
      duration_ms: item.duration_ms,
      detail: detailText(key, item),
    }
  })
})

const summary = computed(() => {
  const item = result.value
  if (!item) return ''
  const failed = item.failed_checks || []
  if (!failed.length) return 'DNS、SSH 管理与 SNMP 探测均正常'
  return `采集链路存在异常：${failed.map((key) => labels[key] || key).join('、')}`
})

watch(
  () => props.modelValue,
  (value) => {
    if (!value) return
    result.value = null
    timeout.value = 2
    run()
  },
)

async function run() {
  if (!props.device?.id || loading.value) return
  loading.value = true
  try {
    result.value = await runCollectionDiagnostics({
      device_id: props.device.id,
      timeout_seconds: timeout.value,
    })
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '采集诊断失败')
  } finally {
    loading.value = false
  }
}

function detailText(key, item) {
  if (item.error) return item.error
  if (key === 'dns' && item.addresses?.length) return item.addresses.join('、')
  if (key === 'ssh_tcp') {
    if (item.credential_configured === false) return '未配置可用的 SSH 凭据'
    if (item.transport_status) return `传输状态：${item.transport_status}`
  }
  return item.code || '-'
}

function statusType(status) {
  return {
    success: 'success',
    failed: 'danger',
    skipped: 'info',
    not_configured: 'warning',
  }[status] || 'info'
}

function statusLabel(status) {
  return {
    success: '通过',
    failed: '失败',
    skipped: '跳过',
    not_configured: '未配置',
    unknown: '未知',
  }[status] || status || '未知'
}
</script>

<style scoped>
.diag-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.diag-label,
.diag-hint,
.diag-footer {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.diag-table {
  margin-top: 12px;
}
</style>