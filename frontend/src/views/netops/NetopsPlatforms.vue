<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Cpu /></el-icon></span>
          <h2>平台注册</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ profiles.items.length }}</div>
        <div class="stat-label">平台档案</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ publishedCount }}</div>
        <div class="stat-label">已发布版本</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ boundDevices }}</div>
        <div class="stat-label">绑定设备</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--warning': conflicts.items.length > 0 }">
        <div class="stat-value">{{ conflicts.items.length }}</div>
        <div class="stat-label">待处理识别冲突</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">平台版本与设备识别</span>
          <span class="toolbar-desc">平台档案定义驱动与解析器；版本按草稿、评审、批准、发布流转，发布后绑定设备按版本采集。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.profiles" @click="reloadActive">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage && activeTab === 'profiles'" type="primary" @click="openCreateProfile">新建平台档案</el-button>
        </div>
      </div>

      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane label="平台档案" name="profiles">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="profileSearch" clearable placeholder="搜索平台编码 / 名称 / 厂商" style="width: 260px" />
            </div>
          </div>
          <el-table v-loading="loading.profiles" :data="filteredProfiles" stripe @row-click="openDetail">
            <el-table-column label="平台" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name_zh || row.name_en || row.platform_code }}</span>
                  <span class="netops-device-sub">{{ row.platform_code }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="vendor" label="厂商" min-width="120" />
            <el-table-column label="驱动 / 解析" min-width="180">
              <template #default="{ row }">
                <span>{{ row.connection_driver || '-' }}</span>
                <span class="netops-device-sub">{{ row.parser_platform || '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="来源" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.source === 'SYSTEM' ? 'info' : 'success'">{{ row.source === 'SYSTEM' ? '系统' : '自定义' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="当前版本" min-width="150">
              <template #default="{ row }">
                <span v-if="row.current_release_number">#{{ row.current_release_number }}</span>
                <span v-else class="netops-device-sub">未发布</span>
                <el-tag v-if="row.current_release_status" size="small" :type="releaseTagType(row.current_release_status)">{{ releaseStatusLabel(row.current_release_status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="绑定设备" width="110">
              <template #default="{ row }">
                <span>{{ row.bound_device_count || 0 }}</span>
                <span class="netops-device-sub">在线 {{ row.online_device_count || 0 }}</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="190" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openDetail(row)">详情</el-button>
                <el-button
                  v-if="canManage && row.source !== 'SYSTEM'"
                  link
                  type="primary"
                  size="small"
                  @click.stop="openEditProfile(row)"
                >编辑</el-button>
                <el-button
                  v-if="canManage && row.source !== 'SYSTEM'"
                  link
                  type="danger"
                  size="small"
                  @click.stop="archiveProfile(row)"
                >归档</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="识别冲突" name="conflicts">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="conflictStatus" style="width: 150px" @change="loadConflicts">
                <el-option label="待处理" value="OPEN" />
                <el-option label="已解决" value="RESOLVED" />
                <el-option label="已忽略" value="IGNORED" />
              </el-select>
              <el-button type="primary" :loading="loading.conflicts" @click="loadConflicts">查询</el-button>
              <el-button v-if="canManage" @click="openIdentifyDialog()">平台识别</el-button>
            </div>
          </div>
          <el-table v-loading="loading.conflicts" :data="conflicts.items" stripe>
            <el-table-column label="设备" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.hostname || row.device_id }}</span>
                  <span class="netops-device-sub">{{ row.ip_address || row.device_id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="候选平台" min-width="220">
              <template #default="{ row }">
                <div class="netops-tag-row">
                  <el-tag v-for="item in conflictCandidates(row)" :key="item.code" size="small" type="warning">
                    {{ item.code }}{{ item.confidence ? ` ${item.confidence}` : '' }}
                  </el-tag>
                  <span v-if="!conflictCandidates(row).length" class="netops-device-sub">-</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'OPEN' ? 'warning' : row.status === 'RESOLVED' ? 'success' : 'info'">
                  {{ conflictStatusLabel(row.status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="解决结果" min-width="160">
              <template #default="{ row }">
                <span>{{ row.resolved_profile_id || '-' }}</span>
                <span class="netops-device-sub">{{ row.resolution_reason || '' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="更新时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="160" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="identifyExisting(row)">识别</el-button>
                <el-button v-if="row.status === 'OPEN'" link type="primary" size="small" @click="openBindDialog(row)">绑定档案</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="动作执行" name="actions">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select
                v-model="actionForm.device_id"
                filterable
                remote
                reserve-keyword
                :remote-method="searchActionDevices"
                :loading="actionDevices.loading"
                placeholder="搜索设备（主机名 / IP）"
                style="width: 300px"
                @change="onActionDeviceChange"
              >
                <el-option
                  v-for="item in actionDevices.items"
                  :key="item.id"
                  :label="`${item.hostname || item.id}（${item.ip_address || item.id}）`"
                  :value="item.id"
                />
              </el-select>
              <el-select v-model="actionForm.action_code" filterable placeholder="选择动作" style="width: 230px">
                <el-option
                  v-for="item in actionOptions"
                  :key="item.action_code"
                  :label="`${item.name_zh || item.action_code}（${item.action_code}）`"
                  :value="item.action_code"
                />
              </el-select>
              <el-input v-model="actionForm.parametersText" placeholder="参数 JSON（可选）" style="width: 220px" />
              <el-select
                v-model="actionForm.template_id"
                clearable
                filterable
                placeholder="参数模板"
                style="width: 190px"
                @change="applyActionTemplate"
              >
                <el-option
                  v-for="item in actionTemplates.items"
                  :key="item.id"
                  :label="`${item.name}（${item.action_code}）`"
                  :value="item.id"
                />
              </el-select>
              <el-button v-if="canManage" type="primary" :loading="actionForm.running" @click="runAction">执行动作</el-button>
              <el-button :loading="actionRuns.loading" @click="loadActionRuns">执行记录</el-button>
              <el-button v-if="canManage" @click="openSaveTemplate">保存为模板</el-button>
              <el-button v-if="canManage" @click="openBatchDialog">批量执行</el-button>
              <el-button @click="openTemplateManager">模板管理</el-button>
            </div>
          </div>

          <el-alert
            v-if="actionForm.deviceMissingProfile"
            type="warning"
            :closable="false"
            show-icon
            title="该设备尚未绑定平台档案"
            description="先在「识别冲突」中识别并绑定平台档案，动作执行会使用该档案当前发布的版本。"
          />

          <el-descriptions v-if="actionResult" :column="4" border size="small" style="margin-top: 12px">
            <el-descriptions-item label="结果">
              <el-tag size="small" :type="actionResult.success ? 'success' : 'danger'">
                {{ actionResult.success ? '成功' : '失败' }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="记录数">{{ actionResult.records?.length || 0 }}</el-descriptions-item>
            <el-descriptions-item label="解析状态">{{ actionResult.parse_status || '-' }}</el-descriptions-item>
            <el-descriptions-item label="解析器">{{ actionResult.parser || '-' }}</el-descriptions-item>
            <el-descriptions-item v-if="actionResult.error" label="错误" :span="4">{{ actionResult.error }}</el-descriptions-item>
          </el-descriptions>

          <el-table
            v-if="actionRecords.length"
            :data="actionRecords"
            size="small"
            stripe
            style="margin-top: 10px"
          >
            <el-table-column
              v-for="key in actionColumns"
              :key="key"
              :prop="key"
              :label="key"
              min-width="140"
              show-overflow-tooltip
            />
          </el-table>
          <div v-if="actionRecords.length" class="netops-device-sub" style="margin-top: 6px">
            共 {{ actionResult.records.length }} 条记录，表格展示前 {{ actionRecords.length }} 条。
          </div>

          <div class="netops-drawer-section-title" style="margin-top: 18px">最近执行记录</div>
          <el-table v-loading="actionRuns.loading" :data="actionRuns.items" size="small" stripe>
            <el-table-column label="时间" min-width="170">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column prop="action_code" label="动作" min-width="160" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'SUCCESS' ? 'success' : 'danger'">{{ row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="record_count" label="记录数" width="90" />
            <el-table-column label="耗时" width="100">
              <template #default="{ row }">{{ row.duration_ms }} ms</template>
            </el-table-column>
            <el-table-column label="错误" min-width="180">
              <template #default="{ row }">{{ row.error_code || row.failure_stage || '-' }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无执行记录" :image-size="60" /></template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="detail.visible" size="68%" :destroy-on-close="true">
      <template #header>
        <div class="netops-drawer-title">
          <span>{{ detail.profile?.name_zh || detail.profile?.platform_code || '平台详情' }}</span>
          <el-tag v-if="detail.profile" size="small" :type="detail.profile.source === 'SYSTEM' ? 'info' : 'success'">
            {{ detail.profile.source === 'SYSTEM' ? '系统平台' : '自定义平台' }}
          </el-tag>
        </div>
      </template>
      <div v-loading="loading.detail">
        <template v-if="detail.profile">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="平台编码">{{ detail.profile.platform_code }}</el-descriptions-item>
            <el-descriptions-item label="厂商">{{ detail.profile.vendor || '-' }}</el-descriptions-item>
            <el-descriptions-item label="状态">{{ detail.profile.status || '-' }}</el-descriptions-item>
            <el-descriptions-item label="连接驱动">{{ detail.profile.connection_driver || '-' }}</el-descriptions-item>
            <el-descriptions-item label="解析平台">{{ detail.profile.parser_platform || '-' }}</el-descriptions-item>
            <el-descriptions-item label="绑定设备">
              {{ detail.profile.bound_device_count || 0 }} / 在线 {{ detail.profile.online_device_count || 0 }}
            </el-descriptions-item>
            <el-descriptions-item label="说明" :span="3">{{ detail.profile.description || '-' }}</el-descriptions-item>
          </el-descriptions>

          <div v-if="detail.health" class="netops-platform-health">
            <div class="netops-platform-health-item">
              <span class="label">健康度</span>
              <el-tag size="small" :type="healthTagType(detail.health.health_status)">{{ healthLabel(detail.health.health_status) }}</el-tag>
              <span class="value">{{ detail.health.health_score_available ? detail.health.health_score : '-' }}</span>
            </div>
            <div class="netops-platform-health-item">
              <span class="label">近 7 天成功率</span>
              <span class="value">{{ formatPercent(detail.health.recent_success_rate_pct) }}</span>
            </div>
            <div class="netops-platform-health-item">
              <span class="label">动作覆盖率</span>
              <span class="value">{{ formatPercent(detail.health.command_coverage_pct) }}</span>
            </div>
            <div class="netops-platform-health-item">
              <span class="label">近 7 天执行</span>
              <span class="value">{{ detail.health.recent_run_count }}</span>
            </div>
            <div class="netops-platform-health-item">
              <span class="label">最近执行</span>
              <span class="value">{{ formatTime(detail.health.last_run_at) }}</span>
            </div>
          </div>

          <div class="netops-platform-section">
            <div class="netops-platform-section-head">
              <span class="title">发布版本</span>
              <el-button
                v-if="canManage && detail.profile.source !== 'SYSTEM' && detail.profile.status !== 'ARCHIVED'"
                size="small"
                type="primary"
                :loading="loading.releaseAction"
                @click="createDraft"
              >新建草稿</el-button>
            </div>
            <el-table :data="detail.releases" size="small" highlight-current-row @row-click="selectRelease">
              <el-table-column label="版本" width="90">
                <template #default="{ row }">#{{ row.release_number }}</template>
              </el-table-column>
              <el-table-column label="状态" width="110">
                <template #default="{ row }">
                  <el-tag size="small" :type="releaseTagType(row.status)">{{ releaseStatusLabel(row.status) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="校验" width="100">
                <template #default="{ row }">
                  <el-tag size="small" :type="validationTagType(row.validation_status)">{{ row.validation_status || 'PENDING' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="更新" min-width="160">
                <template #default="{ row }">{{ formatTime(row.updated_at || row.created_at) }}</template>
              </el-table-column>
              <el-table-column label="操作" min-width="260">
                <template #default="{ row }">
                  <el-button v-if="canManage && row.status === 'DRAFT'" link type="primary" size="small" @click.stop="runReleaseAction(row, 'validate')">校验</el-button>
                  <el-button v-if="canManage && row.status === 'DRAFT'" link type="primary" size="small" @click.stop="runReleaseAction(row, 'submit')">提交</el-button>
                  <el-button v-if="canManage && row.status === 'DRAFT'" link type="danger" size="small" @click.stop="removeRelease(row)">删除</el-button>
                  <el-button v-if="canManage && row.status === 'IN_REVIEW'" link type="primary" size="small" @click.stop="runReleaseAction(row, 'withdraw')">撤回</el-button>
                  <el-button v-if="canPublish && row.status === 'IN_REVIEW'" link type="success" size="small" @click.stop="runReleaseAction(row, 'approve')">批准</el-button>
                  <el-button v-if="canPublish && row.status === 'IN_REVIEW'" link type="danger" size="small" @click.stop="openReject(row)">驳回</el-button>
                  <el-button v-if="canPublish && row.status === 'APPROVED'" link type="success" size="small" @click.stop="runReleaseAction(row, 'publish')">发布</el-button>
                  <el-button v-if="canPublish && ['PUBLISHED', 'DEPRECATED'].includes(row.status)" link type="warning" size="small" @click.stop="rollbackRelease(row)">回滚到此版本</el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>

          <div class="netops-platform-section">
            <div class="netops-platform-section-head">
              <span class="title">动作映射</span>
              <span class="sub">版本 #{{ selectedReleaseNumber || '-' }} · 共 {{ detail.actions.length }} 项</span>
            </div>
            <el-table v-loading="loading.actions" :data="detail.actions" size="small" max-height="420">
              <el-table-column label="动作" min-width="200">
                <template #default="{ row }">
                  <span>{{ row.name_zh || row.action_code }}</span>
                  <span class="netops-device-sub">{{ row.action_code }}</span>
                </template>
              </el-table-column>
              <el-table-column label="命令" min-width="260">
                <template #default="{ row }">
                  <span v-if="row.command">{{ row.command }}</span>
                  <span v-else class="netops-device-sub">未配置</span>
                </template>
              </el-table-column>
              <el-table-column label="风险" width="90">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.risk === 'sensitive' ? 'danger' : 'info'">{{ row.risk || '-' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="字段" width="80">
                <template #default="{ row }">{{ contractCount(row.field_contract_json) }}</template>
              </el-table-column>
              <el-table-column label="操作" width="100">
                <template #default="{ row }">
                  <el-button
                    v-if="canManage && isDraftSelected"
                    link
                    type="primary"
                    size="small"
                    @click="openActionEditor(row)"
                  >编辑</el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </template>
      </div>
    </el-drawer>

    <el-dialog v-model="profileDialog.visible" :title="profileDialog.mode === 'create' ? '新建平台档案' : '编辑平台档案'" width="620px">
      <el-form label-width="110px">
        <el-form-item label="平台编码" required>
          <el-input v-model="profileDialog.form.platform_code" placeholder="小写字母开头，如 cisco_ios" />
        </el-form-item>
        <el-form-item label="中文名称">
          <el-input v-model="profileDialog.form.name_zh" />
        </el-form-item>
        <el-form-item label="英文名称">
          <el-input v-model="profileDialog.form.name_en" />
        </el-form-item>
        <el-form-item label="厂商">
          <el-input v-model="profileDialog.form.vendor" />
        </el-form-item>
        <el-form-item label="连接驱动" required>
          <el-select
            v-model="profileDialog.form.connection_driver"
            filterable
            allow-create
            default-first-option
            placeholder="选择或输入驱动"
            style="width: 100%"
          >
            <el-option v-for="item in capabilities.allowed_connection_drivers" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="解析平台" required>
          <el-input v-model="profileDialog.form.parser_platform" placeholder="TextFSM 解析器标识" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="profileDialog.form.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="profileDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="profileDialog.saving" @click="saveProfile">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="actionDialog.visible" title="编辑动作命令" width="640px">
      <el-form label-width="90px">
        <el-form-item label="动作">
          <span>{{ actionDialog.row?.action_code }}</span>
        </el-form-item>
        <el-form-item label="命令" required>
          <el-input v-model="actionDialog.command" type="textarea" :rows="3" placeholder="只允许只读采集命令" />
        </el-form-item>
        <el-form-item label="字段契约">
          <el-input v-model="actionDialog.contract" type="textarea" :rows="8" placeholder='{"field": "string"} 或留空' />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="actionDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="actionDialog.saving" @click="saveAction">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="rejectDialog.visible" title="驳回版本" width="480px">
      <el-input v-model="rejectDialog.reason" type="textarea" :rows="4" placeholder="驳回原因（可选）" />
      <template #footer>
        <el-button @click="rejectDialog.visible = false">取消</el-button>
        <el-button type="danger" :loading="rejectDialog.saving" @click="submitReject">驳回</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="identifyDialog.visible" title="设备平台识别" width="640px">
      <el-form label-width="100px" size="small">
        <el-form-item label="设备 ID">
          <el-input v-model="identifyDialog.deviceId" placeholder="设备 ID" />
        </el-form-item>
        <el-form-item label="命令输出">
          <el-input v-model="identifyDialog.observations" type="textarea" :rows="6" placeholder='可选。JSON 对象，如 {"show version": "..."}；留空则使用已采集库存版本' />
        </el-form-item>
      </el-form>
      <el-alert
        v-if="identifyDialog.detectMessage"
        type="info"
        :closable="false"
        show-icon
        :title="identifyDialog.detectMessage"
        style="margin-bottom: 10px"
      />
      <div v-if="identifyDialog.result" class="netops-platform-section-head">
        <span class="title">识别结果：{{ identifyDialog.result.status || '-' }}</span>
        <span class="sub">{{ sourceLabel(identifyDialog.result.source) }}{{ identifyDialog.result.version ? ` · ${identifyDialog.result.version}` : '' }}</span>
      </div>
      <el-table v-if="identifyDialog.result?.suggestions?.length" :data="identifyDialog.result.suggestions" size="small" max-height="260">
        <el-table-column label="平台" min-width="180">
          <template #default="{ row }">
            <span>{{ row.platform_code }}</span>
            <span class="netops-platform-section-head sub">{{ row.name_zh || row.name_en || '' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="评分" width="90">
          <template #default="{ row }">{{ row.score ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120">
          <template #default="{ row }">
            <el-button v-if="canManage && row.platform_profile_id" link type="primary" size="small" @click="openBindDialog({ device_id: identifyDialog.deviceId, platform_profile_id: row.platform_profile_id })">绑定此档案</el-button>
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="identifyDialog.visible = false">关闭</el-button>
        <el-button :loading="identifyDialog.loading" @click="submitDetect">自动识别</el-button>
        <el-button type="primary" :loading="identifyDialog.loading" @click="submitIdentify">识别</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="bindDialog.visible" title="绑定平台档案" width="520px">
      <el-form label-width="100px" size="small">
        <el-form-item label="设备 ID">
          <span>{{ bindDialog.deviceId }}</span>
        </el-form-item>
        <el-form-item label="平台档案">
          <el-select v-model="bindDialog.profileId" filterable placeholder="选择平台档案" style="width: 100%">
            <el-option v-for="item in profiles.items" :key="item.id" :label="`${item.platform_code} · ${item.name_zh || item.name_en || ''}`" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="兼容性">
          <el-switch v-model="bindDialog.allowVersionMismatch" active-text="允许版本不一致" />
        </el-form-item>
        <el-form-item label="强制覆盖">
          <el-switch v-model="bindDialog.force" active-text="管理员强制换绑" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="bindDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="bindDialog.saving" @click="submitBind">绑定</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="templateDialog.visible"
      :title="templateDialog.editing ? '编辑动作参数模板' : '保存动作参数模板'"
      width="640px"
    >
      <el-form label-width="110px">
        <el-form-item label="模板名称" required>
          <el-input v-model="templateDialog.form.name" maxlength="128" />
        </el-form-item>
        <el-form-item label="动作编码" required>
          <el-input v-model="templateDialog.form.action_code" maxlength="64" placeholder="例如 show_interfaces" />
        </el-form-item>
        <el-form-item label="平台编码">
          <el-input v-model="templateDialog.form.platform_code" maxlength="64" placeholder="可选，例如 huawei_vrp" />
        </el-form-item>
        <el-form-item label="参数 JSON">
          <el-input v-model="templateDialog.form.parametersText" type="textarea" :rows="7" placeholder='{"interface": "GE0/0/1"}' />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="templateDialog.form.description" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="templateDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="templateDialog.saving" @click="saveActionTemplate">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="templateManager.visible" title="动作参数模板" width="860px">
      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="templateManager.search" clearable placeholder="搜索模板名称 / 说明" style="width: 240px" @keyup.enter="loadActionTemplates" />
          <el-button type="primary" @click="loadActionTemplates">查询</el-button>
        </div>
        <div class="workbench-toolbar-right">
          <el-button v-if="canManage" @click="openSaveTemplate">新建模板</el-button>
        </div>
      </div>
      <el-table v-loading="templateManager.loading" :data="actionTemplates.items" size="small" stripe>
        <el-table-column label="模板" min-width="180">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.name }}</span>
              <span class="netops-device-sub">{{ row.description || '未填写说明' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="action_code" label="动作" width="160" />
        <el-table-column prop="platform_code" label="平台" width="130">
          <template #default="{ row }">{{ row.platform_code || '不限' }}</template>
        </el-table-column>
        <el-table-column label="参数" min-width="220">
          <template #default="{ row }">
            <span class="netops-template-params">{{ JSON.stringify(row.parameters || {}) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="更新" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column v-if="canManage" label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="editActionTemplate(row)">编辑</el-button>
            <el-button link type="danger" size="small" @click="removeActionTemplate(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无参数模板" :image-size="60" /></template>
      </el-table>
    </el-dialog>

    <el-dialog v-model="batchDialog.visible" title="批量执行平台动作" width="900px">
      <el-form label-width="100px">
        <el-form-item label="目标设备">
          <el-select
            v-model="batchDialog.deviceIds"
            multiple
            filterable
            remote
            reserve-keyword
            :remote-method="searchActionDevices"
            :loading="actionDevices.loading"
            placeholder="搜索并选择设备（最多 50 台）"
            style="width: 100%"
          >
            <el-option
              v-for="item in actionDevices.items"
              :key="item.id"
              :label="`${item.hostname || item.id}（${item.ip_address || item.id}）`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="参数模板">
          <el-select v-model="batchDialog.templateId" clearable filterable placeholder="可选" style="width: 100%" @change="applyBatchTemplate">
            <el-option
              v-for="item in actionTemplates.items"
              :key="item.id"
              :label="`${item.name}（${item.action_code}）`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="动作编码" required>
          <el-input v-model="batchDialog.actionCode" maxlength="64" placeholder="选择模板后可自动填充" />
        </el-form-item>
        <el-form-item label="参数 JSON">
          <el-input v-model="batchDialog.parametersText" type="textarea" :rows="4" />
        </el-form-item>
      </el-form>
      <div v-if="batchDialog.result" style="margin-top: 8px">
        <el-alert
          :title="`成功 ${batchDialog.result.succeeded} 台，失败 ${batchDialog.result.failed} 台`"
          :type="batchDialog.result.failed ? 'warning' : 'success'"
          :closable="false"
          show-icon
        />
        <el-table :data="batchDialog.result.items" size="small" stripe style="margin-top: 10px" max-height="280">
          <el-table-column prop="device_id" label="设备" min-width="180" />
          <el-table-column label="结果" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="row.success ? 'success' : 'danger'">{{ row.success ? '成功' : '失败' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="record_count" label="记录数" width="90" />
          <el-table-column prop="parse_status" label="解析状态" width="110" />
          <el-table-column prop="error" label="错误" min-width="220" show-overflow-tooltip />
        </el-table>
      </div>
      <template #footer>
        <el-button @click="batchDialog.visible = false">关闭</el-button>
        <el-button type="primary" :loading="batchDialog.running" @click="runBatchAction">执行</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Cpu, RefreshRight } from '@element-plus/icons-vue'
import {
  approvePlatformRelease,
  batchExecutePlatformActions,
  createPlatformActionTemplate,
  createPlatformProfile,
  createPlatformRelease,
  deletePlatformActionTemplate,
  deletePlatformProfile,
  deletePlatformRelease,
  executePlatformAction,
  listPlatformActionTemplates,
  updatePlatformActionTemplate,
  getPlatformCapabilities,
  getPlatformProfile,
  getPlatformProfileHealth,
  bindDevicePlatform,
  detectDevicePlatform,
  identifyDevicePlatform,
  listDeviceActionRuns,
  listDevices,
  listPlatformConflicts,
  listPlatformProfileActions,
  listPlatformProfiles,
  publishPlatformRelease,
  rejectPlatformRelease,
  rollbackPlatformProfile,
  submitPlatformRelease,
  updatePlatformProfile,
  updatePlatformReleaseAction,
  validatePlatformRelease,
  withdrawPlatformRelease,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.platform.manage'))
const canPublish = computed(() => authStore.hasPermission('netops.platform.publish'))

const activeTab = ref('profiles')
const profileSearch = ref('')
const conflictStatus = ref('OPEN')
const loading = reactive({
  profiles: false,
  conflicts: false,
  detail: false,
  actions: false,
  releaseAction: false,
})
const profiles = reactive({ items: [] })
const conflicts = reactive({ items: [] })
const capabilities = reactive({ allowed_connection_drivers: [] })

const detail = reactive({
  visible: false,
  profile: null,
  health: null,
  releases: [],
  selectedReleaseId: '',
  actions: [],
})
const profileDialog = reactive({
  visible: false,
  saving: false,
  mode: 'create',
  form: emptyProfileForm(),
})
const actionDialog = reactive({ visible: false, saving: false, row: null, command: '', contract: '{}' })
const rejectDialog = reactive({ visible: false, saving: false, release: null, reason: '' })
const identifyDialog = reactive({
  visible: false,
  loading: false,
  deviceId: '',
  observations: '',
  result: null,
  detectMessage: '',
})
const bindDialog = reactive({
  visible: false,
  saving: false,
  deviceId: '',
  profileId: '',
  allowVersionMismatch: false,
  force: false,
})

const actionDevices = reactive({ items: [], loading: false, loaded: false })
const actionForm = reactive({
  device_id: '',
  action_code: '',
  parametersText: '',
  template_id: '',
  running: false,
  deviceMissingProfile: false,
})
const actionOptions = ref([])
const actionResult = ref(null)
const actionRuns = reactive({ items: [], loading: false })
const actionTemplates = reactive({ items: [], loading: false })
const templateDialog = reactive({
  visible: false,
  saving: false,
  editing: null,
  form: {
    name: '',
    action_code: '',
    platform_code: '',
    parametersText: '{}',
    description: '',
  },
})
const templateManager = reactive({ visible: false, loading: false, search: '' })
const batchDialog = reactive({
  visible: false,
  running: false,
  deviceIds: [],
  templateId: '',
  actionCode: '',
  parametersText: '{}',
  result: null,
})
const actionRecords = computed(() => (actionResult.value?.records || []).slice(0, 50))
const actionColumns = computed(() => {
  const first = actionRecords.value[0]
  return first ? Object.keys(first).slice(0, 10) : []
})

const filteredProfiles = computed(() => {
  const keyword = profileSearch.value.trim().toLowerCase()
  if (!keyword) return profiles.items
  return profiles.items.filter((row) => [
    row.platform_code,
    row.name_zh,
    row.name_en,
    row.vendor,
  ].some((value) => String(value || '').toLowerCase().includes(keyword)))
})
const publishedCount = computed(() => profiles.items.filter((row) => row.current_release_status === 'PUBLISHED').length)
const boundDevices = computed(() => profiles.items.reduce((total, row) => total + Number(row.bound_device_count || 0), 0))
const selectedRelease = computed(() => detail.releases.find((row) => row.id === detail.selectedReleaseId) || null)
const selectedReleaseNumber = computed(() => selectedRelease.value?.release_number || '')
const isDraftSelected = computed(() => selectedRelease.value?.status === 'DRAFT')

function emptyProfileForm() {
  return {
    id: '',
    platform_code: '',
    name_zh: '',
    name_en: '',
    vendor: '',
    connection_driver: '',
    parser_platform: '',
    description: '',
  }
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function formatPercent(value) {
  if (value === null || value === undefined) return '-'
  return `${Number(value).toFixed(2)}%`
}
function releaseStatusLabel(value) {
  const labels = {
    DRAFT: '草稿',
    IN_REVIEW: '评审中',
    APPROVED: '已批准',
    PUBLISHED: '已发布',
    DEPRECATED: '已废弃',
  }
  return labels[value] || value || '-'
}
function releaseTagType(value) {
  const types = {
    DRAFT: 'info',
    IN_REVIEW: 'warning',
    APPROVED: 'primary',
    PUBLISHED: 'success',
    DEPRECATED: 'info',
  }
  return types[value] || 'info'
}
function validationTagType(value) {
  const types = { PASSED: 'success', FAILED: 'danger', PENDING: 'info' }
  return types[value] || 'info'
}
function healthLabel(value) {
  const labels = { healthy: '健康', warning: '告警', critical: '异常', unknown: '未知' }
  return labels[value] || value || '-'
}
function healthTagType(value) {
  const types = { healthy: 'success', warning: 'warning', critical: 'danger', unknown: 'info' }
  return types[value] || 'info'
}
function sourceLabel(value) {
  const labels = {
    snmp_live: '实时 SNMP',
    snmp_inventory: 'SNMP 库存版本',
    cli: 'CLI 识别命令',
    observations: '命令输出比对',
  }
  return labels[value] || value || ''
}
function conflictStatusLabel(value) {
  const labels = { OPEN: '待处理', RESOLVED: '已解决', IGNORED: '已忽略' }
  return labels[value] || value || '-'
}
function conflictCandidates(row) {
  const candidates = Array.isArray(row.platform_candidates) ? row.platform_candidates : []
  return candidates.map((item) => {
    if (typeof item === 'string') return { code: item, confidence: '' }
    return {
      code: item.platform_code || item.code || item.platform || '-',
      confidence: item.confidence || item.score || '',
    }
  })
}
function contractCount(value) {
  if (!value) return 0
  try {
    const parsed = typeof value === 'string' ? JSON.parse(value) : value
    return parsed && typeof parsed === 'object' ? Object.keys(parsed).length : 0
  } catch (error) {
    return 0
  }
}

async function loadProfiles() {
  loading.profiles = true
  try {
    const data = await listPlatformProfiles()
    profiles.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.profiles = false
  }
}
async function loadConflicts() {
  loading.conflicts = true
  try {
    const data = await listPlatformConflicts({ status: conflictStatus.value, limit: 200 })
    conflicts.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.conflicts = false
  }
}
async function loadCapabilities() {
  try {
    const data = await getPlatformCapabilities()
    capabilities.allowed_connection_drivers = Array.isArray(data?.allowed_connection_drivers)
      ? data.allowed_connection_drivers
      : []
  } catch (error) {
    // 能力清单加载失败不影响档案浏览
  }
}
function reloadActive() {
  if (activeTab.value === 'conflicts') {
    loadConflicts()
    return
  }
  loadProfiles()
  loadConflicts()
}
function onTabChange() {
  if (activeTab.value === 'conflicts') loadConflicts()
  if (activeTab.value === 'actions') {
    if (!actionDevices.loaded) searchActionDevices('')
    if (!actionTemplates.items.length) loadActionTemplates()
  }
}

async function searchActionDevices(keyword) {
  actionDevices.loading = true
  try {
    const data = await listDevices({ keyword: keyword || '', page_size: 20 })
    actionDevices.items = Array.isArray(data?.items) ? data.items : []
    actionDevices.loaded = true
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    actionDevices.loading = false
  }
}

async function onActionDeviceChange(deviceId) {
  actionForm.action_code = ''
  actionResult.value = null
  actionRuns.items = []
  const device = actionDevices.items.find((item) => item.id === deviceId)
  actionForm.deviceMissingProfile = !device?.platform_profile_id
  if (!device?.platform_profile_id) {
    actionOptions.value = []
    return
  }
  try {
    const data = await listPlatformProfileActions(device.platform_profile_id)
    actionOptions.value = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    actionOptions.value = []
  }
}

function parseActionParameters() {
  const text = actionForm.parametersText.trim()
  if (!text) return {}
  const parsed = JSON.parse(text)
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('参数必须是 JSON 对象')
  }
  return parsed
}

async function runAction() {
  if (!actionForm.device_id) {
    ElMessage.warning('请先选择设备')
    return
  }
  if (!actionForm.action_code) {
    ElMessage.warning('请选择动作')
    return
  }
  let parameters
  try {
    parameters = parseActionParameters()
  } catch (error) {
    ElMessage.error(error.message || '参数 JSON 无效')
    return
  }
  actionForm.running = true
  try {
    actionResult.value = await executePlatformAction({
      device_id: actionForm.device_id,
      action_code: actionForm.action_code,
      parameters,
    })
    if (actionResult.value?.success) {
      ElMessage.success(`动作执行完成，解析 ${actionResult.value.records?.length || 0} 条记录`)
    } else {
      ElMessage.warning(actionResult.value?.error || '动作执行失败')
    }
    await loadActionRuns()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '动作执行失败')
  } finally {
    actionForm.running = false
  }
}

async function loadActionRuns() {
  if (!actionForm.device_id) {
    ElMessage.warning('请先选择设备')
    return
  }
  actionRuns.loading = true
  try {
    const data = await listDeviceActionRuns(actionForm.device_id, { limit: 20 })
    actionRuns.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载执行记录失败')
  } finally {
    actionRuns.loading = false
  }
}

function parseJsonObject(text, label) {
  const raw = String(text || '').trim()
  if (!raw) return {}
  const parsed = JSON.parse(raw)
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error(`${label}必须是 JSON 对象`)
  }
  return parsed
}

async function loadActionTemplates() {
  actionTemplates.loading = true
  templateManager.loading = true
  try {
    const data = await listPlatformActionTemplates({
      search: templateManager.search || undefined,
    })
    actionTemplates.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    actionTemplates.loading = false
    templateManager.loading = false
  }
}

function openTemplateManager() {
  templateManager.visible = true
  loadActionTemplates()
}

function openSaveTemplate() {
  templateDialog.editing = null
  Object.assign(templateDialog.form, {
    name: '',
    action_code: actionForm.action_code || '',
    platform_code: '',
    parametersText: actionForm.parametersText || '{}',
    description: '',
  })
  templateDialog.visible = true
}

function editActionTemplate(row) {
  templateDialog.editing = row.id
  Object.assign(templateDialog.form, {
    name: row.name || '',
    action_code: row.action_code || '',
    platform_code: row.platform_code || '',
    parametersText: JSON.stringify(row.parameters || {}, null, 2),
    description: row.description || '',
  })
  templateDialog.visible = true
}

async function saveActionTemplate() {
  if (!templateDialog.form.name.trim() || !templateDialog.form.action_code.trim()) {
    ElMessage.warning('请填写模板名称与动作编码')
    return
  }
  let parameters
  try {
    parameters = parseJsonObject(templateDialog.form.parametersText, '参数')
  } catch (error) {
    ElMessage.error(error.message || '参数 JSON 无效')
    return
  }
  const payload = {
    name: templateDialog.form.name.trim(),
    action_code: templateDialog.form.action_code.trim(),
    platform_code: templateDialog.form.platform_code.trim(),
    parameters,
    description: templateDialog.form.description,
  }
  templateDialog.saving = true
  try {
    if (templateDialog.editing) {
      await updatePlatformActionTemplate(templateDialog.editing, payload)
      ElMessage.success('参数模板已更新')
    } else {
      await createPlatformActionTemplate(payload)
      ElMessage.success('参数模板已创建')
    }
    templateDialog.visible = false
    await loadActionTemplates()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '保存参数模板失败')
  } finally {
    templateDialog.saving = false
  }
}

async function removeActionTemplate(row) {
  try {
    await ElMessageBox.confirm(`删除参数模板 ${row.name}？`, '删除模板', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deletePlatformActionTemplate(row.id)
    ElMessage.success('参数模板已删除')
    if (actionForm.template_id === row.id) actionForm.template_id = ''
    if (batchDialog.templateId === row.id) batchDialog.templateId = ''
    await loadActionTemplates()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '删除参数模板失败')
  }
}

function applyActionTemplate(templateId) {
  const template = actionTemplates.items.find(item => item.id === templateId)
  if (!template) return
  actionForm.action_code = template.action_code
  actionForm.parametersText = JSON.stringify(template.parameters || {}, null, 2)
}

function applyBatchTemplate(templateId) {
  const template = actionTemplates.items.find(item => item.id === templateId)
  if (!template) return
  batchDialog.actionCode = template.action_code
  batchDialog.parametersText = JSON.stringify(template.parameters || {}, null, 2)
}

function openBatchDialog() {
  batchDialog.deviceIds = []
  batchDialog.templateId = ''
  batchDialog.actionCode = actionForm.action_code || ''
  batchDialog.parametersText = '{}'
  batchDialog.result = null
  batchDialog.visible = true
  loadActionTemplates()
  if (!actionDevices.loaded) searchActionDevices('')
}

async function runBatchAction() {
  if (!batchDialog.deviceIds.length) {
    ElMessage.warning('请选择目标设备')
    return
  }
  if (!batchDialog.actionCode.trim()) {
    ElMessage.warning('请填写动作编码或选择参数模板')
    return
  }
  let parameters
  try {
    parameters = parseJsonObject(batchDialog.parametersText, '参数')
  } catch (error) {
    ElMessage.error(error.message || '参数 JSON 无效')
    return
  }
  batchDialog.running = true
  try {
    batchDialog.result = await batchExecutePlatformActions({
      device_ids: batchDialog.deviceIds,
      template_id: batchDialog.templateId || undefined,
      action_code: batchDialog.actionCode.trim(),
      parameters,
    })
    if (batchDialog.result.failed) {
      ElMessage.warning(`批量执行完成：成功 ${batchDialog.result.succeeded} 台，失败 ${batchDialog.result.failed} 台`)
    } else {
      ElMessage.success(`批量执行完成：成功 ${batchDialog.result.succeeded} 台`)
    }
    await loadActionTemplates()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '批量执行失败')
  } finally {
    batchDialog.running = false
  }
}

async function openDetail(row) {
  if (!row?.id) return
  detail.visible = true
  detail.profile = null
  detail.health = null
  detail.releases = []
  detail.actions = []
  detail.selectedReleaseId = ''
  loading.detail = true
  try {
    const [profile, health] = await Promise.all([
      getPlatformProfile(row.id),
      getPlatformProfileHealth(row.id, { range_hours: 168 }).catch(() => null),
    ])
    detail.profile = profile
    detail.health = health
    detail.releases = Array.isArray(profile?.releases) ? profile.releases : []
    detail.selectedReleaseId = profile?.current_release_id || detail.releases[0]?.id || ''
    await loadActions()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.detail = false
  }
}

async function refreshDetail() {
  if (!detail.profile?.id) return
  const profileId = detail.profile.id
  try {
    const profile = await getPlatformProfile(profileId)
    detail.profile = profile
    detail.releases = Array.isArray(profile?.releases) ? profile.releases : []
    if (!detail.releases.some((item) => item.id === detail.selectedReleaseId)) {
      detail.selectedReleaseId = profile?.current_release_id || detail.releases[0]?.id || ''
    }
    await loadActions()
    loadProfiles()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function loadActions() {
  if (!detail.profile?.id) return
  loading.actions = true
  try {
    const params = detail.selectedReleaseId ? { release_id: detail.selectedReleaseId } : {}
    const data = await listPlatformProfileActions(detail.profile.id, params)
    detail.actions = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    detail.actions = []
  } finally {
    loading.actions = false
  }
}

function selectRelease(row) {
  if (!row?.id || row.id === detail.selectedReleaseId) return
  detail.selectedReleaseId = row.id
  loadActions()
}

function openCreateProfile() {
  profileDialog.mode = 'create'
  profileDialog.form = emptyProfileForm()
  profileDialog.visible = true
}
function openEditProfile(row) {
  profileDialog.mode = 'edit'
  profileDialog.form = {
    id: row.id,
    platform_code: row.platform_code || '',
    name_zh: row.name_zh || '',
    name_en: row.name_en || '',
    vendor: row.vendor || '',
    connection_driver: row.connection_driver || '',
    parser_platform: row.parser_platform || '',
    description: row.description || '',
  }
  profileDialog.visible = true
}
async function saveProfile() {
  const form = profileDialog.form
  if (!form.platform_code.trim() || !form.connection_driver.trim() || !form.parser_platform.trim()) {
    ElMessage.warning('平台编码、连接驱动与解析平台为必填项')
    return
  }
  const payload = {
    platform_code: form.platform_code.trim(),
    name_zh: form.name_zh.trim(),
    name_en: form.name_en.trim(),
    vendor: form.vendor.trim(),
    connection_driver: form.connection_driver.trim(),
    parser_platform: form.parser_platform.trim(),
    description: form.description.trim(),
  }
  profileDialog.saving = true
  try {
    if (profileDialog.mode === 'create') {
      await createPlatformProfile(payload)
      ElMessage.success('平台档案已创建')
    } else {
      await updatePlatformProfile(form.id, payload)
      ElMessage.success('平台档案已更新')
      if (detail.visible && detail.profile?.id === form.id) await refreshDetail()
    }
    profileDialog.visible = false
    loadProfiles()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    profileDialog.saving = false
  }
}

async function archiveProfile(row) {
  try {
    await ElMessageBox.confirm(
      `归档平台档案 ${row.platform_code}？归档后不可再维护版本。`,
      '归档平台档案',
      { type: 'warning' },
    )
  } catch (error) {
    return
  }
  try {
    await deletePlatformProfile(row.id)
    ElMessage.success('平台档案已归档')
    loadProfiles()
    if (detail.visible && detail.profile?.id === row.id) detail.visible = false
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function createDraft() {
  if (!detail.profile?.id) return
  loading.releaseAction = true
  try {
    await createPlatformRelease(detail.profile.id)
    ElMessage.success('草稿版本已创建')
    await refreshDetail()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.releaseAction = false
  }
}

async function runReleaseAction(row, action) {
  if (!row?.id) return
  if (action === 'publish') {
    try {
      await ElMessageBox.confirm(
        `发布版本 #${row.release_number}？发布后将立即用于绑定设备。`,
        '发布平台版本',
        { type: 'warning' },
      )
    } catch (error) {
      return
    }
  }
  loading.releaseAction = true
  try {
    const handlers = {
      validate: validatePlatformRelease,
      submit: submitPlatformRelease,
      withdraw: withdrawPlatformRelease,
      approve: approvePlatformRelease,
      publish: publishPlatformRelease,
    }
    await handlers[action](row.id)
    const messages = {
      validate: '校验完成',
      submit: '版本已提交评审',
      withdraw: '版本已撤回',
      approve: '版本已批准',
      publish: '版本已发布',
    }
    ElMessage.success(messages[action] || '操作完成')
    await refreshDetail()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.releaseAction = false
  }
}

function openReject(row) {
  rejectDialog.release = row
  rejectDialog.reason = ''
  rejectDialog.visible = true
}
async function submitReject() {
  if (!rejectDialog.release?.id) return
  rejectDialog.saving = true
  try {
    await rejectPlatformRelease(rejectDialog.release.id, { reason: rejectDialog.reason.trim() })
    ElMessage.success('版本已驳回')
    rejectDialog.visible = false
    await refreshDetail()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    rejectDialog.saving = false
  }
}

async function removeRelease(row) {
  try {
    await ElMessageBox.confirm(`删除草稿版本 #${row.release_number}？`, '删除草稿版本', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await deletePlatformRelease(row.id)
    ElMessage.success('草稿版本已删除')
    await refreshDetail()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function rollbackRelease(row) {
  if (!detail.profile?.id || !row?.id) return
  try {
    await ElMessageBox.confirm(
      `将平台回滚到版本 #${row.release_number}？当前发布版本会转为已废弃。`,
      '回滚平台版本',
      { type: 'warning' },
    )
  } catch (error) {
    return
  }
  loading.releaseAction = true
  try {
    await rollbackPlatformProfile(detail.profile.id, { release_id: row.id })
    ElMessage.success('平台已回滚')
    await refreshDetail()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.releaseAction = false
  }
}

function openActionEditor(row) {
  actionDialog.row = row
  actionDialog.command = row.command || ''
  actionDialog.contract = row.field_contract_json || '{}'
  actionDialog.visible = true
}
async function saveAction() {
  const row = actionDialog.row
  if (!row || !detail.selectedReleaseId) return
  if (!actionDialog.command.trim()) {
    ElMessage.warning('命令不能为空')
    return
  }
  let contract = {}
  try {
    const parsed = JSON.parse(actionDialog.contract || '{}')
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) contract = parsed
    else throw new Error('invalid')
  } catch (error) {
    ElMessage.warning('字段契约必须是 JSON 对象')
    return
  }
  actionDialog.saving = true
  try {
    await updatePlatformReleaseAction(detail.selectedReleaseId, row.action_code, {
      command: actionDialog.command.trim(),
      field_contract: contract,
    })
    ElMessage.success('动作命令已保存')
    actionDialog.visible = false
    await refreshDetail()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    actionDialog.saving = false
  }
}

function openIdentifyDialog(row = null) {
  identifyDialog.deviceId = row?.device_id || ''
  identifyDialog.observations = ''
  identifyDialog.result = null
  identifyDialog.detectMessage = ''
  identifyDialog.visible = true
}

function observationsPayload(value) {
  const text = String(value || '').trim()
  if (!text) return {}
  try {
    const parsed = JSON.parse(text)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      ElMessage.warning('命令输出必须是 JSON 对象')
      return null
    }
    return parsed
  } catch (error) {
    ElMessage.warning(`命令输出不是合法 JSON：${error.message}`)
    return null
  }
}

async function submitIdentify() {
  if (!identifyDialog.deviceId.trim()) {
    ElMessage.warning('请填写设备 ID')
    return
  }
  const observations = observationsPayload(identifyDialog.observations)
  if (observations === null) return
  identifyDialog.loading = true
  identifyDialog.detectMessage = ''
  try {
    identifyDialog.result = observations && Object.keys(observations).length
      ? await identifyDevicePlatform(identifyDialog.deviceId.trim(), { observations })
      : await identifyDevicePlatform(identifyDialog.deviceId.trim(), {})
    await loadConflicts()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '平台识别失败')
  } finally {
    identifyDialog.loading = false
  }
}

async function submitDetect() {
  if (!identifyDialog.deviceId.trim()) {
    ElMessage.warning('请填写设备 ID')
    return
  }
  identifyDialog.loading = true
  identifyDialog.detectMessage = ''
  try {
    const result = await detectDevicePlatform(identifyDialog.deviceId.trim(), {})
    identifyDialog.result = result?.data || null
    identifyDialog.detectMessage = result?.message || ''
    await loadConflicts()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '自动识别失败')
  } finally {
    identifyDialog.loading = false
  }
}

async function identifyExisting(row) {
  openIdentifyDialog(row)
  identifyDialog.observations = ''
  try {
    identifyDialog.loading = true
    identifyDialog.result = await identifyDevicePlatform(row.device_id, {})
    await loadConflicts()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '平台识别失败')
  } finally {
    identifyDialog.loading = false
  }
}

function openBindDialog(row) {
  bindDialog.deviceId = row?.device_id || identifyDialog.deviceId
  bindDialog.profileId = row?.platform_profile_id || ''
  bindDialog.allowVersionMismatch = false
  bindDialog.force = false
  bindDialog.visible = true
}

async function submitBind() {
  if (!bindDialog.deviceId || !bindDialog.profileId) {
    ElMessage.warning('请选择平台档案')
    return
  }
  bindDialog.saving = true
  try {
    await bindDevicePlatform(bindDialog.deviceId, {
      platform_profile_id: bindDialog.profileId,
      allow_version_mismatch: bindDialog.allowVersionMismatch,
      force: bindDialog.force,
    })
    ElMessage.success('设备平台档案已绑定')
    bindDialog.visible = false
    await loadConflicts()
    await loadProfiles()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '绑定平台档案失败')
  } finally {
    bindDialog.saving = false
  }
}

onMounted(() => {
  loadProfiles()
  loadConflicts()
  loadCapabilities()
})
</script>

<style scoped>
.netops-drawer-title {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 16px;
  font-weight: 600;
}

.netops-platform-health {
  display: flex;
  flex-wrap: wrap;
  gap: 18px 28px;
  padding: 14px 16px;
  margin: 16px 0;
  background: var(--el-fill-color-lighter);
  border-radius: 8px;
}

.netops-platform-health-item {
  display: flex;
  align-items: center;
  gap: 8px;
}

.netops-platform-health-item .label {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-platform-health-item .value {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-platform-section {
  margin-top: 18px;
}

.netops-platform-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.netops-platform-section-head .title {
  font-weight: 600;
}

.netops-platform-section-head .sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.netops-template-params {
  color: var(--el-text-color-secondary);
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  word-break: break-all;
}
</style>