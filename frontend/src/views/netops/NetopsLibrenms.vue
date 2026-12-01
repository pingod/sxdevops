<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Connection /></el-icon></span>
          <h2>LibreNMS 兼容</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ instances.items.length }}</div>
        <div class="stat-label">实例总数</div>
      </div>
      <div class="audit-card audit-card--inline" :class="healthyCount ? 'audit-card--success' : 'audit-card--warning'">
        <div class="stat-value">{{ healthyCount }}</div>
        <div class="stat-label">健康实例</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ enabledCount }}</div>
        <div class="stat-label">已启用</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ bindings.items.length }}</div>
        <div class="stat-label">设备绑定</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">LibreNMS 实例</span>
          <span class="toolbar-desc">新建实例默认停用；通过健康检查后才能启用。API Token 来自凭据中心的 api_token 凭据。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="instances.loading" @click="loadAll">刷新</el-button>
          <el-button v-if="canManage" type="primary" @click="openInstanceDialog()">新建实例</el-button>
        </div>
      </div>

      <el-table v-loading="instances.loading" :data="instances.items" stripe empty-text="尚未配置 LibreNMS 实例">
        <el-table-column label="实例" min-width="220">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.display_name }}</span>
              <span class="netops-device-sub">{{ row.base_url }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="健康" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="healthTagType(row.health_state)">
              {{ healthLabel(row.health_state) }}
            </el-tag>
            <span class="netops-device-sub">{{ row.health_checked_at ? formatTime(row.health_checked_at) : '未检查' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="版本" min-width="150">
          <template #default="{ row }">
            <span>{{ row.engine_version || '-' }}</span>
            <span class="netops-device-sub">{{ row.engine_commit || '' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="凭据" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="row.has_token ? 'success' : 'danger'">
              {{ row.has_token ? '已配置' : '缺失' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="350" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :loading="instances.checkingId === row.id" @click="checkHealth(row)">健康检查</el-button>
            <el-button link type="primary" size="small" @click="viewNativeDevices(row)">设备</el-button>
            <el-button link type="primary" size="small" @click="openAlertsDrawer(row)">告警</el-button>
            <template v-if="canManage">
              <el-button link type="primary" size="small" @click="openInstanceDialog(row)">编辑</el-button>
              <el-button link :type="row.enabled ? 'warning' : 'success'" size="small" @click="toggleInstance(row)">
                {{ row.enabled ? '停用' : '启用' }}
              </el-button>
              <el-button link type="danger" size="small" @click="removeInstance(row)">删除</el-button>
            </template>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">设备绑定</span>
          <span class="toolbar-desc">绑定前会向 LibreNMS 校验原生设备 ID；需要已启用且健康的实例。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button
            v-if="canManage"
            :disabled="!bindingSelection.length"
            :loading="bindings.bulkDisabling"
            @click="bulkDisableSelectedBindings"
          >批量停用{{ bindingSelection.length ? ` (${bindingSelection.length})` : '' }}</el-button>
          <el-button v-if="canManage" type="primary" @click="openBindingDialog">新建绑定</el-button>
        </div>
      </div>

      <el-table
        v-loading="bindings.loading"
        :data="bindings.items"
        row-key="device_id"
        stripe
        empty-text="尚未绑定设备"
        @selection-change="onBindingSelectionChange"
      >
        <el-table-column v-if="canManage" type="selection" width="46" />
        <el-table-column label="网络设备" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.hostname || row.device_id }}</span>
              <span class="netops-device-sub">{{ row.device_id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="LibreNMS 设备" min-width="200">
          <template #default="{ row }">
            <span>{{ row.librenms_hostname || row.librenms_device_id || '-' }}</span>
            <span class="netops-device-sub">{{ row.instance_name || row.instance_id }}</span>
          </template>
        </el-table-column>
        <el-table-column label="期望 / 同步" width="160">
          <template #default="{ row }">
            <el-tag size="small" :type="row.desired_state === 'enabled' ? 'success' : 'info'">
              {{ row.desired_state === 'enabled' ? '启用' : '停用' }}
            </el-tag>
            <span class="netops-device-sub">{{ syncLabel(row.sync_status) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="最近同步" min-width="160">
          <template #default="{ row }">{{ formatTime(row.last_sync_at) }}</template>
        </el-table-column>
        <el-table-column label="错误" min-width="160">
          <template #default="{ row }">{{ row.last_error_code || '-' }}</template>
        </el-table-column>
        <el-table-column v-if="canManage" label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button
              link
              type="danger"
              size="small"
              :disabled="row.desired_state === 'disabled'"
              @click="disableBinding(row)"
            >停用</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">无线控制器</span>
          <span class="toolbar-desc">{{ wirelessSummary }}</span>
        </div>
        <div class="workbench-card-actions">
          <el-select
            v-model="wireless.instanceId"
            size="small"
            filterable
            placeholder="选择 LibreNMS 实例"
            style="width: 200px"
            @change="applyWirelessInstance"
          >
            <el-option v-for="item in instances.items" :key="item.id" :label="item.display_name" :value="item.id" />
          </el-select>
          <el-button :loading="wireless.loading" :disabled="!wireless.instanceId" @click="loadWireless">刷新</el-button>
          <el-button
            v-if="canManage"
            :disabled="!wirelessInstanceReady"
            :loading="wireless.syncing"
            @click="syncWireless"
          >{{ wireless.summary.sync_status === 'failed' ? '重试同步' : '同步控制器' }}</el-button>
          <el-button
            v-if="canManage"
            :disabled="!wireless.selection.length"
            @click="openWirelessBindDialog"
          >批量绑定{{ wireless.selection.length ? ` (${wireless.selection.length})` : '' }}</el-button>
        </div>
      </div>

      <el-alert
        v-if="wireless.summary.sync_status === 'failed'"
        type="error"
        :closable="false"
        show-icon
        :title="`上次同步失败：${wireless.summary.sync_error_code || 'unknown'}`"
        style="margin-bottom: 12px"
      />

      <el-table
        v-loading="wireless.loading"
        :data="wireless.items"
        row-key="id"
        size="small"
        stripe
        empty-text="尚未同步无线控制器"
        @selection-change="(rows) => (wireless.selection = rows)"
      >
        <el-table-column v-if="canManage" type="selection" width="46" />
        <el-table-column label="主机名" min-width="180">
          <template #default="{ row }">
            <span class="netops-device-name">{{ row.hostname }}</span>
            <span class="netops-device-sub">{{ row.native_device_id }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="os_key" label="OS" width="130" />
        <el-table-column prop="hardware" label="型号" min-width="180" show-overflow-tooltip />
        <el-table-column prop="version" label="版本" min-width="130" show-overflow-tooltip />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.native_status === 'up' ? 'success' : 'info'">
              {{ row.native_status || '-' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="绑定设备" min-width="170">
          <template #default="{ row }">
            <span>{{ row.bound_hostname || '未绑定' }}</span>
            <span v-if="row.bound_device_id" class="netops-device-sub">{{ row.bound_device_id }}</span>
          </template>
        </el-table-column>
        <el-table-column label="最近采集" min-width="150">
          <template #default="{ row }">{{ row.last_polled_at || '-' }}</template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-model:current-page="wireless.page"
        v-model:page-size="wireless.page_size"
        :total="wireless.total"
        :page-sizes="[50, 100, 200]"
        layout="total, sizes, prev, pager, next"
        @current-change="loadWireless"
        @size-change="applyWirelessFilters"
      />
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">设备识别规则</span>
          <span class="toolbar-desc">{{ rulesSummary }}</span>
        </div>
        <div class="workbench-card-actions">
          <el-input
            v-model="rules.search"
            size="small"
            clearable
            placeholder="搜索 OS / 平台 / 厂商"
            style="width: 200px"
            @change="applyRulesFilters"
          />
          <el-select v-model="rules.status" size="small" style="width: 120px" @change="applyRulesFilters">
            <el-option label="全部状态" value="" />
            <el-option label="生效" value="active" />
            <el-option label="仅识别" value="identity_only" />
            <el-option label="停用" value="inactive" />
          </el-select>
          <el-button :loading="rules.loading" @click="loadRules">刷新</el-button>
          <el-button v-if="canManage" type="primary" :loading="rules.syncing" @click="syncRules">同步规则</el-button>
        </div>
      </div>

      <el-table v-loading="rules.loading" :data="rules.items" stripe size="small" empty-text="尚未同步识别规则">
        <el-table-column prop="os_key" label="OS Key" min-width="150" />
        <el-table-column prop="platform" label="平台" min-width="140" />
        <el-table-column prop="display_name" label="名称" min-width="160" />
        <el-table-column prop="vendor" label="厂商" width="120" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="ruleStatusType(row.rule_status)">{{ ruleStatusLabel(row.rule_status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="source_path" label="来源" min-width="200" show-overflow-tooltip />
        <el-table-column label="生成时间" min-width="150">
          <template #default="{ row }">{{ formatTime(row.generated_at) }}</template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-model:current-page="rules.page"
        v-model:page-size="rules.page_size"
        :total="rules.total"
        :page-sizes="[20, 50, 100]"
        layout="total, sizes, prev, pager, next"
        @current-change="loadRules"
        @size-change="applyRulesFilters"
      />
    </div>

    <el-dialog v-model="instanceDialog.visible" :title="instanceDialog.id ? '编辑 LibreNMS 实例' : '新建 LibreNMS 实例'" width="560px">
      <el-form label-width="120px">
        <el-form-item label="名称" required>
          <el-input v-model="instanceDialog.displayName" maxlength="128" />
        </el-form-item>
        <el-form-item label="Base URL" required>
          <el-input v-model="instanceDialog.baseUrl" maxlength="512" placeholder="http://librenms:8000" />
        </el-form-item>
        <el-form-item label="API Token 凭据" required>
          <el-select v-model="instanceDialog.tokenCredentialId" filterable style="width: 100%" placeholder="选择 api_token 凭据">
            <el-option
              v-for="item in credentials.items"
              :key="item.id"
              :label="item.credential_name || item.id"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-if="instanceDialog.id" label="启用">
          <el-switch v-model="instanceDialog.enabled" :disabled="instanceDialog.healthState !== 'healthy'" />
          <span class="netops-device-sub">仅健康实例可启用</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="instanceDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="instanceDialog.saving" @click="saveInstance">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="bindingDialog.visible" title="新建设备绑定" width="600px">
      <el-form label-width="120px">
        <el-form-item label="网络设备" required>
          <el-select v-model="bindingDialog.deviceId" filterable style="width: 100%" placeholder="选择设备">
            <el-option
              v-for="item in devices.items"
              :key="item.id"
              :label="`${item.hostname || item.id} (${item.ip_address || item.management_ip || '-'})`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="LibreNMS 实例" required>
          <el-select v-model="bindingDialog.instanceId" style="width: 100%" placeholder="选择已启用且健康的实例">
            <el-option
              v-for="item in bindableInstances"
              :key="item.id"
              :label="item.display_name"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="原生设备 ID" required>
          <el-input v-model="bindingDialog.nativeDeviceId" maxlength="128" placeholder="LibreNMS device_id" />
        </el-form-item>
        <el-form-item label="原生主机名">
          <el-input v-model="bindingDialog.nativeHostname" maxlength="255" placeholder="可选，留空取 LibreNMS 返回值" />
        </el-form-item>
        <el-form-item label="采集器">
          <el-input v-model="bindingDialog.collectorId" maxlength="128" placeholder="可选" />
        </el-form-item>
        <el-form-item label="Poller 组">
          <el-input v-model="bindingDialog.pollerGroup" maxlength="128" placeholder="可选" />
        </el-form-item>
        <el-form-item label="期望状态">
          <el-radio-group v-model="bindingDialog.desiredState">
            <el-radio value="enabled">启用</el-radio>
            <el-radio value="disabled">停用</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="bindingDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="bindingDialog.saving" @click="saveBinding">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="wirelessBindDialog.visible" title="批量绑定无线控制器" width="720px">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">已选 {{ wirelessBindDialog.rows.length }} 个控制器</span>
          <span class="toolbar-desc">为每个控制器选择本地网络设备；未选择的行不会提交。</span>
        </div>
      </div>
      <el-table :data="wirelessBindDialog.rows" size="small" max-height="420">
        <el-table-column label="无线控制器" min-width="200">
          <template #default="{ row }">
            <span class="netops-device-name">{{ row.controller.hostname }}</span>
            <span class="netops-device-sub">#{{ row.controller.native_device_id }} · {{ row.controller.os_key || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="本地网络设备" min-width="240">
          <template #default="{ row }">
            <el-select v-model="row.deviceId" filterable clearable size="small" placeholder="选择设备" style="width: 100%">
              <el-option
                v-for="item in devices.items"
                :key="item.id"
                :label="`${item.hostname || item.id} (${item.ip_address || '-'})`"
                :value="item.id"
              />
            </el-select>
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="wirelessBindDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="wirelessBindDialog.saving" @click="submitWirelessBindings">提交绑定</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="nativeDrawer.visible" :title="`LibreNMS 原生设备 · ${nativeDrawer.instanceName}`" size="58%">
      <div v-loading="nativeDrawer.loading">
        <el-table :data="nativeDrawer.items" size="small" empty-text="没有返回设备">
          <el-table-column prop="device_id" label="设备 ID" width="100" />
          <el-table-column prop="hostname" label="主机名" min-width="180" />
          <el-table-column prop="ip" label="IP" min-width="140" />
          <el-table-column prop="os" label="系统" width="120" />
          <el-table-column prop="status" label="状态" width="100" />
        </el-table>
      </div>
    </el-drawer>

    <el-drawer v-model="alertDrawer.visible" :title="`LibreNMS 告警 · ${alertDrawer.instanceName}`" size="62%">
      <div v-loading="alertDrawer.loading">
        <div class="section-toolbar">
          <div class="toolbar-head">
            <span class="toolbar-title">告警归集</span>
            <span class="toolbar-desc">{{ alertSummary }}</span>
          </div>
          <div class="workbench-card-actions">
            <el-select v-model="alertDrawer.status" size="small" style="width: 120px" @change="applyAlertFilters">
              <el-option label="全部状态" value="" />
              <el-option label="未恢复" value="open" />
              <el-option label="已恢复" value="resolved" />
            </el-select>
            <el-button size="small" :loading="alertDrawer.loading" @click="loadAlerts">刷新</el-button>
            <el-button
              v-if="canManage"
              type="primary"
              size="small"
              :loading="alertDrawer.syncing"
              :disabled="!alertDrawer.instanceEnabled"
              @click="syncAlerts"
            >同步告警</el-button>
          </div>
        </div>
        <el-table :data="alertDrawer.items" size="small" stripe empty-text="尚未同步告警">
          <el-table-column label="级别" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="severityTagType(row.severity)">{{ row.severity }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="title" label="规则" min-width="180" show-overflow-tooltip />
          <el-table-column prop="message" label="内容" min-width="240" show-overflow-tooltip />
          <el-table-column prop="device_id" label="网络设备" min-width="150">
            <template #default="{ row }">{{ row.device_id || '未绑定' }}</template>
          </el-table-column>
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="row.resolved_at ? 'info' : 'danger'">
                {{ row.resolved_at ? '已恢复' : '未恢复' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="发生时间" min-width="160">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
          <el-table-column label="恢复时间" min-width="160">
            <template #default="{ row }">{{ row.resolved_at ? formatTime(row.resolved_at) : '-' }}</template>
          </el-table-column>
        </el-table>
        <el-pagination
          v-model:current-page="alertDrawer.page"
          v-model:page-size="alertDrawer.page_size"
          :total="alertDrawer.total"
          :page-sizes="[20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="loadAlerts"
          @size-change="applyAlertFilters"
        />
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Connection } from '@element-plus/icons-vue'
import {
  bulkDisableLibrenmsBindings,
  bulkUpsertLibrenmsBindings,
  checkLibrenmsHealth,
  createLibrenmsInstance,
  deleteLibrenmsInstance,
  disableLibrenmsBinding,
  getLibrenmsRulesStatus,
  listCredentials,
  listDevices,
  listLibrenmsBindings,
  listLibrenmsInstanceAlerts,
  listLibrenmsInstances,
  listLibrenmsNativeDevices,
  listLibrenmsRules,
  listLibrenmsWirelessControllers,
  syncLibrenmsAlerts,
  syncLibrenmsRules,
  syncLibrenmsWirelessControllers,
  updateLibrenmsInstance,
  upsertLibrenmsBinding,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.platform.manage'))

const instances = reactive({ items: [], loading: false, checkingId: '' })
const bindings = reactive({ items: [], loading: false, bulkDisabling: false })
const bindingSelection = ref([])
const credentials = reactive({ items: [] })
const devices = reactive({ items: [] })
const healthyCount = computed(() => instances.items.filter((item) => item.health_state === 'healthy').length)
const enabledCount = computed(() => instances.items.filter((item) => item.enabled).length)
const bindableInstances = computed(() => instances.items.filter((item) => item.enabled && item.health_state === 'healthy'))
const wireless = reactive({
  instanceId: '',
  items: [],
  total: 0,
  page: 1,
  page_size: 50,
  loading: false,
  syncing: false,
  selection: [],
  summary: {},
})
const wirelessBindDialog = reactive({ visible: false, saving: false, rows: [] })
const wirelessInstance = computed(() => instances.items.find((item) => item.id === wireless.instanceId) || null)
const wirelessInstanceReady = computed(() => Boolean(
  wirelessInstance.value?.enabled && wirelessInstance.value?.health_state === 'healthy',
))
const wirelessSummary = computed(() => {
  const item = wirelessInstance.value
  if (!item) return '选择实例后同步该实例的无线控制器；同步以原生设备 ID 幂等写入。'
  const summary = wireless.summary || {}
  const status = summary.sync_status || item.wireless_sync_status || 'idle'
  const statusLabel = { idle: '未同步', syncing: '同步中', synced: '已同步', failed: '失败' }[status] || status
  const parts = [`${statusLabel} · ${summary.controller_count ?? item.wireless_controller_count ?? 0} 个控制器`]
  const syncedAt = summary.last_synced_at || item.wireless_last_synced_at
  if (syncedAt) parts.push(`最近同步 ${formatTime(syncedAt)}`)
  if (status === 'failed') parts.push(summary.sync_error_code || item.wireless_sync_error_code || 'unknown')
  return parts.join(' · ')
})

const instanceDialog = reactive({
  visible: false,
  saving: false,
  id: '',
  displayName: '',
  baseUrl: '',
  tokenCredentialId: '',
  enabled: false,
  healthState: 'unknown',
})
const bindingDialog = reactive({
  visible: false,
  saving: false,
  deviceId: '',
  instanceId: '',
  nativeDeviceId: '',
  nativeHostname: '',
  collectorId: '',
  pollerGroup: '',
  desiredState: 'enabled',
})
const nativeDrawer = reactive({ visible: false, loading: false, instanceName: '', items: [] })
const rules = reactive({
  items: [],
  total: 0,
  page: 1,
  page_size: 20,
  status: '',
  search: '',
  loading: false,
  syncing: false,
  summary: {},
})
const alertDrawer = reactive({
  visible: false,
  loading: false,
  syncing: false,
  instanceId: '',
  instanceName: '',
  instanceEnabled: false,
  items: [],
  total: 0,
  page: 1,
  page_size: 20,
  status: '',
  summary: {},
})
const rulesSummary = computed(() => {
  const summary = rules.summary
  if (!summary.total) return '来自内置 LibreNMS 规则源（os_detection / os_discovery），同步后用于设备平台识别。'
  const commit = String(summary.source_commit || '').slice(0, 8)
  return `共 ${summary.total} 条 · 生效 ${summary.active || 0} · 仅识别 ${summary.identity_only || 0} · 停用 ${summary.inactive || 0} · 厂商 ${summary.vendors || 0}${commit ? ` · 源提交 ${commit}` : ''}`
})
const alertSummary = computed(() => {
  if (!alertDrawer.summary.active && !alertDrawer.summary.synced_at) {
    return '同步活跃告警到告警中心；源端清除后自动标记恢复。'
  }
  const parts = [
    `活动 ${alertDrawer.summary.active || 0}`,
    `新增 ${alertDrawer.summary.created || 0}`,
    `更新 ${alertDrawer.summary.updated || 0}`,
    `恢复 ${alertDrawer.summary.resolved || 0}`,
  ]
  if (alertDrawer.summary.synced_at) parts.push(`同步于 ${formatTime(alertDrawer.summary.synced_at)}`)
  return parts.join(' · ')
})

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function healthLabel(value) {
  return { healthy: '健康', unavailable: '不可达', error: '错误', unknown: '未检查' }[value] || value || '未检查'
}
function healthTagType(value) {
  if (value === 'healthy') return 'success'
  if (value === 'error' || value === 'unavailable') return 'danger'
  return 'info'
}
function syncLabel(value) {
  return { pending: '待同步', synced: '已同步', failed: '失败', disabled: '已停用' }[value] || value || '-'
}
function ruleStatusLabel(value) {
  return { active: '生效', identity_only: '仅识别', inactive: '停用' }[value] || value || '-'
}
function ruleStatusType(value) {
  if (value === 'active') return 'success'
  if (value === 'identity_only') return 'warning'
  return 'info'
}
function severityTagType(value) {
  return { critical: 'danger', major: 'danger', warning: 'warning', info: 'info' }[value] || 'info'
}

async function loadInstances() {
  instances.loading = true
  try {
    const data = await listLibrenmsInstances()
    instances.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    instances.items = []
  } finally {
    instances.loading = false
  }
  ensureWirelessInstance()
}

function ensureWirelessInstance() {
  if (!instances.items.length) {
    wireless.instanceId = ''
    wireless.items = []
    wireless.total = 0
    wireless.summary = {}
    return
  }
  if (instances.items.some((item) => item.id === wireless.instanceId)) return
  const preferred = instances.items.find(
    (item) => item.enabled && item.health_state === 'healthy',
  ) || instances.items[0]
  wireless.instanceId = preferred.id
  wireless.page = 1
  loadWireless()
}

async function loadBindings() {
  bindings.loading = true
  try {
    const data = await listLibrenmsBindings()
    bindings.items = Array.isArray(data?.items) ? data.items : []
    bindingSelection.value = []
  } catch (error) {
    bindings.items = []
  } finally {
    bindings.loading = false
  }
}

function onBindingSelectionChange(rows) {
  bindingSelection.value = Array.isArray(rows) ? rows : []
}

async function bulkDisableSelectedBindings() {
  const rows = bindingSelection.value
  if (!rows.length) return
  try {
    await ElMessageBox.confirm(
      `确定停用选中的 ${rows.length} 个 LibreNMS 设备绑定？`,
      '批量停用绑定',
      { type: 'warning' },
    )
  } catch (error) {
    return
  }
  bindings.bulkDisabling = true
  try {
    const result = await bulkDisableLibrenmsBindings({
      device_ids: rows.map((row) => row.device_id),
    })
    const failed = Number(result?.failed || 0)
    if (failed) ElMessage.warning(`已停用 ${result?.succeeded || 0} 个，失败 ${failed} 个`)
    else ElMessage.success(`已停用 ${result?.succeeded || 0} 个绑定`)
    await loadBindings()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    bindings.bulkDisabling = false
  }
}

async function loadWireless() {
  if (!wireless.instanceId) {
    wireless.items = []
    wireless.total = 0
    wireless.summary = {}
    return
  }
  wireless.loading = true
  try {
    const data = await listLibrenmsWirelessControllers(wireless.instanceId, {
      page: wireless.page,
      page_size: wireless.page_size,
    })
    wireless.items = Array.isArray(data?.items) ? data.items : []
    wireless.total = Number(data?.total || 0)
    wireless.selection = []
    wireless.summary = {
      sync_status: data?.sync_status || 'idle',
      sync_error_code: data?.sync_error_code || '',
      last_synced_at: data?.last_synced_at || '',
      controller_count: Number(data?.controller_count || 0),
    }
  } catch (error) {
    wireless.items = []
    wireless.total = 0
  } finally {
    wireless.loading = false
  }
}

function applyWirelessInstance() {
  wireless.page = 1
  loadWireless()
}

function applyWirelessFilters() {
  wireless.page = 1
  loadWireless()
}

async function syncWireless() {
  if (!wireless.instanceId) return
  wireless.syncing = true
  try {
    const result = await syncLibrenmsWirelessControllers(wireless.instanceId)
    ElMessage.success(
      `同步完成：控制器 ${result?.controllers || 0}，新增 ${result?.created || 0}，移除 ${result?.removed || 0}`,
    )
    wireless.page = 1
    await loadWireless()
    await loadInstances()
  } catch (error) {
    await loadWireless()
  } finally {
    wireless.syncing = false
  }
}

function matchLocalDevice(hostname) {
  const key = String(hostname || '').trim().toLowerCase()
  if (!key) return ''
  const match = devices.items.find(
    (item) => String(item.hostname || '').trim().toLowerCase() === key,
  )
  return match?.id || ''
}

function openWirelessBindDialog() {
  const rows = wireless.selection.map((controller) => ({
    controller,
    deviceId: matchLocalDevice(controller.hostname),
  }))
  if (!rows.length) return
  Object.assign(wirelessBindDialog, { visible: true, saving: false, rows })
  loadOptions()
}

async function submitWirelessBindings() {
  if (!wireless.instanceId) return
  const selected = wirelessBindDialog.rows.filter((row) => row.deviceId)
  if (!selected.length) {
    ElMessage.warning('请至少为一行选择本地网络设备')
    return
  }
  wirelessBindDialog.saving = true
  try {
    const result = await bulkUpsertLibrenmsBindings({
      items: selected.map((row) => ({
        device_id: row.deviceId,
        instance_id: wireless.instanceId,
        native_device_id: row.controller.native_device_id,
        native_hostname: row.controller.hostname,
        desired_state: 'enabled',
      })),
    })
    const failed = Number(result?.failed || 0)
    if (failed) {
      ElMessage.warning(`批量绑定完成：成功 ${result?.succeeded || 0}，失败 ${failed}`)
    } else {
      ElMessage.success(`已绑定 ${result?.succeeded || 0} 个无线控制器`)
      wirelessBindDialog.visible = false
    }
    await Promise.all([loadBindings(), loadWireless()])
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    wirelessBindDialog.saving = false
  }
}

async function loadRules() {
  rules.loading = true
  try {
    const [data, summary] = await Promise.all([
      listLibrenmsRules({
        page: rules.page,
        page_size: rules.page_size,
        status: rules.status,
        search: rules.search.trim(),
      }),
      getLibrenmsRulesStatus(),
    ])
    rules.items = Array.isArray(data?.items) ? data.items : []
    rules.total = Number(data?.total || 0)
    rules.summary = summary || {}
  } catch (error) {
    rules.items = []
    rules.total = 0
  } finally {
    rules.loading = false
  }
}

function applyRulesFilters() {
  rules.page = 1
  loadRules()
}

async function syncRules() {
  rules.syncing = true
  try {
    const result = await syncLibrenmsRules()
    ElMessage.success(`已导入 ${result?.imported || 0} 条识别规则`)
    rules.page = 1
    await loadRules()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    rules.syncing = false
  }
}

async function loadAlerts() {
  if (!alertDrawer.instanceId) return
  alertDrawer.loading = true
  try {
    const data = await listLibrenmsInstanceAlerts(alertDrawer.instanceId, {
      page: alertDrawer.page,
      page_size: alertDrawer.page_size,
      status: alertDrawer.status,
    })
    alertDrawer.items = Array.isArray(data?.items) ? data.items : []
    alertDrawer.total = Number(data?.total || 0)
  } catch (error) {
    alertDrawer.items = []
    alertDrawer.total = 0
  } finally {
    alertDrawer.loading = false
  }
}

function applyAlertFilters() {
  alertDrawer.page = 1
  loadAlerts()
}

function openAlertsDrawer(row) {
  Object.assign(alertDrawer, {
    visible: true,
    loading: false,
    syncing: false,
    instanceId: row.id,
    instanceName: row.display_name,
    instanceEnabled: Boolean(row.enabled),
    items: [],
    total: 0,
    page: 1,
    status: '',
    summary: {},
  })
  loadAlerts()
}

async function syncAlerts() {
  if (!alertDrawer.instanceId) return
  alertDrawer.syncing = true
  try {
    const result = await syncLibrenmsAlerts(alertDrawer.instanceId)
    alertDrawer.summary = result || {}
    ElMessage.success(
      `告警同步完成：活动 ${result?.active || 0}，新增 ${result?.created || 0}，恢复 ${result?.resolved || 0}`,
    )
    alertDrawer.page = 1
    await loadAlerts()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    alertDrawer.syncing = false
  }
}

async function loadOptions() {
  if (!canManage.value) return
  try {
    const [credentialData, deviceData] = await Promise.all([
      listCredentials({ credential_type: 'api_token', page_size: 100 }),
      listDevices({ page_size: 200 }),
    ])
    credentials.items = Array.isArray(credentialData?.items) ? credentialData.items : []
    devices.items = Array.isArray(deviceData?.items) ? deviceData.items : []
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function loadAll() {
  await Promise.all([loadInstances(), loadBindings()])
}

function openInstanceDialog(row = null) {
  Object.assign(instanceDialog, {
    visible: true,
    saving: false,
    id: row?.id || '',
    displayName: row?.display_name || '',
    baseUrl: row?.base_url || '',
    tokenCredentialId: row?.token_credential_id || '',
    enabled: Boolean(row?.enabled),
    healthState: row?.health_state || 'unknown',
  })
  loadOptions()
}

async function saveInstance() {
  if (!instanceDialog.displayName.trim() || !instanceDialog.baseUrl.trim() || !instanceDialog.tokenCredentialId) {
    ElMessage.warning('请填写名称、Base URL 与 API Token 凭据')
    return
  }
  instanceDialog.saving = true
  try {
    if (instanceDialog.id) {
      await updateLibrenmsInstance(instanceDialog.id, {
        display_name: instanceDialog.displayName.trim(),
        base_url: instanceDialog.baseUrl.trim(),
        token_credential_id: instanceDialog.tokenCredentialId,
        enabled: instanceDialog.enabled,
      })
    } else {
      await createLibrenmsInstance({
        display_name: instanceDialog.displayName.trim(),
        base_url: instanceDialog.baseUrl.trim(),
        token_credential_id: instanceDialog.tokenCredentialId,
      })
    }
    instanceDialog.visible = false
    ElMessage.success('LibreNMS 实例已保存')
    await loadInstances()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    instanceDialog.saving = false
  }
}

async function checkHealth(row) {
  instances.checkingId = row.id
  try {
    const result = await checkLibrenmsHealth(row.id)
    if (result?.ok) ElMessage.success('健康检查通过')
    else ElMessage.warning(result?.message || '实例不可用')
    await loadInstances()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    instances.checkingId = ''
  }
}

async function toggleInstance(row) {
  const enable = !row.enabled
  if (enable && row.health_state !== 'healthy') {
    ElMessage.warning('请先通过健康检查')
    return
  }
  try {
    await updateLibrenmsInstance(row.id, { enabled: enable })
    ElMessage.success(enable ? '实例已启用' : '实例已停用')
    await loadInstances()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function removeInstance(row) {
  try {
    await ElMessageBox.confirm(
      `删除实例「${row.display_name}」会同时删除其设备绑定与无线控制器缓存，且不可恢复。确定继续？`,
      '删除 LibreNMS 实例',
      { type: 'warning', confirmButtonText: '删除', confirmButtonClass: 'el-button--danger' },
    )
  } catch (error) {
    return
  }
  try {
    const result = await deleteLibrenmsInstance(row.id, true)
    ElMessage.success(`实例已删除，同时移除 ${result?.bindings_deleted || 0} 个设备绑定`)
    if (wireless.instanceId === row.id) {
      wireless.instanceId = ''
      wireless.items = []
      wireless.total = 0
      wireless.summary = {}
    }
    await loadAll()
    loadOptions()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function viewNativeDevices(row) {
  nativeDrawer.visible = true
  nativeDrawer.loading = true
  nativeDrawer.instanceName = row.display_name
  nativeDrawer.items = []
  try {
    const data = await listLibrenmsNativeDevices(row.id)
    nativeDrawer.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    nativeDrawer.loading = false
  }
}

function openBindingDialog() {
  Object.assign(bindingDialog, {
    visible: true,
    saving: false,
    deviceId: '',
    instanceId: '',
    nativeDeviceId: '',
    nativeHostname: '',
    collectorId: '',
    pollerGroup: '',
    desiredState: 'enabled',
  })
  loadOptions()
}

async function saveBinding() {
  if (!bindingDialog.deviceId || !bindingDialog.instanceId || !bindingDialog.nativeDeviceId.trim()) {
    ElMessage.warning('请选择设备、实例并填写原生设备 ID')
    return
  }
  bindingDialog.saving = true
  try {
    await upsertLibrenmsBinding({
      device_id: bindingDialog.deviceId,
      instance_id: bindingDialog.instanceId,
      native_device_id: bindingDialog.nativeDeviceId.trim(),
      native_hostname: bindingDialog.nativeHostname.trim(),
      collector_id: bindingDialog.collectorId.trim(),
      poller_group: bindingDialog.pollerGroup.trim(),
      desired_state: bindingDialog.desiredState,
    })
    bindingDialog.visible = false
    ElMessage.success('设备绑定已保存')
    await loadBindings()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    bindingDialog.saving = false
  }
}

async function disableBinding(row) {
  try {
    await ElMessageBox.confirm(`确定停用设备 ${row.hostname || row.device_id} 的 LibreNMS 绑定？`, '停用绑定', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await disableLibrenmsBinding({ device_id: row.device_id })
    ElMessage.success('绑定已停用')
    await loadBindings()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

onMounted(async () => {
  await loadAll()
  loadRules()
  loadOptions()
})
</script>

<style scoped>
.workbench-card.release-content-card + .workbench-card.release-content-card {
  margin-top: 16px;
}
</style>