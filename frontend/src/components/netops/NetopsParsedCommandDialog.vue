<template>
  <el-dialog
    v-model="visible"
    :title="`自定义查询 · ${device.hostname || device.ip_address || ''}`"
    width="900px"
    destroy-on-close
    class="netops-parsed-dialog"
  >
    <div class="pc-toolbar">
      <el-input
        v-model="name"
        size="small"
        maxlength="80"
        placeholder="查询名称（可选）"
        class="pc-name"
      />
      <el-select v-model="authRole" size="small" class="pc-role">
        <el-option label="自动（优先普通）" value="auto" />
        <el-option label="普通凭据" value="normal" />
      </el-select>
      <el-button
        type="primary"
        size="small"
        :loading="loading"
        :disabled="!command.trim()"
        @click="run"
      >
        {{ loading ? '执行中…' : '执行查询' }}
      </el-button>
    </div>

    <el-input
      v-model="command"
      type="textarea"
      :rows="5"
      resize="vertical"
      placeholder="每行一条只读命令，例如：show version&#10;show ip route"
    />
    <div class="pc-hint">
      每行一条命令，最多 20 条、单条 200 字符；只能执行当前设备已发布平台动作绑定的只读命令，
      查询使用普通设备账号。
    </div>

    <el-alert
      v-if="result"
      class="pc-summary"
      :type="result.success ? 'success' : 'warning'"
      :closable="false"
      show-icon
      :title="result.success ? '查询完成' : '查询部分失败'"
      :description="summaryDescription"
    />

    <template v-if="result?.records?.length">
      <div class="pc-section-title">解析记录（{{ result.count }} 条）</div>
      <el-table :data="result.records" size="small" max-height="320" border>
        <el-table-column
          v-for="field in result.fields"
          :key="field"
          :prop="field"
          :label="field"
          min-width="120"
          show-overflow-tooltip
        >
          <template #default="{ row }">{{ formatCell(row[field]) }}</template>
        </el-table-column>
      </el-table>
    </template>
    <el-empty
      v-else-if="result && !result.records.length"
      description="没有解析到结构化记录，可查看下方原始输出。"
      :image-size="56"
    />

    <el-collapse v-if="result?.categories?.length" class="pc-raw">
      <el-collapse-item
        v-for="category in result.categories"
        :key="category.key"
        :title="`原始输出 · ${category.key}`"
        name="raw"
      >
        <div
          v-for="(raw, index) in category.raw_outputs"
          :key="index"
          class="pc-raw-item"
        >
          <div class="pc-raw-head">
            <code>{{ raw.command }}</code>
            <el-tag size="small" type="info">{{ raw.action_code }}</el-tag>
            <el-tag v-if="raw.truncated" size="small" type="warning">已截断</el-tag>
          </div>
          <pre>{{ raw.output || '（无输出）' }}</pre>
        </div>
        <el-alert
          v-if="category.error"
          type="warning"
          :closable="false"
          show-icon
          :title="category.error"
        />
      </el-collapse-item>
    </el-collapse>

    <el-empty
      v-else-if="!loading && !result"
      description="填写命令后执行，结果按解析记录与原始输出展示。"
      :image-size="80"
    />

    <template #footer>
      <span class="pc-footer">
        <span v-if="result?.truncated">输出已按上限截断，请缩小命令范围。</span>
        <span v-else>查询通过已发布平台动作执行，原始输出仅用于排障。</span>
      </span>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { runDeviceParsedCommand } from '@/api/modules/netops'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  device: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const command = ref('')
const name = ref('')
const authRole = ref('normal')
const loading = ref(false)
const result = ref(null)

watch(visible, (value) => {
  if (!value) {
    result.value = null
  }
})

const summaryDescription = computed(() => {
  if (!result.value) return ''
  const parts = [
    `命令 ${result.value.commands?.length || 0} 条`,
    `记录 ${result.value.count || 0} 条`,
  ]
  if (result.value.error) {
    parts.push(result.value.error)
  }
  return parts.join(' · ')
})

function formatCell(value) {
  if (value === null || value === undefined) return '-'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

async function run() {
  const text = command.value.trim()
  if (!text) {
    ElMessage.warning('请填写需要执行的查询命令')
    return
  }
  loading.value = true
  try {
    result.value = await runDeviceParsedCommand(props.device.id, {
      command: text,
      name: name.value.trim(),
      auth_role: authRole.value,
    })
    if (!result.value.success) {
      ElMessage.warning(result.value.error || '部分命令执行失败')
    }
  } catch (error) {
    ElMessage.error(
      error?.response?.data?.detail
      || error?.response?.data?.message
      || '查询失败，请检查命令是否为已发布只读动作',
    )
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.pc-toolbar {
  display: flex;
  gap: 10px;
  margin-bottom: 10px;
  align-items: center;
}
.pc-name {
  width: 240px;
}
.pc-role {
  width: 150px;
}
.pc-hint {
  margin: 8px 0 16px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  line-height: 1.6;
}
.pc-summary {
  margin-bottom: 14px;
}
.pc-section-title {
  margin: 6px 0 10px;
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}
.pc-raw {
  margin-top: 14px;
}
.pc-raw-item + .pc-raw-item {
  margin-top: 12px;
}
.pc-raw-head {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 6px;
  flex-wrap: wrap;
}
.pc-raw-head code {
  font-size: 12px;
  color: var(--el-text-color-regular);
}
.pc-raw pre {
  margin: 0;
  padding: 10px 12px;
  max-height: 260px;
  overflow: auto;
  border-radius: 6px;
  background: var(--el-fill-color-light);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
}
.pc-footer {
  float: left;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  line-height: 32px;
}
</style>
