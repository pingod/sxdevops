<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><DataLine /></el-icon></span>
          <h2>Telemetry</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ subscriptions.total }}</div>
        <div class="stat-label">订阅</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ publishedTemplates }}</div>
        <div class="stat-label">已发布模板</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ collectors.length }}</div>
        <div class="stat-label">采集器</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ profiles.length }}</div>
        <div class="stat-label">协议档案</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">Telemetry 配置</span>
          <span class="toolbar-desc">展示订阅、模板、采集器与协议档案的当前状态；首期只读，不向设备下发配置。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="loadAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <el-alert
        v-if="errorMessage"
        type="info"
        :closable="false"
        show-icon
        :title="errorMessage"
        style="margin-bottom: 12px"
      />

      <el-tabs v-model="activeTab">
        <el-tab-pane label="订阅" name="subscriptions">
          <el-table v-loading="loading" :data="subscriptions.items" stripe @row-click="openSubscription">
            <el-table-column label="设备" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.device_name || row.device_id }}</span>
                  <span class="netops-device-sub">{{ row.profile_name || '-' }} · {{ row.collector_name || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="template_name" label="订阅模板" min-width="160" />
            <el-table-column label="连接状态" width="120">
              <template #default="{ row }">
                <el-tag size="small" :type="stateTagType(row.runtime?.connection_state)">
                  {{ stateLabel(row.runtime?.connection_state) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="数据状态" width="120">
              <template #default="{ row }">
                <el-tag size="small" :type="stateTagType(row.runtime?.data_state)">
                  {{ stateLabel(row.runtime?.data_state) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="runtime.publish_state" label="发布状态" width="120" />
            <el-table-column label="序列数" width="90">
              <template #default="{ row }">{{ row.runtime?.active_series || 0 }}</template>
            </el-table-column>
            <el-table-column label="最近接收" width="170">
              <template #default="{ row }">{{ formatTime(row.runtime?.last_received_at) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 Telemetry 订阅" :image-size="80" />
            </template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="subscriptionPage"
              :page-size="20"
              :total="subscriptions.total"
              layout="total, prev, pager, next"
              @current-change="loadSubscriptions"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="订阅模板" name="templates">
          <el-table :data="templates" stripe>
            <el-table-column prop="template_key" label="模板键" min-width="180" />
            <el-table-column prop="name" label="名称" min-width="180" />
            <el-table-column prop="vendor" label="厂商" width="110" />
            <el-table-column prop="version" label="版本" width="80" />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'PUBLISHED' ? 'success' : 'info'">
                  {{ row.status || '-' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="指标映射" width="100">
              <template #default="{ row }">{{ (row.metric_mappings || []).length }}</template>
            </el-table-column>
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无订阅模板" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="采集器" name="collectors">
          <el-table :data="collectors" stripe>
            <el-table-column prop="name" label="采集器" min-width="180" />
            <el-table-column prop="collector_type" label="类型" width="140" />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'CONNECTED' ? 'success' : 'info'">
                  {{ row.status || '-' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="启用" width="80">
              <template #default="{ row }">{{ row.enabled ? '是' : '否' }}</template>
            </el-table-column>
            <el-table-column prop="device_limit" label="设备上限" width="100" />
            <el-table-column prop="series_limit" label="序列上限" width="100" />
            <el-table-column label="容量" width="90">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openCapacity(row)">查看</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无采集器" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="协议档案" name="profiles">
          <el-table :data="profiles" stripe>
            <el-table-column prop="profile_key" label="档案键" min-width="200" />
            <el-table-column prop="vendor" label="厂商" width="110" />
            <el-table-column prop="model_scope" label="型号范围" min-width="150" />
            <el-table-column prop="version_scope" label="版本范围" min-width="150" />
            <el-table-column label="指标路径" width="100">
              <template #default="{ row }">{{ (row.paths || []).length }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无协议档案" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="detailVisible" :title="`Telemetry 订阅 · ${activeSubscription?.device_name || ''}`" size="52%">
      <div v-loading="detailLoading">
        <template v-if="activeSubscription">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="设备">{{ activeSubscription.device_name || activeSubscription.device_id }}</el-descriptions-item>
            <el-descriptions-item label="模板">{{ activeSubscription.template_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="采集器">{{ activeSubscription.collector_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="协议档案">{{ activeSubscription.profile_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="发布状态">{{ runtime?.publish_state || '-' }}</el-descriptions-item>
            <el-descriptions-item label="连接状态">{{ runtime?.connection_state || '-' }}</el-descriptions-item>
            <el-descriptions-item label="数据状态">{{ runtime?.data_state || '-' }}</el-descriptions-item>
            <el-descriptions-item label="采样率">{{ runtime?.samples_per_second ?? '-' }} /s</el-descriptions-item>
            <el-descriptions-item label="期望版本">{{ runtime?.desired_version ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="已应用版本">{{ runtime?.applied_version ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="最近接收">{{ formatTime(runtime?.last_received_at) }}</el-descriptions-item>
            <el-descriptions-item label="最近有效">{{ formatTime(runtime?.last_valid_at) }}</el-descriptions-item>
          </el-descriptions>
          <el-alert
            v-if="runtime?.error?.message"
            type="error"
            :closable="false"
            show-icon
            :title="runtime.error.message"
            style="margin-top: 12px"
          />
        </template>
      </div>
    </el-drawer>

    <el-dialog v-model="capacityVisible" title="采集器容量" width="520px">
      <el-descriptions v-if="capacity" :column="1" border size="small">
        <el-descriptions-item label="设备数">{{ capacity.devices ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="序列数">{{ capacity.series ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="采样率">{{ capacity.samples_per_second ?? '-' }} /s</el-descriptions-item>
        <el-descriptions-item label="消息字节">{{ capacity.message_bytes ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="队列字节">{{ capacity.queue_bytes ?? '-' }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { DataLine, RefreshRight } from '@element-plus/icons-vue'
import {
  getTelemetryCollectorCapacity,
  getTelemetrySubscription,
  listTelemetryCollectors,
  listTelemetryProfiles,
  listTelemetrySubscriptions,
  listTelemetryTemplates,
} from '@/api/modules/netops'

const loading = ref(false)
const activeTab = ref('subscriptions')
const errorMessage = ref('')
const subscriptions = ref({ items: [], total: 0 })
const subscriptionPage = ref(1)
const templates = ref([])
const collectors = ref([])
const profiles = ref([])

const detailVisible = ref(false)
const detailLoading = ref(false)
const activeSubscription = ref(null)
const runtime = ref({})

const capacityVisible = ref(false)
const capacity = ref(null)

const publishedTemplates = computed(
  () => templates.value.filter(item => item.status === 'PUBLISHED').length,
)

function stateTagType(state) {
  return {
    CONNECTED: 'success',
    PUBLISHING: 'warning',
    FAILED: 'danger',
    DISABLED: 'info',
    NO_DATA: 'info',
    STREAMING: 'success',
  }[state] || 'info'
}

function stateLabel(state) {
  return {
    CONNECTED: '已连接',
    PUBLISHING: '下发中',
    FAILED: '失败',
    DISABLED: '停用',
    NO_DATA: '无数据',
    STREAMING: '采集中',
  }[state] || state || '-'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function loadSubscriptions() {
  const { data } = await listTelemetrySubscriptions({
    page: subscriptionPage.value,
    page_size: 20,
  })
  subscriptions.value = data || { items: [], total: 0 }
}

async function loadAll() {
  loading.value = true
  errorMessage.value = ''
  const results = await Promise.allSettled([
    loadSubscriptions(),
    listTelemetryTemplates({ page: 1, page_size: 100 }),
    listTelemetryCollectors(),
    listTelemetryProfiles(),
  ])
  if (results[1].status === 'fulfilled') {
    templates.value = results[1].value.data?.items || []
  }
  if (results[2].status === 'fulfilled') {
    collectors.value = results[2].value.data?.items || []
  }
  if (results[3].status === 'fulfilled') {
    profiles.value = results[3].value.data?.items || []
  }
  const failed = results.filter(item => item.status === 'rejected')
  if (failed.length) {
    errorMessage.value = '部分 Telemetry 数据读取失败，请确认采集器与订阅配置已初始化。'
  }
  loading.value = false
}

async function openSubscription(row) {
  detailVisible.value = true
  detailLoading.value = true
  activeSubscription.value = row
  runtime.value = row.runtime || {}
  try {
    const { data } = await getTelemetrySubscription(row.id)
    activeSubscription.value = data?.subscription || row
    runtime.value = data?.runtime || row.runtime || {}
  } finally {
    detailLoading.value = false
  }
}

async function openCapacity(row) {
  capacity.value = null
  capacityVisible.value = true
  try {
    const { data } = await getTelemetryCollectorCapacity(row.id)
    capacity.value = data || {}
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '读取采集器容量失败')
    capacityVisible.value = false
  }
}

onMounted(loadAll)
</script>

<style scoped>
.netops-device-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.netops-device-name {
  font-weight: 600;
}

.netops-device-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>