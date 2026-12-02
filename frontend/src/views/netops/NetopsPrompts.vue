<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><MagicStick /></el-icon></span>
          <h2>Prompt 中心</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ total }}</div>
        <div class="stat-label">Prompt 总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ enabledCount }}</div>
        <div class="stat-label">已启用</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ sceneCount }}</div>
        <div class="stat-label">覆盖场景</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ versionSum }}</div>
        <div class="stat-label">版本累计</div>
      </div>
    </div>

    <div class="netops-hint-strip">
      <span class="netops-hint-dot"></span>
      每次保存都会追加一条版本记录；发布历史版本会以新版本号回滚内容，code 创建后不可修改。
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">Prompt 列表</span>
          <span class="toolbar-desc">按场景与关键词检索 AI 分析场景使用的系统提示词与用户模板。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" :loading="seeding" @click="handleSeed">
            <el-icon><Files /></el-icon>
            补齐内置
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openEditor()">
            <el-icon><Plus /></el-icon>
            新建 Prompt
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input
            v-model="filters.keyword"
            clearable
            placeholder="搜索 code、名称或场景"
            style="width: 260px"
            @keyup.enter="reload"
            @clear="reload"
          />
          <el-input
            v-model="filters.scene"
            clearable
            placeholder="场景（精确匹配）"
            style="width: 180px"
            @keyup.enter="reload"
            @clear="reload"
          />
          <el-select v-model="filters.enabled" clearable placeholder="启用状态" style="width: 130px" @change="reload">
            <el-option label="已启用" value="true" />
            <el-option label="已停用" value="false" />
          </el-select>
          <el-button @click="reload">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" row-key="id" stripe @row-click="openDetail">
        <el-table-column label="Code / 名称" min-width="240">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.code }}</span>
              <span class="netops-device-sub">{{ row.name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="scene" label="场景" width="180">
          <template #default="{ row }">{{ row.scene || '-' }}</template>
        </el-table-column>
        <el-table-column label="厂商 / 平台" width="170">
          <template #default="{ row }">{{ [row.vendor, row.platform].filter(Boolean).join(' / ') || 'all' }}</template>
        </el-table-column>
        <el-table-column label="温度 / Tokens" width="150">
          <template #default="{ row }">{{ row.temperature }} / {{ row.max_tokens }}</template>
        </el-table-column>
        <el-table-column label="版本" width="80">
          <template #default="{ row }">v{{ row.version }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '已启用' : '已停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openDetail(row)">详情</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click.stop="openEditor(row)">编辑</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无 Prompt，可点击「补齐内置」初始化" :image-size="80" />
        </template>
      </el-table>

      <div class="workbench-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @size-change="reload"
          @current-change="load"
        />
      </div>
    </div>

    <el-dialog
      v-model="editorVisible"
      :title="editorMode === 'create' ? '新建 Prompt' : `编辑 ${editorForm.code}`"
      width="760px"
      destroy-on-close
    >
      <el-form label-width="120px" label-position="right">
        <el-form-item label="Code" required>
          <el-input v-model="editorForm.code" :disabled="editorMode === 'edit'" placeholder="大写字母开头，仅含大写字母、数字与下划线" />
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="editorForm.name" maxlength="128" show-word-limit />
        </el-form-item>
        <el-form-item label="场景" required>
          <el-input v-model="editorForm.scene" placeholder="如 command_explain、alarm_analysis" />
        </el-form-item>
        <el-form-item label="厂商 / 平台">
          <div class="prompt-inline-fields">
            <el-input v-model="editorForm.vendor" placeholder="all" />
            <el-input v-model="editorForm.platform" placeholder="all" />
          </div>
        </el-form-item>
        <el-form-item label="系统提示词" required>
          <el-input v-model="editorForm.system_prompt" type="textarea" :rows="5" />
        </el-form-item>
        <el-form-item label="用户模板" required>
          <el-input v-model="editorForm.user_prompt_template" type="textarea" :rows="6" />
        </el-form-item>
        <el-form-item label="输出 Schema">
          <el-input v-model="editorForm.output_schema" type="textarea" :rows="3" placeholder="{}" />
        </el-form-item>
        <el-form-item label="温度 / Tokens">
          <div class="prompt-inline-fields">
            <el-input-number v-model="editorForm.temperature" :min="0" :max="2" :step="0.1" :precision="1" />
            <el-input-number v-model="editorForm.max_tokens" :min="64" :max="32768" :step="256" />
          </div>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="editorForm.enabled" />
        </el-form-item>
        <el-form-item label="变更说明">
          <el-input v-model="editorForm.change_reason" maxlength="500" show-word-limit placeholder="可选，写入版本记录" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editorVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveEditor">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" title="Prompt 详情" size="680px">
      <div v-if="detail" class="prompt-detail">
        <div class="prompt-detail-head">
          <div>
            <div class="prompt-detail-title">{{ detail.code }}</div>
            <div class="prompt-detail-sub">{{ detail.name }} · {{ detail.scene }}</div>
          </div>
          <el-tag :type="detail.enabled ? 'success' : 'info'">{{ detail.enabled ? '已启用' : '已停用' }}</el-tag>
        </div>

        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="当前版本">v{{ detail.version }}</el-descriptions-item>
          <el-descriptions-item label="厂商 / 平台">{{ [detail.vendor, detail.platform].filter(Boolean).join(' / ') || 'all' }}</el-descriptions-item>
          <el-descriptions-item label="温度">{{ detail.temperature }}</el-descriptions-item>
          <el-descriptions-item label="Max Tokens">{{ detail.max_tokens }}</el-descriptions-item>
          <el-descriptions-item label="创建人">{{ detail.created_by || '-' }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatTime(detail.updated_at) }}</el-descriptions-item>
        </el-descriptions>

        <el-tabs v-model="detailTab">
          <el-tab-pane label="当前内容" name="content">
            <div class="prompt-block">
              <div class="prompt-block-title">系统提示词</div>
              <pre class="prompt-pre">{{ detail.system_prompt || '-' }}</pre>
            </div>
            <div class="prompt-block">
              <div class="prompt-block-title">用户模板</div>
              <pre class="prompt-pre">{{ detail.user_prompt_template || '-' }}</pre>
            </div>
            <div class="prompt-block">
              <div class="prompt-block-title">输出 Schema</div>
              <pre class="prompt-pre">{{ detail.output_schema || '{}' }}</pre>
            </div>
          </el-tab-pane>

          <el-tab-pane label="版本历史" name="versions">
            <el-table v-loading="versionsLoading" :data="versions" size="small" stripe>
              <el-table-column label="版本" width="80">
                <template #default="{ row }">v{{ row.version }}</template>
              </el-table-column>
              <el-table-column prop="change_type" label="类型" width="90" />
              <el-table-column prop="change_reason" label="说明" min-width="180">
                <template #default="{ row }">{{ row.change_reason || '-' }}</template>
              </el-table-column>
              <el-table-column label="来源版本" width="90">
                <template #default="{ row }">{{ row.restored_from_version ? `v${row.restored_from_version}` : '-' }}</template>
              </el-table-column>
              <el-table-column label="创建人" width="100">
                <template #default="{ row }">{{ row.created_by || '-' }}</template>
              </el-table-column>
              <el-table-column label="时间" width="170">
                <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
              </el-table-column>
              <el-table-column label="操作" width="90" fixed="right">
                <template #default="{ row }">
                  <el-button
                    v-if="canManage"
                    link
                    type="primary"
                    size="small"
                    :disabled="row.version === detail.version"
                    @click="handlePublish(row)"
                  >发布</el-button>
                </template>
              </el-table-column>
              <template #empty>
                <el-empty description="暂无版本记录" :image-size="70" />
              </template>
            </el-table>
          </el-tab-pane>

          <el-tab-pane label="变更审计" name="audit">
            <el-table v-loading="auditLoading" :data="auditRows" size="small" stripe>
              <el-table-column prop="event_type" label="事件" min-width="170" />
              <el-table-column prop="actor_username" label="操作人" width="110" />
              <el-table-column prop="summary" label="摘要" min-width="200">
                <template #default="{ row }">{{ row.summary || '-' }}</template>
              </el-table-column>
              <el-table-column label="时间" width="170">
                <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
              </el-table-column>
              <template #empty>
                <el-empty description="暂无审计记录" :image-size="70" />
              </template>
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Files, MagicStick, Plus, RefreshRight } from '@element-plus/icons-vue'
import {
  createPrompt,
  getPrompt,
  getPromptAudit,
  listPromptVersions,
  listPrompts,
  publishPrompt,
  seedPrompts,
  updatePrompt,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.knowledge.manage'))

const loading = ref(false)
const seeding = ref(false)
const saving = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const filters = ref({ keyword: '', scene: '', enabled: '' })

const editorVisible = ref(false)
const editorMode = ref('create')
const editorForm = ref(emptyForm())

const detailVisible = ref(false)
const detail = ref(null)
const detailTab = ref('content')
const versions = ref([])
const versionsLoading = ref(false)
const auditRows = ref([])
const auditLoading = ref(false)

const enabledCount = computed(() => rows.value.filter((row) => row.enabled).length)
const sceneCount = computed(() => new Set(rows.value.map((row) => row.scene).filter(Boolean)).size)
const versionSum = computed(() => rows.value.reduce((sum, row) => sum + (Number(row.version) || 0), 0))

function emptyForm() {
  return {
    code: '',
    name: '',
    scene: '',
    vendor: 'all',
    platform: 'all',
    system_prompt: '',
    user_prompt_template: '',
    output_schema: '{}',
    temperature: 0.2,
    max_tokens: 2048,
    enabled: true,
    change_reason: '',
  }
}

function errorText(error, fallback) {
  const detailText = error?.response?.data?.detail
  if (typeof detailText === 'string') return detailText
  if (Array.isArray(detailText)) return detailText.join('；')
  return error?.message || fallback
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function load() {
  loading.value = true
  try {
    const params = {
      page: page.value,
      page_size: pageSize.value,
      keyword: filters.value.keyword || '',
      scene: filters.value.scene || '',
      enabled: filters.value.enabled === '' ? '' : filters.value.enabled,
    }
    const data = await listPrompts(params)
    rows.value = data?.items || []
    total.value = data?.total || 0
  } catch (error) {
    rows.value = []
    total.value = 0
    ElMessage.error(errorText(error, '加载 Prompt 列表失败'))
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function openEditor(row) {
  if (row) {
    editorMode.value = 'edit'
    editorForm.value = {
      ...emptyForm(),
      ...row,
      output_schema: row.output_schema || '{}',
      change_reason: '',
    }
  } else {
    editorMode.value = 'create'
    editorForm.value = emptyForm()
  }
  editorVisible.value = true
}

async function saveEditor() {
  const form = editorForm.value
  if (!form.code || !form.name || !form.scene || !form.system_prompt || !form.user_prompt_template) {
    ElMessage.warning('请填写 Code、名称、场景、系统提示词与用户模板')
    return
  }
  saving.value = true
  try {
    if (editorMode.value === 'create') {
      await createPrompt(form)
      ElMessage.success('Prompt 已创建')
    } else {
      await updatePrompt(form.id, form)
      ElMessage.success('Prompt 已更新')
    }
    editorVisible.value = false
    await load()
    if (detailVisible.value && form.id) await openDetail({ id: form.id })
  } catch (error) {
    ElMessage.error(errorText(error, '保存 Prompt 失败'))
  } finally {
    saving.value = false
  }
}

async function handleSeed() {
  seeding.value = true
  try {
    const data = await seedPrompts()
    ElMessage.success(`已补齐 ${data?.inserted || 0} 条内置 Prompt`)
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '补齐内置 Prompt 失败'))
  } finally {
    seeding.value = false
  }
}

async function openDetail(row) {
  if (!row?.id) return
  detail.value = row
  detailVisible.value = true
  detailTab.value = 'content'
  try {
    const data = await getPrompt(row.id)
    if (data) {
      detail.value = data
      versions.value = data.versions || []
    }
  } catch (error) {
    ElMessage.error(errorText(error, '加载 Prompt 详情失败'))
  }
  loadVersions(row.id)
  loadAudit(row.id)
}

async function loadVersions(id) {
  versionsLoading.value = true
  try {
    const data = await listPromptVersions(id)
    versions.value = data?.items || []
  } catch (error) {
    versions.value = []
    ElMessage.error(errorText(error, '加载版本历史失败'))
  } finally {
    versionsLoading.value = false
  }
}

async function loadAudit(id) {
  auditLoading.value = true
  try {
    const data = await getPromptAudit(id, { limit: 50 })
    auditRows.value = data?.items || []
  } catch (error) {
    auditRows.value = []
    ElMessage.error(errorText(error, '加载变更审计失败'))
  } finally {
    auditLoading.value = false
  }
}

async function handlePublish(version) {
  if (!detail.value?.id) return
  try {
    await ElMessageBox.confirm(
      `发布后会把 v${version.version} 的内容复制为新的当前版本，是否继续？`,
      '发布历史版本',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    const data = await publishPrompt(detail.value.id, { version: version.version })
    ElMessage.success(`已发布，当前版本 v${data?.version ?? '-'}`)
    detail.value = data
    await loadVersions(detail.value.id)
    await loadAudit(detail.value.id)
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '发布版本失败'))
  }
}

onMounted(load)
</script>

<style scoped>
.netops-hint-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.netops-hint-dot {
  flex: 0 0 auto;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--el-color-primary);
}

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

.prompt-inline-fields {
  display: flex;
  gap: 12px;
  width: 100%;
}

.prompt-detail {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.prompt-detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.prompt-detail-title {
  font-size: 16px;
  font-weight: 600;
}

.prompt-detail-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.prompt-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 14px;
}

.prompt-block-title {
  font-weight: 600;
  font-size: 13px;
}

.prompt-pre {
  margin: 0;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 260px;
  overflow: auto;
}
</style>
