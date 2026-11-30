<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Coin /></el-icon></span>
          <h2>对象存储</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline" :class="status.status === 'ready' ? 'audit-card--success' : 'audit-card--warning'">
        <div class="stat-value">{{ status.status === 'ready' ? '就绪' : status.status === 'degraded' ? '降级' : '-' }}</div>
        <div class="stat-label">存储状态</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ status.counts.ready }}</div>
        <div class="stat-label">已就绪对象</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--warning': status.counts.pending > 0 }">
        <div class="stat-value">{{ status.counts.pending }}</div>
        <div class="stat-label">待上传</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--danger': status.counts.error > 0 }">
        <div class="stat-value">{{ status.counts.error }}</div>
        <div class="stat-label">错误对象</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">存储 Provider</span>
          <span class="toolbar-desc">状态来自配置备份用途的存储绑定；S3 凭据与 Provider 配置由引擎读取，页面不展示密钥。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.status" @click="loadStatus">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <el-descriptions v-loading="loading.status" :column="3" border size="small">
        <el-descriptions-item label="后端">
          <el-tag size="small" :type="status.backend === 's3' ? 'success' : 'info'">{{ status.backend || '-' }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="Provider">{{ status.provider || '-' }}</el-descriptions-item>
        <el-descriptions-item label="配置来源">{{ status.configuration_source || '-' }}</el-descriptions-item>
        <el-descriptions-item label="Endpoint">{{ status.endpoint || '-' }}</el-descriptions-item>
        <el-descriptions-item label="Bucket">{{ status.bucket || '-' }}</el-descriptions-item>
        <el-descriptions-item label="检查时间">{{ formatTime(status.checked_at) }}</el-descriptions-item>
        <el-descriptions-item label="健康信息" :span="3">
          <span>{{ status.health_message || '-' }}</span>
        </el-descriptions-item>
        <el-descriptions-item label="本地遗留对象" :span="3">
          待迁移 {{ status.counts.legacy }} 个，spool 文件 {{ status.counts.spool }} 个
        </el-descriptions-item>
      </el-descriptions>

      <div v-if="status.recent_errors.length" class="netops-storage-errors">
        <div class="netops-platform-section-head">
          <span class="title">最近存储错误</span>
        </div>
        <el-table :data="status.recent_errors" size="small">
          <el-table-column prop="kind" label="类型" width="90" />
          <el-table-column prop="id" label="对象" min-width="200" />
          <el-table-column prop="message" label="错误" min-width="260" />
          <el-table-column label="更新时间" min-width="160">
            <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
          </el-table-column>
        </el-table>
      </div>
    </div>

    <div v-if="canManage" class="workbench-card release-content-card netops-storage-browser">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">S3 对象浏览</span>
          <span class="toolbar-desc">仅支持 S3 兼容存储；只读取配置文件对象（.cfg / .cfg.gz / .cfg.enc）。</span>
        </div>
      </div>

      <el-alert
        v-if="status.backend !== 's3'"
        type="info"
        :closable="false"
        show-icon
        title="当前存储后端不是 S3，无法浏览对象；仅显示 Provider 状态。"
      />

      <template v-else>
        <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
          <div class="workbench-toolbar-left">
            <el-input v-model="browser.prefix" clearable placeholder="对象前缀，如 configs/" style="width: 280px" @keyup.enter="resetBrowse" />
            <el-select v-model="browser.pageSize" style="width: 120px">
              <el-option label="50 条" :value="50" />
              <el-option label="100 条" :value="100" />
              <el-option label="200 条" :value="200" />
            </el-select>
            <el-button type="primary" :loading="browser.loading" @click="resetBrowse">浏览</el-button>
            <el-button :disabled="!browser.history.length" @click="prevPage">上一页</el-button>
            <el-button :disabled="!browser.nextToken" @click="nextPage">下一页</el-button>
          </div>
        </div>

        <div v-if="browser.folders.length" class="netops-storage-folders">
          <el-tag
            v-for="folder in browser.folders"
            :key="folder"
            size="small"
            effect="plain"
            class="netops-storage-folder"
            @click="enterFolder(folder)"
          >{{ folder }}</el-tag>
        </div>

        <el-table v-loading="browser.loading" :data="browser.items" size="small" empty-text="当前前缀下没有对象">
          <el-table-column label="对象" min-width="320">
            <template #default="{ row }">
              <span class="netops-storage-key" :title="row.object_key">{{ row.object_key }}</span>
            </template>
          </el-table-column>
          <el-table-column label="大小" width="110">
            <template #default="{ row }">{{ formatSize(row.size) }}</template>
          </el-table-column>
          <el-table-column label="更新时间" min-width="170">
            <template #default="{ row }">{{ formatTime(row.last_modified) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="150" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="viewObject(row)">查看</el-button>
              <el-button link type="primary" size="small" @click="downloadObject(row)">下载</el-button>
            </template>
          </el-table-column>
        </el-table>

        <div v-if="browser.truncated" class="netops-storage-more">当前页已截断，可继续翻页或缩小前缀。</div>
      </template>
    </div>

    <el-dialog v-model="contentDialog.visible" :title="contentDialog.title" width="72%">
      <div v-loading="contentDialog.loading">
        <pre class="netops-storage-content">{{ contentDialog.content }}</pre>
      </div>
      <template #footer>
        <el-button @click="contentDialog.visible = false">关闭</el-button>
        <el-button :disabled="!contentDialog.content" @click="copyContent">复制</el-button>
        <el-button type="primary" :disabled="!contentDialog.content" @click="downloadContent">下载</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive } from 'vue'
