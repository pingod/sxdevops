<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Connection /></el-icon></span>
          <h2>知识图谱</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ payload.node_count }}</div>
        <div class="stat-label">图谱节点</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ payload.edge_count }}</div>
        <div class="stat-label">关系边</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ typeCount }}</div>
        <div class="stat-label">节点类型</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ payload.returned_node_count }}</div>
        <div class="stat-label">当前展示</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">跨层关系视图</span>
          <span class="toolbar-desc">
            设备、接口、VLAN、IP 与路由的关系来自已落库事实；节点过多时按类型与上限裁剪。
          </span>
        </div>
        <div class="workbench-card-actions">
          <el-input
            v-model="searchKeyword"
            clearable
            placeholder="搜索节点 / IP / MAC"
            style="width: 220px"
            @keyup.enter="runSearch"
          />
          <el-button :loading="searching" @click="runSearch">搜索节点</el-button>
          <el-button @click="openPathDialog">路径追踪</el-button>
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-select
            v-model="typeFilters"
            multiple
            collapse-tags
            clearable
            placeholder="全部节点类型"
            style="width: 320px"
            @change="load"
          >
            <el-option
              v-for="type in NODE_TYPES"
              :key="type"
              :label="typeLabel(type)"
              :value="type"
            />
          </el-select>
          <el-select v-model="nodeLimit" style="width: 150px" @change="load">
            <el-option
              v-for="size in LIMIT_OPTIONS"
              :key="size"
              :label="`最多 ${size} 节点`"
              :value="size"
            />
          </el-select>
          <el-checkbox v-model="showLabels" @change="renderChart">显示节点标签</el-checkbox>
        </div>
      </div>

      <el-alert
        v-if="errorMessage"
        type="warning"
        :closable="false"
        show-icon
        :title="errorMessage"
        style="margin-bottom: 12px"
      />
      <el-alert
        v-if="payload.truncated"
        type="info"
        :closable="false"
        show-icon
        :title="`节点共 ${payload.node_count} 个，当前仅展示前 ${payload.returned_node_count} 个；可缩小节点类型范围或提高展示上限。`"
        style="margin-bottom: 12px"
      />

      <div ref="chartRef" v-loading="loading" class="netops-knowledge-canvas" />
      <el-empty
        v-if="!loading && !nodes.length"
        description="暂无图谱数据，请先纳管设备并完成采集"
        :image-size="80"
      />
    </div>

    <el-drawer
      v-model="nodeVisible"
      :title="`图谱节点 · ${activeNode?.name || activeNode?.id || ''}`"
      size="44%"
    >
      <el-descriptions v-if="activeNode" :column="1" border size="small">
        <el-descriptions-item label="节点 ID">{{ activeNode.id }}</el-descriptions-item>
        <el-descriptions-item label="名称">{{ activeNode.name || '-' }}</el-descriptions-item>
        <el-descriptions-item label="类型">{{ typeLabel(activeNode.type) }}</el-descriptions-item>
      </el-descriptions>
      <h4 class="netops-drawer-title">属性</h4>
      <pre class="netops-graph-props">{{ activeNodeJson }}</pre>
    </el-drawer>

    <el-dialog v-model="searchDialogVisible" title="节点搜索结果" width="760px">
      <p class="netops-graph-hint">
        关键词「{{ searchResult.query || searchKeyword }}」命中 {{ searchResult.results_count || 0 }} 个节点，
        展示前 {{ (searchResult.nodes || []).length }} 个。
      </p>
      <el-table
        v-if="(searchResult.nodes || []).length"
        :data="searchResult.nodes"
        size="small"
        stripe
        max-height="380"
        @row-click="openNode"
      >
        <el-table-column label="名称" min-width="180">
          <template #default="{ row }">{{ row.name || row.id }}</template>
        </el-table-column>
        <el-table-column label="类型" width="100">
          <template #default="{ row }">{{ typeLabel(row.type) }}</template>
        </el-table-column>
        <el-table-column prop="id" label="节点 ID" min-width="220" show-overflow-tooltip />
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="useAsPathEndpoint(row, 'source')">
              设为起点
            </el-button>
            <el-button link type="primary" size="small" @click.stop="useAsPathEndpoint(row, 'target')">
              设为终点
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="没有匹配的节点" :image-size="70" />
    </el-dialog>

    <el-dialog v-model="pathDialogVisible" title="知识图谱路径追踪" width="780px">
      <el-form label-width="70px">
        <el-form-item label="起点">
          <el-select
            v-model="pathForm.source"
            filterable
            allow-create
            default-first-option
            clearable
            placeholder="输入或选择节点 ID"
            style="width: 100%"
          >
            <el-option
              v-for="node in nodeOptions"
              :key="node.id"
              :label="node.label"
              :value="node.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="终点">
          <el-select
            v-model="pathForm.target"
            filterable
            allow-create
            default-first-option
            clearable
            placeholder="输入或选择节点 ID"
            style="width: 100%"
          >
            <el-option
              v-for="node in nodeOptions"
              :key="node.id"
              :label="node.label"
              :value="node.id"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <div class="netops-graph-path-actions">
        <el-button type="primary" :loading="pathLoading" @click="submitPath">追踪路径</el-button>
        <span v-if="pathResult" class="netops-graph-hint">
          共 {{ pathResult.hops_count }} 跳，{{ (pathResult.nodes || []).length }} 个节点
        </span>
      </div>
      <el-table
        v-if="pathRows.length"
        :data="pathRows"
        size="small"
        stripe
        max-height="320"
        class="netops-graph-path-table"
      >
        <el-table-column type="index" label="#" width="50" />
        <el-table-column label="类型" width="80">
          <template #default="{ row }">{{ row.kind }}</template>
        </el-table-column>
        <el-table-column label="节点 / 关系" min-width="220">
          <template #default="{ row }">{{ row.name }}</template>
        </el-table-column>
        <el-table-column label="标识" min-width="220" show-overflow-tooltip>
          <template #default="{ row }">{{ row.detail }}</template>
        </el-table-column>
      </el-table>
      <el-empty
        v-if="pathSearched && !pathRows.length"
        description="未找到可用路径"
        :image-size="70"
      />
      <template #footer>
        <el-button @click="pathDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Connection, RefreshRight } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import {
  findKnowledgeGraphPath,
  getKnowledgeGraph,
  searchKnowledgeGraph,
} from '@/api/modules/netops'

