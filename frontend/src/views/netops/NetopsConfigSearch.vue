<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Search /></el-icon></span>
          <h2>配置搜索</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ indexStatus.indexed_count ?? '-' }} / {{ indexStatus.snapshot_count ?? '-' }}</div>
        <div class="stat-label">已索引 / 快照</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ indexStatus.coverage_percent != null ? `${indexStatus.coverage_percent}%` : '-' }}</div>
        <div class="stat-label">索引覆盖率</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ searchResult.summary?.matches ?? 0 }}</div>
        <div class="stat-label">命中行数</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ searchResult.summary?.duration_ms != null ? `${searchResult.summary.duration_ms}ms` : '-' }}</div>
        <div class="stat-label">最近查询耗时</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">跨设备配置检索</span>
          <span class="toolbar-desc">按作用域读取快照并建立行级索引；支持文本、IP/CIDR、VLAN、接口、协议与结构化检索。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button @click="openDrawer">
            <el-icon><Collection /></el-icon>
            保存 / 最近
          </el-button>
          <el-button @click="refreshIndexStatus">
            <el-icon><RefreshRight /></el-icon>
            刷新索引
          </el-button>
          <el-button v-if="canManage" type="primary" :loading="rebuilding" @click="rebuildIndex">
            <el-icon><Refresh /></el-icon>
            重建索引
          </el-button>
          <el-button v-if="canManage" @click="openIndexJobs">
            索引任务
          </el-button>
        </div>
      </div>

      <div class="netops-search-bar">
        <el-autocomplete
          v-model="queryText"
          :fetch-suggestions="fetchSuggestions"
          :trigger-on-focus="false"
          value-key="value"
          placeholder="输入关键字、IP、VLAN 或配置片段"
          clearable
          class="netops-search-input"
          @keyup.enter="runSearch(1)"
        >
          <template #default="{ item }">
            <div class="netops-suggestion">
              <span>{{ item.value }}</span>
              <span class="netops-suggestion-category">{{ item.category || '' }}</span>
            </div>
          </template>
        </el-autocomplete>
        <el-select v-model="searchType" style="width: 140px">
          <el-option v-for="item in searchTypes" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select v-model="scope" style="width: 190px">
          <el-option v-for="item in scopes" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-select v-model="contextLines" style="width: 120px">
          <el-option label="上下文 1 行" :value="1" />
          <el-option label="上下文 2 行" :value="2" />
          <el-option label="上下文 4 行" :value="4" />
        </el-select>
        <el-button type="primary" :loading="searching" @click="runSearch(1)">
          <el-icon><Search /></el-icon>
          搜索
        </el-button>
        <el-button :disabled="!queryText" @click="openSaveDialog">保存条件</el-button>
        <el-button v-if="canManage" :disabled="!queryText.trim()" @click="openRuleDialog">生成规则</el-button>
        <el-dropdown trigger="click" :disabled="!queryText.trim()" @command="handleExport">
          <el-button :disabled="!queryText.trim()" :loading="exporting">
            导出结果
            <el-icon class="el-icon--right"><ArrowDown /></el-icon>
          </el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="csv">CSV</el-dropdown-item>
              <el-dropdown-item command="json">JSON</el-dropdown-item>
              <el-dropdown-item command="markdown">Markdown</el-dropdown-item>
              <el-dropdown-item command="xlsx">Excel</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>

      <div class="netops-search-filters">
        <el-select v-model="filters.vendors" multiple collapse-tags clearable placeholder="厂商" style="width: 200px">
          <el-option v-for="item in vendorOptions" :key="item" :label="item" :value="item" />
        </el-select>
        <el-select v-model="filters.platforms" multiple collapse-tags clearable placeholder="平台" style="width: 200px">
          <el-option v-for="item in platformOptions" :key="item" :label="item" :value="item" />
        </el-select>
        <el-select v-model="filters.roles" multiple collapse-tags clearable placeholder="角色" style="width: 180px">
          <el-option v-for="item in roleOptions" :key="item" :label="item" :value="item" />
        </el-select>
        <el-select v-model="filters.config_types" multiple collapse-tags clearable placeholder="配置类型" style="width: 170px">
          <el-option label="运行配置" value="running" />
          <el-option label="启动配置" value="startup" />
        </el-select>
      </div>

      <div v-if="isAdmin" class="netops-sensitive-bar">
        <el-checkbox v-model="includeSensitive">查看敏感原文</el-checkbox>
        <el-input
          v-if="includeSensitive"
          v-model="sensitiveReason"
          maxlength="200"
          placeholder="查看原因（必填，写入审计）"
          style="width: 300px"
        />
        <span class="netops-sensitive-hint">敏感原文仅对管理员开放；每次查询都会写入配置搜索审计。</span>
      </div>

      <el-alert v-if="searchResult.interpretation" type="info" :closable="false" show-icon style="margin-bottom: 12px">
        <template #title>
          {{ searchResult.interpretation.title }}：{{ searchResult.interpretation.description }}
        </template>
        <div v-for="warning in searchResult.interpretation.warnings || []" :key="warning">{{ warning }}</div>
      </el-alert>
      <el-alert
        v-if="searchResult.summary?.truncated"
        type="warning"
        :closable="false"
        show-icon
        title="本次查询达到快照读取上限，结果可能不完整；请缩小作用域或增加过滤条件。"
        style="margin-bottom: 12px"
      />

      <el-table v-loading="searching" :data="searchResult.results || []" stripe row-key="device_id">
        <el-table-column type="expand">
          <template #default="{ row }">
            <div class="netops-match-list">
              <div v-for="match in row.matches" :key="`${row.device_id}-${match.line}`" class="netops-match-item">
                <div class="netops-match-head">
                  <span class="netops-match-line">L{{ match.line }}</span>
                  <el-tag size="small" type="info">{{ match.object_type }}</el-tag>
                  <span class="netops-match-reason">{{ match.match_reason }}</span>
                  <span v-if="match.object_key" class="netops-match-object">{{ match.object_key }}</span>
                </div>
                <div v-for="context in match.context" :key="context.line" class="netops-context-line" :class="{ 'is-hit': context.line === match.line }">
                  <span class="netops-context-number">{{ context.line }}</span>
                  <span class="netops-context-content">{{ context.content }}</span>
                </div>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="设备" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.hostname || row.device_id }}</span>
              <span class="netops-device-sub">{{ row.ip_address || '-' }} · {{ row.platform || row.vendor || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="site" label="站点" width="120" />
        <el-table-column prop="role" label="角色" width="110" />
        <el-table-column label="命中" width="80">
          <template #default="{ row }">{{ row.total_matches }}</template>
        </el-table-column>
        <el-table-column label="快照时间" width="170">
          <template #default="{ row }">{{ formatTime(row.snapshot_time) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDeviceMatches(row)">命中明细</el-button>
            <el-button link type="primary" size="small" @click="openAssociations(row)">关联信息</el-button>
          </template>
        </el-table-column>
        <el-table-column label="时间范围" min-width="220">
          <template #default="{ row }">
            {{ formatTime(row.first_seen) }} ~ {{ formatTime(row.last_seen) }}
            <span v-if="row.occurrence_count > 1" class="netops-occurrence">共 {{ row.occurrence_count }} 次</span>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty :description="searched ? '没有匹配的配置内容' : '输入条件开始搜索'" :image-size="80" />
        </template>
      </el-table>

      <div class="workbench-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="searchResult.total || 0"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="runSearch"
          @size-change="runSearch(1)"
        />
      </div>
    </div>

    <el-drawer v-model="drawerVisible" title="保存与最近搜索" size="480px">
      <el-tabs v-model="drawerTab">
        <el-tab-pane label="已保存" name="saved">
          <el-table :data="savedSearches" size="small" stripe max-height="520">
            <el-table-column prop="name" label="名称" min-width="140">
              <template #default="{ row }">
                <span>{{ row.name }}</span>
                <el-tag v-if="row.is_favorite" size="small" type="warning" style="margin-left: 6px">常用</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="query_text" label="查询" min-width="130" show-overflow-tooltip />
            <el-table-column label="操作" width="120">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="applySaved(row)">应用</el-button>
                <el-button link type="danger" size="small" @click="removeSaved(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无保存的搜索" :image-size="70" />
            </template>
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="最近" name="recent">
          <div class="netops-recent-toolbar">
            <el-button size="small" :disabled="!recentSearches.length" @click="clearRecent">清空最近记录</el-button>
          </div>
          <el-table :data="recentSearches" size="small" stripe max-height="500">
            <el-table-column prop="query_text" label="查询" min-width="150" show-overflow-tooltip />
            <el-table-column prop="result_count" label="结果" width="70" />
            <el-table-column label="时间" width="160">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="70">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="applyRecent(row)">重查</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无查询记录" :image-size="70" />
            </template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-drawer>

    <el-dialog
      v-model="deviceMatchesVisible"
      :title="`设备命中明细 · ${deviceMatchDevice?.hostname || deviceMatchDevice?.device_id || ''}`"
      width="820px"
    >
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="按历史快照检索当前查询条件，最多返回 100 条命中；敏感原文始终脱敏。"
        style="margin-bottom: 12px"
      />
      <div v-loading="deviceMatchesLoading">
        <div v-for="match in deviceMatches" :key="`detail-${match.line}-${match.match_reason}`" class="netops-match-item">
          <div class="netops-match-head">
            <span class="netops-match-line">L{{ match.line }}</span>
            <el-tag size="small" type="info">{{ match.object_type }}</el-tag>
            <span class="netops-match-reason">{{ match.match_reason }}</span>
            <span v-if="match.object_key" class="netops-match-object">{{ match.object_key }}</span>
          </div>
          <div
            v-for="context in match.context"
            :key="context.line"
            class="netops-context-line"
            :class="{ 'is-hit': context.line === match.line }"
          >
            <span class="netops-context-number">{{ context.line }}</span>
            <span class="netops-context-content">{{ context.content }}</span>
          </div>
        </div>
        <el-empty
          v-if="!deviceMatchesLoading && !deviceMatches.length"
          description="该设备没有匹配的配置内容"
          :image-size="80"
        />
      </div>
    </el-dialog>

    <el-dialog
      v-model="associationsVisible"
      :title="`关联信息 · ${associationDevice?.hostname || associationDevice?.device_id || ''}`"
      width="900px"
    >
      <div v-loading="associationsLoading">
        <div class="toolbar-title">拓扑链路</div>
        <el-table :data="associations.topology || []" size="small" stripe max-height="220">
          <el-table-column label="本端" min-width="170">
            <template #default="{ row }">{{ row.source_hostname || row.source_device_id }} · {{ row.source_port || '-' }}</template>
          </el-table-column>
          <el-table-column label="对端" min-width="170">
            <template #default="{ row }">{{ row.target_hostname || row.target_device_id }} · {{ row.target_port || '-' }}</template>
          </el-table-column>
          <el-table-column label="置信度" width="90">
            <template #default="{ row }">{{ Math.round((row.confidence || 0) * 100) }}%</template>
          </el-table-column>
          <el-table-column prop="status" label="状态" width="90" />
          <el-table-column prop="link_kind" label="类型" width="100" />
          <el-table-column label="最后发现" width="170">
            <template #default="{ row }">{{ formatTime(row.last_seen) }}</template>
          </el-table-column>
          <template #empty>
            <el-empty description="该设备暂无拓扑链路" :image-size="70" />
          </template>
        </el-table>

        <div class="toolbar-title" style="margin-top: 16px">地址台账</div>
        <el-table :data="associations.ipam || []" size="small" stripe max-height="220">
          <el-table-column prop="address" label="地址" width="140" />
          <el-table-column prop="hostname" label="主机名" width="150" />
          <el-table-column label="设备 / 接口" min-width="190">
            <template #default="{ row }">{{ row.device_id || '-' }} · {{ row.interface_name || '-' }}</template>
          </el-table-column>
          <el-table-column prop="status" label="状态" width="90" />
          <el-table-column label="前缀" min-width="160">
            <template #default="{ row }">{{ row.prefix || '-' }}<span v-if="row.prefix_name"> · {{ row.prefix_name }}</span></template>
          </el-table-column>
          <el-table-column prop="site_id" label="站点" width="110" />
          <template #empty>
            <el-empty description="没有按当前查询条件关联的地址记录" :image-size="70" />
          </template>
        </el-table>
      </div>
    </el-dialog>

    <el-dialog v-model="indexJobsVisible" title="配置搜索索引任务" width="880px">
      <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px">
        <span class="toolbar-desc">按创建时间倒序展示最近 20 次索引重建，处理数 = 完成 + 失败。</span>
        <el-button :loading="indexJobsLoading" @click="loadIndexJobs">刷新</el-button>
      </div>
      <el-table v-loading="indexJobsLoading" :data="indexJobs" size="small" stripe max-height="440">
        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="indexJobTagType(row.status)">{{ indexJobLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="作用域" min-width="170">
          <template #default="{ row }">
            {{ row.scope_type || 'all' }}<span v-if="row.scope_value"> · {{ row.scope_value }}</span>
          </template>
        </el-table-column>
        <el-table-column label="完成 / 总数" width="130">
          <template #default="{ row }">{{ row.completed_items }} / {{ row.total_items }}</template>
        </el-table-column>
        <el-table-column prop="failed_items" label="失败" width="80" />
        <el-table-column prop="requested_by" label="请求人" width="120" />
        <el-table-column label="错误摘要" min-width="200">
          <template #default="{ row }">{{ row.error_text || '-' }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无索引任务记录" :image-size="70" />
        </template>
      </el-table>
    </el-dialog>

    <el-dialog v-model="saveVisible" title="保存搜索条件" width="520px">
      <el-form label-width="90px">
        <el-form-item label="名称">
          <el-input v-model="saveForm.name" maxlength="80" placeholder="便于识别的名称" />
        </el-form-item>
        <el-form-item label="查询">
          <el-input :model-value="queryText" disabled />
        </el-form-item>
        <el-form-item label="设为常用">
          <el-switch v-model="saveForm.is_favorite" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="saveVisible = false">取消</el-button>
        <el-button type="primary" :loading="saveLoading" :disabled="!saveForm.name" @click="saveSearch">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="ruleVisible" title="从搜索生成合规规则" width="560px">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        :title="ruleForm.search_type === 'REGEX' ? '匹配内容按正则写入合规规则' : '匹配内容会转义为字面量后写入合规规则'"
        style="margin-bottom: 12px"
      />
      <el-form label-width="96px">
        <el-form-item label="查询">
          <el-input :model-value="ruleForm.query" disabled />
        </el-form-item>
        <el-form-item label="规则名称">
          <el-input v-model="ruleForm.name" maxlength="160" placeholder="例如：禁止明文口令" />
        </el-form-item>
        <el-form-item label="规则类型">
          <el-select v-model="ruleForm.rule_type" style="width: 100%">
            <el-option label="要求存在（命中次数达标）" value="require" />
            <el-option label="禁止出现（命中次数超限即不合规）" value="forbid" />
          </el-select>
        </el-form-item>
        <el-form-item label="级别">
          <el-select v-model="ruleForm.severity" style="width: 100%">
            <el-option label="严重" value="critical" />
            <el-option label="高" value="high" />
            <el-option label="中" value="medium" />
            <el-option label="低" value="low" />
            <el-option label="提示" value="info" />
          </el-select>
        </el-form-item>
        <el-form-item label="最少次数">
          <el-input-number v-model="ruleForm.minimum_count" :min="1" :max="1000" controls-position="right" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="ruleForm.description" maxlength="2000" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="整改建议">
          <el-input v-model="ruleForm.remediation" maxlength="2000" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="ruleVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="ruleSaving"
          :disabled="!ruleForm.name.trim()"
          @click="saveComplianceRule"
        >
          生成规则
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown, Collection, Refresh, RefreshRight, Search } from '@element-plus/icons-vue'
import {
  clearRecentConfigSearches,
  createComplianceRuleFromSearch,
  createSavedConfigSearch,
  deleteSavedConfigSearch,
  exportConfigSearch,
  getConfigSearchIndexStatus,
  getConfigSearchAssociations,
  getConfigSearchDeviceMatches,
  getConfigSearchSuggestions,
  getRecentConfigSearches,
  listConfigSearchIndexJobs,
  listDevices,
  listSavedConfigSearches,
  queryConfigSearch,
  rebuildConfigSearchIndex,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.config.manage'))
const isAdmin = computed(() => Boolean(authStore.currentUser?.is_superuser) || canManage.value)

const queryText = ref('')
const searchType = ref('AUTO')
const scope = ref('LATEST_VALID_RUNNING')
const contextLines = ref(2)
const page = ref(1)
const pageSize = ref(20)
const searching = ref(false)
const searched = ref(false)
const searchResult = ref({})
const indexStatus = ref({})
const rebuilding = ref(false)
const exporting = ref(false)
const ruleVisible = ref(false)
const ruleSaving = ref(false)
const ruleForm = ref(emptyRuleForm())

function emptyRuleForm() {
  return {
    query: '',
    search_type: 'AUTO',
    name: '',
    rule_type: 'require',
    severity: 'medium',
    minimum_count: 1,
    description: '',
    remediation: '',
  }
}
const indexJobsVisible = ref(false)
const indexJobsLoading = ref(false)
const indexJobs = ref([])
const deviceMatchesVisible = ref(false)
const deviceMatchesLoading = ref(false)
const deviceMatches = ref([])
const deviceMatchDevice = ref(null)
const associationsVisible = ref(false)
const associationsLoading = ref(false)
const associations = ref({ ipam: [], topology: [] })
const associationDevice = ref(null)
const filters = ref({ vendors: [], platforms: [], roles: [], config_types: [] })
const includeSensitive = ref(false)
const sensitiveReason = ref('')
const platformOptions = ref([])
const roleOptions = ref([])

const drawerVisible = ref(false)
const drawerTab = ref('saved')
const savedSearches = ref([])
const recentSearches = ref([])

const saveVisible = ref(false)
const saveLoading = ref(false)
const saveForm = ref({ name: '', is_favorite: false })

const TYPE_OPTIONS = [
  { label: '自动识别', value: 'AUTO' },
  { label: '文本', value: 'TEXT' },
  { label: '精确文本', value: 'EXACT_TEXT' },
  { label: 'IPv4', value: 'IPV4' },
  { label: 'IPv6', value: 'IPV6' },
  { label: 'CIDR', value: 'CIDR' },
  { label: 'VLAN', value: 'VLAN' },
  { label: 'ASN', value: 'ASN' },
  { label: '接口', value: 'INTERFACE' },
  { label: '协议', value: 'PROTOCOL' },
  { label: '结构化', value: 'STRUCTURED' },
  { label: '正则（管理员）', value: 'REGEX' },
]

const SCOPE_OPTIONS = [
  { label: '最新有效运行配置', value: 'LATEST_VALID_RUNNING' },
  { label: '最新运行配置', value: 'LATEST_RUNNING' },
  { label: '全部最新配置', value: 'ALL_LATEST' },
  { label: '全部历史', value: 'HISTORY' },
  { label: '运行配置历史', value: 'RUNNING_HISTORY' },
  { label: '启动配置历史', value: 'STARTUP_HISTORY' },
  { label: '指定基线', value: 'BASELINE' },
  { label: '模板中心', value: 'TEMPLATES' },
]

const searchTypes = computed(() => TYPE_OPTIONS.filter((item) => item.value !== 'REGEX' || isAdmin.value))
const scopes = SCOPE_OPTIONS
const vendorOptions = ref([])

function formatTime(value) {
  if (!value) return '-'
  return String(value).replace('T', ' ').replace(/\.\d+/, '').replace(/(Z|[+-]\d{2}:?\d{2})$/, '')
}

function activeFilters() {
  return Object.fromEntries(
    Object.entries(filters.value).filter(([, value]) => Array.isArray(value) ? value.length : value),
  )
}

function searchPayload() {
  return {
    query: queryText.value.trim(),
    search_type: searchType.value,
    scope: scope.value,
    filters: activeFilters(),
    page: page.value,
    page_size: pageSize.value,
    context_lines: contextLines.value,
    include_sensitive: includeSensitive.value,
    sensitive_confirmed: includeSensitive.value,
    sensitive_reason: includeSensitive.value ? sensitiveReason.value.trim() : '',
  }
}

function openRuleDialog() {
  const query = queryText.value.trim()
  if (!query) {
    ElMessage.warning('请先输入查询条件')
    return
  }
  ruleForm.value = {
    ...emptyRuleForm(),
    query,
    search_type: searchType.value,
    name: query.slice(0, 60),
  }
  ruleVisible.value = true
}

async function saveComplianceRule() {
  if (ruleSaving.value) return
  ruleSaving.value = true
  try {
    const payload = {
      query: ruleForm.value.query,
      search_type: ruleForm.value.search_type,
      name: ruleForm.value.name.trim(),
      rule_type: ruleForm.value.rule_type,
      severity: ruleForm.value.severity,
      minimum_count: ruleForm.value.minimum_count,
      description: ruleForm.value.description,
      remediation: ruleForm.value.remediation,
    }
    await createComplianceRuleFromSearch(payload)
    ElMessage.success('合规规则已生成，可在配置 Diff 的「规则管理」中查看')
    ruleVisible.value = false
  } catch {
    // 请求拦截器已统一提示错误原因。
  } finally {
    ruleSaving.value = false
  }
}

const EXPORT_EXTENSIONS = { csv: 'csv', json: 'json', markdown: 'md', xlsx: 'xlsx' }
const EXPORT_LABELS = { csv: 'CSV', json: 'JSON', markdown: 'Markdown', xlsx: 'Excel' }

async function handleExport(format) {
  const query = queryText.value.trim()
  if (!query || exporting.value) return
  exporting.value = true
  try {
    const payload = {
      query,
      search_type: searchType.value,
      scope: scope.value,
      filters: activeFilters(),
      context_lines: contextLines.value,
    }
    const response = await exportConfigSearch(payload, format)
    const blob = response instanceof Blob ? response : new Blob([response])
    const stamp = new Date().toISOString().slice(0, 19).replace(/[-:T]/g, '')
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `config_search_${stamp}.${EXPORT_EXTENSIONS[format] || 'dat'}`
    link.click()
    window.URL.revokeObjectURL(url)
    ElMessage.success(`已导出 ${EXPORT_LABELS[format] || format} 结果（最多 100 条命中设备）`)
  } catch {
    // 请求拦截器已统一提示错误原因。
  } finally {
    exporting.value = false
  }
}

async function runSearch(targetPage = page.value) {
  if (!queryText.value.trim()) {
    ElMessage.warning('请输入查询条件')
    return
  }
  if (includeSensitive.value && !sensitiveReason.value.trim()) {
    ElMessage.warning('查看敏感原文必须填写原因')
    return
  }
  page.value = targetPage
  searching.value = true
  try {
    searchResult.value = await queryConfigSearch(searchPayload())
    searched.value = true
    const results = searchResult.value.results || []
    vendorOptions.value = [...new Set([...vendorOptions.value, ...results.map((row) => row.vendor).filter(Boolean)])]
    platformOptions.value = [...new Set([...platformOptions.value, ...results.map((row) => row.platform).filter(Boolean)])]
    roleOptions.value = [...new Set([...roleOptions.value, ...results.map((row) => row.role).filter(Boolean)])]
  } finally {
    searching.value = false
  }
}

async function fetchSuggestions(keyword, callback) {
  if (!keyword || keyword.length < 1) {
    callback([])
    return
  }
  try {
    const data = await getConfigSearchSuggestions({ q: keyword, limit: 10 })
    const items = data?.items || []
    callback(items.map((item) => ({ ...item, value: item.value || item })))
  } catch {
    callback([])
  }
}

async function refreshIndexStatus() {
  indexStatus.value = await getConfigSearchIndexStatus()
}

async function openAssociations(row) {
  associationDevice.value = row
  associationsVisible.value = true
  associationsLoading.value = true
  associations.value = { ipam: [], topology: [] }
  try {
    associations.value = await getConfigSearchAssociations({
      device_id: row.device_id,
      address: row.ip_address || '',
    })
  } finally {
    associationsLoading.value = false
  }
}

async function openDeviceMatches(row) {
  if (!queryText.value) {
    ElMessage.warning('请先输入查询条件')
    return
  }
  deviceMatchDevice.value = row
  deviceMatchesVisible.value = true
  deviceMatchesLoading.value = true
  deviceMatches.value = []
  try {
    const data = await getConfigSearchDeviceMatches(row.device_id, {
      query: queryText.value,
      search_type: searchType.value,
      scope: 'HISTORY',
      page_size: 100,
      context_lines: 3,
    })
    deviceMatches.value = data?.results?.[0]?.matches || []
  } finally {
    deviceMatchesLoading.value = false
  }
}

function indexJobLabel(value) {
  return { pending: '待执行', running: '执行中', completed: '已完成', failed: '失败' }[value] || value || '未知'
}

function indexJobTagType(value) {
  return { pending: 'info', running: 'warning', completed: 'success', failed: 'danger' }[value] || 'info'
}

async function loadIndexJobs() {
  indexJobsLoading.value = true
  try {
    const data = await listConfigSearchIndexJobs({ limit: 20 })
    indexJobs.value = data?.items || []
  } finally {
    indexJobsLoading.value = false
  }
}

function openIndexJobs() {
  indexJobsVisible.value = true
  loadIndexJobs()
}

async function rebuildIndex() {
  await ElMessageBox.confirm('重建索引会重新解析并写入配置搜索文档，是否继续？', '重建索引', { type: 'warning' })
  rebuilding.value = true
  try {
    const result = await rebuildConfigSearchIndex({ limit: 500 })
    ElMessage.success(`索引重建完成，已处理 ${result.indexed_snapshots ?? 0} 份快照`)
    await refreshIndexStatus()
  } finally {
    rebuilding.value = false
  }
}

async function openDrawer() {
  drawerVisible.value = true
  await Promise.all([loadSaved(), loadRecent()])
}

async function loadSaved() {
  const data = await listSavedConfigSearches()
  savedSearches.value = data?.items || []
}

async function loadRecent() {
  recentSearches.value = (await getRecentConfigSearches({ limit: 30 })) || []
}

function openSaveDialog() {
  saveForm.value = { name: queryText.value.slice(0, 40), is_favorite: false }
  saveVisible.value = true
}

async function saveSearch() {
  saveLoading.value = true
  try {
    await createSavedConfigSearch({
      name: saveForm.value.name,
      query: queryText.value.trim(),
      search_type: searchType.value,
      scope: scope.value,
      filters: activeFilters(),
      is_favorite: saveForm.value.is_favorite,
    })
    ElMessage.success('搜索条件已保存')
    saveVisible.value = false
    await loadSaved()
  } finally {
    saveLoading.value = false
  }
}

async function applySaved(row) {
  queryText.value = row.query_text || ''
  searchType.value = row.search_type || 'AUTO'
  scope.value = row.search_scope || 'LATEST_VALID_RUNNING'
  filters.value = { vendors: [], platforms: [], roles: [], config_types: [], ...(row.filters || {}) }
  drawerVisible.value = false
  await runSearch(1)
}

async function removeSaved(row) {
  await ElMessageBox.confirm(`确认删除保存的搜索「${row.name}」？`, '删除搜索', { type: 'warning' })
  await deleteSavedConfigSearch(row.id)
  ElMessage.success('已删除')
  await loadSaved()
}

async function applyRecent(row) {
  queryText.value = row.query_text || ''
  searchType.value = row.search_type || 'AUTO'
  scope.value = row.search_scope || 'LATEST_VALID_RUNNING'
  try {
    filters.value = { vendors: [], platforms: [], roles: [], config_types: [], ...(JSON.parse(row.filters_json || '{}')) }
  } catch {
    filters.value = { vendors: [], platforms: [], roles: [], config_types: [] }
  }
  drawerVisible.value = false
  await runSearch(1)
}

async function clearRecent() {
  await ElMessageBox.confirm('清空当前账号的最近查询记录？', '清空记录', { type: 'warning' })
  await clearRecentConfigSearches()
  recentSearches.value = []
  ElMessage.success('已清空')
}

async function loadDeviceOptions() {
  try {
    const data = await listDevices(
      { page: 1, page_size: 500 },
      { skipErrorMessage: true },
    )
    const items = data?.items || []
    vendorOptions.value = [...new Set(items.map((row) => row.vendor).filter(Boolean))]
    platformOptions.value = [...new Set(items.map((row) => row.platform).filter(Boolean))]
    roleOptions.value = [...new Set(items.map((row) => row.role).filter(Boolean))]
  } catch {
    // 仅配置权限的用户仍可搜索；筛选项从查询结果中补充。
  }
}

onMounted(async () => {
  await Promise.all([refreshIndexStatus(), loadDeviceOptions()])
})
</script>

<style scoped>
.netops-search-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 10px;
}

.netops-search-input {
  flex: 1;
  min-width: 260px;
}

.netops-search-filters {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 14px;
}

.netops-sensitive-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
  padding: 8px 12px;
  border: 1px solid var(--el-color-warning-light-5);
  border-radius: 10px;
  background: var(--el-color-warning-light-9);
}

.netops-sensitive-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.netops-suggestion {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.netops-suggestion-category {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-device-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.netops-device-name {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-device-sub {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.netops-match-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 6px 12px 10px 42px;
}

.netops-match-item {
  border-left: 3px solid var(--el-color-primary-light-5);
  padding-left: 12px;
}

.netops-match-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.netops-match-line {
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  color: var(--el-color-primary);
}

.netops-match-object {
  color: var(--el-text-color-regular);
}

.netops-context-line {
  display: flex;
  gap: 10px;
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
  line-height: 1.6;
  color: var(--el-text-color-regular);
}

.netops-context-line.is-hit {
  background: var(--el-color-warning-light-9);
  color: var(--el-color-warning-dark-2);
}

.netops-context-number {
  min-width: 42px;
  text-align: right;
  color: var(--el-text-color-placeholder);
  user-select: none;
}

.netops-context-content {
  white-space: pre-wrap;
  word-break: break-all;
}

.netops-occurrence {
  margin-left: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.netops-recent-toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 10px;
}
</style>