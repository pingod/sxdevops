<template>
  <el-dialog
    v-model="visible"
    :title="`运营数据 · ${device.hostname || device.ip_address || ''}`"
    width="980px"
    destroy-on-close
    class="netops-opdata-dialog"
  >
    <div class="opdata-toolbar">
      <div class="opdata-presets">
        <span class="opdata-toolbar-label">常用组合</span>
        <el-button
          v-for="preset in presets"
          :key="preset.key"
          size="small"
          plain
          @click="applyPreset(preset)"
        >
          {{ preset.label }}
        </el-button>
        <el-button size="small" link type="primary" @click="selectedCategories = []">清空</el-button>
      </div>
      <div class="opdata-options">
        <el-select v-model="authRole" size="small" style="width: 132px">
          <el-option label="自动（优先普通）" value="auto" />
          <el-option label="管理凭据" value="admin" />
          <el-option label="普通凭据" value="normal" />
        </el-select>
        <el-switch v-model="includeRaw" size="small" active-text="附带原始输出" />
        <el-button
          type="primary"
          size="small"
          :loading="loading"
          :disabled="!selectedCategories.length"
          @click="collect"
        >
          {{ loading ? '采集中…' : '开始采集' }}
        </el-button>
      </div>
    </div>

    <div class="opdata-groups">
      <div v-for="group in groups" :key="group.label" class="opdata-group">
        <div class="opdata-group-head">
          <span>{{ group.label }}</span>
          <span class="opdata-group-count">{{ group.keys.length }}</span>
        </div>
        <el-checkbox-group v-model="selectedCategories">
          <el-checkbox
            v-for="key in group.keys"
            :key="key"
            :value="key"
            class="opdata-checkbox"
          >
            {{ labels[key] || key }}
          </el-checkbox>
        </el-checkbox-group>
      </div>
    </div>

    <div class="opdata-hint">
      选中 {{ selectedCategories.length }} / {{ maxCategories }} 个分类；分类越多、设备响应越慢，采集耗时越长。
      命令均为只读 show 命令，认证角色由设备凭据中心解析。
    </div>

    <el-alert
      v-if="result"
      class="opdata-summary"
      :type="summaryAlertType"
      :closable="false"
      show-icon
      :title="summaryTitle"
      :description="summaryDescription"
    />

    <el-collapse v-if="result?.categories?.length" v-model="activeCategories" class="opdata-results">
      <el-collapse-item
        v-for="category in result.categories"
        :key="category.key"
        :name="category.key"
      >
        <template #title>
          <div class="opdata-result-head">
            <span class="opdata-result-title">{{ category.label }}</span>
            <el-tag size="small" :type="category.success ? 'success' : 'danger'">
              {{ category.success ? '成功' : '失败' }}
            </el-tag>
            <span class="opdata-result-meta">
              {{ category.count }} 条 · {{ parseStatusLabel(category.parse_status) }}
            </span>
            <el-tag v-if="category.truncated" size="small" type="warning">已截断</el-tag>
          </div>
        </template>

        <el-alert
          v-if="category.error || category.message"
          type="warning"
          :closable="false"
          show-icon
          :title="category.error || category.message"
        />

        <div v-if="category.commands?.length" class="opdata-commands">
          <span class="opdata-toolbar-label">命令</span>
          <code v-for="command in category.commands" :key="command">{{ command }}</code>
        </div>

        <el-table
          v-if="category.records?.length"
          :data="category.records"
          size="small"
          max-height="360"
          border
        >
          <el-table-column
            v-for="field in category.fields"
            :key="field"
            :prop="field"
            :label="field"
            min-width="120"
            show-overflow-tooltip
          >
            <template #default="{ row }">{{ formatCell(row[field]) }}</template>
          </el-table-column>
        </el-table>
        <el-empty
          v-else
          :description="emptyDescription(category)"
          :image-size="56"
        />

        <div v-if="category.truncated" class="opdata-truncated">
          仅展示前 {{ category.records.length }} 条，共 {{ category.record_total }} 条。
        </div>

        <el-collapse v-if="category.raw_outputs?.length" class="opdata-raw">
          <el-collapse-item
            v-for="(raw, index) in category.raw_outputs"
            :key="index"
            :title="`原始输出 · ${raw.command || `#${index + 1}`}`"
            :name="`${category.key}-${index}`"
          >
            <pre>{{ raw.output }}</pre>
            <div v-if="raw.truncated" class="opdata-truncated">原始输出已截断。</div>
          </el-collapse-item>
        </el-collapse>
      </el-collapse-item>
    </el-collapse>

    <el-empty v-else-if="!loading" description="选择分类后开始采集，结果按分类折叠展示。" :image-size="80" />

    <template #footer>
      <span class="opdata-footer">
        <span v-if="result?.collected_at">采集时间：{{ formatTime(result.collected_at) }}</span>
        <span v-else>采集可能持续数分钟，请保持页面打开。</span>
      </span>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { collectDeviceOperationalData } from '@/api/modules/netops'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  device: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const maxCategories = 12
