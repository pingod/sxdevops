<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><AlarmClock /></el-icon></span>
          <h2>定时作业</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.total }}</div>
        <div class="stat-label">计划总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ summary.enabled }}</div>
        <div class="stat-label">已启用</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ summary.disabled }}</div>
        <div class="stat-label">已停用</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ summary.failing }}</div>
        <div class="stat-label">上次失败</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">计划作业与未来排班</span>
          <span class="toolbar-desc">作业变更必须先通过工单授权与一次性审批；审批验证支持审批人 TOTP 动态码。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="reloadAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openCreate">新建计划作业</el-button>
        </div>
      </div>

      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="变更路径：填写作业 → 选择审批人发起审批 → 回填审批码 → 保存"
        description="审批码由审批人提供（TOTP 或通知渠道验证码），5 分钟内有效；保存时服务端会再次比对作业内容摘要。调度进程每 60 秒同步一次数据库计划。"
      />

      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane label="计划作业" name="jobs">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="filters.keyword" clearable placeholder="搜索名称 / 命令 / 范围" style="width: 240px" @keyup.enter="applyFilters" />
              <el-select v-model="filters.action_type" clearable placeholder="动作类型" style="width: 150px">
                <el-option v-for="item in actionOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-select v-model="filters.status" clearable placeholder="状态" style="width: 130px">
                <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-select v-model="filters.enabled" clearable placeholder="启用" style="width: 110px">
                <el-option label="已启用" value="1" />
                <el-option label="已停用" value="0" />
              </el-select>
              <el-button type="primary" @click="applyFilters">查询</el-button>
            </div>
          </div>

          <el-table v-loading="loading" :data="jobs" stripe @row-click="openDetail">
            <el-table-column label="作业" min-width="240">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="动作" width="130">
              <template #default="{ row }">{{ row.action_label || row.action_type }}</template>
            </el-table-column>
            <el-table-column label="计划" min-width="190">
              <template #default="{ row }">
                <span v-if="row.job_type === 'cron'" class="netops-mono">{{ row.cron_expr }}</span>
                <span v-else>{{ formatTime(row.scheduled_at) }}</span>
                <span class="netops-device-sub">{{ row.job_type === 'cron' ? '周期' : '一次性' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="范围" min-width="160">
              <template #default="{ row }">
                <span>{{ scopeLabel(row) }}</span>
                <span class="netops-device-sub">{{ row.device_filter || '不限设备' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '已启用' : '已停用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="授权" width="120">
              <template #default="{ row }">
                <el-tag v-if="row.authorization_grant" size="small" :type="grantTag(row.authorization_grant)">
                  {{ grantLabel(row.authorization_grant) }}
                </el-tag>
                <span v-else>-</span>
              </template>
            </el-table-column>
            <el-table-column label="上次运行" min-width="170">
              <template #default="{ row }">
                <span>{{ formatTime(row.last_run_at) }}</span>
                <span class="netops-device-sub">{{ runStatusLabel(row.last_run_status) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="210" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openDetail(row)">详情</el-button>
                <el-button v-if="canManage" link type="primary" size="small" @click.stop="openEdit(row)">编辑</el-button>
                <el-button v-if="canManage" link :type="row.enabled ? 'warning' : 'success'" size="small" @click.stop="openToggle(row)">
                  {{ row.enabled ? '停用' : '启用' }}
                </el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click.stop="openDelete(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无计划作业" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="filters.page"
              v-model:page-size="filters.page_size"
              :total="total"
              :page-sizes="[10, 20, 50]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadJobs"
              @size-change="applyFilters"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="未来排班" name="future">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="futureRange" style="width: 140px" @change="resetFuture">
                <el-option label="未来 1 小时" value="1h" />
                <el-option label="未来 4 小时" value="4h" />
                <el-option label="未来 12 小时" value="12h" />
                <el-option label="未来 1 天" value="1d" />
                <el-option label="未来 3 天" value="3d" />
              </el-select>
              <el-input v-model="futureKeyword" clearable placeholder="按名称筛选" style="width: 200px" @keyup.enter="resetFuture" />
              <el-button type="primary" @click="resetFuture">查询</el-button>
            </div>
          </div>
          <el-table v-loading="futureLoading" :data="future.items" stripe>
            <el-table-column label="执行时间" min-width="190">
              <template #default="{ row }">{{ formatTime(row.run_at) }}</template>
            </el-table-column>
            <el-table-column prop="name" label="作业" min-width="200" />
            <el-table-column label="动作" width="140">
              <template #default="{ row }">{{ row.action_label || row.action_type }}</template>
            </el-table-column>
            <el-table-column label="计划" min-width="180">
              <template #default="{ row }">
                <span class="netops-mono">{{ row.job_type === 'cron' ? row.cron_expr : '一次性' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="范围" min-width="160">
              <template #default="{ row }">{{ scopeLabel(row) }}</template>
            </el-table-column>
            <template #empty><el-empty description="所选时间段没有排班" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="future.page"
              v-model:page-size="future.page_size"
              :total="future.total"
              :page-sizes="[10, 20, 50]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadFuture"
              @size-change="resetFuture"
            />
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="detail.visible" title="计划作业详情" size="720px">
      <div v-loading="detail.loading">
        <template v-if="detail.job">
          <div class="netops-detail-title">{{ detail.job.name }}</div>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="状态">
              <el-tag size="small" :type="detail.job.enabled ? 'success' : 'info'">
                {{ detail.job.enabled ? '已启用' : '已停用' }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="动作">{{ detail.job.action_label }}</el-descriptions-item>
            <el-descriptions-item label="计划">
              {{ detail.job.job_type === 'cron' ? detail.job.cron_expr : formatTime(detail.job.scheduled_at) }}
            </el-descriptions-item>
            <el-descriptions-item label="范围">{{ scopeLabel(detail.job) }} / {{ detail.job.device_filter || '不限设备' }}</el-descriptions-item>
            <el-descriptions-item label="审批人">{{ detail.job.approved_by || '-' }}</el-descriptions-item>
            <el-descriptions-item label="审批时间">{{ formatTime(detail.job.approved_at) }}</el-descriptions-item>
            <el-descriptions-item label="运行次数">{{ detail.job.run_count || 0 }}</el-descriptions-item>
            <el-descriptions-item label="上次运行">{{ formatTime(detail.job.last_run_at) }} {{ runStatusLabel(detail.job.last_run_status) }}</el-descriptions-item>
          </el-descriptions>

          <div class="netops-drawer-section-title">执行内容</div>
          <pre class="netops-code-block">{{ detail.job.commands || '（无直接命令）' }}</pre>
          <div v-if="detail.job.check_items?.length" class="netops-drawer-section-title">巡检项</div>
          <el-tag v-for="item in detail.job.check_items" :key="item" size="small" style="margin: 0 6px 6px 0">{{ item }}</el-tag>

          <div v-if="detail.job.authorization_grant" class="netops-drawer-section-title">有界授权</div>
          <el-descriptions v-if="detail.job.authorization_grant" :column="2" border size="small">
            <el-descriptions-item label="状态">
              <el-tag size="small" :type="grantTag(detail.job.authorization_grant)">
                {{ grantLabel(detail.job.authorization_grant) }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="关联变更单">
              {{ detail.job.authorization_grant.change_order_number || detail.job.authorization_grant.change_order_id || '未关联' }}
            </el-descriptions-item>
            <el-descriptions-item label="到期">{{ formatTime(detail.job.authorization_grant.valid_until) }}</el-descriptions-item>
            <el-descriptions-item label="次数">{{ grantRunsText(detail.job.authorization_grant) }}</el-descriptions-item>
            <el-descriptions-item label="目标上限">{{ detail.job.authorization_grant.max_targets || '不限' }}</el-descriptions-item>
            <el-descriptions-item label="关联工单" :span="2">
              {{ detail.job.authorization_grant.ticket_number || detail.job.authorization_grant.ticket_id }}
              <span class="netops-device-sub">{{ detail.job.authorization_grant.ticket_title || '' }}</span>
            </el-descriptions-item>
          </el-descriptions>

          <div class="netops-drawer-section-title">运行记录</div>
          <el-table :data="detail.runs" size="small" stripe>
            <el-table-column label="计划时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.scheduled_for) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="runTag(row.status)">{{ row.status_label || row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="结果" width="120">
              <template #default="{ row }">{{ row.success_count }}/{{ row.target_count }}</template>
            </el-table-column>
            <el-table-column label="说明" min-width="180">
              <template #default="{ row }">{{ row.error || row.summary || '-' }}</template>
            </el-table-column>
            <el-table-column label="操作" width="120">
              <template #default="{ row }">
                <el-button v-if="canManage && row.status === 'unknown'" link type="warning" size="small" @click="openResolve(row)">人工核实</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无运行记录" :image-size="60" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="detail.runPage"
              :page-size="20"
              :total="detail.runTotal"
              layout="total, prev, pager, next"
              @current-change="loadRuns"
            />
          </div>
        </template>
      </div>
    </el-drawer>

    <el-dialog
      v-model="formDialog.visible"
      :title="formDialog.mode === 'create' ? '新建计划作业' : '编辑计划作业'"
      width="820px"
      :close-on-click-modal="false"
    >
      <el-form label-width="112px" size="small">
        <div class="netops-form-section">基本信息</div>
        <el-form-item label="作业名称">
          <el-input v-model="form.name" maxlength="120" placeholder="例如：核心交换机每日配置备份" />
        </el-form-item>
        <el-form-item label="计划类型">
          <el-radio-group v-model="form.job_type">
            <el-radio value="cron">周期（Cron）</el-radio>
            <el-radio value="once">一次性</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="form.job_type === 'cron'" label="Cron 表达式">
          <el-input v-model="form.cron_expr" placeholder="分 时 日 月 周，例如 0 2 * * *">
            <template #append>
              <el-button @click="previewCron">预览</el-button>
            </template>
          </el-input>
          <div v-if="cronPreview.length" class="netops-form-hint netops-mono">
            接下来：{{ cronPreview.join('；') }}
          </div>
        </el-form-item>
        <el-form-item v-else label="执行时间">
          <el-date-picker v-model="form.scheduled_at" type="datetime" placeholder="选择执行时间" style="width: 100%" />
        </el-form-item>
        <el-form-item label="动作类型">
          <el-select v-model="form.action_type" style="width: 100%">
            <el-option v-for="item in actionOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>

        <div class="netops-form-section">执行内容</div>
        <el-form-item label="设备范围">
          <el-select v-model="form.device_scope" style="width: 180px">
            <el-option v-for="item in scopeOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <span class="netops-form-gap" />
          <el-input
            v-if="form.device_scope !== 'all'"
            v-model="form.device_filter"
            placeholder="范围条件：站点 / 角色 / 标签 / 设备 ID，复合条件用 JSON"
            style="width: 440px"
          />
        </el-form-item>
        <el-form-item v-if="form.action_type === 'inspection'" label="巡检项">
          <el-input v-model="form.check_items_text" type="textarea" :rows="3" placeholder="每行一项，例如：show version、show interfaces" />
        </el-form-item>
        <el-form-item v-else-if="form.action_type !== 'script_run'" label="命令">
          <el-input v-model="form.commands" type="textarea" :rows="4" placeholder="直接命令；每行一条" />
        </el-form-item>
        <el-form-item v-if="['command', 'script_run'].includes(form.action_type)" label="已发布脚本">
          <el-select v-model="form.script_id" :clearable="form.action_type === 'command'" filterable style="width: 100%" placeholder="选择已发布脚本">
            <el-option v-for="item in scripts" :key="item.id" :label="`${item.name}（${item.platform}）`" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="配置变更">
          <el-switch v-model="form.is_config" :disabled="!['command', 'script_run'].includes(form.action_type)" />
          <span class="netops-form-hint">改变设备配置时开启（仅命令或脚本作业）</span>
        </el-form-item>
        <el-form-item v-if="form.is_config" label="变更原因">
          <el-input v-model="form.config_reason" type="textarea" :rows="2" placeholder="必填：变更单或原因说明" />
        </el-form-item>
        <el-form-item label="管理凭据">
          <el-switch v-model="form.use_admin_creds" />
          <span class="netops-form-hint">仅具备凭据使用授权的管理员可开启</span>
        </el-form-item>

        <div class="netops-form-section">有界授权（关联工单）</div>
        <el-form-item label="工单类型">
          <el-radio-group v-model="form.ticket_source_type" @change="form.ticket_id = ''">
            <el-radio value="incident">故障工单</el-radio>
            <el-radio value="service_request">服务申请</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="关联工单">
          <el-select v-model="form.ticket_id" filterable style="width: 100%" placeholder="选择本租户可访问的工单">
            <el-option
              v-for="item in ticketOptions"
              :key="item.id"
              :label="`${item.ticket_number || item.request_number || item.id} · ${item.title || ''}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="关联变更单">
          <el-select v-model="form.change_order_id" clearable filterable style="width: 100%" placeholder="可选：选择已关联该工单的变更单">
            <el-option
              v-for="item in changeOrders"
              :key="item.id"
              :label="`${item.order_number || item.id} · ${item.title || ''}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="授权到期">
          <el-date-picker v-model="form.valid_until" type="datetime" placeholder="必须晚于当前时间（UTC 提交）" style="width: 100%" />
        </el-form-item>
        <el-form-item label="次数上限">
          <el-input-number v-model="form.max_runs" :min="0" :max="10000" />
          <span class="netops-form-hint">0 表示不限制；建议填写</span>
          <span class="netops-form-gap" />
          <span class="netops-form-hint">目标上限</span>
          <el-input-number v-model="form.max_targets" :min="0" :max="10000" />
        </el-form-item>

        <div class="netops-form-section">审批</div>
        <el-form-item label="审批人">
          <el-select v-model="form.approver_username" filterable style="width: 100%" placeholder="具备审批权限且已启用 MFA 的账号">
            <el-option
              v-for="item in approvers"
              :key="item.username"
              :label="`${item.username}（${methodOptionText(item.username)}）`"
              :value="item.username"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="验证方式">
          <el-select v-model="form.verification_method" style="width: 220px">
            <el-option v-for="item in methodOptions(form.approver_username)" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="申请原因">
          <el-input v-model="form.reason" type="textarea" :rows="2" placeholder="必填：说明授权范围与变更目的" />
        </el-form-item>
      </el-form>

      <el-alert
        v-if="formDialog.approvalToken"
        type="success"
        :closable="false"
        show-icon
        :title="`审批已发起 · 序号 ${formDialog.approvalSeq}`"
        description="请向审批人索取验证码（TOTP 或通知渠道动态码），在下方回填后保存；5 分钟内有效。"
      />
      <el-form v-if="formDialog.approvalToken" label-width="112px" size="small" class="netops-form-approval">
        <el-form-item label="审批验证码">
          <el-input v-model="formDialog.approvalCode" maxlength="6" placeholder="6 位验证码" />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="formDialog.visible = false">取消</el-button>
        <el-button v-if="!formDialog.approvalToken" type="primary" :loading="formDialog.requesting" @click="requestApproval">
          申请审批
        </el-button>
        <el-button v-else type="primary" :loading="formDialog.saving" @click="confirmSave">
          {{ formDialog.mode === 'create' ? '验证并创建' : '验证并保存' }}
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="actionDialog.visible" :title="actionDialog.title" width="560px" :close-on-click-modal="false">
      <el-alert
        v-if="actionDialog.mode === 'enable'"
        type="warning"
        :closable="false"
        show-icon
        title="启用需要新的有界授权"
        description="启动作业会重新校验关联工单与授权范围，请填写授权条款后发起审批。"
      />
      <el-form label-width="110px" size="small">
        <template v-if="actionDialog.mode === 'enable'">
          <el-form-item label="关联工单">
            <el-select v-model="actionDialog.ticket_id" filterable style="width: 100%" placeholder="选择工单">
              <el-option
                v-for="item in ticketOptions"
                :key="item.id"
                :label="`${item.ticket_number || item.request_number || item.id} · ${item.title || ''}`"
                :value="item.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="关联变更单">
            <el-select v-model="actionDialog.change_order_id" clearable filterable style="width: 100%" placeholder="可选：变更单须已关联该工单">
              <el-option
                v-for="item in changeOrders"
                :key="item.id"
                :label="`${item.order_number || item.id} · ${item.title || ''}`"
                :value="item.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="授权到期">
            <el-date-picker v-model="actionDialog.valid_until" type="datetime" style="width: 100%" />
          </el-form-item>
          <el-form-item label="次数/目标上限">
            <el-input-number v-model="actionDialog.max_runs" :min="0" :max="10000" />
            <span class="netops-form-gap" />
            <el-input-number v-model="actionDialog.max_targets" :min="0" :max="10000" />
          </el-form-item>
        </template>
        <el-form-item label="审批人">
          <el-select v-model="actionDialog.approver_username" filterable style="width: 100%">
            <el-option
              v-for="item in approvers"
              :key="item.username"
              :label="`${item.username}（${methodOptionText(item.username)}）`"
              :value="item.username"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="验证方式">
          <el-select v-model="actionDialog.verification_method" style="width: 200px">
            <el-option
              v-for="item in methodOptions(actionDialog.approver_username)"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="申请原因">
          <el-input v-model="actionDialog.reason" type="textarea" :rows="2" placeholder="必填" />
        </el-form-item>
        <el-form-item v-if="actionDialog.token" label="审批验证码">
          <el-input v-model="actionDialog.code" maxlength="6" placeholder="6 位验证码" />
        </el-form-item>
      </el-form>
      <el-alert
        v-if="actionDialog.token"
        type="success"
        :closable="false"
        show-icon
        :title="`审批已发起 · 序号 ${actionDialog.seq}`"
        description="向审批人索取验证码后确认。"
      />
      <template #footer>
        <el-button @click="actionDialog.visible = false">取消</el-button>
        <el-button v-if="!actionDialog.token" type="primary" :loading="actionDialog.requesting" @click="requestActionApproval">
          申请审批
        </el-button>
        <el-button v-else :type="actionDialog.mode === 'delete' ? 'danger' : 'primary'" :loading="actionDialog.saving" @click="confirmAction">
          验证并确认
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="resolveDialog.visible" title="人工核实运行结果" width="480px">
      <el-form label-width="100px" size="small">
        <el-form-item label="核实结论">
          <el-radio-group v-model="resolveDialog.outcome">
            <el-radio value="succeeded">成功</el-radio>
            <el-radio value="partial_failure">部分失败</el-radio>
            <el-radio value="failed">失败</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="核实说明">
          <el-input v-model="resolveDialog.note" type="textarea" :rows="3" maxlength="2000" placeholder="必填：说明核实依据" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resolveDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="resolveDialog.saving" @click="submitResolve">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { AlarmClock, RefreshRight } from '@element-plus/icons-vue'
import {
  createAutomationSchedule,
  deleteAutomationSchedule,
  getAutomationSchedule,
  getAutomationScheduleSummary,
  listAutomationScheduleApprovers,
  listAutomationScheduleFuture,
  listAutomationScheduleRuns,
  listAutomationSchedules,
  listAutomationScripts,
  listChangeOrders,
  listIncidentTickets,
  listServiceRequests,
  previewAutomationCron,
  requestAutomationScheduleApproval,
  resolveAutomationScheduleRun,
  toggleAutomationSchedule,
  updateAutomationSchedule,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.job.manage'))

const actionOptions = [
  { value: 'backup', label: '配置备份' },
  { value: 'command', label: '命令执行' },
  { value: 'inspection', label: '巡检' },
  { value: 'script_run', label: '自动化脚本' },
  { value: 'server_check', label: '服务器检查' },
  { value: 'health_check', label: '健康检查' },
  { value: 'bgp_neighbors', label: 'BGP 邻居采集' },
  { value: 'ospf_neighbors', label: 'OSPF 邻居采集' },
]
const statusOptions = [
  { value: 'approved', label: '已批准' },
  { value: 'disabled', label: '已停用' },
  { value: 'reauthorization_required', label: '需重新授权' },
]
const scopeOptions = [
  { value: 'all', label: '全部设备' },
  { value: 'site', label: '站点' },
  { value: 'role', label: '角色' },
  { value: 'tag', label: '标签' },
  { value: 'composite', label: '复合条件' },
  { value: 'ip', label: 'IP' },
  { value: 'ids', label: '设备 ID' },
]
const actionLabels = Object.fromEntries(actionOptions.map((item) => [item.value, item.label]))
const scopeLabels = Object.fromEntries(scopeOptions.map((item) => [item.value, item.label]))
const methodLabels = { mfa: 'TOTP 动态码', feishu: '飞书验证码', email: '邮箱验证码' }
const runLabels = {
  queued: '排队中',
  running: '执行中',
  succeeded: '成功',
  failed: '失败',
  partial_failure: '部分失败',
  unknown: '结果未知',
  denied: '已拒绝',
  skipped: '已跳过',
}

const loading = ref(false)
const jobs = ref([])
const total = ref(0)
const summary = reactive({ total: 0, enabled: 0, disabled: 0, failing: 0, action_counts: {} })
const filters = reactive({ keyword: '', action_type: '', status: '', enabled: '', page: 1, page_size: 20 })
const activeTab = ref('jobs')

const futureLoading = ref(false)
const futureRange = ref('1d')
const futureKeyword = ref('')
const future = reactive({ items: [], total: 0, page: 1, page_size: 20 })

const scripts = ref([])
const approvers = ref([])
const incidents = ref([])
const serviceRequests = ref([])
const changeOrders = ref([])

const detail = reactive({
  visible: false,
  loading: false,
  job: null,
  runs: [],
  runTotal: 0,
  runPage: 1,
})

const formDialog = reactive({
  visible: false,
  mode: 'create',
  jobId: '',
  requesting: false,
  saving: false,
  approvalToken: '',
  approvalSeq: '',
  approvalCode: '',
})
const form = reactive(emptyForm())
const cronPreview = ref([])

const actionDialog = reactive({
  visible: false,
  mode: 'disable',
  title: '',
  row: null,
  requesting: false,
  saving: false,
  token: '',
  seq: '',
  code: '',
  approver_username: '',
  verification_method: 'mfa',
  reason: '',
  ticket_id: '',
  change_order_id: '',
  valid_until: null,
  max_runs: 1,
  max_targets: 0,
})

const resolveDialog = reactive({ visible: false, saving: false, row: null, outcome: 'succeeded', note: '' })

const ticketOptions = computed(() => (
  form.ticket_source_type === 'incident' ? incidents.value : serviceRequests.value
))

function emptyForm() {
  return {
    name: '',
    job_type: 'cron',
    action_type: 'backup',
    cron_expr: '0 2 * * *',
    scheduled_at: null,
    device_scope: 'all',
    device_filter: '',
    commands: '',
    check_items_text: '',
    script_id: '',
    is_config: false,
    config_reason: '',
    use_admin_creds: false,
    enabled: true,
    ticket_source_type: 'incident',
    ticket_id: '',
    change_order_id: '',
    valid_until: null,
    max_runs: 1,
    max_targets: 0,
    approver_username: '',
    reason: '',
    verification_method: 'mfa',
  }
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString()
}

function approverMethods(username) {
  const approver = approvers.value.find((item) => item.username === username)
  const methods = approver?.verification_methods || []
  return methods.filter((method) => methodLabels[method])
}

function methodOptions(username) {
  const methods = approverMethods(username)
  const source = methods.length ? methods : ['mfa', 'feishu', 'email']
  return source.map((value) => ({ value, label: methodLabels[value] }))
}

function methodOptionText(username) {
  return methodOptions(username).map((item) => item.label).join(' / ')
}

watch(
  () => form.approver_username,
  (username) => {
    const methods = approverMethods(username)
    if (methods.length && !methods.includes(form.verification_method)) {
      form.verification_method = methods[0]
    }
  },
)

watch(
  () => actionDialog.approver_username,
  (username) => {
    const methods = approverMethods(username)
    if (methods.length && !methods.includes(actionDialog.verification_method)) {
      actionDialog.verification_method = methods[0]
    }
  },
)

watch(
  () => form.action_type,
  (action) => {
    if (!['command', 'script_run'].includes(action) && form.is_config) {
      form.is_config = false
    }
  },
)

function splitLines(value) {
  return String(value || '')
    .split(/[\n,]/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function scopeLabel(row) {
  return scopeLabels[row.device_scope || row.scope?.type] || row.device_scope || '-'
}

function runStatusLabel(value) {
  return runLabels[value] || value || '-'
}

function runTag(status) {
  if (status === 'succeeded') return 'success'
  if (status === 'failed') return 'danger'
  if (status === 'partial_failure' || status === 'unknown') return 'warning'
  if (status === 'running') return 'primary'
  return 'info'
}

function grantLabel(grant) {
  if (!grant) return '-'
  const labels = { active: '有效', revoked: '已吊销', expired: '已过期', exhausted: '已用尽', superseded: '已替换' }
  return labels[grant.status] || grant.status || '-'
}

function grantTag(grant) {
  if (!grant) return 'info'
  if (grant.status === 'active') return 'success'
  if (grant.status === 'revoked' || grant.status === 'expired' || grant.status === 'exhausted') return 'danger'
  return 'warning'
}

function grantRunsText(grant) {
  if (!grant) return '-'
  const max = Number(grant.max_runs || 0)
  return max ? `${grant.used_runs || 0} / ${max}` : `${grant.used_runs || 0} / 不限`
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || error?.message || fallback
}

async function loadJobs() {
  loading.value = true
  try {
    const data = await listAutomationSchedules({ ...filters })
    jobs.value = data.items || []
    total.value = data.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载计划作业失败'))
  } finally {
    loading.value = false
  }
}

async function loadSummary() {
  try {
    Object.assign(summary, await getAutomationScheduleSummary())
  } catch (error) {
    // 摘要失败不阻塞列表
  }
}

async function loadFuture() {
  futureLoading.value = true
  try {
    const data = await listAutomationScheduleFuture({
      time_range: futureRange.value,
      query: futureKeyword.value,
      page: future.page,
      page_size: future.page_size,
    })
    future.items = data.items || []
    future.total = data.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载未来排班失败'))
  } finally {
    futureLoading.value = false
  }
}

async function loadReference() {
  try {
    const [scriptData, approverData, incidentData, requestData, changeData] = await Promise.all([
      listAutomationScripts({ status: 'released', page_size: 200 }),
      listAutomationScheduleApprovers(),
      listIncidentTickets({ page_size: 100 }),
      listServiceRequests({ page_size: 100 }),
      listChangeOrders({ page_size: 100 }),
    ])
    scripts.value = scriptData.items || []
    approvers.value = approverData.items || []
    incidents.value = incidentData.items || []
    serviceRequests.value = requestData.items || []
    changeOrders.value = changeData.items || []
  } catch (error) {
    // 参考数据按需失败：页面仍可浏览
  }
}

function applyFilters() {
  filters.page = 1
  loadJobs()
}

function resetFuture() {
  future.page = 1
  loadFuture()
}

function reloadAll() {
  loadSummary()
  loadJobs()
  if (activeTab.value === 'future') loadFuture()
}

function onTabChange(name) {
  if (name === 'future') loadFuture()
}

async function openDetail(row) {
  detail.visible = true
  detail.loading = true
  detail.job = null
  detail.runs = []
  detail.runPage = 1
  detail.runTotal = 0
  try {
    detail.job = await getAutomationSchedule(row.id)
    await loadRuns()
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载作业详情失败'))
  } finally {
    detail.loading = false
  }
}

async function loadRuns() {
  if (!detail.job) return
  try {
    const data = await listAutomationScheduleRuns(detail.job.id, {
      page: detail.runPage,
      page_size: 20,
    })
    detail.runs = data.items || []
    detail.runTotal = data.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载运行记录失败'))
  }
}

function openCreate() {
  Object.assign(form, emptyForm())
  formDialog.mode = 'create'
  formDialog.jobId = ''
  resetApprovalState()
  cronPreview.value = []
  formDialog.visible = true
}

function openEdit(row) {
  Object.assign(form, emptyForm(), {
    name: row.name,
    job_type: row.job_type,
    action_type: row.action_type,
    cron_expr: row.cron_expr || '0 2 * * *',
    scheduled_at: row.scheduled_at ? new Date(row.scheduled_at) : null,
    device_scope: row.device_scope || 'all',
    device_filter: row.device_filter || '',
    commands: row.commands || '',
    check_items_text: (row.check_items || []).join('\n'),
    script_id: row.script_id || '',
    is_config: Boolean(row.is_config),
    config_reason: row.config_reason || '',
    use_admin_creds: Boolean(row.use_admin_creds),
    enabled: Boolean(row.enabled),
    reason: '',
  })
  if (row.authorization_grant) {
    form.ticket_source_type = row.authorization_grant.ticket_source_type || 'incident'
    form.ticket_id = row.authorization_grant.ticket_id || ''
    form.change_order_id = row.authorization_grant.change_order_id || ''
    form.valid_until = row.authorization_grant.valid_until ? new Date(row.authorization_grant.valid_until) : null
    form.max_runs = Number(row.authorization_grant.max_runs || 0)
    form.max_targets = Number(row.authorization_grant.max_targets || 0)
  }
  formDialog.mode = 'update'
  formDialog.jobId = row.id
  resetApprovalState()
  cronPreview.value = []
  formDialog.visible = true
}

function resetApprovalState() {
  formDialog.approvalToken = ''
  formDialog.approvalSeq = ''
  formDialog.approvalCode = ''
  formDialog.requesting = false
  formDialog.saving = false
}

async function previewCron() {
  if (!form.cron_expr.trim()) {
    ElMessage.warning('请填写 Cron 表达式')
    return
  }
  try {
    const data = await previewAutomationCron({ cron_expr: form.cron_expr, count: 5 })
    cronPreview.value = data.occurrences || []
  } catch (error) {
    cronPreview.value = []
    ElMessage.error(errorMessage(error, 'Cron 表达式无效'))
  }
}

function approvalPayload(operation, jobId = '') {
  const scopeFilter = form.device_scope === 'all' ? '' : form.device_filter
  const grant = {
    valid_until: form.valid_until ? new Date(form.valid_until).toISOString() : '',
    max_runs: Number(form.max_runs || 0),
    max_targets: Number(form.max_targets || 0),
    scope: { type: form.device_scope, filter: scopeFilter },
    ticket_source_type: form.ticket_source_type,
    ticket_id: form.ticket_id,
    change_order_id: form.change_order_id || '',
  }
  return {
    operation,
    job_id: jobId,
    name: form.name.trim(),
    job_type: form.job_type,
    action_type: form.action_type,
    cron_expr: form.job_type === 'cron' ? form.cron_expr.trim() : '',
    scheduled_at: form.job_type === 'once' && form.scheduled_at ? new Date(form.scheduled_at).toISOString() : '',
    scope: { type: form.device_scope, filter: scopeFilter },
    commands: ['inspection', 'script_run'].includes(form.action_type) ? '' : form.commands,
    check_items: form.action_type === 'inspection' ? splitLines(form.check_items_text) : [],
    script_id: form.script_id || '',
    is_config: form.is_config,
    config_reason: form.config_reason,
    use_admin_creds: form.use_admin_creds,
    enabled: form.enabled,
    authorization_grant: grant,
    approver_username: form.approver_username,
    reason: form.reason,
    verification_method: form.verification_method,
  }
}

function validateForm() {
  if (!form.name.trim()) return '请填写作业名称'
  if (form.job_type === 'cron' && !form.cron_expr.trim()) return '请填写 Cron 表达式'
  if (form.job_type === 'once' && !form.scheduled_at) return '请选择执行时间'
  if (form.action_type === 'inspection' && !splitLines(form.check_items_text).length) return '请填写巡检项'
  if (form.action_type === 'command' && !form.commands.trim() && !form.script_id) {
    return '命令执行作业需要填写命令或选择脚本'
  }
  if (form.action_type === 'command' && form.commands.trim() && form.script_id) {
    return '命令与已发布脚本只能二选一'
  }
  if (form.action_type === 'script_run' && !form.script_id) return '请选择已发布脚本'
  if (form.is_config && !form.config_reason.trim()) return '配置变更必须填写变更原因'
  if (!form.ticket_id) return '请选择关联工单'
  if (!form.valid_until) return '请选择授权到期时间'
  if (!form.approver_username) return '请选择审批人'
  if (!form.reason.trim()) return '请填写申请原因'
  return ''
}

async function requestApproval() {
  const problem = validateForm()
  if (problem) {
    ElMessage.warning(problem)
    return
  }
  formDialog.requesting = true
  try {
    const operation = formDialog.mode === 'create' ? 'CREATE' : 'UPDATE'
    const data = await requestAutomationScheduleApproval(
      approvalPayload(operation, formDialog.jobId),
    )
    formDialog.approvalToken = data.approval_token
    formDialog.approvalSeq = data.approval_seq
    formDialog.approvalCode = ''
    ElMessage.success('审批已发起，请向审批人索取验证码')
  } catch (error) {
    ElMessage.error(errorMessage(error, '发起审批失败'))
  } finally {
    formDialog.requesting = false
  }
}

async function confirmSave() {
  if (!/^\d{6}$/.test(formDialog.approvalCode.trim())) {
    ElMessage.warning('请输入 6 位审批验证码')
    return
  }
  formDialog.saving = true
  try {
    const operation = formDialog.mode === 'create' ? 'CREATE' : 'UPDATE'
    const payload = {
      ...approvalPayload(operation, formDialog.jobId),
      approval_token: formDialog.approvalToken,
      approval_code: formDialog.approvalCode.trim(),
    }
    if (formDialog.mode === 'create') {
      await createAutomationSchedule(payload)
      ElMessage.success('计划作业已创建')
    } else {
      await updateAutomationSchedule(formDialog.jobId, payload)
      ElMessage.success('计划作业已更新')
    }
    formDialog.visible = false
    reloadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存计划作业失败'))
  } finally {
    formDialog.saving = false
  }
}

function openToggle(row) {
  actionDialog.mode = row.enabled ? 'disable' : 'enable'
  actionDialog.title = row.enabled ? '停用计划作业' : '启用计划作业'
  actionDialog.row = row
  actionDialog.token = ''
  actionDialog.seq = ''
  actionDialog.code = ''
  actionDialog.approver_username = ''
  actionDialog.verification_method = 'mfa'
  actionDialog.reason = ''
  actionDialog.ticket_id = row.authorization_grant?.ticket_id || ''
  actionDialog.change_order_id = row.authorization_grant?.change_order_id || ''
  actionDialog.valid_until = null
  actionDialog.max_runs = Number(row.authorization_grant?.max_runs || 1)
  actionDialog.max_targets = Number(row.authorization_grant?.max_targets || 0)
  actionDialog.requesting = false
  actionDialog.saving = false
  actionDialog.visible = true
}

function openDelete(row) {
  actionDialog.mode = 'delete'
  actionDialog.title = `删除计划作业 · ${row.name}`
  actionDialog.row = row
  actionDialog.token = ''
  actionDialog.seq = ''
  actionDialog.code = ''
  actionDialog.approver_username = ''
  actionDialog.verification_method = 'mfa'
  actionDialog.reason = ''
  actionDialog.requesting = false
  actionDialog.saving = false
  actionDialog.visible = true
}

function actionPayload() {
  const row = actionDialog.row
  const base = {
    operation: actionDialog.mode === 'enable' ? 'ENABLE' : (actionDialog.mode === 'disable' ? 'DISABLE' : 'DELETE'),
    job_id: row.id,
    approver_username: actionDialog.approver_username,
    reason: actionDialog.reason,
    verification_method: actionDialog.verification_method,
  }
  if (actionDialog.mode === 'enable') {
    const grant = row.authorization_grant || {}
    return {
      ...base,
      enabled: true,
      authorization_grant: {
        valid_until: actionDialog.valid_until ? new Date(actionDialog.valid_until).toISOString() : '',
        max_runs: Number(actionDialog.max_runs || 0),
        max_targets: Number(actionDialog.max_targets || 0),
        scope: { type: row.device_scope || 'all', filter: row.device_filter || '' },
        ticket_source_type: grant.ticket_source_type || 'incident',
        ticket_id: actionDialog.ticket_id,
        change_order_id: actionDialog.change_order_id || '',
      },
    }
  }
  return { ...base, enabled: actionDialog.mode !== 'disable' ? true : false }
}

async function requestActionApproval() {
  if (!actionDialog.approver_username) {
    ElMessage.warning('请选择审批人')
    return
  }
  if (!actionDialog.reason.trim()) {
    ElMessage.warning('请填写申请原因')
    return
  }
  if (actionDialog.mode === 'enable' && (!actionDialog.ticket_id || !actionDialog.valid_until)) {
    ElMessage.warning('启用作业需要关联工单与授权到期时间')
    return
  }
  actionDialog.requesting = true
  try {
    const data = await requestAutomationScheduleApproval(actionPayload())
    actionDialog.token = data.approval_token
    actionDialog.seq = data.approval_seq
    actionDialog.code = ''
    ElMessage.success('审批已发起')
  } catch (error) {
    ElMessage.error(errorMessage(error, '发起审批失败'))
  } finally {
    actionDialog.requesting = false
  }
}

async function confirmAction() {
  if (!/^\d{6}$/.test(actionDialog.code.trim())) {
    ElMessage.warning('请输入 6 位审批验证码')
    return
  }
  actionDialog.saving = true
  try {
    const payload = { ...actionPayload(), approval_token: actionDialog.token, approval_code: actionDialog.code.trim() }
    if (actionDialog.mode === 'delete') {
      await deleteAutomationSchedule(actionDialog.row.id, payload)
      ElMessage.success('计划作业已删除')
    } else {
      await toggleAutomationSchedule(actionDialog.row.id, payload)
      ElMessage.success(actionDialog.mode === 'enable' ? '计划作业已启用' : '计划作业已停用')
    }
    actionDialog.visible = false
    reloadAll()
    if (detail.visible && detail.job?.id === actionDialog.row.id) {
      detail.job = await getAutomationSchedule(actionDialog.row.id)
    }
  } catch (error) {
    ElMessage.error(errorMessage(error, '操作失败'))
  } finally {
    actionDialog.saving = false
  }
}

function openResolve(row) {
  resolveDialog.row = row
  resolveDialog.outcome = 'succeeded'
  resolveDialog.note = ''
  resolveDialog.saving = false
  resolveDialog.visible = true
}

async function submitResolve() {
  if (!resolveDialog.note.trim()) {
    ElMessage.warning('请填写核实说明')
    return
  }
  resolveDialog.saving = true
  try {
    await resolveAutomationScheduleRun(detail.job.id, resolveDialog.row.run_id, {
      outcome: resolveDialog.outcome,
      note: resolveDialog.note.trim(),
    })
    ElMessage.success('已提交核实结论')
    resolveDialog.visible = false
    await loadRuns()
    await getAutomationScheduleSummary().then((data) => Object.assign(summary, data))
  } catch (error) {
    ElMessage.error(errorMessage(error, '提交核实结论失败'))
  } finally {
    resolveDialog.saving = false
  }
}

onMounted(() => {
  loadSummary()
  loadJobs()
  loadReference()
})
</script>

<style scoped>
.netops-mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}
.netops-detail-title {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 12px;
}
.netops-drawer-section-title {
  margin: 18px 0 10px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}
.netops-code-block {
  margin: 0;
  padding: 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-primary);
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 240px;
  overflow: auto;
}
.netops-form-section {
  margin: 8px 0 14px;
  padding-left: 8px;
  border-left: 3px solid var(--el-color-primary);
  font-weight: 600;
  color: var(--el-text-color-primary);
}
.netops-form-hint {
  margin-left: 10px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.netops-form-gap {
  display: inline-block;
  width: 14px;
}
.netops-form-approval {
  margin-top: 6px;
}
</style>