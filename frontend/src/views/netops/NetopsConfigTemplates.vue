<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Tickets /></el-icon></span>
          <h2>配置模板</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ total }}</div>
        <div class="stat-label">模板总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ officialCount }}</div>
        <div class="stat-label">官方只读</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ customCount }}</div>
        <div class="stat-label">自定义模板</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ averageQuality }}</div>
        <div class="stat-label">平均质量分</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">模板中心</span>
          <span class="toolbar-desc">模板参数由 Jinja2 变量自动推断；渲染结果仅用于预览，不会下发到设备。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openEditor()">
            <el-icon><Plus /></el-icon>
            新建模板
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.keyword" clearable placeholder="搜索名称 / 描述 / 厂商 / 分类" style="width: 280px" @keyup.enter="reload" @clear="reload" />
          <el-select v-model="filters.vendor" clearable filterable placeholder="厂商" style="width: 140px">
            <el-option v-for="item in vendors" :key="item" :label="item" :value="item" />
          </el-select>
          <el-select v-model="filters.category" clearable placeholder="分类" style="width: 140px">
            <el-option v-for="item in categories" :key="item" :label="item" :value="item" />
          </el-select>
          <el-select v-model="filters.sort" style="width: 140px">
            <el-option label="最近更新" value="updated" />
            <el-option label="名称排序" value="name" />
            <el-option label="使用最多" value="usage" />
            <el-option label="质量最高" value="quality" />
          </el-select>
          <el-button @click="reload">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column label="模板" min-width="220">
          <template #default="{ row }">
            <div class="netops-template-cell">
              <span class="netops-template-name">
                {{ row.name || row.code }}
                <el-tag v-if="isOfficial(row)" size="small" type="info" style="margin-left: 6px">官方</el-tag>
              </span>
              <span class="netops-template-sub">{{ row.vendor || '-' }} · {{ row.platform_family || '-' }} · {{ row.category || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="风险" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="riskTagType(row.risk_level)">{{ riskLabel(row.risk_level) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="variable_count" label="变量" width="80" />
        <el-table-column prop="use_count" label="使用次数" width="100" />
        <el-table-column prop="quality_score" label="质量分" width="90" />
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="250" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openRender(row)">渲染</el-button>
            <el-button v-if="canManage && !isOfficial(row)" link type="primary" size="small" @click="openEditor(row)">编辑</el-button>
            <el-button v-if="canManage && !isOfficial(row)" link type="danger" size="small" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无配置模板" :image-size="80" />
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

    <el-dialog v-model="editorVisible" :title="editingId ? '编辑配置模板' : '新建配置模板'" width="880px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="110px">
        <div class="netops-form-grid">
          <el-form-item label="模板名称" prop="name">
            <el-input v-model="form.name" maxlength="120" />
          </el-form-item>
          <el-form-item label="模板类型">
            <el-select v-model="form.type" style="width: 100%">
              <el-option label="Jinja2" value="Jinja2" />
              <el-option label="Text" value="Text" />
            </el-select>
          </el-form-item>
          <el-form-item label="厂商">
            <el-input v-model="form.vendor" placeholder="如 cisco / huawei" />
          </el-form-item>
          <el-form-item label="平台族">
            <el-input v-model="form.platform_family" placeholder="如 cisco_ios" />
          </el-form-item>
          <el-form-item label="分类">
            <el-input v-model="form.category" placeholder="如 vlan / acl / interface" />
          </el-form-item>
          <el-form-item label="软件版本">
            <el-input v-model="form.software_version" placeholder="可选" />
          </el-form-item>
        </div>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" maxlength="300" />
        </el-form-item>
        <el-form-item label="模板内容" prop="content">
          <el-input v-model="form.content" type="textarea" :rows="12" class="netops-code-input" placeholder="Jinja2 模板内容" />
        </el-form-item>
        <el-form-item label="回滚模板">
          <el-input v-model="form.rollback" type="textarea" :rows="4" class="netops-code-input" placeholder="可选，回滚命令模板" />
        </el-form-item>
        <el-form-item label="示例参数">
          <el-input v-model="form.exampleValuesText" type="textarea" :rows="3" class="netops-code-input" placeholder='JSON 对象，如 {"vlan_id": 100}' />
        </el-form-item>
        <el-form-item label="标签">
          <el-select v-model="form.tags" multiple filterable allow-create default-first-option style="width: 100%" placeholder="输入后回车添加" />
        </el-form-item>
        <el-form-item label="风险说明">
          <el-input v-model="form.risk_notes" type="textarea" :rows="2" maxlength="300" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editorVisible = false">取消</el-button>
        <el-button :loading="validating" @click="validateEditor">校验模板</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" :title="`模板详情 · ${activeTemplate?.name || ''}`" size="62%">
      <div v-if="activeTemplate" v-loading="detailLoading">
        <div class="netops-detail-meta">
          <el-tag size="small" :type="riskTagType(activeTemplate.risk_level)">{{ riskLabel(activeTemplate.risk_level) }}</el-tag>
          <span>{{ activeTemplate.vendor || '-' }} / {{ activeTemplate.platform_family || '-' }}</span>
          <span>版本 {{ activeTemplate.current_version || '1.0' }}</span>
          <span>质量分 {{ activeTemplate.quality_score }}</span>
          <el-tag v-if="activeTemplate.is_official" size="small" type="info">官方只读</el-tag>
        </div>
        <el-alert v-if="detailValidation" :type="detailValidation.syntax_valid ? 'success' : 'error'" :closable="false" show-icon style="margin-bottom: 12px">
          <template #title>
            语法校验{{ detailValidation.syntax_valid ? '通过' : '失败' }}；所需变量 {{ (detailValidation.required_variables || []).length }} 个
          </template>
          <div v-for="issue in detailValidation.issues || []" :key="issue.code + issue.message">{{ issue.message }}</div>
        </el-alert>
        <div class="netops-section-title">模板内容</div>
        <pre class="netops-template-pre">{{ activeTemplate.content }}</pre>
        <div class="netops-section-title">变量定义</div>
        <el-table :data="activeTemplate.variable_schema || []" size="small" stripe max-height="300">
          <el-table-column prop="name" label="变量" min-width="150" />
          <el-table-column prop="label" label="标签" min-width="140" />
          <el-table-column prop="type" label="类型" width="130" />
          <el-table-column label="必填" width="80">
            <template #default="{ row }">{{ row.required ? '是' : '否' }}</template>
          </el-table-column>
          <el-table-column label="默认值" min-width="140">
            <template #default="{ row }">{{ row.default_value ?? '-' }}</template>
          </el-table-column>
          <el-table-column prop="group_name" label="分组" width="140" />
          <template #empty>
            <el-empty description="模板中没有可识别变量" :image-size="70" />
          </template>
        </el-table>
      </div>
    </el-drawer>

    <el-dialog v-model="renderVisible" :title="`渲染预览 · ${renderTemplateData?.name || ''}`" width="900px" destroy-on-close>
      <div class="netops-render-layout">
        <div class="netops-render-form">
          <el-form label-width="110px">
            <el-form-item v-for="field in renderSchema" :key="field.name" :label="field.label || field.name">
              <el-switch v-if="field.type === 'boolean'" v-model="renderValues[field.name]" />
              <el-input-number
                v-else-if="field.type === 'integer' || field.type === 'vlan_id' || field.type === 'asn'"
                v-model="renderValues[field.name]"
                :min="field.validation_rules?.min ?? 0"
                :max="field.validation_rules?.max ?? 2147483647"
                controls-position="right"
                style="width: 100%"
              />
              <el-select v-else-if="field.options?.length" v-model="renderValues[field.name]" style="width: 100%">
                <el-option v-for="option in field.options" :key="option.value ?? option" :label="option.label ?? option" :value="option.value ?? option" />
              </el-select>
              <el-input
                v-else
                v-model="renderValues[field.name]"
                :type="field.allow_multiline || field.type === 'command_block' ? 'textarea' : 'text'"
                :rows="field.allow_multiline || field.type === 'command_block' ? 3 : undefined"
                :show-password="field.is_secret || field.type === 'password'"
                :placeholder="field.placeholder || ''"
              />
              <div v-if="field.description" class="netops-field-desc">{{ field.description }}</div>
            </el-form-item>
          </el-form>
        </div>
        <div class="netops-render-output">
          <div class="netops-render-actions">
            <el-button type="primary" :loading="rendering" @click="runRender">渲染</el-button>
            <el-tag v-if="renderResult.render_status" size="small" :type="renderResult.success ? 'success' : 'danger'">
              {{ renderResult.success ? '渲染成功' : renderResult.render_status }}
            </el-tag>
            <el-tag v-if="renderResult.risk_level" size="small" :type="riskTagType(renderResult.risk_level)">风险 {{ riskLabel(renderResult.risk_level) }}</el-tag>
          </div>
          <el-alert v-for="error in renderResult.errors || []" :key="error.code + error.message" type="error" :closable="false" :title="error.message" style="margin-bottom: 6px" />
          <el-alert v-for="warning in renderResult.warnings || []" :key="warning.code + warning.message" type="warning" :closable="false" :title="warning.message" style="margin-bottom: 6px" />
          <pre class="netops-template-pre netops-render-pre">{{ renderResult.rendered_output || '点击「渲染」生成预览。' }}</pre>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, RefreshRight, Tickets } from '@element-plus/icons-vue'
import {
  createConfigTemplate,
  deleteConfigTemplate,
  getConfigTemplate,
  listConfigTemplates,
  renderConfigTemplate,
  updateConfigTemplate,
  validateConfigTemplate,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.config.manage'))

const loading = ref(false)
const saving = ref(false)
const validating = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const filters = ref({ keyword: '', vendor: '', category: '', sort: 'updated' })

const editorVisible = ref(false)
const editingId = ref('')
const formRef = ref(null)
const form = ref(defaultForm())
const rules = {
  name: [{ required: true, message: '请输入模板名称', trigger: 'blur' }],
  content: [{ required: true, message: '请输入模板内容', trigger: 'blur' }],
}

const detailVisible = ref(false)
const detailLoading = ref(false)
const activeTemplate = ref(null)
const detailValidation = ref(null)

const renderVisible = ref(false)
const rendering = ref(false)
const renderTemplateData = ref(null)
const renderValues = ref({})
const renderResult = ref({})

const RISK_LABELS = { critical: '严重', high: '高', medium: '中', low: '低', none: '无' }

const officialCount = computed(() => rows.value.filter(isOfficial).length)
const customCount = computed(() => rows.value.length - officialCount.value)
const averageQuality = computed(() => {
  if (!rows.value.length) return '-'
  const value = rows.value.reduce((sum, row) => sum + Number(row.quality_score || 0), 0) / rows.value.length
  return value.toFixed(1)
})
const vendors = computed(() => [...new Set(rows.value.map((row) => row.vendor).filter(Boolean))])
const categories = computed(() => [...new Set(rows.value.map((row) => row.category).filter(Boolean))])
const renderSchema = computed(() => renderTemplateData.value?.variable_schema || [])

function isOfficial(row) {
  return Boolean(row?.is_official) || row?.source_type === 'official'
}

function riskLabel(value) {
  return RISK_LABELS[value] || value || '无'
}

function riskTagType(value) {
  return { critical: 'danger', high: 'danger', medium: 'warning', low: 'info', none: 'info' }[value] || 'info'
}

function formatTime(value) {
  if (!value) return '-'
  return String(value).replace('T', ' ').replace(/\.\d+/, '').replace(/(Z|[+-]\d{2}:?\d{2})$/, '')
}

function defaultForm() {
  return {
    name: '',
    type: 'Jinja2',
    vendor: '',
    platform_family: '',
    category: '',
    software_version: '',
    description: '',
    content: '',
    rollback: '',
    exampleValuesText: '{}',
    tags: [],
    risk_notes: '',
  }
}

async function load() {
  loading.value = true
  try {
    const data = await listConfigTemplates({
      ...filters.value,
      page: page.value,
      page_size: pageSize.value,
    })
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

async function openEditor(row = null) {
  editingId.value = row?.id || ''
  form.value = row
    ? {
        name: row.name || '',
        type: row.type || 'Jinja2',
        vendor: row.vendor || '',
        platform_family: row.platform_family || '',
        category: row.category || '',
        software_version: row.software_version || '',
        description: row.description || '',
        content: '',
        rollback: row.rollback || '',
        exampleValuesText: JSON.stringify(row.example_values || {}, null, 2),
        tags: [...(row.tags || [])],
        risk_notes: row.risk_notes || '',
      }
    : defaultForm()
  editorVisible.value = true
  if (row) {
    const detail = await getConfigTemplate(row.id)
    form.value.content = detail.content || ''
    form.value.rollback = detail.rollback || ''
    form.value.exampleValuesText = JSON.stringify(detail.example_values || {}, null, 2)
    form.value.tags = [...(detail.tags || [])]
    form.value.risk_notes = detail.risk_notes || ''
  }
}

function buildPayload() {
  let exampleValues = {}
  try {
    exampleValues = JSON.parse(form.value.exampleValuesText || '{}')
  } catch {
    throw new Error('示例参数必须是合法 JSON')
  }
  return {
    name: form.value.name,
    type: form.value.type,
    vendor: form.value.vendor,
    platform_family: form.value.platform_family,
    category: form.value.category,
    software_version: form.value.software_version,
    description: form.value.description,
    content: form.value.content,
    rollback: form.value.rollback,
    example_values: exampleValues,
    tags: form.value.tags,
    risk_notes: form.value.risk_notes,
  }
}

async function validateEditor() {
  validating.value = true
  try {
    const result = await validateConfigTemplate({
      content: form.value.content,
      vendor: form.value.vendor,
      platform_family: form.value.platform_family,
      rollback: form.value.rollback,
      example_values: JSON.parse(form.value.exampleValuesText || '{}'),
    })
    if (result.syntax_valid) {
      ElMessage.success(`语法校验通过，共识别 ${(result.required_variables || []).length} 个变量`)
    } else {
      ElMessage.error((result.issues || []).map((item) => item.message).join('；') || '模板校验失败')
    }
  } catch (error) {
    if (error instanceof SyntaxError) ElMessage.error('示例参数必须是合法 JSON')
    else throw error
  } finally {
    validating.value = false
  }
}

async function submit() {
  await formRef.value?.validate()
  let payload
  try {
    payload = buildPayload()
  } catch (error) {
    ElMessage.error(error.message)
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await updateConfigTemplate(editingId.value, payload)
      ElMessage.success('模板已更新')
    } else {
      await createConfigTemplate(payload)
      ElMessage.success('模板已创建')
    }
    editorVisible.value = false
    await load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除模板「${row.name}」？`, '删除模板', { type: 'warning' })
  await deleteConfigTemplate(row.id)
  ElMessage.success('模板已删除')
  await load()
}

async function openDetail(row) {
  detailVisible.value = true
  detailLoading.value = true
  detailValidation.value = null
  try {
    activeTemplate.value = await getConfigTemplate(row.id)
    detailValidation.value = await validateConfigTemplate({
      content: activeTemplate.value.content,
      vendor: activeTemplate.value.vendor,
      platform_family: activeTemplate.value.platform_family,
      rollback: activeTemplate.value.rollback,
      example_values: activeTemplate.value.example_values || {},
    })
  } finally {
    detailLoading.value = false
  }
}

function resetRenderValues(template) {
  const values = { ...(template.example_values || {}) }
  for (const field of template.variable_schema || []) {
    if (values[field.name] === undefined && field.default_value !== undefined && field.default_value !== null) {
      values[field.name] = field.default_value
    }
    if (values[field.name] === undefined || values[field.name] === null) {
      if (field.type === 'boolean') values[field.name] = false
      else if (['integer', 'vlan_id', 'asn'].includes(field.type)) values[field.name] = null
      else values[field.name] = ''
    }
  }
  renderValues.value = values
}

async function openRender(row) {
  renderVisible.value = true
  renderResult.value = {}
  const template = await getConfigTemplate(row.id)
  renderTemplateData.value = template
  resetRenderValues(template)
}

async function runRender() {
  if (!renderTemplateData.value) return
  rendering.value = true
  try {
    renderResult.value = await renderConfigTemplate(renderTemplateData.value.id, {
      parameters: renderValues.value,
    })
    if (!renderResult.value.success) {
      ElMessage.warning('渲染未通过，请检查参数与模板')
    }
  } finally {
    rendering.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.netops-template-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.netops-template-name {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-template-sub {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.netops-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 12px;
}

.netops-code-input :deep(textarea) {
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
}

.netops-detail-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.netops-section-title {
  margin: 18px 0 10px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-template-pre {
  max-height: 380px;
  margin: 0;
  padding: 14px 16px;
  overflow: auto;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  background: var(--el-fill-color-lighter);
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
  line-height: 1.65;
  white-space: pre-wrap;
}

.netops-render-layout {
  display: grid;
  grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr);
  gap: 18px;
}

.netops-render-form {
  max-height: 560px;
  overflow: auto;
  padding-right: 6px;
}

.netops-render-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.netops-render-pre {
  max-height: 480px;
  margin-top: 10px;
}

.netops-field-desc {
  width: 100%;
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

@media (max-width: 960px) {
  .netops-render-layout {
    grid-template-columns: 1fr;
  }
}
</style>