const NODE_TYPES = ['device', 'interface', 'vlan', 'vrf', 'prefix', 'ip_address', 'route', 'endpoint']
const LIMIT_OPTIONS = [200, 300, 500, 1000]

const TYPE_LABELS = {
  device: '设备',
  interface: '接口',
  vlan: 'VLAN',
  vrf: 'VRF',
  prefix: '前缀',
  ip_address: 'IP 地址',
  route: '路由',
  endpoint: '终端',
}

function emptyPayload() {
  return {
    nodes: [],
    edges: [],
    node_count: 0,
    edge_count: 0,
    returned_node_count: 0,
    returned_edge_count: 0,
    counts: {},
    types: [],
    limit: 300,
    truncated: false,
  }
}

const loading = ref(false)
const searching = ref(false)
const errorMessage = ref('')
const payload = ref(emptyPayload())
const typeFilters = ref([])
const nodeLimit = ref(300)
const showLabels = ref(false)
const searchKeyword = ref('')
const chartRef = ref(null)
let chart = null

const nodes = computed(() => payload.value.nodes || [])
const edges = computed(() => payload.value.edges || [])
const typeCount = computed(
  () => Object.values(payload.value.counts || {}).filter(value => Number(value) > 0).length,
)

const nodeVisible = ref(false)
const activeNode = ref(null)
const activeNodeJson = computed(() => JSON.stringify(activeNode.value?.properties || {}, null, 2))

const searchDialogVisible = ref(false)
const searchResult = ref({ query: '', results_count: 0, nodes: [] })

const pathDialogVisible = ref(false)
const pathLoading = ref(false)
const pathSearched = ref(false)
const pathForm = reactive({ source: '', target: '' })
const pathResult = ref(null)

const nodeOptions = computed(() => [...nodes.value]
  .filter(node => node?.id)
  .sort((left, right) => nodeLabel(left).localeCompare(nodeLabel(right), 'zh-CN'))
  .map(node => ({ id: String(node.id), label: `${nodeLabel(node)} · ${typeLabel(node.type)}` })))

const pathRows = computed(() => {
  const items = pathResult.value?.path || []
  return items.map((item) => {
    if (item.type === 'node') {
      const node = item.data || {}
      return {
        kind: '节点',
        name: node.name || node.id || '-',
        detail: `${node.id || ''}${node.type ? ` · ${typeLabel(node.type)}` : ''}`,
      }
    }
    const edge = item.data || {}
    return {
      kind: '关系',
      name: edge.type || '关系',
      detail: `${edge.source || ''} → ${edge.target || ''}`,
    }
  })
})

function typeLabel(type) {
  return TYPE_LABELS[type] || type || '未知'
}

function nodeLabel(node) {
  return node?.name || node?.label || node?.id || '未命名节点'
}

