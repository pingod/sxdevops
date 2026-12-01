<template>
  <div class="pam-windows">
    <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
      <div class="workbench-toolbar-left">
        <el-input
          v-model="search"
          clearable
          placeholder="搜索主机名 / 管理地址"
          style="width: 260px"
          @keyup.enter="loadAssets"
        />
        <el-button type="primary" :loading="loading.assets" @click="loadAssets">查询</el-button>
        <el-button :loading="loading.assets" @click="loadAssets">刷新</el-button>
        <span class="pam-windows-hint">
          Windows 资产通过 WinRM 管理；服务启停使用资产已绑定凭据，需填写原因并二次确认。
        </span>
      </div>
    </div>

    <el-table v-loading="loading.assets" :data="assets.items" stripe>
      <el-table-column label="主机" min-width="220">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.hostname || row.id }}</span>
            <span class="netops-device-sub">{{ row.management_ip || '未配置管理地址' }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="platform" label="平台" width="130">
        <template #default="{ row }">{{ row.platform || row.asset_type || '-' }}</template>
      </el-table-column>
      <el-table-column label="WinRM" min-width="240">
        <template #default="{ row }">
          <el-tag v-if="row.winrm_enabled" type="success" size="small" effect="light">已启用</el-tag>
          <el-tag v-else type="info" size="small" effect="plain">未启用</el-tag>
          <span class="pam-windows-meta">
            :{{ row.winrm_port }} · {{ authModeLabel(row.winrm_auth_mode) }} · {{ tlsModeLabel(row.winrm_tls_mode) }}
          </span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'" effect="plain">
            {{ row.status || '-' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="250" fixed="right">
        <template #default="{ row }">
          <el-button
            link
            type="primary"
            :loading="testingId === row.id"
            :disabled="!row.winrm_enabled || !canOperate"
            @click="testAsset(row)"
          >
            测试连通性
          </el-button>
          <el-button link type="primary" :disabled="!row.winrm_enabled" @click="openSummary(row)">概览</el-button>
          <el-button link type="primary" :disabled="!row.winrm_enabled" @click="openServices(row)">服务</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="暂无启用 Windows 平台的资产" :image-size="80" />
      </template>
    </el-table>

    <el-dialog v-model="summaryDialog.visible" title="Windows 系统概览" width="640px" class="pam-windows-dialog">
      <div v-loading="summaryDialog.loading">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="主机">{{ summaryDialog.row?.hostname || '-' }}</el-descriptions-item>
          <el-descriptions-item label="操作系统">{{ summaryDialog.data.Caption || '-' }}</el-descriptions-item>
          <el-descriptions-item label="版本">{{ summaryDialog.data.Version || '-' }}</el-descriptions-item>
          <el-descriptions-item label="构建号">{{ summaryDialog.data.BuildNumber || '-' }}</el-descriptions-item>
          <el-descriptions-item label="最近启动">{{ formatTime(summaryDialog.data.LastBootUpTime) }}</el-descriptions-item>
          <el-descriptions-item label="内存">{{ formatBytes(summaryDialog.data.TotalPhysicalMemory) }}</el-descriptions-item>
          <el-descriptions-item label="逻辑处理器">{{ summaryDialog.data.NumberOfLogicalProcessors || '-' }}</el-descriptions-item>
          <el-descriptions-item label="磁盘总量">{{ formatBytes(summaryDialog.data.DiskBytesTotal) }}</el-descriptions-item>
        </el-descriptions>
      </div>
    </el-dialog>

    <el-dialog
      v-model="servicesDialog.visible"
      :title="`Windows 服务 · ${servicesDialog.row?.hostname || ''}`"
      width="880px"
      class="pam-windows-dialog"
    >
      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input
            v-model="servicesDialog.search"
            clearable
            placeholder="搜索服务名 / 显示名"
            style="width: 220px"
            @keyup.enter="resetServices"
          />
          <el-select v-model="servicesDialog.status" clearable placeholder="运行状态" style="width: 150px">
            <el-option v-for="item in serviceStatusOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-button type="primary" @click="resetServices">查询</el-button>
          <el-button @click="loadServices">刷新</el-button>
        </div>
      </div>
      <el-table v-loading="servicesDialog.loading" :data="servicesDialog.items" stripe max-height="460">
        <el-table-column label="服务" min-width="240">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.DisplayName || row.Name }}</span>
              <span class="netops-device-sub">{{ row.Name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="serviceStateType(row.State)" effect="plain">{{ row.State || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="StartMode" label="启动类型" width="110" />
        <el-table-column prop="StartName" label="运行账户" min-width="150" />
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button
              link
              type="primary"
              :disabled="!canOperate || row.State === 'Running'"
              @click="openServiceAction(row, 'start')"
            >
              启动
            </el-button>
            <el-button
              link
              type="danger"
              :disabled="!canOperate || row.State !== 'Running'"
              @click="openServiceAction(row, 'stop')"
            >
              停止
            </el-button>
            <el-button
              link
              type="warning"
              :disabled="!canOperate"
              @click="openServiceAction(row, 'restart')"
            >
              重启
            </el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无服务数据" :image-size="70" /></template>
      </el-table>
      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="servicesDialog.page"
          v-model:page-size="servicesDialog.page_size"
          :total="servicesDialog.total"
          :page-sizes="[20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="loadServices"
          @size-change="resetServices"
        />
      </div>
    </el-dialog>

    <el-dialog v-model="actionDialog.visible" :title="actionTitle" width="480px" append-to-body class="pam-windows-dialog">
      <div class="pam-windows-action">
        <div class="pam-windows-action-target">{{ actionDialog.service?.DisplayName || actionDialog.service?.Name }}</div>
        <div class="pam-windows-meta">{{ actionDialog.row?.hostname }} · 当前状态 {{ actionDialog.service?.State || '-' }}</div>
        <el-input
          v-model="actionDialog.reason"
          type="textarea"
          :rows="3"
          maxlength="500"
          show-word-limit
          placeholder="请填写变更原因（写入审计）"
        />
        <el-checkbox v-model="actionDialog.confirmed">
          我确认对该 Windows 服务执行{{ actionLabel(actionDialog.action) }}操作
        </el-checkbox>
      </div>
      <template #footer>
        <el-button @click="actionDialog.visible = false">取消</el-button>
        <el-button
          :type="actionDialog.action === 'stop' ? 'danger' : 'primary'"
          :loading="actionDialog.saving"
          :disabled="!actionDialog.reason.trim() || !actionDialog.confirmed"
          @click="submitServiceAction"
        >
          确认执行
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  getPamWindowsSummary,
  listPamWindowsAssets,
  listPamWindowsServices,
  runPamWindowsServiceAction,
  testPamWindowsAsset,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canOperate = computed(() => authStore.hasPermission('netops.pam.operate'))

const serviceStatusOptions = [
  { value: 'Running', label: 'Running' },
  { value: 'Stopped', label: 'Stopped' },
  { value: 'Paused', label: 'Paused' },
  { value: 'Start Pending', label: 'Start Pending' },
  { value: 'Stop Pending', label: 'Stop Pending' },
]

const search = ref('')
const loading = reactive({ assets: false })
const assets = reactive({ items: [], total: 0 })
const testingId = ref('')

const summaryDialog = reactive({ visible: false, loading: false, row: null, data: {} })
const servicesDialog = reactive({
  visible: false, loading: false, row: null,
  items: [], total: 0, page: 1, page_size: 20, search: '', status: '',
})
const actionDialog = reactive({
  visible: false, saving: false, row: null, service: null,
  action: '', reason: '', confirmed: false,
})

const actionTitle = computed(() => `${actionLabel(actionDialog.action)} Windows 服务`)

function actionLabel(action) {
  return { start: '启动', stop: '停止', restart: '重启' }[action] || action
}

function authModeLabel(mode) {
  return { ntlm: 'NTLM', basic: 'Basic' }[mode] || mode || '-'
}

function tlsModeLabel(mode) {
  return {
    verify_ca: '校验 CA',
    pin_fingerprint: '指纹固定',
    insecure_lab: '实验环境不校验',
  }[mode] || mode || '-'
}

function serviceStateType(state) {
  if (state === 'Running') return 'success'
  if (state === 'Stopped') return 'info'
  return 'warning'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function formatBytes(bytes) {
  const size = Number(bytes || 0)
  if (!size) return '-'
  if (size >= 1024 * 1024 * 1024) return `${(size / 1024 / 1024 / 1024).toFixed(1)} GB`
  if (size >= 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`
  if (size >= 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${size} B`
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

async function loadAssets() {
  loading.assets = true
  try {
    const params = {}
    if (search.value.trim()) params.search = search.value.trim()
    const data = await listPamWindowsAssets(params)
    assets.items = data?.items || []
    assets.total = data?.total || assets.items.length
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 Windows 资产失败'))
  } finally {
    loading.assets = false
  }
}

async function testAsset(row) {
  testingId.value = row.id
  try {
    const data = await testPamWindowsAsset(row.id)
    ElMessage.success(`连通成功：${data?.caption || ''} ${data?.version || ''}`.trim())
  } catch (error) {
    ElMessage.error(errorMessage(error, 'WinRM 连通性测试失败'))
  } finally {
    testingId.value = ''
  }
}

async function openSummary(row) {
  summaryDialog.visible = true
  summaryDialog.row = row
  summaryDialog.data = {}
  summaryDialog.loading = true
  try {
    const data = await getPamWindowsSummary(row.id)
    summaryDialog.data = data?.summary || {}
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载系统概览失败'))
  } finally {
    summaryDialog.loading = false
  }
}

function openServices(row) {
  servicesDialog.visible = true
  servicesDialog.row = row
  servicesDialog.items = []
  servicesDialog.total = 0
  servicesDialog.page = 1
  servicesDialog.search = ''
  servicesDialog.status = ''
  loadServices()
}

async function loadServices() {
  if (!servicesDialog.row) return
  servicesDialog.loading = true
  try {
    const params = {
      page: servicesDialog.page,
      page_size: servicesDialog.page_size,
    }
    if (servicesDialog.search.trim()) params.search = servicesDialog.search.trim()
    if (servicesDialog.status) params.status = servicesDialog.status
    const data = await listPamWindowsServices(servicesDialog.row.id, params)
    servicesDialog.items = data?.items || []
    servicesDialog.total = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 Windows 服务失败'))
  } finally {
    servicesDialog.loading = false
  }
}

function resetServices() {
  servicesDialog.page = 1
  loadServices()
}

function openServiceAction(service, action) {
  actionDialog.visible = true
  actionDialog.saving = false
  actionDialog.row = servicesDialog.row
  actionDialog.service = service
  actionDialog.action = action
  actionDialog.reason = ''
  actionDialog.confirmed = false
}

async function submitServiceAction() {
  actionDialog.saving = true
  try {
    const data = await runPamWindowsServiceAction(
      actionDialog.row.id,
      actionDialog.service.Name,
      { action: actionDialog.action, confirm: true, reason: actionDialog.reason.trim() },
    )
    const state = data?.after?.State || ''
    ElMessage.success(`${actionLabel(actionDialog.action)}已提交${state ? `，当前状态 ${state}` : ''}`)
    actionDialog.visible = false
    loadServices()
  } catch (error) {
    ElMessage.error(errorMessage(error, '服务操作失败'))
  } finally {
    actionDialog.saving = false
  }
}

onMounted(loadAssets)
</script>

<style>
.pam-windows-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.pam-windows-meta {
  margin-left: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.pam-windows-action {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.pam-windows-action-target {
  font-weight: 600;
}
.pam-windows .netops-device-cell,
.pam-windows-dialog .netops-device-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.pam-windows .netops-device-name,
.pam-windows-dialog .netops-device-name {
  font-weight: 600;
}
.pam-windows .netops-device-sub,
.pam-windows-dialog .netops-device-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.pam-windows-dialog .netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>