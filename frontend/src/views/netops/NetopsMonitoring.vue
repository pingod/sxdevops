<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Monitor /></el-icon></span>
          <h2>监控总览</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ overview.health.total_devices || 0 }}</div>
        <div class="stat-label">纳管设备</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ overview.health.online_devices || 0 }}</div>
        <div class="stat-label">在线设备</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ overview.health.average_score ?? '-' }}</div>
        <div class="stat-label">平均健康分</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ overview.alerts.open_total || 0 }}</div>
        <div class="stat-label">开放告警</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">设备健康</span>
          <span class="toolbar-desc">
            接口 {{ overview.interfaces.up }}/{{ overview.interfaces.total }} 在线，
            高利用率 {{ overview.interfaces.high_utilization }} 个，采集异常 {{ overview.health.collection_anomaly_devices || 0 }} 台。
            <template v-if="healthSamples.latest_ts">
              · 健康快照 {{ formatTime(healthSamples.latest_ts) }}（24h {{ healthSamples.samples_24h || 0 }} 条）
            </template>
            <template v-else> · 尚无健康快照</template>
          </span>
        </div>
        <div class="workbench-card-actions">
          <el-button @click="openReportPreview">报表预览</el-button>
          <el-dropdown trigger="click" :disabled="exporting" @command="exportReport">
            <el-button :loading="exporting">导出报表</el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="devices:xlsx">设备资源报表（Excel）</el-dropdown-item>
                <el-dropdown-item command="devices:csv">设备资源报表（CSV）</el-dropdown-item>
                <el-dropdown-item command="interfaces:xlsx">接口流量报表（Excel）</el-dropdown-item>
                <el-dropdown-item command="interfaces:csv">接口流量报表（CSV）</el-dropdown-item>
                <el-dropdown-item command="outbound:xlsx">出向探测报表（Excel）</el-dropdown-item>
                <el-dropdown-item command="outbound:csv">出向探测报表（CSV）</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <el-button
            v-if="canManage"
            :loading="healthRecording"
            @click="recordHealthSampleNow"
          >
            记录健康采样
          </el-button>
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="search" clearable placeholder="搜索设备 / IP / 平台" style="width: 240px" />
          <el-select v-model="healthFilter" clearable placeholder="健康状态" style="width: 140px">
            <el-option label="健康" value="healthy" />
            <el-option label="关注" value="warning" />
            <el-option label="严重" value="critical" />
            <el-option label="未知" value="unknown" />
          </el-select>
          <el-select v-model="availabilityFilter" clearable placeholder="可用性" style="width: 130px">
            <el-option label="在线" value="online" />
            <el-option label="离线" value="offline" />
            <el-option label="未知" value="unknown" />
          </el-select>
        </div>
      </div>

      <el-table v-loading="loading" :data="filteredDevices" stripe @row-click="openDevice">
        <el-table-column label="设备" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.hostname || row.id }}</span>
              <span class="netops-device-sub">{{ row.ip_address || '-' }} · {{ row.platform || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="可用性" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.availability_status === 'online' ? 'success' : 'info'">
              {{ availabilityLabel(row.availability_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="健康" width="150">
          <template #default="{ row }">
            <el-tag size="small" :type="healthTagType(row.health_status)">
              {{ healthLabel(row.health_status) }}
            </el-tag>
            <span class="netops-score">{{ row.health_score ?? '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="开放告警" width="150">
          <template #default="{ row }">
            <span class="netops-alert-counts">
              <span class="is-critical">{{ row.critical_open_alerts }}</span>
              <span class="is-major">{{ row.major_open_alerts }}</span>
              <span class="is-warning">{{ row.warning_open_alerts }}</span>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="接口" width="120">
          <template #default="{ row }">
            {{ row.interface_total - row.interface_down }}/{{ row.interface_total }}
          </template>
        </el-table-column>
        <el-table-column label="采集" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="row.collection_status === 'healthy' ? 'success' : 'warning'">
              {{ collectionLabel(row.collection_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="health_summary" label="摘要" min-width="200" show-overflow-tooltip />
        <template #empty>
          <el-empty description="暂无监控数据" :image-size="80" />
        </template>
      </el-table>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">网络设备清单</span>
          <span class="toolbar-desc">
            在线 {{ networkDevices.status_counts.online || 0 }} / 共 {{ networkDevices.total || 0 }} 台
            <template v-if="networkDevices.scope_limited"> · 仅显示授权范围设备</template>
          </span>
        </div>
        <div class="workbench-card-actions">
          <el-input
            v-model="networkQuery"
            clearable
            placeholder="搜索设备 / IP"
            style="width: 200px"
            @keyup.enter="reloadNetworkDevices"
            @clear="reloadNetworkDevices"
          />
          <el-select v-model="networkSite" clearable placeholder="全部站点" style="width: 170px" @change="reloadNetworkDevices">
            <el-option
              v-for="site in networkDevices.site_options"
              :key="site.id"
              :label="`${site.name}（${site.device_count}）`"
              :value="site.id"
            />
          </el-select>
          <el-select v-model="networkStatus" style="width: 120px" @change="reloadNetworkDevices">
            <el-option label="全部状态" value="all" />
            <el-option label="在线" value="online" />
            <el-option label="离线" value="offline" />
          </el-select>
          <el-button :loading="networkLoading" @click="loadNetworkDevices">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <el-table v-loading="networkLoading" :data="networkDevices.items" stripe @row-click="openDevice">
        <el-table-column label="设备" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.hostname || row.id }}</span>
              <span class="netops-device-sub">{{ row.ip_address || '-' }} · {{ row.platform || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="站点" min-width="140">
          <template #default="{ row }">{{ row.site || row.site_id || '-' }}</template>
        </el-table-column>
        <el-table-column label="角色 / 类别" min-width="150">
          <template #default="{ row }">{{ row.role || '-' }} / {{ row.device_category || '-' }}</template>
        </el-table-column>
        <el-table-column label="型号 / 版本" min-width="150">
          <template #default="{ row }">{{ row.model || '-' }} / {{ row.version || '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'online' ? 'success' : 'info'">
              {{ deviceStatusLabel(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="合规" width="110">
          <template #default="{ row }">{{ row.compliance || '-' }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无网络设备" :image-size="80" />
        </template>
      </el-table>

      <div v-if="networkDevices.total > networkDevices.page_size" class="netops-collection-pagination">
        <el-pagination
          background
          layout="total, prev, pager, next"
          :total="networkDevices.total"
          :page-size="networkDevices.page_size"
          :current-page="networkDevices.page"
          @current-change="changeNetworkPage"
        />
      </div>
    </div>

    <div class="workbench-card release-content-card netops-collection-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">采集健康</span>
          <span class="toolbar-desc">
            {{ collectionHealth.summary.healthy || 0 }}/{{ collectionHealth.summary.total || 0 }} 个采集分配正常
            <template v-if="collectionHealth.summary.total"> · 正常率 {{ formatRatio(collectionHealth.summary.health_ratio) }}</template>
          </span>
        </div>
        <div class="workbench-card-actions">
          <el-select v-model="collectionCollector" clearable placeholder="全部采集器" style="width: 180px" @change="reloadCollectionHealth">
            <el-option v-for="item in collectionHealth.collectors" :key="item.id" :label="item.name || item.id" :value="item.id" />
          </el-select>
          <el-select v-model="collectionStatus" style="width: 130px" @change="reloadCollectionHealth">
            <el-option label="全部状态" value="" />
            <el-option label="正常" value="OK" />
            <el-option label="过期" value="STALE" />
            <el-option label="失败" value="FAILED" />
            <el-option label="停用" value="DISABLED" />
            <el-option label="未知" value="UNKNOWN" />
          </el-select>
          <el-button :loading="collectionLoading" @click="loadCollectionHealth">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <div class="netops-collection-status-strip">
        <el-tag v-for="item in collectionSummaryTags" :key="item.status" :type="item.type" size="small" effect="plain">
          {{ item.label }} {{ item.count }}
        </el-tag>
      </div>

      <el-table v-loading="collectionLoading" :data="collectionHealth.items" size="small" stripe>
        <el-table-column label="设备" min-width="180">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.hostname || row.asset_id }}</span>
              <span class="netops-device-sub">{{ row.ip_address || '-' }} · {{ row.module_variant_id || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="采集器" min-width="150">
          <template #default="{ row }">
            <span class="netops-device-name">{{ row.collector_name || row.collector_id }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="collectionHealthTagType(row.status)">{{ collectionHealthLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="间隔" width="90">
          <template #default="{ row }">{{ row.interval_seconds || '-' }} 秒</template>
        </el-table-column>
        <el-table-column label="最近成功" width="190">
          <template #default="{ row }">
            <span>{{ formatTime(row.last_success_at) }}</span>
            <span class="netops-device-sub"> {{ formatAge(row.age_seconds) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="连续失败" width="100">
          <template #default="{ row }">{{ row.consecutive_failures || 0 }}</template>
        </el-table-column>
        <el-table-column label="错误码" width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.error_code || '-' }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无采集分配" :image-size="70" />
        </template>
      </el-table>

      <div v-if="collectionHealth.total > collectionHealth.page_size" class="netops-collection-pagination">
        <el-pagination
          background
          layout="total, prev, pager, next"
          :total="collectionHealth.total"
          :page-size="collectionHealth.page_size"
          :current-page="collectionPage"
          @current-change="changeCollectionPage"
        />
      </div>
    </div>

    <div class="workbench-card release-content-card netops-collection-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">采集状态</span>
          <span class="toolbar-desc">
            {{ collectionStatusData.summary.total || 0 }} 条采集记录，覆盖 {{ collectionStatusData.summary.device_count || 0 }} 台设备
            <template v-if="collectionStatusData.summary.failing_device_count">
              · 失败或过期设备 {{ collectionStatusData.summary.failing_device_count }} 台
            </template>
            <template v-if="collectionStatusData.scope_limited"> · 仅显示授权范围设备</template>
          </span>
        </div>
        <div class="workbench-card-actions">
          <el-select v-model="collectionStatusCollector" clearable placeholder="全部采集器" style="width: 170px" @change="reloadCollectionStatus">
            <el-option v-for="item in collectionStatusData.collectors" :key="item.id" :label="item.name || item.id" :value="item.id" />
          </el-select>
          <el-select v-model="collectionStatusFilter" style="width: 130px" @change="reloadCollectionStatus">
            <el-option label="全部状态" value="" />
            <el-option v-for="item in collectionStatusOptions" :key="item" :label="collectionStatusText(item)" :value="item" />
          </el-select>
          <el-select v-model="collectionCircuit" style="width: 120px" @change="reloadCollectionStatus">
            <el-option label="全部熔断" value="" />
            <el-option label="正常" value="closed" />
            <el-option label="退避" value="backoff" />
            <el-option label="熔断" value="open" />
          </el-select>
          <el-input v-model="collectionStatusKeyword" clearable placeholder="主机名 / IP / 站点" style="width: 190px" @keyup.enter="reloadCollectionStatus" @clear="reloadCollectionStatus" />
          <el-button :loading="collectionStatusLoading" @click="loadCollectionStatus">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <div class="netops-collection-status-strip">
        <el-tag v-for="item in collectionStatusTags" :key="item.status" :type="item.type" size="small" effect="plain">
          {{ item.label }} {{ item.count }}
        </el-tag>
      </div>

      <div class="netops-collection-status-strip">
        <el-tag v-for="item in collectionQueueTags" :key="item.key" size="small" type="info" effect="plain">
          {{ item.label }} {{ item.value }}
        </el-tag>
      </div>

      <el-table v-loading="collectionStatusLoading" :data="collectionStatusData.items" size="small" stripe>
        <el-table-column label="设备" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.hostname || row.device_id }}</span>
              <span class="netops-device-sub">{{ row.ip_address || '-' }} · {{ row.site_name || row.site_id || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="采集器" width="160">
          <template #default="{ row }">
            <span class="netops-device-name">{{ row.collector }}</span>
            <span class="netops-device-sub"> {{ row.transport || row.source || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="collectionStatusTagType(row.effective_status)">{{ collectionStatusText(row.effective_status) }}</el-tag>
            <span v-if="row.status !== row.effective_status" class="netops-device-sub"> 原始 {{ collectionStatusText(row.status) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="熔断" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="collectionCircuitTagType(row.circuit_state)">{{ collectionCircuitText(row.circuit_state) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="最近成功" width="180">
          <template #default="{ row }">
            <span>{{ formatTime(row.last_success_at) }}</span>
            <span class="netops-device-sub"> {{ formatAge(row.age_seconds) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="失败 / 覆盖" width="120">
          <template #default="{ row }">
            <span>{{ row.consecutive_failures || 0 }} 次</span>
            <span class="netops-device-sub"> {{ row.coverage_supported || 0 }}/{{ row.coverage_total || 0 }}</span>
          </template>
        </el-table-column>
        <el-table-column label="错误" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">
            <span>{{ row.error_code || '-' }}</span>
            <span v-if="row.error_message" class="netops-device-sub"> {{ row.error_message }}</span>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无采集状态" :image-size="70" />
        </template>
      </el-table>

      <div v-if="collectionStatusData.total > collectionStatusData.page_size" class="netops-collection-pagination">
        <el-pagination
          background
          layout="total, prev, pager, next"
          :total="collectionStatusData.total"
          :page-size="collectionStatusData.page_size"
          :current-page="collectionStatusPage"
          @current-change="changeCollectionStatusPage"
        />
      </div>
    </div>

    <div class="workbench-card release-content-card netops-host-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">主机资源</span>
          <span class="toolbar-desc">
            {{ host.current?.hostname || '宿主机' }} · {{ host.current ? formatTime(host.current.updated_at) : '暂无采样' }}
            <template v-if="host.current && host.current.metrics_available === false"> · 未安装 psutil，CPU/内存指标不可用</template>
          </span>
        </div>
        <div class="workbench-card-actions">
          <el-select v-model="hostRange" style="width: 130px" @change="loadHostResources">
            <el-option label="最近 1 小时" :value="1" />
            <el-option label="最近 24 小时" :value="24" />
            <el-option label="最近 7 天" :value="168" />
          </el-select>
          <el-button :loading="hostRecording" @click="recordHostSample">
            <el-icon><RefreshRight /></el-icon>
            记录采样
          </el-button>
        </div>
      </div>

      <div v-loading="hostLoading">
        <div class="netops-host-metrics">
          <div class="netops-host-metric" :class="`is-${host.current?.status || 'unknown'}`">
            <span class="netops-host-metric-label">CPU</span>
            <span class="netops-host-metric-value">{{ formatPercent(host.current?.cpu_percent) }}</span>
            <span class="netops-host-metric-hint">关注 {{ host.thresholds.cpu_percent?.warn ?? '-' }}% · 严重 {{ host.thresholds.cpu_percent?.critical ?? '-' }}%</span>
          </div>
          <div class="netops-host-metric" :class="`is-${host.current?.status || 'unknown'}`">
            <span class="netops-host-metric-label">内存</span>
            <span class="netops-host-metric-value">{{ formatPercent(host.current?.memory_percent) }}</span>
            <span class="netops-host-metric-hint">{{ formatGigabytes(host.current?.memory_used_gb) }} / {{ formatGigabytes(host.current?.memory_total_gb) }}</span>
          </div>
          <div class="netops-host-metric" :class="`is-${host.current?.status || 'unknown'}`">
            <span class="netops-host-metric-label">磁盘</span>
            <span class="netops-host-metric-value">{{ formatPercent(host.current?.disk_percent) }}</span>
            <span class="netops-host-metric-hint">剩余 {{ formatGigabytes(host.current?.disk_free_gb) }}</span>
          </div>
          <div class="netops-host-metric" :class="`is-${host.current?.status || 'unknown'}`">
            <span class="netops-host-metric-label">负载 / 运行时长</span>
            <span class="netops-host-metric-value">{{ host.current?.load_1m ?? '-' }}</span>
            <span class="netops-host-metric-hint">已运行 {{ host.current?.uptime_hours ?? '-' }} 小时 · 进程 {{ formatMegabytes(host.current?.process_memory_mb) }}</span>
          </div>
        </div>

        <el-alert
          v-if="host.current && host.current.status !== 'healthy'"
          :type="host.current.status === 'critical' ? 'error' : 'warning'"
          :closable="false"
          show-icon
          :title="hostStatusSummary"
          style="margin: 12px 0"
        />

        <div v-if="host.alerts.length" class="netops-host-alert-list">
          <el-tag
            v-for="alert in host.alerts.slice(0, 5)"
            :key="alert.id"
            :type="alert.severity === 'critical' ? 'danger' : 'warning'"
            size="small"
          >
            {{ alert.title }} · {{ alert.message }}
          </el-tag>
        </div>

        <el-table :data="host.series" size="small" stripe max-height="280">
          <el-table-column label="时间" width="180">
            <template #default="{ row }">{{ formatTime(row.ts) }}</template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="hostStatusTagType(row.status)">{{ hostStatusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="CPU" width="90">
            <template #default="{ row }">{{ formatPercent(row.cpu_percent) }}</template>
          </el-table-column>
          <el-table-column label="内存" width="90">
            <template #default="{ row }">{{ formatPercent(row.memory_percent) }}</template>
          </el-table-column>
          <el-table-column label="磁盘" width="90">
            <template #default="{ row }">{{ formatPercent(row.disk_percent) }}</template>
          </el-table-column>
          <el-table-column label="负载" width="90">
            <template #default="{ row }">{{ row.load_1m ?? '-' }}</template>
          </el-table-column>
          <el-table-column label="数据库" min-width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="row.database_ok ? 'success' : 'danger'">
                {{ row.database_ok ? '连接正常' : '连接异常' }}
              </el-tag>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无宿主机采样" :image-size="70" />
          </template>
        </el-table>
      </div>
    </div>

    <el-drawer v-model="detailVisible" :title="`设备健康 · ${detail.device?.hostname || ''}`" size="62%">
      <div v-loading="detailLoading">
        <div class="netops-detail-toolbar">
          <el-tag :type="healthTagType(detail.device?.health_status)">
            {{ healthLabel(detail.device?.health_status) }}
          </el-tag>
          <span class="netops-score">健康分 {{ detail.device?.health_score ?? '-' }}</span>
          <span class="netops-device-sub">
            {{ detail.device?.ip_address || '-' }} · {{ detail.device?.platform || '-' }} · {{ detail.device?.site || '-' }}
          </span>
          <el-button
            v-if="canManage"
            link
            type="primary"
            size="small"
            @click="openDiagnostics(detail.device)"
          >
            采集诊断
          </el-button>
        </div>

        <el-alert
          v-if="detail.device?.health_summary"
          type="info"
          :closable="false"
          show-icon
          :title="detail.device.health_summary"
          style="margin-bottom: 12px"
        />

        <div v-if="(detail.device?.health_reasons || []).length" class="netops-reason-list">
          <span v-for="reason in detail.device.health_reasons" :key="reason" class="netops-reason">
            {{ reason }}
          </span>
        </div>

        <h4 class="netops-drawer-title">接口状态</h4>
        <el-table :data="detail.interfaces || []" size="small" stripe max-height="320">
          <el-table-column prop="name" label="接口" min-width="160" />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="row.status === 'up' ? 'success' : 'info'">{{ row.status || '-' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="入方向利用率" width="130">
            <template #default="{ row }">{{ Number(row.bw_in_pct || 0).toFixed(1) }}%</template>
          </el-table-column>
          <el-table-column label="出方向利用率" width="130">
            <template #default="{ row }">{{ Number(row.bw_out_pct || 0).toFixed(1) }}%</template>
          </el-table-column>
          <el-table-column label="速率" width="140">
            <template #default="{ row }">{{ formatBps(row.in_bps) }} / {{ formatBps(row.out_bps) }}</template>
          </el-table-column>
        </el-table>

        <h4 class="netops-drawer-title">实时流量与硬件状态</h4>
        <div class="netops-detail-toolbar">
          <el-select v-model="realtimeMinutes" style="width: 140px" @change="loadRealtime">
            <el-option label="最近 5 分钟" :value="5" />
            <el-option label="最近 15 分钟" :value="15" />
            <el-option label="最近 60 分钟" :value="60" />
            <el-option label="最近 180 分钟" :value="180" />
          </el-select>
          <el-tag size="small" type="info">{{ realtime.is_server ? '服务器' : '网络设备' }}</el-tag>
          <span class="netops-device-sub">更新于 {{ formatTime(realtime.updated_at) }}</span>
        </div>
        <el-alert
          v-if="realtimeError"
          type="info"
          :closable="false"
          show-icon
          :title="realtimeError"
          style="margin-bottom: 12px"
        />
        <div v-loading="realtimeLoading">
          <div class="netops-realtime-tags">
            <el-tag v-for="item in realtimeTags" :key="item.label" size="small" :type="item.type || 'info'">
              {{ item.label }} {{ item.value }}
            </el-tag>
          </div>
          <div v-show="!realtimeError" ref="realtimeChartRef" class="netops-metric-canvas" />
          <el-table
            v-if="!realtime.is_server"
            :data="realtime.latest_interfaces || []"
            size="small"
            stripe
            max-height="260"
            empty-text="窗口内暂无接口采样"
          >
            <el-table-column prop="interface_name" label="接口" min-width="150" />
            <el-table-column label="状态" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'up' ? 'success' : 'info'">{{ row.status || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="入向 / 出向" width="170">
              <template #default="{ row }">{{ formatBps(row.in_bps) }} / {{ formatBps(row.out_bps) }}</template>
            </el-table-column>
            <el-table-column label="利用率" width="140">
              <template #default="{ row }">
                {{ formatPercent(row.bw_in_pct) }} / {{ formatPercent(row.bw_out_pct) }}
              </template>
            </el-table-column>
            <el-table-column label="错包 / 丢包" width="130">
              <template #default="{ row }">
                {{ (row.in_errors || 0) + (row.out_errors || 0) }} / {{ (row.in_discards || 0) + (row.out_discards || 0) }}
              </template>
            </el-table-column>
            <el-table-column label="累计入/出字节" width="200">
              <template #default="{ row }">
                {{ row.in_octets ?? '-' }} / {{ row.out_octets ?? '-' }}
              </template>
            </el-table-column>
          </el-table>
          <el-table
            v-else
            :data="(realtime.series || []).slice(-12)"
            size="small"
            stripe
            max-height="260"
            empty-text="窗口内暂无主机采样"
          >
            <el-table-column label="时间" width="170">
              <template #default="{ row }">{{ formatTime(row.ts) }}</template>
            </el-table-column>
            <el-table-column label="CPU %" width="90">
              <template #default="{ row }">{{ row.cpu_util == null ? '-' : Number(row.cpu_util).toFixed(1) }}</template>
            </el-table-column>
            <el-table-column label="内存可用 MB" width="120">
              <template #default="{ row }">{{ row.mem_avail == null ? '-' : Number(row.mem_avail).toFixed(0) }}</template>
            </el-table-column>
            <el-table-column label="磁盘 %" width="90">
              <template #default="{ row }">{{ row.disk_util == null ? '-' : Number(row.disk_util).toFixed(1) }}</template>
            </el-table-column>
            <el-table-column prop="tcp_conns" label="TCP 连接" width="100" />
            <el-table-column label="服务 sshd/crond/docker" min-width="170">
              <template #default="{ row }">
                {{ serviceFlag(row.service_sshd) }} / {{ serviceFlag(row.service_crond) }} / {{ serviceFlag(row.service_docker) }}
              </template>
            </el-table-column>
          </el-table>
        </div>

        <h4 class="netops-drawer-title">流量趋势</h4>
        <div class="netops-detail-toolbar">
          <el-select v-model="trendHours" style="width: 140px" @change="loadTrend">
            <el-option label="最近 1 小时" :value="1" />
            <el-option label="最近 6 小时" :value="6" />
            <el-option label="最近 24 小时" :value="24" />
            <el-option label="最近 7 天" :value="168" />
            <el-option label="最近 30 天" :value="720" />
          </el-select>
          <el-select v-model="trendResolution" style="width: 140px" @change="loadTrend">
            <el-option label="自动分辨率" value="auto" />
            <el-option label="原始采样" value="5s" />
            <el-option label="分钟聚合" value="1m" />
            <el-option label="5 分钟聚合" value="5m" />
          </el-select>
          <el-input
            v-model="trendInterface"
            clearable
            placeholder="接口（可选）"
            style="width: 180px"
            :disabled="trend.is_server"
            @change="loadTrend"
          />
          <el-tag size="small" type="info">{{ trendResolutionLabel(trend.resolution) }}</el-tag>
          <span class="netops-device-sub">{{ (trend.series || []).length }} 个采样点</span>
        </div>
        <el-alert
          v-if="trendError"
          type="info"
          :closable="false"
          show-icon
          :title="trendError"
          style="margin-bottom: 12px"
        />
        <div v-show="!trendError" v-loading="trendLoading" ref="trendChartRef" class="netops-metric-canvas" />

        <h4 class="netops-drawer-title">指标</h4>
        <div class="netops-detail-toolbar">
          <el-select v-model="metricKey" style="width: 220px" @change="loadMetric">
            <el-option v-for="item in metricOptions" :key="item" :label="metricLabel(item)" :value="item" />
          </el-select>
          <el-select v-model="metricHours" style="width: 130px" @change="loadMetric">
            <el-option label="最近 1 小时" :value="1" />
            <el-option label="最近 6 小时" :value="6" />
            <el-option label="最近 24 小时" :value="24" />
          </el-select>
          <el-tag size="small" type="info">后端 {{ metricProvider || '-' }}</el-tag>
          <span class="netops-device-sub">
            最新值 {{ metricLatestText }}
          </span>
        </div>
        <el-alert
          v-if="metricError"
          type="info"
          :closable="false"
          show-icon
          :title="metricError"
          style="margin-bottom: 12px"
        />
        <div v-show="!metricError" ref="metricChartRef" class="netops-metric-canvas" />

        <div class="netops-detail-toolbar">
          <el-button size="small" :loading="shadowCompareLoading" @click="loadShadowCompare">
            对比 VictoriaMetrics
          </el-button>
          <el-tag
            v-if="shadowCompare"
            size="small"
            :type="shadowCompare.mismatch_count ? 'warning' : 'success'"
            effect="plain"
          >
            覆盖 {{ Math.round((shadowCompare.coverage || 0) * 100) }}%
          </el-tag>
          <span v-if="shadowCompare" class="netops-device-sub">
            {{ shadowCompare.match_count }} 项一致 / {{ shadowCompare.mismatch_count }} 项偏差
          </span>
        </div>
        <el-alert
          v-if="shadowCompareError"
          type="info"
          :closable="false"
          show-icon
          :title="shadowCompareError"
          style="margin-bottom: 12px"
        />
        <el-table v-if="shadowCompare" :data="shadowCompare.items" size="small" empty-text="暂无可比样本">
          <el-table-column prop="metric_key" label="指标" min-width="180" show-overflow-tooltip />
          <el-table-column prop="native_value" label="原生值" width="120" />
          <el-table-column prop="vm_value" label="VictoriaMetrics" width="140" />
          <el-table-column prop="delta" label="差值" width="110" />
          <el-table-column label="结论" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="row.status === 'MATCH' ? 'success' : 'warning'" effect="plain">
                {{ row.status === 'MATCH' ? '一致' : '偏差' }}
              </el-tag>
            </template>
          </el-table-column>
        </el-table>
        <div v-if="shadowCompare?.unavailable?.length" class="netops-device-sub">
          未对比：{{ shadowCompare.unavailable.map((item) => `${item.metric_key}（${item.reason}）`).join('；') }}
        </div>

        <h4 class="netops-drawer-title">健康趋势</h4>
        <el-table :data="(detail.trend?.series || []).slice(-24)" size="small" stripe max-height="260">
          <el-table-column label="时间" width="170">
            <template #default="{ row }">{{ formatTime(row.ts) }}</template>
          </el-table-column>
          <el-table-column prop="health_status" label="状态" width="100" />
          <el-table-column prop="health_score" label="健康分" width="90" />
          <el-table-column prop="open_alert_count" label="告警" width="80" />
          <el-table-column prop="health_summary" label="摘要" min-width="180" show-overflow-tooltip />
        </el-table>
      </div>
    </el-drawer>

    <NetopsCollectionDiagnosticsDialog v-model="diagVisible" :device="diagDevice" />
    <NetopsMonitoringReportDialog v-model="reportVisible" :initial-keyword="reportKeyword" />
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { Monitor, RefreshRight } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import { ElMessage } from 'element-plus'
import {
  exportMonitoringReport,
  getHealthSampleCoverage,
  getHostResources,
  getMonitoringCollectionHealth,
  getMonitoringCollectionStatus,
  getMonitoringCollectionStatusSummary,
  getMonitoringDevice,
  getMonitoringDeviceRealtime,
  getMonitoringDeviceTrend,
  getMonitoringNetworkDevices,
  getMetricLatest,
  getMetricShadowCompare,
  getMetricRange,
  getMonitoringOverview,
  listMetricCatalog,
  recordHealthSample,
  recordHostResource,
} from '@/api/modules/netops'
import NetopsCollectionDiagnosticsDialog from '@/components/netops/NetopsCollectionDiagnosticsDialog.vue'
import NetopsMonitoringReportDialog from '@/components/netops/NetopsMonitoringReportDialog.vue'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.monitoring.manage'))

const loading = ref(false)
const overview = ref({
  health: {},
  interfaces: {},
  alerts: {},
  devices: [],
})
const search = ref('')
const healthFilter = ref('')
const availabilityFilter = ref('')

const networkDevices = ref({
  items: [],
  total: 0,
  page: 1,
  page_size: 30,
  pages: 0,
  site_options: [],
  status_counts: { online: 0, offline: 0 },
  scope_limited: false,
})
const networkLoading = ref(false)
const networkQuery = ref('')
const networkSite = ref('')
const networkStatus = ref('all')

const detailVisible = ref(false)
const detailLoading = ref(false)
const diagVisible = ref(false)
const diagDevice = ref({})
const reportVisible = ref(false)
const reportKeyword = ref('')
const detail = ref({ device: null, interfaces: [], trend: { series: [] } })
const metricOptions = ref([])
const metricKey = ref('cpu_usage_percent')
const metricHours = ref(6)
const metricProvider = ref('')
const metricLatest = ref(null)
const metricError = ref('')
const shadowCompare = ref(null)
const shadowCompareLoading = ref(false)
const shadowCompareError = ref('')
const metricChartRef = ref(null)
let metricChart = null

const trend = ref({ device: null, is_server: false, series: [], resolution: '' })
const trendHours = ref(24)
const trendResolution = ref('auto')
const trendInterface = ref('')
const trendLoading = ref(false)
const trendError = ref('')
const trendChartRef = ref(null)
let trendChart = null

const realtime = ref({ device: null, is_server: false, series: [], latest_interfaces: [], summary: {} })
const realtimeMinutes = ref(15)
const realtimeLoading = ref(false)
const realtimeError = ref('')
const realtimeChartRef = ref(null)
let realtimeChart = null

const realtimeTags = computed(() => {
  const data = realtime.value
  const device = data.device || {}
  const tags = []
  if (device.cpu_usage != null) tags.push({ label: 'CPU', value: `${Number(device.cpu_usage).toFixed(1)}%` })
  if (device.memory_usage != null) tags.push({ label: '内存', value: `${Number(device.memory_usage).toFixed(1)}%` })
  if (device.temp != null) tags.push({ label: '温度', value: `${Number(device.temp).toFixed(1)} ℃` })
  if (device.uptime_seconds != null) tags.push({ label: '运行时长', value: formatUptime(device.uptime_seconds) })
  if (device.fan_status) {
    tags.push({ label: '风扇', value: device.fan_status, type: device.fan_status === 'ok' ? 'success' : 'warning' })
  }
  if (device.psu_status) {
    tags.push({ label: '电源', value: device.psu_status, type: device.psu_status === 'failed' ? 'danger' : 'success' })
  }
  if (!data.is_server) {
    const summary = data.summary || {}
    tags.push({ label: 'UP 接口', value: summary.up_interfaces ?? 0 })
    tags.push({ label: '总入向', value: formatBps(summary.in_bps) })
    tags.push({ label: '总出向', value: formatBps(summary.out_bps) })
    tags.push({ label: '错包', value: summary.errors ?? 0 })
    tags.push({ label: '丢包', value: summary.drops ?? 0 })
  }
  return tags
})

const metricLatestText = computed(() => {
  const items = metricLatest.value?.items || []
  const first = items[0]?.data?.[0]
  if (!first || first.value == null) return '-'
  return `${Number(first.value).toFixed(2)}`
})

function metricLabel(key) {
  return {
    cpu_usage_percent: 'CPU 使用率 (%)',
    memory_usage_percent: '内存使用率 (%)',
    temperature_celsius: '温度 (°C)',
    interface_rx_bps: '接口入向速率 (bps)',
    interface_tx_bps: '接口出向速率 (bps)',
    in_bps: '接口入向速率 (bps)',
    out_bps: '接口出向速率 (bps)',
    bw_in_pct: '入向利用率 (%)',
    bw_out_pct: '出向利用率 (%)',
    interface_oper_status: '接口运行状态',
    interface_admin_status: '接口管理状态',
    device_uptime_seconds: '运行时长 (s)',
  }[key] || key
}

async function loadMetricCatalog() {
  try {
    const data = await listMetricCatalog()
    metricOptions.value = data?.metrics || []
    metricProvider.value = data?.provider || ''
  } catch {
    metricOptions.value = []
  }
}

async function loadMetric() {
  const deviceId = detail.value.device?.id
  if (!deviceId) return
  metricError.value = ''
  shadowCompare.value = null
  shadowCompareError.value = ''
  try {
    const [latest, range] = await Promise.all([
      getMetricLatest({ asset_id: deviceId, metric_keys: metricKey.value }),
      getMetricRange({
        asset_id: deviceId,
        metric_key: metricKey.value,
        hours: metricHours.value,
        step_seconds: 300,
      }),
    ])
    metricLatest.value = latest || null
    await nextTick()
    renderMetric(range)
  } catch (error) {
    metricLatest.value = null
    metricError.value = error?.response?.data?.detail || '当前指标后端不可用或暂无数据。'
    metricChart?.clear()
  }
}

async function loadShadowCompare() {
  const deviceId = detail.value.device?.id
  if (!deviceId) return
  shadowCompareLoading.value = true
  shadowCompareError.value = ''
  try {
    shadowCompare.value = await getMetricShadowCompare({
      asset_id: deviceId,
      metric_keys: metricKey.value,
    })
  } catch (error) {
    shadowCompare.value = null
    shadowCompareError.value = error?.response?.data?.detail || 'Shadow 对比暂不可用。'
  } finally {
    shadowCompareLoading.value = false
  }
}

function renderMetric(payload) {
  if (!metricChartRef.value) return
  if (!metricChart) metricChart = echarts.init(metricChartRef.value)
  const rows = payload?.data || []
  metricChart.setOption({
    tooltip: { trigger: 'axis' },
    grid: { left: 56, right: 24, top: 20, bottom: 32 },
    xAxis: {
      type: 'category',
      data: rows.map(item => formatTime(item.timestamp)),
      boundaryGap: false,
    },
    yAxis: { type: 'value' },
    series: [{
      name: metricLabel(metricKey.value),
      type: 'line',
      smooth: true,
      showSymbol: false,
      data: rows.map(item => item.value == null ? null : Number(item.value)),
    }],
  }, true)
}

function handleResize() {
  metricChart?.resize()
  realtimeChart?.resize()
  trendChart?.resize()
}

function serviceFlag(value) {
  if (value == null) return '-'
  return Number(value) === 1 ? '运行' : '停止'
}

function formatUptime(seconds) {
  const total = Number(seconds || 0)
  if (!total) return '-'
  const days = Math.floor(total / 86400)
  const hours = Math.floor((total % 86400) / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  if (days) return `${days} 天 ${hours} 小时`
  if (hours) return `${hours} 小时 ${minutes} 分`
  return `${minutes} 分`
}

function trendResolutionLabel(value) {
  return {
    '5s': '原始采样',
    '1m': '分钟聚合',
    '5m': '5 分钟聚合',
  }[value] || '自动分辨率'
}

async function loadTrend() {
  const deviceId = detail.value.device?.id
  if (!deviceId) return
  trendLoading.value = true
  trendError.value = ''
  try {
    const params = {
      range_hours: trendHours.value,
      resolution: trendResolution.value,
    }
    const name = trendInterface.value.trim()
    if (name) params.interface_name = name
    const data = await getMonitoringDeviceTrend(deviceId, params)
    trend.value = data || { device: null, is_server: false, series: [], resolution: '' }
    await nextTick()
    renderTrend(data)
  } catch (error) {
    trendError.value = error?.response?.data?.detail || '流量趋势暂不可用。'
    trend.value = { device: null, is_server: false, series: [], resolution: '' }
    trendChart?.clear()
  } finally {
    trendLoading.value = false
  }
}

function renderTrend(payload) {
  if (!trendChartRef.value) return
  if (!trendChart) trendChart = echarts.init(trendChartRef.value)
  const rows = payload?.series || []
  const isServer = Boolean(payload?.is_server)
  trendChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: isServer ? ['CPU %', '内存可用 MB'] : ['入向', '出向', '错包'], top: 0 },
    grid: { left: 56, right: 24, top: 32, bottom: 32 },
    xAxis: {
      type: 'category',
      data: rows.map(item => formatTime(item.ts_minute)),
      boundaryGap: false,
    },
    yAxis: { type: 'value' },
    series: isServer
      ? [
          {
            name: 'CPU %',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: rows.map(item => item.cpu_util == null ? null : Number(item.cpu_util)),
          },
          {
            name: '内存可用 MB',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: rows.map(item => item.mem_avail == null ? null : Number(item.mem_avail)),
          },
        ]
      : [
          {
            name: '入向',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: rows.map(item => item.total_in_bps == null ? null : Number(item.total_in_bps)),
          },
          {
            name: '出向',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: rows.map(item => item.total_out_bps == null ? null : Number(item.total_out_bps)),
          },
          {
            name: '错包',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: rows.map(item => item.total_errors == null ? null : Number(item.total_errors)),
          },
        ],
  }, true)
}

async function loadRealtime() {
  const deviceId = detail.value.device?.id
  if (!deviceId) return
  realtimeLoading.value = true
  realtimeError.value = ''
  try {
    const data = await getMonitoringDeviceRealtime(deviceId, {
      window_minutes: realtimeMinutes.value,
      limit: 600,
    })
    realtime.value = data || {}
    await nextTick()
    renderRealtime(data)
  } catch (error) {
    realtimeError.value = error?.response?.data?.detail || '实时数据暂不可用。'
    realtime.value = { device: null, is_server: false, series: [], latest_interfaces: [], summary: {} }
    realtimeChart?.clear()
  } finally {
    realtimeLoading.value = false
  }
}

function renderRealtime(payload) {
  if (!realtimeChartRef.value) return
  if (!realtimeChart) realtimeChart = echarts.init(realtimeChartRef.value)
  const rows = payload?.series || []
  const isServer = Boolean(payload?.is_server)
  realtimeChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: isServer ? ['CPU %', '磁盘 %'] : ['入向', '出向'], top: 0 },
    grid: { left: 56, right: 24, top: 32, bottom: 32 },
    xAxis: {
      type: 'category',
      data: rows.map(item => formatTime(item.ts)),
      boundaryGap: false,
    },
    yAxis: { type: 'value' },
    series: isServer
      ? [
          {
            name: 'CPU %',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: rows.map(item => item.cpu_util == null ? null : Number(item.cpu_util)),
          },
          {
            name: '磁盘 %',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: rows.map(item => item.disk_util == null ? null : Number(item.disk_util)),
          },
        ]
      : [
          {
            name: '入向',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: rows.map(item => item.in_bps == null ? null : Number(item.in_bps)),
          },
          {
            name: '出向',
            type: 'line',
            smooth: true,
            showSymbol: false,
            data: rows.map(item => item.out_bps == null ? null : Number(item.out_bps)),
          },
        ],
  }, true)
}


const healthSamples = ref({ latest_ts: null, samples_24h: 0, sample_interval_seconds: null })
const healthRecording = ref(false)
const exporting = ref(false)

const host = ref({ current: null, series: [], alerts: [], thresholds: {} })
const hostRange = ref(24)
const hostLoading = ref(false)
const hostRecording = ref(false)

const collectionHealth = ref({
  items: [], total: 0, page: 1, page_size: 20, summary: {}, collectors: [],
})
const collectionLoading = ref(false)
const collectionCollector = ref('')
const collectionStatus = ref('')
const collectionPage = ref(1)

const collectionSummaryTags = computed(() => {
  const byStatus = collectionHealth.value.summary?.by_status || {}
  return ['OK', 'STALE', 'FAILED', 'DISABLED', 'UNKNOWN'].map(status => ({
    status,
    label: collectionHealthLabel(status),
    type: collectionHealthTagType(status),
    count: Number(byStatus[status] || 0),
  }))
})

const collectionStatusOptions = ['success', 'stale', 'failed', 'no_neighbors', 'not_configured', 'unsupported', 'skipped', 'unknown']
const collectionStatusData = ref({
  items: [], total: 0, page: 1, page_size: 50, summary: {}, collectors: [], scope_limited: false,
})
const collectionStatusLoading = ref(false)
const collectionStatusCollector = ref('')
const collectionStatusFilter = ref('')
const collectionCircuit = ref('')
const collectionStatusKeyword = ref('')
const collectionStatusPage = ref(1)
const collectionStatusSummaryData = ref({ by_status: {}, sweeps: {}, queues: {} })

const collectionStatusTags = computed(() => {
  const byStatus = collectionStatusData.value.summary?.by_status || {}
  return ['success', 'stale', 'failed', 'unsupported', 'not_configured', 'unknown'].map(status => ({
    status,
    label: collectionStatusText(status),
    type: collectionStatusTagType(status),
    count: Number(byStatus[status] || 0),
  }))
})

const collectionQueueTags = computed(() => {
  const queues = collectionStatusSummaryData.value.queues || {}
  const sweeps = collectionStatusSummaryData.value.sweeps || {}
  const tags = []
  Object.entries(queues).forEach(([collector, counts]) => {
    const total = Number(counts?.total || 0)
    if (!total) return
    tags.push({ key: `queue-${collector}`, label: `${collector} 队列`, value: total })
  })
  Object.entries(sweeps).forEach(([collector, state]) => {
    const eligible = Number(state?.last_eligible || 0)
    if (!eligible) return
    tags.push({
      key: `sweep-${collector}`,
      label: `${collector} 扫描`,
      value: `${state?.last_successful || 0}/${eligible}`,
    })
  })
  return tags
})

const hostStatusSummary = computed(() => {
  const status = host.value.current?.status
  if (status === 'critical') {
    return host.value.current?.database_ok === false
      ? '数据库连通性检查失败，请立即检查数据库服务。'
      : '宿主机资源已超过严重阈值。'
  }
  return '宿主机资源已超过关注阈值。'
})

const filteredDevices = computed(() => {
  const keyword = search.value.trim().toLowerCase()
  return (overview.value.devices || []).filter((row) => {
    if (healthFilter.value && row.health_status !== healthFilter.value) return false
    if (availabilityFilter.value && row.availability_status !== availabilityFilter.value) return false
    if (!keyword) return true
    return [row.hostname, row.ip_address, row.platform, row.site]
      .some(value => String(value || '').toLowerCase().includes(keyword))
  })
})

function healthTagType(status) {
  return {
    healthy: 'success',
    warning: 'warning',
    critical: 'danger',
    unknown: 'info',
  }[status] || 'info'
}

function healthLabel(status) {
  return {
    healthy: '健康',
    warning: '关注',
    critical: '严重',
    unknown: '未知',
  }[status] || '未知'
}

function availabilityLabel(status) {
  return { online: '在线', offline: '离线', unknown: '未知' }[status] || '未知'
}

function deviceStatusLabel(status) {
  return { online: '在线', offline: '离线' }[status] || status || '未知'
}

function collectionLabel(status) {
  return {
    healthy: '正常',
    failed: '失败',
    partial_failed: '部分失败',
    stale: '过期',
    unconfigured: '未配置',
    unknown: '未知',
  }[status] || status || '未知'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function formatBps(value) {
  const number = Number(value || 0)
  if (number >= 1e9) return `${(number / 1e9).toFixed(2)} Gbps`
  if (number >= 1e6) return `${(number / 1e6).toFixed(2)} Mbps`
  if (number >= 1e3) return `${(number / 1e3).toFixed(2)} Kbps`
  return `${number.toFixed(0)} bps`
}

function formatPercent(value) {
  if (value === null || value === undefined || value === '') return '-'
  return `${Number(value).toFixed(1)}%`
}

function formatGigabytes(value) {
  if (value === null || value === undefined) return '-'
  return `${Number(value).toFixed(2)} GB`
}

function formatMegabytes(value) {
  if (value === null || value === undefined) return '-'
  return `${Number(value).toFixed(1)} MB`
}

function hostStatusTagType(status) {
  return { healthy: 'success', degraded: 'warning', critical: 'danger' }[status] || 'info'
}

function hostStatusLabel(status) {
  return { healthy: '正常', degraded: '关注', critical: '严重' }[status] || '未知'
}

function collectionHealthLabel(status) {
  return {
    OK: '正常',
    STALE: '过期',
    FAILED: '失败',
    DISABLED: '停用',
    UNKNOWN: '未知',
  }[status] || status || '未知'
}

function collectionHealthTagType(status) {
  return {
    OK: 'success',
    STALE: 'warning',
    FAILED: 'danger',
    DISABLED: 'info',
    UNKNOWN: 'info',
  }[status] || 'info'
}

function collectionStatusText(status) {
  return {
    success: '成功',
    stale: '过期',
    failed: '失败',
    no_neighbors: '无邻居',
    not_configured: '未配置',
    unsupported: '不支持',
    skipped: '跳过',
    unknown: '未知',
  }[status] || status || '未知'
}

function collectionStatusTagType(status) {
  return {
    success: 'success',
    stale: 'warning',
    failed: 'danger',
    no_neighbors: 'info',
    not_configured: 'info',
    unsupported: 'info',
    skipped: 'info',
    unknown: 'info',
  }[status] || 'info'
}

function collectionCircuitText(state) {
  return { closed: '正常', backoff: '退避', open: '熔断' }[state] || state || '未知'
}

function collectionCircuitTagType(state) {
  return { closed: 'success', backoff: 'warning', open: 'danger' }[state] || 'info'
}

function formatRatio(value) {
  if (value === null || value === undefined || value === '') return '-'
  const number = Number(value)
  if (!Number.isFinite(number)) return '-'
  return `${(number * 100).toFixed(1)}%`
}

function formatAge(seconds) {
  if (seconds === null || seconds === undefined) return '-'
  const value = Number(seconds)
  if (!Number.isFinite(value)) return '-'
  if (value < 60) return `${Math.round(value)} 秒前`
  if (value < 3600) return `${Math.round(value / 60)} 分钟前`
  if (value < 86400) return `${(value / 3600).toFixed(1)} 小时前`
  return `${(value / 86400).toFixed(1)} 天前`
}

function openReportPreview() {
  reportKeyword.value = search.value.trim()
  reportVisible.value = true
}

function openDiagnostics(device) {
  if (!device?.id) return
  diagDevice.value = device
  diagVisible.value = true
}

async function loadCollectionHealth() {
  collectionLoading.value = true
  try {
    const data = await getMonitoringCollectionHealth({
      collector_id: collectionCollector.value || undefined,
      status: collectionStatus.value || undefined,
      page: collectionPage.value,
      page_size: collectionHealth.value.page_size || 20,
    })
    collectionHealth.value = {
      items: Array.isArray(data?.items) ? data.items : [],
      total: Number(data?.total || 0),
      page: Number(data?.page || collectionPage.value),
      page_size: Number(data?.page_size || 20),
      summary: data?.summary || {},
      collectors: Array.isArray(data?.collectors) ? data.collectors : [],
    }
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '采集健康加载失败')
  } finally {
    collectionLoading.value = false
  }
}

function reloadCollectionHealth() {
  collectionPage.value = 1
  loadCollectionHealth()
}

function changeCollectionPage(page) {
  collectionPage.value = page
  loadCollectionHealth()
}

async function loadCollectionStatus() {
  collectionStatusLoading.value = true
  try {
    const data = await getMonitoringCollectionStatus({
      collector: collectionStatusCollector.value || undefined,
      status: collectionStatusFilter.value || undefined,
      circuit: collectionCircuit.value || undefined,
      q: collectionStatusKeyword.value.trim() || undefined,
      page: collectionStatusPage.value,
      page_size: collectionStatusData.value.page_size || 50,
    })
    collectionStatusData.value = {
      items: Array.isArray(data?.items) ? data.items : [],
      total: Number(data?.total || 0),
      page: Number(data?.page || collectionStatusPage.value),
      page_size: Number(data?.page_size || 50),
      summary: data?.summary || {},
      collectors: Array.isArray(data?.collectors) ? data.collectors : [],
      scope_limited: Boolean(data?.scope_limited),
    }
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '采集状态加载失败')
  } finally {
    collectionStatusLoading.value = false
  }
}

async function loadCollectionStatusSummary() {
  try {
    const data = await getMonitoringCollectionStatusSummary()
    collectionStatusSummaryData.value = {
      by_status: data?.by_status || {},
      sweeps: data?.sweeps || {},
      queues: data?.queues || {},
    }
  } catch {
    collectionStatusSummaryData.value = { by_status: {}, sweeps: {}, queues: {} }
  }
}

function reloadCollectionStatus() {
  collectionStatusPage.value = 1
  loadCollectionStatus()
}

function changeCollectionStatusPage(page) {
  collectionStatusPage.value = page
  loadCollectionStatus()
}

async function loadHealthSamples() {
  try {
    const data = await getHealthSampleCoverage()
    healthSamples.value = data || { latest_ts: null, samples_24h: 0, sample_interval_seconds: null }
  } catch (error) {
    healthSamples.value = { latest_ts: null, samples_24h: 0, sample_interval_seconds: null }
  }
}

async function recordHealthSampleNow() {
  healthRecording.value = true
  try {
    const data = await recordHealthSample()
    ElMessage.success(`已记录 ${data?.sample_count || 0} 台设备的健康快照`)
    await Promise.all([load(), loadHealthSamples()])
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '设备健康采样失败')
  } finally {
    healthRecording.value = false
  }
}

function downloadBlob(blob, filename) {
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  window.URL.revokeObjectURL(url)
}

async function exportReport(command) {
  const [reportType, format] = String(command || '').split(':')
  if (!reportType || !format) return
  exporting.value = true
  try {
    const params = { format }
    const keyword = search.value.trim()
    if (keyword) params.keyword = keyword
    if (reportType === 'devices' && availabilityFilter.value) {
      params.status = availabilityFilter.value
    }
    const blob = await exportMonitoringReport(reportType, params)
    const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, '')
    downloadBlob(blob, `netops-${reportType}-report-${stamp}.${format}`)
    ElMessage.success('监控报表已导出')
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '导出监控报表失败')
  } finally {
    exporting.value = false
  }
}

async function loadHostResources() {
  hostLoading.value = true
  try {
    const data = await getHostResources({ range_hours: hostRange.value })
    host.value = data || { current: null, series: [], alerts: [], thresholds: {} }
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '宿主机资源加载失败')
  } finally {
    hostLoading.value = false
  }
}

async function recordHostSample() {
  hostRecording.value = true
  try {
    await recordHostResource()
    ElMessage.success('已记录一条宿主机资源采样')
    await loadHostResources()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '宿主机资源采样失败')
  } finally {
    hostRecording.value = false
  }
}

async function load() {
  loading.value = true
  try {
    const data = await getMonitoringOverview()
    overview.value = data || {}
  } finally {
    loading.value = false
  }
}

async function loadNetworkDevices() {
  networkLoading.value = true
  try {
    const data = await getMonitoringNetworkDevices({
      page: networkDevices.value.page,
      page_size: networkDevices.value.page_size || 30,
      q: networkQuery.value.trim() || undefined,
      site_id: networkSite.value || undefined,
      status: networkStatus.value || 'all',
    })
    networkDevices.value = {
      items: Array.isArray(data?.items) ? data.items : [],
      total: Number(data?.total || 0),
      page: Number(data?.page || 1),
      page_size: Number(data?.page_size || 30),
      pages: Number(data?.pages || 0),
      site_options: Array.isArray(data?.site_options) ? data.site_options : [],
      status_counts: data?.status_counts || { online: 0, offline: 0 },
      scope_limited: Boolean(data?.scope_limited),
    }
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '网络设备清单加载失败')
  } finally {
    networkLoading.value = false
  }
}

function reloadNetworkDevices() {
  networkDevices.value.page = 1
  loadNetworkDevices()
}

function changeNetworkPage(page) {
  networkDevices.value.page = page
  loadNetworkDevices()
}

async function openDevice(row) {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = { device: row, interfaces: [], trend: { series: [] } }
  try {
    const data = await getMonitoringDevice(row.id)
    detail.value = data || detail.value
    realtime.value = { device: null, is_server: false, series: [], latest_interfaces: [], summary: {} }
    realtimeError.value = ''
    trend.value = { device: null, is_server: false, series: [], resolution: '' }
    trendError.value = ''
    trendInterface.value = ''
    await Promise.all([loadMetric(), loadRealtime(), loadTrend()])
  } finally {
    detailLoading.value = false
  }
}

onMounted(() => {
  load()
  loadNetworkDevices()
  loadHealthSamples()
  loadCollectionHealth()
  loadCollectionStatus()
  loadCollectionStatusSummary()
  loadHostResources()
  loadMetricCatalog()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  metricChart?.dispose()
  metricChart = null
  realtimeChart?.dispose()
  realtimeChart = null
  trendChart?.dispose()
  trendChart = null
})
</script>

<style scoped>
.netops-metric-canvas {
  width: 100%;
  height: 240px;
  margin-bottom: 8px;
}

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

.netops-score {
  margin-left: 8px;
  font-weight: 600;
}

.netops-alert-counts {
  display: inline-flex;
  gap: 10px;
  font-weight: 600;
}

.netops-alert-counts .is-critical { color: var(--el-color-danger); }
.netops-alert-counts .is-major { color: var(--el-color-warning); }
.netops-alert-counts .is-warning { color: var(--el-color-primary); }

.netops-detail-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.netops-reason-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.netops-reason {
  padding: 4px 10px;
  border-radius: 12px;
  background: var(--el-fill-color-light);
  font-size: 12px;
}

.netops-realtime-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}

.netops-drawer-title {
  margin: 18px 0 10px;
}

.netops-host-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.netops-host-metric {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 14px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 10px;
  background: var(--el-fill-color-blank);
}

.netops-host-metric.is-degraded {
  border-color: var(--el-color-warning-light-5);
}

.netops-host-metric.is-critical {
  border-color: var(--el-color-danger-light-5);
}

.netops-host-metric-label {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-host-metric-value {
  font-size: 22px;
  font-weight: 600;
}

.netops-host-metric-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-host-alert-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.netops-collection-status-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.netops-collection-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

@media (max-width: 1100px) {
  .netops-host-metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>