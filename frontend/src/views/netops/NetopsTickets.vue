<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Tickets /></el-icon></span>
          <h2>网络工单</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.totals.all }}</div>
        <div class="stat-label">工单总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ summary.totals.incident }}</div>
        <div class="stat-label">故障工单</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ summary.totals.service_request }}</div>
        <div class="stat-label">服务申请</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ summary.totals.active }}</div>
        <div class="stat-label">进行中</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">工单中心</span>
          <span class="toolbar-desc">故障工单由网络告警建单后进入责任组；服务申请按服务目录版本提交并跟踪 SLA。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.unified || loading.incidents" @click="reloadActive">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openIncidentDialog">从告警建单</el-button>
        </div>
      </div>

      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane label="统一视图" name="unified">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="unifiedFilters.search" clearable placeholder="搜索工单号 / 标题 / 申请人" style="width: 260px" @keyup.enter="resetUnified" />
              <el-select v-model="unifiedFilters.source_type" style="width: 140px">
                <el-option label="全部来源" value="all" />
                <el-option label="故障工单" value="incident" />
                <el-option label="服务申请" value="service_request" />
              </el-select>
              <el-select v-model="unifiedFilters.status" clearable placeholder="状态" style="width: 150px">
                <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-checkbox v-model="unifiedFilters.my_todo">我的待办</el-checkbox>
              <el-button type="primary" @click="resetUnified">查询</el-button>
            </div>
          </div>
          <el-table v-loading="loading.unified" :data="unified.items" stripe @row-click="openUnifiedRow">
            <el-table-column label="工单" min-width="260">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.title || '-' }}</span>
                  <span class="netops-device-sub">{{ row.ticket_key || row.source_id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="来源" width="110">
              <template #default="{ row }">{{ sourceLabel(row.source_type) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="130">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="优先级" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="priorityTagType(row.priority)">{{ row.priority || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="requester_username" label="申请人" min-width="120" />
            <el-table-column label="当前处理" min-width="160">
              <template #default="{ row }">
                <span>{{ row.current_owner_username || '待指派' }}</span>
                <span class="netops-device-sub">{{ row.next_step || '' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="更新时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无工单" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="unifiedFilters.page" v-model:page-size="unifiedFilters.page_size" :total="unified.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadUnified" @size-change="resetUnified" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="故障工单" name="incidents">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="incidentFilters.search" clearable placeholder="搜索工单号 / 标题 / 设备" style="width: 260px" @keyup.enter="resetIncidents" />
              <el-select v-model="incidentFilters.status" clearable placeholder="状态" style="width: 150px">
                <el-option v-for="item in incidentStatusOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-checkbox v-model="incidentFilters.my_todo">我的待办</el-checkbox>
              <el-button type="primary" @click="resetIncidents">查询</el-button>
            </div>
            <div class="workbench-toolbar-right">
              <span class="netops-muted">已选 {{ selectedIncidents.length }} 张</span>
              <template v-if="canManage">
                <el-checkbox v-model="batchRollback" :disabled="batchRunning">失败回滚</el-checkbox>
                <el-button :disabled="!selectedIncidents.length || batchRunning" @click="openBatchAssign">批量指派</el-button>
                <el-button :disabled="!selectedIncidents.length || batchRunning" @click="runBatchIncident('claim')">批量认领</el-button>
                <el-button :disabled="!selectedIncidents.length || batchRunning" @click="runBatchIncident('start')">批量开始</el-button>
                <el-button :disabled="!selectedIncidents.length || batchRunning" @click="runBatchIncident('cancel')">批量取消</el-button>
              </template>
              <el-button :loading="exportingIncidents" @click="exportIncidents">导出</el-button>
            </div>
          </div>
          <el-table
            ref="incidentTable"
            v-loading="loading.incidents"
            :data="incidents.items"
            stripe
            @row-click="openIncidentRow"
            @selection-change="onIncidentSelection"
          >
            <el-table-column v-if="canManage" type="selection" width="44" />
            <el-table-column label="工单" min-width="260">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.title || '-' }}</span>
                  <span class="netops-device-sub">{{ row.ticket_number || row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="140">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="优先级" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="priorityTagType(row.priority)">{{ row.priority_label || row.priority || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="责任组 / 处理人" min-width="180">
              <template #default="{ row }">
                <span>{{ row.assigned_group_name || '未指派' }}</span>
                <span class="netops-device-sub">{{ row.assignee_username || row.current_owner_username || '' }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="created_by_username" label="提单人" min-width="120" />
            <el-table-column label="更新时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无故障工单" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="incidentFilters.page" v-model:page-size="incidentFilters.page_size" :total="incidents.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadIncidents" @size-change="resetIncidents" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="服务申请" name="services">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="serviceFilters.search" clearable placeholder="搜索申请编号 / 标题 / 申请人" style="width: 260px" @keyup.enter="resetServices" />
              <el-select v-model="serviceFilters.status" clearable placeholder="状态" style="width: 150px">
                <el-option v-for="item in serviceStatusOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-checkbox v-model="serviceFilters.my_todo">我的待办</el-checkbox>
              <el-button type="primary" @click="resetServices">查询</el-button>
            </div>
            <div class="workbench-toolbar-right">
              <span class="netops-muted">已选 {{ selectedServices.length }} 个</span>
              <template v-if="canManage">
                <el-checkbox v-model="serviceBatchRollback" :disabled="serviceBatchRunning">失败回滚</el-checkbox>
                <el-button :disabled="!selectedServices.length || serviceBatchRunning" @click="runBatchService('approve')">批量通过</el-button>
                <el-button :disabled="!selectedServices.length || serviceBatchRunning" @click="runBatchService('claim')">批量认领</el-button>
                <el-button :disabled="!selectedServices.length || serviceBatchRunning" @click="runBatchService('start')">批量开始</el-button>
                <el-button :disabled="!selectedServices.length || serviceBatchRunning" @click="openServiceBatchAssign">批量指派</el-button>
              </template>
              <el-button
                :disabled="!selectedServices.length || serviceBatchRunning"
                @click="runBatchService('cancel')"
              >批量取消</el-button>
              <el-button :loading="exportingServices" @click="exportServices">导出</el-button>
            </div>
          </div>
          <el-table
            ref="serviceTable"
            v-loading="loading.services"
            :data="serviceRequests.items"
            stripe
            @row-click="openServiceRow"
            @selection-change="onServiceSelection"
          >
            <el-table-column type="selection" width="44" />
            <el-table-column label="申请" min-width="260">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.title || '-' }}</span>
                  <span class="netops-device-sub">{{ row.request_number || row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="140">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="优先级" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="priorityTagType(row.priority)">{{ row.priority || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="requester_username" label="申请人" min-width="120" />
            <el-table-column label="责任组 / 处理人" min-width="180">
              <template #default="{ row }">
                <span>{{ row.assignment_group_name || '未指派' }}</span>
                <span class="netops-device-sub">{{ row.assignee_username || '' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="更新时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无服务申请" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="serviceFilters.page" v-model:page-size="serviceFilters.page_size" :total="serviceRequests.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadServices" @size-change="resetServices" />
          </div>
        </el-tab-pane>

        <el-tab-pane v-if="canManage" label="责任组" name="groups">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-button type="primary" @click="openGroupDialog()">新建责任组</el-button>
            </div>
          </div>
          <el-table v-loading="loading.groups" :data="groups" stripe>
            <el-table-column label="责任组" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ row.description || '未填写说明' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="成员" width="100">
              <template #default="{ row }">{{ row.member_count || 0 }} 人</template>
            </el-table-column>
            <el-table-column label="创建" min-width="170">
              <template #default="{ row }">
                <span>{{ row.created_by_username || '-' }}</span>
                <span class="netops-device-sub">{{ formatTime(row.created_at) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="210" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openMembers(row)">成员</el-button>
                <el-button link type="primary" size="small" @click="openGroupDialog(row)">编辑</el-button>
                <el-button link type="danger" size="small" @click="removeGroup(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无责任组" :image-size="80" /></template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="detail.visible" :title="detailTitle" size="66%">
      <div v-loading="detail.loading">
        <template v-if="detail.ticket">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="工单号">{{ detail.ticket.ticket_number || detail.ticket.request_number || detail.ticket.id }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag size="small" :type="statusTagType(detail.ticket.status)">{{ statusLabel(detail.ticket.status) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="优先级">{{ detail.ticket.priority_label || detail.ticket.priority || '-' }}</el-descriptions-item>
            <el-descriptions-item label="申请人">{{ detail.ticket.requester_username || detail.ticket.created_by_username || '-' }}</el-descriptions-item>
            <el-descriptions-item label="责任组">{{ detail.ticket.assigned_group_name || detail.ticket.assignment_group_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="处理人">{{ detail.ticket.assignee_username || '未指派' }}</el-descriptions-item>
            <el-descriptions-item label="创建时间">{{ formatTime(detail.ticket.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="更新时间">{{ formatTime(detail.ticket.updated_at) }}</el-descriptions-item>
            <el-descriptions-item label="下一步">{{ detail.ticket.next_step || '-' }}</el-descriptions-item>
          </el-descriptions>

          <div v-if="detail.ticket.title" class="netops-drawer-section-title">工单内容</div>
          <p v-if="detail.ticket.title" class="netops-ticket-body">{{ detail.ticket.title }}</p>
          <p v-if="detail.ticket.description" class="netops-ticket-body">{{ detail.ticket.description }}</p>
          <p v-if="detail.ticket.summary" class="netops-ticket-body">{{ detail.ticket.summary }}</p>

          <div class="netops-drawer-section-title">SLA</div>
          <el-table v-if="slaClocks.length" :data="slaClocks" size="small" stripe>
            <el-table-column label="计时" width="110">
              <template #default="{ row }">{{ slaKindLabel(row.kind) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.configured ? (row.status === 'completed' ? 'success' : 'warning') : 'info'">{{ slaStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="剩余" width="120">
              <template #default="{ row }">{{ row.remaining_seconds == null ? '-' : formatMinutes(row.remaining_seconds) }}</template>
            </el-table-column>
            <el-table-column label="截止时间" min-width="180">
              <template #default="{ row }">{{ formatTime(row.deadline_at) }}</template>
            </el-table-column>
          </el-table>
          <el-empty v-else description="未配置 SLA 计时" :image-size="60" />

          <div v-if="detail.ticket.allowed_actions?.length" class="netops-drawer-section-title">可执行操作</div>
          <div v-if="detail.ticket.allowed_actions?.length" class="netops-ticket-actions">
            <el-button v-for="actionName in detail.ticket.allowed_actions" :key="actionName" size="small" @click="openAction(actionName)">
              {{ actionLabel(actionName) }}
            </el-button>
          </div>

          <div class="netops-drawer-section-title">处理记录</div>
          <el-timeline v-if="detail.events.length">
            <el-timeline-item v-for="event in detail.events" :key="event.id" :timestamp="formatTime(event.created_at)">
              <span>{{ actionLabel(event.event_type) }}</span>
              <span class="netops-ticket-event-actor">{{ event.actor_username || 'system' }}</span>
              <div v-if="event.summary" class="netops-device-sub">{{ event.summary }}</div>
            </el-timeline-item>
          </el-timeline>
          <el-empty v-else description="暂无处理记录" :image-size="60" />

          <template v-if="detail.linkedOrders.length">
            <div class="netops-drawer-section-title">关联变更单</div>
            <el-table :data="detail.linkedOrders" size="small" stripe>
              <el-table-column prop="order_number" label="变更单号" min-width="150" />
              <el-table-column prop="title" label="标题" min-width="200" />
              <el-table-column prop="status" label="状态" width="110" />
            </el-table>
          </template>
        </template>
        <el-empty v-else description="未加载到工单详情" :image-size="70" />
      </div>
    </el-drawer>

    <el-dialog v-model="actionDialog.visible" :title="`工单操作 · ${actionLabel(actionDialog.action)}`" width="520px">
      <el-form label-width="110px">
        <el-form-item v-if="['assign', 'claim', 'start'].includes(actionDialog.action)" label="责任组">
          <el-select v-model="actionDialog.form.assignment_group_id" clearable placeholder="选择责任组" style="width: 100%">
            <el-option v-for="group in groups" :key="group.id" :label="group.name" :value="group.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="['assign', 'claim'].includes(actionDialog.action)" label="处理人 ID">
          <el-input v-model="actionDialog.form.assignee_id" placeholder="网络运维用户 ID，如 sx-zhangsan" />
        </el-form-item>
        <el-form-item v-if="actionDialog.action === 'merge'" label="目标工单 ID">
          <el-input v-model="actionDialog.form.target_ticket_id" placeholder="合并到哪张故障工单" />
        </el-form-item>
        <el-form-item v-if="['request_confirmation', 'deliver'].includes(actionDialog.action)" label="处理小结">
          <el-input v-model="actionDialog.form.summary" type="textarea" :rows="3" placeholder="填写处理过程与恢复结果" />
        </el-form-item>
        <el-form-item v-if="actionDialog.action === 'link_change_order'" label="变更单号">
          <el-input v-model="actionDialog.form.change_order_number" placeholder="填写要关联的变更单编号" />
        </el-form-item>
        <el-form-item v-if="['cancel', 'reject', 'return'].includes(actionDialog.action)" label="原因">
          <el-input v-model="actionDialog.form.reason" type="textarea" :rows="2" placeholder="填写原因" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="actionDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="actionDialog.saving" @click="submitAction">提交</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="batchAssign.visible" title="批量指派故障工单" width="520px">
      <el-form label-width="110px">
        <el-form-item label="工单数量">
          <span>{{ selectedIncidents.length }} 张</span>
        </el-form-item>
        <el-form-item label="责任组">
          <el-select v-model="batchAssign.groupId" clearable placeholder="选择责任组" style="width: 100%">
            <el-option v-for="group in groups" :key="group.id" :label="group.name" :value="group.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="处理人 ID">
          <el-input v-model="batchAssign.assigneeId" placeholder="网络运维用户 ID，如 sx-zhangsan；留空则只指派责任组" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="batchAssign.visible = false">取消</el-button>
        <el-button type="primary" :loading="batchAssign.saving" @click="saveBatchAssign">提交</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="serviceBatchAssign.visible" title="批量指派服务申请" width="520px">
      <el-form label-width="110px">
        <el-form-item label="申请数量">
          <span>{{ selectedServices.length }} 个</span>
        </el-form-item>
        <el-form-item label="责任组">
          <el-select v-model="serviceBatchAssign.groupId" clearable placeholder="选择责任组" style="width: 100%">
            <el-option v-for="group in groups" :key="group.id" :label="group.name" :value="group.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="处理人 ID">
          <el-input v-model="serviceBatchAssign.assigneeId" placeholder="网络运维用户 ID，如 sx-zhangsan；留空则只指派责任组" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="serviceBatchAssign.visible = false">取消</el-button>
        <el-button type="primary" :loading="serviceBatchAssign.saving" @click="saveServiceBatchAssign">提交</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="incidentDialog.visible" title="从告警创建故障工单" width="520px">
      <el-form label-width="110px">
        <el-form-item label="告警 ID">
          <el-input v-model="incidentDialog.incidentId" placeholder="监控告警的 incident id" />
        </el-form-item>
        <div class="netops-form-hint">同一告警重复提交会返回已存在的工单。</div>
      </el-form>
      <template #footer>
        <el-button @click="incidentDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="incidentDialog.saving" @click="submitIncidentTicket">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="groupDialog.visible" :title="groupDialog.form.id ? '编辑责任组' : '新建责任组'" width="480px">
      <el-form label-width="90px">
        <el-form-item label="名称">
          <el-input v-model="groupDialog.form.name" placeholder="如 网络值班一组" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="groupDialog.form.description" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="groupDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="groupDialog.saving" @click="submitGroup">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="membersDialog.visible" :title="`责任组成员 · ${membersDialog.group?.name || ''}`" width="560px">
      <div class="workbench-toolbar release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-select
            v-model="membersDialog.userId"
            filterable
            remote
            clearable
            :remote-method="searchUsers"
            :loading="membersDialog.searching"
            placeholder="搜索用户名或姓名"
            style="width: 260px"
          >
            <el-option
              v-for="user in membersDialog.userOptions"
              :key="user.id"
              :label="user.display_name && user.display_name !== user.username ? `${user.username} · ${user.display_name}` : user.username"
              :value="user.user_id"
            />
          </el-select>
          <el-button type="primary" :loading="membersDialog.saving" :disabled="!membersDialog.userId" @click="addMember">添加成员</el-button>
        </div>
      </div>
      <el-table v-loading="membersDialog.loading" :data="membersDialog.items" size="small" stripe>
        <el-table-column label="成员" min-width="180">
          <template #default="{ row }">
            <span>{{ row.username }}</span>
            <span class="netops-device-sub">{{ row.user_id }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="role" label="角色" width="110" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">{{ row.status || 'active' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="90">
          <template #default="{ row }">
            <el-button link type="danger" size="small" @click="removeMember(row)">移除</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无成员" :image-size="60" /></template>
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { RefreshRight, Tickets } from '@element-plus/icons-vue'
import {
  addTicketGroupMember,
  batchIncidentTicketActions,
  batchServiceRequestActions,
  createTicketAssignmentGroup,
  createTicketFromIncident,
  deleteTicketAssignmentGroup,
  exportIncidentTickets,
  exportServiceRequests,
  getIncidentTicket,
  getServiceRequest,
  getTicketSummary,
  listIncidentTickets,
  listServiceRequests,
  listTicketAssignmentGroups,
  listTicketGroupMembers,
  listUnifiedTickets,
  performIncidentTicketAction,
  performServiceRequestAction,
  removeTicketGroupMember,
  searchTicketUsers,
  updateTicketAssignmentGroup,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.ticket.manage'))

const statusOptions = [
  { value: 'open', label: '待处理' },
  { value: 'in_progress', label: '处理中' },
  { value: 'pending_confirmation', label: '待确认' },
  { value: 'pending_approval', label: '待审批' },
  { value: 'accepted', label: '已受理' },
  { value: 'waiting_external', label: '等待外部' },
  { value: 'completed', label: '已完成' },
  { value: 'closed', label: '已关闭' },
  { value: 'cancelled', label: '已取消' },
  { value: 'rejected', label: '已拒绝' },
  { value: 'merged', label: '已合并' },
]
const incidentStatusOptions = statusOptions.filter((item) =>
  ['open', 'in_progress', 'pending_confirmation', 'closed', 'cancelled', 'merged'].includes(item.value)
)
const serviceStatusOptions = statusOptions.filter((item) =>
  ['pending_approval', 'accepted', 'in_progress', 'waiting_external', 'pending_confirmation', 'completed', 'cancelled', 'rejected'].includes(item.value)
)
const statusLabels = Object.fromEntries(statusOptions.map((item) => [item.value, item.label]))
const actionLabels = {
  assign: '指派',
  claim: '认领',
  start: '开始处理',
  request_confirmation: '提交恢复确认',
  confirm_close: '确认关闭',
  cancel: '取消',
  merge: '合并工单',
  approve: '审批通过',
  reject: '审批拒绝',
  acknowledge: '响应申请',
  wait_external: '等待外部资源',
  resume: '恢复办理',
  deliver: '提交交付',
  confirm_complete: '确认完成',
  return: '退回补充',
  link_change_order: '关联变更单',
  create: '创建工单',
  created: '创建工单',
  opened: '工单开启',
  assigned: '指派',
  claimed: '认领',
  started: '开始处理',
  cancelled: '取消',
  merged: '合并',
  closed: '关闭',
}

const activeTab = ref('unified')
const summary = reactive({ totals: { all: 0, incident: 0, service_request: 0, active: 0 } })
const loading = reactive({ unified: false, incidents: false, services: false, groups: false })

const unifiedFilters = reactive({ search: '', source_type: 'all', status: '', my_todo: false, page: 1, page_size: 20 })
const unified = reactive({ items: [], total: 0 })
const incidentFilters = reactive({ search: '', status: '', my_todo: false, page: 1, page_size: 20 })
const incidents = reactive({ items: [], total: 0 })
const groups = ref([])
const incidentTable = ref(null)
const selectedIncidents = ref([])
const exportingIncidents = ref(false)
const batchRunning = ref(false)
const batchRollback = ref(false)
const batchAssign = reactive({ visible: false, saving: false, groupId: '', assigneeId: '' })

const serviceFilters = reactive({ search: '', status: '', my_todo: false, page: 1, page_size: 20 })
const serviceRequests = reactive({ items: [], total: 0 })
const serviceTable = ref(null)
const selectedServices = ref([])
const exportingServices = ref(false)
const serviceBatchRunning = ref(false)
const serviceBatchRollback = ref(false)
const serviceBatchAssign = reactive({ visible: false, saving: false, groupId: '', assigneeId: '' })

const detail = reactive({ visible: false, loading: false, kind: '', ticket: null, events: [], linkedOrders: [] })
const actionDialog = reactive({ visible: false, saving: false, action: '', source: '', form: {} })
const incidentDialog = reactive({ visible: false, saving: false, incidentId: '' })
const groupDialog = reactive({ visible: false, saving: false, form: { id: '', name: '', description: '' } })
const membersDialog = reactive({
  visible: false,
  loading: false,
  saving: false,
  searching: false,
  group: null,
  items: [],
  userId: '',
  userOptions: [],
})

const detailTitle = computed(() => {
  if (!detail.ticket) return '工单详情'
  return `工单详情 · ${detail.ticket.ticket_number || detail.ticket.request_number || detail.ticket.id || ''}`
})
const slaClocks = computed(() => detail.ticket?.sla?.clocks || detail.ticket?.sla_clocks || [])

function statusLabel(value) {
  return statusLabels[value] || value || '-'
}
function statusTagType(value) {
  if (['completed', 'closed'].includes(value)) return 'success'
  if (['cancelled', 'rejected', 'merged'].includes(value)) return 'info'
  if (['pending_confirmation', 'pending_approval', 'waiting_external'].includes(value)) return 'warning'
  if (['open', 'in_progress', 'accepted'].includes(value)) return 'primary'
  return 'info'
}
function priorityTagType(value) {
  const text = String(value || '').toUpperCase()
  if (text.startsWith('P1')) return 'danger'
  if (text.startsWith('P2')) return 'warning'
  return 'info'
}
function sourceLabel(value) {
  if (value === 'incident') return '故障工单'
  if (value === 'service_request') return '服务申请'
  return value || '-'
}
function actionLabel(value) {
  return actionLabels[value] || value || '-'
}
function slaKindLabel(value) {
  if (value === 'response') return '响应时限'
  if (value === 'restore') return '恢复时限'
  if (value === 'fulfillment') return '履约时限'
  return value || '-'
}
function slaStatusLabel(value) {
  const labels = { running: '计时中', paused: '已暂停', completed: '已完成', breached: '已超时', not_configured: '未配置' }
  return labels[value] || value || '-'
}
function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function formatMinutes(seconds) {
  const minutes = Math.round(Number(seconds || 0) / 60)
  if (minutes >= 60) {
    const hours = Math.floor(minutes / 60)
    const rest = minutes % 60
    return `${hours} 小时${rest ? ` ${rest} 分` : ''}`
  }
  return `${minutes} 分钟`
}
function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

async function loadSummary() {
  try {
    const data = await getTicketSummary()
    Object.assign(summary.totals, data?.totals || {})
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载工单统计失败'))
  }
}

async function loadUnified() {
  loading.unified = true
  try {
    const params = { ...unifiedFilters }
    if (!params.search) delete params.search
    if (!params.status) delete params.status
    if (!params.my_todo) delete params.my_todo
    const data = await listUnifiedTickets(params)
    unified.items = data?.items || []
    unified.total = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载统一工单失败'))
  } finally {
    loading.unified = false
  }
}

async function loadIncidents() {
  loading.incidents = true
  try {
    const params = { ...incidentFilters }
    if (!params.search) delete params.search
    if (!params.status) delete params.status
    if (!params.my_todo) delete params.my_todo
    const data = await listIncidentTickets(params)
    incidents.items = data?.items || []
    incidents.total = data?.total || 0
    clearIncidentSelection()
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载故障工单失败'))
  } finally {
    loading.incidents = false
  }
}

async function loadGroups() {
  if (!canManage.value) return
  loading.groups = true
  try {
    const data = await listTicketAssignmentGroups()
    groups.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载责任组失败'))
  } finally {
    loading.groups = false
  }
}

async function loadServices() {
  loading.services = true
  try {
    const params = { ...serviceFilters }
    if (!params.search) delete params.search
    if (!params.status) delete params.status
    if (!params.my_todo) delete params.my_todo
    const data = await listServiceRequests(params)
    serviceRequests.items = data?.items || []
    serviceRequests.total = data?.total || 0
    clearServiceSelection()
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载服务申请失败'))
  } finally {
    loading.services = false
  }
}

function resetUnified() {
  unifiedFilters.page = 1
  loadUnified()
}
function resetIncidents() {
  incidentFilters.page = 1
  loadIncidents()
}
function resetServices() {
  serviceFilters.page = 1
  loadServices()
}
function reloadActive() {
  loadSummary()
  if (activeTab.value === 'unified') loadUnified()
  else if (activeTab.value === 'incidents') loadIncidents()
  else if (activeTab.value === 'services') loadServices()
  else loadGroups()
}
function onTabChange(name) {
  if (name === 'incidents' && !incidents.items.length) loadIncidents()
  if (name === 'services' && !serviceRequests.items.length) loadServices()
  if (name === 'groups' && !groups.value.length) loadGroups()
}

async function openUnifiedRow(row) {
  if (row.source_type === 'incident') {
    await openIncidentDetail(row.source_id)
  } else {
    await openServiceDetail(row.source_id)
  }
}
async function openIncidentRow(row, column, event) {
  if (column?.type === 'selection' || event?.target?.closest?.('.el-checkbox')) return
  await openIncidentDetail(row.id)
}

function onIncidentSelection(rows) {
  selectedIncidents.value = rows
}

function clearIncidentSelection() {
  selectedIncidents.value = []
  incidentTable.value?.clearSelection()
}

function batchResultMessage(payload) {
  const succeeded = Number(payload?.succeeded || 0)
  const failed = Number(payload?.failed || 0)
  if (!failed) {
    ElMessage.success(`批量操作完成，成功 ${succeeded} 张`)
    return
  }
  const failures = (payload?.items || [])
    .filter(item => !item.ok)
    .slice(0, 10)
    .map(item => `${item.id}：${item.message || '操作失败'}`)
    .join('\n')
  const title = payload?.rolled_back
    ? `批量操作失败：整批已回滚，共 ${failed} 张`
    : `批量操作完成：成功 ${succeeded} 张，失败 ${failed} 张`
  ElMessageBox.alert(failures, title, {
    type: failed === succeeded ? 'error' : 'warning',
    confirmButtonText: '知道了',
  })
}

async function runBatchIncident(action, extra = {}) {
  if (!selectedIncidents.value.length) return
  if (action === 'cancel') {
    try {
      await ElMessageBox.confirm(
        `取消选中的 ${selectedIncidents.value.length} 张故障工单？取消后不可恢复。`,
        '批量取消',
        { type: 'warning', confirmButtonText: '取消工单', cancelButtonText: '返回' },
      )
    } catch {
      return
    }
  }
  batchRunning.value = true
  try {
    const payload = await batchIncidentTicketActions({
      ids: selectedIncidents.value.map(row => row.id),
      action,
      rollback_on_failure: batchRollback.value,
      ...extra,
    })
    batchResultMessage(payload)
    clearIncidentSelection()
    await Promise.all([loadSummary(), loadIncidents()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '批量操作失败'))
  } finally {
    batchRunning.value = false
  }
}

function openBatchAssign() {
  batchAssign.groupId = ''
  batchAssign.assigneeId = ''
  batchAssign.visible = true
  if (!groups.value.length) loadGroups()
}

async function saveBatchAssign() {
  if (!batchAssign.groupId && !batchAssign.assigneeId.trim()) {
    ElMessage.warning('请选择责任组或填写处理人 ID')
    return
  }
  batchAssign.saving = true
  try {
    await runBatchIncident('assign', {
      assignment_group_id: batchAssign.groupId,
      assignee_id: batchAssign.assigneeId.trim(),
    })
    batchAssign.visible = false
  } finally {
    batchAssign.saving = false
  }
}

function openServiceRow(row, column, event) {
  if (column?.type === 'selection' || event?.target?.closest?.('.el-checkbox')) return
  openServiceDetail(row.source_id || row.id)
}

function onServiceSelection(rows) {
  selectedServices.value = rows
}

function clearServiceSelection() {
  selectedServices.value = []
  serviceTable.value?.clearSelection()
}

function serviceBatchMessage(payload) {
  const succeeded = Number(payload?.succeeded || 0)
  const failed = Number(payload?.failed || 0)
  if (!failed) {
    ElMessage.success(`批量操作完成，成功 ${succeeded} 个`)
    return
  }
  const failures = (payload?.items || [])
    .filter(item => !item.ok)
    .slice(0, 10)
    .map(item => `${item.id}：${item.message || '操作失败'}`)
    .join('\n')
  const title = payload?.rolled_back
    ? `批量操作失败：整批已回滚，共 ${failed} 个`
    : `批量操作完成：成功 ${succeeded} 个，失败 ${failed} 个`
  ElMessageBox.alert(failures, title, {
    type: failed === succeeded ? 'error' : 'warning',
    confirmButtonText: '知道了',
  })
}

async function runBatchService(action, extra = {}) {
  if (!selectedServices.value.length) return
  if (action === 'cancel') {
    try {
      await ElMessageBox.confirm(
        `取消选中的 ${selectedServices.value.length} 个服务申请？取消后不可恢复。`,
        '批量取消',
        { type: 'warning', confirmButtonText: '取消申请', cancelButtonText: '返回' },
      )
    } catch {
      return
    }
  }
  serviceBatchRunning.value = true
  try {
    const payload = await batchServiceRequestActions({
      ids: selectedServices.value.map(row => row.id),
      action,
      rollback_on_failure: serviceBatchRollback.value,
      ...extra,
    })
    serviceBatchMessage(payload)
    clearServiceSelection()
    await Promise.all([loadSummary(), loadServices()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '批量操作失败'))
  } finally {
    serviceBatchRunning.value = false
  }
}

function openServiceBatchAssign() {
  serviceBatchAssign.groupId = ''
  serviceBatchAssign.assigneeId = ''
  serviceBatchAssign.visible = true
  if (!groups.value.length) loadGroups()
}

async function saveServiceBatchAssign() {
  if (!serviceBatchAssign.groupId && !serviceBatchAssign.assigneeId.trim()) {
    ElMessage.warning('请选择责任组或填写处理人 ID')
    return
  }
  serviceBatchAssign.saving = true
  try {
    await runBatchService('assign', {
      assignment_group_id: serviceBatchAssign.groupId,
      assignee_id: serviceBatchAssign.assigneeId.trim(),
    })
    serviceBatchAssign.visible = false
  } finally {
    serviceBatchAssign.saving = false
  }
}

function serviceExportParams() {
  return {
    status: serviceFilters.status || undefined,
    search: serviceFilters.search || undefined,
    my_todo: serviceFilters.my_todo ? 1 : undefined,
  }
}

async function exportServices() {
  exportingServices.value = true
  try {
    const blob = await exportServiceRequests(serviceExportParams())
    const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, '')
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `netops-service-requests-${stamp}.csv`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
    ElMessage.success('服务申请已开始下载')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    exportingServices.value = false
  }
}

function incidentExportParams() {
  return {
    status: incidentFilters.status || undefined,
    search: incidentFilters.search || undefined,
    my_todo: incidentFilters.my_todo ? 1 : undefined,
  }
}

async function exportIncidents() {
  exportingIncidents.value = true
  try {
    const blob = await exportIncidentTickets(incidentExportParams())
    const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, '')
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `netops-incident-tickets-${stamp}.csv`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
    ElMessage.success('故障工单已开始下载')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    exportingIncidents.value = false
  }
}

async function openIncidentDetail(id) {
  detail.visible = true
  detail.loading = true
  detail.kind = 'incident'
  detail.ticket = null
  detail.events = []
  detail.linkedOrders = []
  try {
    const data = await getIncidentTicket(id)
    detail.ticket = data?.ticket || null
    detail.events = data?.events || []
    detail.linkedOrders = data?.linked_change_orders || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载故障工单详情失败'))
  } finally {
    detail.loading = false
  }
}

async function openServiceDetail(id) {
  detail.visible = true
  detail.loading = true
  detail.kind = 'service_request'
  detail.ticket = null
  detail.events = []
  detail.linkedOrders = []
  try {
    const data = await getServiceRequest(id)
    const request = data?.request || null
    if (request) {
      request.sla = data?.sla || null
    }
    detail.ticket = request
    detail.events = data?.events || []
    detail.linkedOrders = data?.linked_change_orders || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载服务申请详情失败'))
  } finally {
    detail.loading = false
  }
}

function openAction(actionName) {
  actionDialog.action = actionName
  actionDialog.source = detail.kind
  actionDialog.form = {
    assignment_group_id: detail.ticket?.assigned_group_id || detail.ticket?.assignment_group_id || '',
    assignee_id: '',
    target_ticket_id: '',
    summary: '',
    reason: '',
    change_order_number: '',
  }
  actionDialog.visible = true
  if (!groups.value.length && canManage.value) loadGroups()
}

async function submitAction() {
  const form = actionDialog.form
  if (actionDialog.action === 'merge' && !form.target_ticket_id.trim()) {
    ElMessage.warning('请填写目标工单 ID')
    return
  }
  if (actionDialog.action === 'assign' && !form.assignment_group_id && !form.assignee_id.trim()) {
    ElMessage.warning('请选择责任组或填写处理人')
    return
  }
  if (actionDialog.action === 'link_change_order' && !form.change_order_number.trim()) {
    ElMessage.warning('请填写变更单号')
    return
  }
  actionDialog.saving = true
  try {
    const payload = {
      action: actionDialog.action,
      assignment_group_id: form.assignment_group_id || '',
      assignee_id: form.assignee_id || '',
      target_ticket_id: form.target_ticket_id || '',
      reason: form.reason || '',
      summary: form.summary || '',
      change_order_number: form.change_order_number || '',
    }
    if (actionDialog.source === 'incident') {
      await performIncidentTicketAction(detail.ticket.id, payload)
    } else {
      await performServiceRequestAction(detail.ticket.id, payload)
    }
    ElMessage.success('操作已提交')
    actionDialog.visible = false
    await Promise.all([loadSummary(), activeTab.value === 'incidents' ? loadIncidents() : loadUnified()])
    if (actionDialog.source === 'incident') await openIncidentDetail(detail.ticket.id)
    else await openServiceDetail(detail.ticket.id)
  } catch (error) {
    ElMessage.error(errorMessage(error, '提交操作失败'))
  } finally {
    actionDialog.saving = false
  }
}

function openIncidentDialog() {
  incidentDialog.incidentId = ''
  incidentDialog.visible = true
}
async function submitIncidentTicket() {
  const incidentId = incidentDialog.incidentId.trim()
  if (!incidentId) {
    ElMessage.warning('请填写告警 ID')
    return
  }
  incidentDialog.saving = true
  try {
    const payload = await createTicketFromIncident(incidentId)
    ElMessage.success(payload?.created ? '故障工单已创建' : '该告警已有工单')
    incidentDialog.visible = false
    await Promise.all([loadSummary(), loadIncidents(), loadUnified()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建故障工单失败'))
  } finally {
    incidentDialog.saving = false
  }
}

function openGroupDialog(row = null) {
  groupDialog.form = { id: row?.id || '', name: row?.name || '', description: row?.description || '' }
  groupDialog.visible = true
}
async function submitGroup() {
  const form = groupDialog.form
  if (!form.name.trim()) {
    ElMessage.warning('请填写责任组名称')
    return
  }
  groupDialog.saving = true
  try {
    if (form.id) {
      await updateTicketAssignmentGroup(form.id, { name: form.name.trim(), description: form.description })
    } else {
      await createTicketAssignmentGroup({ name: form.name.trim(), description: form.description })
    }
    ElMessage.success('责任组已保存')
    groupDialog.visible = false
    await loadGroups()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存责任组失败'))
  } finally {
    groupDialog.saving = false
  }
}
async function removeGroup(row) {
  try {
    await ElMessageBox.confirm(`确认删除责任组「${row.name}」？`, '删除责任组', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteTicketAssignmentGroup(row.id)
    ElMessage.success('责任组已删除')
    await loadGroups()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除责任组失败'))
  }
}

async function openMembers(row) {
  membersDialog.group = row
  membersDialog.userId = ''
  membersDialog.userOptions = []
  membersDialog.visible = true
  await Promise.all([loadMembers(), searchUsers('')])
}
async function searchUsers(keyword) {
  membersDialog.searching = true
  try {
    const data = await searchTicketUsers({ q: String(keyword || '').trim() })
    membersDialog.userOptions = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    membersDialog.userOptions = []
  } finally {
    membersDialog.searching = false
  }
}
async function loadMembers() {
  if (!membersDialog.group) return
  membersDialog.loading = true
  try {
    const data = await listTicketGroupMembers(membersDialog.group.id)
    membersDialog.items = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载成员失败'))
  } finally {
    membersDialog.loading = false
  }
}
async function addMember() {
  const userId = String(membersDialog.userId || '').trim()
  if (!userId) {
    ElMessage.warning('请选择成员')
    return
  }
  membersDialog.saving = true
  try {
    await addTicketGroupMember(membersDialog.group.id, { user_id: userId })
    ElMessage.success('成员已添加')
    membersDialog.userId = ''
    await loadMembers()
    await loadGroups()
  } catch (error) {
    ElMessage.error(errorMessage(error, '添加成员失败'))
  } finally {
    membersDialog.saving = false
  }
}
async function removeMember(row) {
  try {
    await removeTicketGroupMember(membersDialog.group.id, row.user_id)
    ElMessage.success('成员已移除')
    await loadMembers()
    await loadGroups()
  } catch (error) {
    ElMessage.error(errorMessage(error, '移除成员失败'))
  }
}

onMounted(() => {
  loadSummary()
  loadUnified()
})
</script>

<style scoped>
.netops-ticket-body {
  margin: 0 0 8px;
  color: var(--el-text-color-regular);
  white-space: pre-wrap;
}
.netops-ticket-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.netops-ticket-event-actor {
  margin-left: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.netops-muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.netops-form-hint {
  margin-top: 6px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>