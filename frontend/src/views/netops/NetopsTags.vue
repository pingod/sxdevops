<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><CollectionTag /></el-icon></span>
          <h2>标签目录</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.total_definitions || 0 }}</div>
        <div class="stat-label">启用标签</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ stats.used_definitions || 0 }}</div>
        <div class="stat-label">已使用</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.unused_definitions || 0 }}</div>
        <div class="stat-label">未使用</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ stats.tagged_devices || 0 }}</div>
        <div class="stat-label">已打标设备</div>
      </div>
    </div>

    <div class="netops-hint-strip">
      <span class="netops-hint-dot"></span>
      标签编码创建后不可修改；系统标签由平台维护，不能编辑或删除；使用中的标签需先停用，初始化可补齐缺失的内置标签。
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head tag-filters">
          <el-input
            v-model="filters.q"
            size="small"
            clearable
            placeholder="编码、名称或说明"
            style="width: 220px"
            @keyup.enter="load"
            @clear="load"
          />
          <el-select
            v-model="filters.category"
            size="small"
            clearable
            placeholder="分类"
            style="width: 160px"
            @change="load"
          >
            <el-option
              v-for="item in categories"
              :key="item.code"
              :label="categoryText(item)"
              :value="item.code"
            />
          </el-select>
          <el-button size="small" @click="load">查询</el-button>
        </div>
        <div class="workbench-card-actions">
          <el-button size="small" @click="openTagQuery">按标签查设备</el-button>
          <el-button v-if="canManage" size="small" @click="openBatchDialog">批量打标签</el-button>
          <el-button size="small" :loading="loading" @click="refreshAll">刷新</el-button>
          <el-button v-if="canManage" size="small" :loading="seeding" @click="seedBuiltin">初始化内置标签</el-button>
          <el-button v-if="canManage" size="small" type="primary" @click="openDialog()">新建标签</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column label="标签" min-width="210">
          <template #default="{ row }">
            <div class="tag-name-cell">
              <span class="tag-color" :style="{ backgroundColor: row.color || 'transparent' }"></span>
              <div class="tag-name-copy">
                <span class="tag-name">{{ row.label_zh || row.label }}</span>
                <span class="tag-code">{{ row.code }}</span>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="分类" width="140">
          <template #default="{ row }">{{ row.category_label_zh || row.category_label || row.category }}</template>
        </el-table-column>
        <el-table-column prop="description" label="说明" min-width="220" show-overflow-tooltip />
        <el-table-column label="已打标设备" width="110">
          <template #default="{ row }">{{ row.assignment_count || 0 }}</template>
        </el-table-column>
        <el-table-column label="排序 / 优先级" width="130">
          <template #default="{ row }">{{ row.sort_order ?? 0 }} / {{ row.priority ?? 0 }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="来源" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.is_system ? 'warning' : 'info'">{{ row.is_system ? '系统' : '自定义' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <template v-if="canManage && !row.is_system">
              <el-button link type="primary" size="small" @click="openDialog(row)">编辑</el-button>
              <el-button link type="danger" size="small" @click="remove(row)">删除</el-button>
            </template>
            <span v-else-if="row.is_system" class="tag-system-note">平台维护</span>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无标签" :image-size="80" /></template>
      </el-table>
    </div>

    <el-dialog v-model="dialog.visible" :title="dialog.id ? '编辑标签' : '新建标签'" width="620px" destroy-on-close>
      <el-form label-width="100px">
        <el-form-item label="分类">
          <el-select v-model="dialog.form.category" :disabled="!!dialog.id" style="width: 100%">
            <el-option
              v-for="item in userCategories"
              :key="item.code"
              :label="categoryText(item)"
              :value="item.code"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="标签编码">
          <el-input
            v-model="dialog.form.code"
            :disabled="!!dialog.id"
            maxlength="96"
            placeholder="小写字母开头，可含数字、点、短横线、下划线"
          />
        </el-form-item>
        <el-form-item label="标签名称">
          <el-input v-model="dialog.form.label" maxlength="64" />
        </el-form-item>
        <el-form-item label="中文名称">
          <el-input v-model="dialog.form.label_zh" maxlength="64" />
        </el-form-item>
        <el-form-item label="颜色">
          <el-color-picker v-model="dialog.form.color" />
        </el-form-item>
        <el-form-item label="图标">
          <el-input v-model="dialog.form.icon" maxlength="64" placeholder="可选，图标名称" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="dialog.form.description" type="textarea" :rows="2" maxlength="500" show-word-limit />
        </el-form-item>
        <el-form-item label="优先级">
          <el-input-number v-model="dialog.form.priority" :min="-10000" :max="10000" />
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="dialog.form.sort_order" :min="-10000" :max="10000" />
        </el-form-item>
        <el-form-item v-if="dialog.id" label="启用">
          <el-switch v-model="dialog.form.is_active" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="dialog.saving" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="tagQuery.visible" title="按标签查找设备" width="720px">
      <el-form label-width="90px">
        <el-form-item label="包含标签">
          <el-select v-model="tagQuery.include" multiple filterable style="width: 100%" placeholder="至少选择一个标签">
            <el-option
              v-for="item in rows"
              :key="item.id"
              :label="item.label_zh || item.label || item.code"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="匹配方式">
          <el-radio-group v-model="tagQuery.matchAll">
            <el-radio :value="true">同时满足全部标签</el-radio>
            <el-radio :value="false">满足任一标签</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="排除标签">
          <el-select v-model="tagQuery.exclude" multiple filterable style="width: 100%" placeholder="可选">
            <el-option
              v-for="item in rows"
              :key="item.id"
              :label="item.label_zh || item.label || item.code"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="结果">
          <div class="tag-query-result">
            <el-button size="small" type="primary" :loading="tagQuery.loading" @click="runTagQuery">查询设备</el-button>
            <span v-if="tagQuery.searched" class="netops-muted">命中 {{ tagQuery.result.total }} 台设备</span>
          </div>
        </el-form-item>
      </el-form>
      <el-table v-if="tagQuery.searched" :data="tagQuery.result.devices" size="small" stripe max-height="320">
        <el-table-column prop="hostname" label="主机名" min-width="180" />
        <el-table-column prop="ip_address" label="管理地址" width="150" />
        <el-table-column prop="platform" label="平台" width="120" />
        <el-table-column prop="status" label="状态" width="100" />
        <template #empty><el-empty description="没有匹配的设备" :image-size="60" /></template>
      </el-table>
      <template #footer>
        <el-button @click="tagQuery.visible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="batchDialog.visible" title="批量打标签" width="640px">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 12px"
        title="只追加标签，不覆盖设备已有标签；单次最多 200 台设备、50 个标签。"
      />
      <el-form label-width="90px">
        <el-form-item label="选择标签">
          <el-select v-model="batchDialog.tag_ids" multiple filterable style="width: 100%" placeholder="可多选">
            <el-option
              v-for="item in batchDialog.tagOptions"
              :key="item.id"
              :label="item.label_zh || item.label || item.code"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="选择设备">
          <el-select
            v-model="batchDialog.device_ids"
            multiple
            filterable
            remote
            reserve-keyword
            collapse-tags
            :remote-method="searchBatchDevices"
            :loading="batchDialog.deviceLoading"
            style="width: 100%"
            placeholder="输入主机名或管理地址搜索"
          >
            <el-option
              v-for="item in batchDialog.deviceOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="batchDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="batchDialog.saving" @click="submitBatchTags">确认打标</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  batchAssignDeviceTags,
  createTagDefinition,
  deleteTagDefinition,
  getTagStatistics,
  listDevices,
  listTagCategories,
  listTagDefinitions,
  queryDevicesByTags,
  seedBuiltinTags,
  updateTagDefinition,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.tag.manage'))

