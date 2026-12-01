<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Lock /></el-icon></span>
          <h2>资源范围</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ total }}</div>
        <div class="stat-label">可见账号</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--warning': restrictedCount > 0 }">
        <div class="stat-value">{{ restrictedCount }}</div>
        <div class="stat-label">受限账号</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ scopeCount }}</div>
        <div class="stat-label">范围条目</div>
      </div>
    </div>

    <div class="netops-hint-strip">
      <span class="netops-hint-dot"></span>
      仅展示持有网络运维权限的账号；保存范围后账号进入受限模式，空范围表示没有资源访问权，全局管理员不受范围限制。
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head access-scope-filters">
          <el-input
            v-model="filters.q"
            size="small"
            clearable
            placeholder="账号或姓名"
            style="width: 220px"
            @keyup.enter="loadUsers"
            @clear="loadUsers"
          />
          <el-button size="small" type="primary" @click="loadUsers">查询</el-button>
        </div>
        <div class="workbench-card-actions">
          <el-button size="small" :loading="loading" @click="loadUsers">刷新</el-button>
        </div>
      </div>
      <el-table v-loading="loading" :data="users" stripe>
        <el-table-column label="账号" min-width="220">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.username }}</span>
              <span class="netops-device-sub">{{ row.display_name || row.email || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="角色" width="130">
          <template #default="{ row }">
            <el-tag size="small" :type="roleType(row.role)">{{ roleLabel(row.role) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="范围模式" width="140">
          <template #default="{ row }">
            <el-tag size="small" :type="row.scope_mode === 'restricted' ? 'warning' : 'info'">
              {{ scopeModeLabel(row.scope_mode) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="scope_count" label="范围条目" width="110" />
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openScopes(row)">配置范围</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无持有网络运维权限的账号" :image-size="80" /></template>
      </el-table>
      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="filters.page"
          v-model:page-size="filters.page_size"
          :total="total"
          :page-sizes="[20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="loadUsers"
          @size-change="loadUsers"
        />
      </div>
    </div>

    <el-drawer v-model="drawer.visible" :title="`资源范围 · ${drawer.username}`" size="72%">
      <div v-loading="drawer.loading" class="access-scope-drawer">
        <el-alert
          type="warning"
          :closable="false"
          show-icon
          title="保存后账号进入受限模式"
          description="空范围表示该账号没有任何网络运维资源权限；全局管理员不受范围限制。需要恢复全量访问时，添加一条「全部资源 / 全局 / *」。站点范围填写站点 ID，设备组范围填写设备组 ID。"
        />
        <div class="access-scope-toolbar">
          <span class="access-scope-summary">
            {{ drawer.user?.display_name || drawer.username }} · {{ roleLabel(drawer.user?.role) }} · 当前 {{ drawer.items.length }} 条
          </span>
          <el-button size="small" @click="addScopeRow">新增范围</el-button>
        </div>
        <el-table :data="drawer.items" size="small" stripe>
          <el-table-column label="资源类型" min-width="180">
            <template #default="{ row }">
              <el-select v-model="row.resource_type" filterable style="width: 100%" @change="onResourceChange(row)">
                <el-option
                  v-for="item in catalog.resources"
                  :key="item.resource_type"
                  :label="resourceLabel(item.resource_type)"
                  :value="item.resource_type"
                />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="范围类型" width="130">
            <template #default="{ row }">
              <el-select v-model="row.scope_type" style="width: 100%" @change="onScopeTypeChange(row)">
                <el-option
                  v-for="item in catalog.scope_types"
                  :key="item.value"
                  :label="item.label"
                  :value="item.value"
                />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="范围 ID" min-width="180">
            <template #default="{ row }">
              <el-select
                v-if="row.scope_type === 'site'"
                v-model="row.scope_id"
                filterable
                allow-create
                default-first-option
                clearable
                placeholder="选择或输入站点 ID"
                style="width: 100%"
              >
                <el-option
                  v-for="site in sites"
                  :key="site.id"
                  :label="site.site_name || site.id"
                  :value="site.id"
                />
              </el-select>
              <el-input
                v-else
                v-model="row.scope_id"
                :disabled="row.scope_type === 'global'"
                :placeholder="row.scope_type === 'global' ? '全局范围无需 ID' : '租户或设备组 ID'"
              />
            </template>
          </el-table-column>
          <el-table-column label="动作" min-width="240">
            <template #default="{ row }">
              <el-select v-model="row.actions" multiple filterable collapse-tags style="width: 100%">
                <el-option v-for="action in actionsFor(row.resource_type)" :key="action" :label="action" :value="action" />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column width="70">
            <template #default="{ $index }">
              <el-button link type="danger" size="small" @click="drawer.items.splice($index, 1)">移除</el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-if="!drawer.items.length" description="当前没有范围条目，保存后账号将失去资源访问权" :image-size="70" />
      </div>
      <template #footer>
        <el-button @click="drawer.visible = false">取消</el-button>
        <el-button type="primary" :loading="drawer.saving" @click="saveScopes">保存范围</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Lock } from '@element-plus/icons-vue'
import {
  getNetopsAccessScope,
  listCmdbSites,
  listNetopsAccessScopes,
  updateNetopsAccessScope,
} from '@/api/modules/netops'

const users = ref([])
const total = ref(0)
const loading = ref(false)
const filters = reactive({ q: '', page: 1, page_size: 20 })
const sites = ref([])
const catalog = ref({ scope_types: [], resources: [] })
const drawer = reactive({
  visible: false, loading: false, saving: false,
  username: '', user: null, items: [],
})

const restrictedCount = computed(
  () => users.value.filter((item) => item.scope_mode === 'restricted').length,
)
const scopeCount = computed(
  () => users.value.reduce((sum, item) => sum + (Number(item.scope_count) || 0), 0),
)

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

function roleLabel(value) {
  return { Administrator: '管理员', Operator: '操作员', Viewer: '查看者' }[value] || value || '-'
}

function roleType(value) {
  return { Administrator: 'danger', Operator: 'warning', Viewer: 'info' }[value] || 'info'
}

function scopeModeLabel(value) {
  return value === 'restricted' ? '受限' : '默认'
}

function resourceLabel(value) {
  return value === '*' ? '全部资源 (*)' : (value || '-')
}

function actionsFor(resourceType) {
  const entry = catalog.value.resources.find((item) => item.resource_type === resourceType)
  return entry?.actions || []
}

async function loadUsers() {
  loading.value = true
  try {
    const params = { page: filters.page, page_size: filters.page_size }
    if (filters.q) params.q = filters.q
    const data = await listNetopsAccessScopes(params)
    users.value = data?.items || []
    total.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载账号资源范围失败'))
  } finally {
    loading.value = false
  }
}

async function loadSites() {
  try {
    const data = await listCmdbSites({ page: 1, page_size: 200 })
    sites.value = data?.items || []
  } catch {
    sites.value = []
  }
}

async function openScopes(row) {
  drawer.username = row.username
  drawer.user = row
  drawer.items = []
  drawer.visible = true
  drawer.loading = true
  try {
    const data = await getNetopsAccessScope(row.username)
    drawer.user = data?.user || row
    catalog.value = data?.catalog || catalog.value
    drawer.items = (data?.items || []).map((item) => ({
      resource_type: item.resource_type || '*',
      scope_type: item.scope_type || 'global',
      scope_id: item.scope_id || '',
      actions: [...(item.actions || [])],
    }))
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载账号范围失败'))
  } finally {
    drawer.loading = false
  }
}

function addScopeRow() {
  const defaultResource = catalog.value.resources.find((item) => item.resource_type !== '*')
  drawer.items.push({
    resource_type: defaultResource?.resource_type || '*',
    scope_type: 'global',
    scope_id: '',
    actions: [],
  })
}

function onResourceChange(row) {
  row.actions = []
}

function onScopeTypeChange(row) {
  if (row.scope_type === 'global') row.scope_id = ''
}

function validateRows() {
  for (let index = 0; index < drawer.items.length; index += 1) {
    const row = drawer.items[index]
    if (!row.resource_type) return `第 ${index + 1} 条缺少资源类型`
    if (!row.scope_type) return `第 ${index + 1} 条缺少范围类型`
    if (row.scope_type !== 'global' && !row.scope_id) return `第 ${index + 1} 条必须填写范围 ID`
    if (!row.actions?.length) return `第 ${index + 1} 条至少选择一个动作`
  }
  return ''
}

async function saveScopes() {
  const problem = validateRows()
  if (problem) return ElMessage.warning(problem)
  drawer.saving = true
  try {
    const payload = drawer.items.map((row) => ({
      resource_type: row.resource_type,
      scope_type: row.scope_type,
      scope_id: row.scope_type === 'global' ? '' : row.scope_id,
      actions: row.actions,
    }))
    const data = await updateNetopsAccessScope(drawer.username, { scopes: payload })
    drawer.user = data?.user || drawer.user
    catalog.value = data?.catalog || catalog.value
    drawer.items = (data?.items || []).map((item) => ({
      resource_type: item.resource_type || '*',
      scope_type: item.scope_type || 'global',
      scope_id: item.scope_id || '',
      actions: [...(item.actions || [])],
    }))
    ElMessage.success('资源范围已保存')
    await loadUsers()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存资源范围失败'))
  } finally {
    drawer.saving = false
  }
}

onMounted(() => {
  loadUsers()
  loadSites()
})
</script>

<style scoped>
.access-scope-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.access-scope-drawer {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.access-scope-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.access-scope-summary {
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.netops-device-cell {
  display: flex;
  flex-direction: column;
  line-height: 1.35;
}

.netops-device-name {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-device-sub {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.netops-hint-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-regular);
  font-size: 13px;
}

.netops-hint-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--el-color-primary);
  flex: none;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>