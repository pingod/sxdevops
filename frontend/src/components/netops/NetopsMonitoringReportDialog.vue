<template>
  <el-dialog
    v-model="visible"
    title="监控报表预览"
    width="1120px"
    top="6vh"
    destroy-on-close
  >
    <div class="report-toolbar">
      <el-radio-group v-model="reportType" size="small">
        <el-radio-button value="devices">设备资源</el-radio-button>
        <el-radio-button value="interfaces">接口流量</el-radio-button>
        <el-radio-button value="outbound">出向探测</el-radio-button>
      </el-radio-group>
      <el-input
        v-model="keyword"
        clearable
        size="small"
        :placeholder="keywordPlaceholder"
        style="width: 220px"
        @keyup.enter="reload"
        @clear="reload"
      />
      <template v-if="reportType !== 'outbound'">
        <el-select v-model="vendor" clearable filterable size="small" placeholder="厂商" style="width: 130px" @change="reload">
          <el-option v-for="item in options.vendors || []" :key="item" :label="item" :value="item" />
        </el-select>
        <el-select v-model="site" clearable filterable size="small" placeholder="站点" style="width: 130px" @change="reload">
          <el-option v-for="item in options.sites || []" :key="item" :label="item" :value="item" />
        </el-select>
        <el-select v-model="role" clearable filterable size="small" placeholder="角色" style="width: 120px" @change="reload">
          <el-option v-for="item in options.roles || []" :key="item" :label="item" :value="item" />
        </el-select>
        <el-select v-model="status" clearable size="small" placeholder="状态" style="width: 120px" @change="reload">
          <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
      </template>
      <template v-if="reportType === 'devices'">
        <el-checkbox v-model="highLoadOnly" size="small" @change="reload">仅高负荷</el-checkbox>
      </template>
      <template v-else-if="reportType === 'interfaces'">
        <el-input-number
          v-model="minUtil"
          :min="0"
          :max="100"
          :step="5"
          size="small"
          controls-position="right"
          placeholder="最低利用率"
          style="width: 130px"
          @change="reload"
        />
        <el-checkbox v-model="hasErrors" size="small" @change="reload">仅有错包</el-checkbox>
      </template>
      <template v-else>
        <el-select v-model="isp" clearable filterable size="small" placeholder="ISP / 分组" style="width: 150px" @change="reload">
          <el-option v-for="item in options.isps || []" :key="item" :label="item" :value="item" />
        </el-select>
        <el-select v-model="targetType" clearable size="small" placeholder="探测类型" style="width: 120px" @change="reload">
          <el-option v-for="item in options.target_types || []" :key="item" :label="item" :value="item" />
        </el-select>
      </template>
      <el-button size="small" @click="reload">查询</el-button>
    </div>

    <div class="report-stats">
      <div v-for="card in summaryCards" :key="card.label" class="report-stat">
        <span class="report-stat-value">{{ card.value }}</span>
        <span class="report-stat-label">{{ card.label }}</span>
      </div>
    </div>

    <el-table v-loading="loading" :data="data.items" size="small" stripe max-height="420">
      <template v-if="reportType === 'devices'">
        <el-table-column prop="hostname" label="设备" min-width="150" show-overflow-tooltip />
        <el-table-column prop="ip_address" label="管理 IP" width="120" />
        <el-table-column prop="vendor" label="厂商" width="100" />
        <el-table-column prop="role" label="角色" width="90" />
        <el-table-column prop="site_name" label="站点" width="110" show-overflow-tooltip />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">{{ deviceStatusLabel(row.status) }}</template>
        </el-table-column>
        <el-table-column label="CPU" width="80">
          <template #default="{ row }">{{ formatPercent(row.cpu_usage) }}</template>
        </el-table-column>
        <el-table-column label="内存" width="80">
          <template #default="{ row }">{{ formatPercent(row.memory_usage) }}</template>
        </el-table-column>
        <el-table-column label="温度" width="90">
          <template #default="{ row }">{{ row.temperature_str || '-' }}</template>
        </el-table-column>
        <el-table-column label="风险" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="riskTagType(row.risk_level)">{{ row.risk_level || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="采样时间" width="160">
          <template #default="{ row }">{{ formatTime(row.sample_time) }}</template>
        </el-table-column>
      </template>
      <template v-else-if="reportType === 'interfaces'">
        <el-table-column prop="hostname" label="设备" min-width="140" show-overflow-tooltip />
        <el-table-column prop="interface_name" label="接口" min-width="130" show-overflow-tooltip />
        <el-table-column prop="ip_address" label="管理 IP" width="120" />
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="row.oper_status === 'UP' ? 'success' : 'info'">
              {{ row.oper_status || '-' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="speed_str" label="速率" width="80" />
        <el-table-column label="入向" width="80">
          <template #default="{ row }">{{ formatPercent(row.in_util) }}</template>
        </el-table-column>
        <el-table-column label="出向" width="80">
          <template #default="{ row }">{{ formatPercent(row.out_util) }}</template>
        </el-table-column>
        <el-table-column label="最大利用率" width="100">
          <template #default="{ row }">{{ formatPercent(row.max_util) }}</template>
        </el-table-column>
        <el-table-column label="预警" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="riskTagType(row.alert_level)">{{ row.alert_level || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="health_status" label="健康状态" width="110" show-overflow-tooltip />
        <el-table-column label="采样时间" width="160">
          <template #default="{ row }">{{ formatTime(row.sample_time) }}</template>
        </el-table-column>
      </template>
      <template v-else>
        <el-table-column prop="name" label="探测目标" min-width="170" show-overflow-tooltip />
        <el-table-column prop="target_type" label="类型" width="90" />
        <el-table-column prop="target" label="地址" min-width="150" show-overflow-tooltip />
        <el-table-column prop="isp" label="ISP / 分组" width="120" />
        <el-table-column label="启用" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="row.is_active ? 'success' : 'info'">
              {{ row.is_active ? '启用' : '禁用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="延迟" width="100">
          <template #default="{ row }">{{ formatLatency(row.latency_ms) }}</template>
        </el-table-column>
        <el-table-column label="丢包" width="90">
          <template #default="{ row }">{{ formatPercent(row.packet_loss) }}</template>
        </el-table-column>
        <el-table-column label="健康" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="riskTagType(row.status)">{{ row.health_grade || row.status || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="采样时间" width="160">
          <template #default="{ row }">{{ formatTime(row.sample_time) }}</template>
        </el-table-column>
      </template>
      <template #empty>
        <el-empty description="当前筛选条件下没有数据" :image-size="60" />
      </template>
    </el-table>

    <div class="report-footer">
      <span class="report-generated">
        <template v-if="data.generated_at">数据生成于 {{ data.generated_at }}</template>
        <template v-else>尚未加载报表数据</template>
        · <template v-if="reportType === 'outbound'">探测结果来自最近采样，无结果时留空</template>
        <template v-else>指标来自 VictoriaMetrics，无样本时留空</template>
      </span>
      <el-pagination
        :total="data.total"
        :current-page="page"
        :page-size="pageSize"
        layout="total, prev, pager, next"
        small
        @current-change="onPageChange"
      />
    </div>

    <template #footer>
      <el-button :loading="exporting === 'xlsx'" @click="exportReport('xlsx')">导出 Excel</el-button>
      <el-button :loading="exporting === 'csv'" @click="exportReport('csv')">导出 CSV</el-button>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  exportMonitoringReport,
  getMonitoringReportData,
} from '@/api/modules/netops'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  initialKeyword: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const reportType = ref('devices')
const keyword = ref('')
const vendor = ref('')
const site = ref('')
const role = ref('')
const status = ref('')
const isp = ref('')
const targetType = ref('')
const highLoadOnly = ref(false)
const minUtil = ref(null)
const hasErrors = ref(false)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const exporting = ref('')

const data = reactive({
  summary: {},
  options: {},
  items: [],
  total: 0,
  generated_at: '',
})

const options = computed(() => data.options || {})

const keywordPlaceholder = computed(() => {
  if (reportType.value === 'outbound') return '探测名称 / 地址 / ISP'
  if (reportType.value === 'interfaces') return '设备 / IP / 接口'
  return '设备 / IP / 平台'
})

const statusOptions = computed(() => (
  reportType.value === 'devices'
    ? [
        { label: '在线', value: 'online' },
        { label: '离线', value: 'offline' },
        { label: '未知', value: 'unknown' },
      ]
    : [
        { label: 'UP', value: 'UP' },
        { label: 'DOWN', value: 'DOWN' },
        { label: 'UNKNOWN', value: 'UNKNOWN' },
      ]
))

const summaryCards = computed(() => {
  const summary = data.summary || {}
  if (reportType.value === 'devices') {
    return [
      { label: '纳管设备', value: summary.total_devices ?? 0 },
      { label: '在线设备', value: summary.online_devices ?? 0 },
      { label: '高 CPU', value: summary.high_cpu_count ?? 0 },
      { label: '高内存', value: summary.high_mem_count ?? 0 },
      { label: '平均 CPU', value: formatPercent(summary.avg_cpu) },
      { label: '平均内存', value: formatPercent(summary.avg_mem) },
    ]
  }
  if (reportType.value === 'outbound') {
    return [
      { label: '探测目标', value: summary.total_probes ?? 0 },
      { label: '启用', value: summary.active_probes ?? 0 },
      { label: '平均延迟', value: formatLatency(summary.avg_latency_ms) },
      { label: '平均丢包', value: formatPercent(summary.avg_packet_loss) },
      { label: '无采样', value: summary.no_data_probes ?? 0 },
      { label: '失败/过期', value: (summary.failed_probes ?? 0) + (summary.stale_probes ?? 0) },
    ]
  }
  return [
    { label: '接口总数', value: summary.total_interfaces ?? 0 },
    { label: 'UP', value: summary.up_interfaces ?? 0 },
    { label: 'DOWN', value: summary.down_interfaces ?? 0 },
    { label: '高利用率', value: summary.high_util_count ?? 0 },
    { label: '严重', value: summary.critical_util_count ?? 0 },
    { label: '平均利用率', value: formatPercent(summary.avg_utilization) },
  ]
})

watch(() => props.modelValue, (value) => {
  if (value) {
    keyword.value = props.initialKeyword || ''
    reload()
  }
})

watch(reportType, () => {
  status.value = ''
  isp.value = ''
  targetType.value = ''
  highLoadOnly.value = false
  minUtil.value = null
  hasErrors.value = false
  reload()
})

function formatPercent(value) {
  if (value === null || value === undefined || value === '') return '-'
  const number = Number(value)
  if (!Number.isFinite(number)) return '-'
  return `${number.toFixed(1)}%`
}

function formatLatency(value) {
  if (value === null || value === undefined || value === '') return '-'
  const number = Number(value)
  if (!Number.isFinite(number)) return '-'
  return `${number.toFixed(1)} ms`
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function deviceStatusLabel(status) {
  return {
    ONLINE: '在线',
    OFFLINE: '离线',
  }[String(status || '').toUpperCase()] || status || '-'
}

function riskTagType(level) {
  return {
    NORMAL: 'success',
    NOTICE: 'info',
    WARNING: 'warning',
    CRITICAL: 'danger',
    DEGRADED: 'danger',
    STALE: 'warning',
    DISABLED: 'info',
    NO_DATA: 'info',
  }[level] || 'info'
}

function queryParams(includePaging = true) {
  const params = { report_type: reportType.value }
  if (includePaging) {
    params.page = page.value
    params.page_size = pageSize.value
  }
  const text = keyword.value.trim()
  if (text) params.keyword = text
  if (reportType.value === 'outbound') {
    if (isp.value) params.isp = isp.value
    if (targetType.value) params.target_type = targetType.value
    return params
  }
  if (vendor.value) params.vendor = vendor.value
  if (site.value) params.site = site.value
  if (role.value) params.role = role.value
  if (status.value) params.status = status.value
  if (reportType.value === 'devices') {
    if (highLoadOnly.value) params.high_load_only = true
  } else {
    if (minUtil.value !== null && minUtil.value !== '') params.min_util = minUtil.value
    if (hasErrors.value) params.has_errors = true
  }
  return params
}

async function load() {
  loading.value = true
  try {
    const result = await getMonitoringReportData(queryParams())
    data.summary = result?.summary || {}
    data.options = result?.options || {}
    data.items = Array.isArray(result?.items) ? result.items : []
    data.total = Number(result?.total || 0)
    data.generated_at = result?.generated_at || ''
    if (result?.report_type) reportType.value = result.report_type
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '报表数据加载失败')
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

function downloadBlob(blob, filename) {
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  window.URL.revokeObjectURL(url)
}

async function exportReport(format) {
  exporting.value = format
  try {
    const params = queryParams(false)
    params.format = format
    const blob = await exportMonitoringReport(reportType.value, params)
    const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, '')
    downloadBlob(blob, `netops-${reportType.value}-report-${stamp}.${format}`)
    ElMessage.success('监控报表已导出')
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '导出监控报表失败')
  } finally {
    exporting.value = ''
  }
}
</script>

<style scoped>
.report-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 12px;
}

.report-stats {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 12px;
}

.report-stat {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 10px 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
}

.report-stat-value {
  font-size: 18px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.report-stat-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.report-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 12px;
}

.report-generated {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

@media (max-width: 900px) {
  .report-stats {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
</style>