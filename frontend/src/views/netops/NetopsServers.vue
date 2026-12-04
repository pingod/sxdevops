<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Cpu /></el-icon></span>
          <h2>服务器资产</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.total || 0 }}</div>
        <div class="stat-label">资产总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ summary.by_type?.server || 0 }}</div>
        <div class="stat-label">服务器</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.by_type?.network_device || 0 }}</div>
        <div class="stat-label">网络设备</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--danger': (summary.warranty_expiring_soon || 0) > 0 }">
        <div class="stat-value">{{ summary.warranty_expiring_soon || 0 }}</div>
        <div class="stat-label">保修临期（{{ summary.warranty_soon_days || 90 }} 天）</div>
      </div>
    </div>

    <div class="netops-hint-strip">
      <span class="netops-hint-dot"></span>
      服务器台账来自物理资产，只读展示；详情抽屉可做连通性验证并维护 Web 访问入口，密码仅回显是否已设置，凭据、指纹字段不会在此页面返回。
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">资产概览</span>
          <span class="toolbar-desc">按在线状态、严重度、厂商与站点聚合，数据来自物理资产台账。</span>
        </div>
      </div>

      <div class="asset-summary-grid">
        <div class="asset-summary-panel">
          <div class="asset-summary-title">在线状态</div>
          <div class="asset-summary-chips">
            <span v-for="(count, key) in summary.by_online_status || {}" :key="`online-${key}`" class="asset-summary-chip">
              <span class="asset-summary-chip-label">{{ onlineStatusLabel(key) }}</span>
              <span class="asset-summary-chip-count">{{ count }}</span>
            </span>
            <span v-if="!Object.keys(summary.by_online_status || {}).length" class="asset-summary-empty">暂无数据</span>
          </div>
        </div>

        <div class="asset-summary-panel">
          <div class="asset-summary-title">严重度</div>
          <div class="asset-summary-chips">
            <span
              v-for="key in severityKeys"
              :key="`severity-${key}`"
              class="asset-summary-chip"
              :class="`asset-summary-chip--${key}`"
            >
              <span class="asset-summary-chip-label">{{ severityLabel(key) }}</span>
              <span class="asset-summary-chip-count">{{ summary.by_severity?.[key] || 0 }}</span>
            </span>
          </div>
        </div>

        <div class="asset-summary-panel">
          <div class="asset-summary-title">厂商分布</div>
          <div class="asset-summary-list">
            <div v-for="item in (summary.by_vendor || []).slice(0, 6)" :key="`vendor-${item.value}`" class="asset-summary-row">
              <span class="asset-summary-row-label">{{ item.value }}</span>
              <span class="asset-summary-row-count">{{ item.count }}</span>
            </div>
            <span v-if="!(summary.by_vendor || []).length" class="asset-summary-empty">暂无数据</span>
          </div>
        </div>

        <div class="asset-summary-panel">
          <div class="asset-summary-title">站点分布</div>
          <div class="asset-summary-list">
            <div v-for="item in (summary.by_site || []).slice(0, 6)" :key="`site-${item.value}`" class="asset-summary-row">
              <span class="asset-summary-row-label">{{ item.value }}</span>
              <span class="asset-summary-row-count">{{ item.count }}</span>
            </div>
            <span v-if="!(summary.by_site || []).length" class="asset-summary-empty">暂无数据</span>
          </div>
        </div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">资产分类树</span>
          <span class="toolbar-desc">按站点、资产类型、设备类别与在线状态聚合（共 {{ treeTotal }} 项资产）；点击站点或类型节点可回填下方台账筛选。</span>
        </div>
        <div class="workbench-card-actions">
          <span v-if="treeActiveLabel" class="netops-tree-active">
            当前范围：{{ treeActiveLabel }}
            <el-button link type="primary" size="small" @click="clearTreeFilter">清除</el-button>
          </span>
          <el-button :loading="treeLoading" @click="loadTree">
            <el-icon><RefreshRight /></el-icon>
            刷新分类树
          </el-button>
        </div>
      </div>

      <div v-loading="treeLoading" class="asset-tree-panel">
        <el-tree
          v-if="treeItems.length"
          :data="treeItems"
          node-key="id"
          :props="{ label: 'label', children: 'children' }"
          default-expand-all
          :expand-on-click-node="false"
          @node-click="applyTreeNode"
        >
          <template #default="{ data }">
            <span class="asset-tree-node">
              <span class="asset-tree-label">{{ data.label }}</span>
              <span class="asset-tree-count">{{ data.count }}</span>
            </span>
          </template>
        </el-tree>
        <el-empty v-else description="暂无资产分类数据" :image-size="72" />
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">服务器台账</span>
          <span class="toolbar-desc">按资产类型、站点、生命周期与关键词检索物理服务器。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="refresh">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input
            v-model="filters.keyword"
            clearable
            placeholder="搜索主机名、资产编号、序列号或 IP"
            style="width: 280px"
            @keyup.enter="reload"
            @clear="reload"
          />
          <el-select v-model="filters.asset_type" style="width: 140px" @change="reload">
            <el-option label="服务器" value="server" />
            <el-option label="网络设备" value="network_device" />
            <el-option label="全部类型" value="all" />
          </el-select>
          <el-select v-model="filters.site_id" clearable filterable placeholder="站点" style="width: 160px" @change="reload">
            <el-option
              v-for="site in options.sites"
              :key="site.id"
              :label="site.site_name || site.site_code || site.id"
              :value="site.id"
            />
          </el-select>
          <el-select v-model="filters.lifecycle_status" clearable placeholder="生命周期" style="width: 140px" @change="reload">
            <el-option v-for="item in options.lifecycle_statuses" :key="item" :label="item" :value="item" />
          </el-select>
          <el-select v-model="filters.vendor" clearable filterable placeholder="厂商" style="width: 130px" @change="reload">
            <el-option v-for="item in options.vendors" :key="item" :label="item" :value="item" />
          </el-select>
          <el-button @click="reload">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" row-key="id" stripe @row-click="openDetail">
        <el-table-column label="主机名 / 资产编号" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.hostname || row.asset_tag || row.id }}</span>
              <span class="netops-device-sub">{{ row.asset_tag || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="厂商 / 型号" min-width="160">
          <template #default="{ row }">{{ [row.vendor, row.model].filter(Boolean).join(' / ') || '-' }}</template>
        </el-table-column>
        <el-table-column prop="management_ip" label="管理 IP" width="140">
          <template #default="{ row }">{{ row.management_ip || '-' }}</template>
        </el-table-column>
        <el-table-column label="站点" min-width="140">
          <template #default="{ row }">{{ row.site_name || row.site_code || '-' }}</template>
        </el-table-column>
        <el-table-column label="机架" width="130">
          <template #default="{ row }">{{ rackText(row) }}</template>
        </el-table-column>
        <el-table-column label="生命周期" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="lifecycleTag(row.lifecycle_status)">{{ row.lifecycle_status || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="纳管" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.is_managed ? 'success' : 'info'">{{ row.is_managed ? '已纳管' : '未纳管' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openDetail(row)">详情</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无服务器资产" :image-size="80" />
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

    <el-drawer v-model="detailVisible" title="服务器资产详情" size="520px">
      <div v-if="detail" class="server-detail">
        <div class="server-detail-head">
          <div>
            <div class="server-detail-title">{{ detail.hostname || detail.asset_tag || detail.id }}</div>
            <div class="server-detail-sub">{{ detail.asset_tag || '-' }}</div>
          </div>
          <el-tag :type="lifecycleTag(detail.lifecycle_status)">{{ detail.lifecycle_status || '-' }}</el-tag>
        </div>

        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="资产类型">{{ detail.asset_type || '-' }}</el-descriptions-item>
          <el-descriptions-item label="厂商 / 型号">{{ [detail.vendor, detail.model].filter(Boolean).join(' / ') || '-' }}</el-descriptions-item>
          <el-descriptions-item label="序列号">{{ detail.serial_number || '-' }}</el-descriptions-item>
          <el-descriptions-item label="管理 IP">{{ detail.management_ip || '-' }}</el-descriptions-item>
          <el-descriptions-item label="业务 IP">{{ detail.business_ip || '-' }}</el-descriptions-item>
          <el-descriptions-item label="站点">{{ detail.site_name || detail.site_code || '-' }}</el-descriptions-item>
          <el-descriptions-item label="机架">{{ rackText(detail) }}</el-descriptions-item>
          <el-descriptions-item label="角色 / 分类">{{ [detail.device_role, detail.device_category].filter(Boolean).join(' / ') || '-' }}</el-descriptions-item>
          <el-descriptions-item label="平台">{{ detail.platform || '-' }}</el-descriptions-item>
          <el-descriptions-item label="连接方式">{{ detail.connection_method || '-' }}</el-descriptions-item>
          <el-descriptions-item label="纳管状态">{{ detail.is_managed ? '已纳管' : '未纳管' }}</el-descriptions-item>
          <el-descriptions-item label="功率 / 高度">{{ powerText(detail) }}</el-descriptions-item>
          <el-descriptions-item label="维保到期">{{ detail.warranty_expiry || '-' }}</el-descriptions-item>
          <el-descriptions-item label="最近确认">{{ formatTime(detail.last_confirmed_at) }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatTime(detail.updated_at) }}</el-descriptions-item>
          <el-descriptions-item label="备注">{{ detail.notes || '-' }}</el-descriptions-item>
        </el-descriptions>

        <div class="server-detail-section">
          <div class="server-detail-section-title">关联设备</div>
          <div v-if="detail.device_id" class="server-detail-muted">设备 ID：{{ detail.device_id }}</div>
          <div v-else class="server-detail-muted">该资产尚未关联到网络设备记录。</div>
        </div>

        <div v-loading="rotationLoading" class="server-detail-section">
          <div class="server-detail-section-head">
            <div>
              <div class="server-detail-section-title">密码轮换</div>
              <div class="server-detail-muted">按资产关联设备展示最近一次密码轮换状态，不展示口令或密文。</div>
            </div>
            <el-button size="small" :loading="rotationLoading" @click="loadRotationStatus(detail.id)">刷新</el-button>
          </div>
          <el-alert
            v-if="rotationError"
            type="warning"
            :closable="false"
            show-icon
            :title="rotationError"
          />
          <template v-else-if="rotationStatus">
            <div class="server-detail-head" style="margin-bottom: 8px">
              <el-tag :type="rotationTagType(rotationStatus.rotation_status)">
                {{ rotationLabel(rotationStatus.rotation_status) }}
              </el-tag>
            </div>
            <el-descriptions :column="2" border size="small">
              <el-descriptions-item label="最近轮换">{{ formatTime(rotationStatus.password_last_rotated) }}</el-descriptions-item>
              <el-descriptions-item label="生命周期">{{ rotationStatus.lifecycle_status || '-' }}</el-descriptions-item>
            </el-descriptions>
            <el-alert
              v-if="rotationStatus.takeover_error"
              type="error"
              :closable="false"
              show-icon
              style="margin-top: 8px"
              :title="rotationStatus.takeover_error"
            />
          </template>
          <div v-else class="server-detail-muted">尚未获取轮换状态。</div>
        </div>

        <div class="server-detail-section">
          <div class="server-detail-section-head">
            <div>
              <div class="server-detail-section-title">连通性验证</div>
              <div class="server-detail-muted">按资产管理地址做 ICMP 与管理端口 TCP 探测，不使用凭据。</div>
            </div>
            <el-button size="small" :loading="verifyLoading" @click="runVerify">验证连通性</el-button>
          </div>
          <template v-if="verifyResult">
            <el-alert
              :type="verifyResult.success ? 'success' : 'warning'"
              :closable="false"
              show-icon
              :title="verifyResult.message || '-'"
            />
            <el-table :data="verifyResult.stages || []" size="small" style="margin-top: 8px">
              <el-table-column prop="label" label="步骤" width="120" />
              <el-table-column label="结果" width="90">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.ok ? 'success' : 'danger'">{{ row.ok ? '通过' : '失败' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="detail" label="说明" min-width="180" />
              <el-table-column label="耗时" width="90">
                <template #default="{ row }">{{ row.latency_ms != null ? `${row.latency_ms} ms` : '-' }}</template>
              </el-table-column>
            </el-table>
            <div class="server-detail-muted" style="margin-top: 6px">检测时间：{{ formatTime(verifyResult.checked_at) }}</div>
          </template>
          <div v-else class="server-detail-muted">尚未验证。</div>
        </div>

        <div class="server-detail-section">
          <div class="server-detail-section-head">
            <div>
              <div class="server-detail-section-title">Web 访问入口</div>
              <div class="server-detail-muted">维护 BMC / iDRAC / iLO 等带外管理入口，密码只显示是否已设置。</div>
            </div>
            <el-button v-if="canManage" size="small" type="primary" @click="openProfileDialog()">
              <el-icon><Plus /></el-icon>
              新增入口
            </el-button>
          </div>
          <el-table
            v-loading="profileLoading"
            :data="profiles"
            row-key="id"
            size="small"
            stripe
          >
            <el-table-column label="入口" min-width="150">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.profile_name || '-' }}</span>
                  <span class="netops-device-sub">{{ profileUrl(row) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="凭据" min-width="130">
              <template #default="{ row }">
                <span class="netops-device-sub">{{ credentialModeText(row) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="110" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openProfileDialog(row)">编辑</el-button>
                <el-button link type="danger" size="small" @click="removeProfile(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 Web 访问入口" :image-size="60" />
            </template>
          </el-table>
        </div>
      </div>
    </el-drawer>

    <el-dialog
      v-model="profileDialogVisible"
      :title="profileForm.id ? '编辑 Web 访问入口' : '新增 Web 访问入口'"
      width="520px"
    >
      <el-form label-width="100px">
        <el-form-item label="入口名称">
          <el-input v-model="profileForm.profile_name" maxlength="100" placeholder="例如 iDRAC" />
        </el-form-item>
        <el-form-item label="协议 / 端口">
          <div class="server-profile-row">
            <el-select v-model="profileForm.scheme" style="width: 110px">
              <el-option label="https" value="https" />
              <el-option label="http" value="http" />
            </el-select>
            <el-input-number v-model="profileForm.port" :min="1" :max="65535" :controls="false" style="width: 120px" />
          </div>
        </el-form-item>
        <el-form-item label="路径">
          <el-input v-model="profileForm.path" maxlength="200" placeholder="/" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="profileForm.enabled" />
        </el-form-item>
        <el-form-item label="凭据模式">
          <el-radio-group v-model="profileForm.credential_mode">
            <el-radio label="inherit_asset">沿用资产凭据</el-radio>
            <el-radio label="independent">独立凭据</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="普通账号">
          <el-input v-model="profileForm.normal_username" maxlength="255" autocomplete="off" />
        </el-form-item>
        <el-form-item label="普通密码">
          <el-input
            v-model="profileForm.normal_password"
            type="password"
            show-password
            autocomplete="new-password"
            :placeholder="profileForm.id && profileForm.normal_password_set ? '留空表示保持不变' : ''"
          />
        </el-form-item>
        <el-form-item label="管理员账号">
          <el-input v-model="profileForm.admin_username" maxlength="255" autocomplete="off" />
        </el-form-item>
        <el-form-item label="管理员密码">
          <el-input
            v-model="profileForm.admin_password"
            type="password"
            show-password
            autocomplete="new-password"
            :placeholder="profileForm.id && profileForm.admin_password_set ? '留空表示保持不变' : ''"
          />
        </el-form-item>
        <div class="server-detail-muted">
          入口只写入资产台账，不会触发采集或下发设备配置；密码由引擎加密保存，接口只返回是否已设置。
        </div>
      </el-form>
      <template #footer>
        <el-button @click="profileDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="profileSaving" @click="saveProfile">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Cpu, Plus, RefreshRight } from '@element-plus/icons-vue'
import {
  createServerWebProfile,
  deleteServerWebProfile,
  getAssetSummary,
  getAssetTree,
  getServerAsset,
  getServerAssetOptions,
  getServerAssetRotationStatus,
  listServerAssets,
  listServerWebProfiles,
  updateServerWebProfile,
  verifyServerAsset,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.device.manage'))

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const options = ref({ asset_types: [], statuses: [], lifecycle_statuses: [], vendors: [], sites: [] })
const filters = ref({ keyword: '', asset_type: 'server', site_id: '', lifecycle_status: '', vendor: '' })
const summary = ref({})
const severityKeys = ['critical', 'major', 'warning', 'healthy']

const treeLoading = ref(false)
const treeItems = ref([])
const treeTotal = ref(0)
const treeActiveLabel = ref('')

const detailVisible = ref(false)
const detail = ref(null)
const verifyLoading = ref(false)
const verifyResult = ref(null)
const rotationStatus = ref(null)
const rotationLoading = ref(false)
const rotationError = ref('')
const ROTATION_STATUS_LABELS = {
  none: '未关联设备',
  pending: '待轮换',
  rotating: '轮换中',
  succeeded: '已轮换',
  failed: '轮换失败',
  skipped: '已跳过',
  disabled: '已停用',
}
const ROTATION_STATUS_TYPES = {
  succeeded: 'success',
  failed: 'danger',
  pending: 'warning',
  rotating: 'warning',
}

const profiles = ref([])
const profileLoading = ref(false)
const profileDialogVisible = ref(false)
const profileSaving = ref(false)
const profileForm = reactive({
  id: '',
  profile_name: '',
  scheme: 'https',
  port: 443,
  path: '/',
  enabled: true,
  credential_mode: 'inherit_asset',
  normal_username: '',
  normal_password: '',
  normal_password_set: false,
  admin_username: '',
  admin_password: '',
  admin_password_set: false,
})

const ONLINE_STATUS_LABELS = {
  online: '在线',
  offline: '离线',
  pending: '待确认',
  unknown: '未知',
}

const SEVERITY_LABELS = {
  critical: '严重',
  major: '重要',
  warning: '预警',
  healthy: '健康',
}

function onlineStatusLabel(key) {
  return ONLINE_STATUS_LABELS[key] || key || '未知'
}

function severityLabel(key) {
  return SEVERITY_LABELS[key] || key || '未知'
}

function errorText(error, fallback) {
  const detailText = error?.response?.data?.detail
  if (typeof detailText === 'string') return detailText
  return error?.message || fallback
}

function lifecycleTag(value) {
  return {
    production: 'success',
    staging: 'warning',
    maintenance: 'warning',
    retired: 'info',
    decommissioned: 'info',
  }[value] || 'info'
}

function rotationLabel(value) {
  return ROTATION_STATUS_LABELS[value] || value || '-'
}

function rotationTagType(value) {
  return ROTATION_STATUS_TYPES[value] || 'info'
}

function rackText(row) {
  if (!row) return '-'
  const rack = row.rack || row.rack_id || ''
  const unit = row.rack_unit || row.rack_position || ''
  if (!rack && !unit) return '-'
  return [rack, unit].filter(Boolean).join(' / ')
}

function powerText(row) {
  if (!row) return '-'
  const power = row.power_watts ? `${row.power_watts} W` : ''
  const height = row.u_height ? `${row.u_height}U` : ''
  return [power, height].filter(Boolean).join(' / ') || '-'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function loadOptions() {
  try {
    const data = await getServerAssetOptions()
    options.value = {
      asset_types: data?.asset_types || [],
      statuses: data?.statuses || [],
      lifecycle_statuses: data?.lifecycle_statuses || [],
      vendors: data?.vendors || [],
      sites: data?.sites || [],
    }
  } catch (error) {
    ElMessage.error(errorText(error, '加载筛选选项失败'))
  }
}

async function loadSummary() {
  try {
    const data = await getAssetSummary()
    summary.value = data || {}
  } catch (error) {
    summary.value = {}
    ElMessage.error(errorText(error, '加载资产概览失败'))
  }
}

async function loadTree() {
  treeLoading.value = true
  try {
    const data = await getAssetTree()
    treeItems.value = data?.items || []
    treeTotal.value = data?.total || 0
  } catch (error) {
    treeItems.value = []
    treeTotal.value = 0
    ElMessage.error(errorText(error, '加载资产分类树失败'))
  } finally {
    treeLoading.value = false
  }
}

function applyTreeNode(data) {
  if (!data?.branch) return
  const branch = data.branch
  if (branch.site_id && branch.site_id !== 'unassigned') {
    filters.value.site_id = branch.site_id
  } else if (branch.site_id === 'unassigned') {
    filters.value.site_id = ''
  }
  if (branch.asset_type) {
    filters.value.asset_type = branch.asset_type
  }
  treeActiveLabel.value = data.label
  reload()
}

function clearTreeFilter() {
  treeActiveLabel.value = ''
  filters.value.site_id = ''
  filters.value.asset_type = 'server'
  reload()
}

async function load() {
  loading.value = true
  try {
    const params = {
      page: page.value,
      page_size: pageSize.value,
      offset: (page.value - 1) * pageSize.value,
      keyword: filters.value.keyword || '',
      asset_type: filters.value.asset_type || 'server',
      site_id: filters.value.site_id || '',
      lifecycle_status: filters.value.lifecycle_status || '',
      vendor: filters.value.vendor || '',
    }
    const data = await listServerAssets(params)
    rows.value = data?.items || []
    total.value = data?.total || 0
  } catch (error) {
    rows.value = []
    total.value = 0
    ElMessage.error(errorText(error, '加载服务器资产失败'))
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
  loadSummary()
}

function refresh() {
  load()
  loadSummary()
  loadTree()
}

function profileUrl(row) {
  if (!row?.scheme) return '-'
  const port = Number(row.port) || 0
  const defaultPort = row.scheme === 'https' ? 443 : 80
  const host = detail.value?.management_ip || detail.value?.hostname || '管理地址'
  const portPart = port && port !== defaultPort ? `:${port}` : ''
  return `${row.scheme}://${host}${portPart}${row.path || '/'}`
}

function credentialModeText(row) {
  const mode = row?.credential_mode === 'independent' ? '独立凭据' : '沿用资产凭据'
  const flags = []
  if (row?.normal_password_set) flags.push('普通密码已设置')
  if (row?.admin_password_set) flags.push('管理员密码已设置')
  return flags.length ? `${mode} · ${flags.join('、')}` : mode
}

function resetProfileForm() {
  Object.assign(profileForm, {
    id: '',
    profile_name: '',
    scheme: 'https',
    port: 443,
    path: '/',
    enabled: true,
    credential_mode: 'inherit_asset',
    normal_username: '',
    normal_password: '',
    normal_password_set: false,
    admin_username: '',
    admin_password: '',
    admin_password_set: false,
  })
}

async function loadProfiles(assetId) {
  if (!assetId) {
    profiles.value = []
    return
  }
  profileLoading.value = true
  try {
    const data = await listServerWebProfiles(assetId)
    profiles.value = data?.items || []
  } catch (error) {
    profiles.value = []
    ElMessage.error(errorText(error, '加载 Web 访问入口失败'))
  } finally {
    profileLoading.value = false
  }
}

function openProfileDialog(row = null) {
  resetProfileForm()
  if (row) {
    Object.assign(profileForm, {
      id: row.id,
      profile_name: row.profile_name || '',
      scheme: row.scheme || 'https',
      port: Number(row.port) || (row.scheme === 'http' ? 80 : 443),
      path: row.path || '/',
      enabled: Boolean(row.enabled),
      credential_mode: row.credential_mode || 'inherit_asset',
      normal_username: row.normal_username || '',
      normal_password: '',
      normal_password_set: Boolean(row.normal_password_set),
      admin_username: row.admin_username || '',
      admin_password: '',
      admin_password_set: Boolean(row.admin_password_set),
    })
  }
  profileDialogVisible.value = true
}

async function saveProfile() {
  if (!detail.value?.id) return
  const payload = {
    profile_name: profileForm.profile_name || '',
    scheme: profileForm.scheme,
    port: profileForm.port,
    path: profileForm.path || '/',
    enabled: profileForm.enabled,
    credential_mode: profileForm.credential_mode,
    normal_username: profileForm.normal_username || '',
    admin_username: profileForm.admin_username || '',
  }
  if (profileForm.normal_password) payload.normal_password = profileForm.normal_password
  if (profileForm.admin_password) payload.admin_password = profileForm.admin_password
  profileSaving.value = true
  try {
    if (profileForm.id) {
      await updateServerWebProfile(detail.value.id, profileForm.id, payload)
      ElMessage.success('Web 访问入口已更新')
    } else {
      await createServerWebProfile(detail.value.id, payload)
      ElMessage.success('Web 访问入口已新增')
    }
    profileDialogVisible.value = false
    await loadProfiles(detail.value.id)
  } catch (error) {
    ElMessage.error(errorText(error, '保存 Web 访问入口失败'))
  } finally {
    profileSaving.value = false
  }
}

async function removeProfile(row) {
  if (!detail.value?.id || !row?.id) return
  try {
    await ElMessageBox.confirm(
      `确认删除访问入口「${row.profile_name || row.id}」？该操作只移除台账记录。`,
      '删除确认',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await deleteServerWebProfile(detail.value.id, row.id)
    ElMessage.success('Web 访问入口已删除')
    await loadProfiles(detail.value.id)
  } catch (error) {
    ElMessage.error(errorText(error, '删除 Web 访问入口失败'))
  }
}

async function runVerify() {
  if (!detail.value?.id) return
  verifyLoading.value = true
  try {
    verifyResult.value = await verifyServerAsset(detail.value.id)
    if (verifyResult.value?.success) {
      ElMessage.success('连通性验证通过')
    } else {
      ElMessage.warning(verifyResult.value?.message || '连通性验证未通过')
    }
  } catch (error) {
    ElMessage.error(errorText(error, '连通性验证失败'))
  } finally {
    verifyLoading.value = false
  }
}

async function openDetail(row) {
  if (!row?.id) return
  detail.value = row
  detailVisible.value = true
  verifyResult.value = null
  profiles.value = []
  rotationStatus.value = null
  rotationError.value = ''
  try {
    const data = await getServerAsset(row.id)
    if (data) detail.value = data
  } catch (error) {
    ElMessage.error(errorText(error, '加载资产详情失败'))
  }
  await Promise.all([loadProfiles(row.id), loadRotationStatus(row.id)])
}

async function loadRotationStatus(assetId) {
  rotationLoading.value = true
  rotationError.value = ''
  try {
    rotationStatus.value = await getServerAssetRotationStatus(assetId)
  } catch (error) {
    rotationStatus.value = null
    rotationError.value = errorText(error, '加载密码轮换状态失败')
  } finally {
    rotationLoading.value = false
  }
}

onMounted(() => {
  loadOptions()
  load()
  loadSummary()
  loadTree()
})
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

.asset-tree-panel {
  min-height: 120px;
  padding: 8px 16px 16px;
}

.asset-tree-node {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.asset-tree-label {
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.asset-tree-count {
  font-size: 12px;
  font-weight: 600;
  padding: 0 6px;
  border-radius: 8px;
  color: var(--el-text-color-secondary);
  background: var(--el-fill-color-light);
}

.netops-tree-active {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.netops-device-name {
  font-weight: 600;
}

.netops-device-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.server-detail {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.server-detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.server-detail-title {
  font-size: 16px;
  font-weight: 600;
}

.server-detail-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.server-detail-section {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.server-detail-section-title {
  font-weight: 600;
}

.server-detail-muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.server-detail-section-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.server-profile-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.asset-summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  padding: 16px;
}

.asset-summary-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px 16px;
  border-radius: 10px;
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-blank);
}

.asset-summary-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.asset-summary-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.asset-summary-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  background: var(--el-fill-color-light);
  font-size: 12px;
  color: var(--el-text-color-regular);
}

.asset-summary-chip--critical {
  background: var(--el-color-danger-light-9);
  color: var(--el-color-danger);
}

.asset-summary-chip--major {
  background: var(--el-color-warning-light-9);
  color: var(--el-color-warning);
}

.asset-summary-chip--warning {
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
}

.asset-summary-chip--healthy {
  background: var(--el-color-success-light-9);
  color: var(--el-color-success);
}

.asset-summary-chip-count {
  font-weight: 600;
}

.asset-summary-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.asset-summary-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 12px;
  color: var(--el-text-color-regular);
}

.asset-summary-row-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.asset-summary-row-count {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.asset-summary-empty {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

@media (max-width: 1200px) {
  .asset-summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .asset-summary-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