import { ElMessage } from 'element-plus'
import { Coin, RefreshRight } from '@element-plus/icons-vue'
import {
  getStorageObjectContent,
  getStorageStatus,
  listStorageObjects,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.storage.manage'))

const loading = reactive({ status: false })
const status = reactive({
  backend: '',
  provider: '',
  endpoint: '',
  bucket: '',
  status: '',
  health_message: '',
  configuration_source: '',
  effective_default_id: '',
  checked_at: '',
  counts: { ready: 0, pending: 0, error: 0, legacy: 0, spool: 0 },
  recent_errors: [],
})
const browser = reactive({
  prefix: '',
  pageSize: 100,
  items: [],
  folders: [],
  nextToken: '',
  history: [],
  truncated: false,
  loading: false,
})
const contentDialog = reactive({
  visible: false,
  loading: false,
  title: '配置文件',
  filename: 'config_snapshot.cfg',
  content: '',
})

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function formatSize(value) {
  const size = Number(value || 0)
  if (size >= 1024 * 1024 * 1024) return `${(size / 1024 / 1024 / 1024).toFixed(2)} GB`
  if (size >= 1024 * 1024) return `${(size / 1024 / 1024).toFixed(2)} MB`
  if (size >= 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${size} B`
}

async function loadStatus() {
  loading.status = true
  try {
    const data = await getStorageStatus()
    Object.assign(status, {
      backend: data?.backend || '',
      provider: data?.provider || '',
      endpoint: data?.endpoint || '',
      bucket: data?.bucket || '',
      status: data?.status || '',
      health_message: data?.health_message || '',
      configuration_source: data?.configuration_source || '',
      effective_default_id: data?.effective_default_id || '',
      checked_at: data?.checked_at || '',
      counts: { ready: 0, pending: 0, error: 0, legacy: 0, spool: 0, ...(data?.counts || {}) },
      recent_errors: Array.isArray(data?.recent_errors) ? data.recent_errors : [],
    })
    if (canManage.value && status.backend === 's3') await loadObjects('')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.status = false
  }
}

async function loadObjects(token) {
  browser.loading = true
  try {
    const params = {
      prefix: browser.prefix.trim(),
      delimiter: '/',
      page_size: browser.pageSize,
    }
    if (token) params.continuation_token = token
    const data = await listStorageObjects(params)
    browser.items = Array.isArray(data?.items) ? data.items : []
    browser.folders = Array.isArray(data?.folders) ? data.folders : []
    browser.nextToken = data?.next_continuation_token || ''
    browser.truncated = Boolean(data?.is_truncated)
  } catch (error) {
    browser.items = []
    browser.folders = []
    browser.nextToken = ''
    browser.truncated = false
  } finally {
    browser.loading = false
  }
}

function resetBrowse() {
  browser.history = []
  loadObjects('')
}
function nextPage() {
  if (!browser.nextToken) return
  browser.history.push(browser.nextToken)
  loadObjects(browser.nextToken)
}
function prevPage() {
  browser.history.pop()
  const token = browser.history[browser.history.length - 1] || ''
  loadObjects(token)
}
function enterFolder(folder) {
  browser.prefix = folder
  resetBrowse()
}

async function fetchContent(row) {
  const params = { object_key: row.object_key }
  if (status.effective_default_id) params.provider_id = status.effective_default_id
  return getStorageObjectContent(params)
}

async function viewObject(row) {
  contentDialog.visible = true
  contentDialog.loading = true
  contentDialog.title = row.object_key
  contentDialog.filename = String(row.object_key.split('/').pop() || 'config_snapshot.cfg')
  contentDialog.content = ''
  try {
    contentDialog.content = await fetchContent(row)
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    contentDialog.loading = false
  }
}

async function downloadObject(row) {
  try {
    const content = await fetchContent(row)
    saveText(content, String(row.object_key.split('/').pop() || 'config_snapshot.cfg'))
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}
function downloadContent() {
  saveText(contentDialog.content, contentDialog.filename)
}
function saveText(content, filename) {
  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}
async function copyContent() {
  try {
    await navigator.clipboard.writeText(contentDialog.content)
    ElMessage.success('已复制')
  } catch (error) {
    ElMessage.warning('浏览器不允许复制，请手动选择文本')
  }
}

onMounted(loadStatus)
</script>

<style scoped>
.netops-storage-errors,
.netops-storage-browser {
  margin-top: 16px;
}

.netops-storage-key {
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  word-break: break-all;
}

.netops-storage-folders {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}

.netops-storage-folder {
  cursor: pointer;
}

.netops-storage-more {
  margin-top: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-storage-content {
  max-height: 56vh;
  overflow: auto;
  margin: 0;
  padding: 12px 14px;
  background: var(--el-fill-color-lighter);
  border-radius: 8px;
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
}
</style>