<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><DocumentChecked /></el-icon></span>
          <h2>变更工单</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.total }}</div>
        <div class="stat-label">工单总数</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--warning': summary.my_todo_count > 0 }">
        <div class="stat-value">{{ summary.my_todo_count }}</div>
        <div class="stat-label">我的待办</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ activeCount }}</div>
        <div class="stat-label">审批完成/实施中</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.group_todo_count }}</div>
        <div class="stat-label">组待办</div>
      </div>
    </div>

    <div v-if="hasReminders" class="netops-change-reminder">
      <span class="netops-change-reminder-label"><el-icon><Bell /></el-icon> 提醒</span>
      <span>我的待办 {{ reminders.my_todo_count }}</span>
      <span>组待办 {{ reminders.group_todo_count }}</span>
      <span v-if="reminders.result_review_pending.length">待实施复核 {{ reminders.result_review_pending.length }}</span>
      <span v-if="reminders.upcoming.length">24 小时内开始 {{ reminders.upcoming.length }}</span>
      <span>已收藏 {{ reminders.bookmark_count }}</span>
      <el-button link type="primary" size="small" @click="reminderDialog.visible = true">查看</el-button>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">网络变更</span>
          <span class="toolbar-desc">申请人不能审批自己的工单；最终审批只授予管理员。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.list" @click="reload">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button
            :loading="loading.export"
            title="按当前筛选流式导出，单次最多 50000 行"
            @click="exportOrders"
          >
            <el-icon><Download /></el-icon>
            导出
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openCreate">新建变更</el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.search" clearable placeholder="搜索工单号 / 标题" style="width: 220px" @keyup.enter="resetList" />
          <el-select v-model="filters.status" clearable placeholder="状态" style="width: 140px">
            <el-option v-for="(label, value) in statusLabels" :key="value" :label="label" :value="value" />
          </el-select>
          <el-select v-model="filters.priority" clearable placeholder="优先级" style="width: 120px">
            <el-option label="高" value="high" />
            <el-option label="中" value="medium" />
            <el-option label="低" value="low" />
          </el-select>
          <el-checkbox v-model="onlyBookmarks" @change="resetList">只看收藏</el-checkbox>
          <el-button type="primary" :loading="loading.list" @click="resetList">查询</el-button>
        </div>
        <div v-if="canManage && selectedRows.length" class="workbench-toolbar-right">
          <span class="netops-change-selection">已选 {{ selectedRows.length }} 条</span>
          <el-button size="small" type="primary" plain @click="openBulk">批量流转</el-button>
          <el-button size="small" link @click="clearSelection">清除</el-button>
        </div>
      </div>

      <el-table
        ref="orderTableRef"
        v-loading="loading.list"
        :data="orders.items"
        row-key="id"
        stripe
        empty-text="没有符合条件的变更工单"
        @selection-change="handleSelectionChange"
      >
        <el-table-column v-if="canManage" type="selection" width="44" reserve-selection />
        <el-table-column width="44" align="center">
          <template #default="{ row }">
            <el-button link size="small" :disabled="!canManage" :title="isBookmarked(row.id) ? '取消收藏' : '收藏'" @click="toggleBookmark(row)">
              <el-icon :class="{ 'is-bookmarked': isBookmarked(row.id) }">
                <StarFilled v-if="isBookmarked(row.id)" />
                <Star v-else />
              </el-icon>
            </el-button>
          </template>
        </el-table-column>
        <el-table-column label="工单" min-width="260">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name" @click="openDetail(row)">{{ row.title }}</span>
              <span class="netops-device-sub">{{ row.order_number }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="类型 / 优先级" min-width="150">
          <template #default="{ row }">
            <span>{{ typeLabel(row.order_type) }}</span>
            <span class="netops-device-sub">{{ priorityLabel(row.priority) }} · 风险 {{ riskLabel(row.risk_level) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="申请人" width="130">
          <template #default="{ row }">{{ row.requester_username || '-' }}</template>
        </el-table-column>
        <el-table-column label="计划窗口" min-width="190">
          <template #default="{ row }">
            <span>{{ formatTime(row.scheduled_start) }}</span>
            <span class="netops-device-sub">{{ formatTime(row.scheduled_end) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <el-button v-if="canReview(row)" link type="warning" size="small" @click="openResultReview(row)">实施复核</el-button>
            <el-button v-else-if="canManage" link type="primary" size="small" @click="openTransition(row)">流转</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="netops-change-pager">
        <el-pagination
          background
          layout="total, prev, pager, next"
          :total="orders.total"
          :current-page="orders.page"
          :page-size="orders.pageSize"
          @current-change="changePage"
        />
      </div>
    </div>

    <el-drawer v-model="detail.visible" size="62%" :destroy-on-close="true">
      <template #header>
        <div class="netops-drawer-title">
          <span>{{ detail.order?.title || '变更详情' }}</span>
          <el-tag v-if="detail.order" size="small" :type="statusTagType(detail.order.status)">
            {{ statusLabel(detail.order.status) }}
          </el-tag>
        </div>
      </template>
      <div v-loading="loading.detail">
        <template v-if="detail.order">
          <el-tabs v-model="detail.tab">
            <el-tab-pane label="概览" name="info">
              <el-descriptions :column="3" border size="small">
                <el-descriptions-item label="工单号">{{ detail.order.order_number }}</el-descriptions-item>
                <el-descriptions-item label="类型">{{ typeLabel(detail.order.order_type) }}</el-descriptions-item>
                <el-descriptions-item label="优先级">{{ priorityLabel(detail.order.priority) }}</el-descriptions-item>
                <el-descriptions-item label="风险等级">{{ riskLabel(detail.order.risk_level) }}</el-descriptions-item>
                <el-descriptions-item label="申请人">{{ detail.order.requester_username || '-' }}</el-descriptions-item>
                <el-descriptions-item label="实施窗口">
                  {{ formatTime(detail.order.scheduled_start) }} ~ {{ formatTime(detail.order.scheduled_end) }}
                </el-descriptions-item>
                <el-descriptions-item label="初审人">{{ detail.order.assigned_initial_reviewer_username || '-' }}</el-descriptions-item>
                <el-descriptions-item label="终审人">{{ detail.order.assigned_final_approver_username || '-' }}</el-descriptions-item>
                <el-descriptions-item label="创建时间">{{ formatTime(detail.order.created_at) }}</el-descriptions-item>
                <el-descriptions-item label="说明" :span="3">{{ detail.order.description || '-' }}</el-descriptions-item>
                <el-descriptions-item label="回滚方案" :span="3">{{ detail.order.rollback_plan || '-' }}</el-descriptions-item>
                <el-descriptions-item label="实施结果" :span="3">
                  {{ detail.order.result_summary || '-' }}
                </el-descriptions-item>
              </el-descriptions>

              <div class="netops-change-section">
                <div class="netops-platform-section-head"><span class="title">目标设备</span></div>
                <pre class="netops-change-json">{{ prettyJson(detail.order.target_devices) }}</pre>
              </div>
              <div class="netops-change-section">
                <div class="netops-platform-section-head"><span class="title">变更命令</span></div>
                <pre class="netops-change-json">{{ prettyJson(detail.order.commands) }}</pre>
              </div>
            </el-tab-pane>

            <el-tab-pane :label="`附件 (${detail.attachments.length})`" name="attachments">
              <div class="netops-change-upload-row">
                <el-upload
                  v-if="canManage"
                  action="#"
                  :show-file-list="false"
                  :before-upload="checkAttachment"
                  :http-request="uploadAttachment"
                >
                  <el-button size="small" :loading="loading.upload">
                    <el-icon><Upload /></el-icon>
                    上传附件
                  </el-button>
                </el-upload>
                <span class="netops-change-hint">支持 pdf / 图片 / 文本 / Office / zip，单个不超过 10 MB</span>
              </div>
              <el-table :data="detail.attachments" size="small" empty-text="暂无附件">
                <el-table-column prop="file_name" label="文件名" min-width="220" show-overflow-tooltip />
                <el-table-column label="大小" width="100">
                  <template #default="{ row }">{{ formatBytes(row.file_size) }}</template>
                </el-table-column>
                <el-table-column label="上传人" width="130">
                  <template #default="{ row }">{{ row.uploaded_by || '-' }}</template>
                </el-table-column>
                <el-table-column label="上传时间" min-width="160">
                  <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
                </el-table-column>
                <el-table-column label="操作" width="120" fixed="right">
                  <template #default="{ row }">
                    <el-button v-if="isPreviewable(row.file_name)" link type="primary" size="small" @click="previewAttachment(row)">预览</el-button>
                    <el-button link type="primary" size="small" @click="downloadAttachment(row)">下载</el-button>
                    <el-button v-if="canManage" link type="danger" size="small" @click="removeAttachment(row)">删除</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </el-tab-pane>

            <el-tab-pane label="实施与验证" name="implementation">
              <el-descriptions :column="2" border size="small">
                <el-descriptions-item label="实施人">
                  {{ implementerLabel(detail.order) }}
                </el-descriptions-item>
                <el-descriptions-item label="终审人">
                  {{ detail.order.final_approver_username || detail.order.approver_username || '-' }}
                </el-descriptions-item>
                <el-descriptions-item label="实际开始">{{ formatTime(detail.order.actual_start) }}</el-descriptions-item>
                <el-descriptions-item label="实际结束">{{ formatTime(detail.order.actual_end) }}</el-descriptions-item>
                <el-descriptions-item label="审批快照" :span="2">
                  <span v-if="approvalSnapshot(detail.order).hash" class="netops-change-mono">
                    v{{ approvalSnapshot(detail.order).version }} · {{ approvalSnapshot(detail.order).hash.slice(0, 16) }}…
                  </span>
                  <span v-else>未记录审批快照</span>
                </el-descriptions-item>
                <el-descriptions-item label="紧急复核" :span="2">
                  <template v-if="detail.order.order_type === 'emergency'">
                    <el-tag size="small" :type="emergencyTagType(detail.order.emergency_review_status)">
                      {{ emergencyReviewLabel(detail.order.emergency_review_status) }}
                    </el-tag>
                    <span v-if="detail.order.emergency_review_note" class="netops-change-hint">
                      {{ detail.order.emergency_review_note }}
                    </span>
                  </template>
                  <span v-else>-</span>
                </el-descriptions-item>
              </el-descriptions>

              <div v-if="canManage && !isTerminalStatus(detail.order.status)" class="netops-change-action-row">
                <el-button size="small" @click="openAssignment(detail.order, 'assign')">指派实施人</el-button>
                <el-button
                  v-if="!implementerId(detail.order)"
                  size="small"
                  @click="openAssignment(detail.order, 'claim')"
                >
                  接手工单
                </el-button>
                <el-button
                  v-else-if="implementerId(detail.order) !== currentUserId"
                  size="small"
                  @click="openAssignment(detail.order, 'transfer')"
                >
                  转派实施人
                </el-button>
                <el-upload
                  action="#"
                  :show-file-list="false"
                  :before-upload="checkControlSheet"
                  :http-request="uploadControlSheet"
                >
                  <el-button size="small" :loading="loading.controlSheet">上传控制表</el-button>
                </el-upload>
                <el-button
                  v-if="canReviewEmergency(detail.order)"
                  size="small"
                  type="warning"
                  @click="openEmergencyReview(detail.order)"
                >
                  紧急变更复核
                </el-button>
              </div>
              <div v-if="canManage" class="netops-change-hint">
                变更控制表支持 PDF / Word / Excel，单个不超过 20 MB；审批后上传会让原审批失效并退回初审。
              </div>

              <div class="netops-change-section">
                <div class="netops-platform-section-head">
                  <span class="title">验证记录 ({{ verificationRecords.length }})</span>
                  <el-button
                    v-if="canRecordVerification"
                    size="small"
                    @click="openVerification(detail.order)"
                  >
                    记录验证
                  </el-button>
                </div>
                <el-table :data="verificationRecords" size="small" empty-text="暂无验证记录">
                  <el-table-column label="类型" width="100">
                    <template #default="{ row }">
                      {{ row.kind === 'business' ? '业务验证' : '技术验证' }}
                    </template>
                  </el-table-column>
                  <el-table-column label="结论" width="90">
                    <template #default="{ row }">
                      <el-tag size="small" :type="row.result === 'passed' ? 'success' : 'danger'">
                        {{ row.result === 'passed' ? '通过' : '未通过' }}
                      </el-tag>
                    </template>
                  </el-table-column>
                  <el-table-column prop="actor_username" label="验证人" width="120" />
                  <el-table-column prop="summary" label="说明" min-width="200" show-overflow-tooltip />
                  <el-table-column label="时间" min-width="160">
                    <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
                  </el-table-column>
                </el-table>
              </div>

              <div class="netops-change-section">
                <div class="netops-platform-section-head">
                  <span class="title">执行与回滚事实</span>
                </div>
                <el-timeline v-if="executionFacts.length">
                  <el-timeline-item
                    v-for="(fact, index) in executionFacts"
                    :key="`${fact.created_at}-${index}`"
                    :timestamp="formatTime(fact.created_at)"
                    placement="top"
                  >
                    <div class="netops-change-fact">
                      <span class="netops-change-mono">{{ fact.kind || 'execution' }}</span>
                      <span>{{ fact.summary || fact.status || '-' }}</span>
                    </div>
                  </el-timeline-item>
                </el-timeline>
                <div v-else class="netops-change-empty">暂无 Playbook 执行或回滚记录</div>
              </div>
            </el-tab-pane>

            <el-tab-pane label="时间线" name="timeline">
              <el-timeline v-if="detail.timeline.length">
                <el-timeline-item
                  v-for="event in detail.timeline"
                  :key="event.id"
                  :timestamp="formatTime(event.created_at)"
                  placement="top"
                >
                  <div class="netops-change-comment">
                    <div class="netops-change-comment-head">
                      <span>{{ event.actor_username || '系统' }}</span>
                      <el-tag size="small" type="info">{{ event.event_type || '-' }}</el-tag>
                    </div>
                    <div class="netops-change-comment-body">{{ event.summary || '-' }}</div>
                  </div>
                </el-timeline-item>
              </el-timeline>
              <div v-else class="netops-change-empty">暂无审计事件</div>
            </el-tab-pane>

            <el-tab-pane :label="`意见 (${detail.comments.length})`" name="comments">
              <el-timeline v-if="detail.comments.length">
                <el-timeline-item
                  v-for="comment in detail.comments"
                  :key="comment.id"
                  :timestamp="formatTime(comment.created_at)"
                  placement="top"
                >
                  <div class="netops-change-comment">
                    <div class="netops-change-comment-head">
                      <span>{{ comment.author_username || '-' }}</span>
                      <el-tag size="small" :type="commentTypeMeta(comment.comment_type).type">
                        {{ commentTypeMeta(comment.comment_type).label }}
                      </el-tag>
                    </div>
                    <div class="netops-change-comment-body">{{ comment.content }}</div>
                  </div>
                </el-timeline-item>
              </el-timeline>
              <div v-else class="netops-change-empty">暂无审批意见</div>
              <div v-if="canManage" class="netops-change-comment-form">
                <el-input
                  v-model="detail.commentDraft"
                  type="textarea"
                  :rows="3"
                  maxlength="4000"
                  show-word-limit
                  placeholder="补充审批意见或处理说明"
                />
                <div class="netops-change-comment-actions">
                  <el-button type="primary" size="small" :loading="loading.comment" :disabled="!detail.commentDraft.trim()" @click="submitComment">
                    提交意见
                  </el-button>
                </div>
              </div>
            </el-tab-pane>
          </el-tabs>
        </template>
      </div>
      <template #footer>
        <el-button @click="detail.visible = false">关闭</el-button>
        <el-button v-if="canManage && detail.order" @click="openSaveTemplate(detail.order)">存为模板</el-button>
        <el-button v-if="canReview(detail.order)" type="warning" @click="openResultReview(detail.order)">实施复核</el-button>
        <el-button v-if="canManage && detail.order && !isResultReviewStatus(detail.order.status)" type="primary" @click="openTransition(detail.order)">状态流转</el-button>
      </template>
    </el-drawer>

    <el-dialog v-model="createDialog.visible" title="新建变更工单" width="680px">
      <el-form label-width="100px">
        <el-form-item label="使用模板">
          <el-select v-model="createDialog.templateId" clearable placeholder="可选：套用已有模板" style="width: 100%" @change="applyTemplate">
            <el-option v-for="template in templates" :key="template.id" :label="template.name" :value="template.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="标题" required>
          <el-input v-model="createDialog.title" maxlength="256" placeholder="一句话描述本次变更" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="createDialog.description" type="textarea" :rows="3" placeholder="变更背景、影响范围与验证方式" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="createDialog.orderType" style="width: 100%">
            <el-option label="配置变更" value="config_change" />
            <el-option label="紧急变更" value="emergency" />
            <el-option label="例行维护" value="maintenance" />
          </el-select>
        </el-form-item>
        <el-form-item label="优先级">
          <el-select v-model="createDialog.priority" style="width: 100%">
            <el-option label="高" value="high" />
            <el-option label="中" value="medium" />
            <el-option label="低" value="low" />
          </el-select>
        </el-form-item>
        <el-form-item label="风险等级">
          <el-select v-model="createDialog.riskLevel" style="width: 100%">
            <el-option label="高" value="high" />
            <el-option label="中" value="medium" />
            <el-option label="低" value="low" />
          </el-select>
        </el-form-item>
        <el-form-item label="初审人">
          <el-input v-model="createDialog.initialReviewer" maxlength="128" placeholder="初审人用户名（提交初审前必填）" />
        </el-form-item>
        <el-form-item label="终审人">
          <el-input v-model="createDialog.finalApprover" maxlength="128" placeholder="终审人用户名（可选）" />
        </el-form-item>
        <el-form-item label="计划开始">
          <el-date-picker v-model="createDialog.scheduledStart" type="datetime" value-format="YYYY-MM-DDTHH:mm:ssZ" placeholder="可选" style="width: 100%" />
        </el-form-item>
        <el-form-item label="计划结束">
          <el-date-picker v-model="createDialog.scheduledEnd" type="datetime" value-format="YYYY-MM-DDTHH:mm:ssZ" placeholder="可选" style="width: 100%" />
        </el-form-item>
        <el-form-item label="回滚方案">
          <el-input v-model="createDialog.rollbackPlan" type="textarea" :rows="2" placeholder="失败时的回滚步骤" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="createDialog.saving" @click="submitCreate">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="transitionDialog.visible" title="状态流转" width="460px">
      <el-form label-width="90px">
        <el-form-item label="当前状态">
          <el-tag size="small" :type="statusTagType(transitionDialog.current)">{{ statusLabel(transitionDialog.current) }}</el-tag>
        </el-form-item>
        <el-form-item label="目标状态">
          <el-select v-model="transitionDialog.next" style="width: 100%" placeholder="选择目标状态">
            <el-option v-for="value in nextStatuses" :key="value" :label="statusLabels[value] || value" :value="value" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="transitionDialog.next === 'implementing'" label="MFA 动态码" required>
          <el-input
            v-model="transitionDialog.mfaCode"
            maxlength="8"
            placeholder="输入当前账号的动态验证码"
            autocomplete="one-time-code"
          />
        </el-form-item>
        <el-form-item label="审批意见">
          <el-input v-model="transitionDialog.comment" type="textarea" :rows="3" maxlength="4000" placeholder="可选：填写审批或处理意见" />
        </el-form-item>
      </el-form>
      <el-alert
        v-if="transitionDialog.next === 'implementing'"
        type="warning"
        :closable="false"
        show-icon
        title="开始实施会消费一次性执行授权：仅指定实施人可操作，终审人不能实施，且必须处于变更窗口内。"
      />
      <el-alert
        v-if="!nextStatuses.length"
        type="info"
        :closable="false"
        show-icon
        title="当前状态没有可用的通用流转；实施复核请使用「实施复核」操作。"
      />
      <template #footer>
        <el-button @click="transitionDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="transitionDialog.saving" :disabled="!transitionDialog.next" @click="submitTransition">确认流转</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="resultDialog.visible" title="实施复核" width="520px">
      <el-form label-width="90px">
        <el-form-item label="复核结论" required>
          <el-radio-group v-model="resultDialog.decision">
            <el-radio label="pass">通过</el-radio>
            <el-radio label="fail">不通过</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="结果摘要" required>
          <el-input v-model="resultDialog.summary" type="textarea" :rows="3" maxlength="4000" placeholder="验证结果与关键指标" />
        </el-form-item>
        <el-form-item label="复核意见">
          <el-input v-model="resultDialog.comment" type="textarea" :rows="2" maxlength="4000" placeholder="可选：补充说明" />
        </el-form-item>
      </el-form>
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="复核通过将进入下一阶段或直接完成；不通过会标记为失败。"
      />
      <template #footer>
        <el-button @click="resultDialog.visible = false">取消</el-button>
        <el-button type="warning" :loading="resultDialog.saving" :disabled="!resultDialog.summary.trim()" @click="submitResultReview">提交复核</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="assignmentDialog.visible"
      :title="assignmentDialog.action === 'claim' ? '接手工单' : (assignmentDialog.action === 'transfer' ? '转派实施人' : '指派实施人')"
      width="480px"
    >
      <el-form label-width="96px">
        <el-form-item v-if="assignmentDialog.action !== 'claim'" label="实施人" required>
          <el-select v-model="assignmentDialog.implementerId" filterable style="width: 100%" placeholder="选择活跃账号">
            <el-option
              v-for="option in assignmentOptions"
              :key="option.id"
              :label="`${option.username}${option.display_name ? ' · ' + option.display_name : ''}`"
              :value="option.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="原因" :required="assignmentDialog.action === 'transfer'">
          <el-input
            v-model="assignmentDialog.reason"
            type="textarea"
            :rows="2"
            maxlength="2000"
            placeholder="转派必须填写原因"
          />
        </el-form-item>
      </el-form>
      <el-alert
        v-if="assignmentNeedsReapproval"
        type="warning"
        :closable="false"
        show-icon
        title="该工单已审批，更改实施人会让原审批失效并退回初审。"
      />
      <template #footer>
        <el-button @click="assignmentDialog.visible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="assignmentDialog.saving"
          :disabled="assignmentDialog.action !== 'claim' && !assignmentDialog.implementerId"
          @click="submitAssignment"
        >
          确认
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="verificationDialog.visible" title="记录验证" width="500px">
      <el-form label-width="96px">
        <el-form-item label="验证类型" required>
          <el-radio-group v-model="verificationDialog.kind">
            <el-radio label="technical">技术验证</el-radio>
            <el-radio label="business">业务验证</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="结论" required>
          <el-radio-group v-model="verificationDialog.result">
            <el-radio label="passed">通过</el-radio>
            <el-radio label="failed">未通过</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="验证说明" required>
          <el-input
            v-model="verificationDialog.summary"
            type="textarea"
            :rows="3"
            maxlength="4000"
            placeholder="验证范围、关键指标与结论"
          />
        </el-form-item>
      </el-form>
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="技术验证人必须独立于实施人；业务验证只能由申请人或控制表指定的业务确认人提交。"
      />
      <template #footer>
        <el-button @click="verificationDialog.visible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="verificationDialog.saving"
          :disabled="!verificationDialog.summary.trim()"
          @click="submitVerification"
        >
          提交
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="emergencyDialog.visible" title="紧急变更事后复核" width="480px">
      <el-form label-width="96px">
        <el-form-item label="复核结论" required>
          <el-radio-group v-model="emergencyDialog.outcome">
            <el-radio label="accepted">通过</el-radio>
            <el-radio label="follow_up_required">需要跟进</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="复核说明" required>
          <el-input
            v-model="emergencyDialog.note"
            type="textarea"
            :rows="3"
            maxlength="4000"
            placeholder="紧急变更执行情况与后续改进"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="emergencyDialog.visible = false">取消</el-button>
        <el-button
          type="warning"
          :loading="emergencyDialog.saving"
          :disabled="!emergencyDialog.note.trim()"
          @click="submitEmergencyReview"
        >
          提交复核
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="templateDialog.visible" title="存为模板" width="480px">
      <el-form label-width="90px">
        <el-form-item label="模板名称" required>
          <el-input v-model="templateDialog.name" maxlength="256" placeholder="例如：核心交换机配置变更" />
        </el-form-item>
        <el-form-item label="模板说明">
          <el-input v-model="templateDialog.description" type="textarea" :rows="2" maxlength="4000" placeholder="可选" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="templateDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="templateDialog.saving" :disabled="!templateDialog.name.trim()" @click="submitSaveTemplate">保存模板</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="bulkDialog.visible" title="批量流转" width="460px">
      <el-form label-width="90px">
        <el-form-item label="工单数量">{{ bulkDialog.ids.length }} 条</el-form-item>
        <el-form-item label="目标状态">
          <el-select v-model="bulkDialog.next" style="width: 100%" placeholder="选择目标状态">
            <el-option v-for="value in bulkNextStatuses" :key="value" :label="statusLabels[value] || value" :value="value" />
          </el-select>
        </el-form-item>
      </el-form>
      <el-alert
        v-if="!bulkNextStatuses.length"
        type="warning"
        :closable="false"
        show-icon
        title="所选工单没有共同可用的流转目标，请减少或更换选择。"
      />
      <template #footer>
        <el-button @click="bulkDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="bulkDialog.saving" :disabled="!bulkDialog.next" @click="submitBulk">执行流转</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="preview.visible"
      :title="`附件预览 · ${preview.name}`"
      width="76%"
      top="6vh"
      @closed="closePreview"
    >
      <div v-loading="preview.loading" class="netops-change-preview">
        <img v-if="preview.kind === 'image' && preview.url" :src="preview.url" :alt="preview.name" />
        <iframe
          v-else-if="preview.kind === 'pdf' && preview.url"
          :src="preview.url"
          title="PDF 附件预览"
        ></iframe>
        <pre v-else-if="preview.kind === 'text'">{{ preview.text }}</pre>
      </div>
    </el-dialog>

    <el-dialog v-model="reminderDialog.visible" title="工单提醒" width="560px">
      <div class="netops-change-reminder-block">
        <div class="netops-platform-section-head"><span class="title">待实施复核</span></div>
        <div v-if="!reminders.result_review_pending.length" class="netops-change-empty">暂无待复核工单</div>
        <div v-for="item in reminders.result_review_pending" :key="item.id" class="netops-change-reminder-item">
          <span class="netops-change-reminder-title" @click="openDetail(item)">{{ item.title }}</span>
          <span class="netops-device-sub">{{ item.order_number }} · {{ item.reason }}</span>
        </div>
      </div>
      <div class="netops-change-reminder-block">
        <div class="netops-platform-section-head"><span class="title">24 小时内开始</span></div>
        <div v-if="!reminders.upcoming.length" class="netops-change-empty">暂无即将开始的工单</div>
        <div v-for="item in reminders.upcoming" :key="item.id" class="netops-change-reminder-item">
          <span class="netops-change-reminder-title" @click="openDetail(item)">{{ item.title }}</span>
          <span class="netops-device-sub">{{ item.order_number }} · {{ formatTime(item.scheduled_start) }}</span>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Bell,
  DocumentChecked,
  Download,
  RefreshRight,
  Star,
  StarFilled,
  Upload,
} from '@element-plus/icons-vue'
import {
  addChangeOrderComment,
  assignChangeOrderImplementer,
  bulkTransitionChangeOrders,
  createChangeOrder,
  createChangeOrderTemplate,
  deleteChangeOrderAttachment,
  downloadChangeOrderAttachment,
  exportChangeOrders,
  getChangeOrder,
  getChangeOrderAssignmentOptions,
  getChangeOrderReminders,
  getChangeOrderSummary,
  getChangeOrderTimeline,
  previewChangeOrderAttachment,
  listChangeOrderAttachments,
  listChangeOrderBookmarks,
  listChangeOrderComments,
  listChangeOrders,
  listChangeOrderTemplates,
  recordChangeOrderVerification,
  reviewChangeOrderEmergency,
  reviewChangeOrderResult,
  toggleChangeOrderBookmark,
  transitionChangeOrder,
  uploadChangeOrderAttachment,
  uploadChangeOrderControlSheet,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
const ALLOWED_ATTACHMENT_EXTENSIONS = [
  'pdf', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'txt', 'log', 'csv',
  'xls', 'xlsx', 'doc', 'docx', 'ppt', 'pptx', 'zip',
]
const PREVIEW_IMAGE_EXTENSIONS = ['png', 'jpg', 'jpeg', 'gif', 'webp']
const PREVIEW_TEXT_EXTENSIONS = ['txt', 'log', 'csv']
const RESULT_REVIEW_STATUSES = ['implementation_review', 'implementation_result_review']

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.change.manage'))

const statusLabels = {
  draft: '草稿',
  initial_review: '初审中',
  final_review: '终审中',
  approved: '审批完成',
  implementing: '实施中',
  implementation_review: '实施复核中',
  implementation_result_review: '实施结果初审中',
  completed: '完成',
  rollback_in_progress: '回溯中',
  rolled_back: '已回溯',
  rejected: '已驳回',
  failed: '执行失败',
  cancelled: '已取消',
}
const allowedTransitions = {
  draft: ['initial_review', 'cancelled'],
  initial_review: ['final_review', 'rejected', 'cancelled'],
  final_review: ['approved', 'rejected', 'cancelled', 'initial_review'],
  approved: ['implementing', 'cancelled'],
  implementing: ['completed', 'implementation_review', 'failed', 'rollback_in_progress', 'cancelled'],
  rollback_in_progress: ['rolled_back', 'failed'],
  failed: ['implementation_review', 'rollback_in_progress', 'cancelled'],
  implementation_review: ['completed', 'implementation_result_review'],
  implementation_result_review: ['completed', 'failed'],
  rejected: ['draft', 'cancelled'],
  pending: ['approved', 'rejected', 'cancelled'],
  executing: ['completed', 'failed', 'rollback_in_progress', 'cancelled'],
}

const loading = reactive({
  list: false, detail: false, export: false, upload: false, comment: false, controlSheet: false,
})
const summary = reactive({ total: 0, my_todo_count: 0, group_todo_count: 0, by_status: {} })
const reminders = reactive({
  my_todo_count: 0,
  group_todo_count: 0,
  bookmark_count: 0,
  upcoming: [],
  result_review_pending: [],
})
const orders = reactive({ items: [], total: 0, page: 1, pageSize: 20 })
const filters = reactive({ search: '', status: '', priority: '' })
const onlyBookmarks = ref(false)
const bookmarkIds = ref(new Set())
const templates = ref([])
const selectedRows = ref([])
const orderTableRef = ref(null)
const detail = reactive({
  visible: false,
  order: null,
  tab: 'info',
  attachments: [],
  comments: [],
  timeline: [],
  commentDraft: '',
})
const preview = reactive({
  visible: false,
  loading: false,
  name: '',
  kind: '',
  url: '',
  text: '',
})

function attachmentExtension(name) {
  const value = String(name || '')
  return value.includes('.') ? value.split('.').pop().toLowerCase() : ''
}

function isPreviewable(name) {
  const extension = attachmentExtension(name)
  return ['pdf', ...PREVIEW_IMAGE_EXTENSIONS, ...PREVIEW_TEXT_EXTENSIONS].includes(extension)
}

function previewKind(name) {
  const extension = attachmentExtension(name)
  if (extension === 'pdf') return 'pdf'
  if (PREVIEW_IMAGE_EXTENSIONS.includes(extension)) return 'image'
  if (PREVIEW_TEXT_EXTENSIONS.includes(extension)) return 'text'
  return ''
}

async function previewAttachment(row) {
  if (!detail.order?.id) return
  const kind = previewKind(row.file_name)
  if (!kind) {
    ElMessage.warning('该附件类型不支持在线预览，请下载后查看')
    return
  }
  Object.assign(preview, {
    visible: true,
    loading: true,
    name: row.file_name || '附件',
    kind,
    url: '',
    text: '',
  })
  try {
    const blob = await previewChangeOrderAttachment(detail.order.id, row.id)
    if (kind === 'text') {
      preview.text = await blob.text()
    } else {
      preview.url = URL.createObjectURL(blob)
    }
  } catch (error) {
    preview.visible = false
  } finally {
    preview.loading = false
  }
}

function closePreview() {
  if (preview.url) URL.revokeObjectURL(preview.url)
  Object.assign(preview, { visible: false, loading: false, name: '', kind: '', url: '', text: '' })
}
const createDialog = reactive({
  visible: false,
  saving: false,
  templateId: '',
  title: '',
  description: '',
  orderType: 'config_change',
  priority: 'medium',
  riskLevel: 'low',
  initialReviewer: '',
  finalApprover: '',
  scheduledStart: '',
  scheduledEnd: '',
  rollbackPlan: '',
  targetDevices: [],
  commands: [],
})
const transitionDialog = reactive({
  visible: false, saving: false, orderId: '', current: '', next: '', comment: '', mfaCode: '',
})
const resultDialog = reactive({ visible: false, saving: false, order: null, decision: 'pass', summary: '', comment: '' })
const assignmentDialog = reactive({
  visible: false, saving: false, order: null, action: 'assign', implementerId: '', reason: '',
})
const verificationDialog = reactive({
  visible: false, saving: false, order: null, kind: 'technical', result: 'passed', summary: '',
})
const emergencyDialog = reactive({
  visible: false, saving: false, order: null, outcome: 'accepted', note: '',
})
const assignmentOptions = ref([])
const currentUserId = computed(() => String(authStore.currentUser?.id || authStore.currentUser?.user_id || ''))
const assignmentNeedsReapproval = computed(() => {
  const order = assignmentDialog.order
  if (!order) return false
  const detail = order.result_detail || {}
  return Boolean(
    detail.approval_snapshot_hash
    || ['approved', 'implementing', 'failed', 'final_review'].includes(order.status),
  )
})
const verificationRecords = computed(() => {
  const records = detail.order?.result_detail?.verification_records
  return Array.isArray(records) ? records.slice().reverse() : []
})
const canRecordVerification = computed(() => (
  canManage.value && ['implementing', 'failed', 'rollback_in_progress', 'rolled_back']
    .includes(String(detail.order?.status || ''))
))
const executionFacts = computed(() => {
  const resultDetail = detail.order?.result_detail || {}
  const events = []
  for (const item of resultDetail.playbook_execution_events || []) {
    if (item && typeof item === 'object') events.push({ ...item, kind: 'playbook' })
  }
  for (const item of resultDetail.rollback_events || []) {
    if (item && typeof item === 'object') events.push({ ...item, kind: 'rollback' })
  }
  return events
    .slice()
    .sort((a, b) => String(a.created_at || '').localeCompare(String(b.created_at || '')))
})
const templateDialog = reactive({ visible: false, saving: false, name: '', description: '', order: null })
const bulkDialog = reactive({ visible: false, saving: false, ids: [], next: '' })
const reminderDialog = reactive({ visible: false })

const nextStatuses = computed(() => (
  (allowedTransitions[transitionDialog.current] || [])
    .filter((status) => !RESULT_REVIEW_STATUSES.includes(status))
))
const activeCount = computed(() => Number(summary.by_status?.approved || 0) + Number(summary.by_status?.implementing || 0))
const hasReminders = computed(() => (
  reminders.my_todo_count > 0
  || reminders.result_review_pending.length > 0
  || reminders.upcoming.length > 0
))
const bulkNextStatuses = computed(() => {
  const rows = selectedRows.value
  if (!rows.length) return []
  const sets = rows.map((row) => new Set(
    (allowedTransitions[row.status] || []).filter((status) => !RESULT_REVIEW_STATUSES.includes(status)),
  ))
  return [...sets[0]].filter((status) => sets.every((set) => set.has(status)))
})

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function formatBytes(value) {
  const size = Number(value || 0)
  if (!size) return '-'
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}
function statusLabel(value) {
  return statusLabels[value] || value || '-'
}
function statusTagType(value) {
  if (value === 'completed') return 'success'
  if (value === 'approved' || value === 'implementing') return 'primary'
  if (value === 'rejected' || value === 'failed') return 'danger'
  if (value === 'cancelled' || value === 'rolled_back') return 'info'
  if (value === 'rollback_in_progress' || value === 'implementation_review' || value === 'implementation_result_review') return 'warning'
  return 'warning'
}
function typeLabel(value) {
  return { config_change: '配置变更', emergency: '紧急变更', maintenance: '例行维护' }[value] || value || '-'
}
function priorityLabel(value) {
  return { high: '高', medium: '中', low: '低' }[value] || value || '-'
}
function riskLabel(value) {
  return { high: '高', medium: '中', low: '低' }[value] || value || '-'
}
function prettyJson(value) {
  try {
    return JSON.stringify(value ?? [], null, 2)
  } catch (error) {
    return String(value ?? '')
  }
}
function commentTypeMeta(value) {
  const meta = {
    comment: { label: '意见', type: 'info' },
    approval: { label: '审批通过', type: 'success' },
    rejection: { label: '驳回', type: 'danger' },
    result_review: { label: '实施复核', type: 'warning' },
  }
  return meta[value] || meta.comment
}
function isBookmarked(id) {
  return bookmarkIds.value.has(id)
}
function isResultReviewStatus(status) {
  return RESULT_REVIEW_STATUSES.includes(status)
}
const TERMINAL_STATUSES = ['completed', 'rolled_back', 'cancelled', 'rejected']
function isTerminalStatus(status) {
  return TERMINAL_STATUSES.includes(String(status || ''))
}
function implementerId(order) {
  const implementer = order?.control_sheet?.implementer
  return String(implementer?.id || order?.control_sheet?.implementer_id || '')
}
function implementerLabel(order) {
  const implementer = order?.control_sheet?.implementer
  const name = implementer?.username || order?.control_sheet?.implementer_username
  return name || (implementerId(order) ? implementerId(order) : '-')
}
function approvalSnapshot(order) {
  const resultDetail = order?.result_detail || {}
  return {
    hash: String(resultDetail.approval_snapshot_hash || ''),
    version: Number(resultDetail.approval_snapshot_version || 0),
  }
}
function emergencyReviewLabel(value) {
  return {
    pending: '待复核',
    accepted: '复核通过',
    follow_up_required: '需要跟进',
  }[value] || '无需复核'
}
function emergencyTagType(value) {
  if (value === 'accepted') return 'success'
  if (value === 'follow_up_required') return 'warning'
  if (value === 'pending') return 'primary'
  return 'info'
}
function canReviewEmergency(order) {
  if (!order || order.order_type !== 'emergency') return false
  if (String(order.emergency_review_status || '') !== 'pending') return false
  if (!['completed', 'rolled_back'].includes(String(order.status || ''))) return false
  const reviewerId = String(order.emergency_review_owner_id || '')
  return Boolean(reviewerId) && reviewerId === currentUserId.value
}
function canReview(row) {
  return Boolean(canManage.value && row && isResultReviewStatus(row.status))
}
function downloadBlob(blob, fileName) {
  const payload = blob instanceof Blob ? blob : new Blob([blob])
  const url = URL.createObjectURL(payload)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

async function loadSummary() {
  try {
    const data = await getChangeOrderSummary()
    Object.assign(summary, {
      total: Number(data?.total || 0),
      my_todo_count: Number(data?.my_todo_count || 0),
      group_todo_count: Number(data?.group_todo_count || 0),
      by_status: data?.by_status || {},
    })
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function loadReminders() {
  try {
    const data = await getChangeOrderReminders()
    Object.assign(reminders, {
      my_todo_count: Number(data?.my_todo_count || 0),
      group_todo_count: Number(data?.group_todo_count || 0),
      bookmark_count: Number(data?.bookmark_count || 0),
      upcoming: Array.isArray(data?.upcoming) ? data.upcoming : [],
      result_review_pending: Array.isArray(data?.result_review_pending) ? data.result_review_pending : [],
    })
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function loadBookmarks() {
  try {
    const data = await listChangeOrderBookmarks()
    bookmarkIds.value = new Set(Array.isArray(data?.items) ? data.items : [])
  } catch (error) {
    bookmarkIds.value = new Set()
  }
}

async function loadTemplates() {
  try {
    const data = await listChangeOrderTemplates()
    templates.value = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    templates.value = []
  }
}

async function loadOrders(page = orders.page) {
  loading.list = true
  try {
    const data = await listChangeOrders({
      page,
      page_size: orders.pageSize,
      search: filters.search.trim(),
      status: filters.status || undefined,
      priority: filters.priority || undefined,
      bookmarked: onlyBookmarks.value ? 1 : undefined,
    })
    orders.items = Array.isArray(data?.items) ? data.items : []
    orders.total = Number(data?.total || 0)
    orders.page = page
  } catch (error) {
    orders.items = []
    orders.total = 0
  } finally {
    loading.list = false
  }
}

async function reload() {
  await Promise.all([
    loadSummary(),
    loadReminders(),
    loadBookmarks(),
    loadOrders(),
  ])
}
function resetList() {
  loadOrders(1)
}
function changePage(page) {
  loadOrders(page)
}

function handleSelectionChange(rows) {
  selectedRows.value = Array.isArray(rows) ? rows : []
}
function clearSelection() {
  selectedRows.value = []
  orderTableRef.value?.clearSelection?.()
}

async function openDetail(row) {
  detail.visible = true
  detail.tab = 'info'
  detail.order = row
  detail.commentDraft = ''
  detail.attachments = []
  detail.comments = []
  loading.detail = true
  try {
    detail.order = await getChangeOrder(row.id)
    await loadOrderAppendix(row.id)
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.detail = false
  }
}

async function loadOrderAppendix(orderId) {
  const [attachments, comments, timeline] = await Promise.allSettled([
    listChangeOrderAttachments(orderId),
    listChangeOrderComments(orderId),
    getChangeOrderTimeline(orderId),
  ])
  detail.attachments = attachments.status === 'fulfilled'
    ? (Array.isArray(attachments.value?.items) ? attachments.value.items : [])
    : []
  detail.comments = comments.status === 'fulfilled'
    ? (Array.isArray(comments.value?.items) ? comments.value.items : [])
    : []
  detail.timeline = timeline.status === 'fulfilled'
    ? (Array.isArray(timeline.value?.items) ? timeline.value.items : [])
    : []
}

async function loadAssignmentOptions() {
  try {
    const payload = await getChangeOrderAssignmentOptions()
    assignmentOptions.value = Array.isArray(payload?.items) ? payload.items : []
  } catch (error) {
    assignmentOptions.value = []
  }
}

function openAssignment(order, action) {
  Object.assign(assignmentDialog, {
    visible: true,
    saving: false,
    order,
    action,
    implementerId: '',
    reason: '',
  })
  if (action !== 'claim' && !assignmentOptions.value.length) loadAssignmentOptions()
}

async function submitAssignment() {
  if (!assignmentDialog.order?.id) return
  if (assignmentDialog.action !== 'claim' && !assignmentDialog.implementerId) return
  assignmentDialog.saving = true
  try {
    await assignChangeOrderImplementer(assignmentDialog.order.id, {
      action: assignmentDialog.action,
      implementer_id: assignmentDialog.action === 'claim'
        ? undefined : assignmentDialog.implementerId,
      reason: assignmentDialog.reason.trim() || undefined,
    })
    assignmentDialog.visible = false
    ElMessage.success('实施人已更新')
    await reload()
    if (detail.visible) await openDetail({ id: assignmentDialog.order.id })
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    assignmentDialog.saving = false
  }
}

function checkControlSheet(file) {
  const name = String(file?.name || '')
  const extension = name.includes('.') ? name.split('.').pop().toLowerCase() : ''
  if (!['pdf', 'doc', 'docx', 'xls', 'xlsx'].includes(extension)) {
    ElMessage.warning('控制表仅支持 PDF、Word 或 Excel')
    return false
  }
  if (Number(file?.size || 0) > 20 * 1024 * 1024) {
    ElMessage.warning('控制表不能超过 20 MB')
    return false
  }
  return true
}

async function uploadControlSheet(options) {
  if (!detail.order?.id) return
  loading.controlSheet = true
  try {
    await uploadChangeOrderControlSheet(detail.order.id, options.file)
    ElMessage.success('控制表已上传')
    options.onSuccess?.({})
    await reload()
    await openDetail({ id: detail.order.id })
  } catch (error) {
    options.onError?.(error)
  } finally {
    loading.controlSheet = false
  }
}

function openVerification(order) {
  Object.assign(verificationDialog, {
    visible: true, saving: false, order, kind: 'technical', result: 'passed', summary: '',
  })
}

async function submitVerification() {
  if (!verificationDialog.order?.id || !verificationDialog.summary.trim()) return
  verificationDialog.saving = true
  try {
    await recordChangeOrderVerification(verificationDialog.order.id, {
      kind: verificationDialog.kind,
      result: verificationDialog.result,
      summary: verificationDialog.summary.trim(),
    })
    verificationDialog.visible = false
    ElMessage.success('验证记录已提交')
    await openDetail({ id: verificationDialog.order.id })
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    verificationDialog.saving = false
  }
}

function openEmergencyReview(order) {
  Object.assign(emergencyDialog, {
    visible: true, saving: false, order, outcome: 'accepted', note: '',
  })
}

async function submitEmergencyReview() {
  if (!emergencyDialog.order?.id || !emergencyDialog.note.trim()) return
  emergencyDialog.saving = true
  try {
    await reviewChangeOrderEmergency(emergencyDialog.order.id, {
      outcome: emergencyDialog.outcome,
      note: emergencyDialog.note.trim(),
    })
    emergencyDialog.visible = false
    ElMessage.success('事后复核已登记')
    await reload()
    await openDetail({ id: emergencyDialog.order.id })
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    emergencyDialog.saving = false
  }
}

function checkAttachment(file) {
  const name = String(file?.name || '')
  const extension = name.includes('.') ? name.split('.').pop().toLowerCase() : ''
  if (!ALLOWED_ATTACHMENT_EXTENSIONS.includes(extension)) {
    ElMessage.warning('不支持的附件类型')
    return false
  }
  if (Number(file?.size || 0) > MAX_ATTACHMENT_BYTES) {
    ElMessage.warning('附件不能超过 10 MB')
    return false
  }
  return true
}

async function uploadAttachment(options) {
  if (!detail.order?.id) return
  loading.upload = true
  try {
    await uploadChangeOrderAttachment(detail.order.id, options.file)
    ElMessage.success('附件已上传')
    options.onSuccess?.({})
    await loadOrderAppendix(detail.order.id)
  } catch (error) {
    options.onError?.(error)
  } finally {
    loading.upload = false
  }
}

async function downloadAttachment(row) {
  if (!detail.order?.id) return
  try {
    const blob = await downloadChangeOrderAttachment(detail.order.id, row.id)
    downloadBlob(blob, row.file_name || 'attachment')
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function removeAttachment(row) {
  if (!detail.order?.id) return
  try {
    await ElMessageBox.confirm(`确认删除附件「${row.file_name}」？`, '删除附件', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await deleteChangeOrderAttachment(detail.order.id, row.id)
    ElMessage.success('附件已删除')
    await loadOrderAppendix(detail.order.id)
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function submitComment() {
  const content = detail.commentDraft.trim()
  if (!detail.order?.id || !content) return
  loading.comment = true
  try {
    await addChangeOrderComment(detail.order.id, { content })
    detail.commentDraft = ''
    ElMessage.success('意见已提交')
    await loadOrderAppendix(detail.order.id)
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.comment = false
  }
}

async function toggleBookmark(row) {
  try {
    const bookmarked = await toggleChangeOrderBookmark(row.id)
    ElMessage.success(bookmarked ? '已收藏' : '已取消收藏')
    await Promise.all([loadBookmarks(), loadSummary(), loadReminders()])
    if (onlyBookmarks.value) await loadOrders(1)
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function exportOrders() {
  loading.export = true
  try {
    const blob = await exportChangeOrders({
      search: filters.search.trim() || undefined,
      status: filters.status || undefined,
      priority: filters.priority || undefined,
    })
    downloadBlob(blob, '变更工单.csv')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.export = false
  }
}

function resetCreateForm() {
  Object.assign(createDialog, {
    visible: true,
    saving: false,
    templateId: '',
    title: '',
    description: '',
    orderType: 'config_change',
    priority: 'medium',
    riskLevel: 'low',
    initialReviewer: '',
    finalApprover: '',
    scheduledStart: '',
    scheduledEnd: '',
    rollbackPlan: '',
    targetDevices: [],
    commands: [],
  })
}

async function openCreate() {
  resetCreateForm()
  await loadTemplates()
}

function applyTemplate(templateId) {
  const template = templates.value.find((item) => item.id === templateId)
  if (!template) return
  createDialog.title = createDialog.title || template.name || ''
  createDialog.description = template.description || createDialog.description
  createDialog.orderType = template.order_type || createDialog.orderType
  createDialog.priority = template.priority || createDialog.priority
  createDialog.riskLevel = template.risk_level || createDialog.riskLevel
  createDialog.rollbackPlan = template.rollback_plan || createDialog.rollbackPlan
  createDialog.targetDevices = Array.isArray(template.target_devices) ? template.target_devices : []
  createDialog.commands = Array.isArray(template.commands) ? template.commands : []
}

async function submitCreate() {
  if (!createDialog.title.trim()) {
    ElMessage.warning('请填写标题')
    return
  }
  createDialog.saving = true
  try {
    await createChangeOrder({
      title: createDialog.title.trim(),
      description: createDialog.description.trim() || undefined,
      order_type: createDialog.orderType,
      priority: createDialog.priority,
      risk_level: createDialog.riskLevel,
      assigned_initial_reviewer_username: createDialog.initialReviewer.trim() || undefined,
      assigned_initial_reviewer_id: createDialog.initialReviewer.trim() || undefined,
      assigned_final_approver_username: createDialog.finalApprover.trim() || undefined,
      assigned_final_approver_id: createDialog.finalApprover.trim() || undefined,
      scheduled_start: createDialog.scheduledStart || undefined,
      scheduled_end: createDialog.scheduledEnd || undefined,
      rollback_plan: createDialog.rollbackPlan.trim() || undefined,
      target_devices: createDialog.targetDevices.length ? createDialog.targetDevices : undefined,
      commands: createDialog.commands.length ? createDialog.commands : undefined,
    })
    createDialog.visible = false
    ElMessage.success('变更工单已创建')
    await reload()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    createDialog.saving = false
  }
}

function openTransition(row) {
  Object.assign(transitionDialog, {
    visible: true,
    saving: false,
    orderId: row.id,
    current: row.status || 'draft',
    next: '',
    comment: '',
    mfaCode: '',
  })
}

async function submitTransition() {
  if (transitionDialog.next === 'implementing' && !transitionDialog.mfaCode.trim()) {
    ElMessage.warning('开始实施前必须输入 MFA 动态验证码')
    return
  }
  transitionDialog.saving = true
  try {
    await transitionChangeOrder(transitionDialog.orderId, {
      status: transitionDialog.next,
      comment: transitionDialog.comment.trim() || undefined,
      mfa_code: transitionDialog.next === 'implementing'
        ? transitionDialog.mfaCode.trim() : undefined,
    })
    transitionDialog.visible = false
    ElMessage.success('状态已更新')
    await reload()
    if (detail.visible && detail.order?.id === transitionDialog.orderId) await openDetail({ id: transitionDialog.orderId })
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    transitionDialog.saving = false
  }
}

function openResultReview(row) {
  Object.assign(resultDialog, {
    visible: true,
    saving: false,
    order: row,
    decision: 'pass',
    summary: '',
    comment: '',
  })
}

async function submitResultReview() {
  if (!resultDialog.order?.id || !resultDialog.summary.trim()) return
  resultDialog.saving = true
  try {
    await reviewChangeOrderResult(resultDialog.order.id, {
      decision: resultDialog.decision,
      summary: resultDialog.summary.trim(),
      comment: resultDialog.comment.trim() || undefined,
    })
    resultDialog.visible = false
    ElMessage.success('实施复核已提交')
    await reload()
    if (detail.visible) await openDetail({ id: resultDialog.order.id })
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    resultDialog.saving = false
  }
}

function openSaveTemplate(row) {
  Object.assign(templateDialog, {
    visible: true,
    saving: false,
    name: `${row.order_number || row.title || '变更'} 模板`,
    description: row.description || '',
    order: row,
  })
}

async function submitSaveTemplate() {
  if (!templateDialog.order || !templateDialog.name.trim()) return
  templateDialog.saving = true
  try {
    await createChangeOrderTemplate({
      name: templateDialog.name.trim(),
      description: templateDialog.description.trim(),
      order: templateDialog.order,
    })
    templateDialog.visible = false
    ElMessage.success('模板已保存')
    await loadTemplates()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    templateDialog.saving = false
  }
}

function openBulk() {
  Object.assign(bulkDialog, {
    visible: true,
    saving: false,
    ids: selectedRows.value.map((row) => row.id),
    next: '',
  })
}

async function submitBulk() {
  if (!bulkDialog.ids.length || !bulkDialog.next) return
  bulkDialog.saving = true
  try {
    const payload = await bulkTransitionChangeOrders({ ids: bulkDialog.ids, status: bulkDialog.next })
    bulkDialog.visible = false
    const succeeded = Number(payload?.succeeded || 0)
    const failed = Number(payload?.failed || 0)
    if (failed > 0) {
      const reason = (payload?.items || []).find((item) => !item.ok)?.message || '部分工单流转失败'
      ElMessage.warning(`成功 ${succeeded} 条，失败 ${failed} 条：${reason}`)
    } else {
      ElMessage.success(`成功流转 ${succeeded} 条工单`)
    }
    clearSelection()
    await reload()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    bulkDialog.saving = false
  }
}

onMounted(reload)
</script>

<style scoped>
.netops-change-pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.netops-change-section {
  margin-top: 16px;
}

.netops-change-json {
  max-height: 260px;
  overflow: auto;
  margin: 8px 0 0;
  padding: 12px 14px;
  background: var(--el-fill-color-lighter);
  border-radius: 8px;
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.netops-change-reminder {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px;
  padding: 8px 14px;
  border: 1px solid var(--el-color-warning-light-5);
  background: var(--el-color-warning-light-9);
  border-radius: 8px;
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.netops-change-reminder-label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-weight: 600;
  color: var(--el-color-warning-dark-2);
}

.netops-change-selection {
  margin-right: 8px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.is-bookmarked {
  color: var(--el-color-warning);
}

.netops-change-upload-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.netops-change-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-change-action-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0 8px;
}

.netops-change-mono {
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
}

.netops-change-fact {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.netops-change-comment {
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
}

.netops-change-comment-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 6px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.netops-change-comment-body {
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 13px;
  line-height: 1.6;
  color: var(--el-text-color-primary);
}

.netops-change-comment-form {
  margin-top: 16px;
}

.netops-change-comment-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}

.netops-change-empty {
  padding: 12px 0;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}

.netops-change-preview {
  min-height: 240px;
}

.netops-change-preview img {
  display: block;
  max-width: 100%;
  max-height: 70vh;
  margin: 0 auto;
  object-fit: contain;
}

.netops-change-preview iframe {
  width: 100%;
  height: 70vh;
  border: 0;
}

.netops-change-preview pre {
  max-height: 70vh;
  margin: 0;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 12px;
  line-height: 1.6;
}

.netops-change-reminder-block {
  margin-bottom: 16px;
}

.netops-change-reminder-item {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 6px 0;
  border-bottom: 1px dashed var(--el-border-color-lighter);
}

.netops-change-reminder-title {
  cursor: pointer;
  color: var(--el-color-primary);
}
</style>
