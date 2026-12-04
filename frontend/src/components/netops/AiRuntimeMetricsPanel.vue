<template>
  <div class="metrics-panel">
    <div class="section-toolbar">
      <div class="toolbar-head">
        <span class="toolbar-title">AI 运行时指标</span>
        <span class="toolbar-desc">读取引擎进程内的低基数计数：请求、场景延迟、提供商错误率与成本、回退与检索质量、导入/重建索引队列水位，以及数据库只读目录统计；不包含提示词、请求体、SQL 文本或凭据</span>
      </div>
      <el-button size="small" :loading="loading" @click="load">刷新</el-button>
    </div>

    <div class="metrics-stats">
      <div class="metrics-stat">
        <span class="metrics-stat-label">请求总数</span>
        <span class="metrics-stat-value">{{ requestTotal }}</span>
      </div>
      <div class="metrics-stat">
        <span class="metrics-stat-label">场景数</span>
        <span class="metrics-stat-value">{{ sceneRows.length }}</span>
      </div>
      <div class="metrics-stat">
        <span class="metrics-stat-label">提供商/模型</span>
        <span class="metrics-stat-value">{{ providerRows.length }}</span>
      </div>
      <div class="metrics-stat">
        <span class="metrics-stat-label">检索未命中率</span>
        <span class="metrics-stat-value">{{ formatRate(metrics.retrieval?.no_match_rate) }}</span>
      </div>
      <div class="metrics-stat">
        <span class="metrics-stat-label">采集时间</span>
        <span class="metrics-stat-value metrics-stat-time">{{ metrics.generated_at || '-' }}</span>
      </div>
    </div>

    <div class="metrics-hint">
      <el-icon><InfoFilled /></el-icon>
      <span>指标保存在产生 AI 调用的 worker 进程内，进程重启或淘汰后清零，多 worker 之间不聚合；此处不做持久化。</span>
    </div>

    <div class="metrics-section-title">场景延迟</div>
    <el-table :data="sceneRows" stripe size="small" class="console-table" empty-text="暂无场景调用">
      <el-table-column prop="scene" label="场景" min-width="180" />
      <el-table-column prop="requests" label="请求数" width="100" />
      <el-table-column label="平均延迟" width="120">
        <template #default="{ row }">{{ formatLatency(row.avg_latency_ms) }}</template>
      </el-table-column>
      <el-table-column label="P95 延迟" width="120">
        <template #default="{ row }">{{ formatLatency(row.p95_latency_ms) }}</template>
      </el-table-column>
    </el-table>

    <div class="metrics-section-title">提供商与模型</div>
    <el-table :data="providerRows" stripe size="small" class="console-table" empty-text="暂无提供商调用">
      <el-table-column prop="key" label="提供商:模型" min-width="220" />
      <el-table-column prop="requests" label="请求数" width="90" />
      <el-table-column label="错误率" width="100">
        <template #default="{ row }">{{ formatRate(row.error_rate) }}</template>
      </el-table-column>
      <el-table-column label="平均延迟" width="110">
        <template #default="{ row }">{{ formatLatency(row.avg_latency_ms) }}</template>
      </el-table-column>
      <el-table-column prop="input_tokens" label="输入 Token" width="110" />
      <el-table-column prop="output_tokens" label="输出 Token" width="110" />
      <el-table-column label="估算成本" width="120">
        <template #default="{ row }">{{ formatCost(row.estimated_cost_usd) }}</template>
      </el-table-column>
    </el-table>

    <div class="metrics-counters">
      <div v-for="group in counterGroups" :key="group.label" class="metrics-counter-group">
        <span class="metrics-counter-label">{{ group.label }}</span>
        <template v-if="group.items.length">
          <el-tag v-for="item in group.items" :key="item.key" size="small" effect="plain" class="metrics-counter-tag">
            {{ item.key }} · {{ item.value }}
          </el-tag>
        </template>
        <span v-else class="metrics-muted">-</span>
      </div>
    </div>

    <div class="metrics-section-title">导入与重建索引队列</div>
    <div class="metrics-queue-sources">
      <el-tag
        v-for="(value, key) in metrics.jobs?.observability?.sources || {}"
        :key="key"
        size="small"
        :type="value === 'unavailable' ? 'danger' : 'info'"
      >
        {{ key }} · {{ value }}
      </el-tag>
      <span v-if="!queueRows.length" class="metrics-muted">暂无队列数据</span>
    </div>
    <el-table v-if="queueRows.length" :data="queueRows" stripe size="small" class="console-table">
      <el-table-column prop="name" label="队列" width="120" />
      <el-table-column prop="queued" label="排队" width="80" />
      <el-table-column prop="retry_wait" label="重试等待" width="90" />
      <el-table-column prop="running" label="运行中" width="90" />
      <el-table-column prop="backlog" label="积压" width="80" />
      <el-table-column prop="failed" label="失败" width="80" />
      <el-table-column prop="lease_anomalies" label="租约异常" width="100" />
    </el-table>

    <div class="metrics-section-title">数据库可观测性</div>
    <div class="metrics-queue-sources">
      <el-tag size="small" :type="dbStatusType(metrics.database?.status)">
        {{ metrics.database?.status || 'UNAVAILABLE' }}
      </el-tag>
      <span class="metrics-muted">只读 · {{ metrics.database?.backend || 'postgresql' }}</span>
    </div>
    <div class="metrics-stats">
      <div class="metrics-stat">
        <span class="metrics-stat-label">缓存命中率</span>
        <span class="metrics-stat-value">{{ formatRate(metrics.database?.cache?.hit_rate) }}</span>
      </div>
      <div class="metrics-stat">
        <span class="metrics-stat-label">慢查询</span>
        <span class="metrics-stat-value">{{ metrics.database?.slow_queries?.slow_query_count ?? 0 }} / {{ metrics.database?.slow_queries?.sample_size ?? 0 }}</span>
      </div>
      <div class="metrics-stat">
        <span class="metrics-stat-label">库容量</span>
        <span class="metrics-stat-value">{{ formatBytes(metrics.database?.capacity?.database_bytes) }} · {{ formatRate(metrics.database?.capacity?.usage_ratio) }}</span>
      </div>
    </div>
    <el-table :data="dbTables" stripe size="small" class="console-table" empty-text="暂无关系统计">
      <el-table-column prop="table" label="关系" min-width="180" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag size="small" :type="dbStatusType(row.status)">{{ row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="live_rows" label="活跃行" width="90" />
      <el-table-column prop="dead_rows" label="死行" width="80" />
      <el-table-column label="总大小" width="110">
        <template #default="{ row }">{{ formatBytes(row.total_bytes) }}</template>
      </el-table-column>
      <el-table-column label="索引大小" width="110">
        <template #default="{ row }">{{ formatBytes(row.index_bytes) }}</template>
      </el-table-column>
      <el-table-column label="死行比" width="90">
        <template #default="{ row }">{{ formatRate(row.dead_to_live_ratio) }}</template>
      </el-table-column>
    </el-table>

    <template v-if="alerts.length">
      <div class="metrics-section-title">队列告警</div>
      <el-alert
        v-for="alert in alerts"
        :key="`${alert.kind}-${alert.code}`"
        :title="`${alert.code} · ${alert.message}`"
        :type="alert.severity === 'error' ? 'error' : 'warning'"
        :closable="false"
        show-icon
        class="metrics-alert"
      />
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getAiRuntimeMetrics } from '@/api/modules/netops'

const loading = ref(false)
const metrics = reactive({
  generated_at: '',
  requests: {},
  by_scene: {},
  providers: {},
  retrieval: {},
  limits: {},
  fallbacks: {},
  intent: {},
  clarification: {},
  tools: {},
  agents: {},
  jobs: { events: {}, queues: {}, observability: { sources: {}, queues: {}, alerts: [] } },
  database: {},
})

const requestTotal = computed(() =>
  Object.values(metrics.requests || {}).reduce((sum, value) => sum + Number(value || 0), 0),
)

const sceneRows = computed(() =>
  Object.entries(metrics.by_scene || {}).map(([scene, row]) => ({ scene, ...row })),
)

const providerRows = computed(() =>
  Object.entries(metrics.providers || {}).map(([key, row]) => ({ key, ...row })),
)

const queueRows = computed(() =>
  Object.entries(metrics.jobs?.observability?.queues || {}).map(([name, row]) => ({ name, ...row })),
)

const alerts = computed(() => metrics.jobs?.observability?.alerts || [])
const dbTables = computed(() => metrics.database?.relation_stats?.tables || [])

function dbStatusType(status) {
  if (status === 'CRITICAL') return 'danger'
  if (status === 'WARN') return 'warning'
  if (status === 'UNAVAILABLE') return 'info'
  return 'success'
}

function formatBytes(value) {
  const bytes = Number(value || 0)
  if (!bytes) return '-'
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(2)} MB`
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${bytes} B`
}

