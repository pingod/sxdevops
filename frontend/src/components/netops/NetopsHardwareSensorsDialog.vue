<template>
  <el-dialog
    v-model="visible"
    :title="`硬件传感器 · ${device.hostname || device.ip_address || ''}`"
    width="1040px"
    destroy-on-close
    class="netops-hardware-dialog"
  >
    <div class="hardware-toolbar">
      <div class="hardware-toolbar-left">
        <el-select
          v-model="componentClass"
          size="small"
          style="width: 168px"
          clearable
          placeholder="全部部件类别"
          @change="reloadSensors"
        >
          <el-option
            v-for="option in componentOptions"
            :key="option.value"
            :label="option.label"
            :value="option.value"
          />
        </el-select>
        <el-switch
          v-model="includeRetired"
          size="small"
          active-text="包含已退役"
          @change="reloadSensors"
        />
      </div>
      <div class="hardware-toolbar-right">
        <span class="hardware-hint">
          共 {{ sensors.length }} 个传感器 · 覆盖 {{ capabilities.length }} 项
        </span>
        <el-button size="small" :loading="loading" @click="loadAll">刷新</el-button>
      </div>
    </div>

    <div v-if="statusSummary" class="hardware-status-strip">
      <template v-if="statusSummary.has_data">
        <div
          v-for="item in statusSummary.components || []"
          :key="item.key"
          class="hardware-status-item"
        >
          <span class="hardware-status-name">{{ item.name }}</span>
          <el-tag size="small" :type="componentStatusType(item.status)" effect="plain">
            {{ item.label }}
          </el-tag>
          <span class="hardware-hint">{{ item.detail }}</span>
        </div>
      </template>
      <div v-else class="hardware-status-item">
        <el-tag size="small" type="info" effect="plain">未采集</el-tag>
        <span class="hardware-hint">{{ statusSummary.summary }}</span>
      </div>
    </div>

    <el-tabs v-model="activeTab" class="hardware-tabs">
      <el-tab-pane :label="`传感器（${sensors.length}）`" name="sensors">
        <div class="hardware-class-strip">
          <el-tag
            v-for="entry in classCounts"
            :key="entry.key"
            size="small"
            :type="entry.key === componentClass ? 'primary' : 'info'"
            effect="plain"
            class="hardware-class-tag"
            @click="selectClass(entry.key)"
          >
            {{ classLabel(entry.key) }} {{ entry.count }}
          </el-tag>
          <span v-if="!classCounts.length" class="hardware-hint">暂无传感器数据</span>
        </div>
        <el-table :data="sensors" size="small" max-height="420" border>
          <el-table-column prop="sensor_name" label="传感器" min-width="150" show-overflow-tooltip />
          <el-table-column label="部件类别" width="110">
            <template #default="{ row }">{{ classLabel(row.component_class) }}</template>
          </el-table-column>
          <el-table-column prop="measurement_type" label="测量" width="110" show-overflow-tooltip />
          <el-table-column label="最新值" width="120">
            <template #default="{ row }">
              {{ formatValue(row.last_value) }}<span v-if="row.unit" class="hardware-unit">{{ row.unit }}</span>
            </template>
          </el-table-column>
          <el-table-column label="质量" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="qualityType(row.last_quality)" effect="plain">
                {{ row.last_quality || '-' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="生命周期" width="96">
            <template #default="{ row }">{{ lifecycleLabel(row.lifecycle_status) }}</template>
          </el-table-column>
          <el-table-column label="发现状态" width="100">
            <template #default="{ row }">{{ discoveryLabel(row.discovery_status) }}</template>
          </el-table-column>
          <el-table-column label="最近采样" width="160">
            <template #default="{ row }">{{ formatTime(row.last_sample_at) }}</template>
          </el-table-column>
          <template #empty>
            <el-empty description="该设备尚未发现硬件传感器" :image-size="70" />
          </template>
        </el-table>
      </el-tab-pane>

      <el-tab-pane :label="`采集覆盖（${capabilities.length}）`" name="capabilities">
        <el-table :data="capabilities" size="small" max-height="420" border>
          <el-table-column prop="source_type" label="来源" width="130" show-overflow-tooltip />
          <el-table-column label="部件类别" width="120">
            <template #default="{ row }">{{ classLabel(row.component_class) }}</template>
          </el-table-column>
          <el-table-column label="最近状态" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="statusType(row.last_status)" effect="plain">
                {{ statusLabel(row.last_status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="覆盖完整" width="96">
            <template #default="{ row }">
              <el-tag size="small" :type="row.coverage_complete ? 'success' : 'warning'" effect="plain">
                {{ row.coverage_complete ? '是' : '否' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="active_sensor_count" label="在用" width="76" />
          <el-table-column prop="last_discovered_count" label="本次发现" width="90" />
          <el-table-column prop="rule_version" label="规则版本" width="100" show-overflow-tooltip />
          <el-table-column label="最近成功" width="160">
            <template #default="{ row }">{{ formatTime(row.last_success_at) }}</template>
          </el-table-column>
          <el-table-column label="原因" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">{{ row.reason || row.reason_code || '-' }}</template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无采集覆盖记录" :image-size="70" />
          </template>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="发现诊断" name="diagnostic">
        <div class="hardware-toolbar">
          <div class="hardware-toolbar-left">
            <el-tag v-if="diagnostic" size="small" :type="diagnosticTagType(diagnostic.state)" effect="plain">
              {{ diagnostic.state_label || diagnostic.state }}
            </el-tag>
            <span class="hardware-hint">只读取已保存库存，不触发即时采集。</span>
          </div>
          <div class="hardware-toolbar-right">
            <el-button size="small" :loading="diagLoading" @click="loadDiagnostic">刷新诊断</el-button>
          </div>
        </div>

        <template v-if="diagnostic">
          <el-alert
            :type="diagnosticTagType(diagnostic.state)"
            :closable="false"
            show-icon
            :title="diagnostic.message || '暂无诊断说明'"
            :description="diagnostic.generated_at ? `生成时间：${formatTime(diagnostic.generated_at)}` : ''"
          />

          <el-descriptions :column="3" size="small" border class="hardware-diag-meta">
            <el-descriptions-item label="最近发现">
              {{ formatTime(diagnostic.collection?.last_discovered) }}
            </el-descriptions-item>
            <el-descriptions-item label="最近轮询">
              {{ formatTime(diagnostic.collection?.last_polled) }}
            </el-descriptions-item>
            <el-descriptions-item label="采样间隔">
              {{ diagnostic.collection?.poll_interval_seconds != null ? `${diagnostic.collection.poll_interval_seconds} 秒` : '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="过期阈值">
              {{ diagnostic.collection?.stale_after_seconds != null ? `${diagnostic.collection.stale_after_seconds} 秒` : '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="传感器">
              {{ diagnostic.active_sensor_count || 0 }} / {{ diagnostic.sensor_count || 0 }} 在用
            </el-descriptions-item>
            <el-descriptions-item label="省略">
              {{ diagnostic.omitted_sensor_count || 0 }} 条
            </el-descriptions-item>
          </el-descriptions>

          <div class="hardware-diag-section-title">分组摘要</div>
          <el-table :data="diagnostic.groups || []" size="small" max-height="240" border>
            <el-table-column label="来源" width="130" show-overflow-tooltip>
              <template #default="{ row }">{{ row.source_type || row.source || '-' }}</template>
            </el-table-column>
            <el-table-column label="部件类别" width="110">
              <template #default="{ row }">{{ classLabel(row.component_class) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="96">
              <template #default="{ row }">
                <el-tag size="small" :type="groupStatusType(row.status)" effect="plain">
                  {{ groupStatusLabel(row.status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="entity_count" label="实体" width="70" />
            <el-table-column prop="active_count" label="在用" width="70" />
            <el-table-column prop="fresh_count" label="新鲜" width="70" />
            <el-table-column label="最近采样" min-width="160">
              <template #default="{ row }">{{ formatTime(row.latest_sample_at) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无分组摘要" :image-size="60" />
            </template>
          </el-table>

          <div class="hardware-diag-section-title">传感器新鲜度（{{ (diagnostic.sensors || []).length }}）</div>
          <el-table :data="diagnostic.sensors || []" size="small" max-height="300" border>
            <el-table-column prop="sensor_descr" label="传感器" min-width="150" show-overflow-tooltip />
            <el-table-column label="部件类别" width="110">
              <template #default="{ row }">{{ classLabel(row.sensor_class) }}</template>
            </el-table-column>
            <el-table-column label="新鲜度" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="freshnessType(row.freshness)" effect="plain">
                  {{ freshnessLabel(row.freshness) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="采样年龄" width="100">
              <template #default="{ row }">{{ ageText(row.sample_age_seconds) }}</template>
            </el-table-column>
            <el-table-column label="质量" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="qualityType(row.quality)" effect="plain">
                  {{ row.quality || '-' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="在用" width="70">
              <template #default="{ row }">{{ row.active ? '是' : '否' }}</template>
            </el-table-column>
            <el-table-column label="最近采样" min-width="160">
              <template #default="{ row }">{{ formatTime(row.observed_at) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="该设备暂无已保存的硬件传感器" :image-size="60" />
            </template>
          </el-table>
        </template>
        <el-empty v-else-if="!diagLoading" description="打开本页签即可读取发现诊断" :image-size="70" />
      </el-tab-pane>

      <el-tab-pane :label="`发现记录（${runs.length}）`" name="runs">
        <el-table :data="runs" size="small" max-height="420" border>
          <el-table-column prop="source_type" label="来源" width="130" show-overflow-tooltip />
          <el-table-column label="部件类别" width="120">
            <template #default="{ row }">{{ classLabel(row.component_class) }}</template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="statusType(row.status)" effect="plain">
                {{ statusLabel(row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="discovered_count" label="发现数量" width="90" />
          <el-table-column label="覆盖完整" width="96">
            <template #default="{ row }">{{ row.coverage_complete ? '是' : '否' }}</template>
          </el-table-column>
          <el-table-column prop="rule_version" label="规则版本" width="100" show-overflow-tooltip />
          <el-table-column label="开始" width="160">
            <template #default="{ row }">{{ formatTime(row.started_at) }}</template>
          </el-table-column>
          <el-table-column label="结束" width="160">
            <template #default="{ row }">{{ formatTime(row.finished_at) }}</template>
          </el-table-column>
          <el-table-column label="原因" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">{{ row.reason || row.reason_code || '-' }}</template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无硬件发现记录" :image-size="70" />
          </template>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <template #footer>
      <span class="hardware-footer">
        <span v-if="loadedAt">加载时间：{{ formatTime(loadedAt) }}</span>
        <span v-else>数据来自最近的 SNMP 硬件发现结果，不会实时向设备发起采集。</span>
      </span>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  getDeviceHardwareDiagnostic,
  getDeviceHardwareStatus,
  listDeviceHardwareCapabilities,
  listDeviceHardwareDiscoveryRuns,
  listDeviceHardwareSensors,
} from '@/api/modules/netops'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  device: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const componentLabels = {
  processor: 'CPU',
  memory_pool: '内存',
  temperature: '温度',
  fan: '风扇',
  power_supply: '电源',
  optical_power: '光模块',
  wireless_access_point: '无线 AP',
  storage: '存储',
  battery: '电池',
  voltage: '电压',
  current: '电流',
  humidity: '湿度',
  other: '其他',
}

const activeTab = ref('sensors')
const componentClass = ref('')
const includeRetired = ref(false)
const loading = ref(false)
const loadedAt = ref('')
const sensors = ref([])
const capabilities = ref([])
const runs = ref([])
const statusSummary = ref(null)
const diagnostic = ref(null)
const diagLoading = ref(false)

const componentOptions = computed(() => {
  const seen = new Set()
  const options = []
  for (const item of [...sensors.value, ...capabilities.value]) {
    const value = item?.component_class
    if (!value || seen.has(value)) continue
    seen.add(value)
    options.push({ value, label: classLabel(value) })
  }
  return options.sort((left, right) => left.label.localeCompare(right.label, 'zh-CN'))
})

const classCounts = computed(() => {
  const counts = {}
  for (const item of sensors.value) {
    const key = item?.component_class || 'other'
    counts[key] = (counts[key] || 0) + 1
  }
  return Object.entries(counts)
    .map(([key, count]) => ({ key, count }))
    .sort((left, right) => right.count - left.count)
})

watch(
  () => props.modelValue,
  (value) => {
    if (!value) return
    activeTab.value = 'sensors'
    componentClass.value = ''
    includeRetired.value = false
    sensors.value = []
    capabilities.value = []
    runs.value = []
    statusSummary.value = null
    diagnostic.value = null
    loadedAt.value = ''
    loadAll()
  },
)

watch(activeTab, (value) => {
  if (value === 'diagnostic' && !diagnostic.value) loadDiagnostic()
})

async function loadAll() {
  if (!props.device?.id || loading.value) return
  loading.value = true
  try {
    const [sensorData, capabilityData, runData, statusData] = await Promise.all([
      listDeviceHardwareSensors(props.device.id, sensorParams()),
      listDeviceHardwareCapabilities(props.device.id),
      listDeviceHardwareDiscoveryRuns(props.device.id, { limit: 50 }),
      getDeviceHardwareStatus(props.device.id).catch(() => null),
    ])
    sensors.value = sensorData?.items || []
    capabilities.value = capabilityData?.items || []
    runs.value = runData?.items || []
    statusSummary.value = statusData || null
    loadedAt.value = new Date().toISOString()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '读取硬件传感器失败')
  } finally {
    loading.value = false
  }
}

async function loadDiagnostic() {
  if (!props.device?.id || diagLoading.value) return
  diagLoading.value = true
  try {
    diagnostic.value = await getDeviceHardwareDiagnostic(props.device.id)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '读取硬件发现诊断失败')
  } finally {
    diagLoading.value = false
  }
}

async function reloadSensors() {
  if (!props.device?.id) return
  loading.value = true
  try {
    const data = await listDeviceHardwareSensors(props.device.id, sensorParams())
    sensors.value = data?.items || []
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '读取硬件传感器失败')
  } finally {
    loading.value = false
  }
}

function sensorParams() {
  const params = {}
  if (componentClass.value) params.component_class = componentClass.value
  if (includeRetired.value) params.include_retired = true
  return params
}

function selectClass(value) {
  componentClass.value = componentClass.value === value ? '' : value
  reloadSensors()
}

function classLabel(value) {
  if (!value) return '-'
  return componentLabels[value] || value
}

function lifecycleLabel(value) {
  return { active: '在用', retired: '已退役', disabled: '已停用' }[value] || value || '-'
}

function discoveryLabel(value) {
  return { discovered: '已发现', pending: '待确认', missing: '缺失', ignored: '已忽略' }[value] || value || '-'
}

function statusLabel(value) {
  return { success: '成功', partial: '部分成功', failed: '失败', skipped: '已跳过' }[value] || value || '-'
}

function statusType(value) {
  if (value === 'success') return 'success'
  if (value === 'partial' || value === 'skipped') return 'warning'
  if (value === 'failed') return 'danger'
  return 'info'
}

function componentStatusType(value) {
  if (value === 'ok') return 'success'
  if (value === 'warning' || value === 'unknown') return 'warning'
  if (value === 'failed') return 'danger'
  return 'info'
}

function diagnosticTagType(state) {
  if (state === 'available') return 'success'
  if (state === 'metadata_only' || state === 'pending') return 'warning'
  if (state === 'unavailable') return 'danger'
  return 'info'
}

function groupStatusType(value) {
  if (value === 'available') return 'success'
  if (value === 'stale' || value === 'unknown') return 'warning'
  if (value === 'missing') return 'info'
  return 'info'
}

function groupStatusLabel(value) {
  return { available: '可用', stale: '过期', unknown: '未知', missing: '缺失' }[value] || value || '-'
}

function freshnessType(value) {
  if (value === 'fresh') return 'success'
  if (value === 'stale') return 'warning'
  return 'info'
}

function freshnessLabel(value) {
  return { fresh: '新鲜', stale: '过期', unknown: '未知' }[value] || value || '-'
}

function ageText(value) {
  if (value === null || value === undefined) return '-'
  const seconds = Number(value)
  if (!Number.isFinite(seconds)) return '-'
  if (seconds < 60) return `${Math.round(seconds)} 秒`
  if (seconds < 3600) return `${Math.round(seconds / 60)} 分钟`
  return `${(seconds / 3600).toFixed(1)} 小时`
}

function qualityType(value) {
  if (value === 'good') return 'success'
  if (value === 'stale' || value === 'unknown') return 'warning'
  if (value === 'bad' || value === 'error') return 'danger'
  return 'info'
}

function formatValue(value) {
  if (value === null || value === undefined || value === '') return '-'
  if (typeof value === 'number') {
    return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(3)))
  }
  return String(value)
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { hour12: false })
}
</script>

<style scoped>
.hardware-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}

.hardware-toolbar-left,
.hardware-toolbar-right,
.hardware-class-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.hardware-hint,
.hardware-footer {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.hardware-class-strip {
  margin-bottom: 8px;
}

.hardware-status-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  padding: 8px 12px;
  margin-bottom: 10px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 6px;
  background: var(--el-fill-color-lighter);
}

.hardware-status-item {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}

.hardware-status-name {
  font-weight: 600;
  color: var(--el-text-color-regular);
}

.hardware-diag-meta {
  margin: 10px 0;
}

.hardware-diag-section-title {
  margin: 14px 0 6px;
  font-size: 13px;
  font-weight: 600;
}

.hardware-class-tag {
  cursor: pointer;
}

.hardware-unit {
  margin-left: 2px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.hardware-footer {
  margin-right: 12px;
}
</style>
