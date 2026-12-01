<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><AlarmClock /></el-icon></span>
          <h2>备份策略</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ total }}</div>
        <div class="stat-label">策略总数</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--success audit-card--action">
        <div class="stat-value">{{ enabledCount }}</div>
        <div class="stat-label">启用中</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ defaultPolicy?.cron_expr || '-' }}</div>
        <div class="stat-label">默认策略 cron</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ defaultPolicy?.timezone || '-' }}</div>
        <div class="stat-label">默认时区</div>
      </button>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">备份策略列表</span>
          <span class="toolbar-desc">worker 按 cron 检查到期策略并执行；手动执行会立即启动一次备份。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openDialog()">
            <el-icon><Plus /></el-icon>
            新建策略
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="search" clearable placeholder="搜索策略名称或描述" style="width: 260px" @keyup.enter="reload" @clear="reload" />
          <el-button @click="reload">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column prop="name" label="策略名称" min-width="160">
          <template #default="{ row }">
            {{ row.name }}
            <el-tag v-if="row.id === defaultPolicyId" size="small" type="info" style="margin-left: 6px">默认</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="启用" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="调度" min-width="180">
          <template #default="{ row }">{{ row.cron_expr }}（{{ row.timezone }}）</template>
        </el-table-column>
        <el-table-column label="范围" min-width="180">
          <template #default="{ row }">{{ scopeSummary(row.scope) }}</template>
        </el-table-column>
        <el-table-column label="保留" width="130">
          <template #default="{ row }">{{ row.retention_days }} 天 / {{ row.max_versions_per_device }} 版</template>
        </el-table-column>
        <el-table-column prop="concurrency" label="并发" width="80" />
        <el-table-column label="操作" width="240" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openPreview(row)">预览</el-button>
            <el-button v-if="canBackup" link type="primary" size="small" @click="runPolicy(row)">执行</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openDialog(row)">编辑</el-button>
            <el-button v-if="canManage" link type="danger" size="small" :disabled="row.id === defaultPolicyId" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无备份策略" :image-size="80" />
        </template>
      </el-table>

      <div class="workbench-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="reload"
        />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑备份策略' : '新建备份策略'" width="720px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="120px">
        <div class="netops-form-grid">
          <el-form-item label="策略名称" prop="name">
            <el-input v-model="form.name" maxlength="80" />
          </el-form-item>
          <el-form-item label="启用">
            <el-switch v-model="form.enabled" />
          </el-form-item>
          <el-form-item label="cron 表达式" prop="cron_expr">
            <el-input v-model="form.cron_expr" placeholder="0 2 * * *" />
          </el-form-item>
          <el-form-item label="时区">
            <el-select v-model="form.timezone" filterable allow-create style="width: 100%">
              <el-option label="Asia/Shanghai" value="Asia/Shanghai" />
              <el-option label="UTC" value="UTC" />
            </el-select>
          </el-form-item>
          <el-form-item label="优先级">
            <el-input-number v-model="form.priority" :min="1" :max="999" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="配置类型">
            <el-select v-model="form.config_types" multiple style="width: 100%">
              <el-option label="运行配置" value="running" />
              <el-option label="启动配置" value="startup" />
            </el-select>
          </el-form-item>
          <el-form-item label="仅变更时保存">
            <el-switch v-model="form.change_only" />
          </el-form-item>
          <el-form-item label="采集启动配置">
            <el-switch v-model="form.collect_startup_config" />
          </el-form-item>
          <el-form-item label="保留天数">
            <el-input-number v-model="form.retention_days" :min="1" :max="3650" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="每设备版本数">
            <el-input-number v-model="form.max_versions_per_device" :min="1" :max="1000" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="并发数">
            <el-input-number v-model="form.concurrency" :min="1" :max="50" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="重试次数">
            <el-input-number v-model="form.retry_count" :min="0" :max="5" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="超时（秒）">
            <el-input-number v-model="form.timeout_seconds" :min="10" :max="600" controls-position="right" style="width: 100%" />
          </el-form-item>
        </div>

        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" maxlength="200" />
        </el-form-item>

        <div class="netops-scope-title">备份范围（留空表示全部设备）</div>
        <div class="netops-form-grid">
          <el-form-item label="站点 ID">
            <el-select v-model="form.scope.site_ids" multiple filterable allow-create default-first-option style="width: 100%" placeholder="输入后回车添加" />
          </el-form-item>
          <el-form-item label="角色">
            <el-select v-model="form.scope.roles" multiple filterable allow-create default-first-option style="width: 100%" placeholder="如 core / access" />
          </el-form-item>
          <el-form-item label="平台">
            <el-select v-model="form.scope.platforms" multiple filterable allow-create default-first-option style="width: 100%" placeholder="如 cisco_ios" />
          </el-form-item>
          <el-form-item label="厂商">
            <el-select v-model="form.scope.vendors" multiple filterable allow-create default-first-option style="width: 100%" placeholder="如 cisco" />
          </el-form-item>
          <el-form-item label="指定设备 ID">
            <el-select v-model="form.scope.device_ids" multiple filterable allow-create default-first-option style="width: 100%" />
          </el-form-item>
          <el-form-item label="排除设备 ID">
            <el-select v-model="form.scope.exclude_device_ids" multiple filterable allow-create default-first-option style="width: 100%" />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="previewVisible" :title="`策略预览 · ${previewPolicyName}`" width="680px">
      <div class="netops-preview-summary">
        <span>匹配设备 {{ preview.total }}</span>
        <span class="is-online">在线 {{ preview.online }}</span>
        <span class="is-offline">离线 {{ preview.offline }}</span>
      </div>
      <el-table :data="preview.items || []" size="small" max-height="360">
        <el-table-column prop="hostname" label="设备" min-width="150" />
        <el-table-column prop="ip_address" label="管理 IP" width="140" />
        <el-table-column prop="platform" label="平台" width="130" />
        <el-table-column prop="status" label="状态" width="100" />
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { AlarmClock, Plus, RefreshRight } from '@element-plus/icons-vue'
import {
  createBackupPolicy,
  deleteBackupPolicy,
  listBackupPolicies,
  previewBackupPolicy,
  runBackupPolicy,
  updateBackupPolicy,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const DEFAULT_POLICY_ID = 'backup-policy-default'
const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.config.manage'))
const canBackup = computed(() => authStore.hasPermission('netops.config.backup'))

const loading = ref(false)
const saving = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const search = ref('')

const dialogVisible = ref(false)
const editingId = ref('')
const formRef = ref(null)
const form = ref(defaultForm())
const rules = {
  name: [{ required: true, message: '请输入策略名称', trigger: 'blur' }],
  cron_expr: [{ required: true, message: '请输入 cron 表达式', trigger: 'blur' }],
}

const previewVisible = ref(false)
const previewPolicyName = ref('')
const preview = ref({ items: [], total: 0, online: 0, offline: 0 })

const defaultPolicy = computed(() => rows.value.find((row) => row.id === DEFAULT_POLICY_ID) || null)
const enabledCount = computed(() => rows.value.filter((row) => row.enabled).length)

function defaultForm() {
  return {
    name: '',
    description: '',
    enabled: true,
    cron_expr: '0 2 * * *',
    timezone: 'Asia/Shanghai',
    priority: 100,
    config_types: ['running'],
    change_only: true,
    collect_startup_config: false,
    retention_days: 90,
    max_versions_per_device: 30,
    concurrency: 10,
    retry_count: 1,
    timeout_seconds: 60,
    scope: {
      site_ids: [],
      roles: [],
      platforms: [],
      vendors: [],
      device_ids: [],
      exclude_device_ids: [],
      tag_expression: null,
    },
  }
}

function scopeSummary(scope = {}) {
  const parts = []
  for (const [key, label] of [['site_ids', '站点'], ['roles', '角色'], ['platforms', '平台'], ['vendors', '厂商'], ['device_ids', '设备'], ['exclude_device_ids', '排除']]) {
    const values = scope?.[key] || []
    if (values.length) parts.push(`${label} ${values.length}`)
  }
  return parts.length ? parts.join(' / ') : '全部设备'
}

async function load() {
  loading.value = true
  try {
    const data = await listBackupPolicies({ search: search.value, page: page.value, page_size: pageSize.value })
    rows.value = data?.items || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function openDialog(row = null) {
  editingId.value = row?.id || ''
  form.value = row
    ? {
        name: row.name || '',
        description: row.description || '',
        enabled: Boolean(row.enabled),
        cron_expr: row.cron_expr || '0 2 * * *',
        timezone: row.timezone || 'Asia/Shanghai',
        priority: row.priority || 100,
        config_types: row.config_types?.length ? [...row.config_types] : ['running'],
        change_only: Boolean(row.change_only),
        collect_startup_config: Boolean(row.collect_startup_config),
        retention_days: row.retention_days || 90,
        max_versions_per_device: row.max_versions_per_device || 30,
        concurrency: row.concurrency || 10,
        retry_count: row.retry_count ?? 1,
        timeout_seconds: row.timeout_seconds || 60,
        scope: {
          ...defaultForm().scope,
          ...(row.scope || {}),
        },
      }
    : defaultForm()
  dialogVisible.value = true
}

async function submit() {
  await formRef.value?.validate()
  saving.value = true
  try {
    if (editingId.value) {
      await updateBackupPolicy(editingId.value, form.value)
      ElMessage.success('策略已更新')
    } else {
      await createBackupPolicy(form.value)
      ElMessage.success('策略已创建')
    }
    dialogVisible.value = false
    await load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除策略「${row.name}」？`, '删除策略', { type: 'warning' })
  await deleteBackupPolicy(row.id)
  ElMessage.success('策略已删除')
  await load()
}

async function runPolicy(row) {
  await ElMessageBox.confirm(`立即按策略「${row.name}」执行一次备份？`, '执行备份', { type: 'warning' })
  const data = await runBackupPolicy(row.id)
  ElMessage.success(`备份已进入队列：${data?.run_id || ''}`)
}

async function openPreview(row) {
  previewPolicyName.value = row.name
  preview.value = await previewBackupPolicy(row.id, { page: 1, page_size: 50 })
  previewVisible.value = true
}

onMounted(load)
</script>

<style scoped>
.netops-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 12px;
}

.netops-scope-title {
  margin: 6px 0 12px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-preview-summary {
  display: flex;
  gap: 16px;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.netops-preview-summary .is-online {
  color: var(--el-color-success);
}

.netops-preview-summary .is-offline {
  color: var(--el-color-warning);
}
</style>