function errorText(error, fallback) {
  return error?.response?.data?.detail || fallback
}

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const params = { limit: nodeLimit.value }
    if (typeFilters.value.length) params.types = typeFilters.value.join(',')
    const data = await getKnowledgeGraph(params)
    payload.value = { ...emptyPayload(), ...(data || {}) }
    pathResult.value = null
    await nextTick()
    renderChart()
  } catch (error) {
    errorMessage.value = errorText(error, '加载知识图谱失败')
  } finally {
    loading.value = false
  }
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function renderChart() {
  if (!chartRef.value) return
  if (!chart) {
    chart = echarts.init(chartRef.value)
    chart.on('click', (params) => {
      if (params?.dataType === 'node' && params.data?.raw) openNode(params.data.raw)
    })
  }
  if (!nodes.value.length) {
    chart.clear()
    return
  }
  const typeSet = [...new Set(nodes.value.map(node => node.type || 'unknown'))]
  const pathNodeIds = new Set((pathResult.value?.nodes || []).map(node => node?.id))
  const pathEdgeKeys = new Set(
    (pathResult.value?.edges || []).map(edge => `${edge?.source}|${edge?.target}`),
  )
  const hasPath = pathNodeIds.size > 0
  chart.setOption({
    tooltip: {
      formatter: (params) => {
        if (params.dataType === 'edge') {
          return `${escapeHtml(params.data.edgeType || '关系')}<br/>${escapeHtml(params.data.source)} → ${escapeHtml(params.data.target)}`
        }
        return `${escapeHtml(params.data.name)}<br/>${typeLabel(params.data.nodeType)}<br/>${escapeHtml(params.data.id)}`
      },
    },
    legend: [{ data: typeSet.map(typeLabel), bottom: 0 }],
    series: [{
      type: 'graph',
      layout: 'force',
      roam: true,
      draggable: true,
      label: { show: showLabels.value, fontSize: 10 },
      edgeSymbol: ['none', 'arrow'],
      edgeSymbolSize: 6,
      force: { repulsion: 240, edgeLength: [60, 170], gravity: 0.1 },
      categories: typeSet.map(type => ({ name: typeLabel(type) })),
      data: nodes.value.map((node) => {
        const inPath = pathNodeIds.has(node.id)
        return {
          id: String(node.id),
          name: nodeLabel(node),
          category: typeSet.indexOf(node.type || 'unknown'),
          nodeType: node.type || '',
          raw: node,
          symbolSize: node.type === 'device' ? 26 : 14,
          itemStyle: {
            opacity: hasPath && !inPath ? 0.18 : 1,
            ...(inPath ? { borderColor: '#409eff', borderWidth: 2 } : {}),
          },
        }
      }),
      links: edges.value.map((edge) => {
        const inPath = pathEdgeKeys.has(`${edge.source}|${edge.target}`)
          || pathEdgeKeys.has(`${edge.target}|${edge.source}`)
        return {
          source: String(edge.source),
          target: String(edge.target),
          edgeType: edge.type || '',
          raw: edge,
          ...(hasPath ? {
            lineStyle: {
              opacity: inPath ? 1 : 0.12,
              width: inPath ? 2.4 : 1,
              color: inPath ? '#409eff' : undefined,
            },
          } : {}),
        }
      }),
    }],
  }, true)
}

async function runSearch() {
  const query = searchKeyword.value.trim()
  if (!query) {
    ElMessage.warning('请输入搜索关键词')
    return
  }
  searching.value = true
  try {
    const data = await searchKnowledgeGraph({
      q: query,
      limit: 50,
      ...(typeFilters.value.length ? { types: typeFilters.value.join(',') } : {}),
    })
    searchResult.value = {
      query: data?.query || query,
      results_count: data?.results_count || 0,
      nodes: data?.nodes || [],
    }
    searchDialogVisible.value = true
  } catch (error) {
    ElMessage.error(errorText(error, '搜索知识图谱失败'))
  } finally {
    searching.value = false
  }
}

function openNode(node) {
  activeNode.value = node
  nodeVisible.value = true
}

function useAsPathEndpoint(node, field) {
  pathForm[field] = String(node.id)
  ElMessage.success(`${field === 'source' ? '起点' : '终点'}已设为 ${node.name || node.id}`)
}

function openPathDialog() {
  pathSearched.value = false
  pathResult.value = null
  pathDialogVisible.value = true
}

async function submitPath() {
  if (!pathForm.source.trim() || !pathForm.target.trim()) {
    ElMessage.warning('请填写起点与终点节点 ID')
    return
  }
  pathLoading.value = true
  pathSearched.value = false
  try {
    const data = await findKnowledgeGraphPath({
      source: pathForm.source.trim(),
      target: pathForm.target.trim(),
    })
    pathResult.value = data
    pathSearched.value = true
    renderChart()
  } catch (error) {
    pathResult.value = null
    pathSearched.value = true
    ElMessage.error(errorText(error, '路径追踪失败'))
    renderChart()
  } finally {
    pathLoading.value = false
  }
}

function resizeChart() {
  chart?.resize()
}

onMounted(async () => {
  window.addEventListener('resize', resizeChart)
  await load()
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeChart)
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
.netops-knowledge-canvas {
  width: 100%;
  height: 560px;
}

.netops-graph-hint {
  margin: 0;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-graph-path-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
}

.netops-graph-path-table {
  margin-top: 4px;
}

.netops-drawer-title {
  margin: 20px 0 12px;
}

.netops-graph-props {
  margin: 0;
  padding: 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-primary);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
}
</style>