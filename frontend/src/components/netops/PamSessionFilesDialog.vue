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
      <el-button size="small" :loading="uploading" @click="pickDirectory">上传目录</el-button>
      <input ref="fileInput" type="file" class="pam-files-hidden" @change="onFileChange" />
      <input ref="dirInput" type="file" webkitdirectory multiple class="pam-files-hidden" @change="onDirectoryChange" />
    </div>
    <div v-if="uploading || uploadProgress.total" class="pam-files-upload">
      <el-progress
        :percentage="uploadProgress.percent"
        :status="uploadProgress.failed ? 'warning' : undefined"
        :stroke-width="8"
        style="flex: 1"
      />
      <span class="pam-files-sub">
        {{ uploadProgress.done }}/{{ uploadProgress.total }}
        <template v-if="uploadProgress.current">· {{ uploadProgress.current }}</template>
        <template v-if="uploadProgress.failed">· 失败 {{ uploadProgress.failed }}</template>
      </span>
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
      下载上限 20 MB、上传上限 10 MB；大文件按 5 MB 分片上传并支持断点续传，目录一次最多 200 个文件。配置文件与固件等敏感文件需要 MFA 动态码，全部传输写入审计。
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
  initPamSessionUpload,
  listPamSessionFiles,
  listPamSessionTransfers,
  uploadPamSessionChunk,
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
const dirInput = ref(null)
const uploadProgress = ref({ total: 0, done: 0, failed: 0, percent: 0, current: '' })
const MAX_DIRECTORY_UPLOAD_FILES = 200
const DEFAULT_CHUNK_SIZE = 5 * 1024 * 1024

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

function pickDirectory() {
  dirInput.value?.click()
}

function joinRemote(base, relative) {
  const segments = [base || '/', relative || '']
    .join('/')
    .split('/')
    .filter(Boolean)
  return `/${segments.join('/')}`
}

function remoteDirFor(file) {
  const relative = String(file.webkitRelativePath || '')
  const slash = relative.lastIndexOf('/')
  if (slash < 0) return path.value || '/'
  return joinRemote(path.value, relative.slice(0, slash))
}

async function fileSha256(file) {
  if (!globalThis.crypto?.subtle) return ''
  const buffer = await file.arrayBuffer()
  const digest = await crypto.subtle.digest('SHA-256', buffer)
  return Array.from(new Uint8Array(digest))
    .map((byte) => byte.toString(16).padStart(2, '0'))
    .join('')
}

async function uploadOne(file, remoteDir) {
  const initForm = new FormData()
  initForm.append('path', remoteDir)
  initForm.append('filename', file.name)
  initForm.append('size', String(file.size))
  if (mfaCode.value.trim()) initForm.append('mfa_code', mfaCode.value.trim())
  const init = await initPamSessionUpload(props.sessionId, initForm)
  const uploadId = init?.upload_id
  const token = init?.token
  if (!uploadId || !token) throw new Error('上传会话创建失败')
  const chunkSize = Number(init?.chunk_size) || DEFAULT_CHUNK_SIZE
  const total = Number(init?.total_size) || file.size
  let offset = Number(init?.offset || 0)
  const digest = await fileSha256(file)
  while (offset < total) {
    const end = Math.min(offset + chunkSize, total)
    const form = new FormData()
    form.append('upload_id', uploadId)
    form.append('token', token)
    form.append('offset', String(offset))
    form.append('file', file.slice(offset, end), file.name)
    if (end >= total && digest) form.append('sha256', digest)
    const result = await uploadPamSessionChunk(props.sessionId, form)
    offset = Number(result?.offset ?? end)
    uploadProgress.value.percent = total ? Math.round((offset / total) * 100) : 100
    uploadProgress.value.current = `${file.name} ${formatSize(offset)}/${formatSize(total)}`
  }
}

async function uploadQueue(list) {
  if (!list.length) return
  uploading.value = true
  uploadProgress.value = {
    total: list.length,
    done: 0,
    failed: 0,
    percent: 0,
    current: list[0].name,
  }
  let firstError = ''
  try {
    for (const file of list) {
      uploadProgress.value.current = file.name
      uploadProgress.value.percent = 0
      try {
        await uploadOne(file, remoteDirFor(file))
        uploadProgress.value.done += 1
      } catch (error) {
        uploadProgress.value.failed += 1
        if (!firstError) firstError = `${file.name}：${errorMessage(error, '上传失败')}`
      }
    }
  } finally {
    uploading.value = false
  }
  await Promise.all([loadFiles(), loadTransfers()])
  if (uploadProgress.value.failed) {
    ElMessage.error(`${uploadProgress.value.failed} 个文件上传失败。${firstError}`)
  } else {
    ElMessage.success(`已上传 ${uploadProgress.value.done} 个文件，传输已记录审计`)
  }
}

async function onFileChange(event) {
  const file = event?.target?.files?.[0]
  event.target.value = ''
  if (!file) return
  await uploadQueue([file])
}

async function onDirectoryChange(event) {
  const list = Array.from(event?.target?.files || [])
  event.target.value = ''
  if (!list.length) return
  if (list.length > MAX_DIRECTORY_UPLOAD_FILES) {
    ElMessage.warning(`目录一次最多上传 ${MAX_DIRECTORY_UPLOAD_FILES} 个文件，请分批选择`)
    return
  }
  await uploadQueue(list)
}

function reset() {
  path.value = '/'
  files.value = []
  transfers.value = []
  mfaCode.value = ''
  downloading.value = ''
  uploading.value = false
  uploadProgress.value = { total: 0, done: 0, failed: 0, percent: 0, current: '' }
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
.pam-files-upload {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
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
