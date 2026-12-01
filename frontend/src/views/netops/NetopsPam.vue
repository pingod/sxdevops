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
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openSession(row)">详情</el-button>
                <el-button v-if="canOperate && ['active', 'connecting'].includes(row.status)" link type="danger" size="small" @click.stop="killSession(row)">强制关闭</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无受控会话" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="sessionFilters.page" v-model:page-size="sessionFilters.page_size" :total="sessions.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadSessions" @size-change="resetSessions" />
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
            </el-timeline-item>
          </el-timeline>
          <el-empty v-else description="暂无结构化命令流水" :image-size="60" />
        </template>
        <el-empty v-else description="未加载到会话详情" :image-size="70" />
      </div>
    </el-drawer>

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
              :label="`${item.hostname || item.id} (${item.management_ip || item.business_ip || '-'})`"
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

    <PamTerminalDialog v-model="terminalDialog.visible" :token="terminalDialog.token" :title="terminalDialog.title" />
    <PamRemoteDesktopDialog v-model="rdpDialog.visible" :ws-url="rdpDialog.wsUrl" :title="rdpDialog.title" />
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Lock, RefreshRight } from '@element-plus/icons-vue'
import PamRemoteDesktopDialog from '@/components/netops/PamRemoteDesktopDialog.vue'
import PamTerminalDialog from '@/components/netops/PamTerminalDialog.vue'
import {
  approvePamAccessRequest,
  checkPamJitGrant,
  createPamAccessRequest,
  createPamJitGrant,
  createPamRemoteDesktopSession,
  createPamTerminalSession,
  exportPamSessions,
  getPamRemoteDesktopProfiles,
  getPamSession,
  getPamSessionCommands,
  getPamSessionRecording,
  killPamSession,
  listPamAccessRequests,
  listPamAssets,
  listPamJitGrants,
  listPamSessions,
  rejectPamAccessRequest,
  reviewPamBreakGlass,
  revokePamJitGrant,
  savePamRemoteDesktopProfile,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canRequest = computed(() => authStore.hasPermission('netops.pam.request'))
const canOperate = computed(() => authStore.hasPermission('netops.pam.operate'))
const canAdmin = computed(() => authStore.hasPermission('netops.admin'))

const statusOptions = [
  { value: 'active', label: '活跃' },
  { value: 'history', label: '历史' },
  { value: 'connecting', label: '连接中' },
  { value: 'closed', label: '已关闭' },
  { value: 'error', label: '异常' },
]

const activeTab = ref('sessions')
const loading = reactive({ sessions: false, requests: false, jit: false })
const exporting = ref(false)
const sessionFilters = reactive({
  search: '', status: '', access_level: '', connect_method: '', risk_level: '', page: 1, page_size: 20,
})
const sessions = reactive({ items: [], total: 0 })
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

const detail = reactive({ visible: false, loading: false, session: null, commands: [] })
const recordingLoading = ref(false)
const requestDialog = reactive({ visible: false, saving: false, assetLoading: false, assets: [], form: { asset_id: '', access_level: 'normal', reason: '' } })
const reviewDialog = reactive({ visible: false, saving: false, mode: 'approve', row: null, form: { ttl_minutes: 5, comment: '' } })

const launchDialog = reactive({
  visible: false,
  saving: false,
  assetLoading: false,
  profileSaving: false,
  assets: [],
  profileHint: '选择资产后加载远程桌面档案；未配置时需要先保存。',
  form: { asset_id: '', mode: 'ssh', access_level: 'normal', reason: '', mfa_code: '' },
  profile: { port: 3389, rdp_domain: '', rdp_security_mode: 'nla', clipboard_enabled: false },
})
const terminalDialog = reactive({ visible: false, token: '', title: 'PAM 受控终端' })
const rdpDialog = reactive({ visible: false, wsUrl: '', title: 'PAM 远程桌面' })

function resetLaunchProfile(protocol) {
  Object.assign(launchDialog.profile, {
    port: protocol === 'vnc' ? 5900 : 3389,
    rdp_domain: '',
    rdp_security_mode: 'nla',
    clipboard_enabled: false,
  })
  launchDialog.profileHint = '选择资产后加载远程桌面档案；未配置时需要先保存。'
}

async function loadLaunchAssets(search = '') {
  launchDialog.assetLoading = true
  try {
    const data = await listPamAssets({ search, limit: 50 })
    launchDialog.assets = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    launchDialog.assets = []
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
}
function onTabChange(name) {
  if (name === 'requests' && !requests.items.length) loadRequests()
  if (name === 'sessions' && !sessions.items.length) loadSessions()
  if (name === 'jit' && !jitGrants.items.length) loadJitGrants()
}

async function openSession(row) {
  detail.visible = true
  detail.loading = true
  detail.session = null
  detail.commands = []
  try {
    const [session, commandData] = await Promise.all([
      getPamSession(row.id),
      getPamSessionCommands(row.id),
    ])
    detail.session = session || null
    detail.commands = commandData?.commands || []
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
</style>