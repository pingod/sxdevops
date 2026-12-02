<template>
  <div class="mib-repo">
    <el-tabs v-model="activeTab" class="mib-tabs" @tab-change="onTabChange">
      <el-tab-pane label="模块列表" name="modules" />
      <el-tab-pane label="符号目录" name="catalog" />
    </el-tabs>

    <template v-if="activeTab === 'modules'">
    <div class="mib-toolbar">
      <el-input
        v-model="search"
        clearable
        size="small"
        placeholder="模块名称 / 文件名"
        style="width: 220px"
        @keyup.enter="reload"
        @clear="reload"
      />
      <el-select
        v-model="vendor"
        clearable
        filterable
        size="small"
        placeholder="厂商"
        style="width: 150px"
        @change="reload"
      >
        <el-option v-for="name in vendors" :key="name" :label="name" :value="name" />
      </el-select>
      <el-select v-model="status" clearable size="small" placeholder="解析状态" style="width: 140px" @change="reload">
        <el-option label="已解析" value="parsed" />
        <el-option label="零节点" value="zero_node" />
        <el-option label="解析失败" value="failed" />
        <el-option label="未解析 OID" value="unresolved_oid" />
      </el-select>
      <el-button size="small" @click="reload">查询</el-button>
      <el-button size="small" @click="openNodeSearch">OID 检索</el-button>
      <el-button v-if="canManage" size="small" :loading="resetting" @click="resetBuiltin">
        重建内置库
      </el-button>
      <el-button size="small" :loading="loading" @click="load">刷新</el-button>
    </div>

    <div class="mib-summary">
      共 {{ total }} 个模块 · 已解析 {{ stats.parsed_module_count || 0 }} ·
      零节点 {{ stats.zero_node_module_count || 0 }} ·
      失败 {{ stats.failed_module_count || 0 }} ·
      未解析 OID {{ stats.unresolved_oid_node_count || 0 }}
      <span v-if="stats.latest_import?.completed_at"> · 最近导入 {{ formatTime(stats.latest_import.completed_at) }}</span>
    </div>

    <el-table v-loading="loading" :data="items" stripe @row-click="openDetail">
      <el-table-column label="模块" min-width="240">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.name || row.filename }}</span>
            <span class="netops-device-sub">{{ row.filename }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="vendor" label="厂商" width="130" />
      <el-table-column label="节点数" width="90">
        <template #default="{ row }">{{ row.node_count || 0 }}</template>
      </el-table-column>
      <el-table-column label="来源" width="100">
        <template #default="{ row }">{{ sourceLabel(row.source_type) }}</template>
      </el-table-column>
      <el-table-column label="解析状态" width="110">
        <template #default="{ row }">
          <el-tag size="small" :type="statusTagType(row.parse_status)">{{ statusLabel(row.parse_status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="更新时间" width="170">
        <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="130" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click.stop="openDetail(row)">查看</el-button>
          <el-button
            v-if="canManage"
            link
            type="danger"
            size="small"
            @click.stop="removeModule(row)"
          >删除</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="MIB 资源库为空，可重建内置库或通过引擎导入 MIB" :image-size="80" />
      </template>
    </el-table>

    <div class="mib-footer">
      <el-pagination
        :total="total"
        :current-page="page"
        :page-size="pageSize"
        layout="total, prev, pager, next"
        small
        @current-change="onPageChange"
      />
    </div>
    </template>

    <template v-else>
      <div class="mib-toolbar">
        <el-radio-group v-model="catalogCategory" size="small" @change="reloadCatalog">
          <el-radio-button value="public">标准库</el-radio-button>
          <el-radio-button value="private">厂商库</el-radio-button>
        </el-radio-group>
        <el-input
          v-model="catalogQuery"
          clearable
          size="small"
          placeholder="节点名、OID 前缀或说明"
          style="width: 240px"
          @keyup.enter="reloadCatalog"
          @clear="reloadCatalog"
        />
        <el-select
          v-model="catalogVendor"
          clearable
          filterable
          size="small"
          placeholder="厂商"
          style="width: 160px"
          @change="reloadCatalog"
        >
          <el-option v-for="name in catalogVendors" :key="name" :label="name" :value="name" />
        </el-select>
        <el-button size="small" @click="reloadCatalog">查询</el-button>
        <el-button size="small" :loading="catalogLoading" @click="loadCatalog">刷新</el-button>
      </div>

      <div class="mib-summary">
        {{ catalogCategory === 'public' ? '标准库（Standard）' : '厂商库（已登记网络与安全厂商）' }}
        · 共 {{ catalogTotal }} 个符号
      </div>

      <el-table v-loading="catalogLoading" :data="catalogItems" stripe size="small">
        <el-table-column prop="node_name" label="节点" min-width="180" show-overflow-tooltip />
        <el-table-column prop="oid" label="OID" min-width="190" show-overflow-tooltip />
        <el-table-column prop="mib_name" label="所属模块" min-width="150" show-overflow-tooltip />
        <el-table-column prop="vendor" label="厂商" width="130" />
        <el-table-column prop="syntax_type" label="语法" width="130" show-overflow-tooltip />
        <el-table-column prop="access_type" label="访问" width="90" />
        <el-table-column prop="recommended_mode" label="推荐方式" width="140" show-overflow-tooltip />
        <template #empty>
          <el-empty description="当前分类没有匹配的符号" :image-size="70" />
        </template>
      </el-table>

      <div class="mib-footer">
        <el-pagination
          :total="catalogTotal"
          :current-page="catalogPage"
          :page-size="catalogPageSize"
          layout="total, prev, pager, next"
          small
          @current-change="onCatalogPageChange"
        />
      </div>
    </template>

    <el-drawer v-model="detailVisible" :title="detailTitle" size="62%" destroy-on-close>
      <div v-loading="detailLoading">
        <el-descriptions :column="2" size="small" border>
          <el-descriptions-item label="厂商">{{ detail.vendor || '-' }}</el-descriptions-item>
          <el-descriptions-item label="来源">{{ sourceLabel(detail.source_type) }}</el-descriptions-item>
          <el-descriptions-item label="文件名">{{ detail.filename || '-' }}</el-descriptions-item>
          <el-descriptions-item label="文件大小">{{ formatSize(detail.file_size) }}</el-descriptions-item>
          <el-descriptions-item label="解析状态">
            <el-tag size="small" :type="statusTagType(detail.parse_status)">{{ statusLabel(detail.parse_status) }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="节点数">{{ detail.node_total || 0 }}</el-descriptions-item>
          <el-descriptions-item label="已解析 OID">{{ detail.resolved_node_count || 0 }}</el-descriptions-item>
          <el-descriptions-item label="未解析 OID">{{ detail.unresolved_node_count || 0 }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatTime(detail.updated_at) }}</el-descriptions-item>
          <el-descriptions-item label="解析器">{{ detail.parser_version || '-' }}</el-descriptions-item>
        </el-descriptions>

        <el-alert
          v-if="detail.parse_error"
          type="error"
          :closable="false"
          show-icon
          :title="detail.parse_error"
          style="margin-top: 12px"
        />
        <el-alert
          v-if="detail.truncated"
          type="warning"
          :closable="false"
          show-icon
          :title="`节点较多，仅展示前 ${detail.nodes?.length || 0} 条，可使用 OID 检索定位符号`"
          style="margin-top: 12px"
        />

        <div class="mib-node-toolbar">
          <el-input v-model="nodeFilter" clearable size="small" placeholder="在本模块内过滤节点 / OID" style="width: 260px" />
          <span class="mib-node-count">{{ filteredNodes.length }} / {{ detail.nodes?.length || 0 }} 条</span>
        </div>
        <el-table :data="filteredNodes" size="small" stripe max-height="420">
          <el-table-column prop="node_name" label="节点" min-width="170" show-overflow-tooltip />
          <el-table-column prop="oid" label="OID" min-width="190" show-overflow-tooltip />
          <el-table-column prop="syntax_type" label="语法" width="130" show-overflow-tooltip />
          <el-table-column prop="access_type" label="访问" width="90" />
          <el-table-column prop="status" label="状态" width="90" />
          <el-table-column prop="description" label="说明" min-width="220" show-overflow-tooltip />
        </el-table>
      </div>
    </el-drawer>

    <el-dialog v-model="nodeVisible" title="OID 节点检索" width="920px" destroy-on-close>
      <div class="mib-toolbar">
        <el-input
          v-model="nodeQuery"
          clearable
          size="small"
          placeholder="节点名、OID 前缀或说明"
          style="width: 260px"
          @keyup.enter="runNodeSearch"
        />
        <el-select v-model="nodeVendor" clearable filterable size="small" placeholder="厂商" style="width: 150px">
          <el-option v-for="name in vendors" :key="name" :label="name" :value="name" />
        </el-select>
        <el-radio-group v-model="nodeScope" size="small">
          <el-radio-button value="all">全部字段</el-radio-button>
          <el-radio-button value="node">仅节点名</el-radio-button>
        </el-radio-group>
        <el-select v-model="nodeLimit" size="small" style="width: 110px">
          <el-option :value="50" label="50 条" />
          <el-option :value="100" label="100 条" />
          <el-option :value="200" label="200 条" />
        </el-select>
        <el-button size="small" type="primary" :loading="nodeLoading" @click="runNodeSearch">检索</el-button>
      </div>
      <el-table v-loading="nodeLoading" :data="nodeResults" size="small" stripe max-height="420">
        <el-table-column prop="node_name" label="节点" min-width="150" show-overflow-tooltip />
        <el-table-column prop="oid" label="OID" min-width="180" show-overflow-tooltip />
        <el-table-column prop="mib_name" label="所属模块" min-width="150" show-overflow-tooltip />
        <el-table-column prop="vendor" label="厂商" width="110" />
        <el-table-column prop="syntax_type" label="语法" width="120" show-overflow-tooltip />
        <el-table-column prop="recommended_mode" label="推荐方式" width="130" show-overflow-tooltip />
        <template #empty>
          <el-empty description="输入关键词检索 OID 符号" :image-size="70" />
        </template>
      </el-table>
      <template #footer>
        <span class="mib-node-count">共 {{ nodeResults.length }} 条结果</span>
        <el-button @click="nodeVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  deleteNetopsMib,
  getNetopsMib,
  listNetopsMibNodes,
  listNetopsMibs,
  resetNetopsBuiltinMibs,
  searchNetopsMibNodes,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.monitoring.manage'))

const activeTab = ref('modules')

const catalogCategory = ref('public')
const catalogQuery = ref('')
const catalogVendor = ref('')
const catalogPage = ref(1)
const catalogPageSize = ref(20)
const catalogLoading = ref(false)
const catalogItems = ref([])
const catalogTotal = ref(0)
const catalogVendors = ref([])

const search = ref('')
const vendor = ref('')
const status = ref('')
const page = ref(1)
const pageSize = ref(40)
const loading = ref(false)
const resetting = ref(false)
const items = ref([])
const total = ref(0)
const stats = ref({})

const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref({})
const detailTitle = ref('MIB 模块详情')
const nodeFilter = ref('')

const nodeVisible = ref(false)
const nodeQuery = ref('')
const nodeVendor = ref('')
const nodeScope = ref('all')
const nodeLimit = ref(50)
const nodeLoading = ref(false)
const nodeResults = ref([])

const vendors = computed(() => Object.keys(stats.value?.vendor_counts || {}).sort())

const filteredNodes = computed(() => {
  const keyword = nodeFilter.value.trim().toLowerCase()
  const nodes = Array.isArray(detail.value.nodes) ? detail.value.nodes : []
  if (!keyword) return nodes
  return nodes.filter((node) => (
    String(node.node_name || '').toLowerCase().includes(keyword)
    || String(node.oid || '').toLowerCase().includes(keyword)
    || String(node.description || '').toLowerCase().includes(keyword)
  ))
})

function statusLabel(value) {
  return {
    parsed: '已解析',
    zero_node: '零节点',
    failed: '解析失败',
  }[value] || value || '未知'
}

function statusTagType(value) {
  return {
    parsed: 'success',
    zero_node: 'warning',
    failed: 'danger',
  }[value] || 'info'
}

function sourceLabel(value) {
  return {
    builtin: '内置',
    librenms: 'LibreNMS',
    user_upload: '上传',
  }[value] || value || '-'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function formatSize(value) {
  const number = Number(value || 0)
  if (!number) return '-'
  if (number >= 1024 * 1024) return `${(number / 1024 / 1024).toFixed(2)} MB`
  if (number >= 1024) return `${(number / 1024).toFixed(1)} KB`
  return `${number} B`
}

function queryParams() {
  const params = { page: page.value, page_size: pageSize.value }
  const text = search.value.trim()
  if (text) params.search = text
  if (vendor.value) params.vendor = vendor.value
  if (status.value) params.status = status.value
  return params
}

async function load() {
  loading.value = true
  try {
    const result = await listNetopsMibs(queryParams())
    items.value = Array.isArray(result?.items) ? result.items : []
    total.value = Number(result?.total || 0)
    stats.value = result?.stats || {}
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || 'MIB 资源库加载失败')
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function onPageChange(value) {
  page.value = value
  load()
}

async function openDetail(row) {
  if (!row?.id) return
  detailTitle.value = row.name || row.filename || 'MIB 模块详情'
  detail.value = { ...row, nodes: [] }
  nodeFilter.value = ''
  detailVisible.value = true
  detailLoading.value = true
  try {
    detail.value = await getNetopsMib(row.id)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || 'MIB 模块详情加载失败')
  } finally {
    detailLoading.value = false
  }
}

function openNodeSearch() {
  nodeVisible.value = true
}

async function runNodeSearch() {
  const query = nodeQuery.value.trim()
  if (!query) {
    ElMessage.warning('请输入节点名或 OID 关键词')
    return
  }
  nodeLoading.value = true
  try {
    const params = { query, scope: nodeScope.value, limit: nodeLimit.value }
    if (nodeVendor.value) params.vendor = nodeVendor.value
    const result = await searchNetopsMibNodes(params)
    nodeResults.value = Array.isArray(result?.items) ? result.items : []
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || 'OID 节点检索失败')
  } finally {
    nodeLoading.value = false
  }
}

async function loadCatalog() {
  catalogLoading.value = true
  try {
    const params = {
      category: catalogCategory.value,
      page: catalogPage.value,
      page_size: catalogPageSize.value,
    }
    const text = catalogQuery.value.trim()
    if (text) params.q = text
    if (catalogVendor.value) params.vendor = catalogVendor.value
    const result = await listNetopsMibNodes(params)
    catalogItems.value = Array.isArray(result?.items) ? result.items : []
    catalogTotal.value = Number(result?.total || 0)
    catalogVendors.value = Array.isArray(result?.vendors) ? result.vendors : []
    if (catalogVendor.value && !catalogVendors.value.includes(catalogVendor.value)) {
      catalogVendor.value = ''
    }
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '符号目录加载失败')
  } finally {
    catalogLoading.value = false
  }
}

function reloadCatalog() {
  catalogPage.value = 1
  loadCatalog()
}

function onCatalogPageChange(value) {
  catalogPage.value = value
  loadCatalog()
}

function onTabChange(name) {
  if (name === 'catalog' && !catalogItems.value.length) loadCatalog()
}

async function removeModule(row) {
  if (!row?.id) return
  try {
    await ElMessageBox.confirm(
      `删除后「${row.name || row.filename || row.id}」及其全部符号节点将不可恢复。`,
      '删除 MIB 模块',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch (error) {
    return
  }
  try {
    const result = await deleteNetopsMib(row.id)
    ElMessage.success(`已删除 ${result?.name || row.name || 'MIB 模块'}，释放 ${result?.released_nodes || 0} 个符号节点`)
    if (catalogItems.value.length) loadCatalog()
    load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '删除 MIB 模块失败')
  }
}

async function resetBuiltin() {
  try {
    await ElMessageBox.confirm(
      '将删除并重新解析所有内置标准与厂商 MIB，期间资源库会短暂不完整。',
      '重建内置 MIB 资源库',
      { type: 'warning', confirmButtonText: '开始重建', cancelButtonText: '取消' },
    )
  } catch (error) {
    return
  }
  resetting.value = true
  try {
    const result = await resetNetopsBuiltinMibs()
    ElMessage.success(`已重建 ${result?.count || 0} 个内置 MIB 模块`)
    reload()
    if (catalogItems.value.length) loadCatalog()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '重建内置 MIB 资源库失败')
  } finally {
    resetting.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.mib-tabs {
  margin-bottom: 10px;
}

.mib-tabs :deep(.el-tabs__header) {
  margin-bottom: 8px;
}

.mib-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 10px;
}

.mib-summary {
  margin-bottom: 10px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.mib-footer {
  display: flex;
  justify-content: flex-end;
  margin-top: 10px;
}

.mib-node-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 14px 0 8px;
}

.mib-node-count {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>