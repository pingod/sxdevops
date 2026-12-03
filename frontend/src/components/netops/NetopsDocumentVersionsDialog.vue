<template>
  <el-dialog
    v-model="visible"
    :title="`版本与生命周期 · ${document.name || document.document_id || document.id || ''}`"
    width="980px"
    destroy-on-close
  >
    <el-alert
      type="info"
      :closable="false"
      show-icon
      title="版本与生命周期由服务端状态机裁决；发布、取代与回滚都需要明确确认，并会记录治理事件。"
    />

    <div class="doc-lifecycle-head">
      <el-tag v-if="lifecycle" size="small" :type="lifecycleTagType(currentStatus)" effect="plain">
        {{ lifecycle.lifecycle_status_label || lifecycleLabel(currentStatus) }}
      </el-tag>
      <span class="doc-lifecycle-meta" v-if="currentVersion">
        当前版本 #{{ currentVersion.version_no || '-' }} ·
        {{ currentVersion.id || currentVersion.document_version_id || '-' }}
      </span>
      <span class="doc-lifecycle-meta" v-else>暂无当前版本</span>
      <el-button size="small" :loading="loading" @click="loadAll">刷新</el-button>
    </div>

    <el-tabs v-model="tab" class="doc-lifecycle-tabs">
      <el-tab-pane :label="`版本（${versions.length}）`" name="versions">
        <div class="doc-lifecycle-toolbar">
          <span class="doc-lifecycle-hint">勾选两个不同版本后可对比；写操作按 `netops.knowledge.manage` 控制。</span>
          <el-button
            size="small"
            :disabled="selectedVersions.length !== 2"
            :loading="comparing"
            @click="compareSelected"
          >
            对比所选版本
          </el-button>
        </div>

        <el-table :data="versions" size="small" max-height="360" border>
          <el-table-column width="52">
            <template #default="{ row }">
              <el-checkbox
                :model-value="selectedVersions.includes(versionId(row))"
                :disabled="selectedVersions.length >= 2 && !selectedVersions.includes(versionId(row))"
                @change="toggleVersion(versionId(row))"
              />
            </template>
          </el-table-column>
          <el-table-column prop="version_no" label="修订" width="70" />
          <el-table-column label="状态" width="110">
            <template #default="{ row }">{{ lifecycleLabel(row.lifecycle_status || row.status) }}</template>
          </el-table-column>
          <el-table-column label="当前" width="70">
            <template #default="{ row }">
              <el-tag v-if="row.is_current" size="small" type="success" effect="plain">是</el-tag>
              <span v-else>-</span>
            </template>
          </el-table-column>
          <el-table-column label="内容哈希" min-width="150" show-overflow-tooltip>
            <template #default="{ row }">{{ shortHash(row.content_hash || row.normalized_content_hash) }}</template>
          </el-table-column>
          <el-table-column prop="byte_size" label="字节" width="90" />
          <el-table-column label="创建时间" width="160">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
          <el-table-column v-if="canManage" label="操作" width="190" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="publish(row)">发布</el-button>
              <el-button link type="warning" size="small" @click="supersede(row)">取代</el-button>
              <el-button link type="danger" size="small" @click="rollback(row)">回滚</el-button>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="该文档暂无修订记录" :image-size="70" />
          </template>
        </el-table>

        <el-card v-if="comparison" class="doc-lifecycle-compare" shadow="never">
          <template #header>
            <div class="doc-lifecycle-compare-head">
              <span>版本对比</span>
              <el-button link size="small" @click="comparison = null">关闭</el-button>
            </div>
          </template>
          <el-descriptions :column="3" size="small" border>
            <el-descriptions-item label="变更字段">
              {{ (comparison.changed_fields || []).join('、') || '无差异' }}
            </el-descriptions-item>
            <el-descriptions-item label="新增行">{{ comparison.added_lines ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="删除行">{{ comparison.removed_lines ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="左版本">#{{ comparison.left?.version_no || '-' }}</el-descriptions-item>
            <el-descriptions-item label="右版本">#{{ comparison.right?.version_no || '-' }}</el-descriptions-item>
            <el-descriptions-item label="正文差异">
              {{ comparison.diff_available === false ? '正文过大，未计算行差异' : '已计算' }}
            </el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-tab-pane>

      <el-tab-pane :label="`生命周期（${events.length}）`" name="lifecycle">
        <div v-if="canManage" class="doc-lifecycle-toolbar">
          <el-select v-model="transition.target_status" size="small" style="width: 150px">
            <el-option
              v-for="status in transitionOptions"
              :key="status"
              :label="lifecycleLabel(status)"
              :value="status"
            />
          </el-select>
          <el-input
            v-model="transition.reason"
            size="small"
            maxlength="2000"
            placeholder="流转原因（可选）"
            style="width: 260px"
          />
          <el-button
            size="small"
            type="primary"
            :loading="transitioning"
            :disabled="!transition.target_status"
            @click="runTransition"
          >
            执行流转
          </el-button>
        </div>

        <el-timeline v-if="events.length" class="doc-lifecycle-timeline">
          <el-timeline-item
            v-for="event in events"
            :key="event.id || event.event_id"
            :timestamp="formatTime(event.created_at)"
            placement="top"
          >
            <div class="doc-lifecycle-event">
              <span>{{ event.operation || event.to_status || '事件' }}</span>
              <el-tag size="small" effect="plain">
                {{ lifecycleLabel(event.from_status) }} → {{ lifecycleLabel(event.to_status) }}
              </el-tag>
            </div>
            <div v-if="event.reason" class="doc-lifecycle-hint">{{ event.reason }}</div>
          </el-timeline-item>
        </el-timeline>
        <el-empty v-else description="暂无生命周期事件" :image-size="70" />
      </el-tab-pane>
    </el-tabs>

    <template #footer>
      <span class="doc-lifecycle-hint">治理事件与修订记录写入引擎审计，不修改文档正文。</span>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  compareKnowledgeDocumentVersions,
  getKnowledgeDocumentLifecycle,
  listKnowledgeDocumentVersions,
  publishKnowledgeDocumentVersion,
  rollbackKnowledgeDocumentVersion,
  supersedeKnowledgeDocumentVersion,
  transitionKnowledgeDocumentLifecycle,
} from '@/api/modules/netops'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  document: { type: Object, default: () => ({}) },
  canManage: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const tab = ref('versions')
const loading = ref(false)
const comparing = ref(false)
const transitioning = ref(false)
const lifecycle = ref(null)
const versions = ref([])
const comparison = ref(null)
const selectedVersions = ref([])
const transition = reactive({ target_status: '', reason: '' })

const transitionOptions = ['published', 'quarantined', 'disabled', 'archived', 'draft']
const lifecycleLabels = {
  draft: '草稿',
  published: '已发布',
  quarantined: '已隔离',
  superseded: '已被取代',
  disabled: '已停用',
  active: '生效',
  archived: '已归档',
  deleted: '已删除',
  purged: '已清除',
  failed: '失败',
}

const events = computed(() => lifecycle.value?.events || [])
const currentVersion = computed(() => lifecycle.value?.document_version || null)
const currentStatus = computed(
  () => lifecycle.value?.document?.lifecycle_status || lifecycle.value?.lifecycle_status || '',
)

function versionId(row) {
  return row?.id || row?.document_version_id || ''
}

function lifecycleLabel(value) {
  if (!value) return '-'
  return lifecycleLabels[value] || value
}

function lifecycleTagType(value) {
  if (value === 'published' || value === 'active') return 'success'
  if (value === 'quarantined' || value === 'draft') return 'warning'
  if (value === 'disabled' || value === 'superseded') return 'info'
  if (value === 'archived' || value === 'deleted' || value === 'purged') return 'info'
  return 'info'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { hour12: false })
}

function shortHash(value) {
  const text = String(value || '')
  return text ? text.slice(0, 12) : '-'
}

function toggleVersion(id) {
  if (!id) return
  selectedVersions.value = selectedVersions.value.includes(id)
    ? selectedVersions.value.filter((item) => item !== id)
    : [...selectedVersions.value, id]
  comparison.value = null
}

async function loadAll() {
  if (!props.document?.id && !props.document?.document_id) return
  const docId = props.document.document_id || props.document.id
  loading.value = true
  try {
    const [lifecycleData, versionData] = await Promise.all([
      getKnowledgeDocumentLifecycle(docId),
      listKnowledgeDocumentVersions(docId),
    ])
    lifecycle.value = lifecycleData
    versions.value = versionData?.items || []
    selectedVersions.value = selectedVersions.value.filter((id) =>
      versions.value.some((row) => versionId(row) === id),
    )
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '读取文档版本失败')
  } finally {
    loading.value = false
  }
}

function docId() {
  return props.document?.document_id || props.document?.id || ''
}

async function compareSelected() {
  if (selectedVersions.value.length !== 2) return
  comparing.value = true
  try {
    comparison.value = await compareKnowledgeDocumentVersions(docId(), {
      left_version_id: selectedVersions.value[0],
      right_version_id: selectedVersions.value[1],
    })
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '版本对比失败')
  } finally {
    comparing.value = false
  }
}

