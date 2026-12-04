<template>
  <div class="route-panel">
    <div class="section-toolbar">
      <div class="toolbar-head">
        <span class="toolbar-title">AI 场景模型路由</span>
        <span class="toolbar-desc">为对话、命令解释、配置 Diff、告警分析与变更方案等场景指定主模型与回退模型；未配置的场景回退全局默认模型</span>
      </div>
      <div class="route-toolbar">
        <el-button size="small" :loading="loading" @click="reload">刷新</el-button>
        <el-button v-if="canManage" size="small" type="primary" @click="openEditor()">新增路由</el-button>
      </div>
    </div>

    <div class="route-summary">
      共 {{ routes.length }} 条场景路由 · 可用模型 {{ enabledModels.length }} 个
    </div>

    <el-table v-loading="loading" :data="routes" stripe size="small" class="console-table">
      <el-table-column label="场景" min-width="180">
        <template #default="{ row }">
          <el-tag size="small" effect="plain">{{ row.scene }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="主模型" min-width="220">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.model_name || row.model_id }}</span>
            <span class="netops-device-sub">{{ row.model_code || row.model_id }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="回退模型" min-width="200">
        <template #default="{ row }">
          <template v-if="row.fallback_model_id">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.fallback_model_name || row.fallback_model_id }}</span>
              <span class="netops-device-sub">{{ row.fallback_model_code || row.fallback_model_id }}</span>
            </div>
          </template>
          <span v-else class="route-muted">未配置</span>
        </template>
      </el-table-column>
      <el-table-column prop="priority" label="优先级" width="90" />
      <el-table-column label="数据分级" width="120">
        <template #default="{ row }">
          <el-tag size="small" :type="classificationType(row.data_classification)">
            {{ row.data_classification || 'PUBLIC' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="updated_at" label="更新时间" width="170" />
      <el-table-column v-if="canManage" label="操作" width="130" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link type="primary" @click="openEditor(row)">编辑</el-button>
          <el-button size="small" link type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="editingScene ? '编辑场景路由' : '新增场景路由'" width="560px" append-to-body>
      <el-form :model="form" label-width="96px" size="small">
        <el-form-item label="场景" required>
          <el-select
            v-model="form.scene"
            filterable
            allow-create
            default-first-option
            :disabled="Boolean(editingScene)"
            placeholder="选择或输入场景标识（小写字母、数字、下划线、冒号、连字符）"
            style="width: 100%"
          >
            <el-option v-for="scene in options.scenes" :key="scene" :label="scene" :value="scene" />
          </el-select>
        </el-form-item>
        <el-form-item label="主模型" required>
          <el-select v-model="form.modelId" filterable placeholder="选择已启用模型" style="width: 100%">
            <el-option
              v-for="model in enabledModels"
              :key="model.id"
              :label="`${model.name || model.code}（${model.code}）`"
              :value="model.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="回退模型">
          <el-select v-model="form.fallbackModelId" clearable filterable placeholder="可选；主模型失败时使用" style="width: 100%">
            <el-option
              v-for="model in enabledModels"
              :key="model.id"
              :label="`${model.name || model.code}（${model.code}）`"
              :value="model.id"
              :disabled="model.id === form.modelId"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="优先级">
          <el-input-number v-model="form.priority" :min="1" :max="100" controls-position="right" />
          <span class="route-hint">数值越大越优先</span>
        </el-form-item>
        <el-form-item label="数据分级">
          <el-select v-model="form.dataClassification" style="width: 180px">
            <el-option v-for="item in options.classifications" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button size="small" @click="dialogVisible = false">取消</el-button>
        <el-button size="small" type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  deleteAiModelRoute,
  getAiModelRouteOptions,
  listAiModelRoutes,
  upsertAiModelRoute,
} from '@/api/modules/netops'

defineProps({
  canManage: { type: Boolean, default: false },
})

const routes = ref([])
const options = reactive({ scenes: [], models: [], classifications: ['PUBLIC', 'INTERNAL', 'CONFIDENTIAL'] })
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editingScene = ref('')
const form = reactive({
  scene: '',
  modelId: '',
  fallbackModelId: '',
  priority: 10,
  dataClassification: 'PUBLIC',
  enabled: true,
})

const enabledModels = computed(() => (options.models || []).filter((item) => item.enabled))

function classificationType(value) {
  if (value === 'CONFIDENTIAL') return 'danger'
  if (value === 'INTERNAL') return 'warning'
  return 'success'
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || error?.response?.data?.message || error?.message || fallback
}

async function loadRoutes() {
  loading.value = true
  try {
    const data = await listAiModelRoutes()
    routes.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载场景路由失败'))
  } finally {
    loading.value = false
  }
}

async function loadOptions() {
  try {
    const data = await getAiModelRouteOptions()
    options.scenes = data?.scenes || []
    options.models = data?.models || []
    options.classifications = data?.classifications || ['PUBLIC', 'INTERNAL', 'CONFIDENTIAL']
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载场景路由选项失败'))
  }
}

async function reload() {
  await Promise.all([loadRoutes(), loadOptions()])
}

function resetForm() {
  form.scene = ''
  form.modelId = ''
  form.fallbackModelId = ''
  form.priority = 10
  form.dataClassification = 'PUBLIC'
  form.enabled = true
}

function openEditor(row) {
  resetForm()
  editingScene.value = row?.scene || ''
  if (row) {
    form.scene = row.scene
    form.modelId = row.model_id
    form.fallbackModelId = row.fallback_model_id || ''
    form.priority = row.priority || 10
    form.dataClassification = row.data_classification || 'PUBLIC'
    form.enabled = Boolean(row.enabled)
  }
  dialogVisible.value = true
}

async function submit() {
  if (!form.scene.trim() || !form.modelId) {
    ElMessage.warning('场景与主模型不能为空')
    return
  }
  saving.value = true
  try {
    await upsertAiModelRoute({
      scene: form.scene.trim(),
      model_id: form.modelId,
      fallback_model_id: form.fallbackModelId || '',
      priority: form.priority,
      data_classification: form.dataClassification,
      enabled: form.enabled,
    })
    ElMessage.success('场景路由已保存')
    dialogVisible.value = false
    await reload()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存场景路由失败'))
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`确定删除场景「${row.scene}」的路由？删除后回退全局默认模型。`, '删除场景路由', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteAiModelRoute(row.scene)
    ElMessage.success('场景路由已删除')
    await reload()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除场景路由失败'))
  }
}

onMounted(reload)

defineExpose({ reload })
</script>

<style scoped>
.route-panel {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.route-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.route-summary {
  margin-bottom: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.route-muted {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.route-hint {
  margin-left: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
