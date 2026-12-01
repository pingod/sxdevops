<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Timer /></el-icon></span>
          <h2>SLA 配置</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ calendars.length }}</div>
        <div class="stat-label">工作日历</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ latestPolicies.length }}</div>
        <div class="stat-label">SLA 策略</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ activePolicies }}</div>
        <div class="stat-label">已启用策略</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ priorityOneCount }}</div>
        <div class="stat-label">P1 策略</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">工作日历与 SLA 策略</span>
          <span class="toolbar-desc">SLA 计时按工作日历折算工作时间；策略按来源类型与优先级绑定，保存即生成新版本。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="loadAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openCalendarDialog()">新建工作日历</el-button>
        </div>
      </div>

      <el-tabs v-model="activeTab">
        <el-tab-pane label="工作日历" name="calendars">
          <el-table v-loading="loading" :data="calendars" stripe>
            <el-table-column label="日历" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="版本" width="80">
              <template #default="{ row }">v{{ row.version }}</template>
            </el-table-column>
            <el-table-column prop="timezone" label="时区" min-width="140" />
            <el-table-column label="工作时间" min-width="220">
              <template #default="{ row }">
                <span>{{ workdaySummary(row.schedule) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="节假日" width="100">
              <template #default="{ row }">{{ (row.holidays || []).length }} 天</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="100" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openCalendarDialog(row)">编辑</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无工作日历" :image-size="80" /></template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="SLA 策略" name="policies">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-button v-if="canManage" type="primary" @click="openPolicyDialog()">新建策略</el-button>
            </div>
          </div>
          <el-table v-loading="loading" :data="latestPolicies" stripe>
            <el-table-column label="策略" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">v{{ row.version }} · {{ sourceTypeLabel(row.source_type) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="优先级" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="priorityTagType(row.priority)">{{ row.priority }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="响应 / 恢复 / 履约" min-width="220">
              <template #default="{ row }">
                {{ limitLabel(row.response_target_minutes) }} / {{ limitLabel(row.restore_target_minutes) }} / {{ limitLabel(row.fulfillment_target_minutes) }}
              </template>
            </el-table-column>
            <el-table-column label="预警提前" width="110">
              <template #default="{ row }">{{ limitLabel(row.warning_before_minutes) }}</template>
            </el-table-column>
            <el-table-column label="工作日历" min-width="160">
              <template #default="{ row }">{{ calendarLabel(row.calendar_version_id) }}</template>
            </el-table-column>
            <el-table-column label="启用" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.active ? 'success' : 'info'">{{ row.active ? '启用' : '未绑定' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="100" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openPolicyDialog(row)">新版本</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无 SLA 策略" :image-size="80" /></template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="违约报表" name="breaches">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="breachFilters.source_type" clearable placeholder="来源类型" style="width: 130px" @change="resetBreaches">
                <el-option label="故障工单" value="incident" />
                <el-option label="服务申请" value="service_request" />
              </el-select>
              <el-select v-model="breachFilters.kind" clearable placeholder="时钟类型" style="width: 120px" @change="resetBreaches">
                <el-option label="响应" value="response" />
                <el-option label="恢复" value="restore" />
                <el-option label="履约" value="fulfillment" />
              </el-select>
              <el-select v-model="breachFilters.status" clearable placeholder="状态" style="width: 120px" @change="resetBreaches">
                <el-option v-for="item in slaClockStatuses" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-date-picker
                v-model="breachFilters.range"
                type="daterange"
                value-format="YYYY-MM-DD"
                start-placeholder="截止起"
                end-placeholder="截止止"
                style="width: 240px"
                @change="resetBreaches"
              />
              <el-button type="primary" :loading="breaches.loading" @click="loadBreaches">查询</el-button>
            </div>
            <div class="workbench-toolbar-right">
              <el-dropdown trigger="click" @command="exportBreaches">
                <el-button :loading="exporting" title="按当前筛选导出，单次最多 50000 条">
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
              <span class="netops-form-hint">违约通知</span>
              <el-switch
                v-model="notification.enabled"
                :disabled="!canManage || notification.saving"
                :loading="notification.saving"
                @change="saveNotificationSettings"
              />
              <el-tag v-if="notification.enabled && !notification.automaticEnabled" size="small" type="warning">
                全局自动通知已关闭，不会投递
              </el-tag>
            </div>
          </div>
          <div class="sla-breach-summary">
            <span>违约 <strong>{{ breaches.summary.breached || 0 }}</strong></span>
            <span>计时中 <strong>{{ breaches.summary.running || 0 }}</strong></span>
            <span>已暂停 <strong>{{ breaches.summary.paused || 0 }}</strong></span>
            <span>已达标 <strong>{{ breaches.summary.met || 0 }}</strong></span>
          </div>
          <el-table
            class="sla-group-table"
            :data="breaches.groups"
            size="small"
            stripe
            empty-text="暂无责任组统计"
          >
            <el-table-column prop="assignment_group_name" label="责任组" min-width="160" />
            <el-table-column prop="total" label="总数" width="80" />
            <el-table-column prop="breached" label="已违约" width="90" />
            <el-table-column prop="running" label="计时中" width="90" />
            <el-table-column prop="met" label="已达标" width="90" />
            <el-table-column prop="paused" label="已暂停" width="90" />
            <el-table-column prop="stopped" label="已停止" width="90" />
          </el-table>
          <el-table v-loading="breaches.loading" :data="breaches.items" stripe>
            <el-table-column label="工单" min-width="260">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.source_title || '-' }}</span>
                  <span class="netops-device-sub">{{ row.source_number || row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="来源 / 时钟" width="150">
              <template #default="{ row }">
                <span>{{ sourceTypeLabel(row.source_type) }}</span>
                <span class="netops-device-sub">{{ clockKindLabel(row.kind) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="责任组" width="150">
              <template #default="{ row }">{{ row.assignment_group_name || '未分组' }}</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="clockStatusTagType(row.status)">{{ clockStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="策略 / 优先级" width="150">
              <template #default="{ row }">{{ row.policy_id || '-' }} · {{ row.priority || '-' }}</template>
            </el-table-column>
            <el-table-column label="截止时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.deadline_at) }}</template>
            </el-table-column>
            <el-table-column label="完成时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.completed_at) }}</template>
            </el-table-column>
            <el-table-column label="预警时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.warning_sent_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无 SLA 违约记录" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="breachFilters.page"
              v-model:page-size="breachFilters.page_size"
              :total="breaches.total"
              :page-sizes="[10, 20, 50]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadBreaches"
              @size-change="resetBreaches"
            />
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="calendarDialog.visible" :title="calendarDialog.form.id ? '编辑工作日历' : '新建工作日历'" width="640px">
      <el-form label-width="110px">
        <el-form-item label="名称">
          <el-input v-model="calendarDialog.form.name" placeholder="如 标准工作日历" />
        </el-form-item>
        <el-form-item label="时区">
          <el-input v-model="calendarDialog.form.timezone" placeholder="Asia/Shanghai" />
        </el-form-item>
        <el-form-item v-for="day in weekdays" :key="day.value" :label="day.label">
          <el-input v-model="calendarDialog.form.days[day.value]" placeholder="09:00-18:00，多个区间用英文逗号分隔；留空表示休息" />
        </el-form-item>
        <el-form-item label="节假日">
          <el-input v-model="calendarDialog.form.holidaysText" type="textarea" :rows="2" placeholder="YYYY-MM-DD，多个日期用逗号或换行分隔" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="calendarDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="calendarDialog.saving" @click="submitCalendar">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="policyDialog.visible" :title="policyDialog.form.id ? '新建 SLA 策略版本' : '新建 SLA 策略'" width="560px">
      <el-form label-width="120px">
        <el-form-item label="名称">
          <el-input v-model="policyDialog.form.name" placeholder="如 故障 P1 时限" />
        </el-form-item>
        <el-form-item label="来源类型">
          <el-select v-model="policyDialog.form.source_type" style="width: 100%" @change="syncPolicyFields">
            <el-option label="故障工单" value="incident" />
            <el-option label="服务申请" value="service_request" />
          </el-select>
        </el-form-item>
        <el-form-item label="优先级">
          <el-select v-model="policyDialog.form.priority" style="width: 100%">
            <el-option v-for="item in ['P1', 'P2', 'P3', 'P4']" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="响应时限">
          <el-input-number v-model="policyDialog.form.response_target_minutes" :min="0" :controls="false" />
          <span class="netops-form-hint">分钟，留空表示不配置</span>
        </el-form-item>
        <el-form-item v-if="policyDialog.form.source_type === 'incident'" label="恢复时限">
          <el-input-number v-model="policyDialog.form.restore_target_minutes" :min="0" :controls="false" />
          <span class="netops-form-hint">分钟</span>
        </el-form-item>
        <el-form-item v-if="policyDialog.form.source_type === 'service_request'" label="履约时限">
          <el-input-number v-model="policyDialog.form.fulfillment_target_minutes" :min="0" :controls="false" />
          <span class="netops-form-hint">分钟</span>
        </el-form-item>
        <el-form-item label="预警提前">
          <el-input-number v-model="policyDialog.form.warning_before_minutes" :min="0" :controls="false" />
          <span class="netops-form-hint">分钟，剩余时间低于该值时预警</span>
        </el-form-item>
        <el-form-item label="工作日历">
          <el-select v-model="policyDialog.form.calendar_version_id" style="width: 100%" placeholder="选择工作日历版本">
            <el-option v-for="calendar in calendars" :key="calendar.version_id" :label="`${calendar.name} v${calendar.version}`" :value="calendar.version_id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="policyDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="policyDialog.saving" @click="submitPolicy">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { RefreshRight, Timer } from '@element-plus/icons-vue'
import {
  exportTicketSlaBreaches,
  getTicketSlaNotificationSettings,
  listTicketSlaBreaches,
  listTicketSlaPolicies,
  listTicketWorkCalendars,
  saveTicketSlaNotificationSettings,
  saveTicketSlaPolicy,
  saveTicketWorkCalendar,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.sla.manage'))

const weekdays = [
  { value: 'monday', label: '周一' },
  { value: 'tuesday', label: '周二' },
  { value: 'wednesday', label: '周三' },
  { value: 'thursday', label: '周四' },
  { value: 'friday', label: '周五' },
  { value: 'saturday', label: '周六' },
  { value: 'sunday', label: '周日' },
]
const weekdayLabels = Object.fromEntries(weekdays.map((item) => [item.value, item.label]))

const activeTab = ref('calendars')
const loading = ref(false)
const calendars = ref([])
const policies = ref([])

const calendarDialog = reactive({ visible: false, saving: false, form: {} })
const policyDialog = reactive({ visible: false, saving: false, form: {} })
const slaClockStatuses = [
  { value: 'breached', label: '已违约' },
  { value: 'running', label: '计时中' },
  { value: 'paused', label: '已暂停' },
  { value: 'met', label: '已达标' },
  { value: 'stopped', label: '已停止' },
]
const breachFilters = reactive({
  source_type: '',
  kind: '',
  status: 'breached',
  range: [],
  page: 1,
  page_size: 20,
})
const breaches = reactive({ loading: false, items: [], total: 0, summary: {}, groups: [] })
const exporting = ref(false)
const notification = reactive({ enabled: true, automaticEnabled: true, blockedReason: '', saving: false })

const latestPolicies = computed(() => {
  const byId = new Map()
  for (const policy of policies.value) {
    const existing = byId.get(policy.id)
    if (!existing || Number(policy.version) > Number(existing.version)) byId.set(policy.id, policy)
  }
  return [...byId.values()].sort((a, b) => `${a.source_type}${a.priority}`.localeCompare(`${b.source_type}${b.priority}`))
})
const activePolicies = computed(() => latestPolicies.value.filter((item) => item.active).length)
const priorityOneCount = computed(() => latestPolicies.value.filter((item) => item.priority === 'P1').length)

function sourceTypeLabel(value) {
  if (value === 'incident') return '故障工单'
  if (value === 'service_request') return '服务申请'
  return value || '-'
}
function priorityTagType(value) {
  if (value === 'P1') return 'danger'
  if (value === 'P2') return 'warning'
  return 'info'
}
function limitLabel(minutes) {
  if (minutes === null || minutes === undefined) return '-'
  return `${minutes} 分`
}
function calendarLabel(versionId) {
  const match = calendars.value.find((item) => item.version_id === versionId)
  return match ? `${match.name} v${match.version}` : versionId || '-'
}
function workdaySummary(schedule) {
  const parts = []
  for (const day of weekdays) {
    const periods = schedule?.[day.value] || []
    if (periods.length) {
      parts.push(`${day.label.slice(1)} ${periods.map((item) => `${item.start}-${item.end}`).join(' / ')}`)
    }
  }
  return parts.length ? parts.join('；') : '每天休息'
}
function formatSchedule(days) {
  const schedule = {}
  for (const day of weekdays) {
    const text = String(days[day.value] || '').trim()
    if (!text) {
      schedule[day.value] = []
      continue
    }
    schedule[day.value] = text.split(',').map((part) => {
      const [start, end] = part.split('-').map((value) => value.trim())
      return { start: start || '', end: end || '' }
    })
  }
  return schedule
}
function scheduleToText(schedule) {
  const result = {}
  for (const day of weekdays) {
    result[day.value] = (schedule?.[day.value] || []).map((item) => `${item.start}-${item.end}`).join(',')
  }
  return result
}
function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}
function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function clockKindLabel(value) {
  return { response: '响应时钟', restore: '恢复时钟', fulfillment: '履约时钟' }[value] || value || '-'
}
function clockStatusLabel(value) {
  return slaClockStatuses.find((item) => item.value === value)?.label || value || '-'
}
function clockStatusTagType(value) {
  if (value === 'breached') return 'danger'
  if (value === 'met') return 'success'
  if (value === 'running') return 'primary'
  return 'info'
}

async function loadBreaches() {
  breaches.loading = true
  try {
    const [from, to] = breachFilters.range || []
    const data = await listTicketSlaBreaches({
      source_type: breachFilters.source_type || undefined,
      kind: breachFilters.kind || undefined,
      status: breachFilters.status || undefined,
      from: from || undefined,
      to: to || undefined,
      page: breachFilters.page,
      page_size: breachFilters.page_size,
    })
    breaches.items = Array.isArray(data?.items) ? data.items : []
    breaches.total = Number(data?.total || 0)
    breaches.summary = data?.summary || {}
    breaches.groups = Array.isArray(data?.groups) ? data.groups : []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 SLA 违约报表失败'))
  } finally {
    breaches.loading = false
  }
}
function resetBreaches() {
  breachFilters.page = 1
  loadBreaches()
}
function breachExportParams() {
  const [from, to] = breachFilters.range || []
  return {
    source_type: breachFilters.source_type || undefined,
    kind: breachFilters.kind || undefined,
    status: breachFilters.status || undefined,
    from: from || undefined,
    to: to || undefined,
  }
}
async function exportBreaches(format) {
  exporting.value = true
  try {
    const blob = await exportTicketSlaBreaches({ ...breachExportParams(), format })
    const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, '')
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `sla-breaches-${stamp}.${format}`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
    ElMessage.success('SLA 报表已开始下载')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    exporting.value = false
  }
}
async function loadNotificationSettings() {
  try {
    const data = await getTicketSlaNotificationSettings()
    notification.enabled = Boolean(data?.enabled)
    notification.automaticEnabled = data?.automatic_enabled !== false
    notification.blockedReason = String(data?.blocked_reason || '')
  } catch (error) {
    // 读取失败时保留默认开启
  }
}
async function saveNotificationSettings(value) {
  notification.saving = true
  try {
    const data = await saveTicketSlaNotificationSettings({ enabled: Boolean(value) })
    notification.enabled = Boolean(data?.enabled)
    notification.automaticEnabled = data?.automatic_enabled !== false
    notification.blockedReason = String(data?.blocked_reason || '')
    if (notification.enabled && !notification.automaticEnabled) {
      ElMessage.warning('SLA 违约通知已开启，但全局自动通知已关闭，当前不会投递')
    } else {
      ElMessage.success(notification.enabled ? 'SLA 违约通知已开启' : 'SLA 违约通知已关闭')
    }
  } catch (error) {
    notification.enabled = !value
    ElMessage.error(errorMessage(error, '保存通知开关失败'))
  } finally {
    notification.saving = false
  }
}

async function loadAll() {
  loading.value = true
  try {
    const [calendarData, policyData] = await Promise.all([
      listTicketWorkCalendars(),
      listTicketSlaPolicies(),
    ])
    calendars.value = calendarData?.items || []
    policies.value = policyData?.items || []
    await Promise.all([loadBreaches(), loadNotificationSettings()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 SLA 配置失败'))
  } finally {
    loading.value = false
  }
}

function openCalendarDialog(row = null) {
  const schedule = row?.schedule || {}
  calendarDialog.form = {
    id: row?.id || '',
    name: row?.name || '',
    timezone: row?.timezone || 'Asia/Shanghai',
    days: scheduleToText(schedule),
    holidaysText: (row?.holidays || []).join(', '),
  }
  calendarDialog.visible = true
}
async function submitCalendar() {
  const form = calendarDialog.form
  if (!form.name.trim()) {
    ElMessage.warning('请填写工作日历名称')
    return
  }
  const schedule = formatSchedule(form.days)
  for (const day of weekdays) {
    for (const period of schedule[day.value]) {
      if (!/^\d{2}:\d{2}$/.test(period.start) || !/^\d{2}:\d{2}$/.test(period.end) || period.start >= period.end) {
        ElMessage.warning(`${day.label} 的工作时间格式应为 HH:MM-HH:MM 且开始早于结束`)
        return
      }
    }
  }
  const holidays = form.holidaysText
    .split(/[,，\s]+/)
    .map((value) => value.trim())
    .filter(Boolean)
  calendarDialog.saving = true
  try {
    await saveTicketWorkCalendar({
      id: form.id || undefined,
      name: form.name.trim(),
      timezone: form.timezone.trim() || 'Asia/Shanghai',
      schedule,
      holidays,
    })
    ElMessage.success('工作日历已保存')
    calendarDialog.visible = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存工作日历失败'))
  } finally {
    calendarDialog.saving = false
  }
}

function syncPolicyFields(sourceType) {
  if (sourceType === 'incident') policyDialog.form.fulfillment_target_minutes = null
  else policyDialog.form.restore_target_minutes = null
}
function openPolicyDialog(row = null) {
  policyDialog.form = {
    id: row?.id || '',
    name: row?.name || '',
    source_type: row?.source_type || 'incident',
    priority: row?.priority || 'P3',
    response_target_minutes: row?.response_target_minutes ?? null,
    restore_target_minutes: row?.restore_target_minutes ?? null,
    fulfillment_target_minutes: row?.fulfillment_target_minutes ?? null,
    warning_before_minutes: row?.warning_before_minutes ?? null,
    calendar_version_id: row?.calendar_version_id || '',
  }
  policyDialog.visible = true
}
async function submitPolicy() {
  const form = policyDialog.form
  if (!form.name.trim()) {
    ElMessage.warning('请填写策略名称')
    return
  }
  if (!form.calendar_version_id) {
    ElMessage.warning('请选择工作日历版本')
    return
  }
  const targets = [form.response_target_minutes, form.restore_target_minutes, form.fulfillment_target_minutes]
  if (!targets.some((value) => Number(value) > 0)) {
    ElMessage.warning('至少设置一项正数服务时限')
    return
  }
  policyDialog.saving = true
  try {
    await saveTicketSlaPolicy({
      id: form.id || undefined,
      name: form.name.trim(),
      source_type: form.source_type,
      priority: form.priority,
      response_target_minutes: form.response_target_minutes || null,
      restore_target_minutes: form.source_type === 'incident' ? form.restore_target_minutes || null : null,
      fulfillment_target_minutes: form.source_type === 'service_request' ? form.fulfillment_target_minutes || null : null,
      warning_before_minutes: form.warning_before_minutes || null,
      calendar_version_id: form.calendar_version_id,
    })
    ElMessage.success('SLA 策略已保存')
    policyDialog.visible = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存 SLA 策略失败'))
  } finally {
    policyDialog.saving = false
  }
}

onMounted(loadAll)
</script>

<style scoped>
.sla-breach-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  padding: 8px 2px 12px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.sla-breach-summary strong {
  color: var(--el-text-color-primary);
  font-size: 15px;
  margin-left: 4px;
}

.sla-group-table {
  margin-bottom: 16px;
}

.netops-form-hint {
  margin-left: 10px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>