async function confirmAction(message) {
  try {
    await ElMessageBox.confirm(message, '确认操作', {
      type: 'warning',
      confirmButtonText: '确认',
      cancelButtonText: '取消',
    })
    return true
  } catch {
    return false
  }
}

async function publish(row) {
  if (!(await confirmAction(`确认发布版本 #${row.version_no}？`))) return
  try {
    await publishKnowledgeDocumentVersion(docId(), versionId(row), { confirm: true })
    ElMessage.success('版本已发布')
    await loadAll()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '发布版本失败')
  }
}

async function supersede(row) {
  const candidates = versions.value.filter(
    (item) => versionId(item) !== versionId(row) && ['published', 'active'].includes(item.lifecycle_status || item.status),
  )
  if (!candidates.length) {
    ElMessage.warning('没有可用于取代的已发布版本')
    return
  }
  try {
    const { value } = await ElMessageBox.prompt(
      `选择替代版本（可选值：${candidates.map((item) => `#${item.version_no}`).join('、')}）`,
      `取代版本 #${row.version_no}`,
      {
        inputPlaceholder: candidates.map(versionId)[0],
        inputValidator: (input) => candidates.some((item) => versionId(item) === String(input || '').trim())
          || `请输入以下版本 ID 之一：${candidates.map(versionId).join('、')}`,
      },
    )
    await supersedeKnowledgeDocumentVersion(docId(), versionId(row), {
      confirm: true,
      replacement_version_id: String(value || '').trim(),
    })
    ElMessage.success('版本已被取代')
    await loadAll()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      ElMessage.error(error?.response?.data?.detail || '取代版本失败')
    }
  }
}