function counterItems(map) {
  return Object.entries(map || {}).map(([key, value]) => ({ key, value }))
}

const counterGroups = computed(() => [
  { label: '限流', items: counterItems(metrics.limits) },
  { label: '回退', items: counterItems(metrics.fallbacks) },
  { label: '工具调用', items: counterItems(metrics.tools) },
  { label: 'Agent', items: counterItems(metrics.agents) },
])

function formatRate(value) {
  if (value === null || value === undefined) return '-'
  return `${(Number(value) * 100).toFixed(2)}%`
}

function formatLatency(value) {
  if (value === null || value === undefined) return '-'
  return `${Math.round(Number(value))} ms`
}

function formatCost(value) {
  if (value === null || value === undefined) return '-'
  return `$${Number(value).toFixed(6)}`
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || error?.response?.data?.message || error?.message || fallback
}

async function load() {
  loading.value = true
  try {
    const data = await getAiRuntimeMetrics()
    Object.assign(metrics, data || {})
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载运行时指标失败'))
  } finally {
    loading.value = false
  }
}

onMounted(load)

defineExpose({ reload: load })
</script>

<style scoped>
.metrics-panel {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.metrics-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 24px;
  margin: 4px 0 8px;
}

.metrics-stat {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.metrics-stat-value {
  font-size: 14px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.metrics-stat-time {
  font-size: 12px;
  font-weight: 400;
}

.metrics-hint {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  padding: 6px 10px;
  border-radius: 6px;
  background: var(--el-fill-color-lighter);
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.metrics-section-title {
  margin: 12px 0 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.metrics-counters {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
  margin-top: 12px;
}

.metrics-counter-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.metrics-counter-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.metrics-counter-tag {
  font-size: 11px;
}

.metrics-queue-sources {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;
}

.metrics-alert {
  margin-top: 6px;
}

.metrics-muted {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
