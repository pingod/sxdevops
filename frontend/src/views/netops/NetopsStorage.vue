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

    <div v-if="canManage" class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">Provider 配置</span>
          <span class="toolbar-desc">S3 凭据加密保存，接口只返回掩码；被对象引用的 Provider 不能修改连接参数或删除。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="providers.loading" @click="loadProviders">刷新</el-button>
          <el-button type="primary" @click="openProviderDialog()">新建 Provider</el-button>
        </div>
      </div>
      <el-table v-loading="providers.loading" :data="providers.items" size="small" empty-text="尚未配置数据库存储 Provider">
        <el-table-column label="名称" min-width="180">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">
                {{ row.name }}
                <el-tag v-if="row.is_default" size="small" type="success">默认</el-tag>
              </span>
              <span class="netops-device-sub">{{ row.id === 'environment' ? '环境变量内置' : row.id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="Endpoint / Bucket" min-width="240">
          <template #default="{ row }">
            <span>{{ row.endpoint_url }}</span>
            <span class="netops-device-sub">{{ row.bucket }} · {{ row.region }}</span>
          </template>
        </el-table-column>
        <el-table-column label="凭据" width="160">
          <template #default="{ row }">
            <span>{{ row.access_key_id_masked || '未配置' }}</span>
            <span class="netops-device-sub">{{ row.has_secret_key ? 'Secret 已保存' : '无 Secret' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="来源" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.source === 'environment' ? 'info' : 'primary'">
              {{ row.source === 'environment' ? '环境' : '数据库' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :loading="providers.testingId === row.id" @click="testProvider(row)">测试</el-button>
            <el-button v-if="row.source !== 'environment'" link type="primary" size="small" @click="openProviderDialog(row)">编辑</el-button>
            <el-button v-if="row.source !== 'environment'" link type="danger" size="small" @click="removeProvider(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div v-if="canManage" class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">用途路由</span>
          <span class="toolbar-desc">配置备份与 PAM 录像分别选择默认、环境或指定 Provider；前缀必须是安全的相对路径。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="usages.loading" @click="loadUsages">刷新</el-button>
        </div>
      </div>
      <el-table v-loading="usages.loading" :data="usages.items" size="small" empty-text="没有可用的用途绑定">
        <el-table-column label="用途" width="150">
          <template #default="{ row }">{{ row.label || row.purpose }}</template>
        </el-table-column>
        <el-table-column label="路由" width="130">
          <template #default="{ row }">
            <el-tag size="small" :type="row.provider_mode === 'profile' ? 'primary' : 'info'">
              {{ modeLabel(row.provider_mode) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="生效 Provider" min-width="200">
          <template #default="{ row }">
            <span>{{ row.effective_provider_name || '-' }}</span>
            <span class="netops-device-sub">{{ row.effective_endpoint_url || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="Bucket / 前缀" min-width="200">
          <template #default="{ row }">
            <span>{{ row.effective_bucket || '-' }}</span>
            <span class="netops-device-sub">{{ row.key_prefix || '（根目录）' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openUsageDialog(row)">编辑</el-button>
            <el-button link type="primary" size="small" :loading="usages.testingPurpose === row.purpose" @click="testUsage(row)">测试</el-button>
          </template>
        </el-table-column>
      </el-table>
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
            <el-input v-model="browser.prefix" clearable placeholder="对象前缀，如 configs/" style="width: 240px" @keyup.enter="resetBrowse" />
            <el-select v-model="browser.providerId" clearable placeholder="默认 Provider" style="width: 190px" @change="resetBrowse">
              <el-option v-for="item in providers.items" :key="item.id" :label="item.name" :value="item.id" />
            </el-select>
            <el-select v-model="browser.pageSize" style="width: 110px">
              <el-option label="50 条" :value="50" />
              <el-option label="100 条" :value="100" />
              <el-option label="200 条" :value="200" />
            </el-select>
            <el-button type="primary" :loading="browser.loading" @click="resetBrowse">浏览</el-button>
            <el-button :disabled="!browser.history.length" @click="prevPage">上一页</el-button>
            <el-button :disabled="!browser.nextToken" @click="nextPage">下一页</el-button>
            <el-button @click="openUploadDialog">上传对象</el-button>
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
          <el-table-column label="操作" width="190" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="viewObject(row)">查看</el-button>
              <el-button link type="primary" size="small" @click="downloadObject(row)">下载</el-button>
              <el-button link type="danger" size="small" @click="removeObject(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>

        <div v-if="browser.truncated" class="netops-storage-more">当前页已截断，可继续翻页或缩小前缀。</div>
      </template>
    </div>

    <el-dialog v-model="usageDialog.visible" :title="`用途路由 · ${usageDialog.label || usageDialog.purpose}`" width="520px">
      <el-form label-width="120px">
        <el-form-item label="路由模式">
          <el-radio-group v-model="usageDialog.providerMode">
            <el-radio value="default">跟随默认 Provider</el-radio>
            <el-radio value="environment">环境变量 Provider</el-radio>
            <el-radio value="profile">指定 Provider</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="usageDialog.providerMode === 'profile'" label="Provider" required>
          <el-select v-model="usageDialog.providerId" style="width: 100%" placeholder="选择数据库 Provider">
            <el-option
              v-for="item in databaseProviders"
              :key="item.id"
              :label="item.name"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="Bucket 覆盖">
          <el-input v-model="usageDialog.bucketOverride" maxlength="255" placeholder="可选；留空使用 Provider 的 Bucket" />
        </el-form-item>
        <el-form-item label="对象前缀">
          <el-input v-model="usageDialog.keyPrefix" maxlength="512" placeholder="可选，如 configs/prod" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="usageDialog.visible = false">取消</el-button>
        <el-button :loading="usageDialog.testing" @click="testUsageDraft">测试</el-button>
        <el-button type="primary" :loading="usageDialog.saving" @click="saveUsage">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="providerDialog.visible" :title="providerDialog.id ? '编辑存储 Provider' : '新建存储 Provider'" width="620px">
      <el-form label-width="120px">
        <el-form-item label="名称" required>
          <el-input v-model="providerDialog.name" maxlength="128" placeholder="例如 prod-minio" />
        </el-form-item>
        <el-form-item label="Endpoint" required>
          <el-input v-model="providerDialog.endpointUrl" maxlength="2048" placeholder="https://s3.example.com" />
        </el-form-item>
        <el-form-item label="Bucket" required>
          <el-input v-model="providerDialog.bucket" maxlength="255" placeholder="netops-backup" />
        </el-form-item>
        <el-form-item label="Region">
          <el-input v-model="providerDialog.region" maxlength="128" placeholder="us-east-1" />
        </el-form-item>
        <el-form-item label="Access Key">
          <el-input v-model="providerDialog.accessKey" maxlength="512" autocomplete="off" :placeholder="providerDialog.id ? '留空保持原凭据' : '必填'" />
        </el-form-item>
        <el-form-item label="Secret Key">
          <el-input v-model="providerDialog.secretKey" type="password" show-password autocomplete="new-password" :placeholder="providerDialog.id ? '留空保持原凭据' : '必填'" />
        </el-form-item>
        <el-form-item label="选项">
          <el-checkbox v-model="providerDialog.forcePathStyle">Path-style 访问</el-checkbox>
          <el-checkbox v-model="providerDialog.verifyTls">校验 TLS</el-checkbox>
          <el-checkbox v-model="providerDialog.isDefault">设为默认</el-checkbox>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="providerDialog.notes" type="textarea" :rows="2" maxlength="2000" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="providerDialog.visible = false">取消</el-button>
        <el-button :loading="providerDialog.testing" @click="testProviderDraft">测试连接</el-button>
        <el-button type="primary" :loading="providerDialog.saving" @click="saveProvider">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="uploadDialog.visible" title="上传对象" width="520px">
      <el-form label-width="90px">
        <el-form-item label="Provider">
          <el-select v-model="uploadDialog.providerId" clearable placeholder="默认 Provider" style="width: 100%">
            <el-option v-for="item in providers.items" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="文件">
          <el-upload
            ref="uploadRef"
            :auto-upload="false"
            :limit="1"
            :on-change="onUploadChange"
            :on-remove="onUploadRemove"
          >
            <el-button>选择文件</el-button>
            <template #tip>
              <div class="el-upload__tip">对象键取文件名；同名对象会被覆盖，单文件不超过 100 MB。</div>
            </template>
          </el-upload>
        </el-form-item>
        <el-form-item label="前缀">
          <el-input v-model="uploadDialog.prefix" clearable placeholder="可选；当前为浏览器前缀" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uploadDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="uploadDialog.uploading" :disabled="!uploadDialog.file" @click="submitUpload">上传</el-button>
      </template>
    </el-dialog>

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
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Coin, RefreshRight } from '@element-plus/icons-vue'
import {
  createStorageProvider,
  deleteStorageObject,
  deleteStorageProvider,
  getStorageObjectContent,
  getStorageStatus,
  listStorageObjects,
  listStorageProviders,
  listStorageUsages,
  testSavedStorageProvider,
  testStorageProvider,
  testStorageUsage,
  updateStorageProvider,
  updateStorageUsage,
  uploadStorageObject,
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
  providerId: '',
  pageSize: 100,
  items: [],
  folders: [],
  nextToken: '',
  history: [],
  truncated: false,
  loading: false,
})
const providers = reactive({ items: [], loading: false, testingId: '' })
const providerDialog = reactive({
  visible: false,
  saving: false,
  testing: false,
  id: '',
  name: '',
  endpointUrl: '',
  bucket: '',
  region: 'us-east-1',
  accessKey: '',
  secretKey: '',
  forcePathStyle: true,
  verifyTls: true,
  isDefault: false,
  notes: '',
})
const uploadDialog = reactive({
  visible: false,
  uploading: false,
  providerId: '',
  prefix: '',
  file: null,
})
const usages = reactive({ items: [], loading: false, testingPurpose: '' })
const usageDialog = reactive({
  visible: false,
  saving: false,
  testing: false,
  purpose: '',
  label: '',
  providerMode: 'default',
  providerId: '',
  bucketOverride: '',
  keyPrefix: '',
})
const databaseProviders = computed(() => providers.items.filter((item) => item.source !== 'environment'))
const uploadRef = ref(null)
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

async function loadProviders() {
  if (!canManage.value) return
  providers.loading = true
  try {
    const data = await listStorageProviders()
    providers.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    providers.items = []
  } finally {
    providers.loading = false
  }
}

function modeLabel(value) {
  return { default: '跟随默认', environment: '环境变量', profile: '指定 Provider' }[value] || value || '-'
}

async function loadUsages() {
  if (!canManage.value) return
  usages.loading = true
  try {
    const data = await listStorageUsages()
    usages.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    usages.items = []
  } finally {
    usages.loading = false
  }
}

function openUsageDialog(row) {
  Object.assign(usageDialog, {
    visible: true,
    saving: false,
    testing: false,
    purpose: row.purpose,
    label: row.label || row.purpose,
    providerMode: row.provider_mode || 'default',
    providerId: row.provider_id || '',
    bucketOverride: row.bucket_override || '',
    keyPrefix: row.key_prefix || '',
  })
  loadProviders()
}

function usagePayload() {
  return {
    provider_mode: usageDialog.providerMode,
    provider_id: usageDialog.providerMode === 'profile' ? usageDialog.providerId : undefined,
    bucket_override: usageDialog.bucketOverride.trim() || undefined,
    key_prefix: usageDialog.keyPrefix.trim(),
  }
}

async function testUsageDraft() {
  usageDialog.testing = true
  try {
    const result = await testStorageUsage(usageDialog.purpose, usagePayload())
    if (result?.ok) ElMessage.success(result.message || '存储检查通过')
    else ElMessage.warning(result?.message || '存储检查未通过')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    usageDialog.testing = false
  }
}

async function testUsage(row) {
  usages.testingPurpose = row.purpose
  try {
    const result = await testStorageUsage(row.purpose, {
      provider_mode: row.provider_mode,
      provider_id: row.provider_id || undefined,
      bucket_override: row.bucket_override || undefined,
      key_prefix: row.key_prefix || '',
    })
    if (result?.ok) ElMessage.success(result.message || '存储检查通过')
    else ElMessage.warning(result?.message || '存储检查未通过')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    usages.testingPurpose = ''
  }
}

async function saveUsage() {
  if (usageDialog.providerMode === 'profile' && !usageDialog.providerId) {
    ElMessage.warning('请选择 Provider')
    return
  }
  usageDialog.saving = true
  try {
    await updateStorageUsage(usageDialog.purpose, usagePayload())
    usageDialog.visible = false
    ElMessage.success('用途路由已保存')
    await loadUsages()
    await loadStatus()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    usageDialog.saving = false
  }
}

function providerPayload() {
  const payload = {
    name: providerDialog.name.trim(),
    backend: 's3',
    endpoint_url: providerDialog.endpointUrl.trim(),
    bucket: providerDialog.bucket.trim(),
    region: providerDialog.region.trim() || 'us-east-1',
    force_path_style: providerDialog.forcePathStyle,
    verify_tls: providerDialog.verifyTls,
    is_default: providerDialog.isDefault,
    notes: providerDialog.notes.trim(),
  }
  if (providerDialog.accessKey.trim()) payload.access_key_id = providerDialog.accessKey.trim()
  if (providerDialog.secretKey.trim()) payload.secret_access_key = providerDialog.secretKey.trim()
  return payload
}

function openProviderDialog(row = null) {
  Object.assign(providerDialog, {
    visible: true,
    saving: false,
    testing: false,
    id: row?.id || '',
    name: row?.name || '',
    endpointUrl: row?.endpoint_url || '',
    bucket: row?.bucket || '',
    region: row?.region || 'us-east-1',
    accessKey: '',
    secretKey: '',
    forcePathStyle: row ? Boolean(row.force_path_style) : true,
    verifyTls: row ? Boolean(row.verify_tls) : true,
    isDefault: row ? Boolean(row.is_default) : false,
    notes: row?.notes || '',
  })
}

async function testProviderDraft() {
  const payload = providerPayload()
  if (!payload.name || !payload.endpoint_url || !payload.bucket) {
    ElMessage.warning('请先填写名称、Endpoint 与 Bucket')
    return
  }
  providerDialog.testing = true
  try {
    const result = providerDialog.id && !payload.access_key_id && !payload.secret_access_key
      ? await testSavedStorageProvider(providerDialog.id)
      : await testStorageProvider(payload)
    if (result?.ok) ElMessage.success(result.message || '连接正常')
    else ElMessage.warning(result?.message || '连接不可用')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    providerDialog.testing = false
  }
}

async function saveProvider() {
  const payload = providerPayload()
  if (!payload.name || !payload.endpoint_url || !payload.bucket) {
    ElMessage.warning('请填写名称、Endpoint 与 Bucket')
    return
  }
  if (!providerDialog.id && (!payload.access_key_id || !payload.secret_access_key)) {
    ElMessage.warning('新建 Provider 必须填写 Access Key 与 Secret Key')
    return
  }
  providerDialog.saving = true
  try {
    if (providerDialog.id) await updateStorageProvider(providerDialog.id, payload)
    else await createStorageProvider(payload)
    providerDialog.visible = false
    ElMessage.success('存储 Provider 已保存')
    await Promise.all([loadProviders(), loadStatus()])
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    providerDialog.saving = false
  }
}

async function testProvider(row) {
  providers.testingId = row.id
  try {
    const result = await testSavedStorageProvider(row.id)
    if (result?.ok) ElMessage.success(result.message || '连接正常')
    else ElMessage.warning(result?.message || '连接不可用')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    providers.testingId = ''
  }
}

async function removeProvider(row) {
  try {
    await ElMessageBox.confirm(`确定删除存储 Provider「${row.name}」？`, '删除 Provider', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await deleteStorageProvider(row.id)
    ElMessage.success('已删除')
    await Promise.all([loadProviders(), loadStatus()])
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function openUploadDialog() {
  uploadDialog.visible = true
  uploadDialog.uploading = false
  uploadDialog.providerId = browser.providerId
  uploadDialog.prefix = browser.prefix
  uploadDialog.file = null
  if (uploadRef.value) uploadRef.value.clearFiles()
}

function onUploadChange(file) {
  uploadDialog.file = file?.raw || null
}

function onUploadRemove() {
  uploadDialog.file = null
}

async function submitUpload() {
  if (!uploadDialog.file) {
    ElMessage.warning('请选择要上传的文件')
    return
  }
  const form = new FormData()
  form.append('file', uploadDialog.file)
  if (uploadDialog.providerId) form.append('provider_id', uploadDialog.providerId)
  const prefix = uploadDialog.prefix.trim().replace(/\/+$/, '')
  if (prefix) form.append('object_key', `${prefix}/${uploadDialog.file.name}`)
  uploadDialog.uploading = true
  try {
    const result = await uploadStorageObject(form)
    ElMessage.success(result?.overwritten ? '上传完成，已覆盖同名对象' : '上传完成')
    uploadDialog.visible = false
    resetBrowse()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    uploadDialog.uploading = false
  }
}

async function removeObject(row) {
  try {
    await ElMessageBox.confirm(`确定删除对象 ${row.object_key}？此操作不可恢复。`, '删除对象', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await deleteStorageObject({
      provider_id: browser.providerId || undefined,
      object_key: row.object_key,
    })
    ElMessage.success('对象已删除')
    loadObjects('')
  } catch (error) {
    // 错误提示由请求层统一处理
  }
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
    if (browser.providerId) params.provider_id = browser.providerId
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
  const providerId = browser.providerId || status.effective_default_id
  if (providerId) params.provider_id = providerId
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

onMounted(async () => {
  if (canManage.value) await Promise.all([loadProviders(), loadUsages()])
  await loadStatus()
})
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