const rows = ref([])
const categories = ref([])
const stats = ref({})
const loading = ref(false)
const seeding = ref(false)
const filters = reactive({ q: '', category: '' })
const dialog = reactive({ visible: false, id: '', saving: false, form: {} })
const batchDialog = reactive({
  visible: false,
  saving: false,
  tag_ids: [],
  device_ids: [],
  tagOptions: [],
  deviceOptions: [],
  deviceLoading: false,
})
const tagQuery = reactive({
  visible: false,
  include: [],
  exclude: [],
  matchAll: true,
  loading: false,
  searched: false,
  result: { device_ids: [], devices: [], total: 0 },
})

const userCategories = computed(() => categories.value.filter((item) => item.code !== 'system_auto'))

function categoryText(item) {
  return item.label_zh || item.label || item.code
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || error?.message || fallback
}

function openTagQuery() {
  tagQuery.visible = true
  tagQuery.searched = false
  tagQuery.result = { device_ids: [], devices: [], total: 0 }
}

async function openBatchDialog() {
  batchDialog.tag_ids = []
  batchDialog.device_ids = []
  batchDialog.deviceOptions = []
  batchDialog.visible = true
  try {
    const data = await listTagDefinitions()
    batchDialog.tagOptions = (data?.items || []).filter((item) => item.is_active !== false)
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载标签选项失败'))
  }
}

async function searchBatchDevices(query) {
  if (!query) {
    batchDialog.deviceOptions = []
    return
  }
  batchDialog.deviceLoading = true
  try {
    const data = await listDevices({ q: query, page: 1, page_size: 20 })
    batchDialog.deviceOptions = (data?.items || []).map((item) => ({
      value: item.id,
      label: `${item.hostname || item.ip_address || item.id}${item.ip_address ? ` · ${item.ip_address}` : ''}`,
    }))
  } catch (error) {
    ElMessage.error(errorMessage(error, '搜索设备失败'))
  } finally {
    batchDialog.deviceLoading = false
  }
}

