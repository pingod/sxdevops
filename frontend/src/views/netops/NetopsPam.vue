<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Lock /></el-icon></span>
          <h2>会话审计</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ sessions.total }}</div>
        <div class="stat-label">受控会话</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ pageActive }}</div>
        <div class="stat-label">活跃会话</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ pageRisky }}</div>
        <div class="stat-label">本页风险会话</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ pendingRequests }}</div>
        <div class="stat-label">待审批申请</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">受控访问与审计</span>
          <span class="toolbar-desc">提供受控终端与远程桌面、会话审计、命令流水、录像下载与访问审批。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.sessions || loading.requests" @click="reloadActive">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="activeTab === 'sessions' && canRequest" type="primary" @click="openLaunchDialog">发起会话</el-button>
          <el-button v-if="activeTab === 'sessions'" :loading="exporting" @click="exportSessions">导出 CSV</el-button>
          <el-button v-if="activeTab === 'sessions' && canOperate" @click="openBehaviorRisk">行为风险</el-button>
          <el-button v-if="activeTab === 'approvals' && canRequest" type="primary" @click="openApprovalRequest()">申请审批</el-button>
          <el-button v-if="activeTab === 'deferred' && canOperate" type="primary" @click="openDeferredAction()">登记延迟动作</el-button>
          <el-button v-if="activeTab === 'requests' && canRequest" type="primary" @click="openRequestDialog">申请访问</el-button>
          <el-button v-if="activeTab === 'jit' && canOperate" type="primary" @click="openJitDialog">新建授权</el-button>
        </div>
      </div>

      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane label="会话审计" name="sessions">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="sessionFilters.search" clearable placeholder="搜索资产 / IP / 申请人" style="width: 240px" @keyup.enter="resetSessions" />
              <el-select v-model="sessionFilters.status" clearable placeholder="状态" style="width: 140px">
                <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-select v-model="sessionFilters.access_level" clearable placeholder="访问级别" style="width: 140px">
                <el-option label="普通" value="normal" />
                <el-option label="管理员" value="admin" />
              </el-select>
              <el-select v-model="sessionFilters.connect_method" clearable placeholder="接入方式" style="width: 140px">
                <el-option label="Web" value="web" />
                <el-option label="本地" value="local" />
              </el-select>
              <el-select v-model="sessionFilters.risk_level" clearable placeholder="风险" style="width: 120px">
                <el-option label="有风险" value="risky" />
                <el-option label="安全" value="safe" />
              </el-select>
              <el-button type="primary" @click="resetSessions">查询</el-button>
            </div>
          </div>
          <el-table v-loading="loading.sessions" :data="sessions.items" stripe @row-click="openSession">
            <el-table-column label="会话" min-width="230">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.asset_hostname || row.target_hostname || row.id }}</span>
                  <span class="netops-device-sub">{{ row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="目标" min-width="160">
              <template #default="{ row }">
                <span>{{ row.target_ip || '-' }}{{ row.target_port ? `:${row.target_port}` : '' }}</span>
                <span class="netops-device-sub">{{ row.login_username || '' }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="requester_username" label="申请人" min-width="120" />
            <el-table-column label="访问级别" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.access_level === 'admin' ? 'warning' : 'info'">{{ row.access_level === 'admin' ? '管理员' : '普通' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTagType(row.status)">{{ sessionStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="风险" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="riskTagType(row.risk_level)">{{ riskLabel(row.risk_level) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="command_count" label="命令数" width="90" />
            <el-table-column label="开始时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.connected_at || row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="220" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openSession(row)">详情</el-button>
                <el-button v-if="row.recording_available" link type="primary" size="small" @click.stop="openReplay(row)">回放</el-button>
                <el-button v-if="canOperate && ['active', 'connecting'].includes(row.status)" link type="danger" size="small" @click.stop="killSession(row)">强制关闭</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无受控会话" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="sessionFilters.page" v-model:page-size="sessionFilters.page_size" :total="sessions.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadSessions" @size-change="resetSessions" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="行为风险台账" name="behavior">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="behaviorFlagFilters.search" clearable placeholder="搜索用户 / 会话 / 标记" style="width: 240px" @keyup.enter="resetBehaviorFlags" />
              <el-select v-model="behaviorFlagFilters.state" clearable placeholder="状态" style="width: 130px" @change="resetBehaviorFlags">
                <el-option label="待复核" value="open" />
                <el-option label="仅提示" value="informational" />
                <el-option label="已复核" value="reviewed" />
                <el-option label="已关闭" value="closed" />
              </el-select>
              <el-select v-model="behaviorFlagFilters.risk_level" clearable placeholder="风险等级" style="width: 130px" @change="resetBehaviorFlags">
                <el-option v-for="level in ['L4', 'L3', 'L2', 'L1']" :key="level" :label="level" :value="level" />
              </el-select>
              <el-button type="primary" @click="resetBehaviorFlags">查询</el-button>
            </div>
          </div>
          <el-table v-loading="loading.behavior" :data="behaviorFlags.items" stripe>
            <el-table-column label="风险" width="150">
              <template #default="{ row }">
                <el-tag size="small" :type="behaviorFlagLevelType(row.risk_level)">{{ row.risk_level }}</el-tag>
                <span class="netops-device-sub">{{ row.risk_score }} 分</span>
              </template>
            </el-table-column>
            <el-table-column prop="user_id" label="用户" min-width="120" />
            <el-table-column label="会话" min-width="150">
              <template #default="{ row }">
                {{ row.session_id || '-' }}
                <span class="netops-device-sub">{{ row.id }}</span>
              </template>
            </el-table-column>
            <el-table-column label="信号" min-width="220">
              <template #default="{ row }">
                <el-tag v-for="key in Object.keys(row.signals || {})" :key="key" size="small" effect="plain" style="margin-right: 6px">{{ behaviorSignalLabels[key] || key }}</el-tag>
                <span v-if="!Object.keys(row.signals || {}).length" class="netops-device-sub">-</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.state === 'reviewed' ? 'success' : row.state === 'open' ? 'danger' : 'info'">{{ behaviorFlagStateLabel(row.state) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="创建时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="复核" min-width="160">
              <template #default="{ row }">
                <span v-if="row.reviewed_at" class="netops-device-sub">{{ row.reviewed_by }} · {{ formatTime(row.reviewed_at) }}</span>
                <span v-else class="netops-device-sub">-</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="100" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canOperate && ['open', 'informational'].includes(row.state)" link type="primary" size="small" @click="reviewBehaviorFlag(row)">复核</el-button>
                <span v-else class="netops-device-sub">-</span>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无行为风险记录" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="behaviorFlagFilters.page" v-model:page-size="behaviorFlagFilters.page_size" :total="behaviorFlags.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadBehaviorFlags" @size-change="resetBehaviorFlags" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="命令审批" name="approvals">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="approvalFilters.state" placeholder="状态" style="width: 140px" @change="resetApprovals">
                <el-option label="待审批" value="pending" />
                <el-option label="已通过" value="approved" />
                <el-option label="已拒绝" value="denied" />
                <el-option label="已过期" value="expired" />
                <el-option label="全部" value="" />
              </el-select>
              <el-switch v-model="approvalFilters.mine" active-text="仅本人申请" @change="resetApprovals" />
              <el-button :loading="loading.approvals" @click="loadApprovals">
                <el-icon><RefreshRight /></el-icon>
                刷新
              </el-button>
            </div>
          </div>
          <el-table v-loading="loading.approvals" :data="approvals.items" stripe>
            <el-table-column label="审批单" min-width="190">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.id }}</span>
                  <span class="netops-device-sub">会话 {{ row.session_id || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="command_event_id" label="命令事件" min-width="150" />
            <el-table-column prop="requester_id" label="申请人" width="130" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="approvalStateType(row.state)">{{ approvalStateLabel(row.state) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="有效期" min-width="170">
              <template #default="{ row }">{{ formatTime(row.expires_at) }}</template>
            </el-table-column>
            <el-table-column label="决定" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-sub">{{ row.approver_id || '未决定' }}{{ row.mfa_verified ? ' · 已校验 MFA' : '' }}</span>
                  <span class="netops-device-sub">{{ row.decision_note || formatTime(row.decided_at) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <div v-if="row.state === 'pending' && canOperate">
                  <el-button link type="primary" @click="openApprovalDecision(row, true)">通过</el-button>
                  <el-button link type="danger" @click="openApprovalDecision(row, false)">拒绝</el-button>
                </div>
                <span v-else class="netops-device-sub">-</span>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无命令审批记录" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="approvalFilters.page" v-model:page-size="approvalFilters.page_size" :total="approvals.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadApprovals" @size-change="resetApprovals" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="延迟动作" name="deferred">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="deferredFilters.state" clearable placeholder="状态" style="width: 140px" @change="resetDeferredActions">
                <el-option label="已登记" value="scheduled" />
                <el-option label="已执行" value="executed" />
                <el-option label="已取消" value="cancelled" />
                <el-option label="已过期" value="expired" />
              </el-select>
              <el-switch v-model="deferredFilters.mine" active-text="仅本人登记" @change="resetDeferredActions" />
              <el-button :loading="loading.deferred" @click="loadDeferredActions">
                <el-icon><RefreshRight /></el-icon>
                刷新
              </el-button>
            </div>
          </div>
          <el-table v-loading="loading.deferred" :data="deferredActions.items" stripe>
            <el-table-column label="动作" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.action_code }}</span>
                  <span class="netops-device-sub">会话 {{ row.session_id || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="计划执行" width="180">
              <template #default="{ row }">{{ formatTime(row.execute_at) }}</template>
            </el-table-column>
            <el-table-column label="风险等级" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="deferredRiskType(row.risk_level)">{{ row.risk_level }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="deferredStateType(row.state)">{{ deferredStateLabel(row.state) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="reason" label="原因" min-width="200" show-overflow-tooltip />
            <el-table-column prop="created_by" label="登记人" width="130" />
            <el-table-column label="登记时间" width="180">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
          </el-table>
          <div class="table-pagination">
            <el-pagination v-model:current-page="deferredFilters.page" v-model:page-size="deferredFilters.page_size" :total="deferredActions.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadDeferredActions" @size-change="resetDeferredActions" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="访问申请" name="requests">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="requestFilters.status" clearable placeholder="状态" style="width: 140px">
                <el-option label="待审批" value="pending" />
                <el-option label="已通过" value="approved" />
                <el-option label="已驳回" value="rejected" />
                <el-option label="已过期" value="expired" />
              </el-select>
              <el-button type="primary" @click="loadRequests">查询</el-button>
            </div>
          </div>
          <el-table v-loading="loading.requests" :data="requests.items" stripe>
            <el-table-column label="申请" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.requester_username || '-' }}</span>
                  <span class="netops-device-sub">{{ row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="资产" min-width="180">
              <template #default="{ row }">
                <span>{{ row.asset_id || '-' }}</span>
                <span class="netops-device-sub">{{ row.reason || '' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="访问级别" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.access_level === 'admin' ? 'warning' : 'info'">{{ row.access_level === 'admin' ? '管理员' : '普通' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="requestStatusTag(row.status)">{{ requestStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="审批" min-width="150">
              <template #default="{ row }">
                <span>{{ row.reviewer_username || '-' }}</span>
                <span class="netops-device-sub">{{ row.review_comment || '' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="有效期至" min-width="160">
              <template #default="{ row }">{{ formatTime(row.expires_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canOperate" label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <template v-if="row.status === 'pending'">
                  <el-button link type="primary" size="small" @click="openReview(row, 'approve')">通过</el-button>
                  <el-button link type="danger" size="small" @click="openReview(row, 'reject')">驳回</el-button>
                </template>
                <span v-else class="netops-device-sub">已处理</span>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无访问申请" :image-size="80" /></template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="JIT 授权" name="jit">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="jitFilters.state" clearable placeholder="状态" style="width: 140px">
                <el-option label="生效中" value="active" />
                <el-option label="已吊销" value="revoked" />
              </el-select>
              <el-input v-model="jitFilters.subject" clearable placeholder="按被授权账号搜索" style="width: 220px" @keyup.enter="loadJitGrants" />
              <el-button type="primary" @click="loadJitGrants">查询</el-button>
            </div>
          </div>
          <el-table v-loading="loading.jit" :data="jitGrants.items" stripe>
            <el-table-column label="被授权账号" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.subject_user_id || '-' }}</span>
                  <span class="netops-device-sub">{{ row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="允许动作" min-width="200">
              <template #default="{ row }">
                <span>{{ (row.allowed_actions || []).join(', ') || '-' }}</span>
                <span v-if="row.denied_actions?.length" class="netops-device-sub">禁止：{{ row.denied_actions.join(', ') }}</span>
              </template>
            </el-table-column>
            <el-table-column label="作用域" min-width="160">
              <template #default="{ row }">{{ scopeText(row.scope) }}</template>
            </el-table-column>
            <el-table-column label="有效期" min-width="230">
              <template #default="{ row }">
                <span>{{ formatTime(row.starts_at) }}</span>
                <span class="netops-device-sub">至 {{ formatTime(row.ends_at) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="130">
              <template #default="{ row }">
                <el-tag size="small" :type="jitStateTag(row)">{{ jitStateLabel(row) }}</el-tag>
                <el-tag v-if="row.break_glass" size="small" type="danger" effect="plain" style="margin-left: 6px">BG</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="创建人" width="130">
              <template #default="{ row }">{{ row.created_by || '-' }}</template>
            </el-table-column>
            <el-table-column v-if="canOperate" label="操作" width="240" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openJitCheck(row)">校验</el-button>
                <el-button v-if="row.break_glass" link type="warning" size="small" @click="openBreakGlassReview(row)">复核</el-button>
                <el-button v-if="row.state === 'active' && !row.expired" link type="danger" size="small" @click="revokeJit(row)">吊销</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无 JIT 授权" :image-size="80" /></template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="批量操作" name="batch">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="batchFilters.state" clearable placeholder="状态" style="width: 160px">
                <el-option label="待审批" value="pending_approval" />
                <el-option label="已审批" value="approved" />
                <el-option label="执行中" value="running" />
                <el-option label="已完成" value="completed" />
                <el-option label="已停止" value="stopped" />
              </el-select>
              <el-button type="primary" @click="loadBatchOperations">查询</el-button>
              <el-button v-if="canOperate" type="primary" plain @click="openBatchDialog">登记批量操作</el-button>
            </div>
          </div>
          <el-table v-loading="loading.batch" :data="batchOperations.items" stripe>
            <el-table-column label="操作" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.id }}</span>
                  <span class="netops-device-sub">{{ row.created_by || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="target_count" label="目标数" width="90" />
            <el-table-column label="爆炸半径" width="130">
              <template #default="{ row }">
                <el-tag size="small" :type="riskCodeTag(row.command_risk_level)">{{ row.command_risk_level || '-' }}</el-tag>
                <span class="netops-device-sub">评分 {{ row.blast_radius?.risk_score ?? '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="进度" min-width="150">
              <template #default="{ row }">完成 {{ row.completed_count || 0 }} / 失败 {{ row.failed_count || 0 }}</template>
            </el-table-column>
            <el-table-column label="状态" width="130">
              <template #default="{ row }">
                <el-tag size="small" :type="batchStateTag(row.state)">{{ batchStateLabel(row.state) }}</el-tag>
                <span v-if="row.stopped_reason" class="netops-device-sub">{{ row.stopped_reason }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="concurrency" label="并发" width="80" />
            <el-table-column label="创建时间" min-width="170">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canOperate" label="操作" width="120" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openBatchProgress(row)">更新进度</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无批量操作登记" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="batchFilters.page" v-model:page-size="batchFilters.page_size" :total="batchOperations.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadBatchOperations" @size-change="resetBatchOperations" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="TACACS 对账" name="tacacs">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="tacacsFilters.matched" clearable placeholder="对账结果" style="width: 140px">
                <el-option label="一致" value="matched" />
                <el-option label="不一致" value="mismatch" />
              </el-select>
              <el-input v-model="tacacsFilters.session_id" clearable placeholder="会话 ID" style="width: 220px" />
              <el-button type="primary" @click="loadTacacs">查询</el-button>
              <el-button v-if="canOperate" type="primary" plain @click="openTacacsDialog">手动对账</el-button>
              <el-button v-if="canOperate" :loading="tacacsCollecting" @click="collectTacacs">自动采集</el-button>
              <el-button @click="openTacacsRecords">采集记录</el-button>
              <span class="netops-device-sub">
                {{ tacacsCollector.configured ? `采集源 ${tacacsCollector.source}` : '未配置 TACACS 记账日志' }}
                · 不一致 {{ tacacs.mismatched }} 条
              </span>
            </div>
          </div>
          <el-table v-loading="loading.tacacs" :data="tacacs.items" stripe>
            <el-table-column label="对账记录" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.id }}</span>
                  <span class="netops-device-sub">{{ row.session_id || '未关联会话' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="nexora_action" label="平台动作" min-width="150" />
            <el-table-column prop="external_action" label="外部审计动作" min-width="150" />
            <el-table-column label="结果" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.matched ? 'success' : 'danger'">{{ row.matched ? '一致' : '不一致' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="时间" min-width="170">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无 TACACS 对账记录" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="tacacsFilters.page" v-model:page-size="tacacsFilters.page_size" :total="tacacs.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadTacacs" @size-change="resetTacacs" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="变更事务" name="changes">
          <PamChangeTransactions v-if="activeTab === 'changes'" />
        </el-tab-pane>

        <el-tab-pane label="Windows 资产" name="windows">
          <PamWindowsAssets v-if="activeTab === 'windows'" />
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="detail.visible" :title="`会话详情 · ${detail.session?.asset_hostname || detail.session?.id || ''}`" size="64%">
      <div v-loading="detail.loading">
        <template v-if="detail.session">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="会话 ID">{{ detail.session.id }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag size="small" :type="statusTagType(detail.session.status)">{{ sessionStatusLabel(detail.session.status) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="风险">
              <el-tag size="small" :type="riskTagType(detail.session.risk_level)">{{ riskLabel(detail.session.risk_level) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="申请人">{{ detail.session.requester_username || '-' }}</el-descriptions-item>
            <el-descriptions-item label="登录账号">{{ detail.session.login_username || '-' }}</el-descriptions-item>
            <el-descriptions-item label="接入方式">{{ detail.session.connect_method || '-' }}</el-descriptions-item>
            <el-descriptions-item label="目标">{{ detail.session.target_ip || '-' }}{{ detail.session.target_port ? `:${detail.session.target_port}` : '' }}</el-descriptions-item>
            <el-descriptions-item label="开始时间">{{ formatTime(detail.session.connected_at) }}</el-descriptions-item>
            <el-descriptions-item label="结束时间">{{ formatTime(detail.session.closed_at) }}</el-descriptions-item>
            <el-descriptions-item label="时长">{{ formatDuration(detail.session.duration_seconds) }}</el-descriptions-item>
            <el-descriptions-item label="命令数">{{ detail.session.command_count || 0 }}</el-descriptions-item>
            <el-descriptions-item label="关闭原因">{{ detail.session.close_reason || '-' }}</el-descriptions-item>
          </el-descriptions>

          <div class="netops-drawer-section-title">
            <span>
              录像
              <el-button
                v-if="detail.session.recording_available"
                link
                type="primary"
                size="small"
                :loading="recordingLoading"
                @click="downloadRecording"
              >下载录像</el-button>
            </span>
            <span class="netops-device-sub">终端会话为 asciicast，远程桌面按录制格式下载</span>
          </div>
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="录像状态">{{ detail.session.recording_status || '-' }}</el-descriptions-item>
            <el-descriptions-item label="存储状态">{{ detail.session.storage_status || '-' }}</el-descriptions-item>
            <el-descriptions-item label="存储后端">{{ detail.session.storage_backend || '-' }}</el-descriptions-item>
            <el-descriptions-item label="大小">{{ formatSize(detail.session.object_size) }}</el-descriptions-item>
            <el-descriptions-item label="可回放">{{ detail.session.recording_available ? '是' : '否' }}</el-descriptions-item>
            <el-descriptions-item label="风险摘要">{{ detail.session.risk_summary || '-' }}</el-descriptions-item>
          </el-descriptions>

          <div class="netops-drawer-section-title">实时干预与文件</div>
          <div class="pam-detail-actions">
            <el-button size="small" @click="openReplay(detail.session)">浏览器回放</el-button>
            <el-button size="small" @click="openFiles">文件传输</el-button>
            <el-button v-if="canOperate" size="small" @click="openExternalEvent">外发审计</el-button>
            <template v-if="canOperate && isDetailActive">
              <el-button size="small" type="warning" @click="openTakeover">实时接管</el-button>
              <el-button size="small" @click="openIntervene('notify')">发送消息</el-button>
              <el-button size="small" @click="openIntervene('pause')">暂停输入</el-button>
              <el-button size="small" @click="openIntervene('resume')">恢复输入</el-button>
              <el-button size="small" type="danger" @click="openIntervene('terminate')">终止会话</el-button>
            </template>
          </div>
          <el-timeline v-if="detail.interventions.length">
            <el-timeline-item
              v-for="item in detail.interventions"
              :key="item.id"
              :timestamp="formatTime(item.created_at)"
              :type="interventionTag(item.action)"
            >
              <span>{{ interventionLabel(item.action) }}</span>
              <span class="netops-device-sub">{{ item.actor_id }} {{ item.reason }}</span>
            </el-timeline-item>
          </el-timeline>
          <el-empty v-else description="暂无干预记录" :image-size="60" />

          <div class="netops-drawer-section-title">
            <span>操作摘要</span>
            <span class="netops-device-sub">由命令流水确定性聚合，不调用外部模型</span>
          </div>
          <template v-if="detail.summary">
            <div class="pam-risk-summary">
              <el-tag size="small" type="info">命令 {{ detail.summary.command_count }}</el-tag>
              <el-tag size="small">配置变更 {{ detail.summary.configuration_command_count }}</el-tag>
              <el-tag size="small" type="danger">高风险 {{ detail.summary.high_risk_count }}</el-tag>
              <el-tag size="small" type="warning">阻断 {{ detail.summary.blocked_count }}</el-tag>
              <el-tag size="small" :type="detail.summary.final_verification === 'PASS' ? 'success' : 'warning'">
                核验 {{ detail.summary.final_verification }}
              </el-tag>
              <span class="netops-device-sub">生成于 {{ formatTime(detail.summary.generated_at) }}</span>
            </div>
            <el-table v-if="summaryActions.length" :data="summaryActions" size="small" stripe max-height="220">
              <el-table-column prop="action" label="动作" min-width="180" />
              <el-table-column prop="count" label="命令数" width="100" />
            </el-table>
            <el-empty v-else description="暂无按动作统计" :image-size="50" />
          </template>
          <el-empty v-else description="暂无操作摘要" :image-size="60" />

          <div class="netops-drawer-section-title">命令流水</div>
          <el-timeline v-if="detail.commands.length">
            <el-timeline-item
              v-for="(command, index) in detail.commands"
              :key="index"
              :timestamp="`+${formatOffset(command.time)}`"
              :type="command.risk_level >= 2 ? 'danger' : command.risk_level === 1 ? 'warning' : 'primary'"
            >
              <span class="netops-pam-command">{{ command.text }}</span>
              <span class="netops-device-sub">{{ command.execution_status || '' }}</span>
              <el-button
                v-if="command.policy_decision === 'CONFIRM' && canRequest"
                link
                type="primary"
                @click="openApprovalRequest({ id: command.id, session_id: detail.session?.id })"
              >
                申请审批
              </el-button>
              <el-button
                v-if="command.policy_decision === 'CONFIRM' && canOperate"
                link
                type="warning"
                @click="openDeferredAction({ id: command.id, session_id: detail.session?.id, text: command.text })"
              >
                延迟执行
              </el-button>
            </el-timeline-item>
          </el-timeline>
          <el-empty v-else description="暂无结构化命令流水" :image-size="60" />

          <div class="netops-drawer-section-title">
            <span>结构化命令事件</span>
            <span class="netops-device-sub">规范化动作、风险维度与确认状态，不展示原始击键</span>
          </div>
          <el-table
            v-loading="commandEvents.loading"
            :data="commandEvents.items"
            size="small"
            stripe
            max-height="320"
          >
            <el-table-column prop="command_index" label="序号" width="70" />
            <el-table-column prop="command_safe" label="命令" min-width="220" show-overflow-tooltip />
            <el-table-column prop="canonical_action" label="规范化动作" width="150" show-overflow-tooltip />
            <el-table-column prop="vendor_platform" label="平台" width="120" />
            <el-table-column prop="cli_mode" label="CLI 模式" width="100" />
            <el-table-column label="风险" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="riskTagType(row.risk_level)">{{ riskLabel(row.risk_level) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="policy_decision" label="策略" width="100" />
            <el-table-column label="需确认" width="90">
              <template #default="{ row }">{{ row.confirmation_required ? '是' : '否' }}</template>
            </el-table-column>
            <el-table-column prop="accepted_state" label="接受状态" width="110" />
            <el-table-column prop="execution_status" label="执行状态" width="110" />
            <el-table-column label="时间" width="170">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="80" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openCommandRisk(row)">解释</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-pagination
            v-if="commandEvents.total > commandEvents.limit"
            small
            layout="total, prev, pager, next"
            :total="commandEvents.total"
            :page-size="commandEvents.limit"
            :current-page="commandEventPage"
            @current-change="changeCommandEventPage"
          />
          <el-empty
            v-if="!commandEvents.items.length && !commandEvents.loading"
            description="暂无结构化命令事件"
            :image-size="50"
          />

          <div class="netops-drawer-section-title">
            <span>命令风险与行为分析</span>
            <span class="netops-device-sub">按风险等级、策略判定与重复模式解释</span>
          </div>
          <template v-if="detail.risk">
            <div class="pam-risk-summary">
              <el-tag size="small" type="info">命令 {{ detail.risk.summary.total }}</el-tag>
              <el-tag size="small" type="danger">高风险 {{ detail.risk.summary.risky }}</el-tag>
              <el-tag size="small" type="warning">阻断 {{ detail.risk.summary.blocked }}</el-tag>
              <el-tag size="small" type="warning">待确认 {{ detail.risk.summary.pending_confirmation }}</el-tag>
              <span class="netops-device-sub">
                高风险占比 {{ Math.round((detail.risk.summary.risky_ratio || 0) * 100) }}%
              </span>
            </div>
            <el-alert
              v-for="finding in detail.risk.findings"
              :key="finding.kind"
              :type="findingAlertType(finding.severity)"
              :closable="false"
              show-icon
              :title="finding.title"
              style="margin-bottom: 8px"
            >
              <div>{{ finding.detail }}</div>
              <div v-if="finding.command_samples.length" class="netops-device-sub">
                示例：{{ finding.command_samples.join('；') }}
              </div>
            </el-alert>
            <el-table v-if="riskyCommands.length" :data="riskyCommands" size="small" stripe max-height="260">
              <el-table-column prop="index" label="#" width="55" />
              <el-table-column prop="text" label="命令" min-width="220" show-overflow-tooltip />
              <el-table-column prop="action_label" label="动作" width="110" />
              <el-table-column label="风险" width="80">
                <template #default="{ row }">
                  <el-tag size="small" :type="riskBandType(row.level)">{{ riskBandLabel(row.level) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="policy_decision" label="策略" width="90" />
              <el-table-column prop="explanation" label="解释" min-width="280" />
            </el-table>
            <el-empty v-else description="未发现高风险命令" :image-size="60" />
          </template>
          <el-empty v-else description="暂无风险分析" :image-size="60" />
        </template>
        <el-empty v-else description="未加载到会话详情" :image-size="70" />
      </div>
    </el-drawer>

    <el-dialog v-model="externalEvent.visible" title="外发审计事件" width="560px">
      <el-form label-width="110px">
        <el-form-item label="目标类型">
          <el-select v-model="externalEvent.destination_type" style="width: 100%">
            <el-option v-for="item in externalDestinations" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="事件类型">
          <el-input v-model="externalEvent.event_type" maxlength="100" placeholder="pam.audit" />
        </el-form-item>
        <el-form-item label="载荷 JSON">
          <el-input v-model="externalEvent.payload" type="textarea" :rows="6" placeholder='{"action": "copy"}' />
        </el-form-item>
      </el-form>
      <div class="workbench-inline-tip">
        原始命令、原始输出与密码类字段会在引擎侧剔除，只排队脱敏后的字段名与值。
      </div>
      <el-descriptions v-if="externalEvent.result" :column="3" border size="small" style="margin-top: 12px">
        <el-descriptions-item label="排队 ID">{{ externalEvent.result.id }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ externalEvent.result.state }}</el-descriptions-item>
        <el-descriptions-item label="字段">{{ (externalEvent.result.metadata_keys || []).join('、') || '-' }}</el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button @click="externalEvent.visible = false">关闭</el-button>
        <el-button type="primary" :loading="externalEvent.saving" @click="submitExternalEvent">提交</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="behaviorRisk.visible" title="行为风险识别" width="640px">
      <el-form label-width="120px">
        <el-form-item label="会话 ID">
          <el-input v-model="behaviorRisk.session_id" maxlength="128" clearable placeholder="可选，关联受控会话" />
        </el-form-item>
        <el-form-item label="并发会话数">
          <el-input-number v-model="behaviorRisk.metrics.concurrent_sessions" :min="0" :max="1000" />
        </el-form-item>
        <el-form-item label="非工作时间">
          <el-switch v-model="behaviorRisk.metrics.off_hours" />
        </el-form-item>
        <el-form-item label="被阻断命令数">
          <el-input-number v-model="behaviorRisk.metrics.blocked_commands" :min="0" :max="10000" />
        </el-form-item>
        <el-form-item label="关键资产">
          <el-switch v-model="behaviorRisk.metrics.critical_asset" />
        </el-form-item>
        <el-form-item label="下载次数">
          <el-input-number v-model="behaviorRisk.metrics.downloads" :min="0" :max="10000" />
        </el-form-item>
        <el-form-item label="写操作命令数">
          <el-input-number v-model="behaviorRisk.metrics.write_commands" :min="0" :max="100000" />
        </el-form-item>
      </el-form>
      <el-descriptions v-if="behaviorRisk.result" :column="2" border size="small">
        <el-descriptions-item label="风险等级">
          <el-tag size="small" :type="behaviorLevelType">{{ behaviorRisk.result.risk_level }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="风险分值">{{ behaviorRisk.result.risk_score }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          {{ behaviorRisk.result.state === 'open' ? '已立案' : '仅提示' }}
        </el-descriptions-item>
        <el-descriptions-item label="命中信号">
          <span v-if="!behaviorSignals.length">-</span>
          <el-tag
            v-for="item in behaviorSignals"
            :key="item.key"
            size="small"
            effect="plain"
            style="margin-right: 6px"
          >
            {{ item.label }}
          </el-tag>
        </el-descriptions-item>
      </el-descriptions>
      <div class="workbench-inline-tip">
        分值达到 30 分会在 PAM 行为风险台账中立案，低于阈值只返回提示结果。
      </div>
      <template #footer>
        <el-button @click="behaviorRisk.visible = false">关闭</el-button>
        <el-button type="primary" :loading="behaviorRisk.saving" @click="submitBehaviorRisk">识别</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="approvalDialog.visible" title="申请命令审批" width="560px">
      <el-form label-width="110px">
        <el-form-item label="会话 ID">
          <el-input v-model="approvalDialog.form.session_id" maxlength="128" placeholder="受控会话 ID" />
        </el-form-item>
        <el-form-item label="命令事件 ID">
          <el-input v-model="approvalDialog.form.command_event_id" maxlength="128" placeholder="仅 CONFIRM 命令可申请" />
        </el-form-item>
        <el-form-item label="申请原因">
          <el-input v-model="approvalDialog.form.reason" type="textarea" :rows="3" maxlength="500" placeholder="说明执行目的与影响范围" />
        </el-form-item>
        <el-form-item label="有效期">
          <el-input-number v-model="approvalDialog.form.ttl_seconds" :min="60" :max="86400" :step="60" />
          <span class="netops-form-hint">秒（60–86400）</span>
        </el-form-item>
      </el-form>
      <div class="workbench-inline-tip">
        审批单须由另一名已完成 MFA 校验的账号通过；申请人不能审批自己的命令。
      </div>
      <template #footer>
        <el-button @click="approvalDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="approvalDialog.saving" @click="submitApprovalRequest">提交</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="approvalDecision.visible" :title="approvalDecision.approved ? '通过命令审批' : '拒绝命令审批'" width="480px">
      <el-form label-width="100px">
        <el-form-item label="审批单">{{ approvalDecision.row?.id }}</el-form-item>
        <el-form-item label="会话">{{ approvalDecision.row?.session_id || '-' }}</el-form-item>
        <el-form-item label="命令事件">{{ approvalDecision.row?.command_event_id || '-' }}</el-form-item>
        <el-form-item v-if="approvalDecision.approved" label="MFA 校验">
          <el-switch v-model="approvalDecision.mfa_verified" active-text="已完成" />
        </el-form-item>
        <el-form-item label="审批意见">
          <el-input v-model="approvalDecision.note" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="approvalDecision.visible = false">取消</el-button>
        <el-button
          :type="approvalDecision.approved ? 'primary' : 'danger'"
          :loading="approvalDecision.saving"
          @click="submitApprovalDecision"
        >
          {{ approvalDecision.approved ? '通过' : '拒绝' }}
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="deferredDialog.visible" title="登记延迟动作" width="560px">
      <el-form label-width="110px">
        <el-form-item label="受控会话">
          <el-input v-model="deferredDialog.form.session_id" maxlength="128" placeholder="来源会话 ID（可留空）" />
        </el-form-item>
        <el-form-item label="命令事件">
          <el-input v-model="deferredDialog.form.command_event_id" maxlength="128" placeholder="来源命令事件 ID（可留空）" />
        </el-form-item>
        <el-form-item label="动作内容">
          <el-input v-model="deferredDialog.form.action_code" maxlength="120" placeholder="计划稍后执行的动作，例如 show running-config" />
        </el-form-item>
        <el-form-item label="计划执行">
          <el-date-picker v-model="deferredDialog.form.execute_at" type="datetime" placeholder="必须晚于当前时间" style="width: 100%" />
        </el-form-item>
        <el-form-item label="风险等级">
          <el-select v-model="deferredDialog.form.risk_level" style="width: 160px">
            <el-option v-for="level in ['L1', 'L2', 'L3', 'L4', 'L5']" :key="level" :label="level" :value="level" />
          </el-select>
        </el-form-item>
        <el-form-item label="登记原因">
          <el-input v-model="deferredDialog.form.reason" type="textarea" :rows="3" maxlength="500" placeholder="说明延迟执行的必要性与影响范围" />
        </el-form-item>
        <div class="netops-device-sub">凭据输入与破坏性变更不允许延迟执行。</div>
      </el-form>
      <template #footer>
        <el-button @click="deferredDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="deferredDialog.saving" @click="submitDeferredAction">提交</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="requestDialog.visible" title="申请受控访问" width="560px">
      <el-form label-width="100px">
        <el-form-item label="资产">
          <el-select
            v-model="requestDialog.form.asset_id"
            filterable
            remote
            reserve-keyword
            :remote-method="searchAssets"
            :loading="requestDialog.assetLoading"
            placeholder="搜索主机名、IP 或资产编号"
            style="width: 100%"
          >
            <el-option v-for="asset in requestDialog.assets" :key="asset.id" :label="`${asset.hostname || asset.id}${asset.management_ip ? ' · ' + asset.management_ip : ''}`" :value="asset.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="访问级别">
          <el-radio-group v-model="requestDialog.form.access_level">
            <el-radio value="normal">普通（立即生效）</el-radio>
            <el-radio value="admin">管理员（需审批）</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="申请原因">
          <el-input v-model="requestDialog.form.reason" type="textarea" :rows="3" placeholder="说明访问目的与操作范围" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="requestDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="requestDialog.saving" @click="submitRequest">提交</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="reviewDialog.visible" :title="reviewDialog.mode === 'approve' ? '通过访问申请' : '驳回访问申请'" width="480px">
      <el-form label-width="100px">
        <el-form-item label="申请 ID">
          <span>{{ reviewDialog.row?.id }}</span>
        </el-form-item>
        <el-form-item v-if="reviewDialog.mode === 'approve'" label="有效期">
          <el-input-number v-model="reviewDialog.form.ttl_minutes" :min="1" :max="30" />
          <span class="netops-form-hint">分钟（1–30）</span>
        </el-form-item>
        <el-form-item label="审批意见">
          <el-input v-model="reviewDialog.form.comment" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="reviewDialog.visible = false">取消</el-button>
        <el-button :type="reviewDialog.mode === 'approve' ? 'primary' : 'danger'" :loading="reviewDialog.saving" @click="submitReview">
          {{ reviewDialog.mode === 'approve' ? '通过' : '驳回' }}
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="jitDialog.visible" title="新建 JIT 临时授权" width="640px">
      <el-form label-width="110px" size="small">
        <el-form-item v-if="canAdmin" label="被授权账号">
          <el-input v-model="jitDialog.form.subject_user_id" placeholder="留空表示授权给自己" />
        </el-form-item>
        <el-form-item label="设备范围">
          <el-input v-model="jitDialog.form.device_ids" placeholder="设备 ID，逗号分隔；留空表示不限设备" />
        </el-form-item>
        <el-form-item label="允许动作">
          <el-input v-model="jitDialog.form.allowed_actions" type="textarea" :rows="2" placeholder="如 show / show run / ping，逗号或换行分隔" />
        </el-form-item>
        <el-form-item label="禁止动作">
          <el-input v-model="jitDialog.form.denied_actions" type="textarea" :rows="2" placeholder="可选，禁止优先于允许" />
        </el-form-item>
        <el-form-item label="生效时间">
          <el-date-picker v-model="jitDialog.form.starts_at" type="datetime" placeholder="默认为当前时间" style="width: 100%" />
        </el-form-item>
        <el-form-item label="失效时间">
          <el-date-picker v-model="jitDialog.form.ends_at" type="datetime" placeholder="最长 24 小时" style="width: 100%" />
        </el-form-item>
        <el-form-item label="授权原因">
          <el-input v-model="jitDialog.form.reason" type="textarea" :rows="2" placeholder="说明授权目的" />
        </el-form-item>
        <el-form-item label="break-glass">
          <el-switch v-model="jitDialog.form.break_glass" />
          <span class="netops-form-hint">紧急授权最长 4 小时，必须填写原因并通过 MFA 动态码验证</span>
        </el-form-item>
        <el-form-item v-if="jitDialog.form.break_glass" label="MFA 动态码">
          <el-input v-model="jitDialog.form.mfa_code" maxlength="6" placeholder="输入身份验证器上的 6 位数字" />
          <router-link class="netops-form-hint" to="/netops/security">前往账号安全启用或验证 MFA</router-link>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="jitDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="jitDialog.saving" @click="submitJitGrant">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="jitCheck.visible" title="校验 JIT 授权" width="520px">
      <el-form label-width="90px" size="small">
        <el-form-item label="动作">
          <el-input v-model="jitCheck.action" placeholder="要校验的动作文本" />
        </el-form-item>
      </el-form>
      <pre v-if="jitCheck.result" class="netops-pam-command">{{ jitCheck.result }}</pre>
      <template #footer>
        <el-button @click="jitCheck.visible = false">关闭</el-button>
        <el-button type="primary" :loading="jitCheck.loading" @click="submitJitCheck">校验</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="breakGlass.visible" title="break-glass 复核" width="520px">
      <el-form label-width="90px" size="small">
        <el-form-item label="结论">
          <el-radio-group v-model="breakGlass.accepted">
            <el-radio :value="true">接受</el-radio>
            <el-radio :value="false">拒绝</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="复核意见">
          <el-input v-model="breakGlass.note" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="breakGlass.visible = false">取消</el-button>
        <el-button type="primary" :loading="breakGlass.saving" @click="submitBreakGlass">提交复核</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="launchDialog.visible" title="发起受控会话" width="640px">
      <el-form label-width="110px" size="small">
        <el-form-item label="资产" required>
          <el-select
            v-model="launchDialog.form.asset_id"
            filterable
            remote
            clearable
            :remote-method="searchLaunchAssets"
            :loading="launchDialog.assetLoading"
            style="width: 100%"
            placeholder="搜索主机名 / IP / 资产标签"
            @change="onLaunchAssetChange"
          >
            <el-option
              v-for="item in launchDialog.assets"
              :key="item.id"
              :label="launchAssetLabel(item)"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="会话类型">
          <el-radio-group v-model="launchDialog.form.mode" @change="onLaunchModeChange">
            <el-radio value="ssh">SSH 终端</el-radio>
            <el-radio value="rdp">远程桌面 RDP</el-radio>
            <el-radio value="vnc">远程桌面 VNC</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="访问级别">
          <el-radio-group v-model="launchDialog.form.access_level">
            <el-radio value="normal">普通</el-radio>
            <el-radio value="admin" :disabled="!canOperate">特权（需要 MFA）</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="launchDialog.form.mode !== 'ssh'" label="发起原因" required>
          <el-input v-model="launchDialog.form.reason" type="textarea" :rows="2" maxlength="500" placeholder="远程桌面临时开通，审批与审计需要" />
        </el-form-item>
        <el-form-item v-if="launchDialog.form.access_level === 'admin'" label="MFA 动态码" required>
          <el-input v-model="launchDialog.form.mfa_code" maxlength="6" placeholder="身份验证器 6 位动态码" />
        </el-form-item>
        <el-form-item v-if="launchDialog.form.access_level === 'normal' && !canOperate" label="授权来源">
          <span class="netops-form-hint">普通账号需要先提交并通过该资产的访问申请（「访问申请」标签页）。</span>
        </el-form-item>
        <template v-if="launchDialog.form.mode !== 'ssh'">
          <el-divider content-position="left">远程桌面档案</el-divider>
          <el-form-item label="端口">
            <el-input-number v-model="launchDialog.profile.port" :min="1" :max="65535" controls-position="right" />
          </el-form-item>
          <el-form-item v-if="launchDialog.form.mode === 'rdp'" label="RDP 域">
            <el-input v-model="launchDialog.profile.rdp_domain" maxlength="255" placeholder="可选" />
          </el-form-item>
          <el-form-item v-if="launchDialog.form.mode === 'rdp'" label="安全模式">
            <el-select v-model="launchDialog.profile.rdp_security_mode" style="width: 200px">
              <el-option label="协商（any）" value="any" />
              <el-option label="NLA" value="nla" />
              <el-option label="TLS" value="tls" />
              <el-option label="RDP" value="rdp" />
            </el-select>
          </el-form-item>
          <el-form-item label="剪贴板">
            <el-switch v-model="launchDialog.profile.clipboard_enabled" />
            <span class="netops-form-hint">开启后允许复制粘贴，默认关闭。</span>
          </el-form-item>
          <el-form-item>
            <el-button v-if="canOperate" :loading="launchDialog.profileSaving" @click="saveLaunchProfile">保存档案</el-button>
            <span class="netops-form-hint">{{ launchDialog.profileHint }}</span>
          </el-form-item>
        </template>
      </el-form>
      <template #footer>
        <el-button @click="launchDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="launchDialog.saving" :disabled="!launchDialog.form.asset_id" @click="submitLaunch">
          打开会话
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="interveneDialog.visible" :title="interveneDialog.title" width="520px">
      <el-form label-width="90px" size="small">
        <el-form-item v-if="interveneDialog.action === 'notify'" label="消息" required>
          <el-input v-model="interveneDialog.message" type="textarea" :rows="3" maxlength="500" show-word-limit placeholder="消息会实时显示在会话用户的终端上" />
        </el-form-item>
        <el-form-item v-else label="原因/备注">
          <el-input v-model="interveneDialog.message" type="textarea" :rows="2" maxlength="500" placeholder="可选，写入干预审计" />
        </el-form-item>
        <el-alert v-if="interveneDialog.action === 'terminate'" type="warning" :closable="false" show-icon title="终止会立即断开受控会话，并记录干预与关闭审计。" />
      </el-form>
      <template #footer>
        <el-button @click="interveneDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="interveneDialog.saving" @click="submitIntervene">确认</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="batchDialog.visible" title="登记 PAM 批量操作" width="640px">
      <el-form label-width="120px" size="small">
        <el-form-item label="目标 ID" required>
          <el-input v-model="batchDialog.form.target_ids" type="textarea" :rows="3" placeholder="设备或资产 ID，逗号或换行分隔" />
        </el-form-item>
        <el-form-item label="命令风险分">
          <el-input-number v-model="batchDialog.form.command_risk_score" :min="0" :max="100" />
          <span class="netops-form-hint">0–100，越高越接近 L4</span>
        </el-form-item>
        <el-form-item label="资产重要度">
          <el-select v-model="batchDialog.form.asset_criticality" style="width: 180px">
            <el-option label="低" value="low" />
            <el-option label="普通" value="normal" />
            <el-option label="高" value="high" />
            <el-option label="关键" value="critical" />
          </el-select>
        </el-form-item>
        <el-form-item label="拓扑影响">
          <el-input-number v-model="batchDialog.form.topology_impact" :min="0" :max="20" />
        </el-form-item>
        <el-form-item label="并发度">
          <el-input-number v-model="batchDialog.form.concurrency" :min="1" :max="100" />
        </el-form-item>
        <el-form-item label="金丝雀数量">
          <el-input-number v-model="batchDialog.form.canary_count" :min="0" :max="100" />
        </el-form-item>
        <el-form-item label="失败阈值">
          <el-input-number v-model="batchDialog.form.failure_threshold" :min="0.01" :max="1" :step="0.05" :precision="2" />
          <span class="netops-form-hint">失败率超过该比例自动停止</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="batchDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="batchDialog.saving" @click="submitBatch">登记</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="batchProgress.visible" title="更新批量操作进度" width="460px">
      <el-form label-width="100px" size="small">
        <el-form-item label="操作 ID"><span>{{ batchProgress.row?.id }}</span></el-form-item>
        <el-form-item label="已完成">
          <el-input-number v-model="batchProgress.completed_count" :min="0" />
        </el-form-item>
        <el-form-item label="失败数">
          <el-input-number v-model="batchProgress.failed_count" :min="0" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="batchProgress.visible = false">取消</el-button>
        <el-button type="primary" :loading="batchProgress.saving" @click="submitBatchProgress">提交</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="tacacsDialog.visible" title="TACACS 对账" width="560px">
      <el-form label-width="110px" size="small">
        <el-form-item label="会话 ID">
          <el-input v-model="tacacsDialog.form.session_id" placeholder="可选，关联受控会话" />
        </el-form-item>
        <el-form-item label="命令事件 ID">
          <el-input v-model="tacacsDialog.form.command_event_id" placeholder="可选" />
        </el-form-item>
        <el-form-item label="平台动作" required>
          <el-input v-model="tacacsDialog.form.nexora_action" placeholder="如 show run / config change" />
        </el-form-item>
        <el-form-item label="外部动作" required>
          <el-input v-model="tacacsDialog.form.external_action" placeholder="TACACS 审计记录中的动作" />
        </el-form-item>
        <el-form-item label="元数据">
          <el-input v-model="tacacsDialog.form.metadata" type="textarea" :rows="2" placeholder="可选 JSON，例如 {&quot;source&quot;:&quot;tacacs&quot;}" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="tacacsDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="tacacsDialog.saving" @click="submitTacacs">提交对账</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="tacacsRecords.visible" title="TACACS 采集记录" width="920px">
      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-select v-model="tacacsRecords.state" clearable placeholder="匹配状态" style="width: 140px" @change="resetTacacsRecords">
            <el-option label="一致" value="matched" />
            <el-option label="不一致" value="mismatch" />
            <el-option label="未匹配" value="unmatched" />
          </el-select>
          <el-button @click="loadTacacsRecords">刷新</el-button>
          <span class="netops-device-sub">未一致 {{ tacacsRecords.mismatched }} 条</span>
        </div>
      </div>
      <el-table v-loading="tacacsRecords.loading" :data="tacacsRecords.items" stripe size="small" max-height="420">
        <el-table-column label="时间" min-width="170">
          <template #default="{ row }">{{ formatTime(row.occurred_at) }}</template>
        </el-table-column>
        <el-table-column prop="host" label="设备" min-width="120" />
        <el-table-column prop="username" label="账号" width="110" />
        <el-table-column prop="action" label="外部动作" min-width="220" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.state === 'matched' ? 'success' : row.state === 'mismatch' ? 'danger' : 'info'">
              {{ tacacsStateLabel(row.state) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="command_event_id" label="平台命令事件" min-width="160" />
        <template #empty><el-empty description="暂无采集记录" :image-size="70" /></template>
      </el-table>
      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="tacacsRecords.page"
          v-model:page-size="tacacsRecords.page_size"
          :total="tacacsRecords.total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="loadTacacsRecords"
          @size-change="resetTacacsRecords"
        />
      </div>
    </el-dialog>

    <el-dialog v-model="commandRiskVisible" title="命令风险解释" width="560px">
      <template v-if="commandRisk">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="命令事件">{{ commandRisk.command_event_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="生成方式">{{ commandRisk.generated_by || '-' }}</el-descriptions-item>
          <el-descriptions-item label="风险等级">
            <el-tag size="small" :type="riskTagType(commandRisk.risk_level)">{{ riskLabel(commandRisk.risk_level) }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="策略判定">{{ commandRisk.policy_decision || '-' }}</el-descriptions-item>
          <el-descriptions-item label="需要确认" :span="2">{{ commandRisk.confirmation_required ? '是' : '否' }}</el-descriptions-item>
        </el-descriptions>
        <div class="netops-drawer-section-title" style="margin-top: 12px">
          <span>风险原因</span>
        </div>
        <el-tag
          v-for="reason in commandRisk.reasons"
          :key="reason"
          size="small"
          type="warning"
          effect="plain"
          style="margin: 0 8px 8px 0"
        >{{ commandRiskReason(reason) }}</el-tag>
        <el-empty v-if="!commandRisk.reasons.length" description="无补充原因" :image-size="50" />
        <template v-if="Object.keys(commandRisk.dimensions || {}).length">
          <div class="netops-drawer-section-title" style="margin-top: 12px">
            <span>风险维度</span>
          </div>
          <el-descriptions :column="1" border size="small">
            <el-descriptions-item
              v-for="(value, key) in commandRisk.dimensions"
              :key="key"
              :label="key"
            >{{ value }}</el-descriptions-item>
          </el-descriptions>
        </template>
      </template>
    </el-dialog>

    <PamSessionReplayDialog v-model="replayDialog.visible" :session-id="replayDialog.sessionId" :title="replayDialog.title" />
    <PamTakeoverDialog v-model="takeoverDialog.visible" :session-id="takeoverDialog.sessionId" :title="takeoverDialog.title" />
    <PamSessionFilesDialog v-model="filesDialog.visible" :session-id="filesDialog.sessionId" :title="filesDialog.title" />
    <PamTerminalDialog v-model="terminalDialog.visible" :token="terminalDialog.token" :title="terminalDialog.title" />
    <PamRemoteDesktopDialog v-model="rdpDialog.visible" :ws-url="rdpDialog.wsUrl" :title="rdpDialog.title" />
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Lock, RefreshRight } from '@element-plus/icons-vue'
import PamRemoteDesktopDialog from '@/components/netops/PamRemoteDesktopDialog.vue'
import PamSessionFilesDialog from '@/components/netops/PamSessionFilesDialog.vue'
import PamSessionReplayDialog from '@/components/netops/PamSessionReplayDialog.vue'
import PamTakeoverDialog from '@/components/netops/PamTakeoverDialog.vue'
import PamTerminalDialog from '@/components/netops/PamTerminalDialog.vue'
import PamChangeTransactions from '@/components/netops/PamChangeTransactions.vue'
import PamWindowsAssets from '@/components/netops/PamWindowsAssets.vue'
import {
  approvePamAccessRequest,
  checkPamJitGrant,
  createPamAccessRequest,
  createPamBatchOperation,
  createPamDeferredAction,
  createPamJitGrant,
  createPamRemoteDesktopSession,
  createPamTerminalSession,
  exportPamSessions,
  getPamRemoteDesktopProfiles,
  getPamRemoteDesktopProfilesBatch,
  getPamSession,
  getPamCommandRiskExplanation,
  getPamSessionCommandEvents,
  getPamSessionCommandRisk,
  getPamSessionCommands,
  getPamSessionRecording,
  getPamSessionSummary,
  intervenePamSession,
  killPamSession,
  queuePamExternalEvent,
  listPamAccessRequests,
  listPamAssets,
  listPamBatchOperations,
  listPamJitGrants,
  listPamSessionInterventions,
  listPamSessions,
  collectPamTacacs,
  decidePamApproval,
  detectPamBehaviorRisk,
  getPamBehaviorFlags,
  getPamTacacsCollector,
  listPamApprovals,
  listPamDeferredActions,
  listPamTacacs,
  listPamTacacsRecords,
  reconcilePamTacacs,
  rejectPamAccessRequest,
  requestPamApproval,
  reviewPamBehaviorFlag,
  reviewPamBreakGlass,
  revokePamJitGrant,
  savePamRemoteDesktopProfile,
  updatePamBatchOperationProgress,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canView = computed(() => authStore.hasPermission('netops.pam.view'))
const canRequest = computed(() => authStore.hasPermission('netops.pam.request'))
const canOperate = computed(() => authStore.hasPermission('netops.pam.operate'))
const externalDestinations = [
  { value: 'json', label: 'JSON' },
  { value: 'syslog', label: 'Syslog' },
  { value: 'cef', label: 'CEF' },
  { value: 'webhook', label: 'Webhook' },
  { value: 'kafka', label: 'Kafka' },
  { value: 'api', label: 'API' },
]
const externalEvent = reactive({
  visible: false,
  saving: false,
  destination_type: 'json',
  event_type: 'pam.audit',
  payload: '{}',
  result: null,
})
const behaviorSignalLabels = {
  many_sessions: '多会话并发',
  off_hours: '非工作时间访问',
  blocked_commands: '命令多次被阻断',
  critical_asset: '关键资产操作',
  bulk_download: '批量下载',
  many_writes: '大量写操作',
}
const behaviorRisk = reactive({
  visible: false,
  saving: false,
  session_id: '',
  metrics: {
    concurrent_sessions: 0,
    off_hours: false,
    blocked_commands: 0,
    critical_asset: false,
    downloads: 0,
    write_commands: 0,
  },
  result: null,
})
const behaviorSignals = computed(() => Object.entries(behaviorRisk.result?.signals || {})
  .map(([key]) => ({ key, label: behaviorSignalLabels[key] || key })))
const behaviorLevelType = computed(() => {
  const level = behaviorRisk.result?.risk_level
  if (level === 'L4') return 'danger'
  if (level === 'L3') return 'warning'
  if (level === 'L2') return 'primary'
  return 'info'
})
const behaviorFlagStateLabels = {
  open: '待复核',
  informational: '仅提示',
  reviewed: '已复核',
  closed: '已关闭',
}
function behaviorFlagLevelType(level) {
  if (level === 'L4') return 'danger'
  if (level === 'L3') return 'warning'
  if (level === 'L2') return 'primary'
  return 'info'
}
function behaviorFlagStateLabel(state) {
  return behaviorFlagStateLabels[state] || state || '-'
}
const canAdmin = computed(() => authStore.hasPermission('netops.admin'))

const statusOptions = [
  { value: 'active', label: '活跃' },
  { value: 'history', label: '历史' },
  { value: 'connecting', label: '连接中' },
  { value: 'closed', label: '已关闭' },
  { value: 'error', label: '异常' },
]

const activeTab = ref('sessions')
const loading = reactive({ sessions: false, requests: false, jit: false, batch: false, tacacs: false, approvals: false, deferred: false, behavior: false })
const approvalStateLabels = {
  pending: '待审批',
  approved: '已通过',
  denied: '已拒绝',
  expired: '已过期',
}
const approvals = reactive({ items: [], total: 0 })
const approvalFilters = reactive({ state: 'pending', mine: false, page: 1, page_size: 20 })
const approvalDialog = reactive({
  visible: false,
  saving: false,
  form: { session_id: '', command_event_id: '', reason: '', ttl_seconds: 900 },
})
const approvalDecision = reactive({
  visible: false,
  saving: false,
  row: null,
  approved: true,
  mfa_verified: false,
  note: '',
})
const deferredStateLabels = {
  scheduled: '已登记',
  executed: '已执行',
  cancelled: '已取消',
  expired: '已过期',
}
const deferredActions = reactive({ items: [], total: 0 })
const deferredFilters = reactive({ state: 'scheduled', mine: false, page: 1, page_size: 20 })
const deferredDialog = reactive({
  visible: false,
  saving: false,
  form: emptyDeferredForm(),
})

function emptyDeferredForm() {
  return {
    session_id: '',
    command_event_id: '',
    action_code: '',
    execute_at: null,
    risk_level: 'L3',
    reason: '',
  }
}
const exporting = ref(false)
const sessionFilters = reactive({
  search: '', status: '', access_level: '', connect_method: '', risk_level: '', page: 1, page_size: 20,
})
const sessions = reactive({ items: [], total: 0 })
const behaviorFlags = reactive({ items: [], total: 0 })
const behaviorFlagFilters = reactive({
  search: '', state: '', risk_level: '', page: 1, page_size: 20,
})
const requestFilters = reactive({ status: '' })
const requests = reactive({ items: [] })

const jitFilters = reactive({ state: '', subject: '' })
const jitGrants = reactive({ items: [] })
const jitDialog = reactive({ visible: false, saving: false, form: emptyJitForm() })
const jitCheck = reactive({ visible: false, loading: false, row: null, action: '', result: '' })
const breakGlass = reactive({ visible: false, saving: false, row: null, accepted: true, note: '' })

function emptyJitForm() {
  return {
    subject_user_id: '',
    device_ids: '',
    allowed_actions: '',
    denied_actions: '',
    starts_at: null,
    ends_at: null,
    reason: '',
    break_glass: false,
    mfa_code: '',
  }
}

const detail = reactive({ visible: false, loading: false, session: null, commands: [], interventions: [], risk: null, summary: null })
const commandEvents = reactive({ items: [], total: 0, limit: 20, offset: 0, loading: false })
const commandEventPage = computed(() => Math.floor(commandEvents.offset / commandEvents.limit) + 1)
const commandRiskVisible = ref(false)
const commandRisk = ref(null)

const COMMAND_RISK_REASONS = {
  command_changes_device_state: '命令会改变设备状态',
  asset_criticality_increases_impact: '资产重要度放大了影响面',
  outside_approved_change_context: '不在已审批的变更上下文中',
  read_only_or_unclassified_command: '只读或未分类命令',
}

function commandRiskReason(code) {
  return COMMAND_RISK_REASONS[code] || code
}
const summaryActions = computed(() => Object.entries(detail.summary?.commands_by_action || {})
  .map(([action, count]) => ({ action, count }))
  .sort((left, right) => right.count - left.count))
const riskyCommands = computed(() => (detail.risk?.commands || []).filter(
  (item) => item.level === 'high' || item.level === 'critical',
))
const recordingLoading = ref(false)
const requestDialog = reactive({ visible: false, saving: false, assetLoading: false, assets: [], form: { asset_id: '', access_level: 'normal', reason: '' } })
const reviewDialog = reactive({ visible: false, saving: false, mode: 'approve', row: null, form: { ttl_minutes: 5, comment: '' } })

const launchDialog = reactive({
  visible: false,
  saving: false,
  assetLoading: false,
  profileSaving: false,
  assets: [],
  profileMap: {},
  profileHint: '选择资产后加载远程桌面档案；未配置时需要先保存。',
  form: { asset_id: '', mode: 'ssh', access_level: 'normal', reason: '', mfa_code: '' },
  profile: { port: 3389, rdp_domain: '', rdp_security_mode: 'nla', clipboard_enabled: false },
})
const terminalDialog = reactive({ visible: false, token: '', title: 'PAM 受控终端' })
const rdpDialog = reactive({ visible: false, wsUrl: '', title: 'PAM 远程桌面' })
const replayDialog = reactive({ visible: false, sessionId: '', title: '会话回放' })
const takeoverDialog = reactive({ visible: false, sessionId: '', title: '实时接管' })
const filesDialog = reactive({ visible: false, sessionId: '', title: '会话文件传输' })
const interveneDialog = reactive({
  visible: false,
  saving: false,
  sessionId: '',
  action: 'notify',
  message: '',
  title: '会话干预',
})

const batchFilters = reactive({ state: '', page: 1, page_size: 20 })
const batchOperations = reactive({ items: [], total: 0 })
const batchDialog = reactive({
  visible: false,
  saving: false,
  form: {
    target_ids: '',
    command_risk_score: 70,
    asset_criticality: 'normal',
    topology_impact: 0,
    concurrency: 1,
    canary_count: 1,
    failure_threshold: 0.1,
  },
})
const batchProgress = reactive({ visible: false, saving: false, row: null, completed_count: 0, failed_count: 0 })

const tacacsFilters = reactive({ matched: '', session_id: '', page: 1, page_size: 20 })
const tacacs = reactive({ items: [], total: 0, mismatched: 0 })
const tacacsCollector = reactive({
  configured: false,
  source: '',
  offset_bytes: 0,
  lines_read: 0,
  last_run_at: '',
  last_result: {},
})
const tacacsCollecting = ref(false)
const tacacsRecords = reactive({
  visible: false,
  loading: false,
  state: '',
  page: 1,
  page_size: 20,
  items: [],
  total: 0,
  mismatched: 0,
})
const tacacsDialog = reactive({
  visible: false,
  saving: false,
  form: { session_id: '', command_event_id: '', nexora_action: '', external_action: '', metadata: '' },
})

const isDetailActive = computed(() => ['active', 'connecting'].includes(detail.session?.status))

function resetLaunchProfile(protocol) {
  Object.assign(launchDialog.profile, {
    port: protocol === 'vnc' ? 5900 : 3389,
    rdp_domain: '',
    rdp_security_mode: 'nla',
    clipboard_enabled: false,
  })
  launchDialog.profileHint = '选择资产后加载远程桌面档案；未配置时需要先保存。'
}

function launchAssetLabel(item) {
  const base = `${item.hostname || item.id} (${item.management_ip || item.business_ip || '-'})`
  const profiles = launchDialog.profileMap[item.id] || []
  const protocols = profiles
    .filter((profile) => profile.enabled)
    .map((profile) => String(profile.protocol || '').toUpperCase())
    .filter(Boolean)
  return protocols.length ? `${base} · ${protocols.join('/')}` : base
}

async function loadLaunchAssetProfiles(assets) {
  const assetIds = assets.map((item) => item.id).filter(Boolean)
  if (!assetIds.length) {
    launchDialog.profileMap = {}
    return
  }
  try {
    const data = await getPamRemoteDesktopProfilesBatch(assetIds)
    const byAsset = data?.by_asset && typeof data.by_asset === 'object' ? data.by_asset : {}
    launchDialog.profileMap = Object.fromEntries(
      assetIds.map((id) => [id, Array.isArray(byAsset[id]) ? byAsset[id] : []]),
    )
  } catch (error) {
    launchDialog.profileMap = {}
  }
}

async function loadLaunchAssets(search = '') {
  launchDialog.assetLoading = true
  try {
    const data = await listPamAssets({ search, limit: 50 })
    launchDialog.assets = Array.isArray(data?.items) ? data.items : []
    await loadLaunchAssetProfiles(launchDialog.assets)
  } catch (error) {
    launchDialog.assets = []
    launchDialog.profileMap = {}
  } finally {
    launchDialog.assetLoading = false
  }
}

function searchLaunchAssets(query) {
  loadLaunchAssets(query || '')
}

function openLaunchDialog() {
  Object.assign(launchDialog.form, {
    asset_id: '',
    mode: 'ssh',
    access_level: 'normal',
    reason: '',
    mfa_code: '',
  })
  resetLaunchProfile('rdp')
  launchDialog.profileMap = {}
  launchDialog.visible = true
  loadLaunchAssets()
}

async function onLaunchAssetChange() {
  if (launchDialog.form.mode === 'ssh') return
  await loadLaunchProfile()
}

async function onLaunchModeChange(value) {
  resetLaunchProfile(value === 'vnc' ? 'vnc' : 'rdp')
  if (value !== 'ssh' && launchDialog.form.asset_id) {
    await loadLaunchProfile()
  }
}

async function loadLaunchProfile() {
  if (!launchDialog.form.asset_id) return
  const protocol = launchDialog.form.mode
  try {
    const data = await getPamRemoteDesktopProfiles(launchDialog.form.asset_id)
    const profile = (data?.items || []).find((item) => item.protocol === protocol)
    if (profile) {
      Object.assign(launchDialog.profile, {
        port: profile.port || (protocol === 'vnc' ? 5900 : 3389),
        rdp_domain: profile.rdp_domain || '',
        rdp_security_mode: profile.rdp_security_mode || 'nla',
        clipboard_enabled: Boolean(profile.clipboard_enabled),
      })
      launchDialog.profileHint = profile.enabled ? '已加载现有档案。' : '档案已停用，请保存后重新启用。'
    } else {
      launchDialog.profileHint = '尚未配置远程桌面档案，请先保存档案。'
    }
  } catch (error) {
    launchDialog.profileHint = '远程桌面档案加载失败。'
  }
}

async function saveLaunchProfile() {
  if (!launchDialog.form.asset_id || launchDialog.form.mode === 'ssh') return
  launchDialog.profileSaving = true
  try {
    await savePamRemoteDesktopProfile(
      launchDialog.form.asset_id,
      launchDialog.form.mode,
      {
        port: launchDialog.profile.port,
        rdp_domain: launchDialog.profile.rdp_domain,
        rdp_security_mode: launchDialog.profile.rdp_security_mode,
        clipboard_enabled: launchDialog.profile.clipboard_enabled,
        enabled: true,
      },
    )
    launchDialog.profileHint = '档案已保存。'
    ElMessage.success('远程桌面档案已保存')
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存远程桌面档案失败'))
  } finally {
    launchDialog.profileSaving = false
  }
}

async function submitLaunch() {
  const form = launchDialog.form
  if (!form.asset_id) {
    ElMessage.warning('请选择资产')
    return
  }
  if (form.access_level === 'admin' && !form.mfa_code.trim()) {
    ElMessage.warning('特权访问需要 MFA 动态码')
    return
  }
  launchDialog.saving = true
  try {
    if (form.mode === 'ssh') {
      const payload = await createPamTerminalSession({
        asset_id: form.asset_id,
        access_level: form.access_level,
        connect_method: 'web',
        mfa_code: form.mfa_code.trim() || undefined,
      })
      launchDialog.visible = false
      terminalDialog.title = `PAM 受控终端 · ${payload?.asset?.hostname || form.asset_id}`
      terminalDialog.token = payload?.session_token || ''
      terminalDialog.visible = Boolean(terminalDialog.token)
      await loadSessions()
    } else {
      const payload = await createPamRemoteDesktopSession({
        asset_id: form.asset_id,
        protocol: form.mode,
        access_level: form.access_level,
        reason: form.reason.trim(),
        mfa_code: form.mfa_code.trim() || undefined,
      })
      launchDialog.visible = false
      rdpDialog.title = `PAM ${String(form.mode).toUpperCase()} · ${payload?.asset?.hostname || form.asset_id}`
      rdpDialog.wsUrl = payload?.connect?.ws_url || ''
      rdpDialog.visible = Boolean(rdpDialog.wsUrl)
      await loadSessions()
    }
  } catch (error) {
    ElMessage.error(errorMessage(error, '发起受控会话失败'))
  } finally {
    launchDialog.saving = false
  }
}

const pageActive = computed(() => sessions.items.filter((row) => ['active', 'connecting'].includes(row.status)).length)
const pageRisky = computed(() => sessions.items.filter((row) => isHighRisk(row.risk_level) || isMediumRisk(row.risk_level)).length)
const pendingRequests = computed(() => requests.items.filter((row) => row.status === 'pending').length)

function isHighRisk(value) {
  const text = String(value || '').toLowerCase()
  return ['2', 'high', 'critical', 'l3', 'l4'].includes(text)
}
function isMediumRisk(value) {
  const text = String(value || '').toLowerCase()
  return ['1', 'medium', 'l2'].includes(text)
}
function sessionStatusLabel(value) {
  const labels = { connecting: '连接中', active: '活跃', closed: '已关闭', error: '异常' }
  return labels[value] || value || '-'
}
function statusTagType(value) {
  if (value === 'active') return 'success'
  if (value === 'connecting') return 'warning'
  if (value === 'error') return 'danger'
  return 'info'
}
function riskLabel(value) {
  if (isHighRisk(value)) return '高'
  if (isMediumRisk(value)) return '中'
  return '低'
}
function riskTagType(value) {
  if (isHighRisk(value)) return 'danger'
  if (isMediumRisk(value)) return 'warning'
  return 'success'
}
function riskBandLabel(value) {
  return { low: '低', medium: '中', high: '高', critical: '严重' }[value] || value || '-'
}
function riskBandType(value) {
  return { low: 'success', medium: 'warning', high: 'danger', critical: 'danger' }[value] || 'info'
}
function findingAlertType(value) {
  if (value === 'critical' || value === 'high') return 'error'
  if (value === 'medium') return 'warning'
  return 'info'
}
function requestStatusLabel(value) {
  const labels = { pending: '待审批', approved: '已通过', rejected: '已驳回', expired: '已过期' }
  return labels[value] || value || '-'
}
function requestStatusTag(value) {
  if (value === 'approved') return 'success'
  if (value === 'rejected') return 'danger'
  if (value === 'expired') return 'info'
  return 'warning'
}
function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function formatDuration(seconds) {
  const total = Number(seconds || 0)
  if (!total) return '-'
  const minutes = Math.floor(total / 60)
  const rest = total % 60
  return minutes ? `${minutes} 分 ${rest} 秒` : `${rest} 秒`
}
function formatOffset(seconds) {
  const total = Math.max(0, Math.round(Number(seconds || 0)))
  const minutes = Math.floor(total / 60)
  const rest = total % 60
  return `${String(minutes).padStart(2, '0')}:${String(rest).padStart(2, '0')}`
}
function formatSize(bytes) {
  const size = Number(bytes || 0)
  if (!size) return '-'
  if (size >= 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`
  if (size >= 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${size} B`
}
function openExternalEvent() {
  externalEvent.destination_type = 'json'
  externalEvent.event_type = 'pam.audit'
  externalEvent.payload = '{}'
  externalEvent.result = null
  externalEvent.visible = true
}

async function submitExternalEvent() {
  let parsed
  try {
    parsed = JSON.parse(externalEvent.payload || '{}')
  } catch {
    ElMessage.warning('载荷必须是合法 JSON 对象')
    return
  }
  if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') {
    ElMessage.warning('载荷必须是 JSON 对象')
    return
  }
  externalEvent.saving = true
  try {
    const result = await queuePamExternalEvent({
      destination_type: externalEvent.destination_type,
      event_type: externalEvent.event_type,
      session_id: detail.session?.id || null,
      payload: parsed,
    })
    externalEvent.result = result
    ElMessage.success('审计事件已排队')
  } catch (error) {
    ElMessage.error(errorMessage(error, '外发审计事件失败'))
  } finally {
    externalEvent.saving = false
  }
}

function openBehaviorRisk() {
  behaviorRisk.session_id = detail.session?.id || ''
  Object.assign(behaviorRisk.metrics, {
    concurrent_sessions: 0,
    off_hours: false,
    blocked_commands: 0,
    critical_asset: false,
    downloads: 0,
    write_commands: 0,
  })
  behaviorRisk.result = null
  behaviorRisk.visible = true
}

async function submitBehaviorRisk() {
  behaviorRisk.saving = true
  try {
    behaviorRisk.result = await detectPamBehaviorRisk({
      session_id: behaviorRisk.session_id.trim(),
      metrics: { ...behaviorRisk.metrics },
    })
    ElMessage.success(
      `行为风险 ${behaviorRisk.result?.risk_level || ''}（${behaviorRisk.result?.risk_score ?? 0} 分）`,
    )
  } catch (error) {
    ElMessage.error(errorMessage(error, '行为风险识别失败'))
  } finally {
    behaviorRisk.saving = false
  }
}

function approvalStateLabel(state) {
  return approvalStateLabels[state] || state || '-'
}

function approvalStateType(state) {
  if (state === 'approved') return 'success'
  if (state === 'denied') return 'danger'
  if (state === 'expired') return 'info'
  return 'warning'
}

async function loadApprovals() {
  loading.approvals = true
  try {
    const params = { page: approvalFilters.page, page_size: approvalFilters.page_size }
    if (approvalFilters.state) params.state = approvalFilters.state
    if (approvalFilters.mine) params.mine = true
    const data = await listPamApprovals(params)
    approvals.items = data?.items || []
    approvals.total = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载命令审批失败'))
  } finally {
    loading.approvals = false
  }
}

function resetApprovals() {
  approvalFilters.page = 1
  loadApprovals()
}

function openApprovalRequest(command) {
  approvalDialog.form = {
    session_id: command?.session_id || detail.session?.id || '',
    command_event_id: command?.id || '',
    reason: '',
    ttl_seconds: 900,
  }
  approvalDialog.visible = true
}

async function submitApprovalRequest() {
  const form = approvalDialog.form
  if (!form.session_id.trim() || !form.command_event_id.trim()) {
    ElMessage.warning('会话 ID 与命令事件 ID 不能为空')
    return
  }
  approvalDialog.saving = true
  try {
    await requestPamApproval({
      session_id: form.session_id.trim(),
      command_event_id: form.command_event_id.trim(),
      reason: form.reason.trim(),
      ttl_seconds: form.ttl_seconds,
    })
    ElMessage.success('审批请求已提交')
    approvalDialog.visible = false
    if (activeTab.value === 'approvals') loadApprovals()
  } catch (error) {
    ElMessage.error(errorMessage(error, '提交审批请求失败'))
  } finally {
    approvalDialog.saving = false
  }
}

function deferredStateLabel(state) {
  return deferredStateLabels[state] || state || '-'
}

function deferredStateType(state) {
  if (state === 'executed') return 'success'
  if (state === 'cancelled') return 'info'
  if (state === 'expired') return 'warning'
  return 'primary'
}

function deferredRiskType(level) {
  if (level === 'L5' || level === 'L4') return 'danger'
  if (level === 'L3') return 'warning'
  return 'info'
}

async function loadDeferredActions() {
  loading.deferred = true
  try {
    const params = { page: deferredFilters.page, page_size: deferredFilters.page_size }
    if (deferredFilters.state) params.state = deferredFilters.state
    if (deferredFilters.mine) params.mine = true
    const data = await listPamDeferredActions(params)
    deferredActions.items = data?.items || []
    deferredActions.total = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载延迟动作失败'))
  } finally {
    loading.deferred = false
  }
}

function resetDeferredActions() {
  deferredFilters.page = 1
  loadDeferredActions()
}

function openDeferredAction(command) {
  deferredDialog.form = {
    ...emptyDeferredForm(),
    session_id: command?.session_id || detail.session?.id || '',
    command_event_id: command?.id || '',
    action_code: command?.text || '',
  }
  deferredDialog.visible = true
}

async function submitDeferredAction() {
  const form = deferredDialog.form
  if (!form.action_code.trim()) {
    ElMessage.warning('动作内容不能为空')
    return
  }
  if (!form.execute_at) {
    ElMessage.warning('请选择计划执行时间')
    return
  }
  deferredDialog.saving = true
  try {
    await createPamDeferredAction({
      session_id: form.session_id.trim(),
      command_event_id: form.command_event_id.trim(),
      action_code: form.action_code.trim(),
      execute_at: new Date(form.execute_at).toISOString(),
      risk_level: form.risk_level,
      reason: form.reason.trim(),
    })
    ElMessage.success('延迟动作已登记')
    deferredDialog.visible = false
    if (activeTab.value === 'deferred') loadDeferredActions()
  } catch (error) {
    ElMessage.error(errorMessage(error, '登记延迟动作失败'))
  } finally {
    deferredDialog.saving = false
  }
}

function openApprovalDecision(row, approved) {
  approvalDecision.row = row
  approvalDecision.approved = approved
  approvalDecision.mfa_verified = false
  approvalDecision.note = ''
  approvalDecision.visible = true
}

async function submitApprovalDecision() {
  if (!approvalDecision.row) return
  if (approvalDecision.approved && !approvalDecision.mfa_verified) {
    ElMessage.warning('通过前需确认已完成 MFA 校验')
    return
  }
  approvalDecision.saving = true
  try {
    const result = await decidePamApproval(approvalDecision.row.id, {
      approved: approvalDecision.approved,
      mfa_verified: approvalDecision.mfa_verified,
      decision_note: approvalDecision.note.trim(),
    })
    ElMessage.success(`审批已${result?.state === 'approved' ? '通过' : '拒绝'}`)
    approvalDecision.visible = false
    loadApprovals()
  } catch (error) {
    ElMessage.error(errorMessage(error, '提交审批决定失败'))
  } finally {
    approvalDecision.saving = false
  }
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

async function loadSessions() {
  loading.sessions = true
  try {
    const params = { ...sessionFilters }
    for (const key of ['search', 'status', 'access_level', 'connect_method', 'risk_level']) {
      if (!params[key]) delete params[key]
    }
    const data = await listPamSessions(params)
    sessions.items = data?.items || []
    sessions.total = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载受控会话失败'))
  } finally {
    loading.sessions = false
  }
}

async function loadBehaviorFlags() {
  loading.behavior = true
  try {
    const params = {
      page: behaviorFlagFilters.page,
      page_size: behaviorFlagFilters.page_size,
    }
    if (behaviorFlagFilters.state) params.state = behaviorFlagFilters.state
    if (behaviorFlagFilters.risk_level) params.risk_level = behaviorFlagFilters.risk_level
    if (behaviorFlagFilters.search.trim()) params.search = behaviorFlagFilters.search.trim()
    const data = await getPamBehaviorFlags(params)
    behaviorFlags.items = data?.items || []
    behaviorFlags.total = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载行为风险台账失败'))
  } finally {
    loading.behavior = false
  }
}

function resetBehaviorFlags() {
  behaviorFlagFilters.page = 1
  loadBehaviorFlags()
}

async function reviewBehaviorFlag(row) {
  try {
    await reviewPamBehaviorFlag(row.id)
    ElMessage.success('行为风险已复核')
    loadBehaviorFlags()
  } catch (error) {
    ElMessage.error(errorMessage(error, '复核行为风险失败'))
  }
}

async function loadJitGrants() {
  loading.jit = true
  try {
    const params = {}
    if (jitFilters.state) params.state = jitFilters.state
    if (jitFilters.subject.trim()) params.subject = jitFilters.subject.trim()
    const data = await listPamJitGrants(params)
    jitGrants.items = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 JIT 授权失败'))
  } finally {
    loading.jit = false
  }
}

async function loadRequests() {
  loading.requests = true
  try {
    const params = {}
    if (requestFilters.status) params.status = requestFilters.status
    const data = await listPamAccessRequests(params)
    requests.items = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载访问申请失败'))
  } finally {
    loading.requests = false
  }
}

function resetSessions() {
  sessionFilters.page = 1
  loadSessions()
}
function reloadActive() {
  loadSessions()
  loadRequests()
  loadJitGrants()
  if (activeTab.value === 'batch') loadBatchOperations()
  if (activeTab.value === 'approvals') loadApprovals()
  if (activeTab.value === 'tacacs') {
    loadTacacs()
    loadTacacsCollector()
  }
}
function onTabChange(name) {
  if (name === 'requests' && !requests.items.length) loadRequests()
  if (name === 'sessions' && !sessions.items.length) loadSessions()
  if (name === 'behavior' && !behaviorFlags.items.length) loadBehaviorFlags()
  if (name === 'jit' && !jitGrants.items.length) loadJitGrants()
  if (name === 'batch' && !batchOperations.items.length) loadBatchOperations()
  if (name === 'approvals' && !approvals.items.length) loadApprovals()
  if (name === 'deferred' && !deferredActions.items.length) loadDeferredActions()
  if (name === 'tacacs' && !tacacs.items.length) {
    loadTacacs()
    loadTacacsCollector()
  }
}

async function loadCommandEvents() {
  if (!detail.session?.id) return
  commandEvents.loading = true
  try {
    const data = await getPamSessionCommandEvents(detail.session.id, {
      limit: commandEvents.limit,
      offset: commandEvents.offset,
    })
    commandEvents.items = data?.items || []
    commandEvents.total = Number(data?.total || 0)
  } catch (error) {
    commandEvents.items = []
    commandEvents.total = 0
  } finally {
    commandEvents.loading = false
  }
}

function changeCommandEventPage(page) {
  commandEvents.offset = Math.max(0, (page - 1) * commandEvents.limit)
  loadCommandEvents()
}

async function openCommandRisk(row) {
  commandRisk.value = null
  commandRiskVisible.value = true
  try {
    const data = await getPamCommandRiskExplanation(row.id)
    commandRisk.value = data || {}
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '读取命令风险解释失败')
    commandRiskVisible.value = false
  }
}

async function openSession(row) {
  detail.visible = true
  detail.loading = true
  detail.session = null
  detail.commands = []
  detail.interventions = []
  detail.risk = null
  detail.summary = null
  commandEvents.items = []
  commandEvents.total = 0
  commandEvents.offset = 0
  try {
    const [session, commandData, interventionData, riskData, summaryData, eventData] = await Promise.all([
      getPamSession(row.id),
      getPamSessionCommands(row.id),
      listPamSessionInterventions(row.id),
      getPamSessionCommandRisk(row.id),
      getPamSessionSummary(row.id).catch(() => null),
      getPamSessionCommandEvents(row.id, { limit: commandEvents.limit, offset: 0 }).catch(() => null),
    ])
    detail.session = session || null
    detail.commands = commandData?.commands || []
    detail.interventions = interventionData?.items || []
    detail.risk = riskData || null
    detail.summary = summaryData || null
    commandEvents.items = eventData?.items || []
    commandEvents.total = Number(eventData?.total || 0)
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载会话详情失败'))
  } finally {
    detail.loading = false
  }
}

async function killSession(row) {
  try {
    await ElMessageBox.confirm(
      `确认强制关闭会话「${row.asset_hostname || row.id}」？该操作会记录审计事件。`,
      '强制关闭会话',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await killPamSession(row.id)
    ElMessage.success('会话已关闭')
    await loadSessions()
  } catch (error) {
    ElMessage.error(errorMessage(error, '关闭会话失败'))
  }
}

async function downloadRecording() {
  if (!detail.session?.id) return
  recordingLoading.value = true
  try {
    const blob = await getPamSessionRecording(detail.session.id)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `pam-recording-${detail.session.id}.cast`
    link.click()
    URL.revokeObjectURL(url)
  } catch (error) {
    ElMessage.error(errorMessage(error, '下载录像失败'))
  } finally {
    recordingLoading.value = false
  }
}

function openReplay(row) {
  const sessionId = row?.id || detail.session?.id
  if (!sessionId) return
  replayDialog.sessionId = sessionId
  replayDialog.title = `会话回放 · ${row?.asset_hostname || row?.target_hostname || sessionId}`
  replayDialog.visible = true
}

function openTakeover() {
  if (!detail.session?.id) return
  takeoverDialog.sessionId = detail.session.id
  takeoverDialog.title = `实时接管 · ${detail.session.asset_hostname || detail.session.target_hostname || detail.session.id}`
  takeoverDialog.visible = true
}

function openFiles() {
  if (!detail.session?.id) return
  filesDialog.sessionId = detail.session.id
  filesDialog.title = `会话文件传输 · ${detail.session.asset_hostname || detail.session.target_hostname || detail.session.id}`
  filesDialog.visible = true
}

function openIntervene(action) {
  if (!detail.session?.id) return
  const titles = { notify: '发送消息', pause: '暂停输入', resume: '恢复输入', terminate: '终止会话' }
  interveneDialog.sessionId = detail.session.id
  interveneDialog.action = action
  interveneDialog.message = ''
  interveneDialog.title = titles[action] || '会话干预'
  interveneDialog.visible = true
}

async function submitIntervene() {
  const action = interveneDialog.action
  if (action === 'notify' && !interveneDialog.message.trim()) {
    ElMessage.warning('请填写要发送的消息')
    return
  }
  interveneDialog.saving = true
  try {
    await intervenePamSession(interveneDialog.sessionId, {
      action,
      message: interveneDialog.message.trim(),
    })
    ElMessage.success('干预已执行并记录审计')
    interveneDialog.visible = false
    await Promise.all([loadSessions(), refreshDetailInterventions()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '执行会话干预失败'))
  } finally {
    interveneDialog.saving = false
  }
}

async function refreshDetailInterventions() {
  if (!detail.session?.id) return
  try {
    const data = await listPamSessionInterventions(detail.session.id)
    detail.interventions = data?.items || []
  } catch {
    detail.interventions = []
  }
}

function interventionLabel(action) {
  const labels = {
    notify: '发送消息',
    pause: '暂停输入',
    resume: '恢复输入',
    terminate: '终止会话',
    takeover: '开始接管',
    takeover_end: '结束接管',
  }
  return labels[action] || action || '-'
}

function interventionTag(action) {
  if (action === 'terminate') return 'danger'
  if (action === 'takeover' || action === 'pause' || action === 'notify') return 'warning'
  return 'primary'
}

function batchStateLabel(value) {
  const labels = {
    pending_approval: '待审批',
    approved: '已审批',
    running: '执行中',
    completed: '已完成',
    stopped: '已停止',
    cancelled: '已取消',
  }
  return labels[value] || value || '-'
}

function batchStateTag(value) {
  if (value === 'completed') return 'success'
  if (value === 'stopped' || value === 'cancelled') return 'danger'
  if (value === 'running') return 'warning'
  return 'info'
}

function riskCodeTag(value) {
  if (['L4', 'L3'].includes(String(value || '').toUpperCase())) return 'danger'
  if (String(value || '').toUpperCase() === 'L2') return 'warning'
  return 'success'
}

async function loadBatchOperations() {
  loading.batch = true
  try {
    const params = { page: batchFilters.page, page_size: batchFilters.page_size }
    if (batchFilters.state) params.state = batchFilters.state
    const data = await listPamBatchOperations(params)
    batchOperations.items = data?.items || []
    batchOperations.total = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载批量操作失败'))
  } finally {
    loading.batch = false
  }
}

function resetBatchOperations() {
  batchFilters.page = 1
  loadBatchOperations()
}

function openBatchDialog() {
  batchDialog.form = {
    target_ids: '',
    command_risk_score: 70,
    asset_criticality: 'normal',
    topology_impact: 0,
    concurrency: 1,
    canary_count: 1,
    failure_threshold: 0.1,
  }
  batchDialog.visible = true
}

async function submitBatch() {
  const targets = splitActions(batchDialog.form.target_ids)
  if (!targets.length) {
    ElMessage.warning('请填写至少一个目标 ID')
    return
  }
  batchDialog.saving = true
  try {
    await createPamBatchOperation({ ...batchDialog.form, target_ids: targets })
    ElMessage.success('批量操作已登记，状态为待审批')
    batchDialog.visible = false
    await loadBatchOperations()
  } catch (error) {
    ElMessage.error(errorMessage(error, '登记批量操作失败'))
  } finally {
    batchDialog.saving = false
  }
}

function openBatchProgress(row) {
  batchProgress.row = row
  batchProgress.completed_count = row.completed_count || 0
  batchProgress.failed_count = row.failed_count || 0
  batchProgress.visible = true
}

async function submitBatchProgress() {
  if (!batchProgress.row) return
  batchProgress.saving = true
  try {
    await updatePamBatchOperationProgress(batchProgress.row.id, {
      completed_count: batchProgress.completed_count,
      failed_count: batchProgress.failed_count,
    })
    ElMessage.success('进度已更新')
    batchProgress.visible = false
    await loadBatchOperations()
  } catch (error) {
    ElMessage.error(errorMessage(error, '更新批量操作进度失败'))
  } finally {
    batchProgress.saving = false
  }
}

async function loadTacacs() {
  loading.tacacs = true
  try {
    const params = { page: tacacsFilters.page, page_size: tacacsFilters.page_size }
    if (tacacsFilters.matched) params.matched = tacacsFilters.matched
    if (tacacsFilters.session_id.trim()) params.session_id = tacacsFilters.session_id.trim()
    const data = await listPamTacacs(params)
    tacacs.items = data?.items || []
    tacacs.total = data?.total || 0
    tacacs.mismatched = data?.mismatched || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 TACACS 对账失败'))
  } finally {
    loading.tacacs = false
  }
}

function resetTacacs() {
  tacacsFilters.page = 1
  loadTacacs()
}

function openTacacsDialog() {
  tacacsDialog.form = { session_id: '', command_event_id: '', nexora_action: '', external_action: '', metadata: '' }
  tacacsDialog.visible = true
}

async function submitTacacs() {
  const form = tacacsDialog.form
  if (!form.nexora_action.trim() || !form.external_action.trim()) {
    ElMessage.warning('请填写平台动作与外部审计动作')
    return
  }
  let metadata = {}
  if (form.metadata.trim()) {
    try {
      metadata = JSON.parse(form.metadata)
    } catch {
      ElMessage.warning('元数据必须是合法 JSON')
      return
    }
  }
  tacacsDialog.saving = true
  try {
    const payload = await reconcilePamTacacs({
      session_id: form.session_id.trim() || undefined,
      command_event_id: form.command_event_id.trim() || undefined,
      nexora_action: form.nexora_action.trim(),
      external_action: form.external_action.trim(),
      metadata,
    })
    ElMessage.success(payload?.matched ? '动作一致' : '动作不一致，已记录')
    tacacsDialog.visible = false
    await loadTacacs()
  } catch (error) {
    ElMessage.error(errorMessage(error, '提交 TACACS 对账失败'))
  } finally {
    tacacsDialog.saving = false
  }
}

function tacacsStateLabel(state) {
  if (state === 'matched') return '一致'
  if (state === 'mismatch') return '不一致'
  return '未匹配'
}

async function loadTacacsCollector() {
  try {
    const data = await getPamTacacsCollector()
    Object.assign(tacacsCollector, data || {})
  } catch {
    tacacsCollector.configured = false
  }
}

async function collectTacacs() {
  tacacsCollecting.value = true
  try {
    const payload = await collectPamTacacs()
    ElMessage.success(
      `采集完成：导入 ${payload?.imported ?? 0} 条，一致 ${payload?.matched ?? 0}，`
      + `不一致 ${payload?.mismatch ?? 0}，未匹配 ${payload?.unmatched ?? 0}`,
    )
    await Promise.all([
      loadTacacs(),
      loadTacacsCollector(),
      tacacsRecords.visible ? loadTacacsRecords() : Promise.resolve(),
    ])
  } catch (error) {
    ElMessage.error(errorMessage(error, 'TACACS 采集失败，请检查 NETOPS_TACACS_ACCOUNTING_FILE'))
  } finally {
    tacacsCollecting.value = false
  }
}

function openTacacsRecords() {
  tacacsRecords.visible = true
  tacacsRecords.page = 1
  loadTacacsRecords()
}

async function loadTacacsRecords() {
  tacacsRecords.loading = true
  try {
    const params = { page: tacacsRecords.page, page_size: tacacsRecords.page_size }
    if (tacacsRecords.state) params.state = tacacsRecords.state
    const data = await listPamTacacsRecords(params)
    tacacsRecords.items = data?.items || []
    tacacsRecords.total = data?.total || 0
    tacacsRecords.mismatched = data?.mismatched || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 TACACS 采集记录失败'))
  } finally {
    tacacsRecords.loading = false
  }
}

function resetTacacsRecords() {
  tacacsRecords.page = 1
  loadTacacsRecords()
}

async function exportSessions() {
  exporting.value = true
  try {
    const params = { ...sessionFilters }
    delete params.page
    delete params.page_size
    for (const key of ['search', 'status', 'access_level', 'connect_method', 'risk_level']) {
      if (!params[key]) delete params[key]
    }
    const blob = await exportPamSessions(params)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'pam_sessions.csv'
    link.click()
    URL.revokeObjectURL(url)
  } catch (error) {
    ElMessage.error(errorMessage(error, '导出会话失败'))
  } finally {
    exporting.value = false
  }
}

function openRequestDialog() {
  requestDialog.form = { asset_id: '', access_level: 'normal', reason: '' }
  requestDialog.assets = []
  requestDialog.visible = true
  loadAssets('')
}
async function loadAssets(search) {
  requestDialog.assetLoading = true
  try {
    const data = await listPamAssets({ search: search || '', limit: 50 })
    requestDialog.assets = data?.items || []
  } catch {
    requestDialog.assets = []
  } finally {
    requestDialog.assetLoading = false
  }
}
function searchAssets(keyword) {
  loadAssets(String(keyword || '').trim())
}
async function submitRequest() {
  const form = requestDialog.form
  if (!form.asset_id) {
    ElMessage.warning('请选择资产')
    return
  }
  requestDialog.saving = true
  try {
    const payload = await createPamAccessRequest({
      asset_id: form.asset_id,
      access_level: form.access_level,
      reason: form.reason,
    })
    ElMessage.success(payload?.status === 'pending' ? '申请已提交，等待审批' : '申请已通过，可立即访问')
    requestDialog.visible = false
    activeTab.value = 'requests'
    await loadRequests()
  } catch (error) {
    ElMessage.error(errorMessage(error, '提交访问申请失败'))
  } finally {
    requestDialog.saving = false
  }
}

function openReview(row, mode) {
  reviewDialog.row = row
  reviewDialog.mode = mode
  reviewDialog.form = { ttl_minutes: 5, comment: '' }
  reviewDialog.visible = true
}
async function submitReview() {
  if (!reviewDialog.row) return
  reviewDialog.saving = true
  try {
    if (reviewDialog.mode === 'approve') {
      await approvePamAccessRequest(reviewDialog.row.id, reviewDialog.form)
      ElMessage.success('访问申请已通过')
    } else {
      await rejectPamAccessRequest(reviewDialog.row.id, reviewDialog.form)
      ElMessage.success('访问申请已驳回')
    }
    reviewDialog.visible = false
    await loadRequests()
  } catch (error) {
    ElMessage.error(errorMessage(error, '处理访问申请失败'))
  } finally {
    reviewDialog.saving = false
  }
}

function splitActions(value) {
  return String(value || '')
    .split(/[,\n，]/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function scopeText(scope) {
  if (!scope || typeof scope !== 'object') return '不限'
  if (Array.isArray(scope.device_ids) && scope.device_ids.length) return `设备 ${scope.device_ids.length} 台`
  return '不限'
}

function jitStateLabel(row) {
  if (row.expired) return '已过期'
  if (row.state === 'active') return '生效中'
  if (row.state === 'revoked') return '已吊销'
  return row.state_label || row.state || '-'
}

function jitStateTag(row) {
  if (row.expired || row.state === 'expired') return 'info'
  if (row.state === 'active') return 'success'
  return 'danger'
}

function openJitDialog() {
  jitDialog.form = emptyJitForm()
  jitDialog.visible = true
}

async function submitJitGrant() {
  const form = jitDialog.form
  const allowed = splitActions(form.allowed_actions)
  if (!allowed.length) {
    ElMessage.warning('请至少填写一个允许动作')
    return
  }
  const scope = {}
  const deviceIds = splitActions(form.device_ids)
  if (deviceIds.length) scope.device_ids = deviceIds
  if (form.break_glass) {
    if (!form.reason.trim()) {
      ElMessage.warning('break-glass 授权必须填写原因')
      return
    }
    if (!/^\d{6}$/.test(form.mfa_code.trim())) {
      ElMessage.warning('break-glass 授权需要 6 位 MFA 动态码')
      return
    }
  }
  jitDialog.saving = true
  try {
    await createPamJitGrant({
      subject_user_id: form.subject_user_id.trim(),
      scope,
      allowed_actions: allowed,
      denied_actions: splitActions(form.denied_actions),
      reason: form.reason.trim(),
      starts_at: form.starts_at ? new Date(form.starts_at).toISOString() : '',
      ends_at: form.ends_at ? new Date(form.ends_at).toISOString() : '',
      break_glass: form.break_glass,
      mfa_code: form.break_glass ? form.mfa_code.trim() : '',
    })
    ElMessage.success('JIT 授权已创建')
    jitDialog.visible = false
    activeTab.value = 'jit'
    await loadJitGrants()
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建 JIT 授权失败'))
  } finally {
    jitDialog.saving = false
  }
}

function openJitCheck(row) {
  jitCheck.row = row
  jitCheck.action = ''
  jitCheck.result = ''
  jitCheck.visible = true
}

async function submitJitCheck() {
  if (!jitCheck.row) return
  if (!jitCheck.action.trim()) {
    ElMessage.warning('请填写要校验的动作')
    return
  }
  jitCheck.loading = true
  try {
    const result = await checkPamJitGrant(jitCheck.row.id, { action: jitCheck.action.trim() })
    jitCheck.result = JSON.stringify(result, null, 2)
  } catch (error) {
    ElMessage.error(errorMessage(error, '校验 JIT 授权失败'))
  } finally {
    jitCheck.loading = false
  }
}

async function revokeJit(row) {
  try {
    await ElMessageBox.confirm(`确认吊销「${row.subject_user_id || row.id}」的 JIT 授权？`, '吊销授权', { type: 'warning' })
  } catch {
    return
  }
  try {
    await revokePamJitGrant(row.id)
    ElMessage.success('授权已吊销')
    await loadJitGrants()
  } catch (error) {
    ElMessage.error(errorMessage(error, '吊销授权失败'))
  }
}

function openBreakGlassReview(row) {
  breakGlass.row = row
  breakGlass.accepted = true
  breakGlass.note = ''
  breakGlass.visible = true
}

async function submitBreakGlass() {
  if (!breakGlass.row) return
  breakGlass.saving = true
  try {
    await reviewPamBreakGlass(breakGlass.row.id, {
      accepted: breakGlass.accepted,
      note: breakGlass.note.trim(),
    })
    ElMessage.success('复核已提交')
    breakGlass.visible = false
    await loadJitGrants()
  } catch (error) {
    ElMessage.error(errorMessage(error, '提交复核失败'))
  } finally {
    breakGlass.saving = false
  }
}

onMounted(() => {
  loadSessions()
  loadRequests()
  loadJitGrants()
})
</script>

<style scoped>
.netops-pam-command {
  display: block;
  font-family: var(--el-font-family-mono, monospace);
  color: var(--el-text-color-primary);
  white-space: pre-wrap;
  word-break: break-all;
}
.netops-form-hint {
  margin-left: 10px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.pam-detail-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}
.pam-risk-summary {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}
</style>