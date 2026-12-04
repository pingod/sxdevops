<template>
  <div class="usage-panel">
    <div class="section-toolbar">
      <div class="toolbar-head">
        <span class="toolbar-title">AI 用量与预算</span>
        <span class="toolbar-desc">累计请求与 Token、状态与场景分布、提供商/模型成本明细，以及当日估算成本占日预算的比例；只读落库用量，不触达模型</span>
      </div>
      <el-button size="small" :loading="loading" @click="load">刷新</el-button>
    </div>

    <el-alert
      v-if="summary.budget_alert"
      :title="`今日估算成本已达预算的 ${summary.budget_percent}%，请检查模型调用或调整 AI_DAILY_BUDGET_USD。`"
      type="warning"
      :closable="false"
      show-icon
      class="usage-budget-alert"
    />

    <div class="usage-stats">
      <div class="usage-stat">
        <span class="usage-stat-label">累计请求</span>
        <span class="usage-stat-value">{{ summary.total_requests || 0 }}</span>
      </div>
      <div class="usage-stat">
        <span class="usage-stat-label">累计 Token</span>
        <span class="usage-stat-value">{{ summary.total_tokens || 0 }}</span>
      </div>
      <div class="usage-stat">
        <span class="usage-stat-label">平均延迟</span>
        <span class="usage-stat-value">{{ formatLatency(summary.avg_latency_ms) }}</span>
      </div>
      <div class="usage-stat">
        <span class="usage-stat-label">今日成本</span>
        <span class="usage-stat-value">{{ formatCost(summary.daily_estimated_cost_usd) }}</span>
      </div>
      <div class="usage-stat">
        <span class="usage-stat-label">预算占比</span>
        <span class="usage-stat-value" :class="{ 'is-alert': summary.budget_alert }">
          {{ summary.budget_usd ? `${summary.budget_percent}%` : '未配置预算' }}
        </span>
      </div>
    </div>

    <div class="usage-breakdown">
      <div class="usage-breakdown-group">
        <span class="usage-breakdown-label">状态分布</span>
        <template v-if="statusItems.length">
          <el-tag
            v-for="item in statusItems"
            :key="item.key"
            size="small"
            :type="item.key === 'success' ? 'success' : 'warning'"
            effect="plain"
          >
            {{ item.key }} · {{ item.value }}
          </el-tag>
        </template>
        <span v-else class="usage-muted">暂无调用</span>
      </div>
      <div class="usage-breakdown-group">
        <span class="usage-breakdown-label">场景分布</span>
        <template v-if="sceneItems.length">
          <el-tag v-for="item in sceneItems" :key="item.key" size="small" effect="plain">
            {{ item.key }} · {{ item.value }}
          </el-tag>
        </template>
        <span v-else class="usage-muted">暂无调用</span>
      </div>
    </div>

    <div class="usage-section-title">提供商与模型成本</div>
    <el-table :data="providerRows" stripe size="small" class="console-table" empty-text="暂无用量记录">
      <el-table-column label="提供商 / 模型" min-width="240">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.model_name || row.model_id }}</span>
            <span class="netops-device-sub">{{ row.provider_name }} · {{ row.model_code || row.model_id }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="requests" label="请求数" width="90" />
      <el-table-column label="错误率" width="100">
        <template #default="{ row }">{{ formatRate(row.error_rate) }}</template>
      </el-table-column>
      <el-table-column label="Token" width="130">
        <template #default="{ row }">
          {{ Number(row.input_tokens || 0) + Number(row.output_tokens || 0) }}
        </template>
      </el-table-column>
      <el-table-column label="估算成本" width="120">
        <template #default="{ row }">{{ formatCost(row.estimated_cost_usd) }}</template>
      </el-table-column>
      <el-table-column label="平均延迟" width="110">
        <template #default="{ row }">{{ formatLatency(row.avg_latency_ms) }}</template>
      </el-table-column>
    </el-table>

    <div class="usage-summary">
      累计估算成本 {{ formatCost(summary.estimated_cost_usd) }}；成本明细最多展示 200 条，按成本倒序。
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getAIUsageSummary } from '@/api/modules/netops'

const loading = ref(false)
const summary = reactive({
  total_requests: 0,
  total_input_tokens: 0,
  total_output_tokens: 0,
  total_tokens: 0,
  avg_latency_ms: 0,
  status_breakdown: {},
  scene_breakdown: {},
  estimated_cost_usd: 0,
  daily_estimated_cost_usd: 0,
  budget_usd: 0,
  budget_percent: 0,
  budget_alert: false,
  providers: [],
})

const providerRows = computed(() => summary.providers || [])

function entries(map) {
  return Object.entries(map || {}).map(([key, value]) => ({ key, value }))
}

const statusItems = computed(() => entries(summary.status_breakdown))
const sceneItems = computed(() => entries(summary.scene_breakdown))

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
    const data = await getAIUsageSummary()
    Object.assign(summary, data || {})
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载用量总览失败'))
  } finally {
    loading.value = false
  }
}

onMounted(load)

defineExpose({ reload: load })
</script>

<style scoped>
.usage-panel {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.usage-budget-alert {
  margin-bottom: 8px;
}

.usage-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 24px;
  margin: 4px 0 8px;
}

.usage-stat {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.usage-stat-value {
  font-size: 14px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.usage-stat-value.is-alert {
  color: var(--el-color-warning);
}

.usage-breakdown {
  display: flex;
  flex-wrap: wrap;
  gap: 24px;
  margin-bottom: 8px;
}

.usage-breakdown-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.usage-breakdown-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.usage-section-title {
  margin: 8px 0 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.usage-summary {
  margin-top: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.usage-muted {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
