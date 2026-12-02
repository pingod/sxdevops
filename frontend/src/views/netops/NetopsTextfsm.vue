<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Document /></el-icon></span>
          <h2>TextFSM 模板</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ total }}</div>
        <div class="stat-label">模板总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ builtinCount }}</div>
        <div class="stat-label">本页内置</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ customCount }}</div>
        <div class="stat-label">本页自定义</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ platforms.length }}</div>
        <div class="stat-label">覆盖平台</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">TextFSM 模板库</span>
          <span class="toolbar-desc">内置模板随引擎发布且只读；自定义模板保存在 netops 数据目录，可上传同名模板覆盖内置解析。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" @click="openSmartParse">
            <el-icon><Cpu /></el-icon>
            智能解析
          </el-button>
          <el-button v-if="canManage" @click="openGenerator">
            <el-icon><MagicStick /></el-icon>
            自动生成
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openEditor()">
            <el-icon><Plus /></el-icon>
            新建模板
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.search" clearable placeholder="搜索文件名或命令" style="width: 260px" @keyup.enter="reload" @clear="reload" />
          <el-select v-model="filters.platform" clearable filterable placeholder="平台" style="width: 190px">
            <el-option v-for="item in platforms" :key="item" :label="item" :value="item" />
          </el-select>
          <el-select v-model="filters.source" clearable placeholder="来源" style="width: 130px">
            <el-option label="内置" value="builtin" />
            <el-option label="自定义" value="custom" />
          </el-select>
          <el-button @click="reload">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column label="模板文件" min-width="280">
          <template #default="{ row }">
            <div class="netops-template-cell">
              <span class="netops-template-name">{{ row.filename }}</span>
              <span class="netops-template-sub">{{ row.vendor || '-' }} · {{ row.platform_family || '-' }} · {{ row.version || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="platform" label="平台" width="170" />
        <el-table-column prop="command" label="命令" min-width="180" show-overflow-tooltip />
        <el-table-column label="来源" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.source === 'custom' ? 'warning' : 'info'">
              {{ row.source === 'custom' ? '自定义' : '内置' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="action_code" label="动作" width="110" />
        <el-table-column prop="size" label="大小" width="90" />
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">查看</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openTester(row)">测试</el-button>
            <el-button v-if="canManage && row.source === 'custom'" link type="primary" size="small" @click="openEditor(row)">编辑</el-button>
            <el-button v-if="canManage && row.source === 'custom'" link type="danger" size="small" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无 TextFSM 模板" :image-size="80" />
        </template>
      </el-table>

      <div class="workbench-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="reload"
        />
      </div>
    </div>

    <el-dialog v-model="editorVisible" :title="editing ? '编辑 TextFSM 模板' : '新建 TextFSM 模板'" width="900px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="110px">
        <div class="netops-form-grid">
          <el-form-item label="文件名">
            <el-input v-model="form.filename" :disabled="editing" placeholder="留空时按 平台_命令.textfsm 生成" />
          </el-form-item>
          <el-form-item label="命令">
            <el-input v-model="form.command" :disabled="editing" placeholder="如 show vlan" />
          </el-form-item>
          <el-form-item label="平台">
            <el-input v-model="form.platform" :disabled="editing" placeholder="如 cisco_ios" />
          </el-form-item>
          <el-form-item label="平台族">
            <el-input v-model="form.platform_family" :disabled="editing" placeholder="可选" />
          </el-form-item>
          <el-form-item label="厂商">
            <el-input v-model="form.vendor" :disabled="editing" placeholder="可选" />
          </el-form-item>
          <el-form-item label="版本">
            <el-input v-model="form.version" :disabled="editing" placeholder="可选" />
          </el-form-item>
        </div>
        <el-form-item label="动作编码">
          <el-select
            v-model="form.action_code"
            clearable
            filterable
            allow-create
            default-first-option
            placeholder="可选，按平台选择解析动作或直接输入编码"
            style="width: 100%"
            @change="applyActionOption"
          >
            <el-option-group v-for="group in actionOptionGroups" :key="group.label" :label="group.label">
              <el-option
                v-for="item in group.items"
                :key="item.action_code"
                :label="`${item.name_zh} · ${item.command || '无命令'}`"
                :value="item.action_code"
                :disabled="!item.available"
              >
                <span class="netops-action-option">
                  <span>{{ item.name_zh }}</span>
                  <span class="netops-action-option-command">{{ item.command || '无命令' }}</span>
                </span>
              </el-option>
            </el-option-group>
          </el-select>
        </el-form-item>
        <el-form-item label="模板内容" prop="content">
          <el-input v-model="form.content" type="textarea" :rows="16" class="netops-code-input" placeholder="Value ..." />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editorVisible = false">取消</el-button>
        <el-button :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" :title="`模板详情 · ${activeTemplate?.filename || ''}`" size="62%">
      <div v-if="activeTemplate" v-loading="detailLoading">
        <div class="netops-detail-meta">
          <el-tag size="small" :type="activeTemplate.source === 'custom' ? 'warning' : 'info'">
            {{ activeTemplate.source === 'custom' ? '自定义' : '内置' }}
          </el-tag>
          <span>{{ activeTemplate.action_code || '-' }}</span>
          <span>哈希 {{ activeTemplate.content_hash?.slice(0, 12) }}</span>
        </div>
        <pre class="netops-template-pre">{{ activeTemplate.content }}</pre>
      </div>
    </el-drawer>

    <el-dialog v-model="testerVisible" :title="`模板测试 · ${testerTemplate?.filename || ''}`" width="880px">
      <el-input v-model="sampleOutput" type="textarea" :rows="9" class="netops-code-input" placeholder="粘贴设备命令输出样本" />
      <div class="netops-test-actions">
        <el-button type="primary" :loading="testing" :disabled="!sampleOutput.trim()" @click="runTest">解析测试</el-button>
        <el-button @click="fillDefaultSample" :disabled="!testerTemplate?.default_sample">填入默认样本</el-button>
        <el-tag v-if="testResult.message" size="small" :type="testResult.success ? 'success' : 'danger'">{{ testResult.message }}</el-tag>
      </div>
      <el-table v-if="testResult.data?.records?.length" :data="testResult.data.records" size="small" stripe max-height="360" style="margin-top: 12px">
        <el-table-column v-for="field in testResult.data.fields" :key="field" :prop="field" :label="field" min-width="120" show-overflow-tooltip />
      </el-table>
      <el-empty v-else-if="testResult.message" description="解析结果为空" :image-size="70" />
    </el-dialog>

    <el-dialog v-model="smartVisible" title="智能解析设备回显" width="920px" destroy-on-close>
      <div class="netops-smart-form">
        <el-input v-model="smartForm.command" placeholder="查询命令，如 display interface brief" />
        <el-select v-model="smartForm.platform" clearable filterable allow-create placeholder="解析平台（可选）">
          <el-option v-for="item in platforms" :key="item" :label="item" :value="item" />
        </el-select>
        <el-input v-model="smartForm.version" placeholder="版本（可选）" />
        <el-input v-model="smartForm.model" placeholder="型号（可选）" />
      </div>
      <el-input
        v-model="smartForm.output"
        type="textarea"
        :rows="10"
        class="netops-code-input"
        placeholder="粘贴设备命令回显，自动匹配原生解析、自定义模板与内置模板"
      />
      <div class="netops-test-actions">
        <el-button
          type="primary"
          :loading="smartLoading"
          :disabled="!smartForm.output.trim() || !smartForm.command.trim()"
          @click="runSmartParse"
        >
          开始解析
        </el-button>
        <el-tag v-if="smartResult.message" size="small" :type="smartResult.success ? 'success' : 'warning'">
          {{ smartResult.message }}
        </el-tag>
      </div>
      <div v-if="smartResult.success" class="netops-detail-meta netops-smart-meta">
        <span>模板 {{ smartResult.template || '-' }}</span>
        <span>来源 {{ smartResult.template_source || '-' }}</span>
        <span>置信度 {{ (smartResult.confidence ?? 0).toFixed(2) }}</span>
        <span>候选 {{ smartResult.candidate_rows }} · 命中 {{ smartResult.matched_rows }}</span>
      </div>
      <el-table
        v-if="smartResult.data?.length"
        :data="smartResult.data"
        size="small"
        stripe
        max-height="320"
        style="margin-top: 12px"
      >
        <el-table-column
          v-for="field in smartFields"
          :key="field"
          :prop="field"
          :label="field"
          min-width="120"
          show-overflow-tooltip
        />
      </el-table>
      <el-empty v-else-if="smartResult.message" description="没有解析出结构化记录" :image-size="70" />
    </el-dialog>

    <el-dialog v-model="generatorVisible" title="根据样本自动生成模板" width="820px">
      <el-input v-model="generatorSample" type="textarea" :rows="12" class="netops-code-input" placeholder="粘贴一段设备命令输出，自动生成 TextFSM 规则" />
      <div class="netops-test-actions">
        <el-button type="primary" :loading="generating" :disabled="!generatorSample.trim()" @click="generateTemplate">生成模板</el-button>
      </div>
      <pre v-if="generatedContent" class="netops-template-pre netops-generated-pre">{{ generatedContent }}</pre>
      <template #footer>
        <el-button @click="generatorVisible = false">取消</el-button>
        <el-button type="primary" :disabled="!generatedContent" @click="useGenerated">填入新建模板</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Cpu, Document, MagicStick, Plus, RefreshRight } from '@element-plus/icons-vue'
import {
  autoGenerateTextfsmTemplate,
  createTextfsmTemplate,
  deleteTextfsmTemplate,
  getTextfsmTemplate,
  listTextfsmActionOptions,
  listTextfsmPlatforms,
  listTextfsmTemplates,
  smartParseTextfsmCli,
  testTextfsmTemplate,
  updateTextfsmTemplate,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.config.manage'))

const loading = ref(false)
const saving = ref(false)
const testing = ref(false)
const generating = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(50)
const platforms = ref([])
const filters = ref({ search: '', platform: '', source: '' })

const editorVisible = ref(false)
const editing = ref(false)
const editingFilename = ref('')
const activeHash = ref('')
const formRef = ref(null)
const form = ref(defaultForm())
const rules = {
  content: [{ required: true, message: '请输入模板内容', trigger: 'blur' }],
}

const detailVisible = ref(false)
const detailLoading = ref(false)
const activeTemplate = ref(null)

const testerVisible = ref(false)
const testerTemplate = ref(null)
const sampleOutput = ref('')
const testResult = ref({})

const generatorVisible = ref(false)
const generatorSample = ref('')
const generatedContent = ref('')

const smartVisible = ref(false)
const smartLoading = ref(false)
const smartForm = ref(defaultSmartForm())
const smartResult = ref({})
const actionOptions = ref([])

const builtinCount = computed(() => rows.value.filter((row) => row.source !== 'custom').length)
const customCount = computed(() => rows.value.filter((row) => row.source === 'custom').length)
const smartFields = computed(() => Object.keys(smartResult.value?.data?.[0] || {}))
const actionOptionGroups = computed(() => {
  const groups = new Map()
  for (const item of actionOptions.value) {
    const label = item.group_zh || '其他查询'
    if (!groups.has(label)) groups.set(label, [])
    groups.get(label).push(item)
  }
  return [...groups.entries()].map(([label, items]) => ({ label, items }))
})

function defaultForm() {
  return {
    filename: '',
    platform: '',
    platform_family: '',
    vendor: '',
    version: '',
    command: '',
    action_code: '',
    content: '',
  }
}

function defaultSmartForm() {
  return { command: '', platform: '', version: '', model: '', output: '' }
}

async function loadActionOptions(platform = '') {
  const data = await listTextfsmActionOptions({ platform })
  actionOptions.value = data?.items || []
}

function applyActionOption(actionCode) {
  if (form.value.command || !actionCode) return
  const selected = actionOptions.value.find((item) => item.action_code === actionCode)
  if (selected?.command) form.value.command = selected.command
}

function openSmartParse() {
  smartVisible.value = true
  smartResult.value = {}
  smartForm.value = defaultSmartForm()
}

async function runSmartParse() {
  smartLoading.value = true
  try {
    smartResult.value = await smartParseTextfsmCli({
      output: smartForm.value.output,
      command: smartForm.value.command,
      platform: smartForm.value.platform || undefined,
      version: smartForm.value.version || undefined,
      model: smartForm.value.model || undefined,
    })
  } finally {
    smartLoading.value = false
  }
}

async function load() {
  loading.value = true
  try {
    const data = await listTextfsmTemplates({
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

async function loadPlatforms() {
  const data = await listTextfsmPlatforms()
  platforms.value = data?.items || []
}

function openEditor(row = null) {
  editing.value = Boolean(row)
  editingFilename.value = row?.filename || ''
  activeHash.value = ''
  form.value = row
    ? {
        filename: row.filename,
        platform: row.platform || '',
        platform_family: row.platform_family || '',
        vendor: row.vendor || '',
        version: row.version || '',
        command: row.command || '',
        action_code: row.action_code || '',
        content: '',
      }
    : defaultForm()
  editorVisible.value = true
  loadActionOptions(form.value.platform).catch(() => { actionOptions.value = [] })
  if (row) loadEditorContent(row.filename)
}

async function loadEditorContent(filename) {
  const data = await getTextfsmTemplate(filename)
  form.value.content = data.content || ''
  activeHash.value = data.content_hash || ''
}

async function submit() {
  await formRef.value?.validate()
  saving.value = true
  try {
    if (editing.value) {
      await updateTextfsmTemplate(editingFilename.value, {
        content: form.value.content,
        action_code: form.value.action_code,
        expected_hash: activeHash.value || undefined,
      })
      ElMessage.success('模板已更新')
    } else {
      await createTextfsmTemplate({
        filename: form.value.filename,
        platform: form.value.platform,
        platform_family: form.value.platform_family,
        vendor: form.value.vendor,
        version: form.value.version,
        command: form.value.command,
        action_code: form.value.action_code,
        content: form.value.content,
      })
      ElMessage.success('模板已创建')
    }
    editorVisible.value = false
    await load()
    await loadPlatforms()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  let confirm = ''
  try {
    const { value } = await ElMessageBox.prompt(
      `删除后同名内置模板会重新生效。请输入模板文件名「${row.filename}」确认删除：`,
      '删除 TextFSM 模板',
      {
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        inputPlaceholder: row.filename,
        inputValidator: (value) => value === row.filename || '文件名不一致，无法删除',
      },
    )
    confirm = String(value || '')
  } catch {
    return
  }
  await deleteTextfsmTemplate(row.filename, { confirm })
  ElMessage.success('模板已删除')
  await load()
  await loadPlatforms()
}

async function openDetail(row) {
  detailVisible.value = true
  detailLoading.value = true
  try {
    activeTemplate.value = await getTextfsmTemplate(row.filename)
  } finally {
    detailLoading.value = false
  }
}

async function openTester(row) {
  testerVisible.value = true
  testResult.value = {}
  const data = await getTextfsmTemplate(row.filename)
  testerTemplate.value = { ...data, filename: row.filename }
  sampleOutput.value = data.default_sample || ''
}

function fillDefaultSample() {
  sampleOutput.value = testerTemplate.value?.default_sample || ''
}

async function runTest() {
  testing.value = true
  try {
    testResult.value = await testTextfsmTemplate({
      content: testerTemplate.value?.content || '',
      sample_output: sampleOutput.value,
    })
  } finally {
    testing.value = false
  }
}

function openGenerator() {
  generatorVisible.value = true
  generatorSample.value = ''
  generatedContent.value = ''
}

async function generateTemplate() {
  generating.value = true
  try {
    const result = await autoGenerateTextfsmTemplate({ sample_output: generatorSample.value })
    generatedContent.value = result?.data?.content || ''
    if (!generatedContent.value) ElMessage.warning('未生成有效模板，请检查样本内容')
  } finally {
    generating.value = false
  }
}

function useGenerated() {
  generatorVisible.value = false
  editing.value = false
  editingFilename.value = ''
  activeHash.value = ''
  form.value = { ...defaultForm(), content: generatedContent.value }
  editorVisible.value = true
}

onMounted(async () => {
  await Promise.all([load(), loadPlatforms()])
})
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
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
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

.netops-template-pre {
  max-height: 520px;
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

.netops-test-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
}

.netops-generated-pre {
  max-height: 320px;
  margin-top: 12px;
}

.netops-smart-form {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 12px;
}

.netops-smart-meta {
  margin-top: 12px;
}

.netops-action-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.netops-action-option-command {
  color: var(--el-text-color-secondary);
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
}
</style>