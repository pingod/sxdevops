<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><DocumentChecked /></el-icon></span>
          <h2>巡检中心</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ runTotal }}</div>
        <div class="stat-label">巡检记录</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ scheduleTotal }}</div>
        <div class="stat-label">巡检计划</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ latestRun?.avg_health_score ?? '-' }}</div>
        <div class="stat-label">最近平均健康分</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ latestAbnormal }}</div>
        <div class="stat-label">最近异常设备</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">巡检与计划</span>
          <span class="toolbar-desc">巡检同步采集设备连通性、指标与合规项；计划由调度器按 cron 触发。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.runs" @click="reloadActive">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openRunDialog">
            <el-icon><VideoPlay /></el-icon>
            立即巡检
          </el-button>
        </div>
      </div>

      <el-tabs v-model="activeTab" class="netops-inspection-tabs" @tab-change="onTabChange">
        <el-tab-pane label="巡检记录" name="runs">
          <div class="inspection-trend">
            <div class="inspection-trend-head">
              <div class="toolbar-head">
                <span class="toolbar-title">健康趋势</span>
                <span class="toolbar-desc">按天取当天最后一次巡检的汇总；窗口内共 {{ trendTotals.runs }} 次巡检，最近设备 {{ trendTotals.devices }} 台</span>
              </div>
              <el-radio-group v-model="trendDays" size="small" @change="loadTrends">
                <el-radio-button :value="7">7 天</el-radio-button>
                <el-radio-button :value="30">30 天</el-radio-button>
                <el-radio-button :value="90">90 天</el-radio-button>
              </el-radio-group>
            </div>
            <div v-loading="trendLoading" class="inspection-trend-body">
              <div v-show="trendItems.length" ref="trendChartRef" class="inspection-trend-chart"></div>
              <el-empty v-if="!trendLoading && !trendItems.length" description="窗口内暂无巡检记录" :image-size="60" />
            </div>
          </div>
          <el-table v-loading="loading.runs" :data="runs" stripe @row-click="openRunDetail">
            <el-table-column label="巡检" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name || row.schedule_name || '手动巡检' }}</span>
                  <span class="netops-device-sub">{{ formatTime(row.started_at) }} · {{ triggerLabel(row.trigger_type) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'completed' ? 'success' : row.status === 'running' ? 'warning' : 'danger'">
                  {{ row.status === 'completed' ? '已完成' : row.status === 'running' ? '执行中' : '失败' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="设备" width="180">
              <template #default="{ row }">
                <span>{{ row.total_devices || 0 }} 台</span>
                <span class="netops-device-sub">成功 {{ row.success_count || 0 }} / 不可达 {{ row.unreachable_count || 0 }}</span>
              </template>
            </el-table-column>
            <el-table-column label="健康分布" width="190">
              <template #default="{ row }">
                <span class="netops-health-dot netops-health-dot--ok">{{ row.healthy_count || 0 }}</span>
                <span class="netops-health-dot netops-health-dot--warn">{{ row.warning_count || 0 }}</span>
                <span class="netops-health-dot netops-health-dot--danger">{{ row.critical_count || 0 }}</span>
              </template>
            </el-table-column>
            <el-table-column label="平均分" width="100">
              <template #default="{ row }">{{ row.avg_health_score ?? '-' }}</template>
            </el-table-column>
            <el-table-column label="耗时" min-width="150">
              <template #default="{ row }">{{ formatTime(row.started_at) }} → {{ formatTime(row.completed_at) }}</template>
            </el-table-column>
            <el-table-column label="报告" width="100" fixed="right">
              <template #default="{ row }">
                <div @click.stop>
                  <el-dropdown trigger="click" @command="(fmt) => downloadReport(row, fmt)">
                    <el-button link type="primary" size="small" :loading="exportingKey === `${row.id}:xlsx`">导出</el-button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="xlsx">Excel 报表</el-dropdown-item>
                        <el-dropdown-item command="pdf">PDF 报表</el-dropdown-item>
                        <el-dropdown-item command="html">HTML 报表</el-dropdown-item>
                        <el-dropdown-item command="json">JSON 数据</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </div>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无巡检记录" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="runFilters.page" v-model:page-size="runFilters.page_size" :total="runTotal" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadRuns" @size-change="resetRuns" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="巡检计划" name="schedules">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-button v-if="canManage" type="primary" @click="openScheduleDialog()">新建计划</el-button>
            </div>
          </div>
          <el-table v-loading="loading.schedules" :data="schedules" stripe>
            <el-table-column label="计划" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ row.description || '未填写说明' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="范围" min-width="150">
              <template #default="{ row }">{{ scopeLabel(row.scope_type) }}{{ row.scope_filter ? ` · ${row.scope_filter}` : '' }}</template>
            </el-table-column>
            <el-table-column label="触发" min-width="180">
              <template #default="{ row }">
                <span>{{ row.cron_expr || '一次性' }}</span>
                <span v-if="row.scheduled_at" class="netops-device-sub">{{ formatTime(row.scheduled_at) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="启用" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="Number(row.enabled) ? 'success' : 'info'">{{ Number(row.enabled) ? '启用' : '停用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="上次执行" min-width="160">
              <template #default="{ row }">{{ formatTime(row.last_run_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage" link type="primary" size="small" @click="openScheduleDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeSchedule(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无巡检计划" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="scheduleFilters.page" v-model:page-size="scheduleFilters.page_size" :total="scheduleTotal" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadSchedules" @size-change="resetSchedules" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="检查项" name="items">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="itemFilters.q" clearable placeholder="搜索检查项 / 命令 / OID" style="width: 240px" @keyup.enter="resetItems" />
              <el-select v-model="itemFilters.category" clearable placeholder="分类" style="width: 150px">
                <el-option v-for="(count, name) in itemFacets.categories || {}" :key="name" :label="`${name || '未分类'} (${count})`" :value="name" />
              </el-select>
              <el-select v-model="itemFilters.method" clearable placeholder="采集方式" style="width: 140px">
                <el-option v-for="(count, name) in itemFacets.methods || {}" :key="name" :label="`${name} (${count})`" :value="name" />
              </el-select>
              <el-button type="primary" @click="resetItems">查询</el-button>
              <el-button v-if="canManage" @click="openItemDialog()">新建检查项</el-button>
            </div>
          </div>
          <el-table v-loading="loading.items" :data="items" stripe>
            <el-table-column label="检查项" min-width="240">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name_zh || row.name }}</span>
                  <span class="netops-device-sub">{{ row.check_key }} · {{ row.name }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="category" label="分类" width="130" />
            <el-table-column label="方式" width="130">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.method }}</span>
                  <span v-if="row.script_id" class="netops-device-sub">脚本 {{ scriptName(row.script_id) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="vendor" label="厂商" width="120" />
            <el-table-column label="阈值" min-width="160">
              <template #default="{ row }">
                <span v-if="row.warning_threshold !== null && row.warning_threshold !== undefined">警告 {{ row.warning_threshold }}</span>
                <span v-if="row.critical_threshold !== null && row.critical_threshold !== undefined"> · 严重 {{ row.critical_threshold }}</span>
                <span v-if="(row.warning_threshold === null || row.warning_threshold === undefined) && (row.critical_threshold === null || row.critical_threshold === undefined)">-</span>
                <span class="netops-device-sub">{{ row.unit || '' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage" link type="primary" size="small" @click="openItemDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeItem(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无检查项" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="itemFilters.page" v-model:page-size="itemFilters.page_size" :total="itemTotal" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadItems" @size-change="resetItems" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="关联规则" name="rules">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="ruleFilters.q" clearable placeholder="搜索规则 / 说明" style="width: 220px" @keyup.enter="resetRules" />
              <el-select v-model="ruleFilters.severity" clearable placeholder="风险等级" style="width: 140px">
                <el-option label="严重" value="critical" />
                <el-option label="警告" value="warning" />
              </el-select>
              <el-button type="primary" @click="resetRules">查询</el-button>
              <el-button v-if="canManage" @click="openRuleDialog()">新建规则</el-button>
            </div>
          </div>
          <el-table v-loading="loading.rules" :data="rules" stripe>
            <el-table-column label="规则" min-width="230">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name_zh || row.name }}</span>
                  <span class="netops-device-sub">{{ row.id }} · 优先级 {{ row.priority }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="等级" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.severity === 'critical' ? 'danger' : row.severity === 'warning' ? 'warning' : 'info'">
                  {{ severityLabel(row.severity) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="触发条件" min-width="280">
              <template #default="{ row }">{{ ruleConditionsText(row) }}</template>
            </el-table-column>
            <el-table-column label="处置建议" min-width="220" show-overflow-tooltip>
              <template #default="{ row }">{{ row.suggestion || '-' }}</template>
            </el-table-column>
            <el-table-column label="启用" width="90">
              <template #default="{ row }">
                <el-switch :model-value="row.enabled" :disabled="!canManage" @change="(value) => toggleRule(row, value)" />
              </template>
            </el-table-column>
            <el-table-column label="操作" width="130" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage" link type="primary" size="small" @click="openRuleDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeRule(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无关联规则" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="ruleFilters.page" v-model:page-size="ruleFilters.page_size" :total="ruleTotal" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadRules" @size-change="resetRules" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="执行历史" name="history">
          <div class="audit-grid execution-summary-grid">
            <div class="audit-card audit-card--inline">
              <div class="stat-value">{{ executionSummary.total }}</div>
              <div class="stat-label">近 {{ executionSummary.window_hours }} 小时执行</div>
            </div>
            <div class="audit-card audit-card--inline">
              <div class="stat-value">{{ executionSummary.pending }}</div>
              <div class="stat-label">待执行</div>
            </div>
            <div class="audit-card audit-card--inline audit-card--warning">
              <div class="stat-value">{{ executionSummary.running }}</div>
              <div class="stat-label">执行中</div>
            </div>
            <div class="audit-card audit-card--inline audit-card--success">
              <div class="stat-value">{{ executionSummary.success }}</div>
              <div class="stat-label">成功</div>
            </div>
            <div class="audit-card audit-card--inline audit-card--danger">
              <div class="stat-value">{{ executionSummary.abnormal }}</div>
              <div class="stat-label">异常</div>
            </div>
          </div>
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="historyFilters.query" clearable placeholder="搜索名称 / 执行人 / 状态" style="width: 240px" @keyup.enter="resetHistory" />
              <el-select v-model="historyFilters.trigger_type" style="width: 140px" @change="resetHistory">
                <el-option label="全部来源" value="all" />
                <el-option label="手动执行" value="manual" />
                <el-option label="计划触发" value="plan" />
                <el-option label="定时作业" value="job" />
              </el-select>
              <el-button type="primary" @click="resetHistory">查询</el-button>
            </div>
            <div class="workbench-toolbar-right">
              <el-button :loading="loading.history" @click="loadHistory">刷新</el-button>
            </div>
          </div>
          <el-table v-loading="loading.history" :data="historyRows" stripe>
            <el-table-column label="执行" min-width="240">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name || row.id }}</span>
                  <span class="netops-device-sub">{{ formatTime(row.started_at) }} · {{ historyTriggerLabel(row.trigger_type) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="来源" width="120">
              <template #default="{ row }">
                <el-tag size="small" effect="plain">{{ historySourceLabel(row.source) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="historyStatusTag(row.status)">{{ historyStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="设备" width="150">
              <template #default="{ row }">
                <span>{{ row.total_devices || 0 }} 台</span>
                <span class="netops-device-sub">成功 {{ row.success_count || 0 }} / 失败 {{ row.failed_count || 0 }}</span>
              </template>
            </el-table-column>
            <el-table-column label="部分 / 跳过" width="120">
              <template #default="{ row }">{{ row.partial_count || 0 }} / {{ row.skipped_count || 0 }}</template>
            </el-table-column>
            <el-table-column label="执行人" width="140" show-overflow-tooltip>
              <template #default="{ row }">{{ row.created_by || '-' }}</template>
            </el-table-column>
            <el-table-column label="耗时" width="110">
              <template #default="{ row }">{{ historyDuration(row.duration_ms) }}</template>
            </el-table-column>
            <template #empty><el-empty description="窗口内暂无执行记录" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="historyFilters.page" v-model:page-size="historyFilters.page_size" :total="historyTotal" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadHistory" @size-change="resetHistory" />
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="runDetail.visible" :title="`巡检详情 · ${formatTime(runDetail.run?.started_at)}`" size="76%">
      <div v-loading="runDetail.loading">
        <el-descriptions v-if="runDetail.run" :column="4" border size="small">
          <el-descriptions-item label="状态">{{ runDetail.run.status }}</el-descriptions-item>
          <el-descriptions-item label="触发">{{ triggerLabel(runDetail.run.trigger_type) }}</el-descriptions-item>
          <el-descriptions-item label="设备总数">{{ runDetail.run.total_devices || 0 }}</el-descriptions-item>
          <el-descriptions-item label="平均健康分">{{ runDetail.run.avg_health_score ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="健康 / 警告">{{ runDetail.run.healthy_count || 0 }} / {{ runDetail.run.warning_count || 0 }}</el-descriptions-item>
          <el-descriptions-item label="严重 / 不可达">{{ runDetail.run.critical_count || 0 }} / {{ runDetail.run.unreachable_count || 0 }}</el-descriptions-item>
          <el-descriptions-item label="范围">{{ scopeLabel(runDetail.run.scope_type) }}{{ runDetail.run.scope_filter ? ` · ${runDetail.run.scope_filter}` : '' }}</el-descriptions-item>
          <el-descriptions-item label="执行人">{{ runDetail.run.created_by || '-' }}</el-descriptions-item>
        </el-descriptions>

        <div v-if="runDetail.run" class="workbench-card-actions inspection-report-actions">
          <el-dropdown trigger="click" @command="(fmt) => downloadReport(runDetail.run, fmt)">
            <el-button type="primary" plain :loading="Boolean(exportingKey)">导出巡检报告</el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="xlsx">Excel 报表</el-dropdown-item>
                <el-dropdown-item command="pdf">PDF 报表</el-dropdown-item>
                <el-dropdown-item command="html">HTML 报表</el-dropdown-item>
                <el-dropdown-item command="json">JSON 数据</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>

        <div class="netops-drawer-section-title">设备结果</div>
        <el-table :data="runDetail.run?.results || []" size="small" stripe>
          <el-table-column label="设备" min-width="200">
            <template #default="{ row }">
              <div class="netops-device-cell">
                <span>{{ row.hostname || row.device_id }}</span>
                <span class="netops-device-sub">{{ row.ip_address || '-' }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="健康" width="110">
            <template #default="{ row }">
              <el-tag size="small" :type="healthTagType(row.health_status)">{{ healthLabel(row.health_status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="health_score" label="评分" width="80" />
          <el-table-column label="连通性" width="120">
            <template #default="{ row }">Ping {{ Number(row.ping_ok) ? '通' : '断' }} · SSH {{ Number(row.ssh_ok) ? '通' : '断' }}</template>
          </el-table-column>
          <el-table-column label="CPU / 内存" width="140">
            <template #default="{ row }">{{ metricValue(row.cpu_usage) }} / {{ metricValue(row.memory_usage) }}</template>
          </el-table-column>
          <el-table-column label="发现" min-width="200">
            <template #default="{ row }">
              <span>{{ findingSummary(row.findings_json) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="关联风险" min-width="200">
            <template #default="{ row }">
              <span>{{ correlatedRiskSummary(row.correlated_risks_json) }}</span>
            </template>
          </el-table-column>
          <template #empty><el-empty description="暂无设备结果" :image-size="70" /></template>
        </el-table>
      </div>
    </el-drawer>

    <el-dialog v-model="runDialog.visible" title="立即巡检" width="560px">
      <el-form label-width="110px">
        <el-form-item label="巡检范围">
          <el-select v-model="runDialog.form.scope_type" style="width: 100%">
            <el-option v-for="item in scopeOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="runDialog.form.scope_type !== 'all'" label="范围值">
          <el-input v-model="runDialog.form.scope_filter" :placeholder="scopePlaceholder" />
        </el-form-item>
        <el-form-item label="管理凭据">
          <el-switch v-model="runDialog.form.use_admin_creds" />
          <span class="netops-form-hint">使用设备的管理员凭据采集</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="runDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="runDialog.saving" @click="submitRun">开始巡检</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="scheduleDialog.visible" :title="scheduleDialog.id ? '编辑巡检计划' : '新建巡检计划'" width="620px">
      <el-form label-width="110px">
        <el-form-item label="计划名称"><el-input v-model="scheduleDialog.form.name" /></el-form-item>
        <el-form-item label="cron 表达式"><el-input v-model="scheduleDialog.form.cron_expr" placeholder="如 30 2 * * *（5 段 cron，北京时间）" /></el-form-item>
        <el-form-item label="一次性时间">
          <el-date-picker v-model="scheduleDialog.form.scheduled_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" placeholder="不填则按 cron 循环" style="width: 100%" />
        </el-form-item>
        <el-form-item label="巡检范围">
          <el-select v-model="scheduleDialog.form.scope_type" style="width: 100%">
            <el-option v-for="item in scopeOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="scheduleDialog.form.scope_type !== 'all'" label="范围值">
          <el-input v-model="scheduleDialog.form.scope_filter" :placeholder="scheduleScopePlaceholder" />
        </el-form-item>
        <el-form-item label="说明"><el-input v-model="scheduleDialog.form.description" type="textarea" :rows="2" /></el-form-item>
        <el-form-item v-if="scheduleDialog.id" label="启用">
          <el-switch v-model="scheduleDialog.form.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="scheduleDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="scheduleDialog.saving" @click="submitSchedule">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="itemDialog.visible" :title="itemDialog.id ? '编辑检查项' : '新建检查项'" width="720px">
      <el-form label-width="110px">
        <el-form-item label="名称（英文）"><el-input v-model="itemDialog.form.name" /></el-form-item>
        <el-form-item label="名称（中文）"><el-input v-model="itemDialog.form.name_zh" /></el-form-item>
        <el-form-item label="分类"><el-input v-model="itemDialog.form.category" placeholder="如 system / interface" /></el-form-item>
        <el-form-item label="检查键"><el-input v-model="itemDialog.form.check_key" /></el-form-item>
        <el-form-item label="采集方式">
          <el-select v-model="itemDialog.form.method" style="width: 100%">
            <el-option label="SNMP" value="SNMP" />
            <el-option label="CLI" value="CLI" />
            <el-option label="Shell" value="SHELL" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="itemDialog.form.method === 'SHELL'" label="采集脚本">
          <el-select
            v-model="itemDialog.form.script_id"
            clearable
            filterable
            :loading="inspectionScriptLoading"
            style="width: 100%"
            placeholder="选择已发布的 Shell 脚本；留空则使用下方命令"
          >
            <el-option
              v-for="item in inspectionScripts"
              :key="item.id"
              :label="`${item.name || item.id} · ${item.platform || '通用平台'}`"
              :value="item.id"
            />
          </el-select>
          <div class="netops-form-hint">绑定脚本后按脚本内容采集，脚本须为已发布状态且与设备平台匹配。</div>
        </el-form-item>
        <el-form-item label="命令 / OID">
          <el-input v-model="itemDialog.form.command" placeholder="CLI 命令" />
          <el-input v-model="itemDialog.form.oid" placeholder="SNMP OID" style="margin-top: 8px" />
        </el-form-item>
        <el-form-item label="厂商"><el-input v-model="itemDialog.form.vendor" placeholder="留空表示通用" /></el-form-item>
        <el-form-item label="单位"><el-input v-model="itemDialog.form.unit" /></el-form-item>
        <el-form-item label="警告 / 严重">
          <el-input v-model="itemDialog.form.warning_threshold" placeholder="警告阈值" />
          <span class="netops-form-gap" />
          <el-input v-model="itemDialog.form.critical_threshold" placeholder="严重阈值" />
        </el-form-item>
        <el-form-item label="说明"><el-input v-model="itemDialog.form.description" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="itemDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="itemDialog.saving" @click="submitItem">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="ruleDialog.visible" :title="ruleDialog.originalId ? '编辑关联规则' : '新建关联规则'" width="760px">
      <el-form label-width="110px">
        <el-form-item label="规则标识">
          <el-input v-model="ruleDialog.form.id" :disabled="Boolean(ruleDialog.originalId)" placeholder="英文、数字、下划线或短横线" />
        </el-form-item>
        <el-form-item label="中文名称"><el-input v-model="ruleDialog.form.name_zh" placeholder="如 二层环路风险" /></el-form-item>
        <el-form-item label="英文名称"><el-input v-model="ruleDialog.form.name" placeholder="如 l2_loop_risk" /></el-form-item>
        <el-form-item label="风险等级">
          <el-select v-model="ruleDialog.form.severity" style="width: 100%">
            <el-option label="严重" value="critical" />
            <el-option label="警告" value="warning" />
            <el-option label="提示" value="info" />
          </el-select>
        </el-form-item>
        <el-form-item label="优先级">
          <el-input-number v-model="ruleDialog.form.priority" :min="1" :max="1000" />
          <span class="netops-form-hint">数值越小越先匹配，影响报告中的风险排序</span>
        </el-form-item>
        <el-form-item label="触发条件">
          <div class="inspection-rule-conditions">
            <div v-for="(condition, index) in ruleDialog.form.conditions" :key="index" class="inspection-rule-condition">
              <el-input v-model="condition.metric" placeholder="指标，如 cpu_util" />
              <el-select v-model="condition.op" style="width: 100px">
                <el-option v-for="op in ruleOperators" :key="op" :label="op" :value="op" />
              </el-select>
              <el-input v-model="condition.value" placeholder="阈值，如 80" style="width: 130px" />
              <el-button link type="danger" :disabled="ruleDialog.form.conditions.length <= 1" @click="removeRuleCondition(index)">移除</el-button>
            </div>
            <el-button size="small" @click="addRuleCondition">添加条件</el-button>
            <div class="netops-form-hint">全部条件同时满足才触发；指标名与巡检采集指标一致。</div>
          </div>
        </el-form-item>
        <el-form-item label="规则说明"><el-input v-model="ruleDialog.form.description" type="textarea" :rows="2" /></el-form-item>
        <el-form-item label="处置建议"><el-input v-model="ruleDialog.form.suggestion" type="textarea" :rows="2" /></el-form-item>
        <el-form-item label="启用"><el-switch v-model="ruleDialog.form.enabled" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="ruleDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="ruleDialog.saving" @click="submitRule">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DocumentChecked, RefreshRight, VideoPlay } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import {
  createInspectionItem,
  createInspectionRule,
  createInspectionSchedule,
  deleteInspectionItem,
  deleteInspectionRule,
  deleteInspectionSchedule,
  exportInspectionReport,
  getInspectionExecutionSummary,
  getInspectionRun,
  getInspectionTrends,
  listAutomationScripts,
  listInspectionExecutionHistory,
  listInspectionItems,
  listInspectionRules,
  listInspectionRuns,
  listInspectionSchedules,
  runInspection,
  updateInspectionItem,
  updateInspectionRule,
  updateInspectionSchedule,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.inspection.manage'))

const scopeOptions = [
  { value: 'all', label: '全部设备' },
  { value: 'site', label: '按站点' },
  { value: 'device', label: '单台设备' },
  { value: 'devices', label: '多台设备（ID 逗号分隔）' },
  { value: 'role', label: '按角色' },
  { value: 'ip', label: '按 IP（逗号分隔）' },
  { value: 'tags', label: '按标签（编码逗号分隔）' },
]
const scopeLabels = Object.fromEntries(scopeOptions.map((item) => [item.value, item.label]))
const scopePlaceholders = {
  site: '站点名称',
  device: '设备 ID',
  devices: '设备 ID，逗号分隔',
  role: '设备角色',
  ip: 'IP 地址，逗号分隔',
  tags: '标签编码，逗号分隔',
}

const activeTab = ref('runs')
const loading = reactive({ runs: false, schedules: false, items: false, rules: false, history: false })
const runs = ref([])
const runTotal = ref(0)
const schedules = ref([])
const scheduleTotal = ref(0)
const items = ref([])
const itemTotal = ref(0)
const itemFacets = ref({})
const rules = ref([])
const ruleTotal = ref(0)
const runFilters = reactive({ page: 1, page_size: 20 })
const scheduleFilters = reactive({ page: 1, page_size: 20 })
const itemFilters = reactive({ q: '', category: '', method: '', page: 1, page_size: 20 })
const ruleFilters = reactive({ q: '', severity: '', page: 1, page_size: 20 })
const loaded = reactive({ runs: false, schedules: false, items: false, rules: false, history: false })
const ruleOperators = ['>', '>=', '<', '<=', '==', '!=']

const runDetail = reactive({ visible: false, loading: false, run: null })
const exportingKey = ref('')
const trendDays = ref(30)
const trendItems = ref([])
const trendTotals = ref({ runs: 0, devices: 0, avg_health_score: 0 })
const trendLoading = ref(false)
const trendChartRef = ref()
let trendChart = null

const historyRows = ref([])
const historyTotal = ref(0)
const historyFilters = reactive({ query: '', trigger_type: 'all', page: 1, page_size: 20 })
const executionSummary = reactive({
  pending: 0, running: 0, success: 0, abnormal: 0, total: 0, window_hours: 24,
})

const historySourceLabels = {
  inspection: '巡检',
  playbook: 'Playbook',
  config_backup: '配置备份',
}
const historyTriggerLabels = { manual: '手动', plan: '计划', job: '定时作业', all: '全部' }
const historyStatusLabels = {
  pending: '待执行',
  queued: '排队中',
  running: '执行中',
  awaiting_approval: '待审批',
  success: '成功',
  completed: '已完成',
  failed: '失败',
  partial_failure: '部分失败',
  skipped: '已跳过',
  cancelled: '已取消',
}

function historySourceLabel(value) {
  return historySourceLabels[value] || value || '-'
}

function historyTriggerLabel(value) {
  return historyTriggerLabels[value] || value || '-'
}

function historyStatusLabel(value) {
  return historyStatusLabels[String(value || '').toLowerCase()] || value || '-'
}

function historyStatusTag(value) {
  const status = String(value || '').toLowerCase()
  if (['success', 'completed'].includes(status)) return 'success'
  if (['running', 'pending', 'queued', 'awaiting_approval'].includes(status)) return 'warning'
  if (['failed', 'partial_failure', 'cancelled'].includes(status)) return 'danger'
  return 'info'
}

function historyDuration(value) {
  const ms = Number(value)
  if (!Number.isFinite(ms) || ms < 0) return '-'
  if (ms < 1000) return `${ms} ms`
  const seconds = Math.round(ms / 1000)
  if (seconds < 60) return `${seconds} 秒`
  const minutes = Math.floor(seconds / 60)
  return `${minutes} 分 ${seconds % 60} 秒`
}

async function loadExecutionSummary() {
  try {
    const data = await getInspectionExecutionSummary({ window_hours: 24 })
    Object.assign(executionSummary, {
      pending: Number(data?.pending || 0),
      running: Number(data?.running || 0),
      success: Number(data?.success || 0),
      abnormal: Number(data?.abnormal || 0),
      total: Number(data?.total || 0),
      window_hours: Number(data?.window_hours || 24),
    })
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载执行状态汇总失败'))
  }
}

async function loadHistory() {
  loading.history = true
  try {
    const params = { page: historyFilters.page, page_size: historyFilters.page_size }
    if (historyFilters.query.trim()) params.query = historyFilters.query.trim()
    if (historyFilters.trigger_type && historyFilters.trigger_type !== 'all') {
      params.trigger_type = historyFilters.trigger_type
    }
    const data = await listInspectionExecutionHistory(params)
    historyRows.value = data?.items || []
    historyTotal.value = data?.total || 0
    loaded.history = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载执行历史失败'))
  } finally {
    loading.history = false
  }
}

function resetHistory() {
  historyFilters.page = 1
  loadHistory()
}

async function loadTrends() {
  trendLoading.value = true
  try {
    const data = await getInspectionTrends({ days: trendDays.value })
    trendItems.value = data?.items || []
    trendTotals.value = data?.totals || { runs: 0, devices: 0, avg_health_score: 0 }
    await nextTick()
    renderTrendChart()
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载巡检趋势失败'))
  } finally {
    trendLoading.value = false
  }
}

function renderTrendChart() {
  if (!trendChartRef.value || !trendItems.value.length) return
  if (!trendChart) trendChart = echarts.init(trendChartRef.value)
  const labels = trendItems.value.map((item) => String(item.date || '').slice(5))
  const series = [
    ['正常', 'healthy_count', '#16a34a'],
    ['告警', 'warning_count', '#d97706'],
    ['异常', 'critical_count', '#dc2626'],
    ['不可达', 'unreachable_count', '#64748b'],
  ].map(([name, key, color]) => ({
    name,
    type: 'line',
    smooth: true,
    symbolSize: 6,
    data: trendItems.value.map((item) => Number(item[key] || 0)),
    itemStyle: { color },
    lineStyle: { color, width: 2 },
  }))
  trendChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { top: 0, right: 0 },
    grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    xAxis: { type: 'category', boundaryGap: false, data: labels },
    yAxis: { type: 'value', minInterval: 1 },
    series,
  }, { notMerge: true })
}

function onTrendResize() {
  trendChart?.resize()
}

async function downloadReport(row, format) {
  const runId = row?.id
  if (!runId) return
  exportingKey.value = `${runId}:${format}`
  try {
    const blob = await exportInspectionReport(runId, format)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `inspection_${runId}_${new Date().toISOString().slice(0, 10).replace(/-/g, '')}.${format}`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
    ElMessage.success('巡检报告已开始下载')
  } catch (error) {
    let message = '导出巡检报告失败'
    const data = error?.response?.data
    if (data instanceof Blob) {
      try {
        const payload = JSON.parse(await data.text())
        message = payload?.detail || message
      } catch {
        // 非 JSON 错误响应，保留默认提示
      }
    } else if (data?.detail) {
      message = data.detail
    }
    ElMessage.error(message)
  } finally {
    exportingKey.value = ''
  }
}
const runDialog = reactive({
  visible: false,
  saving: false,
  form: { scope_type: 'all', scope_filter: '', use_admin_creds: false },
})
const scheduleDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const itemDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const ruleDialog = reactive({
  visible: false,
  originalId: '',
  saving: false,
  form: emptyRuleForm(),
})
const inspectionScripts = ref([])
const inspectionScriptLoading = ref(false)

function scriptName(scriptId) {
  if (!scriptId) return ''
  const found = inspectionScripts.value.find((item) => item.id === scriptId)
  return found ? found.name || scriptId : scriptId
}

async function loadInspectionScripts() {
  if (inspectionScripts.value.length || inspectionScriptLoading.value) return
  inspectionScriptLoading.value = true
  try {
    const data = await listAutomationScripts({ status: 'released', script_type: 'shell', page_size: 100 })
    inspectionScripts.value = data?.items || []
  } catch {
    inspectionScripts.value = []
  } finally {
    inspectionScriptLoading.value = false
  }
}

const latestRun = computed(() => runs.value[0] || null)
const latestAbnormal = computed(() => {
  const run = latestRun.value
  if (!run) return '-'
  return Number(run.critical_count || 0) + Number(run.warning_count || 0)
})
const scopePlaceholder = computed(() => scopePlaceholders[runDialog.form.scope_type] || '')
const scheduleScopePlaceholder = computed(() => scopePlaceholders[scheduleDialog.form.scope_type] || '')

function scopeLabel(value) {
  return scopeLabels[value] || value || '-'
}

function triggerLabel(value) {
  return { manual: '手动', scheduled: '定时', schedule: '定时' }[value] || value || '-'
}

function healthLabel(value) {
  return { healthy: '健康', warning: '警告', critical: '严重', unknown: '未知' }[value] || value || '未知'
}

function healthTagType(value) {
  if (value === 'healthy') return 'success'
  if (value === 'warning') return 'warning'
  if (value === 'critical') return 'danger'
  return 'info'
}

function metricValue(value) {
  if (value === null || value === undefined || value === '') return '-'
  const number = Number(value)
  return Number.isNaN(number) ? String(value) : `${Math.round(number * 10) / 10}%`
}

function findingSummary(value) {
  if (!value) return '-'
  try {
    const findings = typeof value === 'string' ? JSON.parse(value) : value
    if (!Array.isArray(findings) || !findings.length) return '-'
    return findings.map((item) => item.title || item.message || item.type || '发现').slice(0, 3).join('；')
  } catch {
    return String(value).slice(0, 120)
  }
}

function correlatedRiskSummary(value) {
  try {
    const risks = typeof value === 'string' ? JSON.parse(value || '[]') : value
    if (!Array.isArray(risks) || !risks.length) return '-'
    return risks.map((item) => item.rule_name || item.name_zh || '关联风险').join('；')
  } catch {
    return '-'
  }
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

async function loadRuns() {
  loading.runs = true
  try {
    const data = await listInspectionRuns({ ...runFilters })
    runs.value = data?.items || []
    runTotal.value = data?.total || 0
    loaded.runs = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载巡检记录失败'))
  } finally {
    loading.runs = false
  }
}

async function loadSchedules() {
  loading.schedules = true
  try {
    const data = await listInspectionSchedules({ ...scheduleFilters })
    schedules.value = data?.items || []
    scheduleTotal.value = data?.total || 0
    loaded.schedules = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载巡检计划失败'))
  } finally {
    loading.schedules = false
  }
}

async function loadItems() {
  loading.items = true
  try {
    const params = { ...itemFilters }
    if (!params.q) delete params.q
    if (!params.category) delete params.category
    if (!params.method) delete params.method
    const data = await listInspectionItems(params)
    items.value = data?.items || []
    itemTotal.value = data?.total || 0
    itemFacets.value = data?.facets || {}
    loaded.items = true
    if (items.value.some((item) => item.script_id)) loadInspectionScripts()
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载检查项失败'))
  } finally {
    loading.items = false
  }
}

async function loadRules() {
  loading.rules = true
  try {
    const params = { ...ruleFilters }
    if (!params.q) delete params.q
    if (!params.severity) delete params.severity
    const data = await listInspectionRules(params)
    rules.value = data?.items || []
    ruleTotal.value = data?.total || 0
    loaded.rules = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载关联规则失败'))
  } finally {
    loading.rules = false
  }
}

function resetRuns() {
  runFilters.page = 1
  loadRuns()
}

function resetSchedules() {
  scheduleFilters.page = 1
  loadSchedules()
}

function resetItems() {
  itemFilters.page = 1
  loadItems()
}

function resetRules() {
  ruleFilters.page = 1
  loadRules()
}

function onTabChange(name) {
  if (name === 'runs' && !loaded.runs) loadRuns()
  if (name === 'schedules' && !loaded.schedules) loadSchedules()
  if (name === 'items' && !loaded.items) loadItems()
  if (name === 'rules' && !loaded.rules) loadRules()
  if (name === 'history' && !loaded.history) {
    loadHistory()
    loadExecutionSummary()
  }
}

function reloadActive() {
  if (activeTab.value === 'runs') loadRuns()
  else if (activeTab.value === 'schedules') loadSchedules()
  else if (activeTab.value === 'items') loadItems()
  else if (activeTab.value === 'rules') loadRules()
  else if (activeTab.value === 'history') {
    loadHistory()
    loadExecutionSummary()
  }
}

async function openRunDetail(row) {
  runDetail.visible = true
  runDetail.loading = true
  runDetail.run = null
  try {
    runDetail.run = await getInspectionRun(row.id)
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载巡检详情失败'))
  } finally {
    runDetail.loading = false
  }
}

function openRunDialog() {
  runDialog.form = { scope_type: 'all', scope_filter: '', use_admin_creds: false }
  runDialog.visible = true
}

async function submitRun() {
  const form = runDialog.form
  if (form.scope_type !== 'all' && !form.scope_filter.trim()) {
    ElMessage.warning('请填写巡检范围值')
    return
  }
  runDialog.saving = true
  try {
    const payload = await runInspection({
      scope_type: form.scope_type,
      scope_filter: form.scope_filter.trim(),
      use_admin_creds: form.use_admin_creds,
    })
    const result = payload?.data || {}
    ElMessage.success(`巡检完成：${result.total_devices || 0} 台设备，严重 ${result.critical_count || 0} 台`)
    runDialog.visible = false
    activeTab.value = 'runs'
    await Promise.all([loadRuns(), loadTrends()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '巡检执行失败'))
  } finally {
    runDialog.saving = false
  }
}

function openScheduleDialog(row = null) {
  scheduleDialog.id = row?.id || ''
  scheduleDialog.form = row
    ? {
        name: row.name || '',
        cron_expr: row.cron_expr || '',
        scheduled_at: row.scheduled_at || '',
        scope_type: row.scope_type || 'all',
        scope_filter: row.scope_filter || '',
        description: row.description || '',
        enabled: Boolean(Number(row.enabled)),
      }
    : {
        name: '',
        cron_expr: '',
        scheduled_at: '',
        scope_type: 'all',
        scope_filter: '',
        description: '',
        enabled: true,
      }
  scheduleDialog.visible = true
}

async function submitSchedule() {
  const form = scheduleDialog.form
  if (!form.name.trim()) {
    ElMessage.warning('请填写计划名称')
    return
  }
  if (!form.cron_expr.trim() && !form.scheduled_at) {
    ElMessage.warning('请填写 cron 表达式或一次性执行时间')
    return
  }
  if (form.scope_type !== 'all' && !String(form.scope_filter || '').trim()) {
    ElMessage.warning('请填写巡检范围值')
    return
  }
  scheduleDialog.saving = true
  try {
    const payload = {
      name: form.name.trim(),
      cron_expr: form.cron_expr.trim(),
      scheduled_at: form.scheduled_at || '',
      scope_type: form.scope_type,
      scope_filter: String(form.scope_filter || '').trim(),
      description: String(form.description || '').trim(),
    }
    if (scheduleDialog.id) {
      payload.enabled = form.enabled
      await updateInspectionSchedule(scheduleDialog.id, payload)
    } else {
      await createInspectionSchedule(payload)
    }
    ElMessage.success('巡检计划已保存')
    scheduleDialog.visible = false
    await loadSchedules()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存巡检计划失败'))
  } finally {
    scheduleDialog.saving = false
  }
}

async function removeSchedule(row) {
  try {
    await ElMessageBox.confirm(`确认删除巡检计划「${row.name}」？`, '删除计划', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteInspectionSchedule(row.id)
    ElMessage.success('巡检计划已删除')
    await loadSchedules()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除巡检计划失败'))
  }
}

function openItemDialog(row = null) {
  itemDialog.id = row?.id || ''
  itemDialog.form = row
    ? {
        name: row.name || '',
        name_zh: row.name_zh || '',
        category: row.category || '',
        check_key: row.check_key || '',
        method: row.method || 'SNMP',
        script_id: row.script_id || '',
        command: row.command || '',
        oid: row.oid || '',
        vendor: row.vendor || '',
        unit: row.unit || '',
        warning_threshold: row.warning_threshold ?? '',
        critical_threshold: row.critical_threshold ?? '',
        description: row.description || '',
      }
    : {
        name: '',
        name_zh: '',
        category: '',
        check_key: '',
        method: 'SNMP',
        script_id: '',
        command: '',
        oid: '',
        vendor: '',
        unit: '',
        warning_threshold: '',
        critical_threshold: '',
        description: '',
      }
  itemDialog.visible = true
  loadInspectionScripts()
}

async function submitItem() {
  const form = itemDialog.form
  for (const [key, label] of [['name', '英文名称'], ['name_zh', '中文名称'], ['category', '分类'], ['check_key', '检查键']]) {
    if (!String(form[key] || '').trim()) {
      ElMessage.warning(`请填写${label}`)
      return
    }
  }
  itemDialog.saving = true
  try {
    const payload = {
      name: form.name.trim(),
      name_zh: form.name_zh.trim(),
      category: form.category.trim(),
      check_key: form.check_key.trim(),
      method: form.method,
      script_id: form.method === 'SHELL' ? (form.script_id || '') : '',
      command: form.command || '',
      oid: form.oid || '',
      vendor: form.vendor || '',
      unit: form.unit || '',
      warning_threshold: form.warning_threshold === '' ? null : form.warning_threshold,
      critical_threshold: form.critical_threshold === '' ? null : form.critical_threshold,
      description: form.description || '',
    }
    if (itemDialog.id) await updateInspectionItem(itemDialog.id, payload)
    else await createInspectionItem(payload)
    ElMessage.success('检查项已保存')
    itemDialog.visible = false
    await loadItems()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存检查项失败'))
  } finally {
    itemDialog.saving = false
  }
}

async function removeItem(row) {
  try {
    await ElMessageBox.confirm(`确认删除检查项「${row.name_zh || row.name}」？`, '删除检查项', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteInspectionItem(row.id)
    ElMessage.success('检查项已删除')
    await loadItems()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除检查项失败'))
  }
}

function emptyRuleForm() {
  return {
    id: '',
    name: '',
    name_zh: '',
    severity: 'warning',
    priority: 100,
    conditions: [{ metric: '', op: '>', value: '' }],
    description: '',
    suggestion: '',
    enabled: true,
  }
}

function severityLabel(value) {
  return { critical: '严重', warning: '警告', info: '提示' }[value] || value || '-'
}

function ruleConditionsText(row) {
  const conditions = Array.isArray(row?.conditions) ? row.conditions : []
  if (!conditions.length) return '-'
  return conditions.map((item) => `${item.metric} ${item.op} ${item.value}`).join(' 且 ')
}

function addRuleCondition() {
  if (ruleDialog.form.conditions.length >= 20) return
  ruleDialog.form.conditions.push({ metric: '', op: '>', value: '' })
}

function removeRuleCondition(index) {
  if (ruleDialog.form.conditions.length <= 1) return
  ruleDialog.form.conditions.splice(index, 1)
}

function openRuleDialog(row = null) {
  ruleDialog.originalId = row?.id || ''
  ruleDialog.form = row
    ? {
        id: row.id,
        name: row.name || '',
        name_zh: row.name_zh || '',
        severity: row.severity || 'warning',
        priority: row.priority ?? 100,
        conditions: (row.conditions || []).map((item) => ({
          metric: item.metric || '',
          op: item.op || '>',
          value: item.value ?? '',
        })),
        description: row.description || '',
        suggestion: row.suggestion || '',
        enabled: Boolean(row.enabled),
      }
    : emptyRuleForm()
  if (!ruleDialog.form.conditions.length) {
    ruleDialog.form.conditions = [{ metric: '', op: '>', value: '' }]
  }
  ruleDialog.visible = true
}

async function submitRule() {
  const form = ruleDialog.form
  if (!ruleDialog.originalId && !String(form.id || '').trim()) {
    ElMessage.warning('请填写规则标识')
    return
  }
  if (!String(form.name_zh || '').trim()) {
    ElMessage.warning('请填写规则中文名称')
    return
  }
  const conditions = []
  for (const [index, item] of form.conditions.entries()) {
    const metric = String(item.metric || '').trim()
    const rawValue = String(item.value ?? '').trim()
    if (!metric || rawValue === '') {
      ElMessage.warning(`第 ${index + 1} 条条件缺少指标或阈值`)
      return
    }
    const numeric = Number(rawValue)
    conditions.push({
      metric,
      op: item.op || '>',
      value: Number.isNaN(numeric) ? rawValue : numeric,
    })
  }
  ruleDialog.saving = true
  try {
    const payload = {
      id: String(form.id || '').trim(),
      name: String(form.name || '').trim(),
      name_zh: String(form.name_zh || '').trim(),
      severity: form.severity,
      priority: form.priority,
      conditions,
      description: String(form.description || '').trim(),
      suggestion: String(form.suggestion || '').trim(),
      enabled: form.enabled,
    }
    if (ruleDialog.originalId) await updateInspectionRule(ruleDialog.originalId, payload)
    else await createInspectionRule(payload)
    ElMessage.success('关联规则已保存')
    ruleDialog.visible = false
    await loadRules()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存关联规则失败'))
  } finally {
    ruleDialog.saving = false
  }
}

async function toggleRule(row, value) {
  try {
    const updated = await updateInspectionRule(row.id, { enabled: value })
    row.enabled = Boolean(updated?.enabled ?? value)
    ElMessage.success(row.enabled ? '规则已启用' : '规则已停用')
  } catch (error) {
    ElMessage.error(errorMessage(error, '更新规则状态失败'))
    await loadRules()
  }
}

async function removeRule(row) {
  try {
    await ElMessageBox.confirm(`确认删除关联规则「${row.name_zh || row.name}」？`, '删除规则', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteInspectionRule(row.id)
    ElMessage.success('关联规则已删除')
    await loadRules()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除关联规则失败'))
  }
}

onMounted(() => {
  loadRuns()
  loadSchedules()
  loadTrends()
  window.addEventListener('resize', onTrendResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', onTrendResize)
  trendChart?.dispose()
  trendChart = null
})
</script>

<style scoped>
.execution-summary-grid {
  grid-template-columns: repeat(5, minmax(0, 1fr));
  margin-bottom: 12px;
}
@media (max-width: 1200px) {
  .execution-summary-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 768px) {
  .execution-summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.inspection-report-actions {
  margin-top: 12px;
  justify-content: flex-end;
}
.inspection-trend {
  margin-bottom: 16px;
  padding: 14px 16px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  background: var(--el-bg-color);
}
.inspection-trend-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}
.inspection-trend-body {
  min-height: 120px;
}
.inspection-trend-chart {
  width: 100%;
  height: 240px;
}
.inspection-rule-conditions {
  width: 100%;
}
.inspection-rule-condition {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  margin-bottom: 8px;
}
.inspection-rule-condition .el-input:first-child {
  flex: 1;
}
.netops-health-dot {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 28px;
  height: 22px;
  margin-right: 6px;
  padding: 0 6px;
  border-radius: 11px;
  font-size: 12px;
  font-weight: 600;
}
.netops-health-dot--ok {
  color: var(--el-color-success);
  background: var(--el-color-success-light-9);
}
.netops-health-dot--warn {
  color: var(--el-color-warning);
  background: var(--el-color-warning-light-9);
}
.netops-health-dot--danger {
  color: var(--el-color-danger);
  background: var(--el-color-danger-light-9);
}
.netops-drawer-section-title {
  margin: 18px 0 10px;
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
</style>