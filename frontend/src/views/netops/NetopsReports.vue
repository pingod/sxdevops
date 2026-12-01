<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><DataAnalysis /></el-icon></span>
          <h2>运行报表</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--success': dashboard.sla_availability >= 99.9, 'audit-card--warning': dashboard.sla_availability > 0 && dashboard.sla_availability < 99.9 }">
        <div class="stat-value">{{ formatPercent(dashboard.sla_availability) }}</div>
        <div class="stat-label">SLA 可用率</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ formatMinutes(dashboard.avg_mttr_minutes) }}</div>
        <div class="stat-label">平均 MTTR</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ formatMinutes(dashboard.avg_mtta_minutes) }}</div>
        <div class="stat-label">平均 MTTA</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ trendIncidents }}</div>
        <div class="stat-label">近 14 天事件</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">运行质量趋势</span>
          <span class="toolbar-desc">趋势图固定展示最近 14 天的严重事件数与平均恢复时长，可切换统计区间。</span>
        </div>
        <div class="workbench-card-actions">
          <el-select v-model="range" style="width: 120px" @change="load">
            <el-option label="近 7 天" value="7d" />
            <el-option label="近 30 天" value="30d" />
          </el-select>
          <el-dropdown trigger="click" @command="exportReport">
            <el-button :loading="exporting">
              <el-icon><Download /></el-icon>
              导出报表
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="csv">导出 CSV</el-dropdown-item>
                <el-dropdown-item command="html">导出 HTML</el-dropdown-item>
                <el-dropdown-item command="json">导出 JSON</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>
      <div ref="trendRef" v-loading="loading" class="netops-report-chart"></div>
    </div>

    <div class="netops-report-grid">
      <div class="workbench-card release-content-card">
        <div class="section-toolbar">
          <div class="toolbar-head">
            <span class="toolbar-title">告警热点设备</span>
            <span class="toolbar-desc">近 7 天告警数量 Top 5，右侧为每日告警分布。</span>
          </div>
        </div>
        <el-table v-loading="loading" :data="dashboard.top_alerting" empty-text="近 7 天暂无告警">
          <el-table-column label="设备" min-width="180">
            <template #default="{ row }">
              <div class="netops-device-cell">
                <span class="netops-device-name">{{ row.name || '-' }}</span>
                <span class="netops-device-sub">{{ row.ip || '未登记 IP' }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="alerts" label="告警数" width="90" />
          <el-table-column prop="owner" label="负责人" min-width="120" />
          <el-table-column label="7 日分布" width="120">
            <template #default="{ row }">
              <div class="netops-report-spark">
                <span
                  v-for="(value, index) in sparkBars(row.spark)"
                  :key="index"
                  :style="{ height: `${value}%` }"
                ></span>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div class="workbench-card release-content-card">
        <div class="section-toolbar">
          <div class="toolbar-head">
            <span class="toolbar-title">资源消费 Top 5</span>
            <span class="toolbar-desc">在线设备 CPU / 内存使用率与近 24 小时接口带宽峰值。</span>
          </div>
        </div>
        <el-table v-loading="loading" :data="dashboard.top_consumers" empty-text="暂无资源指标">
          <el-table-column label="设备" min-width="180">
            <template #default="{ row }">
              <div class="netops-device-cell">
                <span class="netops-device-name">{{ row.name || '-' }}</span>
                <span class="netops-device-sub">{{ row.ip || '未登记 IP' }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="指标" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="metricTagType(row.metric)">{{ metricLabel(row.metric) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="利用率" min-width="180">
            <template #default="{ row }">
              <div class="netops-report-usage">
                <div class="bar"><i :style="{ width: `${Math.min(100, Number(row.value) || 0)}%` }"></i></div>
                <span>{{ Number(row.value || 0).toFixed(row.metric === 'BW' ? 2 : 1) }}{{ row.unit || '%' }}</span>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">报表订阅</span>
          <span class="toolbar-desc">按日或按周生成报表并推送到所选账号的通知渠道；失败自动重试，也可手动重试。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="subscriptions.loading" @click="loadSubscriptions">刷新</el-button>
          <el-button v-if="canManage" type="primary" @click="openSubscriptionDialog()">
            <el-icon><Plus /></el-icon>
            新建订阅
          </el-button>
        </div>
      </div>
      <el-table v-loading="subscriptions.loading" :data="subscriptions.items" size="small" empty-text="尚未创建报表订阅">
        <el-table-column label="订阅" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.name }}</span>
              <span class="netops-device-sub">{{ rangeLabel(row.range) }} · {{ String(row.format || '').toUpperCase() }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="计划" min-width="150">
          <template #default="{ row }">{{ scheduleLabel(row) }}</template>
        </el-table-column>
        <el-table-column label="接收人" min-width="220">
          <template #default="{ row }">
            <div class="netops-report-recipients">
              <el-tag v-for="name in row.recipients" :key="name" size="small" effect="plain">{{ name }}</el-tag>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="130">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTag(row.last_status)">{{ statusLabel(row.last_status) }}</el-tag>
            <span v-if="row.last_error" class="netops-report-run-error" :title="row.last_error">!</span>
          </template>
        </el-table-column>
        <el-table-column label="最近执行" min-width="160">
          <template #default="{ row }">{{ formatTime(row.last_run_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="250" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openRuns(row)">记录</el-button>
            <el-button v-if="canManage" link type="primary" size="small" :loading="runningId === row.id" @click="runSubscription(row)">立即执行</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openSubscriptionDialog(row)">编辑</el-button>
            <el-button v-if="canManage" link type="danger" size="small" @click="removeSubscription(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">自定义报表</span>
          <span class="toolbar-desc">选择数据集、列与筛选条件后保存，可随时运行并导出 CSV/JSON；单次最多返回 5000 行。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="custom.loading" @click="loadCustomReports">刷新</el-button>
          <el-button v-if="canManage" type="primary" @click="openCustomDialog()">
            <el-icon><Plus /></el-icon>
            新建报表
          </el-button>
        </div>
      </div>
      <el-table v-loading="custom.loading" :data="custom.items" size="small" empty-text="尚未创建自定义报表">
        <el-table-column label="报表" min-width="220">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.name }}</span>
              <span class="netops-device-sub">{{ row.description || '未填写说明' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="dataset_label" label="数据集" width="120" />
        <el-table-column label="列" width="90">
          <template #default="{ row }">{{ (row.columns || []).length }} 列</template>
        </el-table-column>
        <el-table-column label="更新" min-width="160">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="270" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="runCustomReportRow(row)">运行</el-button>
            <el-button link type="primary" size="small" @click="exportCustomReportRow(row)">导出</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openCustomDialog(row)">编辑</el-button>
            <el-button v-if="canManage" link type="danger" size="small" @click="removeCustomReport(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="customDialog.visible" :title="customDialog.id ? '编辑自定义报表' : '新建自定义报表'" width="760px">
      <el-form label-width="96px">
        <el-form-item label="名称" required>
          <el-input v-model="customDialog.name" maxlength="80" placeholder="例如 核心设备 CPU 清单" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="customDialog.description" maxlength="200" placeholder="可选" />
        </el-form-item>
        <el-form-item label="数据集">
          <el-select v-model="customDialog.dataset" style="width: 220px" @change="onCustomDatasetChange">
            <el-option v-for="item in custom.datasets" :key="item.key" :label="item.label" :value="item.key" />
          </el-select>
        </el-form-item>
        <el-form-item label="列">
          <el-checkbox-group v-model="customDialog.columns">
            <el-checkbox v-for="column in customColumns" :key="column.key" :value="column.key">
              {{ column.label }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item v-for="filter in customFilters" :key="filter.key" :label="filter.label">
          <el-select v-if="filter.type === 'enum'" v-model="customDialog.filters[filter.key]" clearable style="width: 220px">
            <el-option v-for="option in filter.options" :key="option" :label="option" :value="option" />
          </el-select>
          <el-input-number
            v-else-if="filter.type === 'number'"
            v-model="customDialog.filters[filter.key]"
            :min="filter.min || 1"
            :max="filter.max || 365"
          />
          <el-input
            v-else
            v-model="customDialog.filters[filter.key]"
            :placeholder="filter.placeholder || ''"
            style="width: 280px"
          />
        </el-form-item>
        <el-form-item label="共享">
          <el-switch v-model="customDialog.shared" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="customDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="customDialog.saving" @click="saveCustomReport">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="customRun.visible" :title="`运行结果 · ${customRun.name}`" width="78%" top="6vh">
      <div class="netops-report-runs">
        <div class="netops-device-sub">
          {{ customRun.total }} 行{{ customRun.truncated ? '（已达到 5000 行上限）' : '' }}
          · {{ formatTime(customRun.generated_at) }}
        </div>
        <el-table :data="customRun.items" size="small" max-height="440">
          <el-table-column
            v-for="column in customRun.columns"
            :key="column.key"
            :prop="column.key"
            :label="column.label"
            min-width="140"
          />
          <template #empty><el-empty description="没有符合条件的记录" :image-size="70" /></template>
        </el-table>
      </div>
    </el-dialog>

    <el-dialog v-model="subscriptionDialog.visible" :title="subscriptionDialog.id ? '编辑报表订阅' : '新建报表订阅'" width="620px">
      <el-form label-width="110px">
        <el-form-item label="名称" required>
          <el-input v-model="subscriptionDialog.name" maxlength="128" placeholder="例如 每周运行质量报表" />
        </el-form-item>
        <el-form-item label="统计范围">
          <el-radio-group v-model="subscriptionDialog.range">
            <el-radio value="7d">近 7 天</el-radio>
            <el-radio value="30d">近 30 天</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="文件格式">
          <el-select v-model="subscriptionDialog.format" style="width: 180px">
            <el-option label="CSV" value="csv" />
            <el-option label="HTML" value="html" />
            <el-option label="JSON" value="json" />
          </el-select>
        </el-form-item>
        <el-form-item label="推送频率">
          <el-radio-group v-model="subscriptionDialog.cadence">
            <el-radio value="daily">每天</el-radio>
            <el-radio value="weekly">每周</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="subscriptionDialog.cadence === 'weekly'" label="星期">
          <el-select v-model="subscriptionDialog.weekday" style="width: 180px">
            <el-option v-for="item in weekdayOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="推送时间">
          <el-time-picker
            v-model="subscriptionDialog.time"
            format="HH:mm"
            value-format="HH:mm"
            placeholder="选择时间"
            style="width: 180px"
          />
        </el-form-item>
        <el-form-item label="接收人" required>
          <el-select
            v-model="subscriptionDialog.recipients"
            multiple
            filterable
            remote
            reserve-keyword
            :remote-method="searchRecipients"
            :loading="recipientLoading"
            placeholder="搜索并选择 Django 账号"
            style="width: 100%"
          >
            <el-option
              v-for="item in recipientOptions"
              :key="item.username"
              :label="`${item.display_name}（${item.username}）`"
              :value="item.username"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="推送渠道">
          <el-checkbox-group v-model="subscriptionDialog.channels">
            <el-checkbox value="email">邮件</el-checkbox>
            <el-checkbox value="feishu">飞书</el-checkbox>
            <el-checkbox value="dingtalk">钉钉</el-checkbox>
            <el-checkbox value="wechat">企业微信</el-checkbox>
          </el-checkbox-group>
          <div class="netops-report-form-hint">留空表示跟随每个接收人自己的通知偏好。</div>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="subscriptionDialog.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="subscriptionDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="subscriptionDialog.saving" @click="saveSubscription">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="runsDrawer.visible" :title="`执行记录 · ${runsDrawer.name}`" size="720px">
      <div class="netops-report-runs">
        <div class="workbench-card-actions">
          <el-button :loading="runsDrawer.loading" @click="loadRuns">刷新</el-button>
        </div>
        <el-table v-loading="runsDrawer.loading" :data="runsDrawer.items" size="small" empty-text="暂无执行记录">
          <el-table-column label="计划时间" min-width="160">
            <template #default="{ row }">{{ formatTime(row.scheduled_for) }}</template>
          </el-table-column>
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag size="small" :type="runTag(row.status)">{{ runLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="尝试" width="90">
            <template #default="{ row }">{{ row.attempts }}/{{ row.max_attempts }}</template>
          </el-table-column>
          <el-table-column label="对象" min-width="180">
            <template #default="{ row }">
              <span class="netops-report-object" :title="row.object_key">{{ row.object_key || '-' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="错误" min-width="200">
            <template #default="{ row }">
              <span class="netops-report-run-error" :title="row.error">{{ row.error || '-' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="100" fixed="right">
            <template #default="{ row }">
              <el-button
                v-if="canManage && row.status === 'failed'"
                link
                type="primary"
                size="small"
                @click="retryRun(row)"
              >重试</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DataAnalysis, Download, Plus, RefreshRight } from '@element-plus/icons-vue'
import {
  createCustomReport,
  createReportSubscription,
  deleteCustomReport,
  deleteReportSubscription,
  exportCustomReport,
  exportReports,
  getCustomReportDatasets,
  getReportsDashboard,
  listCustomReports,
  listReportSubscriptionRuns,
  listReportSubscriptions,
  retryReportSubscriptionRun,
  runCustomReport,
  runReportSubscription,
  searchReportRecipients,
  updateCustomReport,
  updateReportSubscription,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'
import echarts from '@/lib/echarts'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.report.manage'))

const range = ref('7d')
const loading = ref(false)
const exporting = ref(false)
const trendRef = ref(null)
let chart = null

const dashboard = reactive({
  sla_availability: 0,
  avg_mttr_minutes: 0,
  avg_mtta_minutes: 0,
  incident_trend: [],
  top_alerting: [],
  top_consumers: [],
})

const weekdayOptions = [
  { value: 1, label: '周一' },
  { value: 2, label: '周二' },
  { value: 3, label: '周三' },
  { value: 4, label: '周四' },
  { value: 5, label: '周五' },
  { value: 6, label: '周六' },
  { value: 7, label: '周日' },
]

const subscriptions = reactive({ items: [], loading: false })
const subscriptionDialog = reactive({
  visible: false,
  saving: false,
  id: '',
  name: '',
  range: '7d',
  format: 'csv',
  cadence: 'daily',
  weekday: 1,
  time: '09:00',
  recipients: [],
  channels: [],
  enabled: true,
})
const recipientOptions = ref([])
const recipientLoading = ref(false)
const runningId = ref('')
const runsDrawer = reactive({
  visible: false,
  loading: false,
  subscriptionId: '',
  name: '',
  items: [],
})

const custom = reactive({ loading: false, items: [], datasets: [] })
const customDialog = reactive({
  visible: false,
  saving: false,
  id: '',
  name: '',
  description: '',
  dataset: 'devices',
  columns: [],
  filters: {},
  shared: false,
})
const customRun = reactive({
  visible: false,
  name: '',
  columns: [],
  items: [],
  total: 0,
  truncated: false,
  generated_at: '',
})
const activeDataset = computed(
  () => custom.datasets.find((item) => item.key === customDialog.dataset) || null,
)
const customColumns = computed(() => activeDataset.value?.columns || [])
const customFilters = computed(() => activeDataset.value?.filters || [])

const trendIncidents = computed(() => dashboard.incident_trend.reduce((total, item) => total + (Number(item.incidents) || 0), 0))

function formatPercent(value) {
  return `${Number(value || 0).toFixed(2)}%`
}
function formatMinutes(value) {
  const minutes = Number(value || 0)
  if (minutes >= 60) return `${(minutes / 60).toFixed(1)} 小时`
  return `${minutes.toFixed(1)} 分钟`
}
function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function metricLabel(metric) {
  const labels = { CPU: 'CPU', MEM: '内存', BW: '带宽' }
  return labels[metric] || metric || '-'
}
function metricTagType(metric) {
  const types = { CPU: 'primary', MEM: 'success', BW: 'warning' }
  return types[metric] || 'info'
}
function sparkBars(spark) {
  const values = Array.isArray(spark) ? spark.map((item) => Number(item) || 0) : []
  const max = Math.max(1, ...values)
  return values.map((item) => (item ? Math.max(12, Math.round((item / max) * 100)) : 4))
}
function rangeLabel(value) {
  return value === '30d' ? '近 30 天' : '近 7 天'
}
function scheduleLabel(row) {
  const time = `${String(row.schedule_hour ?? 0).padStart(2, '0')}:${String(row.schedule_minute ?? 0).padStart(2, '0')}`
  if (row.cadence === 'weekly') {
    const weekday = weekdayOptions.find((item) => item.value === Number(row.weekday))?.label || '周一'
    return `每周${weekday.replace('周', '')} ${time}`
  }
  return `每天 ${time}`
}
function statusLabel(value) {
  return { success: '成功', failed: '失败', running: '执行中', pending: '待执行' }[value] || (value ? value : '未执行')
}
function statusTag(value) {
  return { success: 'success', failed: 'danger', running: 'warning', pending: 'info' }[value] || 'info'
}
function runLabel(value) {
  return { success: '成功', failed: '失败', running: '执行中', pending: '待执行', cancelled: '已取消' }[value] || value || '-'
}
function runTag(value) {
  return { success: 'success', failed: 'danger', running: 'warning', pending: 'info', cancelled: 'info' }[value] || 'info'
}

function renderChart() {
  if (!chart) return
  const dates = dashboard.incident_trend.map((item) => item.date)
  const incidents = dashboard.incident_trend.map((item) => Number(item.incidents) || 0)
  const mttr = dashboard.incident_trend.map((item) => Number(item.mttr) || 0)
  chart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['事件数', 'MTTR (分钟)'], top: 0, right: 0 },
    grid: { left: 48, right: 56, top: 44, bottom: 32 },
    xAxis: {
      type: 'category',
      data: dates,
      axisTick: { show: false },
      axisLabel: { formatter: (value) => String(value || '').slice(5) },
    },
    yAxis: [
      { type: 'value', name: '事件数', minInterval: 1 },
      { type: 'value', name: 'MTTR (分钟)' },
    ],
    series: [
      {
        name: '事件数',
        type: 'bar',
        barMaxWidth: 18,
        itemStyle: { color: '#3370ff', borderRadius: [4, 4, 0, 0] },
        data: incidents,
      },
      {
        name: 'MTTR (分钟)',
        type: 'line',
        yAxisIndex: 1,
        smooth: true,
        symbolSize: 6,
        itemStyle: { color: '#ff8800' },
        areaStyle: { color: 'rgba(255, 136, 0, 0.08)' },
        data: mttr,
      },
    ],
  }, true)
}

function handleResize() {
  chart?.resize()
}

async function load() {
  loading.value = true
  try {
    const data = await getReportsDashboard({ range: range.value })
    Object.assign(dashboard, {
      sla_availability: Number(data?.sla_availability || 0),
      avg_mttr_minutes: Number(data?.avg_mttr_minutes || 0),
      avg_mtta_minutes: Number(data?.avg_mtta_minutes || 0),
      incident_trend: Array.isArray(data?.incident_trend) ? data.incident_trend : [],
      top_alerting: Array.isArray(data?.top_alerting) ? data.top_alerting : [],
      top_consumers: Array.isArray(data?.top_consumers) ? data.top_consumers : [],
    })
    await nextTick()
    renderChart()
  } catch (error) {
    // 错误提示由请求层统一处理，这里保留上一次成功数据。
  } finally {
    loading.value = false
  }
}

async function exportReport(format) {
  exporting.value = true
  try {
    const blob = await exportReports({ range: range.value, format })
    const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, '')
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `netops-report-${range.value}-${stamp}.${format}`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
    ElMessage.success('报表已开始下载')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    exporting.value = false
  }
}

async function loadSubscriptions() {
  subscriptions.loading = true
  try {
    const data = await listReportSubscriptions()
    subscriptions.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    subscriptions.items = []
  } finally {
    subscriptions.loading = false
  }
}

async function searchRecipients(keyword = '') {
  recipientLoading.value = true
  try {
    const data = await searchReportRecipients({ q: keyword, limit: 50 })
    recipientOptions.value = Array.isArray(data?.items) ? data.items : []
    const selected = subscriptionDialog.recipients
    for (const name of selected) {
      if (!recipientOptions.value.some((item) => item.username === name)) {
        recipientOptions.value.push({ username: name, display_name: name, email: '' })
      }
    }
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    recipientLoading.value = false
  }
}

function openSubscriptionDialog(row = null) {
  const [hour, minute] = row
    ? [String(row.schedule_hour ?? 9).padStart(2, '0'), String(row.schedule_minute ?? 0).padStart(2, '0')]
    : ['09', '00']
  Object.assign(subscriptionDialog, {
    visible: true,
    saving: false,
    id: row?.id || '',
    name: row?.name || '',
    range: row?.range || '7d',
    format: row?.format || 'csv',
    cadence: row?.cadence || 'daily',
    weekday: Number(row?.weekday || 1),
    time: `${hour}:${minute}`,
    recipients: Array.isArray(row?.recipients) ? [...row.recipients] : [],
    channels: Array.isArray(row?.channels) ? [...row.channels] : [],
    enabled: row ? Boolean(row.enabled) : true,
  })
  searchRecipients('')
}

function subscriptionPayload() {
  const [hour, minute] = String(subscriptionDialog.time || '09:00').split(':')
  return {
    name: subscriptionDialog.name.trim(),
    range: subscriptionDialog.range,
    format: subscriptionDialog.format,
    cadence: subscriptionDialog.cadence,
    weekday: subscriptionDialog.weekday,
    schedule_hour: Number(hour || 9),
    schedule_minute: Number(minute || 0),
    recipients: subscriptionDialog.recipients,
    channels: subscriptionDialog.channels,
    enabled: subscriptionDialog.enabled,
  }
}

async function saveSubscription() {
  const payload = subscriptionPayload()
  if (!payload.name) {
    ElMessage.warning('请填写订阅名称')
    return
  }
  if (!payload.recipients.length) {
    ElMessage.warning('请选择至少一个接收人')
    return
  }
  subscriptionDialog.saving = true
  try {
    if (subscriptionDialog.id) await updateReportSubscription(subscriptionDialog.id, payload)
    else await createReportSubscription(payload)
    subscriptionDialog.visible = false
    ElMessage.success('报表订阅已保存')
    await loadSubscriptions()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    subscriptionDialog.saving = false
  }
}

async function runSubscription(row) {
  runningId.value = row.id
  try {
    const result = await runReportSubscription(row.id)
    if (result?.status === 'success') ElMessage.success('报表已推送')
    else ElMessage.warning(result?.error || '推送未成功，可在执行记录中重试')
    await loadSubscriptions()
    if (runsDrawer.visible && runsDrawer.subscriptionId === row.id) await loadRuns()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    runningId.value = ''
  }
}

async function removeSubscription(row) {
  try {
    await ElMessageBox.confirm(`确定删除报表订阅「${row.name}」？已生成的执行记录会保留。`, '删除订阅', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await deleteReportSubscription(row.id)
    ElMessage.success('已删除')
    await loadSubscriptions()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function openRuns(row) {
  runsDrawer.visible = true
  runsDrawer.subscriptionId = row.id
  runsDrawer.name = row.name
  await loadRuns()
}

async function loadRuns() {
  if (!runsDrawer.subscriptionId) return
  runsDrawer.loading = true
  try {
    const data = await listReportSubscriptionRuns(runsDrawer.subscriptionId, { page_size: 50 })
    runsDrawer.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    runsDrawer.items = []
  } finally {
    runsDrawer.loading = false
  }
}

async function retryRun(row) {
  try {
    await retryReportSubscriptionRun(runsDrawer.subscriptionId, row.id)
    ElMessage.success('已重新排队，调度器会在一分钟内重试')
    await loadRuns()
    await loadSubscriptions()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function applyCustomDataset(key) {
  const dataset = custom.datasets.find((item) => item.key === key)
  if (!dataset) return
  customDialog.columns = [...(dataset.default_columns || [])]
  const filters = {}
  for (const filter of dataset.filters || []) {
    if (filter.type === 'number') {
      filters[filter.key] = Number(filter.default ?? filter.min ?? 1)
    } else {
      filters[filter.key] = ''
    }
  }
  customDialog.filters = filters
}

function onCustomDatasetChange(key) {
  applyCustomDataset(key)
}

function openCustomDialog(row) {
  customDialog.visible = true
  customDialog.saving = false
  if (row) {
    customDialog.id = row.id
    customDialog.name = row.name
    customDialog.description = row.description || ''
    customDialog.dataset = row.dataset
    customDialog.columns = [...(row.columns || [])]
    customDialog.filters = { ...(row.filters || {}) }
    customDialog.shared = Boolean(row.shared)
    return
  }
  customDialog.id = ''
  customDialog.name = ''
  customDialog.description = ''
  customDialog.dataset = 'devices'
  customDialog.shared = false
  applyCustomDataset('devices')
}

async function saveCustomReport() {
  if (!customDialog.name.trim()) {
    ElMessage.warning('请填写报表名称')
    return
  }
  if (!customDialog.columns.length) {
    ElMessage.warning('请至少选择一列')
    return
  }
  const filters = {}
  for (const [key, value] of Object.entries(customDialog.filters || {})) {
    if (value !== '' && value !== null && value !== undefined) filters[key] = value
  }
  const payload = {
    name: customDialog.name.trim(),
    description: customDialog.description.trim(),
    dataset: customDialog.dataset,
    columns: [...customDialog.columns],
    filters,
    shared: customDialog.shared,
  }
  customDialog.saving = true
  try {
    if (customDialog.id) {
      await updateCustomReport(customDialog.id, payload)
    } else {
      await createCustomReport(payload)
    }
    ElMessage.success(customDialog.id ? '报表已更新' : '报表已创建')
    customDialog.visible = false
    await loadCustomReports()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '保存自定义报表失败')
  } finally {
    customDialog.saving = false
  }
}

async function runCustomReportRow(row) {
  try {
    const payload = await runCustomReport(row.id)
    Object.assign(customRun, {
      visible: true,
      name: payload?.definition?.name || row.name,
      columns: payload?.columns || [],
      items: payload?.items || [],
      total: payload?.total || 0,
      truncated: Boolean(payload?.truncated),
      generated_at: payload?.generated_at || '',
    })
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '运行自定义报表失败')
  }
}

async function exportCustomReportRow(row) {
  try {
    const blob = await exportCustomReport(row.id, { format: 'csv' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `custom-report-${row.id}.csv`
    link.click()
    URL.revokeObjectURL(url)
    ElMessage.success('导出已开始')
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '导出自定义报表失败')
  }
}

async function removeCustomReport(row) {
  try {
    await ElMessageBox.confirm(`确认删除自定义报表「${row.name}」？`, '删除报表', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteCustomReport(row.id)
    ElMessage.success('报表已删除')
    await loadCustomReports()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '删除自定义报表失败')
  }
}

async function loadCustomReports() {
  custom.loading = true
  try {
    const data = await listCustomReports()
    custom.items = data?.items || []
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载自定义报表失败')
  } finally {
    custom.loading = false
  }
}

async function loadCustomDatasets() {
  try {
    const data = await getCustomReportDatasets()
    custom.datasets = data?.datasets || []
  } catch (error) {
    custom.datasets = []
    ElMessage.error(error?.response?.data?.detail || '加载报表数据集失败')
  }
}

onMounted(() => {
  if (trendRef.value) {
    chart = echarts.init(trendRef.value)
  }
  window.addEventListener('resize', handleResize)
  load()
  loadSubscriptions()
  loadCustomReports()
  loadCustomDatasets()
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
.netops-report-chart {
  width: 100%;
  height: 320px;
}

.netops-report-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
  gap: 16px;
  margin-top: 16px;
}

.netops-report-spark {
  display: flex;
  align-items: flex-end;
  gap: 2px;
  height: 26px;
}

.netops-report-spark span {
  flex: 1;
  min-width: 3px;
  background: #ff8800;
  border-radius: 2px 2px 0 0;
  opacity: 0.85;
}

.netops-report-usage {
  display: flex;
  align-items: center;
  gap: 10px;
}

.netops-report-usage .bar {
  flex: 1;
  height: 6px;
  background: var(--el-fill-color-light);
  border-radius: 999px;
  overflow: hidden;
}

.netops-report-usage .bar i {
  display: block;
  height: 100%;
  background: #3370ff;
  border-radius: 999px;
}

.netops-report-usage span {
  min-width: 60px;
  text-align: right;
  color: var(--el-text-color-regular);
}

.netops-report-recipients {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.netops-report-run-error {
  max-width: 100%;
  overflow: hidden;
  display: inline-block;
  color: var(--el-color-danger);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.netops-report-object {
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  word-break: break-all;
}

.netops-report-form-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
}

.netops-report-runs {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
</style>