async function submitBatchTags() {
  if (!batchDialog.tag_ids.length) {
    ElMessage.warning('请选择标签')
    return
  }
  if (!batchDialog.device_ids.length) {
    ElMessage.warning('请选择设备')
    return
  }
  batchDialog.saving = true
  try {
    const data = await batchAssignDeviceTags({
      tag_ids: batchDialog.tag_ids,
      device_ids: batchDialog.device_ids,
    })
    ElMessage.success(`已新增 ${data?.assigned || 0} 个标签绑定`)
    batchDialog.visible = false
    await Promise.all([load(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '批量打标签失败'))
  } finally {
    batchDialog.saving = false
  }
}

async function runTagQuery() {
  if (!tagQuery.include.length) {
    ElMessage.warning('请至少选择一个包含标签')
    return
  }
  tagQuery.loading = true
  try {
    const data = await queryDevicesByTags({
      tag_ids: tagQuery.include.join(','),
      match_all: tagQuery.matchAll,
      exclude_tag_ids: tagQuery.exclude.join(','),
    })
    tagQuery.result = {
      device_ids: data?.device_ids || [],
      devices: data?.devices || [],
      total: data?.total ?? (data?.device_ids || []).length,
    }
    tagQuery.searched = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '按标签查询设备失败'))
  } finally {
    tagQuery.loading = false
  }
}

async function load() {
  loading.value = true
  try {
    const params = {}
    if (filters.q) params.q = filters.q
    if (filters.category) params.category = filters.category
    const data = await listTagDefinitions(params)
    rows.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载标签失败'))
  } finally {
    loading.value = false
  }
}

async function loadStats() {
  try {
    stats.value = (await getTagStatistics()) || {}
  } catch {
    stats.value = {}
  }
}

async function loadCategories() {
  try {
    const data = await listTagCategories()
    categories.value = data?.items || []
  } catch {
    categories.value = []
  }
}

async function refreshAll() {
  await Promise.all([load(), loadStats(), loadCategories()])
}

function openDialog(row = null) {
  dialog.id = row?.id || ''
  dialog.form = {
    category: row?.category || userCategories.value[0]?.code || '',
    code: row?.code || '',
    label: row?.label || '',
    label_zh: row?.label_zh || '',
    color: row?.color || '',
    icon: row?.icon || '',
    description: row?.description || '',
    priority: row?.priority ?? 0,
    sort_order: row?.sort_order ?? 0,
    is_active: row ? Boolean(row.is_active) : true,
  }
  dialog.visible = true
}

async function save() {
  const form = dialog.form
  if (!form.label) return ElMessage.warning('请填写标签名称')
  if (!dialog.id && !form.category) return ElMessage.warning('请选择标签分类')
  if (!dialog.id && !form.code) return ElMessage.warning('请填写标签编码')
  dialog.saving = true
  try {
    if (dialog.id) {
      await updateTagDefinition(dialog.id, {
        label: form.label,
        label_zh: form.label_zh,
        color: form.color || '',
        icon: form.icon,
        description: form.description,
        priority: form.priority,
        sort_order: form.sort_order,
        is_active: form.is_active ? 1 : 0,
      })
    } else {
      await createTagDefinition({
        category: form.category,
        code: form.code,
        label: form.label,
        label_zh: form.label_zh,
        color: form.color || '',
        icon: form.icon,
        description: form.description,
        priority: form.priority,
        sort_order: form.sort_order,
        resource_types: ['device'],
      })
    }
    ElMessage.success('标签已保存')
    dialog.visible = false
    await Promise.all([load(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存标签失败'))
  } finally {
    dialog.saving = false
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(
      `确认删除标签「${row.label_zh || row.label}」？使用中的标签需先停用。`,
      '删除标签',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await deleteTagDefinition(row.id)
    ElMessage.success('标签已删除')
    await Promise.all([load(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除标签失败'))
  }
}

async function seedBuiltin() {
  try {
    await ElMessageBox.confirm(
      '将补齐缺失的内置标签；已存在的标签不会被覆盖。',
      '初始化内置标签',
      { type: 'info' },
    )
  } catch {
    return
  }
  seeding.value = true
  try {
    const data = await seedBuiltinTags()
    ElMessage.success(`已新增 ${data?.inserted || 0} 个内置标签`)
    await Promise.all([load(), loadStats(), loadCategories()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '初始化内置标签失败'))
  } finally {
    seeding.value = false
  }
}

onMounted(refreshAll)
</script>

<style scoped>
.tag-query-result {
  display: flex;
  align-items: center;
  gap: 12px;
}

.tag-filters {
  display: flex;
  align-items: center;
  gap: 10px;
}

.tag-name-cell {
  display: flex;
  align-items: center;
  gap: 10px;
}

.tag-color {
  flex: 0 0 auto;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  border: 1px solid var(--el-border-color);
}

.tag-name-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.tag-name {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.tag-code {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.tag-system-note {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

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
</style>