<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Connection /></el-icon></span>
          <h2>WAN 链路</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ summary.total_links || 0 }}</div>
        <div class="stat-label">WAN 链路</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ summary.healthy_links || 0 }}</div>
        <div class="stat-label">健康链路</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ summary.active_alerts || 0 }}</div>
        <div class="stat-label">活跃告警</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ summary.max_util_pct == null ? '-' : Number(summary.max_util_pct).toFixed(1) + '%' }}</div>
        <div class="stat-label">最高利用率</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ (cockpit.active_events || []).length }}</div>
        <div class="stat-label">关联事件</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">WAN 链路列表</span>
          <span class="toolbar-desc">链路状态与利用率来自最近的 WAN 采集结果；点击行查看历史趋势与告警事件。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="refreshActive">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" :loading="collectionTriggering" @click="runWanCollection">
            <el-icon><RefreshRight /></el-icon>
            手动采集
          </el-button>
          <el-button v-if="canManage && activeTab === 'windows'" type="primary" @click="openWindowDialog">
            <el-icon><Plus /></el-icon>
            新建维护窗口
          </el-button>
          <el-button v-if="canManage && activeTab === 'capacity'" :loading="capacityRefreshing" @click="refreshCapacity">
            刷新容量建议
          </el-button>
          <el-button v-if="canManage && activeTab === 'links'" type="primary" @click="openLinkDialog()">
            <el-icon><Plus /></el-icon>
            新建链路
          </el-button>
          <el-button v-if="canManage && activeTab === 'bindings'" type="primary" @click="openBindingDialog">
            <el-icon><Plus /></el-icon>
            新建绑定
          </el-button>
        </div>
      </div>

      <el-tabs v-model="activeTab">
        <el-tab-pane label="WAN 链路" name="links">
      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input
            v-model="filters.keyword"
            clearable
            placeholder="搜索链路 / 接口 / 站点"
            style="width: 240px"
            @keyup.enter="applyFilters"
          />
          <el-input v-model="filters.provider" clearable placeholder="运营商" style="width: 150px" @keyup.enter="applyFilters" />
          <el-select v-model="filters.health_status" clearable placeholder="健康状态" style="width: 140px">
            <el-option label="健康" value="healthy" />
            <el-option label="异常" value="degraded" />
            <el-option label="中断" value="down" />
            <el-option label="未知" value="unknown" />
          </el-select>
          <el-button type="primary" @click="applyFilters">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="items" stripe @row-click="openLink">
        <el-table-column label="链路" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.link_name }}</span>
              <span class="netops-device-sub">{{ row.site_name || row.site_id || '-' }} · {{ row.interface_name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="provider" label="运营商" width="120" />
        <el-table-column label="角色" width="110">
          <template #default="{ row }">{{ linkRoleLabel(row.link_role) }}</template>
        </el-table-column>
        <el-table-column label="健康" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="healthTagType(row.health_status)">
              {{ healthLabel(row.health_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="下行 / 上行利用率" width="160">
          <template #default="{ row }">
            {{ formatPercent(row.download_util_pct) }} / {{ formatPercent(row.upload_util_pct) }}
          </template>
        </el-table-column>
        <el-table-column label="下行 / 上行速率" width="170">
          <template #default="{ row }">
            {{ formatBps(row.download_bps) }} / {{ formatBps(row.upload_bps) }}
          </template>
        </el-table-column>
        <el-table-column prop="active_alert_count" label="告警" width="80" />
        <el-table-column label="采样时间" width="170">
          <template #default="{ row }">{{ formatTime(row.sampled_at) }}</template>
        </el-table-column>
        <el-table-column v-if="canManage" label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openLinkDialog(row)">编辑</el-button>
            <el-button link type="danger" size="small" @click.stop="removeLink(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无 WAN 链路" :image-size="80" />
        </template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="applyFilters"
        />
      </div>
        </el-tab-pane>

        <el-tab-pane label="维护窗口" name="windows">
          <el-alert
            type="info"
            :closable="false"
            show-icon
            title="维护窗口内的 WAN 告警按窗口范围抑制通知；窗口记录保留，不影响链路采样。"
            style="margin-bottom: 12px"
          />
          <el-table v-loading="windowsLoading" :data="windows" stripe>
            <el-table-column prop="name" label="窗口" min-width="180" />
            <el-table-column label="范围" min-width="200">
              <template #default="{ row }">{{ windowScope(row) }}</template>
            </el-table-column>
            <el-table-column prop="recurrence" label="重复" width="90" />
            <el-table-column label="开始" width="170">
              <template #default="{ row }">{{ formatTime(row.starts_at) }}</template>
            </el-table-column>
            <el-table-column label="结束" width="170">
              <template #default="{ row }">{{ formatTime(row.ends_at) }}</template>
            </el-table-column>
            <el-table-column prop="created_by" label="创建人" width="120" />
            <el-table-column label="启用" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '是' : '否' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="110" fixed="right">
              <template #default="{ row }">
                <el-button link type="danger" size="small" @click="removeWindow(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 WAN 维护窗口" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="容量建议" name="capacity">
          <el-table v-loading="capacityLoading" :data="capacityItems" stripe>
            <el-table-column label="链路" min-width="180">
              <template #default="{ row }">{{ linkName(row.link_id) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="capacityTag(row.status)">{{ capacityLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="recommendation" label="建议" min-width="240" />
            <el-table-column label="置信度" width="90">
              <template #default="{ row }">{{ Number(row.confidence || 0).toFixed(2) }}</template>
            </el-table-column>
            <el-table-column label="P95 利用率" width="110">
              <template #default="{ row }">{{ row.evidence?.p95_utilization_pct == null ? '-' : Number(row.evidence.p95_utilization_pct).toFixed(1) + '%' }}</template>
            </el-table-column>
            <el-table-column label="窗口" width="110">
              <template #default="{ row }">{{ row.evidence?.window_days ? row.evidence.window_days + ' 天' : '-' }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="100" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="reviewCapacity(row)">处理</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无容量建议，可先刷新建议" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="告警事件" name="alerts">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="alertFilters.status" clearable placeholder="告警状态" style="width: 130px">
                <el-option label="告警中" value="firing" />
                <el-option label="已确认" value="acknowledged" />
                <el-option label="已恢复" value="resolved" />
                <el-option label="已关闭" value="closed" />
              </el-select>
              <el-select v-model="alertFilters.severity" clearable placeholder="级别" style="width: 120px">
                <el-option label="严重" value="critical" />
                <el-option label="重要" value="major" />
                <el-option label="警告" value="warning" />
                <el-option label="提示" value="info" />
              </el-select>
              <el-input
                v-model="alertFilters.keyword"
                clearable
                placeholder="搜索告警 / 链路"
                style="width: 200px"
                @keyup.enter="applyAlertFilters"
              />
              <el-button type="primary" @click="applyAlertFilters">查询</el-button>
            </div>
          </div>

          <el-table v-loading="alertsLoading" :data="alertItems" stripe>
            <el-table-column label="级别" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="severityTagType(row.severity)">{{ severityLabel(row.severity) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="告警" min-width="260">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.title || row.code || '-' }}</span>
                  <span class="netops-device-sub">{{ row.message || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="链路" min-width="170">
              <template #default="{ row }">{{ row.link_name || row.link_id || '-' }}</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="alertStatusTag(row.status)">{{ alertStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="开始" width="170">
              <template #default="{ row }">{{ formatTime(row.started_at) }}</template>
            </el-table-column>
            <el-table-column label="最近" width="170">
              <template #default="{ row }">{{ formatTime(row.last_seen_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button
                  v-if="row.status === 'firing'"
                  link
                  type="primary"
                  size="small"
                  @click.stop="runAlertWorkflow(row, 'acknowledge')"
                >
                  确认
                </el-button>
                <el-button
                  v-if="row.status === 'firing' || row.status === 'acknowledged'"
                  link
                  type="danger"
                  size="small"
                  @click.stop="runAlertWorkflow(row, 'close')"
                >
                  关闭
                </el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 WAN 告警事件" :image-size="80" />
            </template>
          </el-table>

          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="alertPage"
              v-model:page-size="alertPageSize"
              :total="alertTotal"
              :page-sizes="[10, 20, 50, 100]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadAlerts"
              @size-change="applyAlertFilters"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="探测绑定" name="bindings">
          <el-alert
            type="info"
            :closable="false"
            show-icon
            title="探测绑定把 WAN 链路关联到外拨探测目标；源地址路由需要填写源地址，未验证前保持待验证状态。"
            style="margin-bottom: 12px"
          />
          <el-table v-loading="bindingsLoading" :data="bindings" stripe>
            <el-table-column label="链路" min-width="170">
              <template #default="{ row }">{{ row.link_name || row.link_id }}</template>
            </el-table-column>
            <el-table-column label="探测目标" min-width="190">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.target_name || row.target_id }}</span>
                  <span class="netops-device-sub">{{ row.host || '-' }} · {{ row.probe_type || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="用途" width="90">
              <template #default="{ row }">{{ purposeLabel(row.purpose) }}</template>
            </el-table-column>
            <el-table-column label="路由" width="120">
              <template #default="{ row }">{{ routeModeLabel(row.route_mode) }}</template>
            </el-table-column>
            <el-table-column prop="priority" label="优先级" width="90" />
            <el-table-column label="启用" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '是' : '否' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="路由证据" width="160">
              <template #default="{ row }">{{ evidenceLabel(row.route_evidence) }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="130" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openBindingDialog(row)">编辑</el-button>
                <el-button link type="danger" size="small" @click="removeBinding(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无探测绑定" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="关联分析" name="correlations">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="correlationFilters.status" clearable placeholder="事件状态" style="width: 130px">
                <el-option label="未关闭" value="open" />
                <el-option label="已确认" value="acknowledged" />
                <el-option label="已恢复" value="resolved" />
              </el-select>
              <el-select v-model="correlationFilters.severity" clearable placeholder="级别" style="width: 120px">
                <el-option label="严重" value="critical" />
                <el-option label="重要" value="major" />
                <el-option label="警告" value="warning" />
                <el-option label="提示" value="info" />
              </el-select>
              <el-input
                v-model="correlationFilters.keyword"
                clearable
                placeholder="搜索事件 / 链路"
                style="width: 200px"
                @keyup.enter="applyCorrelationFilters"
              />
              <el-button type="primary" @click="applyCorrelationFilters">查询</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button
                v-if="canManage"
                :loading="correlationRecomputing"
                @click="recomputeCorrelations"
              >
                重新计算
              </el-button>
            </div>
          </div>

          <el-table v-loading="correlationsLoading" :data="correlationItems" stripe @row-click="openCorrelation">
            <el-table-column label="级别" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="severityTagType(row.severity)">{{ severityLabel(row.severity) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="事件" min-width="260">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.title || row.root_cause_code || '-' }}</span>
                  <span class="netops-device-sub">{{ row.summary || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="root_cause_code" label="根因码" width="150" />
            <el-table-column label="链路" min-width="150">
              <template #default="{ row }">{{ row.link_name || row.site_name || '-' }}</template>
            </el-table-column>
            <el-table-column label="置信度" width="90">
              <template #default="{ row }">{{ row.confidence == null ? '-' : Number(row.confidence).toFixed(2) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="correlationStatusTag(row.status)">{{ correlationStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="开始" width="170">
              <template #default="{ row }">{{ formatTime(row.starts_at) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 WAN 关联事件" :image-size="80" />
            </template>
          </el-table>

          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="correlationPage"
              v-model:page-size="correlationPageSize"
              :total="correlationTotal"
              :page-sizes="[10, 20, 50, 100]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadCorrelations"
              @size-change="applyCorrelationFilters"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="链路分组" name="groups">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <span class="netops-device-sub">
                主备与负载均衡分组用于判断切换状态与合计带宽；成员必须来自同一站点与运营商。
              </span>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" type="primary" @click="openGroupDialog()">
                <el-icon><Plus /></el-icon>
                新建分组
              </el-button>
            </div>
          </div>

          <el-table v-loading="groupsLoading" :data="groups" stripe>
            <el-table-column label="分组" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.group_name }}</span>
                  <span class="netops-device-sub">{{ groupModeLabel(row.mode) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="站点" width="150">
              <template #default="{ row }">{{ row.site_id || '-' }}</template>
            </el-table-column>
            <el-table-column label="成员" width="80">
              <template #default="{ row }">{{ (row.members || []).length }}</template>
            </el-table-column>
            <el-table-column label="合计带宽" min-width="200">
              <template #default="{ row }">
                下行 {{ formatBps(row.total_download_bps) }} · 上行 {{ formatBps(row.total_upload_bps) }}
              </template>
            </el-table-column>
            <el-table-column label="分组健康" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="healthTagType(row.health_status)">{{ healthLabel(row.health_status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="切换状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.switch_status === 'switched' ? 'danger' : 'info'">
                  {{ row.switch_status === 'switched' ? '已切换' : '待命' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openGroupDialog(row)">编辑</el-button>
                <el-button link type="danger" @click="removeGroup(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 WAN 链路分组" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="报表" name="reports">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="reportTypeFilter" clearable placeholder="报表类型" style="width: 130px" @change="loadReports">
                <el-option label="日报" value="daily" />
                <el-option label="周报" value="weekly" />
                <el-option label="月报" value="monthly" />
              </el-select>
              <el-button @click="loadReports">刷新</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" type="primary" @click="openReportDialog">
                <el-icon><Plus /></el-icon>
                生成报表
              </el-button>
            </div>
          </div>

          <el-table v-loading="reportsLoading" :data="reports" stripe @row-click="openReport">
            <el-table-column label="类型" width="90">
              <template #default="{ row }">{{ reportTypeLabel(row.report_type) }}</template>
            </el-table-column>
            <el-table-column label="统计区间" min-width="300">
              <template #default="{ row }">
                {{ formatTime(row.period_start) }} ~ {{ formatTime(row.period_end) }}
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'completed' ? 'success' : 'info'">
                  {{ row.status === 'completed' ? '已完成' : row.status || '-' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="链路数" width="90">
              <template #default="{ row }">{{ (row.result?.links || []).length }}</template>
            </el-table-column>
            <el-table-column label="生成人" width="110">
              <template #default="{ row }">{{ row.generated_by || '-' }}</template>
            </el-table-column>
            <el-table-column label="生成时间" width="170">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="导出" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.exported_at ? 'success' : 'info'">
                  {{ row.exported_at ? '已导出' : '未导出' }}
                </el-tag>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 WAN 报表" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="detailVisible" :title="`WAN 链路 · ${activeLink?.link_name || ''}`" size="68%" @opened="renderHistory">
      <div v-loading="detailLoading">
        <template v-if="activeLink">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="站点">{{ activeLink.site_name || activeLink.site_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="接口">{{ activeLink.interface_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="运营商">{{ activeLink.provider || '-' }}</el-descriptions-item>
            <el-descriptions-item label="类型">{{ activeLink.link_type || '-' }}</el-descriptions-item>
            <el-descriptions-item label="角色">{{ linkRoleLabel(activeLink.link_role) }}</el-descriptions-item>
            <el-descriptions-item label="公网 IP">{{ activeLink.public_ip || '-' }}</el-descriptions-item>
            <el-descriptions-item label="合同下行">{{ formatBps(activeLink.contracted_download_bps) }}</el-descriptions-item>
            <el-descriptions-item label="合同上行">{{ formatBps(activeLink.contracted_upload_bps) }}</el-descriptions-item>
            <el-descriptions-item label="健康">{{ healthLabel(activeLink.health_status) }}</el-descriptions-item>
          </el-descriptions>

          <div class="netops-detail-toolbar" style="margin-top: 16px">
            <el-select v-model="historyHours" style="width: 140px" @change="loadHistory">
              <el-option label="最近 6 小时" :value="6" />
              <el-option label="最近 24 小时" :value="24" />
              <el-option label="最近 7 天" :value="168" />
            </el-select>
            <span class="netops-device-sub">
              分辨率 {{ historyResolution }} · 采样点 {{ (history.history || []).length }}
            </span>
          </div>

          <div ref="historyChartRef" class="netops-trend-canvas" />

          <h4 class="netops-drawer-title">证据优先 SLA</h4>
          <div class="netops-detail-toolbar">
            <el-select v-model="lineWindow" style="width: 140px" @change="loadLineEvidence">
              <el-option label="最近 24 小时" value="24h" />
              <el-option label="最近 7 天" value="7d" />
              <el-option label="最近 30 天" value="30d" />
              <el-option label="本月" value="month" />
            </el-select>
            <el-tag size="small" :type="lineSlaTagType(lineSla.status)">
              {{ lineSlaStatusLabel(lineSla.status) }}
            </el-tag>
            <span class="netops-device-sub">{{ lineSlaReasonLabel(lineSla.reason_code) }}</span>
            <div class="workbench-card-actions" style="margin-left: auto">
              <el-button size="small" :loading="lineLoading" @click="loadLineEvidence">刷新</el-button>
              <el-button
                v-if="canManage"
                size="small"
                type="primary"
                :loading="lineProbing"
                @click="runLineProbe"
              >
                手动探测
              </el-button>
            </div>
          </div>
          <el-descriptions :column="4" border size="small" style="margin-top: 10px">
            <el-descriptions-item label="观测可用率">
              {{ formatPercent(lineSla.observed_availability) }}
            </el-descriptions-item>
            <el-descriptions-item label="保守下界">
              {{ formatPercent(lineSla.lower_bound) }}
            </el-descriptions-item>
            <el-descriptions-item label="乐观上界">
              {{ formatPercent(lineSla.upper_bound) }}
            </el-descriptions-item>
            <el-descriptions-item label="覆盖率">
              {{ formatPercent(lineSla.coverage_percent) }}
            </el-descriptions-item>
            <el-descriptions-item label="质量槽">
              {{ lineSla.slots ?? '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="配置 / 策略版本">
              {{ lineSla.configuration_version ?? '-' }} / {{ lineSla.policy_version ?? '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="路径证据">
              {{ lineSla.evidence?.path_proven ? '已验证' : '未验证' }}
            </el-descriptions-item>
            <el-descriptions-item label="窗口">
              {{ formatTime(lineSla.window_start) }} ~ {{ formatTime(lineSla.window_end) }}
            </el-descriptions-item>
          </el-descriptions>
          <el-alert
            v-if="lineProbeResult"
            :type="lineProbeResult.status === 'completed' ? 'success' : 'warning'"
            :closable="true"
            show-icon
            :title="lineProbeSummary"
            style="margin-top: 10px"
          />

          <div class="netops-detail-toolbar" style="margin-top: 12px">
            <span class="netops-device-sub">质量槽（每分钟一条，按时间倒序）</span>
            <span class="netops-device-sub" style="margin-left: auto">共 {{ lineSlotTotal }} 条</span>
          </div>
          <el-table v-loading="lineLoading" :data="lineSlots" size="small" stripe max-height="240">
            <el-table-column label="时间段" min-width="220">
              <template #default="{ row }">
                {{ formatTime(row.slot_start) }} ~ {{ formatTime(row.slot_end) }}
              </template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="slotTagType(row.status)">{{ slotStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="样本" width="110">
              <template #default="{ row }">
                {{ row.eligible_sample_count || 0 }} / {{ row.sample_count || 0 }}
              </template>
            </el-table-column>
            <el-table-column label="覆盖" width="90">
              <template #default="{ row }">{{ formatPercent(row.coverage_percent) }}</template>
            </el-table-column>
            <el-table-column label="原因" min-width="180" show-overflow-tooltip>
              <template #default="{ row }">{{ row.reason_code || row.reason || '-' }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无质量槽" :image-size="60" />
            </template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="lineSlotPage"
              :page-size="linePageSize"
              :total="lineSlotTotal"
              layout="total, prev, pager, next"
              @current-change="loadLineSlots"
            />
          </div>

          <div class="netops-detail-toolbar" style="margin-top: 12px">
            <span class="netops-device-sub">探测样本（原始执行结果，按时间倒序）</span>
            <span class="netops-device-sub" style="margin-left: auto">共 {{ lineSampleTotal }} 条</span>
          </div>
          <el-table v-loading="lineLoading" :data="lineSamples" size="small" stripe max-height="260">
            <el-table-column label="计划时间" width="170">
              <template #default="{ row }">{{ formatTime(row.scheduled_at) }}</template>
            </el-table-column>
            <el-table-column label="目标" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.target_name || row.target_host || '-' }}</span>
                  <span class="netops-device-sub">{{ row.protocol || '-' }} · {{ row.purpose || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="路径 / 执行" width="170">
              <template #default="{ row }">
                {{ pathStatusLabel(row.path_status) }} / {{ executionStatusLabel(row.execution_status) }}
              </template>
            </el-table-column>
            <el-table-column label="时延" width="100">
              <template #default="{ row }">
                {{ row.latency_ms == null ? '-' : `${Number(row.latency_ms).toFixed(1)} ms` }}
              </template>
            </el-table-column>
            <el-table-column label="丢包" width="90">
              <template #default="{ row }">{{ formatPercent(row.packet_loss_percent) }}</template>
            </el-table-column>
            <el-table-column label="计入 SLA" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.sla_eligible ? 'success' : 'info'">
                  {{ row.sla_eligible ? '是' : '否' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="错误" min-width="160" show-overflow-tooltip>
              <template #default="{ row }">{{ row.error_message || row.error_type || '-' }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无探测样本" :image-size="60" />
            </template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="lineSamplePage"
              :page-size="linePageSize"
              :total="lineSampleTotal"
              layout="total, prev, pager, next"
              @current-change="loadLineSamples"
            />
          </div>

          <h4 class="netops-drawer-title">电路配置</h4>
          <div class="netops-detail-toolbar">
            <span class="netops-device-sub">
              配置版本 {{ circuit.configuration_version || activeLink.configuration_version || '-' }} ·
              端点 {{ (circuit.endpoints || []).length }} 个
            </span>
            <div class="workbench-card-actions" style="margin-left: auto">
              <el-button size="small" :loading="testingConfig" @click="runConfigTest">配置校验</el-button>
              <el-button size="small" :loading="testingCollection" @click="runCollectionTest">采集测试</el-button>
              <el-button
                v-if="canManage && activeLink.enabled !== false"
                size="small"
                type="danger"
                plain
                @click="archiveActiveLink"
              >
                归档
              </el-button>
            </div>
          </div>
          <el-table :data="circuit.endpoints || []" size="small" stripe>
            <el-table-column prop="side" label="端点" width="80" />
            <el-table-column prop="endpoint_type" label="类型" width="110" />
            <el-table-column label="设备 / 接口" min-width="200">
              <template #default="{ row }">
                {{ row.device_id || '-' }} / {{ row.endpoint_name || row.interface_id || '-' }}
              </template>
            </el-table-column>
            <el-table-column prop="site_name" label="站点" width="140" />
            <el-table-column prop="measurement_scope" label="测量口径" width="130" />
            <el-table-column prop="binding_version" label="版本" width="80" />
            <template #empty>
              <el-empty description="暂无电路端点" :image-size="60" />
            </template>
          </el-table>
          <el-alert
            v-if="testResult"
            :type="testResult.status === 'ok' ? 'success' : 'warning'"
            :closable="true"
            show-icon
            :title="testResult.error_message || testResult.status || '-'"
            style="margin-top: 10px"
          />

          <h4 class="netops-drawer-title">SLA 策略与达成</h4>
          <div class="netops-detail-toolbar">
            <el-select v-model="slaWindow" style="width: 140px" @change="loadSla">
              <el-option label="最近 24 小时" value="24h" />
              <el-option label="最近 7 天" value="7d" />
              <el-option label="最近 30 天" value="30d" />
            </el-select>
            <el-tag size="small" :type="sla.status === 'ok' ? 'success' : 'info'">
              {{ slaStatusLabel(sla.status) }}
            </el-tag>
            <span class="netops-device-sub">策略版本 {{ sla.policy_version || '-' }}</span>
          </div>
          <el-form :model="slaForm" label-width="130px" size="small">
            <el-form-item label="可用率目标">
              <el-input-number v-model="slaForm.availability_target_pct" :min="0" :max="100" :step="0.1" :precision="2" />
              <span class="netops-device-sub" style="margin-left: 8px">%</span>
            </el-form-item>
            <el-form-item label="最低覆盖率">
              <el-input-number v-model="slaForm.minimum_coverage_pct" :min="0" :max="100" :step="0.1" :precision="2" />
              <span class="netops-device-sub" style="margin-left: 8px">%</span>
            </el-form-item>
            <el-form-item label="可用性规则">
              <el-select v-model="slaForm.availability_rule" style="width: 200px">
                <el-option label="任一次成功" value="any_success" />
                <el-option label="全部成功" value="all_success" />
              </el-select>
            </el-form-item>
            <el-form-item label="时延目标">
              <el-input-number v-model="slaForm.latency_target_ms" :min="0" :step="1" />
              <span class="netops-device-sub" style="margin-left: 8px">ms（可空）</span>
            </el-form-item>
            <el-form-item label="丢包目标">
              <el-input-number v-model="slaForm.loss_target_pct" :min="0" :max="100" :step="0.1" :precision="2" />
              <span class="netops-device-sub" style="margin-left: 8px">%（可空）</span>
            </el-form-item>
            <el-form-item label="排除维护窗口">
              <el-switch v-model="slaForm.maintenance_excluded" />
            </el-form-item>
          </el-form>
          <div class="netops-detail-toolbar">
            <el-button v-if="canManage" type="primary" size="small" :loading="slaSaving" @click="saveSlaPolicy">
              保存 SLA 策略
            </el-button>
            <el-button size="small" :loading="slaHistoryLoading" @click="loadSlaHistory">
              策略历史
            </el-button>
            <span class="netops-device-sub">
              保存时带上当前策略版本做乐观锁；未取到最新版本会返回 policy_version_conflict。
            </span>
          </div>
          <el-table v-if="slaHistory.length" :data="slaHistory" size="small" stripe max-height="220">
            <el-table-column prop="policy_version" label="版本" width="80" />
            <el-table-column label="可用率目标" width="120">
              <template #default="{ row }">{{ row.policy?.availability_target_pct ?? '-' }}%</template>
            </el-table-column>
            <el-table-column prop="changed_by" label="修改人" width="120" />
            <el-table-column prop="created_at" label="时间" min-width="170" />
          </el-table>

          <h4 class="netops-drawer-title">端点变更历史</h4>
          <el-table :data="endpointHistory" size="small" stripe max-height="240">
            <el-table-column prop="side" label="端点" width="70" />
            <el-table-column prop="endpoint_version" label="版本" width="80" />
            <el-table-column prop="endpoint_type" label="类型" width="100" />
            <el-table-column label="设备 / 接口" min-width="190">
              <template #default="{ row }">{{ row.device_id || '-' }} / {{ row.endpoint_name || '-' }}</template>
            </el-table-column>
            <el-table-column label="生效时间" width="170">
              <template #default="{ row }">{{ formatTime(row.valid_from) }}</template>
            </el-table-column>
            <el-table-column prop="changed_by" label="变更人" width="110" />
            <template #empty>
              <el-empty description="暂无端点变更记录" :image-size="60" />
            </template>
          </el-table>

          <h4 class="netops-drawer-title">告警事件</h4>
          <el-table :data="history.events || []" size="small" stripe max-height="260">
            <el-table-column label="级别" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="severityTagType(row.severity)">{{ row.severity || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="code" label="类型" width="140" />
            <el-table-column prop="message" label="消息" min-width="220" show-overflow-tooltip />
            <el-table-column label="开始" width="170">
              <template #default="{ row }">{{ formatTime(row.started_at) }}</template>
            </el-table-column>
            <el-table-column label="结束" width="170">
              <template #default="{ row }">{{ formatTime(row.ended_at) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无告警事件" :image-size="60" />
            </template>
          </el-table>
        </template>
      </div>
    </el-drawer>

    <el-drawer v-model="correlationVisible" :title="`关联事件 · ${activeCorrelation?.title || ''}`" size="52%">
      <div v-loading="correlationDetailLoading">
        <template v-if="activeCorrelation">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="根因码">{{ activeCorrelation.root_cause_code || '-' }}</el-descriptions-item>
            <el-descriptions-item label="级别">{{ severityLabel(activeCorrelation.severity) }}</el-descriptions-item>
            <el-descriptions-item label="状态">{{ correlationStatusLabel(activeCorrelation.status) }}</el-descriptions-item>
            <el-descriptions-item label="置信度">
              {{ activeCorrelation.confidence == null ? '-' : Number(activeCorrelation.confidence).toFixed(2) }}
            </el-descriptions-item>
            <el-descriptions-item label="规则版本">{{ activeCorrelation.rule_version || '-' }}</el-descriptions-item>
            <el-descriptions-item label="最近发生">{{ formatTime(activeCorrelation.last_seen_at) }}</el-descriptions-item>
            <el-descriptions-item label="摘要" :span="2">{{ activeCorrelation.summary || '-' }}</el-descriptions-item>
          </el-descriptions>

          <h4 class="netops-drawer-title">证据</h4>
          <el-table :data="activeCorrelation.evidence || []" size="small" stripe max-height="320">
            <el-table-column prop="source_type" label="来源" width="160" />
            <el-table-column prop="source_id" label="对象" width="150" />
            <el-table-column prop="metric" label="指标" width="150" />
            <el-table-column label="数值" width="110">
              <template #default="{ row }">{{ row.metric_value == null ? '-' : row.metric_value }}</template>
            </el-table-column>
            <el-table-column label="观测时间" width="170">
              <template #default="{ row }">{{ formatTime(row.observed_at) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无证据" :image-size="60" />
            </template>
          </el-table>
        </template>
      </div>
    </el-drawer>

    <el-dialog
      v-model="groupDialogVisible"
      :title="groupForm.id ? '编辑 WAN 链路分组' : '新建 WAN 链路分组'"
      width="680px"
    >
      <el-form label-width="100px">
        <el-form-item label="分组名称" required>
          <el-input v-model="groupForm.group_name" maxlength="120" />
        </el-form-item>
        <el-form-item label="模式">
          <el-select v-model="groupForm.mode" style="width: 100%">
            <el-option label="主备" value="primary_backup" />
            <el-option label="负载均衡" value="load_balanced" />
          </el-select>
        </el-form-item>
        <el-form-item label="站点">
          <el-input v-model="groupForm.site_id" placeholder="留空表示不限站点" />
        </el-form-item>
        <el-form-item label="运营商">
          <el-input v-model="groupForm.provider" placeholder="留空表示不限运营商" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="groupForm.enabled" />
        </el-form-item>
        <el-form-item label="成员">
          <div style="width: 100%">
            <div
              v-for="(member, index) in groupForm.members"
              :key="index"
              class="netops-detail-toolbar"
            >
              <el-select v-model="member.link_id" filterable placeholder="选择链路" style="width: 240px">
                <el-option v-for="link in items" :key="link.id" :label="link.link_name" :value="link.id" />
              </el-select>
              <el-select v-model="member.role" style="width: 120px">
                <el-option label="主" value="primary" />
                <el-option label="备" value="backup" />
                <el-option label="均衡" value="load_balanced" />
              </el-select>
              <el-input-number v-model="member.priority" :min="1" :max="9999" style="width: 120px" />
              <el-button link type="danger" @click="groupForm.members.splice(index, 1)">移除</el-button>
            </div>
            <el-button size="small" @click="addGroupMember">添加成员</el-button>
          </div>
        </el-form-item>
        <div class="netops-form-hint">主备模式下只能有一个主成员；成员必须引用已存在的 WAN 链路。</div>
      </el-form>
      <template #footer>
        <el-button @click="groupDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="groupSaving" @click="saveGroup">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="reportDialogVisible" title="生成 WAN 报表" width="520px">
      <el-form label-width="100px">
        <el-form-item label="报表类型" required>
          <el-select v-model="reportForm.report_type" style="width: 100%">
            <el-option label="日报" value="daily" />
            <el-option label="周报" value="weekly" />
            <el-option label="月报" value="monthly" />
          </el-select>
        </el-form-item>
        <el-form-item label="开始时间" required>
          <el-date-picker v-model="reportForm.period_start" type="datetime" style="width: 100%" />
        </el-form-item>
        <el-form-item label="结束时间" required>
          <el-date-picker v-model="reportForm.period_end" type="datetime" style="width: 100%" />
        </el-form-item>
        <div class="netops-form-hint">
          报表基于 WAN 小时级采样生成；出向探测结果按目标聚合，无法折算为线路可用率，报表会标注为证据不足。
        </div>
      </el-form>
      <template #footer>
        <el-button @click="reportDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="reportGenerating" @click="generateReport">生成</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="collectionResult.visible" title="WAN 采集结果" width="680px">
      <el-descriptions :column="3" border size="small">
        <el-descriptions-item label="链路总数">{{ collectionResult.total }}</el-descriptions-item>
        <el-descriptions-item label="成功">{{ collectionResult.counts.success || 0 }}</el-descriptions-item>
        <el-descriptions-item label="失败">{{ collectionResult.counts.failed || 0 }}</el-descriptions-item>
      </el-descriptions>
      <el-table :data="collectionResult.results" size="small" stripe max-height="360" style="margin-top: 12px">
        <el-table-column prop="link_id" label="链路" min-width="180" />
        <el-table-column prop="collection_status" label="采集状态" width="140" />
        <el-table-column prop="health_status" label="健康状态" width="120" />
        <el-table-column prop="error_message" label="错误" min-width="220">
          <template #default="{ row }">{{ row.error_message || row.error_code || '-' }}</template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button type="primary" @click="collectionResult.visible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="reportVisible" :title="`WAN 报表 · ${activeReport?.report_type || ''}`" size="60%">
      <div v-loading="reportDetailLoading">
        <template v-if="activeReport">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="报表编号">{{ activeReport.id || activeReport.report_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="类型">{{ reportTypeLabel(activeReport.report_type) }}</el-descriptions-item>
            <el-descriptions-item label="版本">{{ activeReport.report_version || '-' }}</el-descriptions-item>
            <el-descriptions-item label="开始">{{ formatTime(activeReport.period_start) }}</el-descriptions-item>
            <el-descriptions-item label="结束">{{ formatTime(activeReport.period_end) }}</el-descriptions-item>
            <el-descriptions-item label="数据截止">{{ formatTime(activeReport.data_cutoff_at) }}</el-descriptions-item>
          </el-descriptions>

          <div class="netops-detail-toolbar" style="margin-top: 16px">
            <span class="netops-device-sub">
              链路 {{ (reportResult.links || []).length }} 条 · 告警汇总 {{ (reportResult.alerts || []).length }} 组 ·
              探测证据 {{ reportResult.probe_evidence_status || '-' }}
            </span>
            <div class="workbench-card-actions" style="margin-left: auto">
              <el-button v-if="canManage" size="small" type="primary" @click="markReportExported">
                标记已导出
              </el-button>
            </div>
          </div>

          <h4 class="netops-drawer-title">链路指标</h4>
          <el-table :data="reportResult.link_metrics || []" size="small" stripe max-height="360">
            <el-table-column prop="link_name" label="链路" min-width="150" />
            <el-table-column prop="provider" label="运营商" width="120" />
            <el-table-column prop="site_name" label="站点" width="140" />
            <el-table-column label="覆盖率" width="100">
              <template #default="{ row }">{{ formatPercent(row.coverage_pct) }}</template>
            </el-table-column>
            <el-table-column label="P95 利用率" width="120">
              <template #default="{ row }">{{ formatPercent(row.p95_utilization_pct) }}</template>
            </el-table-column>
            <el-table-column label="峰值利用率" width="120">
              <template #default="{ row }">{{ formatPercent(row.peak_utilization_pct) }}</template>
            </el-table-column>
            <el-table-column prop="high_load_hours" label="高负载小时" width="110" />
            <el-table-column prop="critical_load_hours" label="严重负载小时" width="110" />
            <template #empty>
              <el-empty description="暂无链路指标" :image-size="60" />
            </template>
          </el-table>
        </template>
      </div>
    </el-drawer>

    <el-dialog v-model="windowDialogVisible" title="新建 WAN 维护窗口" width="620px">
      <el-form label-width="110px">
        <el-form-item label="名称" required>
          <el-input v-model="windowForm.name" maxlength="160" />
        </el-form-item>
        <el-form-item label="关联链路">
          <el-select v-model="windowForm.link_id" clearable filterable style="width: 100%">
            <el-option v-for="item in items" :key="item.id" :label="item.link_name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="开始时间" required>
          <el-date-picker v-model="windowForm.starts_at" type="datetime" style="width: 100%" />
        </el-form-item>
        <el-form-item label="结束时间" required>
          <el-date-picker v-model="windowForm.ends_at" type="datetime" style="width: 100%" />
        </el-form-item>
        <el-form-item label="重复">
          <el-select v-model="windowForm.recurrence" style="width: 100%">
            <el-option label="仅一次" value="once" />
            <el-option label="每天" value="daily" />
            <el-option label="每周" value="weekly" />
            <el-option label="每月" value="monthly" />
          </el-select>
        </el-form-item>
        <el-form-item label="时区">
          <el-input v-model="windowForm.timezone" placeholder="Asia/Shanghai" />
        </el-form-item>
        <el-form-item label="原因">
          <el-input v-model="windowForm.reason" />
        </el-form-item>
        <div class="netops-form-hint">维护窗口只抑制窗口内的 WAN 告警通知，链路采样与历史记录继续保留。</div>
      </el-form>
      <template #footer>
        <el-button @click="windowDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="windowSaving" @click="saveWindow">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="bindingDialogVisible"
      :title="bindingForm.id ? '编辑 WAN 探测绑定' : '新建 WAN 探测绑定'"
      width="600px"
    >
      <el-form label-width="100px">
        <el-form-item label="WAN 链路" required>
          <el-select v-model="bindingForm.link_id" filterable style="width: 100%">
            <el-option v-for="item in items" :key="item.id" :label="item.link_name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="探测目标" required>
          <el-select v-model="bindingForm.target_id" filterable style="width: 100%">
            <el-option
              v-for="item in probeTargets"
              :key="item.id"
              :label="`${item.target_name} · ${item.host}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="用途">
          <el-select v-model="bindingForm.purpose" style="width: 100%">
            <el-option label="可用性" value="availability" />
            <el-option label="质量" value="quality" />
            <el-option label="应用" value="application" />
          </el-select>
        </el-form-item>
        <el-form-item label="路由模式">
          <el-select v-model="bindingForm.route_mode" style="width: 100%">
            <el-option label="默认路由" value="default" />
            <el-option label="源地址路由" value="source_ip" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="bindingForm.route_mode === 'source_ip'" label="源地址" required>
          <el-input v-model="bindingForm.source_ip" placeholder="源地址 IP" />
        </el-form-item>
        <el-form-item label="优先级">
          <el-input-number v-model="bindingForm.priority" :min="1" :max="1000" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="bindingForm.enabled" />
        </el-form-item>
        <div class="netops-form-hint">绑定保存后由 WAN 探针按用途参与可用性与质量判定；删除绑定不会删除探测目标。</div>
      </el-form>
      <template #footer>
        <el-button @click="bindingDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="bindingSaving" @click="saveBinding">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="linkDialogVisible"
      :title="linkForm.id ? '编辑 WAN 链路' : '新建 WAN 链路'"
      width="640px"
    >
      <el-form label-width="120px">
        <el-form-item label="站点">
          <el-select v-model="linkForm.site_id" clearable filterable style="width: 100%" @change="onSiteChange">
            <el-option
              v-for="site in linkOptions.sites"
              :key="site.id"
              :label="`${site.site_name}（${site.site_code || site.id}）`"
              :value="site.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="设备" required>
          <el-select
            v-model="linkForm.device_id"
            filterable
            style="width: 100%"
            :disabled="Boolean(linkForm.id)"
            @change="onDeviceChange"
          >
            <el-option
              v-for="device in availableDevices"
              :key="device.id"
              :label="`${device.hostname || device.id} · ${device.ip_address || '-'}`"
              :value="device.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="接口" required>
          <div class="netops-interface-picker">
            <el-select
              v-model="linkForm.interface_id"
              filterable
              style="flex: 1"
              :disabled="Boolean(linkForm.id)"
            >
              <el-option
                v-for="iface in availableInterfaces"
                :key="iface.id"
                :label="`${iface.interface_name} · ifIndex ${iface.if_index}`"
                :value="iface.id"
              />
            </el-select>
            <el-button
              v-if="!linkForm.id"
              :loading="interfaceRefreshing"
              :disabled="!linkForm.device_id"
              @click="refreshInterfaces"
            >
              刷新接口
            </el-button>
          </div>
        </el-form-item>
        <el-form-item label="链路名称" required>
          <el-input v-model="linkForm.link_name" maxlength="120" />
        </el-form-item>
        <el-form-item label="运营商">
          <el-input v-model="linkForm.provider" maxlength="80" />
        </el-form-item>
        <el-form-item label="链路类型">
          <el-select v-model="linkForm.link_type" style="width: 100%">
            <el-option label="Internet" value="Internet" />
            <el-option label="MPLS" value="MPLS" />
            <el-option label="专线" value="Leased" />
            <el-option label="LTE" value="LTE" />
          </el-select>
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="linkForm.link_role" style="width: 100%">
            <el-option label="单链路" value="standalone" />
            <el-option label="主链路" value="primary" />
            <el-option label="备份链路" value="backup" />
            <el-option label="负载均衡" value="load_balanced" />
          </el-select>
        </el-form-item>
        <el-form-item label="计数器方向">
          <el-select v-model="linkForm.direction_mode" style="width: 100%" :disabled="Boolean(linkForm.id)">
            <el-option label="正常" value="normal" />
            <el-option label="反向" value="reversed" />
          </el-select>
        </el-form-item>
        <el-form-item label="合同下行" required>
          <el-input-number v-model="linkForm.contracted_download_mbps" :min="0.001" :step="10" />
          <span class="netops-device-sub" style="margin-left: 8px">Mbps</span>
        </el-form-item>
        <el-form-item label="合同上行" required>
          <el-input-number v-model="linkForm.contracted_upload_mbps" :min="0.001" :step="10" />
          <span class="netops-device-sub" style="margin-left: 8px">Mbps</span>
        </el-form-item>
        <el-form-item label="采集间隔">
          <el-input-number v-model="linkForm.collection_interval_sec" :min="30" :max="3600" :step="30" />
          <span class="netops-device-sub" style="margin-left: 8px">秒</span>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="linkForm.enabled" />
        </el-form-item>
        <div class="netops-form-hint">
          设备与接口在创建后不可直接修改；需要变更 A 端点时请走电路端点接口，以保留配置版本与变更历史。
        </div>
      </el-form>
      <template #footer>
        <el-button @click="linkDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="linkSaving" @click="saveLink">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Connection, Plus, RefreshRight } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import {
  archiveWanLink,
  createWanLink,
  createWanLinkGroup,
  generateWanReport,
  getWanReport,
  listWanLinkGroups,
  listWanReports,
  markWanReportExported,
  updateWanLinkGroup,
  deleteWanLinkGroup,
  deleteWanLink,
  deleteWanMaintenanceWindow,
  deleteWanProbeBinding,
  getWanCircuit,
  getWanCockpit,
  getWanCorrelation,
  getWanEndpointHistory,
  getWanLineSla,
  getWanLinkHistory,
  getWanLinkOptions,
  getWanSla,
  getWanSlaHistory,
  listWanAlertEvents,
  listWanCapacityRecommendations,
  listWanCorrelations,
  listWanLinks,
  listWanMaintenanceWindows,
  listWanProbeBindings,
  listWanProbeSamples,
  listWanProbeTargets,
  listWanQualitySlots,
  recomputeWanCorrelations,
  refreshWanCapacityRecommendations,
  refreshWanDeviceInterfaces,
  runWanLineProbe,
  saveWanMaintenanceWindow,
  saveWanProbeBinding,
  saveWanSla,
  testWanLinkCollection,
  testWanLinkConfig,
  triggerWanCollection,
  updateWanAlertWorkflow,
  updateWanCapacityRecommendation,
  updateWanLink,
  updateWanProbeBinding,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.wan.manage'))

const activeTab = ref('links')
const loading = ref(false)
const collectionTriggering = ref(false)
const collectionResult = reactive({ visible: false, total: 0, counts: {}, results: [] })
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const summary = ref({})
const filters = ref({ keyword: '', provider: '', health_status: '' })

const windows = ref([])
const windowsLoading = ref(false)
const capacityItems = ref([])
const capacityLoading = ref(false)
const capacityRefreshing = ref(false)

const windowDialogVisible = ref(false)
const windowSaving = ref(false)

const alertItems = ref([])
const alertsLoading = ref(false)
const alertTotal = ref(0)
const alertPage = ref(1)
const alertPageSize = ref(20)
const alertFilters = ref({ status: '', severity: '', keyword: '' })

const bindings = ref([])
const bindingsLoading = ref(false)
const probeTargets = ref([])
const bindingDialogVisible = ref(false)
const bindingSaving = ref(false)
const bindingForm = reactive({
  id: '',
  link_id: '',
  target_id: '',
  purpose: 'availability',
  route_mode: 'default',
  source_ip: '',
  priority: 100,
  enabled: true,
})

const windowForm = reactive({
  name: '',
  link_id: '',
  starts_at: null,
  ends_at: null,
  recurrence: 'once',
  timezone: 'Asia/Shanghai',
  reason: '',
})

const cockpit = ref({})

const correlationItems = ref([])
const correlationsLoading = ref(false)
const correlationTotal = ref(0)
const correlationPage = ref(1)
const correlationPageSize = ref(20)
const correlationFilters = ref({ status: '', severity: '', keyword: '' })
const correlationRecomputing = ref(false)
const correlationVisible = ref(false)
const correlationDetailLoading = ref(false)
const activeCorrelation = ref(null)

const detailVisible = ref(false)
const detailLoading = ref(false)
const activeLink = ref(null)
const historyHours = ref(24)
const history = ref({ history: [], events: [] })
const historyChartRef = ref(null)
let historyChart = null

const linkDialogVisible = ref(false)
const linkSaving = ref(false)
const interfaceRefreshing = ref(false)
const linkOptions = ref({ devices: [], interfaces: [], sites: [] })
const linkForm = reactive({
  id: '',
  site_id: '',
  device_id: '',
  interface_id: '',
  link_name: '',
  provider: '',
  link_type: 'Internet',
  link_role: 'standalone',
  direction_mode: 'normal',
  contracted_download_mbps: 100,
  contracted_upload_mbps: 100,
  collection_interval_sec: 60,
  enabled: true,
})

const circuit = ref({})
const lineWindow = ref('24h')
const lineSla = ref({})
const lineSlots = ref([])
const lineSlotTotal = ref(0)
const lineSlotPage = ref(1)
const lineSamples = ref([])
const lineSampleTotal = ref(0)
const lineSamplePage = ref(1)
const linePageSize = 20
const lineLoading = ref(false)
const lineProbing = ref(false)
const lineProbeResult = ref(null)
const endpointHistory = ref([])
const sla = ref({})
const slaWindow = ref('24h')
const slaSaving = ref(false)
const slaHistory = ref([])
const slaHistoryLoading = ref(false)
const slaForm = reactive({
  availability_target_pct: 99.9,
  minimum_coverage_pct: 99,
  availability_rule: 'any_success',
  latency_target_ms: null,
  loss_target_pct: null,
  maintenance_excluded: false,
})
const testingConfig = ref(false)
const testingCollection = ref(false)
const testResult = ref(null)
const groups = ref([])
const groupsLoading = ref(false)
const groupDialogVisible = ref(false)
const groupSaving = ref(false)
const groupForm = reactive({
  id: '',
  group_name: '',
  mode: 'primary_backup',
  site_id: '',
  provider: '',
  enabled: true,
  members: [],
})

const reports = ref([])
const reportsLoading = ref(false)
const reportTypeFilter = ref('')
const reportDialogVisible = ref(false)
const reportGenerating = ref(false)
const reportForm = reactive({
  report_type: 'daily',
  period_start: null,
  period_end: null,
})
const reportVisible = ref(false)
const reportDetailLoading = ref(false)
const activeReport = ref(null)
const reportResult = computed(() => activeReport.value?.result || activeReport.value || {})

const availableDevices = computed(() => {
  const siteId = linkForm.site_id
  const devices = linkOptions.value.devices || []
  if (!siteId) return devices
  return devices.filter(device => !device.site_id || device.site_id === siteId)
})

const availableInterfaces = computed(() => {
  const deviceId = linkForm.device_id
  if (!deviceId) return []
  return (linkOptions.value.interfaces || []).filter(iface => iface.device_id === deviceId)
})

const historyResolution = computed(() => {
  const minutes = Number(history.value?.history_minutes || 0)
  if (!minutes) return '-'
  return minutes <= 60 ? '1 分钟' : minutes <= 1440 ? '5 分钟' : '15 分钟'
})

function healthTagType(status) {
  return {
    healthy: 'success',
    degraded: 'warning',
    down: 'danger',
    unknown: 'info',
  }[status] || 'info'
}

function healthLabel(status) {
  return {
    healthy: '健康',
    degraded: '异常',
    down: '中断',
    unknown: '未知',
  }[status] || status || '未知'
}

function linkRoleLabel(role) {
  return {
    standalone: '单链路',
    primary: '主链路',
    backup: '备份链路',
    load_balanced: '负载均衡',
  }[role] || role || '-'
}

function severityTagType(severity) {
  return {
    critical: 'danger',
    major: 'warning',
    warning: 'primary',
    info: 'info',
  }[severity] || 'info'
}

function formatPercent(value) {
  if (value == null) return '-'
  return `${Number(value).toFixed(1)}%`
}

function formatBps(value) {
  const number = Number(value || 0)
  if (number >= 1e9) return `${(number / 1e9).toFixed(2)} Gbps`
  if (number >= 1e6) return `${(number / 1e6).toFixed(2)} Mbps`
  if (number >= 1e3) return `${(number / 1e3).toFixed(2)} Kbps`
  return `${number.toFixed(0)} bps`
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function load() {
  loading.value = true
  try {
    const data = await listWanLinks({
      ...filters.value,
      page: page.value,
      page_size: pageSize.value,
    })
    items.value = data?.items || []
    total.value = data?.total || 0
    summary.value = data?.summary || {}
  } finally {
    loading.value = false
  }
}

function applyFilters() {
  page.value = 1
  load()
}

async function openLink(row) {
  detailVisible.value = true
  activeLink.value = row
  historyHours.value = 24
  circuit.value = {}
  endpointHistory.value = []
  sla.value = {}
  lineSla.value = {}
  lineSlots.value = []
  lineSlotTotal.value = 0
  lineSlotPage.value = 1
  lineSamples.value = []
  lineSampleTotal.value = 0
  lineSamplePage.value = 1
  lineProbeResult.value = null
  testResult.value = null
  await Promise.all([
    loadHistory(), loadCircuit(row.id), loadSla(), loadEndpointHistory(row.id),
    loadLineEvidence(),
  ])
}

async function loadLineSla() {
  if (!activeLink.value) return
  lineSla.value = (await getWanLineSla(activeLink.value.id, { window: lineWindow.value })) || {}
}

async function loadLineSlots() {
  if (!activeLink.value) return
  const data = await listWanQualitySlots(activeLink.value.id, {
    page: lineSlotPage.value,
    page_size: linePageSize,
  })
  lineSlots.value = data?.items || []
  lineSlotTotal.value = data?.total || 0
}

async function loadLineSamples() {
  if (!activeLink.value) return
  const data = await listWanProbeSamples(activeLink.value.id, {
    page: lineSamplePage.value,
    page_size: linePageSize,
  })
  lineSamples.value = data?.items || []
  lineSampleTotal.value = data?.total || 0
}

async function loadLineEvidence() {
  if (!activeLink.value) return
  lineLoading.value = true
  try {
    await Promise.all([loadLineSla(), loadLineSlots(), loadLineSamples()])
  } catch (error) {
    ElMessage.error(errorText(error, '加载线路探测证据失败'))
  } finally {
    lineLoading.value = false
  }
}

async function runLineProbe() {
  if (!activeLink.value) return
  lineProbing.value = true
  try {
    lineProbeResult.value = (await runWanLineProbe(activeLink.value.id)) || {}
    ElMessage.success('线路探测已执行')
    lineSlotPage.value = 1
    lineSamplePage.value = 1
    await loadLineEvidence()
  } catch (error) {
    ElMessage.error(errorText(error, '执行线路探测失败'))
  } finally {
    lineProbing.value = false
  }
}

function lineSlaStatusLabel(status) {
  return {
    met: '达成',
    breached: '未达成',
    insufficient_data: '数据不足',
    not_applicable: '不适用',
  }[status] || status || '未知'
}

function lineSlaTagType(status) {
  return {
    met: 'success',
    breached: 'danger',
    insufficient_data: 'warning',
    not_applicable: 'info',
  }[status] || 'info'
}

function lineSlaReasonLabel(code) {
  return {
    policy_not_configured: '尚未配置 SLA 策略',
    maintenance_excluded_period: '窗口全部落在维护期',
    no_completed_slots: '窗口内没有已完成质量槽',
    coverage_or_unknown_slots: '未知槽位或覆盖率不足',
    availability_upper_below_target: '乐观上界低于目标',
    path_evidence_unavailable: '路径证据不可用',
    mixed_configuration_or_policy_versions: '窗口跨越多个配置/策略版本',
    current_version_not_observed: '当前版本没有采样',
    shared_interface_not_path_evidence: '共享接口无路径证据',
    path_evidence_unavailable_shared: '共享接口无路径证据',
  }[code] || code || ''

}

function slotStatusLabel(status) {
  return { up: '正常', down: '中断', unknown: '未知' }[status] || status || '-'
}

function slotTagType(status) {
  return { up: 'success', down: 'danger', unknown: 'info' }[status] || 'info'
}

function pathStatusLabel(status) {
  return {
    verified: '已验证', unverified: '未验证', invalid: '无效', unsupported: '不支持',
  }[status] || status || '-'
}

function executionStatusLabel(status) {
  return {
    completed: '完成', failed: '失败', skipped: '跳过',
    unsupported: '不支持', internal_error: '内部错误',
  }[status] || status || '-'
}

const lineProbeSummary = computed(() => {
  const result = lineProbeResult.value || {}
  if (!result.status) return '-'
  return `执行${result.status} · 上下文 ${result.contexts ?? 0} · 样本 ${result.samples ?? 0} · 链路 ${result.links ?? 0}${result.reason_code ? ` · ${result.reason_code}` : ''}`
})

async function loadCircuit(linkId) {
  try {
    circuit.value = (await getWanCircuit(linkId)) || {}
  } catch (error) {
    ElMessage.error(errorText(error, '加载电路配置失败'))
  }
}

async function loadEndpointHistory(linkId) {
  try {
    const data = await getWanEndpointHistory(linkId)
    endpointHistory.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorText(error, '加载端点变更历史失败'))
  }
}

function slaStatusLabel(status) {
  return {
    ok: '达成',
    breached: '未达成',
    insufficient_data: '数据不足',
  }[status] || status || '-'
}

function fillSlaForm(policy) {
  const source = policy || {}
  slaForm.availability_target_pct = Number(source.availability_target_pct ?? 99.9)
  slaForm.minimum_coverage_pct = Number(source.minimum_coverage_pct ?? 99)
  slaForm.availability_rule = source.availability_rule || 'any_success'
  slaForm.latency_target_ms = source.latency_target_ms == null ? null : Number(source.latency_target_ms)
  slaForm.loss_target_pct = source.loss_target_pct == null ? null : Number(source.loss_target_pct)
  slaForm.maintenance_excluded = Boolean(source.maintenance_excluded)
}

async function loadSla() {
  if (!activeLink.value) return
  slaHistory.value = []
  try {
    const data = await getWanSla(activeLink.value.id, { window: slaWindow.value })
    sla.value = data || {}
    fillSlaForm(data?.policy)
  } catch (error) {
    ElMessage.error(errorText(error, '加载 SLA 策略失败'))
  }
}

async function loadSlaHistory() {
  if (!activeLink.value) return
  slaHistoryLoading.value = true
  try {
    const data = await getWanSlaHistory(activeLink.value.id, { page_size: 20 })
    slaHistory.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorText(error, '加载 SLA 策略历史失败'))
  } finally {
    slaHistoryLoading.value = false
  }
}

async function saveSlaPolicy() {
  if (!activeLink.value) return
  slaSaving.value = true
  try {
    const payload = {
      availability_target_pct: slaForm.availability_target_pct,
      minimum_coverage_pct: slaForm.minimum_coverage_pct,
      availability_rule: slaForm.availability_rule,
      latency_target_ms: slaForm.latency_target_ms,
      loss_target_pct: slaForm.loss_target_pct,
      maintenance_excluded: slaForm.maintenance_excluded,
    }
    if (sla.value.policy_version != null) payload.expected_version = sla.value.policy_version
    await saveWanSla(activeLink.value.id, payload)
    ElMessage.success('SLA 策略已保存')
    await loadSla()
  } catch (error) {
    ElMessage.error(errorText(error, '保存 SLA 策略失败'))
  } finally {
    slaSaving.value = false
  }
}

async function runConfigTest() {
  if (!activeLink.value) return
  testingConfig.value = true
  try {
    testResult.value = await testWanLinkConfig(activeLink.value.id, {
      device_id: activeLink.value.device_id,
      interface_id: activeLink.value.interface_id,
      site_id: activeLink.value.site_id,
    })
  } catch (error) {
    ElMessage.error(errorText(error, '配置校验失败'))
  } finally {
    testingConfig.value = false
  }
}

async function runCollectionTest() {
  if (!activeLink.value) return
  testingCollection.value = true
  try {
    testResult.value = await testWanLinkCollection(activeLink.value.id)
  } catch (error) {
    ElMessage.error(errorText(error, '采集测试失败'))
  } finally {
    testingCollection.value = false
  }
}

async function archiveActiveLink() {
  if (!activeLink.value) return
  try {
    await ElMessageBox.confirm(
      `归档链路「${activeLink.value.link_name}」将停用采集但保留历史与审计，继续？`,
      '归档 WAN 电路',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await archiveWanLink(activeLink.value.id)
    ElMessage.success('WAN 电路已归档')
    detailVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '归档 WAN 电路失败'))
  }
}

async function loadLinkOptions() {
  try {
    linkOptions.value = (await getWanLinkOptions()) || { devices: [], interfaces: [], sites: [] }
  } catch (error) {
    ElMessage.error(errorText(error, '加载 WAN 链路选项失败'))
  }
}

function onSiteChange() {
  if (!linkForm.id) {
    linkForm.device_id = ''
    linkForm.interface_id = ''
  }
}

function onDeviceChange() {
  if (!linkForm.id) linkForm.interface_id = ''
}

async function refreshInterfaces() {
  const deviceId = linkForm.device_id
  if (!deviceId) return
  interfaceRefreshing.value = true
  try {
    const data = await refreshWanDeviceInterfaces(deviceId, {
      action: linkForm.id ? 'update' : 'create',
    })
    const interfaces = Array.isArray(data?.interfaces) ? data.interfaces : []
    linkOptions.value.interfaces = [
      ...(linkOptions.value.interfaces || []).filter(item => item.device_id !== deviceId),
      ...interfaces,
    ]
    if (linkForm.interface_id && !interfaces.some(item => item.id === linkForm.interface_id)) {
      linkForm.interface_id = ''
    }
    const refreshInfo = data?.refresh || {}
    ElMessage.success(
      `接口清单已刷新：可用 ${data?.interface_count || interfaces.length} 个，更新 ${refreshInfo.updated_count || 0} 条`,
    )
  } catch (error) {
    ElMessage.error(errorText(error, '刷新 WAN 设备接口失败'))
  } finally {
    interfaceRefreshing.value = false
  }
}

async function openLinkDialog(row = null) {
  if (!linkOptions.value.devices?.length && !linkOptions.value.sites?.length) {
    await loadLinkOptions()
  }
  Object.assign(linkForm, row
    ? {
        id: row.id,
        site_id: row.site_id || '',
        device_id: row.device_id || '',
        interface_id: row.interface_id || '',
        link_name: row.link_name || '',
        provider: row.provider || '',
        link_type: row.link_type || 'Internet',
        link_role: row.link_role || 'standalone',
        direction_mode: row.direction_mode || 'normal',
        contracted_download_mbps: Number(row.contracted_download_bps || 0) / 1_000_000 || 100,
        contracted_upload_mbps: Number(row.contracted_upload_bps || 0) / 1_000_000 || 100,
        collection_interval_sec: row.collection_interval_sec || 60,
        enabled: row.enabled !== false,
      }
    : {
        id: '',
        site_id: '',
        device_id: '',
        interface_id: '',
        link_name: '',
        provider: '',
        link_type: 'Internet',
        link_role: 'standalone',
        direction_mode: 'normal',
        contracted_download_mbps: 100,
        contracted_upload_mbps: 100,
        collection_interval_sec: 60,
        enabled: true,
      })
  linkDialogVisible.value = true
}

async function saveLink() {
  if (!linkForm.device_id || !linkForm.interface_id) {
    ElMessage.warning('请选择设备与接口')
    return
  }
  if (!linkForm.link_name.trim()) {
    ElMessage.warning('请输入链路名称')
    return
  }
  if (!linkForm.contracted_download_mbps || !linkForm.contracted_upload_mbps) {
    ElMessage.warning('合同上下行带宽必须大于 0')
    return
  }
  linkSaving.value = true
  try {
    const payload = {
      site_id: linkForm.site_id || '',
      device_id: linkForm.device_id,
      interface_id: linkForm.interface_id,
      link_name: linkForm.link_name.trim(),
      provider: linkForm.provider,
      link_type: linkForm.link_type,
      link_role: linkForm.link_role,
      direction_mode: linkForm.direction_mode,
      contracted_download_mbps: linkForm.contracted_download_mbps,
      contracted_upload_mbps: linkForm.contracted_upload_mbps,
      collection_interval_sec: linkForm.collection_interval_sec,
      enabled: linkForm.enabled,
    }
    if (linkForm.id) {
      await updateWanLink(linkForm.id, payload)
    } else {
      await createWanLink(payload)
    }
    ElMessage.success(linkForm.id ? 'WAN 链路已更新' : 'WAN 链路已创建')
    linkDialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '保存 WAN 链路失败'))
  } finally {
    linkSaving.value = false
  }
}

async function removeLink(row) {
  try {
    await ElMessageBox.confirm(
      `删除 WAN 链路「${row.link_name}」会同时清理其采样、告警与关联记录，继续？`,
      '删除 WAN 链路',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await deleteWanLink(row.id)
    ElMessage.success('WAN 链路已删除')
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '删除 WAN 链路失败'))
  }
}

async function loadHistory() {
  if (!activeLink.value) return
  detailLoading.value = true
  try {
    const data = await getWanLinkHistory(activeLink.value.id, {
      history_hours: historyHours.value,
    })
    history.value = data || { history: [], events: [] }
    await nextTick()
    renderHistory()
  } finally {
    detailLoading.value = false
  }
}

function renderHistory() {
  if (!historyChartRef.value) return
  if (!historyChart) historyChart = echarts.init(historyChartRef.value)
  const rows = history.value.history || []
  historyChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['下行利用率', '上行利用率'], bottom: 0 },
    grid: { left: 48, right: 24, top: 24, bottom: 48 },
    xAxis: {
      type: 'category',
      data: rows.map(row => formatTime(row.sampled_at)),
      boundaryGap: false,
    },
    yAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%' } },
    dataZoom: [{ type: 'inside', start: 0, end: 100 }],
    series: [
      {
        name: '下行利用率',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: rows.map(row => Number(row.download_util_pct || 0)),
      },
      {
        name: '上行利用率',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: rows.map(row => Number(row.upload_util_pct || 0)),
      },
    ],
  }, true)
}

function handleResize() {
  historyChart?.resize()
}

function linkName(linkId) {
  const item = items.value.find(link => link.id === linkId)
  return item?.link_name || linkId || '-'
}

function windowScope(row) {
  if (row.link_id) return `链路 · ${linkName(row.link_id)}`
  if (row.site_id) return `站点 · ${row.site_id}`
  if (row.device_id) return `设备 · ${row.device_id}`
  if (row.link_group_id) return `链路组 · ${row.link_group_id}`
  return '-'
}

function capacityTag(status) {
  return {
    review: 'warning',
    observing: 'info',
    handled: 'success',
    not_applicable: 'info',
  }[status] || 'info'
}

function capacityLabel(status) {
  return {
    review: '待评估',
    observing: '观察中',
    handled: '已处理',
    not_applicable: '不适用',
  }[status] || status || '-'
}

function severityLabel(severity) {
  return {
    critical: '严重',
    major: '重要',
    warning: '警告',
    info: '提示',
  }[severity] || severity || '-'
}

function alertStatusTag(status) {
  return {
    firing: 'danger',
    acknowledged: 'warning',
    resolved: 'success',
    closed: 'info',
  }[status] || 'info'
}

function alertStatusLabel(status) {
  return {
    firing: '告警中',
    acknowledged: '已确认',
    resolved: '已恢复',
    closed: '已关闭',
  }[status] || status || '-'
}

function purposeLabel(purpose) {
  return {
    availability: '可用性',
    quality: '质量',
    application: '应用',
  }[purpose] || purpose || '-'
}

function routeModeLabel(mode) {
  return {
    default: '默认路由',
    source_ip: '源地址路由',
  }[mode] || mode || '-'
}

function evidenceLabel(evidence) {
  const status = evidence?.evidence_status
  if (!status) return '-'
  return {
    source_ip_configured_unverified: '源地址待验证',
    insufficient_default_route: '默认路由待证据',
  }[status] || status
}

function errorText(error, fallback) {
  const data = error?.response?.data
  if (typeof data === 'string' && data) return data
  if (data?.detail) return data.detail
  return fallback
}

async function loadWindows() {
  windowsLoading.value = true
  try {
    const data = await listWanMaintenanceWindows()
    windows.value = data?.items || []
  } finally {
    windowsLoading.value = false
  }
}

async function loadCapacity() {
  capacityLoading.value = true
  try {
    const data = await listWanCapacityRecommendations()
    capacityItems.value = data?.items || []
  } finally {
    capacityLoading.value = false
  }
}

function openWindowDialog() {
  const now = new Date()
  Object.assign(windowForm, {
    name: '',
    link_id: '',
    starts_at: now,
    ends_at: new Date(now.getTime() + 2 * 60 * 60 * 1000),
    recurrence: 'once',
    timezone: 'Asia/Shanghai',
    reason: '',
  })
  windowDialogVisible.value = true
}

async function saveWindow() {
  if (!windowForm.name.trim()) {
    ElMessage.warning('请输入窗口名称')
    return
  }
  if (!windowForm.starts_at || !windowForm.ends_at) {
    ElMessage.warning('请选择维护时间范围')
    return
  }
  windowSaving.value = true
  try {
    await saveWanMaintenanceWindow({
      name: windowForm.name.trim(),
      link_id: windowForm.link_id,
      starts_at: new Date(windowForm.starts_at).toISOString(),
      ends_at: new Date(windowForm.ends_at).toISOString(),
      recurrence: windowForm.recurrence,
      timezone: windowForm.timezone,
      reason: windowForm.reason,
    })
    ElMessage.success('WAN 维护窗口已创建')
    windowDialogVisible.value = false
    await loadWindows()
  } catch (error) {
    ElMessage.error(errorText(error, '创建维护窗口失败'))
  } finally {
    windowSaving.value = false
  }
}

async function removeWindow(row) {
  try {
    await ElMessageBox.confirm(`删除维护窗口「${row.name}」？`, '删除窗口', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteWanMaintenanceWindow(row.id)
    ElMessage.success('维护窗口已删除')
    await loadWindows()
  } catch (error) {
    ElMessage.error(errorText(error, '删除维护窗口失败'))
  }
}

async function refreshCapacity() {
  capacityRefreshing.value = true
  try {
    await refreshWanCapacityRecommendations()
    ElMessage.success('容量建议已刷新')
    await loadCapacity()
  } catch (error) {
    ElMessage.error(errorText(error, '刷新容量建议失败'))
  } finally {
    capacityRefreshing.value = false
  }
}

async function reviewCapacity(row) {
  let note = ''
  try {
    const result = await ElMessageBox.prompt('填写处理说明（可选）', '处理容量建议', {
      inputPlaceholder: '例如：已提交扩容工单 / 观察一周',
      confirmButtonText: '标记已处理',
      cancelButtonText: '取消',
    })
    note = result.value || ''
  } catch {
    return
  }
  try {
    await updateWanCapacityRecommendation(row.id, { status: 'handled', note })
    ElMessage.success('容量建议已标记处理')
    await loadCapacity()
  } catch (error) {
    ElMessage.error(errorText(error, '处理容量建议失败'))
  }
}

async function loadAlerts() {
  alertsLoading.value = true
  try {
    const params = {
      page: alertPage.value,
      page_size: alertPageSize.value,
    }
    if (alertFilters.value.status) params.status = alertFilters.value.status
    if (alertFilters.value.severity) params.severity = alertFilters.value.severity
    if (alertFilters.value.keyword) params.keyword = alertFilters.value.keyword.trim()
    const data = await listWanAlertEvents(params)
    alertItems.value = data?.items || []
    alertTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorText(error, '加载 WAN 告警失败'))
  } finally {
    alertsLoading.value = false
  }
}

function applyAlertFilters() {
  alertPage.value = 1
  loadAlerts()
}

async function runAlertWorkflow(row, action) {
  let note = ''
  try {
    const result = await ElMessageBox.prompt(
      action === 'acknowledge' ? '填写确认说明（可选）' : '填写关闭原因（可选）',
      action === 'acknowledge' ? '确认 WAN 告警' : '关闭 WAN 告警',
      {
        inputPlaceholder: action === 'acknowledge' ? '例如：已通知运营商' : '例如：运营商已恢复',
        confirmButtonText: action === 'acknowledge' ? '确认' : '关闭',
        cancelButtonText: '取消',
      },
    )
    note = result.value || ''
  } catch {
    return
  }
  try {
    await updateWanAlertWorkflow(row.id, { action, note })
    ElMessage.success(action === 'acknowledge' ? 'WAN 告警已确认' : 'WAN 告警已关闭')
    await loadAlerts()
  } catch (error) {
    ElMessage.error(errorText(error, '处理 WAN 告警失败'))
  }
}

async function loadBindings() {
  bindingsLoading.value = true
  try {
    const data = await listWanProbeBindings()
    bindings.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorText(error, '加载探测绑定失败'))
  } finally {
    bindingsLoading.value = false
  }
}

async function loadProbeTargets() {
  try {
    const data = await listWanProbeTargets()
    probeTargets.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorText(error, '加载探测目标失败'))
  }
}

function openBindingDialog(row = null) {
  Object.assign(bindingForm, row
    ? {
        id: row.id,
        link_id: row.link_id,
        target_id: row.target_id,
        purpose: row.purpose || 'availability',
        route_mode: row.route_mode || 'default',
        source_ip: row.source_ip || '',
        priority: row.priority || 100,
        enabled: row.enabled !== false,
      }
    : {
        id: '',
        link_id: '',
        target_id: '',
        purpose: 'availability',
        route_mode: 'default',
        source_ip: '',
        priority: 100,
        enabled: true,
      })
  bindingDialogVisible.value = true
  if (!probeTargets.value.length) loadProbeTargets()
}

async function saveBinding() {
  if (!bindingForm.link_id || !bindingForm.target_id) {
    ElMessage.warning('请选择 WAN 链路与探测目标')
    return
  }
  if (bindingForm.route_mode === 'source_ip' && !bindingForm.source_ip.trim()) {
    ElMessage.warning('源地址路由必须填写源地址')
    return
  }
  bindingSaving.value = true
  try {
    const payload = {
      link_id: bindingForm.link_id,
      target_id: bindingForm.target_id,
      purpose: bindingForm.purpose,
      route_mode: bindingForm.route_mode,
      source_ip: bindingForm.source_ip.trim(),
      priority: bindingForm.priority,
      enabled: bindingForm.enabled,
    }
    if (bindingForm.id) {
      await updateWanProbeBinding(bindingForm.id, payload)
    } else {
      await saveWanProbeBinding(payload)
    }
    ElMessage.success('探测绑定已保存')
    bindingDialogVisible.value = false
    await loadBindings()
  } catch (error) {
    ElMessage.error(errorText(error, '保存探测绑定失败'))
  } finally {
    bindingSaving.value = false
  }
}

async function removeBinding(row) {
  try {
    await ElMessageBox.confirm(
      `删除链路「${row.link_name || row.link_id}」到「${row.target_name || row.target_id}」的探测绑定？`,
      '删除探测绑定',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await deleteWanProbeBinding(row.id)
    ElMessage.success('探测绑定已删除')
    await loadBindings()
  } catch (error) {
    ElMessage.error(errorText(error, '删除探测绑定失败'))
  }
}

function correlationStatusTag(status) {
  return {
    open: 'danger',
    acknowledged: 'warning',
    resolved: 'success',
  }[status] || 'info'
}

function correlationStatusLabel(status) {
  return {
    open: '未关闭',
    acknowledged: '已确认',
    resolved: '已恢复',
  }[status] || status || '-'
}

async function loadCockpit() {
  try {
    cockpit.value = (await getWanCockpit()) || {}
  } catch {
    cockpit.value = {}
  }
}

async function loadCorrelations() {
  correlationsLoading.value = true
  try {
    const params = {
      page: correlationPage.value,
      page_size: correlationPageSize.value,
    }
    if (correlationFilters.value.status) params.status = correlationFilters.value.status
    if (correlationFilters.value.severity) params.severity = correlationFilters.value.severity
    if (correlationFilters.value.keyword) params.keyword = correlationFilters.value.keyword.trim()
    const data = await listWanCorrelations(params)
    correlationItems.value = data?.items || []
    correlationTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorText(error, '加载 WAN 关联事件失败'))
  } finally {
    correlationsLoading.value = false
  }
}

function applyCorrelationFilters() {
  correlationPage.value = 1
  loadCorrelations()
}

async function recomputeCorrelations() {
  correlationRecomputing.value = true
  try {
    const result = await recomputeWanCorrelations()
    ElMessage.success(`关联分析已重算，评估 ${result?.evaluated ?? 0} 条链路`)
    await Promise.all([loadCorrelations(), loadCockpit()])
  } catch (error) {
    ElMessage.error(errorText(error, '重算 WAN 关联事件失败'))
  } finally {
    correlationRecomputing.value = false
  }
}

async function openCorrelation(row) {
  correlationVisible.value = true
  activeCorrelation.value = row
  correlationDetailLoading.value = true
  try {
    const data = await getWanCorrelation(row.id)
    if (data) activeCorrelation.value = data
  } catch (error) {
    ElMessage.error(errorText(error, '加载关联事件详情失败'))
  } finally {
    correlationDetailLoading.value = false
  }
}

function groupModeLabel(mode) {
  return { primary_backup: '主备', load_balanced: '负载均衡' }[mode] || mode || '-'
}

function reportTypeLabel(type) {
  return { daily: '日报', weekly: '周报', monthly: '月报' }[type] || type || '-'
}

async function loadGroups() {
  groupsLoading.value = true
  try {
    const data = await listWanLinkGroups()
    groups.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorText(error, '加载 WAN 链路分组失败'))
  } finally {
    groupsLoading.value = false
  }
}

function addGroupMember() {
  groupForm.members.push({ link_id: '', role: 'backup', priority: 100, weight: 1 })
}

function openGroupDialog(row = null) {
  groupForm.id = row?.id || ''
  groupForm.group_name = row?.group_name || ''
  groupForm.mode = row?.mode || 'primary_backup'
  groupForm.site_id = row?.site_id || ''
  groupForm.provider = row?.provider || ''
  groupForm.enabled = row?.enabled !== false
  groupForm.members = (row?.members || []).map(member => ({
    link_id: member.link_id,
    role: member.role || 'backup',
    priority: Number(member.priority ?? 100),
    weight: Number(member.weight ?? 1),
  }))
  if (!groupForm.members.length) addGroupMember()
  groupDialogVisible.value = true
}

async function saveGroup() {
  if (!groupForm.group_name.trim()) {
    ElMessage.warning('请填写分组名称')
    return
  }
  const members = groupForm.members.filter(member => member.link_id)
  groupSaving.value = true
  try {
    const payload = {
      group_name: groupForm.group_name.trim(),
      mode: groupForm.mode,
      site_id: groupForm.site_id,
      provider: groupForm.provider,
      enabled: groupForm.enabled,
      members: members.map(member => ({
        link_id: member.link_id,
        role: member.role,
        priority: member.priority,
        weight: member.weight,
      })),
    }
    if (groupForm.id) await updateWanLinkGroup(groupForm.id, payload)
    else await createWanLinkGroup(payload)
    ElMessage.success('分组已保存')
    groupDialogVisible.value = false
    await loadGroups()
  } catch (error) {
    ElMessage.error(errorText(error, '保存 WAN 链路分组失败'))
  } finally {
    groupSaving.value = false
  }
}

async function removeGroup(row) {
  try {
    await ElMessageBox.confirm(
      `删除分组「${row.group_name}」？仍有成员时无法删除。`,
      '删除分组',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await deleteWanLinkGroup(row.id)
    ElMessage.success('分组已删除')
    await loadGroups()
  } catch (error) {
    ElMessage.error(errorText(error, '删除 WAN 链路分组失败'))
  }
}

async function loadReports() {
  reportsLoading.value = true
  try {
    const params = {}
    if (reportTypeFilter.value) params.report_type = reportTypeFilter.value
    const data = await listWanReports(params)
    reports.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorText(error, '加载 WAN 报表失败'))
  } finally {
    reportsLoading.value = false
  }
}

function openReportDialog() {
  const end = new Date()
  const start = new Date(end.getTime() - 24 * 60 * 60 * 1000)
  reportForm.report_type = 'daily'
  reportForm.period_start = start
  reportForm.period_end = end
  reportDialogVisible.value = true
}

async function generateReport() {
  if (!reportForm.period_start || !reportForm.period_end) {
    ElMessage.warning('请选择统计区间')
    return
  }
  reportGenerating.value = true
  try {
    await generateWanReport({
      report_type: reportForm.report_type,
      period_start: new Date(reportForm.period_start).toISOString(),
      period_end: new Date(reportForm.period_end).toISOString(),
    })
    ElMessage.success('报表已生成')
    reportDialogVisible.value = false
    await loadReports()
  } catch (error) {
    ElMessage.error(errorText(error, '生成 WAN 报表失败'))
  } finally {
    reportGenerating.value = false
  }
}

async function openReport(row) {
  reportVisible.value = true
  activeReport.value = row
  reportDetailLoading.value = true
  try {
    const data = await getWanReport(row.id)
    if (data) activeReport.value = data
  } catch (error) {
    ElMessage.error(errorText(error, '加载 WAN 报表详情失败'))
  } finally {
    reportDetailLoading.value = false
  }
}

async function markReportExported() {
  if (!activeReport.value) return
  try {
    const data = await markWanReportExported(activeReport.value.id)
    if (data) activeReport.value = data
    ElMessage.success('已标记为导出')
    await loadReports()
  } catch (error) {
    ElMessage.error(errorText(error, '标记导出失败'))
  }
}

async function runWanCollection() {
  try {
    await ElMessageBox.confirm(
      '将立即对全部启用的 WAN 链路执行一次采集，可能持续数十秒。',
      '手动触发 WAN 采集',
      { type: 'warning', confirmButtonText: '开始采集' },
    )
  } catch {
    return
  }
  collectionTriggering.value = true
  try {
    const result = await triggerWanCollection()
    collectionResult.total = result?.total || 0
    collectionResult.counts = result?.counts || {}
    collectionResult.results = result?.results || []
    collectionResult.visible = true
    ElMessage.success(`已采集 ${collectionResult.total} 条 WAN 链路`)
    if (activeTab.value === 'links') load()
  } catch (error) {
    ElMessage.error(errorText(error, '手动触发 WAN 采集失败'))
  } finally {
    collectionTriggering.value = false
  }
}

function refreshActive() {
  if (activeTab.value === 'links') load()
  else if (activeTab.value === 'windows') loadWindows()
  else if (activeTab.value === 'capacity') loadCapacity()
  else if (activeTab.value === 'alerts') loadAlerts()
  else if (activeTab.value === 'bindings') loadBindings()
  else if (activeTab.value === 'correlations') loadCorrelations()
  else if (activeTab.value === 'groups') loadGroups()
  else if (activeTab.value === 'reports') loadReports()
}

watch(activeTab, (tab) => {
  if (tab === 'windows') loadWindows()
  if (tab === 'capacity') loadCapacity()
  if (tab === 'alerts') loadAlerts()
  if (tab === 'bindings') loadBindings()
  if (tab === 'correlations') loadCorrelations()
  if (tab === 'groups') loadGroups()
  if (tab === 'reports') loadReports()
})

onMounted(() => {
  load()
  loadCockpit()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  historyChart?.dispose()
  historyChart = null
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

.netops-trend-canvas {
  width: 100%;
  height: 320px;
}

.netops-drawer-title {
  margin: 18px 0 10px;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.netops-form-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
  margin-left: 110px;
}

.netops-interface-picker {
  display: flex;
  gap: 8px;
  width: 100%;
}
</style>