const groups = [
  {
    label: '基础信息',
    keys: ['version', 'uptime', 'clock', 'environment', 'fan', 'power'],
  },
  {
    label: '接口与邻居',
    keys: ['interfaces', 'interface_description', 'neighbors', 'transceiver', 'eth_trunk', 'stack'],
  },
  { label: '二层', keys: ['vlan', 'mac_table', 'stp'] },
  {
    label: '三层与路由',
    keys: ['arp', 'routing_table', 'bgp', 'bgp_routes', 'ospf', 'eigrp', 'isis', 'rip', 'bfd'],
  },
  { label: '运维日志', keys: ['ntp', 'logs'] },
]
const labels = {
  version: '版本信息',
  uptime: '运行时长',
  clock: '时钟',
  environment: '环境温湿度',
  fan: '风扇',
  power: '电源',
  interfaces: '接口状态',
  interface_description: '接口描述',
  neighbors: 'LLDP 邻居',
  transceiver: '光模块',
  eth_trunk: '链路聚合',
  stack: '堆叠',
  vlan: 'VLAN',
  mac_table: 'MAC 表',
  stp: '生成树',
  arp: 'ARP 表',
  routing_table: '路由表',
  bgp: 'BGP 邻居',
  bgp_routes: 'BGP 路由',
  ospf: 'OSPF 邻居',
  eigrp: 'EIGRP 邻居',
  isis: 'IS-IS 邻居',
  rip: 'RIP',
  bfd: 'BFD 会话',
  ntp: 'NTP',
  logs: '运行日志',
}
const defaults = ['version', 'uptime', 'interfaces', 'neighbors', 'arp', 'mac_table', 'vlan']
const presets = [
  { key: 'baseline', label: '基础巡检', categories: defaults },
  {
    key: 'interface',
    label: '接口与邻居',
    categories: ['interfaces', 'interface_description', 'neighbors', 'transceiver', 'eth_trunk', 'stack'],
  },
  {
    key: 'routing',
    label: '路由协议',
    categories: ['arp', 'routing_table', 'bgp', 'bgp_routes', 'ospf', 'eigrp', 'isis', 'rip', 'bfd'],
  },
  { key: 'environment', label: '设备环境', categories: ['environment', 'fan', 'power', 'ntp', 'logs'] },
]

const selectedCategories = ref([...defaults])
const authRole = ref('auto')
const includeRaw = ref(false)
const loading = ref(false)
const result = ref(null)
const activeCategories = ref([])

const summaryAlertType = computed(() => {
  if (!result.value?.summary?.failed_categories) return 'success'
  return result.value.summary.successful_categories ? 'warning' : 'error'
})
const summaryTitle = computed(() => {
  const summary = result.value?.summary
  if (!summary) return ''
  return `采集 ${summary.category_count} 个分类，成功 ${summary.successful_categories}，失败 ${summary.failed_categories}，共 ${summary.total_records} 条记录`
})
const summaryDescription = computed(() => {
  const summary = result.value?.summary
  if (!summary) return ''
  const truncated = summary.truncated_categories?.length
    ? `；已截断分类：${summary.truncated_categories.join('、')}`
    : ''
  return `认证角色：${authRoleLabel(result.value?.auth_role)}${truncated}`
})

watch(
  () => props.modelValue,
  (value) => {
    if (!value) return
    selectedCategories.value = [...defaults]
    authRole.value = 'auto'
    includeRaw.value = false
    result.value = null
    activeCategories.value = []
  },
)

function applyPreset(preset) {
  selectedCategories.value = [...preset.categories].slice(0, maxCategories)
}

async function collect() {
  if (!props.device?.id || loading.value) return
  if (!selectedCategories.value.length) {
    ElMessage.warning('请选择至少一个分类')
    return
  }
  if (selectedCategories.value.length > maxCategories) {
    ElMessage.warning(`一次最多采集 ${maxCategories} 个分类`)
    return
  }
  loading.value = true
  try {
    result.value = await collectDeviceOperationalData(props.device.id, {
      categories: [...selectedCategories.value],
      auth_role: authRole.value,
      include_raw: includeRaw.value,
    })
    activeCategories.value = (result.value?.categories || [])
      .filter((category) => category.success)
      .slice(0, 3)
      .map((category) => category.key)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '运营数据采集失败')
  } finally {
    loading.value = false
  }
}

function authRoleLabel(value) {
  return { auto: '自动（优先普通）', admin: '管理凭据', normal: '普通凭据' }[value] || value || '-'
}

function parseStatusLabel(value) {
  return {
    matched: '解析成功',
    no_data: '无数据',
    unmatched: '未匹配模板',
    unsupported_by_platform: '平台不支持',
    failed: '采集失败',
  }[value] || value || '-'
}

function emptyDescription(category) {
  if (!category.success) return category.error || '该分类采集失败'
  if (category.parse_status === 'unsupported_by_platform') return '当前平台未配置该分类命令'
  if (category.parse_status === 'unmatched') return '已取到输出，但没有匹配的解析模板'
  return '该分类没有返回记录'
}

function formatCell(value) {
  if (value === null || value === undefined || value === '') return '-'
  if (typeof value === 'object') return JSON.stringify(value)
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
.opdata-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}

.opdata-presets,
.opdata-options,
.opdata-commands {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.opdata-toolbar-label {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.opdata-groups {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 16px;
  padding: 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
}

.opdata-group-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 4px;
  font-size: 12px;
  font-weight: 600;
  color: var(--el-text-color-secondary);
}

.opdata-group-count {
  font-weight: 400;
}

.opdata-checkbox {
  width: 148px;
  margin-right: 0;
}

.opdata-hint,
.opdata-truncated {
  margin-top: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.opdata-summary {
  margin: 12px 0;
}

.opdata-results {
  margin-top: 8px;
}

.opdata-result-head {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.opdata-result-title {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.opdata-result-meta {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.opdata-commands {
  margin-bottom: 8px;
  font-size: 12px;
}

.opdata-commands code {
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--el-fill-color);
  color: var(--el-text-color-regular);
}

.opdata-raw {
  margin-top: 10px;
}

.opdata-raw pre {
  margin: 0;
  max-height: 260px;
  overflow: auto;
  padding: 10px;
  border-radius: 6px;
  background: var(--el-fill-color-dark);
  font-size: 12px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-all;
}

.opdata-footer {
  float: left;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>