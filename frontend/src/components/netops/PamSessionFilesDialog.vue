<template>
  <el-dialog
    :model-value="modelValue"
    :title="title || '会话文件传输'"
    width="78%"
    top="6vh"
    destroy-on-close
    @update:model-value="emit('update:modelValue', $event)"
    @closed="reset"
  >
    <div class="pam-files-toolbar">
      <el-button size="small" @click="goUp">上级目录</el-button>
      <el-input v-model="path" size="small" placeholder="/" style="width: 320px" @keyup.enter="loadFiles">
        <template #prepend>路径</template>
      </el-input>
      <el-button size="small" type="primary" :loading="loading" @click="loadFiles">浏览</el-button>
      <el-input v-model="mfaCode" size="small" maxlength="6" placeholder="敏感文件 MFA 动态码" style="width: 200px" />
      <el-button size="small" :loading="uploading" @click="pickFile">上传文件</el-button>
      <input ref="fileInput" type="file" class="pam-files-hidden" @change="onFileChange" />
    </div>

    <el-table v-loading="loading" :data="files" stripe size="small" max-height="360">
      <el-table-column label="名称" min-width="260">
        <template #default="{ row }">
          <el-button v-if="row.is_dir" link type="primary" size="small" @click="openDir(row)">{{ row.name }}/</el-button>
          <span v-else>{{ row.name }}</span>
        </template>
      </el-table-column>
      <el-table-column label="大小" width="110">
        <template #default="{ row }">{{ row.is_dir ? '-' : formatSize(row.size) }}</template>
      </el-table-column>
      <el-table-column prop="modified_at" label="修改时间" min-width="170" />
      <el-table-column label="操作" width="110" fixed="right">
        <template #default="{ row }">
          <el-button v-if="!row.is_dir" link type="primary" size="small" :loading="downloading === row.path" @click="download(row)">下载</el-button>
          <span v-else class="pam-files-sub">目录</span>
        </template>
      </el-table-column>
      <template #empty><el-empty description="目录为空或无可读文件" :image-size="70" /></template>
    </el-table>
    <div class="pam-files-hint">
      下载上限 20 MB、上传上限 10 MB；配置文件与固件等敏感文件需要 MFA 动态码，全部传输写入审计。
    </div>

    <div class="pam-files-section-title">传输审计</div>
    <el-table v-loading="transferLoading" :data="transfers" stripe size="small" max-height="220">
      <el-table-column label="方向" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="row.direction === 'UPLOAD' ? 'warning' : 'info'">{{ row.direction === 'UPLOAD' ? '上传' : '下载' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="file_name_safe" label="文件" min-width="200" />
      <el-table-column label="大小" width="100">
        <template #default="{ row }">{{ formatSize(row.size_bytes) }}</template>
      </el-table-column>
      <el-table-column label="策略" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="row.policy_decision === 'ALLOW' ? 'success' : 'danger'">{{ row.policy_decision }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="actor_id" label="操作人" width="120" />
      <el-table-column prop="created_at" label="时间" min-width="170" />
      <template #empty><el-empty description="暂无传输记录" :image-size="60" /></template>
    </el-table>
  </el-dialog>
</template>

<script setup>
import { nextTick, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  downloadPamSessionFile,
  listPamSessionFiles,
  listPamSessionTransfers,
  uploadPamSessionFile,
} from '@/api/modules/netops'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  sessionId: { type: String, default: '' },
  title: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])

const path = ref('/')
const files = ref([])
const transfers = ref([])
const loading = ref(false)
const transferLoading = ref(false)
const downloading = ref('')
const uploading = ref(false)
const mfaCode = ref('')
const fileInput = ref(null)

function formatSize(bytes) {
  const size = Number(bytes || 0)
  if (!size) return '0 B'
  if (size >= 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`
  if (size >= 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${size} B`
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

async function loadFiles() {
  if (!props.sessionId) return
  loading.value = true
  try {
    const data = await listPamSessionFiles(props.sessionId, { path: path.value || '/' })
    files.value = data?.items || []
    path.value = data?.path || path.value
    if (data?.truncated) ElMessage.warning('目录条目超过 500 个，仅显示前 500 项')
  } catch (error) {
    files.value = []
    ElMessage.error(errorMessage(error, '加载目录失败'))
  } finally {
    loading.value = false
  }
}

async function loadTransfers() {
  if (!props.sessionId) return
  transferLoading.value = true
  try {
    const data = await listPamSessionTransfers(props.sessionId)
    transfers.value = data?.items || []
  } catch {
    transfers.value = []
  } finally {
    transferLoading.value = false
  }
}

function goUp() {
  const current = path.value || '/'
  if (current === '/') return
  const parts = current.split('/').filter(Boolean)
  parts.pop()
  path.value = parts.length ? `/${parts.join('/')}` : '/'
  loadFiles()
}

function openDir(row) {
  path.value = row.path
  loadFiles()
}

async function download(row) {
  downloading.value = row.path
  try {
    const blob = await downloadPamSessionFile(props.sessionId, {
      path: row.path,
      mfa_code: mfaCode.value.trim() || undefined,
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = row.name
    link.click()
    URL.revokeObjectURL(url)
    ElMessage.success('下载已开始，传输已记录审计')
    await loadTransfers()
  } catch (error) {
    ElMessage.error(errorMessage(error, '下载失败；敏感文件请填写 MFA 动态码'))
  } finally {
    downloading.value = ''
  }
}

function pickFile() {
  fileInput.value?.click()
}

async function onFileChange(event) {
  const file = event?.target?.files?.[0]
  event.target.value = ''
  if (!file) return
  uploading.value = true
  try {
    const form = new FormData()
    form.append('path', path.value || '/')
    form.append('file', file)
    if (mfaCode.value.trim()) form.append('mfa_code', mfaCode.value.trim())
    await uploadPamSessionFile(props.sessionId, form)
    ElMessage.success('文件已上传，传输已记录审计')
    await Promise.all([loadFiles(), loadTransfers()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '上传失败；敏感文件请填写 MFA 动态码'))
  } finally {
    uploading.value = false
  }
}

function reset() {
  path.value = '/'
  files.value = []
  transfers.value = []
  mfaCode.value = ''
  downloading.value = ''
  uploading.value = false
}

watch(
  () => props.modelValue,
  async (visible) => {
    if (!visible) return
    await nextTick()
    await Promise.all([loadFiles(), loadTransfers()])
  },
)
</script>

<style scoped>
.pam-files-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.pam-files-hidden {
  display: none;
}
.pam-files-hint {
  margin-top: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.pam-files-section-title {
  margin: 16px 0 8px;
  font-weight: 600;
}
.pam-files-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>