async function rollback(row) {
  if (!(await confirmAction(`确认回滚到版本 #${row.version_no}？当前正文将切换到该版本。`))) return
  try {
    await rollbackKnowledgeDocumentVersion(docId(), versionId(row), { confirm: true })
    ElMessage.success('已回滚到所选版本')
    await loadAll()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '回滚版本失败')
  }
}

async function runTransition() {
  if (!transition.target_status) return
  if (!(await confirmAction(`确认将文档生命周期切换为「${lifecycleLabel(transition.target_status)}」？`))) return
  transitioning.value = true
  try {
    await transitionKnowledgeDocumentLifecycle(docId(), {
      target_status: transition.target_status,
      reason: transition.reason || undefined,
    })
    ElMessage.success('生命周期已更新')
    transition.reason = ''
    await loadAll()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '生命周期流转失败')
  } finally {
    transitioning.value = false
  }
}

watch(
  () => props.modelValue,
  (value) => {
    if (!value) return
    tab.value = 'versions'
    lifecycle.value = null
    versions.value = []
    comparison.value = null
    selectedVersions.value = []
    transition.target_status = ''
    transition.reason = ''
    loadAll()
  },
)
</script>

<style scoped>
.doc-lifecycle-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin: 12px 0 4px;
}

.doc-lifecycle-meta,
.doc-lifecycle-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.doc-lifecycle-tabs {
  margin-top: 8px;
}

.doc-lifecycle-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}

.doc-lifecycle-compare {
  margin-top: 12px;
}

.doc-lifecycle-compare-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.doc-lifecycle-timeline {
  margin-top: 8px;
  padding-left: 4px;
}

.doc-lifecycle-event {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
</style>
