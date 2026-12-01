<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Connection /></el-icon></span>
          <h2>CMDB 台账映射</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.cmdb_total || 0 }}</div>
        <div class="stat-label">CMDB 台账</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ summary.mapped_total || 0 }}</div>
        <div class="stat-label">已映射设备</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ summary.unmatched || 0 }}</div>
        <div class="stat-label">未匹配台账</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ summary.conflict || 0 }}</div>
        <div class="stat-label">冲突</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.orphan_total || 0 }}</div>
        <div class="stat-label">孤岛网络设备</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">导入预览与对账</span>
          <span class="toolbar-desc">按主机名、管理 IP 与序列号匹配 CMDB 台账；预览不写库，导入前可先核对冲突与待创建设备。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="reportLoading" @click="loadReport">刷新报告</el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.ci_type_codes" clearable placeholder="CI 类型编码，逗号分隔，留空为全部" style="width: 280px" />
          <el-input v-model="filters.q" clearable placeholder="搜索台账名称 / 主机名 / IP" style="width: 240px" @keyup.enter="runPreview" @clear="runPreview" />
          <el-select v-model="filters.limit" style="width: 120px">
            <el-option :value="200" label="200 条" />
            <el-option :value="500" label="500 条" />
            <el-option :value="1000" label="1000 条" />
            <el-option :value="2000" label="2000 条" />
          </el-select>
          <el-checkbox v-model="filters.create_missing">为未匹配台账创建设备</el-checkbox>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="previewLoading" @click="runPreview">预览</el-button>
          <el-button v-if="canManage" type="primary" :loading="importing" @click="runImport">执行导入</el-button>
        </div>
      </div>

      <el-alert
        v-if="previewResult"
        class="netops-mapping-alert"
        type="info"
        :closable="false"
        show-icon
        :title="previewTitle"
      />
      <el-alert
        v-if="previewResult?.truncated"
        class="netops-mapping-alert"
        type="warning"
        :closable="false"
        show-icon
        :title="`台账数量超过本次上限 ${previewResult.limit} 条，仅处理前 ${previewResult.limit} 条。`"
      />

      <el-table v-if="previewResult" v-loading="previewLoading" :data="previewResult.items || []" size="small" stripe max-height="480">
        <el-table-column label="CMDB 台账" min-width="190">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.cmdb_ci_name || row.cmdb_ci_id }}</span>
              <span class="netops-device-sub">{{ row.cmdb_ci_type || '-' }} · #{{ row.cmdb_ci_id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="主机名 / IP" min-width="170">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span>{{ row.hostname || '-' }}</span>
              <span class="netops-device-sub">{{ row.ip_address || row.serial_number || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="动作" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="actionType(row.action)">{{ actionLabel(row.action) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="匹配方式" width="110">
          <template #default="{ row }">{{ matchLabel(row.match_method) }}</template>
        </el-table-column>
        <el-table-column label="网络设备" min-width="180">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span>{{ row.device_hostname || row.device_id || '-' }}</span>
              <span class="netops-device-sub">{{ row.device_ip_address || row.device_id || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="说明" min-width="200">
          <template #default="{ row }">
            <span v-if="row.reason" class="netops-device-sub">{{ row.reason }}</span>
            <span v-else-if="row.candidates?.length" class="netops-device-sub">候选：{{ row.candidates.join('、') }}</span>
            <span v-else class="netops-device-sub">-</span>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无待处理台账" :image-size="70" /></template>
      </el-table>

      <template v-if="previewResult">
        <div class="netops-mapping-subhead">
          <span class="toolbar-title">孤立网络设备</span>
          <span class="netops-device-sub">尚未建立 CMDB 映射的网络设备，共 {{ previewResult.orphan_total || 0 }} 台，最多展示 50 台。</span>
        </div>
        <el-table :data="previewResult.orphans || []" size="small" stripe max-height="260">
          <el-table-column prop="hostname" label="设备名称" min-width="180" />
          <el-table-column prop="ip_address" label="管理 IP" width="150" />
          <el-table-column prop="id" label="设备 ID" min-width="180" />
          <template #empty><el-empty description="没有孤立网络设备" :image-size="60" /></template>
        </el-table>
      </template>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">已建立映射</span>
          <span class="toolbar-desc">映射只关联两侧主键；解除映射不会删除 CMDB 台账或网络设备。</span>
        </div>
        <div class="workbench-card-actions">
          <el-input v-model="mappingFilters.q" clearable placeholder="搜索台账 / 设备 / IP" style="width: 240px" @keyup.enter="applyMappingFilters" @clear="applyMappingFilters" />
          <el-button :loading="mappingLoading" @click="loadMappings">刷新</el-button>
        </div>
      </div>
      <el-table v-loading="mappingLoading" :data="mappings" size="small" stripe>
        <el-table-column label="CMDB 台账" min-width="190">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.cmdb_ci_name || row.cmdb_ci_id }}</span>
              <span class="netops-device-sub">{{ row.cmdb_ci_type || '-' }} · #{{ row.cmdb_ci_id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="网络设备" min-width="190">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span>{{ row.nexora_hostname || row.nexora_device_id }}</span>
              <span class="netops-device-sub">{{ row.nexora_ip_address || row.nexora_device_id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="匹配方式" width="110">
          <template #default="{ row }">{{ matchLabel(row.match_method) }}</template>
        </el-table-column>
        <el-table-column prop="created_by" label="创建人" width="130" />
        <el-table-column label="更新时间" width="180">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column v-if="canManage" label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button link type="danger" size="small" @click="unmap(row)">解除</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无映射" :image-size="70" /></template>
      </el-table>
      <div class="netops-pagination">
        <el-pagination v-model:current-page="mappingFilters.page" v-model:page-size="mappingFilters.page_size" :total="mappingTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadMappings" @size-change="applyMappingFilters" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Connection } from '@element-plus/icons-vue'
import {
  deleteCmdbDeviceMapping,
  getCmdbMappingReport,
  importCmdbDeviceMappings,
  listCmdbDeviceMappings,
  previewCmdbDeviceMappings,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.cmdb.manage'))

const summary = reactive({
  cmdb_total: 0, mapped_total: 0, unmatched: 0, conflict: 0, orphan_total: 0,
})
const filters = reactive({
  ci_type_codes: '', q: '', limit: 500, create_missing: true,
})
const reportLoading = ref(false)
const previewLoading = ref(false)
const importing = ref(false)
const previewResult = ref(null)
const mappings = ref([])
const mappingTotal = ref(0)
const mappingLoading = ref(false)
const mappingFilters = reactive({ q: '', page: 1, page_size: 20 })

const previewTitle = computed(() => {
  const data = previewResult.value?.summary || {}
  return `台账 ${data.cmdb_total || 0} 条：关联 ${data.link || 0}、新建 ${data.create || 0}、未匹配 ${data.unmatched || 0}、冲突 ${data.conflict || 0}、已映射 ${data.skip || 0}；孤岛设备 ${data.orphan_total || 0} 台。`
})

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function actionLabel(value) {
  return {
    link: '关联', create: '新建', unmatched: '未匹配',
    conflict: '冲突', skip: '已映射',
  }[value] || value || '-'
}

function actionType(value) {
  return {
    link: 'success', create: 'primary', unmatched: 'info',
    conflict: 'danger', skip: 'success',
  }[value] || 'info'
}

function matchLabel(value) {
  if (!value) return '-'
  const labels = {
    hostname: '主机名', ip: '管理 IP', serial: '序列号',
    created: '新建设备', manual: '手工',
  }
  return String(value).split('+').map((part) => labels[part] || part).join(' + ')
}

function payloadFilters() {
  const codes = filters.ci_type_codes.split(',').map((item) => item.trim()).filter(Boolean)
  return {
    ci_type_codes: codes,
    q: filters.q,
    limit: filters.limit,
    create_missing: filters.create_missing,
  }
}

async function loadReport() {
  reportLoading.value = true
  try {
    const data = await getCmdbMappingReport({ limit: filters.limit })
    Object.assign(summary, data?.summary || {})
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载映射对账报告失败'))
  } finally {
    reportLoading.value = false
  }
}

async function runPreview() {
  previewLoading.value = true
  try {
    previewResult.value = await previewCmdbDeviceMappings(payloadFilters())
    if (previewResult.value?.summary) {
      Object.assign(summary, previewResult.value.summary)
    }
  } catch (error) {
    ElMessage.error(errorMessage(error, '生成导入预览失败'))
  } finally {
    previewLoading.value = false
  }
}

async function runImport() {
  if (!previewResult.value) {
    await runPreview()
    if (!previewResult.value) return
  }
  const data = previewResult.value.summary || {}
  const actionable = (data.link || 0) + (data.create || 0) + (data.skip || 0)
  if (!actionable) {
    ElMessage.warning('当前预览没有可导入的台账')
    return
  }
  try {
    await ElMessageBox.confirm(
      `将写入 ${actionable} 条映射${filters.create_missing ? '，并为未匹配台账创建网络设备' : ''}。冲突项会跳过，是否继续？`,
      '执行导入',
      { type: 'warning', confirmButtonText: '执行导入', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  importing.value = true
  try {
    const result = await importCmdbDeviceMappings({
      ...payloadFilters(),
      confirmed: true,
    })
    ElMessage.success(`导入完成：成功 ${result?.summary?.applied || 0} 条，失败 ${result?.summary?.failed || 0} 条`)
    await Promise.all([loadMappings(), runPreview(), loadReport()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '执行导入失败'))
  } finally {
    importing.value = false
  }
}

async function loadMappings() {
  mappingLoading.value = true
  try {
    const params = { page: mappingFilters.page, page_size: mappingFilters.page_size }
    if (mappingFilters.q) params.q = mappingFilters.q
    const data = await listCmdbDeviceMappings(params)
    mappings.value = data?.items || []
    mappingTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载映射列表失败'))
  } finally {
    mappingLoading.value = false
  }
}

function applyMappingFilters() {
  mappingFilters.page = 1
  loadMappings()
}

async function unmap(row) {
  try {
    await ElMessageBox.confirm('解除该条映射？不会删除 CMDB 台账或网络设备。', '解除映射', {
      type: 'warning', confirmButtonText: '解除', cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteCmdbDeviceMapping(row.id)
    ElMessage.success('映射已解除')
    await Promise.all([loadMappings(), loadReport()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '解除映射失败'))
  }
}

onMounted(async () => {
  await Promise.all([loadReport(), loadMappings()])
})
</script>

<style scoped>
.netops-device-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.netops-device-name {
  font-weight: 600;
}

.netops-device-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-mapping-alert {
  margin-bottom: 10px;
}

.netops-mapping-subhead {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin: 18px 0 10px;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>
