<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Share /></el-icon></span>
          <h2>网络拓扑</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ nodes.length }}</div>
        <div class="stat-label">拓扑节点</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ edges.length }}</div>
        <div class="stat-label">拓扑链路</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ anchors.length }}</div>
        <div class="stat-label">锚点</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ staleEdgeCount }}</div>
        <div class="stat-label">失效链路</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">证据拓扑</span>
          <span class="toolbar-desc">
            节点与链路来自拓扑采集结果；拖动可查看局部关系，节点颜色按角色区分。
          </span>
        </div>
        <div class="workbench-card-actions">
          <el-checkbox v-model="includeStale" @change="load">显示失效链路</el-checkbox>
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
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

      <div ref="chartRef" v-loading="loading" class="netops-topology-canvas" />
      <el-empty
        v-if="!loading && !nodes.length"
        description="暂无拓扑数据，完成拓扑采集后会自动生成"
        :image-size="80"
      />
    </div>

    <el-drawer v-model="detailVisible" :title="`拓扑节点 · ${activeNode?.display_name || activeNode?.canonical_key || ''}`" size="48%">
      <el-descriptions v-if="activeNode" :column="1" border size="small">
        <el-descriptions-item label="节点类型">{{ activeNode.node_type || '-' }}</el-descriptions-item>
        <el-descriptions-item label="角色">{{ activeNode.role_identity || '-' }}</el-descriptions-item>
        <el-descriptions-item label="设备">{{ activeNode.device_id || '-' }}</el-descriptions-item>
        <el-descriptions-item label="站点">{{ activeNode.site_id || '-' }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ activeNode.status || '-' }}</el-descriptions-item>
        <el-descriptions-item label="首次发现">{{ formatTime(activeNode.first_seen) }}</el-descriptions-item>
        <el-descriptions-item label="最近发现">{{ formatTime(activeNode.last_seen) }}</el-descriptions-item>
      </el-descriptions>

      <h4 class="netops-drawer-title">相邻链路</h4>
      <el-table :data="connectedEdges" size="small" stripe>
        <el-table-column prop="relation_type" label="关系" width="140" />
        <el-table-column label="对端" min-width="150">
          <template #default="{ row }">{{ peerName(row) }}</template>
        </el-table-column>
        <el-table-column label="接口" min-width="160">
          <template #default="{ row }">{{ edgeInterface(row) }}</template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="90" />
      </el-table>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { RefreshRight, Share } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import { getTopologyGraph } from '@/api/modules/netops'

const loading = ref(false)
const includeStale = ref(false)
const errorMessage = ref('')
const graph = ref({ nodes: [], edges: [], anchors: [] })
const chartRef = ref(null)
let chart = null

const nodes = computed(() => graph.value.nodes || [])
const edges = computed(() => graph.value.edges || [])
const anchors = computed(() => graph.value.anchors || [])
const staleEdgeCount = computed(
  () => edges.value.filter(edge => edge.status === 'stale').length,
)

const detailVisible = ref(false)
const activeNode = ref(null)

const nodeNames = computed(() => {
  const map = {}
  nodes.value.forEach((node) => {
    map[node.id] = node.display_name || node.canonical_key || node.id
  })
  return map
})

const connectedEdges = computed(() => {
  if (!activeNode.value) return []
  return edges.value.filter(
    edge => edge.source_node_id === activeNode.value.id || edge.target_node_id === activeNode.value.id,
  )
})

function peerName(edge) {
  const peerId = edge.source_node_id === activeNode.value?.id
    ? edge.target_node_id
    : edge.source_node_id
  return nodeNames.value[peerId] || peerId
}

function edgeInterface(edge) {
  if (edge.source_node_id === activeNode.value?.id) {
    return edge.source_interface || edge.target_interface || '-'
  }
  return edge.target_interface || edge.source_interface || '-'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function renderChart() {
  if (!chartRef.value) return
  if (!chart) chart = echarts.init(chartRef.value)
  const categories = [...new Set(nodes.value.map(node => node.node_type || 'unknown'))]
  chart.setOption({
    tooltip: {
      formatter: (params) => {
        if (params.dataType === 'edge') {
          return `${params.data.relation_type || '链路'}<br/>${params.data.label || ''}`
        }
        return `${params.data.name}<br/>${params.data.nodeType || ''}`
      },
    },
    legend: [{ data: categories, bottom: 0 }],
    series: [{
      type: 'graph',
      layout: 'force',
      roam: true,
      draggable: true,
      label: { show: true, fontSize: 11 },
      edgeSymbol: ['none', 'arrow'],
      force: { repulsion: 420, edgeLength: [80, 200], gravity: 0.08 },
      categories: categories.map(name => ({ name })),
      data: nodes.value.map((node) => ({
        id: String(node.id),
        name: node.display_name || node.canonical_key || node.id,
        category: categories.indexOf(node.node_type || 'unknown'),
        nodeType: node.node_type || '',
        raw: node,
        symbolSize: node.node_type === 'site' ? 30 : 20,
        itemStyle: node.status === 'stale' ? { opacity: 0.45 } : undefined,
      })),
      links: edges.value.map((edge) => ({
        source: String(edge.source_node_id),
        target: String(edge.target_node_id),
        relation_type: edge.relation_type || '',
        label: {
          show: false,
          formatter: edge.relation_type || '',
        },
        lineStyle: {
          type: edge.status === 'stale' ? 'dashed' : 'solid',
          opacity: edge.status === 'stale' ? 0.45 : 0.8,
        },
      })),
    }],
  }, true)
  chart.off('click')
  chart.on('click', (params) => {
    if (params.dataType === 'node') {
      activeNode.value = params.data.raw || null
      detailVisible.value = true
    }
  })
}

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const { data } = await getTopologyGraph({ include_stale: includeStale.value, limit: 2000 })
    graph.value = data || { nodes: [], edges: [], anchors: [] }
    await nextTick()
    renderChart()
    if (!nodes.value.length) {
      errorMessage.value = '尚未生成拓扑节点。需要先运行拓扑采集或导入 LLDP/邻居证据。'
    }
  } catch (error) {
    graph.value = { nodes: [], edges: [], anchors: [] }
    errorMessage.value = error?.response?.data?.detail || '读取拓扑失败'
    renderChart()
  } finally {
    loading.value = false
  }
}

function handleResize() {
  chart?.resize()
}

onMounted(() => {
  load()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
.netops-topology-canvas {
  width: 100%;
  height: 620px;
}

.netops-drawer-title {
  margin: 20px 0 12px;
}
</style>