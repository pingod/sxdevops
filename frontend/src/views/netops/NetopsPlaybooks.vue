<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Tickets /></el-icon></span>
          <h2>Playbook 版本</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ families.length }}</div>
        <div class="stat-label">剧本总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ statusCount('PUBLISHED') }}</div>
        <div class="stat-label">已发布</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--warning': statusCount('IN_REVIEW') > 0 }">
        <div class="stat-value">{{ statusCount('IN_REVIEW') }}</div>
        <div class="stat-label">待审批</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ statusCount('DRAFT') }}</div>
        <div class="stat-label">草稿</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">剧本目录</span>
          <span class="toolbar-desc">版本需先通过校验才能提交审批；创建人不能审批自己的版本，发布后旧版本自动弃用。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="reload">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button @click="openScenarios">场景模板</el-button>
          <el-button v-if="canManage" type="primary" @click="openCreate">新建剧本</el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.q" clearable placeholder="搜索剧本标识" style="width: 260px" @keyup.enter="applyFilters" />
          <el-button type="primary" @click="applyFilters">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="families" stripe>
        <el-table-column label="剧本" min-width="220">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.playbook_id }}</span>
              <span class="netops-device-sub">{{ row.name || '未命名版本' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="最新版本" width="120">
          <template #default="{ row }">v{{ row.version_number }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTagType(row.status)">{{ row.status_label || row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="校验" width="100">
          <template #default="{ row }">
            <span class="netops-device-sub">{{ row.validation_label || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="版本数" width="90">
          <template #default="{ row }">{{ row.version_count }}</template>
        </el-table-column>
        <el-table-column label="线上版本" width="130">
          <template #default="{ row }">
            <span v-if="row.published_version_number">v{{ row.published_version_number }}</span>
            <span v-else class="netops-device-sub">未发布</span>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openVersions(row)">版本列表</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openCreate(row)">新建版本</el-button>
            <el-button
              v-if="canExecute && row.published_version_id"
              link
              type="success"
              size="small"
              @click="openRun(row)"
            >
              执行
            </el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无 Playbook 版本" :image-size="80" /></template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination v-model:current-page="filters.page" v-model:page-size="filters.page_size" :total="total" :page-sizes="[10, 20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="load" @size-change="applyFilters" />
      </div>
    </div>

    <div class="workbench-card release-content-card playbook-executions-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">执行记录</span>
          <span class="toolbar-desc">命令输出实时回传，完整结果加密保存；执行需要单独的 Playbook 执行权限。</span>
        </div>
        <div class="workbench-card-actions">
          <el-select
            v-model="executionFilters.status"
            clearable
            placeholder="全部状态"
            size="small"
            style="width: 130px"
            @change="applyExecutionFilters"
          >
            <el-option v-for="item in executionStatusOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-button :loading="executions.loading" @click="loadExecutions">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canExecute" type="primary" @click="openRun(null)">执行 Playbook</el-button>
        </div>
      </div>

      <el-table v-loading="executions.loading" :data="executions.items" stripe>
        <el-table-column label="执行" min-width="240">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.scenario_name || row.scenario_id }}</span>
              <span class="netops-device-sub">{{ row.id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="executionTagType(row.status)">{{ row.status_label || row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="审批" width="130">
          <template #default="{ row }">
            <span v-if="row.approval_total" class="netops-device-sub">
              已批 {{ row.approval_total - row.approval_pending - row.approval_rejected }}/{{ row.approval_total }}
              <template v-if="row.approval_pending"> · 待批 {{ row.approval_pending }}</template>
              <template v-if="row.approval_rejected"> · 驳回 {{ row.approval_rejected }}</template>
            </span>
            <span v-else class="netops-device-sub">-</span>
          </template>
        </el-table-column>
        <el-table-column label="平台" width="130">
          <template #default="{ row }">{{ row.platform || '-' }}</template>
        </el-table-column>
        <el-table-column label="设备" width="80">
          <template #default="{ row }">{{ row.total_devices }}</template>
        </el-table-column>
        <el-table-column label="结果" width="170">
          <template #default="{ row }">
            <span class="netops-device-sub">
              成功 {{ row.success_count }} · 失败 {{ row.failed_count }}
              <template v-if="row.partial_count"> · 检查失败 {{ row.partial_count }}</template>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="执行人" width="130">
          <template #default="{ row }">{{ row.author || '-' }}</template>
        </el-table-column>
        <el-table-column label="开始时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="110" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openExecutionDetail(row)">结果</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无执行记录" :image-size="80" /></template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="executionFilters.page"
          v-model:page-size="executionFilters.page_size"
          :total="executions.total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="loadExecutions"
          @size-change="applyExecutionFilters"
        />
      </div>
    </div>

    <el-drawer v-model="versionsDrawer.visible" :title="`版本列表 · ${versionsDrawer.playbookId || ''}`" size="72%">
      <div v-loading="versionsDrawer.loading">
        <div class="workbench-card-actions version-toolbar">
          <el-button v-if="canManage" size="small" type="primary" @click="openCreate({ playbook_id: versionsDrawer.playbookId })">新建版本</el-button>
          <el-button size="small" @click="loadVersions(versionsDrawer.playbookId)">刷新</el-button>
        </div>
        <el-table :data="versionsDrawer.items" stripe>
          <el-table-column label="版本" width="110">
            <template #default="{ row }">v{{ row.version_number }}</template>
          </el-table-column>
          <el-table-column label="名称" min-width="180">
            <template #default="{ row }">{{ row.name || '-' }}</template>
          </el-table-column>
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag size="small" :type="statusTagType(row.status)">{{ row.status_label || row.status }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="校验" width="100">
            <template #default="{ row }">{{ row.validation_label || '-' }}</template>
          </el-table-column>
          <el-table-column label="创建人" width="140">
            <template #default="{ row }">{{ row.created_by || '-' }}</template>
          </el-table-column>
          <el-table-column label="更新时间" width="170">
            <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="330" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="viewVersion(row)">详情</el-button>
              <el-button v-if="canManage && row.status === 'DRAFT'" link type="primary" size="small" @click="editVersion(row)">编辑</el-button>
              <el-button v-if="canManage && row.status !== 'SNAPSHOT'" link type="primary" size="small" @click="runVersionAction(row, 'validate')">校验</el-button>
              <el-button v-if="canManage && row.status === 'DRAFT'" link type="warning" size="small" @click="runVersionAction(row, 'submit')">提交</el-button>
              <el-button v-if="canApprove && row.status === 'IN_REVIEW'" link type="success" size="small" @click="runVersionAction(row, 'approve')">批准</el-button>
              <el-button v-if="canApprove && row.status === 'APPROVED'" link type="success" size="small" @click="runVersionAction(row, 'publish')">发布</el-button>
              <el-button v-if="canApprove && ['PUBLISHED', 'DEPRECATED'].includes(row.status)" link type="warning" size="small" @click="rollback(row)">回滚到此版本</el-button>
            </template>
          </el-table-column>
          <template #empty><el-empty description="暂无版本" :image-size="70" /></template>
        </el-table>
      </div>
    </el-drawer>

    <el-dialog v-model="editor.visible" :title="editor.mode === 'create' ? '新建 Playbook 版本' : `编辑版本 · v${editor.form.version_number || ''}`" width="860px" destroy-on-close>
      <el-form label-width="96px" size="small">
        <el-row :gutter="16">
          <el-col :span="10">
            <el-form-item label="剧本标识">
              <el-input v-model="editor.form.playbook_id" :disabled="editor.mode === 'edit'" placeholder="如 core-switch-upgrade" />
            </el-form-item>
          </el-col>
          <el-col :span="14">
            <el-form-item label="版本名称">
              <el-input v-model="editor.form.name" placeholder="版本说明" />
            </el-form-item>
          </el-col>
          <el-col :span="24">
            <el-form-item label="定义 JSON">
              <el-input v-model="editor.form.definition" type="textarea" :rows="18" class="script-editor" placeholder="Playbook definition" />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <el-alert v-if="editor.error" :closable="false" type="error" :title="editor.error" />
      <template #footer>
        <el-button @click="editor.visible = false">取消</el-button>
        <el-button type="primary" :loading="editor.saving" @click="saveVersion">保存草稿</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="detail.visible" :title="`版本详情 · v${detail.version?.version_number || ''}`" width="780px">
      <div v-loading="detail.loading">
        <template v-if="detail.version">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="剧本">{{ detail.version.playbook_id }}</el-descriptions-item>
            <el-descriptions-item label="状态">{{ detail.version.status_label || detail.version.status }}</el-descriptions-item>
            <el-descriptions-item label="校验">{{ detail.version.validation_label || '-' }}</el-descriptions-item>
            <el-descriptions-item label="校验结果">{{ validationText(detail.version.validation_result) }}</el-descriptions-item>
            <el-descriptions-item label="创建人">{{ detail.version.created_by || '-' }}</el-descriptions-item>
            <el-descriptions-item label="更新时间">{{ formatTime(detail.version.updated_at) }}</el-descriptions-item>
          </el-descriptions>
          <div class="netops-drawer-section-title">定义</div>
          <pre class="script-content">{{ prettyDefinition(detail.version.definition) }}</pre>
        </template>
      </div>
    </el-dialog>

    <el-drawer
      v-model="executionDetail.visible"
      :title="`执行结果 · ${executionDetail.item?.scenario_name || ''}`"
      size="76%"
    >
      <div v-loading="executionDetail.loading">
        <template v-if="executionDetail.item">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="状态">
              <el-tag size="small" :type="executionTagType(executionDetail.item.status)">
                {{ executionDetail.item.status_label || executionDetail.item.status }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="平台">{{ executionDetail.item.platform || '-' }}</el-descriptions-item>
            <el-descriptions-item label="变更工单">
              {{ executionDetail.item.change_order_number || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="审批快照">
              <el-tooltip
                v-if="executionDetail.item.approval_snapshot_hash"
                :content="executionDetail.item.approval_snapshot_hash"
                placement="top"
              >
                <span class="netops-device-sub">{{ executionDetail.item.approval_snapshot_hash.slice(0, 12) }}…</span>
              </el-tooltip>
              <span v-else>-</span>
            </el-descriptions-item>
            <el-descriptions-item label="MFA 校验">
              <el-tag v-if="executionDetail.item.mfa_verified_at" size="small" type="success">
                {{ formatTime(executionDetail.item.mfa_verified_at) }}
              </el-tag>
              <span v-else>-</span>
            </el-descriptions-item>
            <el-descriptions-item label="执行人">{{ executionDetail.item.author || '-' }}</el-descriptions-item>
            <el-descriptions-item label="设备数">{{ executionDetail.item.total_devices }}</el-descriptions-item>
            <el-descriptions-item label="成功">{{ executionDetail.item.success_count }}</el-descriptions-item>
            <el-descriptions-item label="失败">{{ executionDetail.item.failed_count }}</el-descriptions-item>
            <el-descriptions-item label="预演">{{ executionDetail.item.dry_run ? '是' : '否' }}</el-descriptions-item>
            <el-descriptions-item label="开始时间">{{ formatTime(executionDetail.item.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="结束时间">{{ formatTime(executionDetail.item.updated_at) }}</el-descriptions-item>
          </el-descriptions>

          <el-alert
            v-if="executionDetail.item.status === 'failed' && !deviceResultEntries.length"
            class="playbook-result-alert"
            :closable="false"
            type="error"
            title="完整设备输出未保存或已超过保留期限。"
          />

          <template v-if="executionDetail.item.approvals?.length">
            <div class="netops-drawer-section-title">执行审批</div>
            <div v-for="item in executionDetail.item.approvals" :key="item.id" class="playbook-approval-row">
              <div class="playbook-approval-line">
                <el-tag size="small" :type="approvalTagType(item.status)">{{ approvalStatusLabel(item.status) }}</el-tag>
                <span class="playbook-approval-title">{{ item.title || item.step_path }}</span>
                <span class="netops-device-sub">{{ item.step_path }} · 申请人 {{ item.requested_by_username || '-' }}</span>
              </div>
              <div v-if="item.message" class="playbook-approval-message">{{ item.message }}</div>
              <div v-if="item.status !== 'PENDING' && item.decided_by_username" class="netops-device-sub">
                审批人 {{ item.decided_by_username }}
                <template v-if="item.decision_reason"> · 说明：{{ item.decision_reason }}</template>
              </div>
              <div
                v-if="item.status === 'PENDING' && executionDetail.item.status === 'awaiting_approval'"
                class="playbook-approval-actions"
              >
                <el-button v-if="isOwnRequest(item)" size="small" disabled>执行人不能自批</el-button>
                <template v-else-if="canApprove">
                  <el-button
                    size="small"
                    type="success"
                    :loading="executionDetail.decidingId === item.id"
                    @click="decideExecutionApproval(item, 'approve')"
                  >
                    批准
                  </el-button>
                  <el-button
                    size="small"
                    type="danger"
                    plain
                    :loading="executionDetail.decidingId === item.id"
                    @click="decideExecutionApproval(item, 'reject')"
                  >
                    驳回
                  </el-button>
                </template>
                <span v-else class="netops-device-sub">等待具备审批权限的账号处理</span>
              </div>
            </div>
          </template>

          <template v-if="hasCommandCheck">
            <div class="netops-drawer-section-title">命令比对</div>
            <el-alert
              v-if="!commandCheck.checked"
              :closable="false"
              type="info"
              :title="commandCheck.reason || '未执行命令比对'"
            />
            <template v-else>
              <el-alert
                :closable="false"
                :type="commandCheck.matched ? 'success' : 'error'"
                :title="commandCheck.matched
                  ? 'Playbook 命令与变更工单冻结命令一致'
                  : 'Playbook 命令与变更工单冻结命令不一致'"
              />
              <div class="playbook-command-check">
                <div
                  v-for="device in commandCheck.devices"
                  :key="device.device_id || device.hostname"
                  class="playbook-command-device"
                >
                  <div class="playbook-approval-line">
                    <el-tag
                      size="small"
                      :type="device.matched === true ? 'success' : device.matched === false ? 'danger' : 'info'"
                    >
                      {{ device.matched === true ? '一致' : device.matched === false ? '不一致' : '未比对' }}
                    </el-tag>
                    <span class="playbook-approval-title">{{ device.hostname || device.device_id || '设备' }}</span>
                    <span class="netops-device-sub">{{ device.platform || '-' }}</span>
                  </div>
                  <div v-if="device.reason" class="netops-device-sub">{{ device.reason }}</div>
                  <div v-if="device.missing_commands?.length" class="netops-device-sub">
                    缺少：{{ device.missing_commands.join(' / ') }}
                  </div>
                  <div v-if="device.unexpected_commands?.length" class="netops-device-sub">
                    多出：{{ device.unexpected_commands.join(' / ') }}
                  </div>
                </div>
              </div>
            </template>
          </template>

          <div class="netops-drawer-section-title">设备结果</div>
          <el-empty v-if="!deviceResultEntries.length" description="没有可展示的设备结果" :image-size="70" />
          <div v-for="entry in deviceResultEntries" :key="entry.id" class="playbook-result-device">
            <div class="playbook-result-head">
              <span class="playbook-result-host">{{ entry.result.hostname || entry.id }}</span>
              <el-tag size="small" :type="deviceResultTagType(entry.result.status)">
                {{ entry.result.status }}
              </el-tag>
              <span class="netops-device-sub">{{ entry.result.platform || '-' }}</span>
            </div>
            <el-collapse>
              <el-collapse-item v-for="phase in entry.phases" :key="phase.name" :name="phase.name">
                <template #title>
                  <span class="playbook-result-phase">
                    {{ phase.name }}
                    <el-tag size="small" :type="phase.success === false ? 'danger' : 'success'">
                      {{ phase.success === false ? '失败' : '完成' }}
                    </el-tag>
                  </span>
                </template>
                <pre class="script-content playbook-result-output">{{ phase.output || '（无输出）' }}</pre>
                <div v-if="phase.actions?.length" class="playbook-result-actions">
                  平台动作：
                  <el-tag
                    v-for="action in phase.actions"
                    :key="action.action_code"
                    size="small"
                    :type="action.success ? 'success' : 'danger'"
                  >
                    {{ action.action_code }}{{ action.success ? '' : `：${action.error || '失败'}` }}
                  </el-tag>
                </div>
              </el-collapse-item>
            </el-collapse>
          </div>
        </template>
      </div>
    </el-drawer>

    <PlaybookRunDialog
      v-model="runDialog.visible"
      :playbook-id="runDialog.playbookId"
      @started="onRunStarted"
    />

    <el-dialog v-model="scenarios.visible" title="内置场景模板" width="820px">
      <div v-loading="scenarios.loading">
        <el-table :data="scenarios.items" size="small" max-height="460">
          <el-table-column label="场景" min-width="200">
            <template #default="{ row }">
              <div class="netops-device-cell">
                <span class="netops-device-name">{{ row.name_zh || row.name }}</span>
                <span class="netops-device-sub">{{ row.id }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="分类" width="140">
            <template #default="{ row }">{{ row.category || '-' }}</template>
          </el-table-column>
          <el-table-column label="风险" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="riskTagType(row.risk)" effect="plain">{{ riskLabel(row.risk) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="支持平台" min-width="220">
            <template #default="{ row }">{{ (row.supported_platforms || []).join(' / ') || '-' }}</template>
          </el-table-column>
        </el-table>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { RefreshRight, Tickets } from '@element-plus/icons-vue'
import {
  approvePlaybookExecutionApproval,
  approvePlaybookVersion,
  createPlaybookVersion,
  getPlaybookExecution,
  getPlaybookVersion,
  listPlaybookExecutions,
  listPlaybookFamilies,
  listPlaybookScenarios,
  listPlaybookVersions,
  publishPlaybookVersion,
  rejectPlaybookExecutionApproval,
  rollbackPlaybookVersion,
  submitPlaybookVersion,
  updatePlaybookVersion,
  validatePlaybookVersion,
} from '@/api/modules/netops'
import PlaybookRunDialog from '@/components/netops/PlaybookRunDialog.vue'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.playbook.manage'))
const canApprove = computed(() => authStore.hasPermission('netops.playbook.approve'))
const canExecute = computed(() => authStore.hasPermission('netops.playbook.execute'))

const templateDefinition = JSON.stringify(
  {
    name: '示例剧本',
    phases: {
      pre_check: [],
      execute: [],
      post_check: [],
      rollback: [],
    },
  },
  null,
  2,
)

const loading = ref(false)
const families = ref([])
const total = ref(0)
const filters = reactive({ q: '', page: 1, page_size: 20 })

const versionsDrawer = reactive({ visible: false, loading: false, playbookId: '', items: [] })
const editor = reactive({
  visible: false,
  mode: 'create',
  saving: false,
  error: '',
  form: { playbook_id: '', name: '', definition: templateDefinition, version_number: null, version_id: '' },
})
const detail = reactive({ visible: false, loading: false, version: null })
const scenarios = reactive({ visible: false, loading: false, items: [] })

const executions = reactive({ loading: false, items: [], total: 0 })
const executionFilters = reactive({ status: '', page: 1, page_size: 10 })
const executionDetail = reactive({ visible: false, loading: false, item: null, decidingId: '' })
const runDialog = reactive({ visible: false, playbookId: '' })
const executionStatusOptions = [
  { value: 'awaiting_approval', label: '等待审批' },
  { value: 'approval_rejected', label: '审批驳回' },
  { value: 'pending', label: '等待执行' },
  { value: 'running', label: '执行中' },
  { value: 'success', label: '成功' },
  { value: 'partial_failure', label: '部分失败' },
  { value: 'failed', label: '失败' },
  { value: 'cancelled', label: '已取消' },
  { value: 'dry_run_complete', label: '预演完成' },
]

const commandCheck = computed(() => executionDetail.item?.command_check || {})
const hasCommandCheck = computed(() => Object.keys(commandCheck.value).length > 0)

const deviceResultEntries = computed(() => {
  const results = executionDetail.item?.results || {}
  return Object.entries(results).map(([id, result]) => ({
    id,
    result: result || {},
    phases: Object.entries(result?.phases || {}).map(([name, phase]) => ({
      name,
      ...(phase || {}),
    })),
  }))
})

function deviceResultTagType(status) {
  if (status === 'success') return 'success'
  if (['partial', 'post_check_failed'].includes(status)) return 'warning'
  return 'danger'
}

function executionTagType(status) {
  if (status === 'success') return 'success'
  if (status === 'partial_failure' || status === 'awaiting_approval') return 'warning'
  if (status === 'failed' || status === 'approval_rejected') return 'danger'
  if (['cancelled', 'dry_run_complete'].includes(status)) return 'info'
  return 'warning'
}

function approvalStatusLabel(status) {
  return { PENDING: '待审批', APPROVED: '已批准', REJECTED: '已驳回' }[status] || status
}

function approvalTagType(status) {
  if (status === 'APPROVED') return 'success'
  if (status === 'REJECTED') return 'danger'
  return 'warning'
}

function isOwnRequest(approval) {
  const username = authStore.currentUser?.username || ''
  return Boolean(username) && approval.requested_by_username === username
}

function statusCount(status) {
  return families.value.filter((row) => row.status === status).length
}

function statusTagType(value) {
  if (value === 'PUBLISHED') return 'success'
  if (value === 'IN_REVIEW' || value === 'APPROVED') return 'warning'
  if (value === 'DEPRECATED') return 'info'
  return ''
}

function riskTagType(value) {
  if (value === 'high') return 'danger'
  if (value === 'medium') return 'warning'
  return 'success'
}

function riskLabel(value) {
  if (value === 'high') return '高'
  if (value === 'medium') return '中'
  if (value === 'low') return '低'
  return value || '-'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function validationText(result) {
  if (!result || (!result.checksum && !result.valid && !result.errors?.length)) return '-'
  if (result.valid) return '通过'
  return (result.errors || []).map((item) => item.message || item.code).join('；') || '未通过'
}

function prettyDefinition(value) {
  if (!value) return '（空）'
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

async function load() {
  loading.value = true
  try {
    const params = { ...filters }
    if (!params.q) delete params.q
    const data = await listPlaybookFamilies(params)
    families.value = data?.items || []
    total.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 Playbook 列表失败'))
  } finally {
    loading.value = false
  }
}

function reload() {
  load()
}

function applyFilters() {
  filters.page = 1
  load()
}

async function loadVersions(playbookId) {
  versionsDrawer.loading = true
  try {
    const data = await listPlaybookVersions(playbookId, { include_snapshots: false })
    versionsDrawer.items = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载版本列表失败'))
  } finally {
    versionsDrawer.loading = false
  }
}

async function openVersions(row) {
  versionsDrawer.playbookId = row.playbook_id
  versionsDrawer.items = []
  versionsDrawer.visible = true
  await loadVersions(row.playbook_id)
}

function openCreate(row = null) {
  editor.mode = 'create'
  editor.error = ''
  editor.form = {
    playbook_id: row?.playbook_id || '',
    name: '',
    definition: templateDefinition,
    version_number: null,
    version_id: '',
  }
  editor.visible = true
}

function editVersion(row) {
  editor.mode = 'edit'
  editor.error = ''
  editor.form = {
    playbook_id: row.playbook_id,
    name: row.name || '',
    definition: prettyDefinition(row.definition),
    version_number: row.version_number,
    version_id: row.id,
  }
  editor.visible = true
}

async function saveVersion() {
  const form = editor.form
  if (!form.playbook_id.trim()) {
    ElMessage.warning('请填写剧本标识')
    return
  }
  if (!form.name.trim()) {
    ElMessage.warning('请填写版本名称')
    return
  }
  let definition
  try {
    definition = JSON.parse(form.definition)
  } catch (error) {
    editor.error = `定义不是合法 JSON：${error.message}`
    return
  }
  editor.saving = true
  editor.error = ''
  try {
    if (editor.mode === 'create') {
      await createPlaybookVersion(form.playbook_id.trim(), { name: form.name.trim(), definition })
      ElMessage.success('版本草稿已创建')
    } else {
      await updatePlaybookVersion(form.version_id, { name: form.name.trim(), definition })
      ElMessage.success('版本草稿已更新')
    }
    editor.visible = false
    await load()
    if (versionsDrawer.visible) await loadVersions(versionsDrawer.playbookId)
  } catch (error) {
    editor.error = errorMessage(error, '保存版本失败')
    ElMessage.error(editor.error)
  } finally {
    editor.saving = false
  }
}

async function viewVersion(row) {
  detail.visible = true
  detail.loading = true
  detail.version = null
  try {
    detail.version = await getPlaybookVersion(row.id)
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载版本详情失败'))
  } finally {
    detail.loading = false
  }
}

async function runVersionAction(row, action) {
  const labels = { validate: '校验', submit: '提交审批', approve: '批准', publish: '发布' }
  try {
    if (action === 'validate') {
      const result = await validatePlaybookVersion(row.id)
      if (result?.valid) ElMessage.success('校验通过')
      else ElMessage.warning((result?.errors || []).map((item) => item.message).join('；') || '校验未通过')
    } else {
      const call = {
        submit: submitPlaybookVersion,
        approve: approvePlaybookVersion,
        publish: publishPlaybookVersion,
      }[action]
      await call(row.id)
      ElMessage.success(`${labels[action]}成功`)
    }
    await loadVersions(versionsDrawer.playbookId)
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, `${labels[action] || '操作'}失败`))
  }
}

async function rollback(row) {
  try {
    await ElMessageBox.confirm(
      `确认将「${versionsDrawer.playbookId}」回滚到 v${row.version_number}？当前线上版本会被弃用。`,
      '回滚版本',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await rollbackPlaybookVersion(versionsDrawer.playbookId, row.id)
    ElMessage.success('已回滚')
    await loadVersions(versionsDrawer.playbookId)
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '回滚失败'))
  }
}

async function openScenarios() {
  scenarios.visible = true
  scenarios.loading = true
  try {
    const data = await listPlaybookScenarios()
    scenarios.items = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载场景模板失败'))
  } finally {
    scenarios.loading = false
  }
}

async function loadExecutions() {
  executions.loading = true
  try {
    const params = { page: executionFilters.page, page_size: executionFilters.page_size }
    if (executionFilters.status) params.status = executionFilters.status
    const data = await listPlaybookExecutions(params)
    executions.items = data?.items || []
    executions.total = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载执行记录失败'))
  } finally {
    executions.loading = false
  }
}

function applyExecutionFilters() {
  executionFilters.page = 1
  loadExecutions()
}

function openRun(row) {
  runDialog.playbookId = row?.playbook_id || ''
  runDialog.visible = true
}

function onRunStarted() {
  loadExecutions()
}

async function decideExecutionApproval(approval, action) {
  const item = executionDetail.item
  if (!item) return
  let reason = ''
  if (action === 'reject') {
    try {
      const { value } = await ElMessageBox.prompt('填写驳回原因', '驳回执行审批', {
        confirmButtonText: '驳回',
        cancelButtonText: '取消',
        inputType: 'textarea',
        inputValidator: (value) => (String(value || '').trim() ? true : '请填写驳回原因'),
      })
      reason = String(value || '').trim()
    } catch {
      return
    }
  }
  executionDetail.decidingId = approval.id
  try {
    const call = action === 'approve'
      ? approvePlaybookExecutionApproval
      : rejectPlaybookExecutionApproval
    const payload = await call(item.id, approval.id, reason ? { reason } : {})
    executionDetail.item = payload
    ElMessage.success(action === 'approve' ? '已批准' : '已驳回')
    loadExecutions()
  } catch (error) {
    ElMessage.error(errorMessage(error, '审批操作失败'))
  } finally {
    executionDetail.decidingId = ''
  }
}

async function openExecutionDetail(row) {
  executionDetail.visible = true
  executionDetail.loading = true
  executionDetail.item = null
  executionDetail.decidingId = ''
  try {
    executionDetail.item = await getPlaybookExecution(row.id)
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载执行结果失败'))
  } finally {
    executionDetail.loading = false
  }
}

onMounted(() => {
  load()
  loadExecutions()
})
</script>

<style scoped>
.netops-drawer-section-title {
  margin: 18px 0 10px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}
.script-content {
  margin: 0;
  padding: 16px;
  max-height: 420px;
  overflow: auto;
  border-radius: 10px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-primary);
  font-family: 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
}
.script-editor :deep(textarea) {
  font-family: 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace;
  font-size: 12px;
  line-height: 1.6;
}
.version-toolbar {
  margin-bottom: 12px;
  justify-content: flex-end;
}
.playbook-executions-card {
  margin-top: 16px;
}
.playbook-result-alert {
  margin-top: 12px;
}
.playbook-command-check {
  margin-top: 10px;
}
.playbook-command-device {
  padding: 10px 0;
  border-bottom: 1px dashed var(--el-border-color-lighter);
}
.playbook-command-device:last-child {
  border-bottom: none;
}
.playbook-result-device {
  margin-bottom: 14px;
  padding: 14px 16px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
}
.playbook-result-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}
.playbook-result-host {
  font-weight: 600;
}
.playbook-result-phase {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.playbook-result-output {
  max-height: 360px;
}
.playbook-result-actions {
  margin-top: 8px;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.playbook-approval-row {
  padding: 10px 0;
  border-bottom: 1px dashed var(--el-border-color-lighter);
}
.playbook-approval-row:last-child {
  border-bottom: none;
}
.playbook-approval-line {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.playbook-approval-title {
  font-weight: 500;
}
.playbook-approval-message {
  margin-top: 6px;
  color: var(--el-text-color-regular);
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-word;
}
.playbook-approval-actions {
  margin-top: 8px;
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>