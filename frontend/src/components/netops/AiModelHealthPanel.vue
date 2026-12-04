<template>
  <div class="health-panel">
    <div class="section-toolbar">
      <div class="toolbar-head">
        <span class="toolbar-title">AI 模型健康</span>
        <span class="toolbar-desc">按天汇总模型巡检成功率与延迟；探测复用生产 AI 网关，只记录状态、延迟与错误码，不保存提示词或模型输出</span>
      </div>
      <div class="health-toolbar">
        <el-select v-model="windowDays" size="small" style="width: 120px" @change="load">
          <el-option label="最近 7 天" :value="7" />
          <el-option label="最近 30 天" :value="30" />
          <el-option label="最近 90 天" :value="90" />
        </el-select>
        <el-button size="small" :loading="loading" @click="load">刷新</el-button>
        <el-button
          v-if="canManage"
          size="small"
          type="primary"
          :loading="checkingAll"
          @click="checkAll"
        >
          巡检全部
        </el-button>
      </div>
    </div>

    <div class="health-stats">
      <div class="health-stat">
        <span class="health-stat-label">整体状态</span>
        <el-tag size="small" :type="statusType(summary.overall_status)">
          {{ statusLabel(summary.overall_status) }}
        </el-tag>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">受监控模型</span>
        <span class="health-stat-value">{{ summary.monitored_service_count || 0 }} / {{ summary.service_count || 0 }}</span>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">窗口巡检</span>
        <span class="health-stat-value">{{ summary.total_check_count || 0 }} 次</span>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">窗口可用率</span>
        <span class="health-stat-value">{{ formatPercent(summary.availability_percent) }}</span>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">平均延迟</span>
        <span class="health-stat-value">{{ formatLatency(summary.avg_latency_ms) }}</span>
      </div>
    </div>

    <div class="health-hint">
      <el-icon><InfoFilled /></el-icon>
      <span>巡检按钮仅在开启 AI_ENABLED 后可用；未开启时接口返回 403，不会调用任何模型。已停用的模型与 Provider 不参与巡检。</span>
    </div>

    <el-table v-loading="loading" :data="services" stripe size="small" class="console-table">
      <el-table-column label="模型" min-width="220">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.model_name || row.model_code || row.model_id }}</span>
            <span class="netops-device-sub">{{ row.provider_name }} · {{ row.model_code || row.model_id }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="类型" width="96">
        <template #default="{ row }">
          <el-tag size="small" effect="plain">{{ row.model_type }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="当前状态" width="110">
        <template #default="{ row }">
          <el-tag size="small" :type="statusType(row.health_status)">
            {{ statusLabel(row.health_status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="窗口可用率" width="110">
        <template #default="{ row }">
          {{ formatPercent(row.window_availability_percent) }}
        </template>
      </el-table-column>
      <el-table-column label="平均延迟" width="100">
        <template #default="{ row }">
          {{ formatLatency(row.window_avg_latency_ms) }}
        </template>
      </el-table-column>
      <el-table-column label="巡检次数" width="96">
        <template #default="{ row }">
          {{ row.window_check_count || 0 }}
        </template>
      </el-table-column>
      <el-table-column label="最近巡检" width="170">
        <template #default="{ row }">
          {{ row.last_health_check_at || '-' }}
        </template>
      </el-table-column>
      <el-table-column label="时间线" min-width="180">
        <template #default="{ row }">
          <div class="health-timeline">
            <span
              v-for="bucket in row.timeline"
              :key="bucket.bucket_date"
              class="health-bucket"
              :class="`is-${bucket.status}`"
              :title="`${bucket.bucket_date} · ${statusLabel(bucket.status)} · ${bucket.check_count} 次`"
            />
          </div>
        </template>
      </el-table-column>
      <el-table-column v-if="canManage" label="操作" width="90" fixed="right">
        <template #default="{ row }">
          <el-button
            size="small"
            link
            type="primary"
            :loading="checkingId === row.model_id"
            :disabled="!row.enabled || !['chat', 'reasoning', 'embedding'].includes(row.model_type)"
            @click="checkOne(row)"
          >
            巡检
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <div class="health-summary">
      窗口 {{ summary.window_days || windowDays }} 天；时间线每格为一天，灰色表示当日无巡检记录。
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  getAiModelHealthSummary,
  runAiModelHealthCheck,
  runAiModelHealthCheckAll,
} from '@/api/modules/netops'

defineProps({
  canManage: { type: Boolean, default: false },
})

const windowDays = ref(30)
const loading = ref(false)
const checkingAll = ref(false)
const checkingId = ref('')
const summary = reactive({
  window_days: 30,
  overall_status: 'unknown',
  service_count: 0,
  monitored_service_count: 0,
  total_check_count: 0,
  availability_percent: null,
  avg_latency_ms: null,
  services: [],
})

const services = computed(() => summary.services || [])

const STATUS_LABELS = {
  healthy: '健康',
  degraded: '降级',
  unhealthy: '异常',
  unknown: '未知',
  disabled: '已停用',
  not_supported: '不支持',
}

function statusLabel(value) {
  return STATUS_LABELS[value] || value || '未知'
}

function statusType(value) {
  if (value === 'healthy') return 'success'
  if (value === 'degraded') return 'warning'
  if (value === 'unhealthy') return 'danger'
  return 'info'
}

function formatPercent(value) {
  return value === null || value === undefined ? '-' : `${value}%`
}

function formatLatency(value) {
  return value === null || value === undefined ? '-' : `${value} ms`
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || error?.response?.data?.message || error?.message || fallback
}

async function load() {
  loading.value = true
  try {
    const data = await getAiModelHealthSummary({ window_days: windowDays.value })
    Object.assign(summary, data || {})
    if (data?.window_days) windowDays.value = data.window_days
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载模型健康汇总失败'))
  } finally {
    loading.value = false
  }
}

async function checkAll() {
  checkingAll.value = true
  try {
    const result = await runAiModelHealthCheckAll()
    ElMessage.success(`巡检完成：受检 ${result?.checked || 0} 个，异常 ${result?.unhealthy || 0} 个`)
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '执行模型巡检失败'))
  } finally {
    checkingAll.value = false
  }
}

async function checkOne(row) {
  checkingId.value = row.model_id
  try {
    const result = await runAiModelHealthCheck(row.model_id)
    if (result?.success) {
      ElMessage.success(`${row.model_name || row.model_id} 巡检通过（${result.latency_ms} ms）`)
    } else {
      ElMessage.warning(`${row.model_name || row.model_id} 巡检未通过：${result?.error_code || result?.message || '未知原因'}`)
    }
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '执行模型巡检失败'))
  } finally {
    checkingId.value = ''
  }
}

onMounted(load)

defineExpose({ reload: load })
</script>

<style scoped>
.health-panel {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.health-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.health-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 24px;
  margin: 4px 0 8px;
}

.health-stat {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.health-stat-value {
  font-size: 14px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.health-hint {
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

.health-timeline {
  display: flex;
  gap: 1px;
  align-items: stretch;
  height: 14px;
}

.health-bucket {
  flex: 1;
  min-width: 2px;
  border-radius: 1px;
  background: var(--el-fill-color);
}

.health-bucket.is-healthy {
  background: var(--el-color-success);
}

.health-bucket.is-degraded {
  background: var(--el-color-warning);
}

.health-bucket.is-unhealthy {
  background: var(--el-color-danger);
}

.health-bucket.is-unknown {
  background: var(--el-fill-color-darker);
}

.health-summary {
  margin-top: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
