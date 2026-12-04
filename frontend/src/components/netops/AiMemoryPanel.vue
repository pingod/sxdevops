<template>
  <div class="memory-panel">
    <div class="section-toolbar">
      <div class="toolbar-head">
        <span class="toolbar-title">AI 运维记忆库</span>
        <span class="toolbar-desc">沉淀排障结论、变更窗口与实体关系，供智能助手在后续会话中召回；写入前自动拦截密钥与凭据</span>
      </div>
      <div class="memory-toolbar">
        <el-select v-model="filters.memoryType" size="small" clearable placeholder="全部类型" style="width: 130px" @change="load">
          <el-option label="语义记忆" value="semantic" />
          <el-option label="情景记忆" value="episodic" />
        </el-select>
        <el-select v-model="filters.limit" size="small" style="width: 110px" @change="load">
          <el-option label="最近 50 条" :value="50" />
          <el-option label="最近 100 条" :value="100" />
          <el-option label="最近 200 条" :value="200" />
        </el-select>
        <el-button size="small" :loading="loading" @click="load">刷新</el-button>
        <el-button v-if="canManage" size="small" type="primary" @click="openCreate">新增记忆</el-button>
      </div>
    </div>

    <el-table v-loading="loading" :data="items" stripe size="small" class="console-table">
      <el-table-column label="记忆" min-width="260">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.title }}</span>
            <span class="netops-device-sub">{{ row.entity_key || 'global' }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="类型" width="100">
        <template #default="{ row }">
          <el-tag size="small" :type="row.memory_type === 'episodic' ? 'warning' : 'success'">
            {{ memoryTypeLabel(row.memory_type) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="内容" min-width="300">
        <template #default="{ row }">
          <span class="memory-content">{{ row.content }}</span>
        </template>
      </el-table-column>
      <el-table-column label="标签" min-width="150">
        <template #default="{ row }">
          <template v-if="row.tags?.length">
            <el-tag v-for="tag in row.tags" :key="tag" size="small" effect="plain" style="margin-right: 4px">{{ tag }}</el-tag>
          </template>
          <span v-else class="memory-muted">-</span>
        </template>
      </el-table-column>
      <el-table-column prop="weight" label="权重" width="80" />
      <el-table-column prop="hit_count" label="召回" width="80" />
      <el-table-column prop="created_by" label="创建人" width="110" />
      <el-table-column prop="created_at" label="创建时间" width="170" />
      <el-table-column v-if="canManage" label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link type="primary" @click="reinforce(row)">强化</el-button>
          <el-button size="small" link type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <div class="memory-summary">
      共 {{ items.length }} 条记忆；权重与最近更新时间倒序。
    </div>

    <el-dialog v-model="dialogVisible" title="新增运维记忆" width="560px" append-to-body>
      <el-form :model="form" label-width="96px" size="small">
        <el-form-item label="标题" required>
          <el-input v-model="form.title" maxlength="140" show-word-limit placeholder="例如：核心交换机变更窗口" />
        </el-form-item>
        <el-form-item label="内容" required>
          <el-input
            v-model="form.content"
            type="textarea"
            :rows="4"
            maxlength="1000"
            show-word-limit
            placeholder="只记录稳定的运维事实或结论；不要填写口令、密钥或实时告警计数。"
          />
        </el-form-item>
        <el-form-item label="记忆类型">
          <el-radio-group v-model="form.memoryType">
            <el-radio label="semantic">语义记忆</el-radio>
            <el-radio label="episodic">情景记忆</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="实体键">
          <el-input v-model="form.entityKey" maxlength="120" placeholder="例如 device:sw1、ip:10.0.0.1；留空为 global" />
        </el-form-item>
        <el-form-item label="标签">
          <el-select
            v-model="form.tags"
            multiple
            filterable
            allow-create
            default-first-option
            :multiple-limit="10"
            placeholder="最多 10 个标签，回车创建"
            style="width: 100%"
          >
            <el-option v-for="tag in form.tags" :key="tag" :label="tag" :value="tag" />
          </el-select>
        </el-form-item>
        <el-form-item label="关联实体">
          <el-input v-model="form.relatedEntity" maxlength="120" placeholder="可选；关联到的设备、IP 或记忆实体键" />
        </el-form-item>
        <el-form-item label="关系">
          <el-input v-model="form.relation" maxlength="40" placeholder="默认 related_to，例如 ha_peer_of" />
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
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  createAiMemory,
  deleteAiMemory,
  listAiMemories,
  reinforceAiMemory,
} from '@/api/modules/netops'

const props = defineProps({
  canManage: { type: Boolean, default: false },
})

const items = ref([])
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const filters = reactive({ memoryType: '', limit: 50 })
const form = reactive({
  title: '',
  content: '',
  memoryType: 'semantic',
  entityKey: '',
  tags: [],
  relatedEntity: '',
  relation: '',
})

function memoryTypeLabel(type) {
  return type === 'episodic' ? '情景' : '语义'
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || error?.response?.data?.message || error?.message || fallback
}

async function load() {
  loading.value = true
  try {
    const params = { limit: filters.limit }
    if (filters.memoryType) params.memory_type = filters.memoryType
    const data = await listAiMemories(params)
    items.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载运维记忆失败'))
  } finally {
    loading.value = false
  }
}

function resetForm() {
  form.title = ''
  form.content = ''
  form.memoryType = 'semantic'
  form.entityKey = ''
  form.tags = []
  form.relatedEntity = ''
  form.relation = ''
}

function openCreate() {
  resetForm()
  dialogVisible.value = true
}

async function submit() {
  if (!form.title.trim() || !form.content.trim()) {
    ElMessage.warning('标题与内容不能为空')
    return
  }
  saving.value = true
  try {
    const payload = {
      title: form.title.trim(),
      content: form.content.trim(),
      memory_type: form.memoryType,
      entity_key: form.entityKey.trim() || 'global',
      tags: form.tags,
    }
    if (form.relatedEntity.trim()) {
      payload.related_entity = form.relatedEntity.trim()
      if (form.relation.trim()) payload.relation = form.relation.trim()
    }
    await createAiMemory(payload)
    ElMessage.success('记忆已保存')
    dialogVisible.value = false
    load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存运维记忆失败'))
  } finally {
    saving.value = false
  }
}

async function reinforce(row) {
  try {
    await reinforceAiMemory(row.id)
    ElMessage.success('已强化该记忆')
    load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '强化记忆失败'))
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`确定删除记忆「${row.title}」？删除后无法恢复。`, '删除运维记忆', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteAiMemory(row.id)
    ElMessage.success('记忆已删除')
    load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除运维记忆失败'))
  }
}

onMounted(load)

defineExpose({ reload: load })
</script>

<style scoped>
.memory-panel {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.memory-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.memory-content {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-size: 12px;
  line-height: 1.5;
}

.memory-muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.memory-summary {
  margin-top: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
