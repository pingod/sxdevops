<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Setting /></el-icon></span>
          <h2>设备采集计划</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ templates.length }}</div>
        <div class="stat-label">采集模板</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ catalog.length }}</div>
        <div class="stat-label">采集器维度</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ deviceTotal }}</div>
        <div class="stat-label">可见设备</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ overriddenDevices }}</div>
        <div class="stat-label">含覆盖项设备</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">采集计划与 NSOT 模板</span>
          <span class="toolbar-desc">设备计划只写入采集策略，不触发采集、不下发设备配置；NSOT 模板用于操作目录映射。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="loadAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage && activeTab === 'templates'" type="primary" @click="openTemplateDialog()">
            <el-icon><Plus /></el-icon>
            新建模板
          </el-button>
        </div>
      </div>

      <el-alert
        v-if="errorMessage"
        type="info"
        :closable="false"
        show-icon
        :title="errorMessage"
        style="margin-bottom: 12px"
      />

      <el-tabs v-model="activeTab" @tab-change="handleTabChange">
        <el-tab-pane label="采集目录与模板" name="templates">
          <el-table :data="catalog" size="small" stripe style="margin-bottom: 16px">
            <el-table-column label="采集器" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name_zh }}</span>
                  <span class="netops-device-sub">{{ row.key }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="transport" label="采集通道" min-width="200" />
            <el-table-column prop="default_interval" label="默认周期" width="180" />
            <template #empty>
              <el-empty description="暂无采集器目录" :image-size="80" />
            </template>
          </el-table>

          <el-table v-loading="loading" :data="templates" stripe>
            <el-table-column label="模板" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name_zh }}</span>
                  <span class="netops-device-sub">{{ row.name_en }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="采集项" min-width="240">
              <template #default="{ row }">
                <el-tag
                  v-for="key in row.collector_keys"
                  :key="key"
                  size="small"
                  style="margin-right: 4px; margin-bottom: 4px"
                >{{ key }}</el-tag>
                <span v-if="!row.collector_keys?.length" class="netops-device-sub">未配置采集项</span>
              </template>
            </el-table-column>
            <el-table-column label="类型" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.builtin ? 'info' : 'success'">
                  {{ row.builtin ? '内置' : '自定义' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="updated_at" label="更新时间" width="180" />
            <el-table-column v-if="canManage" label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openTemplateDialog(row)">编辑</el-button>
                <el-button link type="danger" @click="removeTemplate(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 NSOT 采集模板" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="设备计划" name="devices">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input
                v-model="deviceKeyword"
                clearable
                placeholder="搜索设备 / IP / 站点"
                style="width: 240px"
                @keyup.enter="loadDevicePlans"
                @clear="loadDevicePlans"
              />
              <el-button @click="loadDevicePlans">查询</el-button>
            </div>
            <div class="workbench-toolbar-right">
              <el-input
                v-model="ipLookup"
                clearable
                placeholder="按 IP 查询计划"
                style="width: 200px"
                @keyup.enter="lookupByIp"
              />
              <el-button @click="lookupByIp">按 IP 查询</el-button>
            </div>
          </div>

          <el-table v-loading="deviceLoading" :data="devicePlans" stripe>
            <el-table-column label="设备" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.device.hostname }}</span>
                  <span class="netops-device-sub">{{ row.device.ip_address || row.device.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="模板" width="150">
              <template #default="{ row }">{{ row.plan.template_name_zh }}</template>
            </el-table-column>
            <el-table-column label="角色 / 平台" width="170">
              <template #default="{ row }">
                {{ row.plan.role || '-' }} · {{ row.plan.platform || '-' }}
              </template>
            </el-table-column>
            <el-table-column label="覆盖项" width="120">
              <template #default="{ row }">
                {{ Object.keys(row.plan.overrides || {}).length }}
              </template>
            </el-table-column>
            <el-table-column label="生效采集器" min-width="220">
              <template #default="{ row }">
                <el-tag
                  v-for="key in enabledCollectors(row.plan)"
                  :key="key"
                  size="small"
                  style="margin-right: 4px; margin-bottom: 4px"
                >{{ key }}</el-tag>
                <span v-if="!enabledCollectors(row.plan).length" class="netops-device-sub">无</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="170" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openDevicePlan(row)">查看</el-button>
                <el-button
                  v-if="canManage"
                  link
                  type="warning"
                  @click="resetPlan(row)"
                >重置</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="没有授权范围内的设备" :image-size="80" />
            </template>
          </el-table>

          <div class="netops-pagination">
            <el-pagination
              layout="prev, pager, next, total"
              :total="deviceTotal"
              :page-size="devicePageSize"
              :current-page="devicePage"
              @current-change="changeDevicePage"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="批量应用" name="bulk">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="bulkForm.operation" style="width: 130px">
                <el-option label="应用模板" value="apply" />
                <el-option label="重置为角色默认" value="reset" />
              </el-select>
              <el-select
                v-if="bulkForm.operation === 'apply'"
                v-model="bulkForm.template_id"
                placeholder="预设模板"
                style="width: 170px"
              >
                <el-option
                  v-for="item in presetTemplates"
                  :key="item.value"
                  :label="item.label"
                  :value="item.value"
                />
              </el-select>
              <el-select
                v-for="field in filterFields"
                :key="field.key"
                v-model="bulkForm.filters[field.key]"
                :placeholder="field.label"
                clearable
                filterable
                style="width: 170px"
              >
                <el-option
                  v-for="item in bulkOptions[field.key] || []"
                  :key="item.value"
                  :label="`${item.label}（${item.count}）`"
                  :value="item.value"
                />
              </el-select>
            </div>
            <div class="workbench-card-actions">
              <el-button :loading="bulkLoading" @click="previewBulk">预览影响</el-button>
              <el-button
                v-if="canManage"
                type="primary"
                :disabled="!bulkPreview.snapshot_token"
                :loading="bulkLoading"
                @click="applyBulk"
              >应用</el-button>
            </div>
          </div>

          <el-alert
            v-if="bulkPreview.matched_count !== undefined"
            :type="bulkPreview.matched_count ? 'warning' : 'info'"
            :closable="false"
            show-icon
            :title="`匹配设备 ${bulkPreview.matched_count} 台，其中 ${bulkPreview.overridden_count} 台含单项覆盖；应用后覆盖项会被清空。`"
            style="margin-bottom: 12px"
          />

          <el-table v-if="bulkPreview.sample?.length" :data="bulkPreview.sample" size="small" stripe>
            <el-table-column prop="hostname" label="设备" min-width="180" />
            <el-table-column prop="ip_address" label="管理地址" width="160" />
            <el-table-column prop="role" label="角色" width="120" />
            <el-table-column prop="platform" label="平台" width="120" />
            <el-table-column prop="current_template" label="当前模板" width="160" />
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="操作目录" name="operations">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select
                v-model="operationForm.platform_profile_id"
                clearable
                placeholder="平台 Profile"
                filterable
                style="width: 220px"
                @change="loadOperations"
              >
                <el-option
                  v-for="item in operationProfiles"
                  :key="item.id"
                  :label="`${item.name_zh}（${item.platform_code}）`"
                  :value="item.id"
                />
              </el-select>
              <el-input
                v-model="operationForm.role"
                placeholder="角色"
                style="width: 140px"
                @keyup.enter="loadOperations"
              />
              <el-button :loading="operationLoading" @click="loadOperations">查询</el-button>
            </div>
          </div>

          <el-table v-loading="operationLoading" :data="operations" size="small" stripe>
            <el-table-column label="采集操作" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.label }}</span>
                  <span class="netops-device-sub">{{ row.collector_key }} · {{ row.transport }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="Quick Ops 分类" width="180">
              <template #default="{ row }">
                {{ (row.quick_ops_categories || []).join(' / ') || '-' }}
              </template>
            </el-table-column>
            <el-table-column label="状态" width="120">
              <template #default="{ row }">
                <el-tag size="small" :type="operationStatusType(row.status)">
                  {{ operationStatusLabel(row.status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="适用模板" min-width="200">
              <template #default="{ row }">
                {{ (row.applicable_templates || []).join('、') || '-' }}
              </template>
            </el-table-column>
            <el-table-column label="只读命令" min-width="220">
              <template #default="{ row }">
                <div v-if="!row.commands?.length" class="netops-device-sub">无绑定命令</div>
                <div
                  v-for="command in row.commands"
                  :key="command.action_code + command.command"
                  class="netops-device-sub"
                >{{ command.command }}</div>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无操作目录数据" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="分配浏览" name="assignments">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select
                v-model="assignmentForm.collector_id"
                clearable
                filterable
                placeholder="采集器"
                style="width: 180px"
                @change="applyAssignmentFilters"
              >
                <el-option
                  v-for="item in assignmentCollectors"
                  :key="item.id"
                  :label="item.name || item.id"
                  :value="item.id"
                />
              </el-select>
              <el-select
                v-model="assignmentForm.enabled"
                clearable
                placeholder="启用状态"
                style="width: 130px"
                @change="applyAssignmentFilters"
              >
                <el-option label="已启用" value="true" />
                <el-option label="已停用" value="false" />
              </el-select>
              <el-input
                v-model="assignmentForm.q"
                clearable
                placeholder="搜索设备 / IP / 模块"
                style="width: 220px"
                @keyup.enter="applyAssignmentFilters"
                @clear="applyAssignmentFilters"
              />
              <el-button @click="applyAssignmentFilters">查询</el-button>
            </div>
            <div class="workbench-toolbar-right">
              <span v-if="assignmentScopeLimited" class="netops-device-sub">已按授权范围收敛</span>
            </div>
          </div>

          <div class="audit-grid" style="margin-bottom: 12px">
            <div class="audit-card audit-card--inline">
              <div class="stat-value">{{ assignmentSummary.total }}</div>
              <div class="stat-label">分配总数</div>
            </div>
            <div class="audit-card audit-card--inline audit-card--success">
              <div class="stat-value">{{ assignmentSummary.enabled }}</div>
              <div class="stat-label">已启用</div>
            </div>
            <div class="audit-card audit-card--inline audit-card--warning">
              <div class="stat-value">{{ assignmentSummary.disabled }}</div>
              <div class="stat-label">已停用</div>
            </div>
            <div class="audit-card audit-card--inline">
              <div class="stat-value">{{ assignmentSummary.device_count }}</div>
              <div class="stat-label">涉及设备</div>
            </div>
          </div>

          <el-table v-loading="assignmentLoading" :data="assignments" size="small" stripe>
            <el-table-column label="设备" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.hostname || row.asset_id }}</span>
                  <span class="netops-device-sub">{{ row.ip_address || row.asset_id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="采集模块" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.module_key || '-' }}</span>
                  <span class="netops-device-sub">{{ row.variant_key || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="采集器" min-width="160">
              <template #default="{ row }">{{ row.collector_name || row.collector_id || '-' }}</template>
            </el-table-column>
            <el-table-column label="周期 / 超时" width="140">
              <template #default="{ row }">{{ row.interval_seconds }}s / {{ row.scrape_timeout_seconds }}s</template>
            </el-table-column>
            <el-table-column label="来源" width="110">
              <template #default="{ row }">
                <el-tag size="small" type="info">{{ row.source_type || 'PLAN' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">
                  {{ row.enabled ? '启用' : '停用' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="last_compiled_at" label="最近编译" width="180" />
            <template #empty>
              <el-empty description="授权范围内暂无采集分配" :image-size="80" />
            </template>
          </el-table>

          <div class="netops-pagination">
            <el-pagination
              layout="prev, pager, next, total"
              :total="assignmentTotal"
              :page-size="assignmentPageSize"
              :current-page="assignmentPage"
              @current-change="changeAssignmentPage"
            />
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog
      v-model="templateDialogVisible"
      :title="templateForm.id ? '编辑 NSOT 采集模板' : '新建 NSOT 采集模板'"
      width="560px"
    >
      <el-form label-width="110px">
        <el-form-item label="中文名称" required>
          <el-input v-model="templateForm.name_zh" maxlength="128" />
        </el-form-item>
        <el-form-item label="英文名称" required>
          <el-input v-model="templateForm.name_en" maxlength="128" />
        </el-form-item>
        <el-form-item label="中文说明">
          <el-input v-model="templateForm.description_zh" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
        <el-form-item label="英文说明">
          <el-input v-model="templateForm.description_en" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
        <el-form-item label="采集项">
          <el-select v-model="templateForm.collector_keys" multiple filterable style="width: 100%">
            <el-option
              v-for="item in nsotCollectors"
              :key="item.key"
              :label="`${item.name_zh}（${item.key}）`"
              :value="item.key"
            />
          </el-select>
        </el-form-item>
        <div class="netops-form-hint">
          模板只描述 NSOT 操作目录中的采集维度，不会改变设备当前的采集计划。
        </div>
      </el-form>
      <template #footer>
        <el-button @click="templateDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="templateSaving" @click="saveTemplate">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="deviceDrawerVisible" :title="`设备采集计划 · ${devicePlan?.device?.hostname || ''}`" size="52%">
      <div v-loading="deviceDetailLoading">
        <template v-if="devicePlan">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="设备 ID">{{ devicePlan.device.id }}</el-descriptions-item>
            <el-descriptions-item label="管理地址">{{ devicePlan.device.ip_address || '-' }}</el-descriptions-item>
            <el-descriptions-item label="模板">{{ devicePlan.plan.template_name_zh }}</el-descriptions-item>
            <el-descriptions-item label="角色 / 平台">
              {{ devicePlan.plan.role || '-' }} · {{ devicePlan.plan.platform || '-' }}
            </el-descriptions-item>
          </el-descriptions>

          <el-table :data="collectorRows" size="small" stripe style="margin-top: 16px">
            <el-table-column prop="key" label="采集器" min-width="170" />
            <el-table-column label="默认" width="90">
              <template #default="{ row }">{{ row.default ? '开启' : '关闭' }}</template>
            </el-table-column>
            <el-table-column label="覆盖" width="90">
              <template #default="{ row }">
                {{ row.override === null || row.override === undefined ? '-' : (row.override ? '开启' : '关闭') }}
              </template>
            </el-table-column>
            <el-table-column label="生效" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.effective ? 'success' : 'info'">
                  {{ row.effective ? '采集' : '不采集' }}
                </el-tag>
              </template>
            </el-table-column>
          </el-table>

          <el-alert
            v-if="devicePlan.plan.ignored_overrides?.length"
            type="warning"
            :closable="false"
            show-icon
            :title="`已忽略未知覆盖项：${devicePlan.plan.ignored_overrides.join('、')}`"
            style="margin-top: 12px"
          />

          <div class="netops-detail-toolbar" style="margin-top: 16px">
            <span class="toolbar-title">分配预览</span>
            <el-button :loading="previewLoading" @click="loadPreview">重新计算</el-button>
          </div>

          <div v-loading="previewLoading">
            <template v-if="assignmentPreview">
              <el-alert
                :type="assignmentPreview.can_apply ? 'success' : 'warning'"
                :closable="false"
                show-icon
                :title="assignmentPreview.can_apply
                  ? `将生成 ${assignmentPreview.items.length} 条采集分配，可正常编译。`
                  : '当前配置存在阻断项或未生成分配，暂不可应用。'"
                style="margin-bottom: 12px"
              />
              <el-alert
                v-for="issue in assignmentPreview.issues"
                :key="issue"
                type="error"
                :closable="false"
                show-icon
                :title="issue"
                style="margin-bottom: 8px"
              />
              <el-table :data="assignmentPreview.items" size="small" stripe>
                <el-table-column label="采集模块" min-width="180">
                  <template #default="{ row }">
                    <div class="netops-device-cell">
                      <span class="netops-device-name">{{ row.module_key || '-' }}</span>
                      <span class="netops-device-sub">{{ row.variant_key || '-' }}</span>
                    </div>
                  </template>
                </el-table-column>
                <el-table-column prop="collector_id" label="采集器" min-width="140" />
                <el-table-column label="周期 / 超时" width="140">
                  <template #default="{ row }">{{ row.interval_seconds }}s / {{ row.scrape_timeout_seconds }}s</template>
                </el-table-column>
                <el-table-column label="状态" width="100">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.enabled ? 'success' : 'info'">
                      {{ row.enabled ? '启用' : '停用' }}
                    </el-tag>
                  </template>
                </el-table-column>
                <template #empty>
                  <el-empty description="当前不会生成任何采集分配" :image-size="70" />
                </template>
              </el-table>
              <div class="netops-form-hint" style="margin-left: 0; margin-top: 8px">
                预览只计算编译结果，不写库、不触发采集、不下发设备配置。
              </div>
            </template>
          </div>

          <div v-if="canManage" class="netops-detail-toolbar" style="margin-top: 16px">
            <el-select v-model="deviceForm.template" style="width: 180px" @change="applyTemplateDefaults">
              <el-option
                v-for="item in presetTemplates"
                :key="item.value"
                :label="item.label"
                :value="item.value"
              />
            </el-select>
            <el-button type="primary" :loading="deviceSaving" @click="saveDevicePlan">保存计划</el-button>
            <el-button :loading="deviceSaving" @click="resetCurrentPlan">恢复角色默认</el-button>
          </div>

          <el-table
            v-if="canManage"
            :data="deviceForm.collectors"
            size="small"
            style="margin-top: 12px"
          >
            <el-table-column prop="key" label="采集器" min-width="170" />
            <el-table-column label="覆盖开关" width="140">
              <template #default="{ row }">
                <el-switch v-model="row.enabled" />
              </template>
            </el-table-column>
          </el-table>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, RefreshRight, Setting } from '@element-plus/icons-vue'
import {
  applyCollectionBulkPlan,
  createCollectionPlanTemplate,
  deleteCollectionPlanTemplate,
  getCollectionBulkOptions,
  getCollectionOperationCatalog,
  getCollectionPlanByIp,
  getCollectionPlanCatalog,
  getDeviceCollectionPlan,
  listCollectionAssignments,
  listCollectionPlanTemplates,
  listDeviceCollectionPlans,
  previewCollectionBulkPlan,
  previewDeviceCollectionAssignments,
  resetDeviceCollectionPlan,
  updateCollectionPlanTemplate,
  updateDeviceCollectionPlan,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.monitoring.manage'))

const PRESET_TEMPLATES = [
  { value: 'role_default', label: '按角色默认' },
  { value: 'basic', label: '基础监控' },
  { value: 'layer2_switch', label: '二层交换机' },
  { value: 'layer3_gateway', label: '三层/网关设备' },
  { value: 'firewall', label: '防火墙' },
  { value: 'wireless', label: '无线设备' },
]
const NSOT_COLLECTOR_KEYS = [
  'interface_status', 'interface_ip', 'lldp', 'arp', 'mac_table', 'vlan',
  'routes', 'bgp', 'ospf', 'eigrp', 'isis', 'rip', 'bfd',
]

const activeTab = ref('templates')
const loading = ref(false)
const errorMessage = ref('')
const catalog = ref([])
const templates = ref([])

const deviceLoading = ref(false)
const devicePlans = ref([])
const deviceKeyword = ref('')
const ipLookup = ref('')
const devicePage = ref(1)
const devicePageSize = ref(20)
const deviceTotal = ref(0)

const bulkLoading = ref(false)
const bulkForm = reactive({
  operation: 'apply',
  template_id: 'basic',
  filters: { site: '', role: '', category: '', platform: '' },
})
const bulkOptions = ref({})
const bulkPreview = ref({})

const operationLoading = ref(false)
const operationForm = reactive({ platform_profile_id: '', role: 'switch' })
const operationProfiles = ref([])
const operations = ref([])

const assignmentLoading = ref(false)
const assignments = ref([])
const assignmentCollectors = ref([])
const assignmentSummary = ref({ total: 0, enabled: 0, disabled: 0, device_count: 0 })
const assignmentScopeLimited = ref(false)
const assignmentPage = ref(1)
const assignmentPageSize = ref(20)
const assignmentTotal = ref(0)
const assignmentForm = reactive({ collector_id: '', enabled: '', q: '' })

const previewLoading = ref(false)
const assignmentPreview = ref(null)

const templateDialogVisible = ref(false)
const templateSaving = ref(false)
const templateForm = reactive({
  id: '', name_zh: '', name_en: '', description_zh: '', description_en: '',
  collector_keys: [],
})

const deviceDrawerVisible = ref(false)
const deviceDetailLoading = ref(false)
const deviceSaving = ref(false)
const devicePlan = ref(null)
const deviceForm = reactive({ template: 'role_default', collectors: [] })

const presetTemplates = PRESET_TEMPLATES
const filterFields = [
  { key: 'site', label: '站点' },
  { key: 'role', label: '角色' },
  { key: 'category', label: '类别' },
  { key: 'platform', label: '平台' },
]
const nsotCollectors = computed(() =>
  catalog.value.filter(item => NSOT_COLLECTOR_KEYS.includes(item.key)),
)
const overriddenDevices = computed(() =>
  devicePlans.value.filter(item => Object.keys(item.plan?.overrides || {}).length).length,
)
const collectorRows = computed(() => {
  const plan = devicePlan.value?.plan || {}
  return Object.keys(plan.effective || {}).map((key) => ({
    key,
    default: Boolean((plan.defaults || {})[key]),
    override: (plan.overrides || {})[key],
    effective: Boolean((plan.effective || {})[key]),
  }))
})

function errorText(error, fallback) {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  return error?.message || fallback
}

function enabledCollectors(plan) {
  return Object.entries(plan?.effective || {})
    .filter(([, value]) => value)
    .map(([key]) => key)
}

function operationStatusType(value) {
  return { supported: 'success', parser_missing: 'warning', unsupported: 'danger' }[value] || 'info'
}

function operationStatusLabel(value) {
  return {
    supported: '可用',
    parser_missing: '缺少解析',
    unsupported: '不可用',
    projection: '数据库投影',
    dynamic: '动态',
  }[value] || value || '未知'
}

async function loadCatalog() {
  loading.value = true
  errorMessage.value = ''
  try {
    const [catalogData, templateData] = await Promise.all([
      getCollectionPlanCatalog(),
      listCollectionPlanTemplates(),
    ])
    catalog.value = catalogData?.catalog || []
    templates.value = templateData?.items || catalogData?.templates || []
  } catch (error) {
    catalog.value = []
    templates.value = []
    errorMessage.value = errorText(error, '加载采集目录失败，请稍后重试。')
  } finally {
    loading.value = false
  }
}

async function loadDevicePlans() {
  deviceLoading.value = true
  try {
    const data = await listDeviceCollectionPlans({
      q: deviceKeyword.value,
      page: devicePage.value,
      page_size: devicePageSize.value,
    })
    devicePlans.value = data?.items || []
    deviceTotal.value = data?.total || 0
  } catch (error) {
    devicePlans.value = []
    deviceTotal.value = 0
    ElMessage.error(errorText(error, '加载设备采集计划失败'))
  } finally {
    deviceLoading.value = false
  }
}

async function changeDevicePage(page) {
  devicePage.value = page
  await loadDevicePlans()
}

async function loadAssignments() {
  assignmentLoading.value = true
  try {
    const data = await listCollectionAssignments({
      collector_id: assignmentForm.collector_id || undefined,
      enabled: assignmentForm.enabled || undefined,
      q: assignmentForm.q || undefined,
      page: assignmentPage.value,
      page_size: assignmentPageSize.value,
    })
    assignments.value = data?.items || []
    assignmentTotal.value = data?.total || 0
    assignmentSummary.value = data?.summary || { total: 0, enabled: 0, disabled: 0, device_count: 0 }
    assignmentCollectors.value = data?.collectors || []
    assignmentScopeLimited.value = Boolean(data?.scope_limited)
  } catch (error) {
    assignments.value = []
    assignmentTotal.value = 0
    ElMessage.error(errorText(error, '加载采集分配失败'))
  } finally {
    assignmentLoading.value = false
  }
}

async function applyAssignmentFilters() {
  assignmentPage.value = 1
  await loadAssignments()
}

async function changeAssignmentPage(page) {
  assignmentPage.value = page
  await loadAssignments()
}

async function handleTabChange(name) {
  if (name === 'assignments' && !assignments.value.length && !assignmentLoading.value) {
    await loadAssignments()
  }
}

async function loadPreview() {
  if (!devicePlan.value?.device?.id) return
  previewLoading.value = true
  assignmentPreview.value = null
  try {
    assignmentPreview.value = await previewDeviceCollectionAssignments(devicePlan.value.device.id)
  } catch (error) {
    ElMessage.error(errorText(error, '计算采集分配预览失败'))
  } finally {
    previewLoading.value = false
  }
}

async function loadBulkOptions() {
  try {
    bulkOptions.value = await getCollectionBulkOptions()
  } catch (error) {
    bulkOptions.value = {}
    ElMessage.error(errorText(error, '加载批量筛选选项失败'))
  }
}

async function loadOperations() {
  operationLoading.value = true
  try {
    const data = await getCollectionOperationCatalog({
      platform_profile_id: operationForm.platform_profile_id || undefined,
      role: operationForm.role || 'switch',
    })
    operationProfiles.value = data?.profiles || []
    operations.value = data?.operations || []
  } catch (error) {
    operations.value = []
    ElMessage.error(errorText(error, '加载操作目录失败'))
  } finally {
    operationLoading.value = false
  }
}

async function loadAll() {
  await loadCatalog()
  await loadDevicePlans()
  await loadBulkOptions()
}

function openTemplateDialog(row) {
  const current = row || {}
  templateForm.id = current.id || ''
  templateForm.name_zh = current.name_zh || ''
  templateForm.name_en = current.name_en || ''
  templateForm.description_zh = current.description_zh || ''
  templateForm.description_en = current.description_en || ''
  templateForm.collector_keys = [...(current.collector_keys || [])]
  templateDialogVisible.value = true
}

async function saveTemplate() {
  if (!templateForm.name_zh.trim() || !templateForm.name_en.trim()) {
    ElMessage.warning('请填写模板中英文名称')
    return
  }
  templateSaving.value = true
  const payload = {
    name_zh: templateForm.name_zh.trim(),
    name_en: templateForm.name_en.trim(),
    description_zh: templateForm.description_zh,
    description_en: templateForm.description_en,
    collector_keys: templateForm.collector_keys,
  }
  try {
    if (templateForm.id) {
      await updateCollectionPlanTemplate(templateForm.id, payload)
      ElMessage.success('采集模板已更新')
    } else {
      await createCollectionPlanTemplate(payload)
      ElMessage.success('采集模板已创建')
    }
    templateDialogVisible.value = false
    await loadCatalog()
  } catch (error) {
    ElMessage.error(errorText(error, '保存采集模板失败'))
  } finally {
    templateSaving.value = false
  }
}

async function removeTemplate(row) {
  try {
    await ElMessageBox.confirm(
      `确认删除采集模板「${row.name_zh}」？已引用该模板的目录展示会立即变化。`,
      '删除确认',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await deleteCollectionPlanTemplate(row.id)
    ElMessage.success('采集模板已删除')
    await loadCatalog()
  } catch (error) {
    ElMessage.error(errorText(error, '删除采集模板失败'))
  }
}

async function previewBulk() {
  bulkLoading.value = true
  bulkPreview.value = {}
  const filters = {}
  Object.entries(bulkForm.filters).forEach(([key, value]) => {
    if (value) filters[key] = value
  })
  try {
    bulkPreview.value = await previewCollectionBulkPlan({
      operation: bulkForm.operation,
      template_id: bulkForm.operation === 'apply' ? bulkForm.template_id : undefined,
      filters,
    })
  } catch (error) {
    ElMessage.error(errorText(error, '批量预览失败'))
  } finally {
    bulkLoading.value = false
  }
}

async function applyBulk() {
  bulkLoading.value = true
  const filters = {}
  Object.entries(bulkForm.filters).forEach(([key, value]) => {
    if (value) filters[key] = value
  })
  try {
    const result = await applyCollectionBulkPlan({
      operation: bulkForm.operation,
      template_id: bulkForm.operation === 'apply' ? bulkForm.template_id : undefined,
      filters,
      snapshot_token: bulkPreview.value.snapshot_token,
    })
    ElMessage.success(`已更新 ${result?.affected_count ?? 0} 台设备的采集计划`)
    bulkPreview.value = {}
    await loadDevicePlans()
  } catch (error) {
    if (error?.response?.status === 409) {
      ElMessage.warning(errorText(error, '批量预览已过期，请重新预览'))
      bulkPreview.value = {}
    } else {
      ElMessage.error(errorText(error, '应用批量采集计划失败'))
    }
  } finally {
    bulkLoading.value = false
  }
}

async function lookupByIp() {
  const ip = ipLookup.value.trim()
  if (!ip) {
    ElMessage.warning('请输入要查询的 IP 地址')
    return
  }
  try {
    const data = await getCollectionPlanByIp(ip)
    devicePlan.value = data
    syncDeviceForm(data)
    deviceDrawerVisible.value = true
    assignmentPreview.value = null
    await loadPreview()
  } catch (error) {
    const status = error?.response?.status
    if (status === 404) {
      ElMessage.info('授权范围内没有使用该 IP 的设备')
    } else if (status === 409) {
      ElMessage.warning(errorText(error, '多个授权设备使用该 IP'))
    } else {
      ElMessage.error(errorText(error, '按 IP 查询失败'))
    }
  }
}

async function openDevicePlan(row) {
  deviceDetailLoading.value = true
  deviceDrawerVisible.value = true
  assignmentPreview.value = null
  try {
    const data = await getDeviceCollectionPlan(row.device.id)
    devicePlan.value = data
    syncDeviceForm(data)
    await loadPreview()
  } catch (error) {
    ElMessage.error(errorText(error, '加载设备采集计划失败'))
  } finally {
    deviceDetailLoading.value = false
  }
}

function syncDeviceForm(data) {
  const plan = data?.plan || {}
  deviceForm.template = plan.template_id || 'role_default'
  deviceForm.collectors = Object.keys(plan.effective || {}).map(key => ({
    key,
    enabled: Boolean((plan.overrides || {})[key]),
  }))
}

function applyTemplateDefaults() {
  deviceForm.collectors = deviceForm.collectors.map(item => ({ ...item, enabled: false }))
}

async function saveDevicePlan() {
  if (!devicePlan.value?.device?.id) return
  const collectors = {}
  deviceForm.collectors.forEach((item) => {
    if (item.enabled) collectors[item.key] = true
  })
  deviceSaving.value = true
  try {
    const data = await updateDeviceCollectionPlan(devicePlan.value.device.id, {
      policy: { template: deviceForm.template, collectors },
    })
    devicePlan.value = {
      ...devicePlan.value,
      policy: data.policy,
      plan: data.plan,
    }
    syncDeviceForm(devicePlan.value)
    if (data.ignored_keys?.length) {
      ElMessage.warning(`已忽略未知采集项：${data.ignored_keys.join('、')}`)
    } else {
      ElMessage.success('采集计划已更新')
    }
    await loadDevicePlans()
  } catch (error) {
    ElMessage.error(errorText(error, '保存采集计划失败'))
  } finally {
    deviceSaving.value = false
  }
}

async function resetPlan(row) {
  try {
    await ElMessageBox.confirm(
      `确认将「${row.device.hostname}」恢复为角色默认采集计划？单项覆盖会被清空。`,
      '重置确认',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await resetDeviceCollectionPlan(row.device.id)
    ElMessage.success('已恢复角色默认采集计划')
    await loadDevicePlans()
  } catch (error) {
    ElMessage.error(errorText(error, '重置采集计划失败'))
  }
}

async function resetCurrentPlan() {
  if (!devicePlan.value?.device?.id) return
  try {
    await ElMessageBox.confirm('确认恢复为角色默认采集计划？单项覆盖会被清空。', '重置确认', { type: 'warning' })
  } catch {
    return
  }
  deviceSaving.value = true
  try {
    await resetDeviceCollectionPlan(devicePlan.value.device.id)
    const data = await getDeviceCollectionPlan(devicePlan.value.device.id)
    devicePlan.value = data
    syncDeviceForm(data)
    ElMessage.success('已恢复角色默认采集计划')
    await loadDevicePlans()
  } catch (error) {
    ElMessage.error(errorText(error, '重置采集计划失败'))
  } finally {
    deviceSaving.value = false
  }
}

onMounted(async () => {
  await loadAll()
  await loadOperations()
})
</script>

<style scoped>
.netops-device-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.netops-device-name {
  font-weight: 600;
}

.netops-device-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-detail-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.netops-form-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
  margin-left: 110px;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>
