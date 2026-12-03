<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><LocationInformation /></el-icon></span>
          <h2>IPAM 地址管理</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ spaces.length }}</div>
        <div class="stat-label">地址空间</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ subnetTotal }}</div>
        <div class="stat-label">前缀</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ pageRegisteredIps }}</div>
        <div class="stat-label">当前页已登记 IP</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ pageUtilization }}%</div>
        <div class="stat-label">当前页平均利用率</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">前缀与地址</span>
          <span class="toolbar-desc">地址空间决定路由域；容器前缀只承载子前缀，叶子前缀才可分配主机地址。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.subnets" @click="loadSubnets">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" @click="openSpaceDialog()">新建地址空间</el-button>
          <el-button v-if="canManage" :disabled="!pendingSelection.length" @click="openBatchSpaceDialog">批量归位</el-button>
          <el-button v-if="canManage" :disabled="!subnetSelection.length" @click="openBatchTypeDialog">批量分类</el-button>
          <el-button v-if="canManage" type="danger" plain :disabled="!subnetSelection.length" @click="openBatchDeleteDialog">批量删除</el-button>
          <el-button @click="openImportDialog">接口前缀导入</el-button>
          <el-button v-if="canManage" type="primary" @click="openSubnetDialog()">新建前缀</el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.q" clearable placeholder="搜索前缀 / 名称 / 网关" style="width: 240px" @keyup.enter="applyFilters" />
          <el-select v-model="filters.site" clearable filterable placeholder="站点" style="width: 180px">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
          </el-select>
          <el-select v-model="filters.status" clearable placeholder="状态" style="width: 130px">
            <el-option label="启用" value="active" />
            <el-option label="容器" value="container" />
            <el-option label="保留" value="reserved" />
            <el-option label="停用" value="inactive" />
          </el-select>
          <el-select v-model="filters.family" clearable placeholder="地址族" style="width: 120px">
            <el-option label="IPv4" value="4" />
            <el-option label="IPv6" value="6" />
          </el-select>
          <el-select v-model="filters.classification" clearable placeholder="分类" style="width: 130px" @change="applyFilters">
            <el-option v-for="item in classificationOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-button type="primary" @click="applyFilters">查询</el-button>
        </div>
      </div>

      <div class="classification-strip">
        <span class="classification-strip-title">分类统计</span>
        <el-tag v-for="item in classificationStats" :key="item.key" size="small" :type="item.type">
          {{ item.label }} {{ item.value }}
        </el-tag>
        <span v-if="classification.scope_limited" class="netops-device-sub">仅统计当前账号可见前缀</span>
      </div>

      <el-table v-loading="loading.subnets" :data="subnets" row-key="id" stripe @row-click="openSubnetDrawer" @selection-change="onSubnetSelectionChange">
        <el-table-column v-if="canManage" type="selection" width="44" />
        <el-table-column label="前缀" min-width="220">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.prefix }}</span>
              <span class="netops-device-sub">{{ row.name || '未命名' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="地址空间" min-width="160">
          <template #default="{ row }">
            <span>{{ row.address_space_name || '-' }}</span>
            <span v-if="row.scope_status === 'scope_pending'" class="netops-tag-warning">待解析</span>
          </template>
        </el-table-column>
        <el-table-column label="VRF / VLAN" min-width="150">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span>{{ row.vrf_name || '全局' }}</span>
              <span class="netops-device-sub">VLAN {{ row.vlan_id || '-' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="站点" min-width="140">
          <template #default="{ row }">{{ row.site_name || row.site_code || '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="利用率" width="170">
          <template #default="{ row }">
            <el-progress :percentage="Math.min(100, Number(row.registered_utilization || 0))" :stroke-width="8" />
            <span class="netops-device-sub">{{ row.registered_ips || 0 }} / {{ row.total_ips || 0 }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openSubnetDrawer(row)">地址</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click.stop="openSpaceMoveDialog(row)">迁空间</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click.stop="openSubnetDialog(row)">编辑</el-button>
            <el-button v-if="canManage" link type="danger" size="small" @click.stop="removeSubnet(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无前缀" :image-size="80" /></template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination v-model:current-page="filters.page" v-model:page-size="filters.page_size" :total="subnetTotal" :page-sizes="[10, 20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadSubnets" @size-change="applyFilters" />
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">容量与利用率</span>
          <span class="toolbar-desc">按容量前缀汇总地址容量、已登记与有效占用；业务口径只统计已分类的业务网络类型，全量口径保留历史统计范围。</span>
        </div>
        <div class="workbench-card-actions">
          <el-radio-group v-model="utilizationScope" size="small" @change="loadUtilization">
            <el-radio-button label="all">全量</el-radio-button>
            <el-radio-button label="business">业务</el-radio-button>
          </el-radio-group>
          <el-button :loading="loading.utilization" @click="loadUtilization">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <div class="netops-hint-strip">
        <span class="netops-hint-dot"></span>
        容量只统计可分配的叶子前缀；容器前缀、无地址空间归属的前缀与非法网段计入「排除前缀」。统计范围随当前账号资源范围收敛。
      </div>

      <div class="utilization-summary-grid">
        <div class="utilization-summary-item">
          <span class="utilization-summary-label">容量前缀</span>
          <span class="utilization-summary-value">{{ summary.capacity_prefixes_count || 0 }}</span>
          <span class="netops-device-sub">排除 {{ summary.excluded_prefixes_count || 0 }}</span>
        </div>
        <div class="utilization-summary-item">
          <span class="utilization-summary-label">总容量</span>
          <span class="utilization-summary-value">{{ formatCount(summary.total_capacity) }}</span>
          <span class="netops-device-sub">{{ summary.total_subnets || 0 }} 个前缀 · {{ formatCount(summary.total_addresses) }} 条地址</span>
        </div>
        <div class="utilization-summary-item">
          <span class="utilization-summary-label">已登记</span>
          <span class="utilization-summary-value">{{ formatCount(summary.total_used) }}</span>
          <span class="netops-device-sub">登记率 {{ formatPercent(summary.registered_utilization) }}%</span>
        </div>
        <div class="utilization-summary-item utilization-summary-item--success">
          <span class="utilization-summary-label">可分配剩余</span>
          <span class="utilization-summary-value">{{ formatCount(summary.total_allocatable_free) }}</span>
          <span class="netops-device-sub">保留 {{ formatCount(summary.total_reserved) }}</span>
        </div>
        <div class="utilization-summary-item" :class="{ 'utilization-summary-item--warning': Number(analytics.overview.effective_utilization_rate || 0) >= 80 }">
          <span class="utilization-summary-label">有效利用率</span>
          <span class="utilization-summary-value">{{ formatPercent(analytics.overview.effective_utilization_rate) }}%</span>
          <span class="netops-device-sub">有效占用 {{ formatCount(analytics.overview.effective_used_ips) }}</span>
        </div>
      </div>

      <div class="utilization-grid">
        <div class="utilization-panel">
          <div class="utilization-panel-head">
            <span class="utilization-panel-title">分配趋势</span>
            <span class="netops-device-sub">{{ utilizationScopeLabel }}口径 · 最近 {{ analytics.forecast_trend.length }} 个分配日</span>
          </div>
          <div v-show="analytics.forecast_trend.length" ref="utilizationTrendRef" class="utilization-chart" />
          <el-empty v-if="!analytics.forecast_trend.length" description="暂无地址分配记录" :image-size="60" />
        </div>

        <div class="utilization-panel">
          <div class="utilization-panel-head">
            <span class="utilization-panel-title">高利用率前缀</span>
            <span class="netops-device-sub">按利用率倒序 Top 5</span>
          </div>
          <el-table :data="analytics.top_utilized_prefixes" size="small" stripe max-height="260">
            <el-table-column label="前缀" min-width="170">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.prefix }}</span>
                  <span class="netops-device-sub">{{ row.name || '未命名' }} · {{ networkTypeLabel(row.network_type) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="利用率" width="150">
              <template #default="{ row }">
                <el-progress :percentage="Math.min(100, Number(row.utilization || 0))" :stroke-width="8" />
                <span class="netops-device-sub">{{ formatCount(row.registered_ips) }} / {{ formatCount(row.total_ips) }}</span>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无容量前缀" :image-size="60" /></template>
          </el-table>
        </div>
      </div>

      <el-table :data="analytics.site_breakdown" size="small" stripe max-height="240" style="margin-top: 12px">
        <el-table-column prop="site" label="站点" min-width="180" />
        <el-table-column label="总地址" width="130">
          <template #default="{ row }">{{ formatCount(row.total_ips) }}</template>
        </el-table-column>
        <el-table-column label="已用" width="130">
          <template #default="{ row }">{{ formatCount(row.used_ips) }}</template>
        </el-table-column>
        <el-table-column label="利用率" width="200">
          <template #default="{ row }">
            <el-progress :percentage="Math.min(100, Number(row.utilization || 0))" :stroke-width="8" />
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无站点容量数据" :image-size="60" /></template>
      </el-table>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">范围完整性</span>
          <span class="toolbar-desc">审计地址、地址池与 VIP 的地址空间归属，以及尚未归属地址空间的历史前缀与重复网段；只读检查，不自动修复。</span>
        </div>
        <div class="workbench-card-actions">
          <el-tag v-if="integrity.summary.healthy" type="success" size="small">未发现不一致</el-tag>
          <el-tag v-else type="warning" size="small">存在待处理项</el-tag>
          <el-button :loading="loading.integrity" @click="loadIntegrity">
            <el-icon><RefreshRight /></el-icon>
            重新审计
          </el-button>
        </div>
      </div>

      <div class="integrity-stats">
        <div class="integrity-stat">
          <span class="integrity-stat-label">地址空间不一致</span>
          <span class="integrity-stat-value">{{ integrity.summary.prefix_ip_space_mismatch_count || 0 }}</span>
        </div>
        <div class="integrity-stat">
          <span class="integrity-stat-label">地址池空间不一致</span>
          <span class="integrity-stat-value">{{ integrity.summary.prefix_pool_space_mismatch_count || 0 }}</span>
        </div>
        <div class="integrity-stat">
          <span class="integrity-stat-label">VIP 空间不一致</span>
          <span class="integrity-stat-value">{{ integrity.summary.prefix_vip_space_mismatch_count || 0 }}</span>
        </div>
        <div class="integrity-stat">
          <span class="integrity-stat-label">未归属历史前缀</span>
          <span class="integrity-stat-value">{{ integrity.summary.unmapped_legacy_prefix_count || 0 }}</span>
        </div>
        <div class="integrity-stat">
          <span class="integrity-stat-label">重复历史网段</span>
          <span class="integrity-stat-value">{{ integrity.summary.duplicate_legacy_cidr_count || 0 }}</span>
        </div>
      </div>
      <div v-if="integrity.scope_limited" class="netops-hint-strip">
        <span class="netops-hint-dot"></span>
        仅审计当前账号可见前缀；明细单类最多展示 200 条。
      </div>

      <el-tabs v-model="integrityTab">
        <el-tab-pane label="地址不一致" name="ip">
          <el-table :data="integrity.ip_mismatches" size="small" stripe max-height="260">
            <el-table-column prop="address" label="地址" width="160" />
            <el-table-column prop="prefix" label="前缀" min-width="160" />
            <el-table-column prop="id" label="地址 ID" min-width="150" />
            <template #empty><el-empty description="地址空间归属一致" :image-size="60" /></template>
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="地址池不一致" name="pool">
          <el-table :data="integrity.pool_mismatches" size="small" stripe max-height="260">
            <el-table-column prop="name" label="地址池" min-width="180" />
            <el-table-column prop="prefix" label="前缀" min-width="160" />
            <el-table-column prop="id" label="地址池 ID" min-width="150" />
            <template #empty><el-empty description="地址池空间归属一致" :image-size="60" /></template>
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="VIP 不一致" name="vip">
          <el-table :data="integrity.vip_mismatches" size="small" stripe max-height="260">
            <el-table-column prop="address" label="VIP 地址" width="160" />
            <el-table-column prop="prefix" label="前缀" min-width="160" />
            <el-table-column prop="id" label="VIP ID" min-width="150" />
            <template #empty><el-empty description="VIP 空间归属一致" :image-size="60" /></template>
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="未归属历史前缀" name="unmapped">
          <el-table :data="integrity.unmapped_legacy_prefixes" size="small" stripe max-height="260">
            <el-table-column prop="prefix" label="前缀" min-width="180" />
            <el-table-column prop="name" label="名称" min-width="160" />
            <el-table-column prop="status" label="状态" width="100" />
            <el-table-column prop="id" label="前缀 ID" min-width="150" />
            <template #empty><el-empty description="没有未归属地址空间的历史前缀" :image-size="60" /></template>
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="重复历史网段" name="duplicate">
          <el-table :data="integrity.duplicate_legacy_cidrs" size="small" stripe max-height="260">
            <el-table-column prop="prefix" label="重复网段" min-width="180" />
            <el-table-column prop="count" label="次数" width="80" />
            <el-table-column label="前缀 ID" min-width="240">
              <template #default="{ row }">{{ (row.prefix_ids || []).join('、') || '-' }}</template>
            </el-table-column>
            <template #empty><el-empty description="没有重复的历史网段" :image-size="60" /></template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">地址池与 DHCP 租约</span>
          <span class="toolbar-desc">地址池归属前缀并限定可分配范围；DHCP 租约只登记到 external_dhcp 类型地址池。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.pools" @click="reloadPoolTab">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openPoolDialog()">新建地址池</el-button>
        </div>
      </div>

      <el-tabs v-model="poolTab" @tab-change="onPoolTabChange">
        <el-tab-pane label="地址池" name="pools">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="poolFilters.q" clearable placeholder="搜索名称 / 描述 / 前缀" style="width: 240px" @keyup.enter="applyPoolFilters" />
              <el-select v-model="poolFilters.status" clearable placeholder="状态" style="width: 130px">
                <el-option label="启用" value="active" />
                <el-option label="停用" value="inactive" />
                <el-option label="保留" value="reserved" />
                <el-option label="废弃" value="deprecated" />
              </el-select>
              <el-select v-model="poolFilters.prefix_id" clearable filterable placeholder="前缀" style="width: 200px">
                <el-option v-for="item in poolPrefixes" :key="item.id" :label="`${item.prefix} · ${item.name || '未命名'}`" :value="item.id" />
              </el-select>
              <el-button type="primary" @click="applyPoolFilters">查询</el-button>
            </div>
          </div>
          <el-table v-loading="loading.pools" :data="pools" row-key="id" stripe>
            <el-table-column label="地址池" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ row.description || '无描述' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="前缀 / 地址空间" min-width="190">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.prefix || row.prefix_id || '-' }}</span>
                  <span class="netops-device-sub">{{ row.address_space_name || row.address_space_id || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="范围" min-width="200">
              <template #default="{ row }">{{ row.start_ip || '-' }} — {{ row.end_ip || '-' }}</template>
            </el-table-column>
            <el-table-column label="管理方式" width="130">
              <template #default="{ row }">
                <el-tag size="small" type="info">{{ managementLabel(row.management_mode) }}</el-tag>
                <span v-if="row.policy_pending" class="netops-tag-warning">策略待确认</span>
              </template>
            </el-table-column>
            <el-table-column label="本地分配" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.allocation_allowed ? 'success' : 'warning'">{{ row.allocation_allowed ? '允许' : '禁止' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="利用率" width="160">
              <template #default="{ row }">
                <el-progress :percentage="Math.min(100, Number(row.utilization || 0))" :stroke-width="8" />
                <span class="netops-device-sub">{{ row.used_ips || 0 }} / {{ row.total_ips || 0 }}</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">{{ poolStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="130" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage" link type="primary" size="small" @click="openPoolDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removePool(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无地址池" :image-size="70" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="poolFilters.page" v-model:page-size="poolFilters.page_size" :total="poolTotal" :page-sizes="[10, 20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadPools" @size-change="applyPoolFilters" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="DHCP 租约" name="leases">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="leaseFilters.q" clearable placeholder="搜索地址 / MAC / 主机名" style="width: 240px" @keyup.enter="applyLeaseFilters" />
              <el-select v-model="leaseFilters.state" clearable placeholder="状态" style="width: 130px">
                <el-option v-for="item in leaseStates" :key="item" :label="leaseStateLabel(item)" :value="item" />
              </el-select>
              <el-button type="primary" @click="applyLeaseFilters">查询</el-button>
            </div>
            <div class="workbench-toolbar-right">
              <el-button v-if="canManage" type="primary" @click="openLeaseDialog()">登记租约</el-button>
            </div>
          </div>
          <el-table v-loading="loading.leases" :data="leases" row-key="id" stripe>
            <el-table-column prop="address" label="租约地址" width="150" />
            <el-table-column label="主机名 / MAC" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.hostname || '-' }}</span>
                  <span class="netops-device-sub">{{ row.mac_address || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="地址池" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.pool_name || '-' }}</span>
                  <span class="netops-device-sub">{{ row.pool_prefix || row.pool_id || '未关联' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="DHCP 服务器" min-width="150">
              <template #default="{ row }">{{ row.dhcp_server || '-' }}</template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="leaseTagType(row.effective_state || row.lease_state)">
                  {{ leaseStateLabel(row.effective_state || row.lease_state) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="租期" min-width="210">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.lease_start || '-' }}</span>
                  <span class="netops-device-sub">至 {{ row.lease_end || '未设置' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="130" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage" link type="primary" size="small" @click="openLeaseDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeLease(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无 DHCP 租约" :image-size="70" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="leaseFilters.page" v-model:page-size="leaseFilters.page_size" :total="leaseTotal" :page-sizes="[10, 20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadLeases" @size-change="applyLeaseFilters" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="地址冲突" name="conflicts">
          <div class="netops-drawer-toolbar">
            <span class="netops-device-sub">
              重复地址 {{ conflicts.ip_conflicts.length }} 项 · 重复 MAC {{ conflicts.mac_conflicts.length }} 项
              <template v-if="conflicts.scope_limited">（仅统计当前账号可见前缀）</template>
            </span>
            <div class="netops-drawer-toolbar-spacer" />
            <el-button :loading="loading.conflicts" @click="loadConflicts">重新检测</el-button>
          </div>
          <el-table :data="conflicts.ip_conflicts" size="small" stripe max-height="280">
            <el-table-column prop="address" label="重复 IP" width="160" />
            <el-table-column prop="address_space_id" label="地址空间" min-width="150" />
            <el-table-column prop="subnets" label="涉及前缀" min-width="240" />
            <el-table-column prop="count" label="次数" width="80" />
            <template #empty><el-empty description="未发现重复 IP" :image-size="60" /></template>
          </el-table>
          <el-table :data="conflicts.mac_conflicts" size="small" stripe max-height="280" style="margin-top: 12px">
            <el-table-column prop="mac_address" label="重复 MAC" width="180" />
            <el-table-column prop="address_space_id" label="地址空间" min-width="150" />
            <el-table-column prop="addresses" label="涉及地址" min-width="220" />
            <el-table-column prop="subnets" label="涉及前缀" min-width="200" />
            <el-table-column prop="count" label="次数" width="80" />
            <template #empty><el-empty description="未发现重复 MAC" :image-size="60" /></template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">IPAM 目录</span>
          <span class="toolbar-desc">VLAN 分组限定 VID 范围与站点；路由目标按 ASN:nn 绑定 VRF 导入/导出；RIR、聚合与 ASN 维护地址归属与自治域。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.native" @click="reloadNative"><el-icon><RefreshRight /></el-icon>刷新</el-button>
        </div>
      </div>

      <el-tabs v-model="nativeTab" @tab-change="onNativeTabChange">
        <el-tab-pane label="VLAN 分组" name="vlan-groups">
          <div class="netops-drawer-toolbar">
            <span class="netops-device-sub">共 {{ nativeData.vlanGroups.total }} 个分组</span>
            <div class="netops-drawer-toolbar-spacer" />
            <el-button v-if="canManage" type="primary" size="small" @click="openVlanGroupDialog">新建分组</el-button>
          </div>
          <el-table :data="nativeData.vlanGroups.items" size="small" stripe max-height="320">
            <el-table-column prop="name" label="名称" min-width="160" />
            <el-table-column label="范围" width="180">
              <template #default="{ row }">{{ row.scope_type === 'site' ? `站点 ${row.scope_id}` : '全局' }}</template>
            </el-table-column>
            <el-table-column label="VID 范围" width="130">
              <template #default="{ row }">{{ row.min_vid }} - {{ row.max_vid }}</template>
            </el-table-column>
            <el-table-column prop="vlan_count" label="VLAN 数" width="90" />
            <el-table-column prop="description" label="描述" min-width="180" show-overflow-tooltip />
            <el-table-column v-if="canManage" label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button link type="danger" size="small" @click="removeVlanGroup(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无 VLAN 分组" :image-size="60" /></template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="路由目标" name="route-targets">
          <div class="netops-drawer-toolbar">
            <span class="netops-device-sub">共 {{ nativeData.routeTargets.total }} 个路由目标</span>
            <div class="netops-drawer-toolbar-spacer" />
            <el-button v-if="canManage" type="primary" size="small" @click="openRouteTargetDialog">新建路由目标</el-button>
          </div>
          <el-table :data="nativeData.routeTargets.items" size="small" stripe max-height="260">
            <el-table-column prop="name" label="路由目标" width="180" />
            <el-table-column prop="description" label="描述" min-width="200" show-overflow-tooltip />
            <el-table-column v-if="canManage" label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button link type="danger" size="small" @click="removeRouteTarget(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无路由目标" :image-size="60" /></template>
          </el-table>

          <div class="netops-drawer-toolbar" style="margin-top: 16px">
            <span class="netops-device-sub">VRF 路由目标绑定</span>
            <div class="netops-drawer-toolbar-spacer" />
            <el-select v-model="vrfTargetForm.vrf_id" filterable clearable placeholder="选择 VRF" style="width: 220px" @change="loadVrfTargets">
              <el-option v-for="item in vrfs" :key="item.id" :label="item.vrf_name || item.id" :value="item.id" />
            </el-select>
            <el-button v-if="canManage" :disabled="!vrfTargetForm.vrf_id" :loading="vrfTargetForm.saving" @click="saveVrfTargets">保存绑定</el-button>
          </div>
          <div v-if="vrfTargetForm.vrf_id" class="netops-vrf-targets">
            <div class="netops-vrf-targets-col">
              <div class="netops-device-sub">导入目标</div>
              <el-select v-model="vrfTargetForm.import_target_ids" multiple filterable placeholder="选择路由目标" style="width: 100%" :disabled="!canManage">
                <el-option v-for="item in nativeData.routeTargets.items" :key="item.id" :label="item.name" :value="item.id" />
              </el-select>
            </div>
            <div class="netops-vrf-targets-col">
              <div class="netops-device-sub">导出目标</div>
              <el-select v-model="vrfTargetForm.export_target_ids" multiple filterable placeholder="选择路由目标" style="width: 100%" :disabled="!canManage">
                <el-option v-for="item in nativeData.routeTargets.items" :key="item.id" :label="item.name" :value="item.id" />
              </el-select>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane label="RIR / 聚合 / ASN" name="registry">
          <div class="netops-drawer-toolbar">
            <span class="netops-device-sub">RIR {{ nativeData.rirs.total }} · 聚合 {{ nativeData.aggregates.total }} · ASN {{ nativeData.asns.total }}</span>
            <div class="netops-drawer-toolbar-spacer" />
            <template v-if="canManage">
              <el-button size="small" @click="openRirDialog">新建 RIR</el-button>
              <el-button size="small" @click="openAggregateDialog">新建聚合</el-button>
              <el-button size="small" @click="openAsnDialog">新建 ASN</el-button>
            </template>
          </div>
          <el-table :data="nativeData.rirs.items" size="small" stripe max-height="220">
            <el-table-column prop="name" label="RIR" min-width="160" />
            <el-table-column label="类型" width="110">
              <template #default="{ row }">{{ row.is_private ? '私有' : '公有' }}</template>
            </el-table-column>
            <el-table-column prop="aggregate_count" label="聚合数" width="90" />
            <el-table-column prop="asn_count" label="ASN 数" width="90" />
            <el-table-column v-if="canManage" label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button link type="danger" size="small" @click="removeRir(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无 RIR" :image-size="60" /></template>
          </el-table>
          <el-table :data="nativeData.aggregates.items" size="small" stripe max-height="220" style="margin-top: 12px">
            <el-table-column prop="prefix" label="聚合前缀" width="200" />
            <el-table-column prop="rir_name" label="RIR" min-width="140" />
            <el-table-column prop="child_prefix_count" label="子前缀" width="90" />
            <el-table-column prop="description" label="描述" min-width="180" show-overflow-tooltip />
            <el-table-column v-if="canManage" label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button link type="danger" size="small" @click="removeAggregate(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无聚合" :image-size="60" /></template>
          </el-table>
          <el-table :data="nativeData.asns.items" size="small" stripe max-height="220" style="margin-top: 12px">
            <el-table-column prop="asn" label="ASN" width="140" />
            <el-table-column prop="rir_name" label="RIR" min-width="140" />
            <el-table-column label="站点" min-width="140">
              <template #default="{ row }">{{ row.site_name || row.site_id || '-' }}</template>
            </el-table-column>
            <el-table-column prop="description" label="描述" min-width="180" show-overflow-tooltip />
            <el-table-column v-if="canManage" label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button link type="danger" size="small" @click="removeAsn(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无 ASN" :image-size="60" /></template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">事件增量刷新</span>
          <span class="toolbar-desc">syslog / SNMP Trap 事件按设备触发定向失效与增量刷新；同一设备同类事件在去抖窗口内只生效一次。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.events" @click="loadEvents"><el-icon><RefreshRight /></el-icon>刷新</el-button>
        </div>
      </div>

      <div class="netops-hint-strip">
        <span class="netops-hint-dot"></span>
        配置变更会失效前缀索引并排队接口刷新；链路变化、LLDP 变化与设备重启会排队拓扑刷新。此处用于人工补投或联调，设备需在当前账号资源范围内。
      </div>

      <div v-if="canManage" class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-select v-model="eventForm.event_type" style="width: 170px">
            <el-option label="自动识别" value="auto" />
            <el-option label="配置变更" value="config_change" />
            <el-option label="链路状态变化" value="link_state_change" />
            <el-option label="LLDP 邻居变化" value="lldp_change" />
            <el-option label="设备重启" value="device_reboot" />
          </el-select>
          <el-select
            v-model="eventForm.device_id"
            filterable
            remote
            reserve-keyword
            clearable
            :remote-method="searchEventDevices"
            :loading="eventDeviceLoading"
            placeholder="搜索主机名 / IP 选择设备"
            style="width: 260px"
          >
            <el-option
              v-for="device in eventDevices"
              :key="device.id"
              :label="`${device.hostname || device.id}（${device.ip_address || '-'}）`"
              :value="device.id"
            />
          </el-select>
          <el-input v-model="eventForm.raw_message" clearable placeholder="原始日志（自动识别时必填）" style="width: 300px" />
          <el-input-number v-model="eventForm.debounce_seconds" :min="0" :max="300" :step="5" controls-position="right" style="width: 130px" />
          <span class="netops-device-sub">秒</span>
          <el-button type="primary" :loading="eventSubmitting" @click="submitEvent">注入事件</el-button>
        </div>
      </div>

      <div v-if="eventResult" class="event-result-strip" :class="{ 'event-result-strip--muted': !eventResult.accepted || eventResult.debounced }">
        <el-tag size="small" :type="eventResult.accepted && !eventResult.debounced ? 'success' : 'info'">
          {{ eventResult.accepted ? (eventResult.debounced ? '去抖跳过' : '已生效') : '未生效' }}
        </el-tag>
        <span>{{ eventResult.event_type_label || '-' }}</span>
        <span v-if="eventResult.device?.hostname" class="netops-device-sub">{{ eventResult.device.hostname }}</span>
        <span v-if="eventResult.action_labels?.length" class="netops-device-sub">{{ eventResult.action_labels.join('、') }}</span>
        <span v-else-if="eventResult.reason" class="netops-device-sub">{{ eventResult.reason }}</span>
      </div>

      <el-table v-loading="loading.events" :data="eventData.items" size="small" stripe max-height="320">
        <el-table-column prop="created_at" label="时间" width="180" />
        <el-table-column label="设备" min-width="180">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.device_name || row.device_id || '-' }}</span>
              <span class="netops-device-sub">{{ row.device_id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="event_type_label" label="事件类型" width="140" />
        <el-table-column label="触发动作" min-width="280">
          <template #default="{ row }">{{ (row.action_labels || []).join('、') || '-' }}</template>
        </el-table-column>
        <el-table-column prop="actor" label="操作人" width="140" />
        <template #empty><el-empty description="暂无事件触发记录" :image-size="60" /></template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="eventFilters.page"
          v-model:page-size="eventFilters.page_size"
          :total="eventData.total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="loadEvents"
          @size-change="onEventSizeChange"
        />
      </div>
    </div>

    <el-dialog v-model="nativeDialogs.vlanGroup.visible" title="新建 VLAN 分组" width="520px">
      <el-form label-width="100px">
        <el-form-item label="名称"><el-input v-model="nativeDialogs.vlanGroup.form.name" maxlength="120" /></el-form-item>
        <el-form-item label="范围">
          <el-select v-model="nativeDialogs.vlanGroup.form.scope_type" style="width: 100%">
            <el-option label="全局" value="" />
            <el-option label="站点" value="site" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="nativeDialogs.vlanGroup.form.scope_type === 'site'" label="站点">
          <el-select v-model="nativeDialogs.vlanGroup.form.scope_id" filterable style="width: 100%">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="VID 范围">
          <el-input-number v-model="nativeDialogs.vlanGroup.form.min_vid" :min="1" :max="4094" />
          <span style="margin: 0 8px">-</span>
          <el-input-number v-model="nativeDialogs.vlanGroup.form.max_vid" :min="1" :max="4094" />
        </el-form-item>
        <el-form-item label="描述"><el-input v-model="nativeDialogs.vlanGroup.form.description" type="textarea" :rows="2" maxlength="500" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="nativeDialogs.vlanGroup.visible = false">取消</el-button>
        <el-button type="primary" :loading="nativeDialogs.vlanGroup.saving" @click="saveVlanGroup">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="nativeDialogs.routeTarget.visible" title="新建路由目标" width="480px">
      <el-form label-width="100px">
        <el-form-item label="路由目标"><el-input v-model="nativeDialogs.routeTarget.form.name" placeholder="如 65001:100" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="nativeDialogs.routeTarget.form.description" type="textarea" :rows="2" maxlength="500" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="nativeDialogs.routeTarget.visible = false">取消</el-button>
        <el-button type="primary" :loading="nativeDialogs.routeTarget.saving" @click="saveRouteTarget">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="nativeDialogs.rir.visible" title="新建 RIR" width="480px">
      <el-form label-width="100px">
        <el-form-item label="名称"><el-input v-model="nativeDialogs.rir.form.name" maxlength="120" /></el-form-item>
        <el-form-item label="私有地址"><el-switch v-model="nativeDialogs.rir.form.is_private" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="nativeDialogs.rir.form.description" type="textarea" :rows="2" maxlength="500" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="nativeDialogs.rir.visible = false">取消</el-button>
        <el-button type="primary" :loading="nativeDialogs.rir.saving" @click="saveRir">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="nativeDialogs.aggregate.visible" title="新建聚合" width="500px">
      <el-form label-width="100px">
        <el-form-item label="前缀"><el-input v-model="nativeDialogs.aggregate.form.prefix" placeholder="如 192.0.2.0/24" /></el-form-item>
        <el-form-item label="RIR">
          <el-select v-model="nativeDialogs.aggregate.form.rir_id" filterable style="width: 100%">
            <el-option v-for="item in nativeData.rirs.items" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="登记日期"><el-input v-model="nativeDialogs.aggregate.form.date_added" placeholder="YYYY-MM-DD" maxlength="32" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="nativeDialogs.aggregate.form.description" type="textarea" :rows="2" maxlength="500" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="nativeDialogs.aggregate.visible = false">取消</el-button>
        <el-button type="primary" :loading="nativeDialogs.aggregate.saving" @click="saveAggregate">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="nativeDialogs.asn.visible" title="新建 ASN" width="500px">
      <el-form label-width="100px">
        <el-form-item label="ASN"><el-input-number v-model="nativeDialogs.asn.form.asn" :min="1" :max="4294967295" /></el-form-item>
        <el-form-item label="RIR">
          <el-select v-model="nativeDialogs.asn.form.rir_id" filterable style="width: 100%">
            <el-option v-for="item in nativeData.rirs.items" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="站点">
          <el-select v-model="nativeDialogs.asn.form.site_id" filterable clearable style="width: 100%">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述"><el-input v-model="nativeDialogs.asn.form.description" type="textarea" :rows="2" maxlength="500" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="nativeDialogs.asn.visible = false">取消</el-button>
        <el-button type="primary" :loading="nativeDialogs.asn.saving" @click="saveAsn">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="poolDialog.visible" :title="poolDialog.id ? '编辑地址池' : '新建地址池'" width="620px">
      <el-form label-width="110px">
        <el-form-item label="名称"><el-input v-model="poolDialog.form.name" maxlength="120" /></el-form-item>
        <el-form-item label="前缀">
          <el-select v-model="poolDialog.form.prefix_id" filterable style="width: 100%">
            <el-option v-for="item in poolPrefixes" :key="item.id" :label="`${item.prefix} · ${item.name || '未命名'}`" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="起始地址"><el-input v-model="poolDialog.form.start_ip" placeholder="如 192.0.2.10" /></el-form-item>
        <el-form-item label="结束地址"><el-input v-model="poolDialog.form.end_ip" placeholder="如 192.0.2.200" /></el-form-item>
        <el-form-item label="管理方式">
          <el-select v-model="poolDialog.form.management_mode" style="width: 100%" @change="onManagementModeChange">
            <el-option v-for="item in managementModes" :key="item" :label="managementLabel(item)" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="本地分配">
          <el-switch v-model="poolDialog.form.allocation_allowed" :disabled="poolDialog.form.management_mode !== 'local_static'" />
          <span class="netops-device-sub">仅 local_static 地址池允许本地分配</span>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="poolDialog.form.status" style="width: 100%">
            <el-option v-for="item in poolStatuses" :key="item" :label="poolStatusLabel(item)" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述"><el-input v-model="poolDialog.form.description" type="textarea" :rows="2" maxlength="500" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="poolDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="poolDialog.saving" @click="savePool">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="leaseDialog.visible" :title="leaseDialog.id ? '编辑 DHCP 租约' : '登记 DHCP 租约'" width="620px">
      <el-form label-width="110px">
        <el-form-item label="租约地址"><el-input v-model="leaseDialog.form.address" placeholder="如 192.0.2.30" /></el-form-item>
        <el-form-item label="MAC 地址"><el-input v-model="leaseDialog.form.mac_address" placeholder="aa:bb:cc:dd:ee:ff" /></el-form-item>
        <el-form-item label="主机名"><el-input v-model="leaseDialog.form.hostname" maxlength="200" /></el-form-item>
        <el-form-item label="地址池">
          <el-select v-model="leaseDialog.form.pool_id" clearable filterable style="width: 100%">
            <el-option v-for="item in dhcpPools" :key="item.id" :label="`${item.name} · ${item.prefix || ''}`" :value="item.id" />
          </el-select>
          <span class="netops-device-sub">只能选择 external_dhcp 类型且已启用的地址池</span>
        </el-form-item>
        <el-form-item label="DHCP 服务器"><el-input v-model="leaseDialog.form.dhcp_server" maxlength="200" /></el-form-item>
        <el-form-item label="外部标识"><el-input v-model="leaseDialog.form.external_id" maxlength="200" placeholder="DHCP 系统内的租约 ID，可选" /></el-form-item>
        <el-form-item label="状态">
          <el-select v-model="leaseDialog.form.lease_state" style="width: 100%">
            <el-option v-for="item in leaseStates" :key="item" :label="leaseStateLabel(item)" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="开始时间"><el-input v-model="leaseDialog.form.lease_start" placeholder="ISO 时间，可选" /></el-form-item>
        <el-form-item label="结束时间"><el-input v-model="leaseDialog.form.lease_end" placeholder="ISO 时间，可选" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="leaseDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="leaseDialog.saving" @click="saveLease">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="subnetDrawer.visible" :title="`前缀地址 · ${subnetDrawer.subnet?.prefix || ''}`" size="65%">
      <div v-loading="subnetDrawer.loading">
        <el-descriptions v-if="subnetDrawer.subnet" :column="3" border size="small">
          <el-descriptions-item label="地址空间">{{ subnetDrawer.subnet.address_space_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="VRF">{{ subnetDrawer.subnet.vrf_name || '全局' }}</el-descriptions-item>
          <el-descriptions-item label="站点">{{ subnetDrawer.subnet.site_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="网关">{{ subnetDrawer.subnet.gateway || '-' }}</el-descriptions-item>
          <el-descriptions-item label="网络类型">{{ subnetDrawer.subnet.network_type || '-' }}</el-descriptions-item>
          <el-descriptions-item label="容量">{{ subnetDrawer.subnet.registered_ips || 0 }} / {{ subnetDrawer.subnet.total_ips || 0 }}</el-descriptions-item>
        </el-descriptions>

        <div class="netops-drawer-toolbar">
          <el-input v-model="addressFilters.q" clearable placeholder="搜索 IP / 主机名 / MAC" style="width: 240px" @keyup.enter="loadAddresses" />
          <el-select v-model="addressFilters.status" clearable placeholder="状态" style="width: 130px">
            <el-option label="在用" value="active" />
            <el-option label="已分配" value="allocated" />
            <el-option label="已释放" value="released" />
            <el-option label="保留" value="reserved" />
          </el-select>
          <el-button @click="loadAddresses">查询</el-button>
          <el-button @click="openGatewayDialog">网关候选</el-button>
          <el-button @click="openAdviceDialog">可用建议</el-button>
          <el-button @click="openDeletePreview">删除预检</el-button>
          <div class="netops-drawer-toolbar-spacer" />
          <el-button v-if="canManage" @click="openAllocateDialog">自动分配</el-button>
          <el-button v-if="canManage" type="primary" @click="openAddressDialog">登记地址</el-button>
        </div>

        <el-table v-loading="subnetDrawer.addressesLoading" :data="subnetDrawer.addresses" size="small" stripe>
          <el-table-column prop="address" label="IP 地址" width="150" />
          <el-table-column label="主机名 / MAC" min-width="180">
            <template #default="{ row }">
              <div class="netops-device-cell">
                <span>{{ row.hostname || '-' }}</span>
                <span class="netops-device-sub">{{ row.mac_address || '-' }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="设备 / 接口" min-width="180">
            <template #default="{ row }">
              <div class="netops-device-cell">
                <span>{{ row.hostname && row.device_id ? row.device_id : (row.device_id || '-') }}</span>
                <span class="netops-device-sub">{{ row.interface_name || '-' }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="row.status === 'released' ? 'info' : 'success'">{{ row.status || '-' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="purpose" label="用途" width="120" />
          <el-table-column label="操作" width="140" fixed="right">
            <template #default="{ row }">
              <el-button v-if="canManage && row.status !== 'released'" link type="warning" size="small" @click="releaseAddress(row)">释放</el-button>
              <el-button v-if="canManage" link type="danger" size="small" @click="removeAddress(row)">删除</el-button>
            </template>
          </el-table-column>
          <template #empty><el-empty description="该前缀下暂无地址" :image-size="70" /></template>
        </el-table>
        <div class="netops-pagination">
          <el-pagination v-model:current-page="addressFilters.page" v-model:page-size="addressFilters.page_size" :total="subnetDrawer.addressTotal" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadAddresses" @size-change="loadAddresses" />
        </div>
      </div>
    </el-drawer>

    <el-dialog v-model="spaceDialog.visible" title="新建地址空间" width="520px">
      <el-form label-width="100px">
        <el-form-item label="名称"><el-input v-model="spaceDialog.form.name" /></el-form-item>
        <el-form-item label="类型">
          <el-select v-model="spaceDialog.form.kind" style="width: 100%" @change="onSpaceKindChange">
            <el-option label="全局地址空间" value="global" />
            <el-option label="VRF 地址空间" value="vrf" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="spaceDialog.form.kind === 'vrf'" label="VRF">
          <el-select v-model="spaceDialog.form.vrf_id" filterable style="width: 100%">
            <el-option v-for="item in vrfs" :key="item.id" :label="item.vrf_name" :value="item.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="spaceDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="spaceDialog.saving" @click="saveSpace">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="subnetDialog.visible" :title="subnetDialog.id ? '编辑前缀' : '新建前缀'" width="600px">
      <el-form label-width="110px">
        <el-form-item label="前缀（CIDR）"><el-input v-model="subnetDialog.form.prefix" placeholder="如 10.20.0.0/24" /></el-form-item>
        <el-form-item label="地址空间">
          <el-select v-model="subnetDialog.form.address_space_id" filterable style="width: 100%">
            <el-option v-for="item in spaces" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="名称"><el-input v-model="subnetDialog.form.name" /></el-form-item>
        <el-form-item label="站点">
          <el-select v-model="subnetDialog.form.site_id" clearable filterable style="width: 100%">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="网关"><el-input v-model="subnetDialog.form.gateway" /></el-form-item>
        <el-form-item label="网络类型">
          <el-select v-model="subnetDialog.form.network_type" filterable allow-create style="width: 100%">
            <el-option v-for="item in networkTypes" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="subnetDialog.form.status" style="width: 100%">
            <el-option label="启用" value="active" />
            <el-option label="容器" value="container" />
            <el-option label="保留" value="reserved" />
            <el-option label="停用" value="inactive" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述"><el-input v-model="subnetDialog.form.description" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="subnetDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="subnetDialog.saving" @click="saveSubnet">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="addressDialog.visible" title="登记 IP 地址" width="560px">
      <el-form label-width="100px">
        <el-form-item label="IP 地址"><el-input v-model="addressDialog.form.address" placeholder="如 10.20.0.15" /></el-form-item>
        <el-form-item label="主机名"><el-input v-model="addressDialog.form.hostname" /></el-form-item>
        <el-form-item label="MAC"><el-input v-model="addressDialog.form.mac_address" /></el-form-item>
        <el-form-item label="设备类型"><el-input v-model="addressDialog.form.device_type" /></el-form-item>
        <el-form-item label="用途"><el-input v-model="addressDialog.form.purpose" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="addressDialog.form.description" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addressDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="addressDialog.saving" @click="saveAddress">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="allocateDialog.visible" title="自动分配地址" width="520px">
      <el-form label-width="100px">
        <el-form-item label="主机名"><el-input v-model="allocateDialog.form.hostname" /></el-form-item>
        <el-form-item label="设备类型"><el-input v-model="allocateDialog.form.device_type" /></el-form-item>
        <el-form-item label="用途"><el-input v-model="allocateDialog.form.purpose" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="allocateDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="allocateDialog.saving" @click="allocateAddress">分配</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="adviceDialog.visible" title="可用地址与子前缀建议" width="560px">
      <el-form label-width="110px">
        <el-form-item label="地址池">
          <el-select v-model="adviceDialog.poolId" clearable filterable placeholder="不限定地址池" style="width: 100%">
            <el-option
              v-for="item in prefixPools"
              :key="item.id"
              :label="`${item.name} · ${item.start_ip || '-'} — ${item.end_ip || '-'}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="子前缀长度">
          <el-input-number v-model="adviceDialog.prefixLen" :min="1" :max="128" :step="1" controls-position="right" />
        </el-form-item>
      </el-form>
      <div class="netops-drawer-toolbar">
        <el-button :loading="adviceDialog.loading" @click="loadAddressAdvice">查询可用地址</el-button>
        <el-button :loading="adviceDialog.loading" @click="loadPrefixAdvice">查询可用子前缀</el-button>
      </div>
      <el-descriptions v-if="adviceDialog.ipResult" :column="1" border size="small" class="netops-space-table">
        <el-descriptions-item label="下一个可用地址">{{ adviceDialog.ipResult.next_available_ip || '无可用地址' }}</el-descriptions-item>
        <el-descriptions-item label="待复核发现">{{ adviceDialog.ipResult.pending_discovery_count || 0 }} 条</el-descriptions-item>
      </el-descriptions>
      <el-descriptions v-if="adviceDialog.prefixResult" :column="1" border size="small" class="netops-space-table">
        <el-descriptions-item label="可用子前缀">{{ adviceDialog.prefixResult.next_available_prefix || '无可用子前缀' }}</el-descriptions-item>
        <el-descriptions-item label="父前缀">{{ adviceDialog.prefixResult.parent_prefix }} · /{{ adviceDialog.prefixResult.prefix_len }}</el-descriptions-item>
        <el-descriptions-item v-if="adviceDialog.prefixResult.reason" label="说明">{{ adviceDialog.prefixResult.reason }}</el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button @click="adviceDialog.visible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="deletePreviewDialog.visible" title="删除预检" width="560px">
      <div v-loading="deletePreviewDialog.loading">
        <el-alert
          v-if="deletePreviewDialog.result"
          :title="deletePreviewDialog.result.can_delete ? '该前缀可以删除' : '该前缀仍被引用，暂不可删除'"
          :type="deletePreviewDialog.result.can_delete ? 'success' : 'warning'"
          :closable="false"
          show-icon
        />
        <el-descriptions v-if="deletePreviewDialog.result" :column="2" border size="small" class="netops-space-table">
          <el-descriptions-item label="前缀">{{ deletePreviewDialog.result.prefix }}</el-descriptions-item>
          <el-descriptions-item label="修订号">{{ deletePreviewDialog.result.revision }}</el-descriptions-item>
          <el-descriptions-item label="在用地址">{{ deletePreviewDialog.result.active_ip_count }}</el-descriptions-item>
          <el-descriptions-item label="已释放地址">{{ deletePreviewDialog.result.released_ip_count }}</el-descriptions-item>
          <el-descriptions-item label="地址池">{{ deletePreviewDialog.result.pool_count }}</el-descriptions-item>
          <el-descriptions-item label="VIP">{{ deletePreviewDialog.result.vip_count }}</el-descriptions-item>
          <el-descriptions-item label="DHCP 租约">{{ deletePreviewDialog.result.lease_count }}</el-descriptions-item>
          <el-descriptions-item label="子前缀">{{ deletePreviewDialog.result.child_prefix_count }}</el-descriptions-item>
        </el-descriptions>
        <ul v-if="deletePreviewDialog.result?.blockers?.length" class="integrity-blockers">
          <li v-for="item in deletePreviewDialog.result.blockers" :key="item">{{ item }}</li>
        </ul>
      </div>
      <template #footer>
        <el-button @click="deletePreviewDialog.visible = false">关闭</el-button>
        <el-button
          v-if="canManage && deletePreviewDialog.result?.can_delete"
          type="danger"
          @click="deleteAfterPreview"
        >继续删除</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="spaceMoveDialog.visible" :title="spaceMoveDialog.mode === 'batch' ? '批量归位地址空间' : '迁移前缀地址空间'" width="760px" top="6vh">
      <el-alert
        v-if="spaceMoveDialog.mode === 'batch'"
        title="批量归位只处理尚未绑定地址空间的前缀；已绑定前缀请在列表中逐条迁移。"
        type="info"
        :closable="false"
        show-icon
      />
      <div v-else class="netops-space-summary">
        {{ spaceMoveDialog.row?.prefix }} · 当前 {{ spaceMoveDialog.row?.address_space_name || '未绑定' }}
      </div>
      <el-form label-width="100px" class="netops-space-form">
        <el-form-item label="目标空间">
          <el-select v-model="spaceMoveDialog.targetSpaceId" filterable style="width: 100%">
            <el-option v-for="item in spaces" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <div class="netops-drawer-toolbar">
        <el-button :loading="spaceMoveDialog.loading" :disabled="!spaceMoveDialog.targetSpaceId" @click="runSpacePreview">预览影响</el-button>
        <el-tag v-if="spaceMoveDialog.preview" :type="spaceMoveDialog.preview.can_confirm ? 'success' : 'warning'">
          {{ spaceMoveDialog.preview.can_confirm ? '可执行' : '存在阻断项' }}
        </el-tag>
        <span v-if="spaceMoveDialog.preview" class="netops-device-sub">
          影响地址 {{ spaceImpact('ip_addresses') }} · 地址池 {{ spaceImpact('pools') }}
        </span>
      </div>
      <template v-if="spaceMoveDialog.preview">
        <el-alert
          v-for="(blocker, index) in spaceMoveDialog.preview.blockers || []"
          :key="`${blocker.code}-${index}`"
          :title="`${blocker.prefix ? blocker.prefix + ' · ' : ''}${blocker.message}`"
          type="warning"
          :closable="false"
          show-icon
        />
        <el-table v-if="spaceMoveDialog.mode === 'batch'" :data="spaceMoveDialog.preview.items || []" size="small" stripe class="netops-space-table">
          <el-table-column prop="prefix" label="前缀" min-width="150" />
          <el-table-column label="当前空间" min-width="150">
            <template #default="{ row }">{{ spaceLabel(row.current_address_space_id) }}</template>
          </el-table-column>
          <el-table-column label="可执行" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="row.can_confirm ? 'success' : 'warning'">{{ row.can_confirm ? '是' : '否' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="阻断项" min-width="240">
            <template #default="{ row }">
              <span class="netops-device-sub">{{ (row.blockers || []).map((item) => item.message).join('；') || '-' }}</span>
            </template>
          </el-table-column>
        </el-table>
      </template>
      <template #footer>
        <el-button @click="spaceMoveDialog.visible = false">取消</el-button>
        <el-button v-if="canManage" type="primary" :loading="spaceMoveDialog.saving" :disabled="!spaceMoveDialog.preview?.can_confirm" @click="applySpaceMove">确认迁移</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="typeDialog.visible" title="批量设置网络类型" width="560px">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="批量设置会把所选前缀标记为人工分类，自动发现不再覆盖其网络类型。"
        style="margin-bottom: 12px"
      />
      <el-form :model="typeDialog" label-width="110px">
        <el-form-item label="所选前缀">
          <span class="netops-device-sub">{{ typeDialog.rows.length }} 个</span>
        </el-form-item>
        <el-form-item label="网络类型">
          <el-select v-model="typeDialog.networkType" filterable style="width: 100%">
            <el-option v-for="item in networkTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="并发控制">
          <el-switch v-model="typeDialog.useRevision" />
          <span class="netops-device-sub" style="margin-left: 8px">携带各行修订号，任一过期则整批回滚</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="typeDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="typeDialog.saving" @click="saveBatchNetworkType">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="deleteDialog.visible" title="批量删除 IP 前缀" width="560px">
      <el-alert
        type="warning"
        :closable="false"
        show-icon
        title="删除不可撤销。所选前缀下若仍有在用地址、地址池、VIP 或 DHCP 租约，整批删除会被拒绝。"
        style="margin-bottom: 12px"
      />
      <el-form label-width="110px">
        <el-form-item label="所选前缀">
          <span class="netops-device-sub">{{ deleteDialog.rows.length }} 个</span>
        </el-form-item>
        <el-form-item label="前缀">
          <div class="netops-device-sub" style="max-height: 120px; overflow: auto">
            {{ deleteDialog.rows.map((row) => row.prefix).join('、') }}
          </div>
        </el-form-item>
        <el-form-item label="并发控制">
          <span class="netops-device-sub">携带各行修订号，任一过期则整批回滚</span>
        </el-form-item>
        <el-form-item label="确认">
          <el-checkbox v-model="deleteDialog.confirmed">我已确认删除以上前缀及其关联数据</el-checkbox>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="deleteDialog.visible = false">取消</el-button>
        <el-button type="danger" :loading="deleteDialog.saving" :disabled="!deleteDialog.confirmed" @click="saveBatchDelete">删除</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="importDialog.visible" title="从接口预览导入前缀" width="920px" top="5vh">
      <div class="netops-drawer-toolbar">
        <el-select v-model="importDialog.status" style="width: 140px" @change="applyImportFilters">
          <el-option label="待创建" value="to_create" />
          <el-option label="已存在" value="existing" />
          <el-option label="归属待确认" value="scope_pending" />
          <el-option label="全部" value="all" />
        </el-select>
        <el-input v-model="importDialog.q" clearable placeholder="搜索前缀 / 设备 / 接口" style="width: 240px" @keyup.enter="applyImportFilters" />
        <el-button type="primary" @click="applyImportFilters">查询</el-button>
        <div class="netops-drawer-toolbar-spacer" />
        <span class="netops-device-sub">已选 {{ importDialog.selected.length }} 项</span>
      </div>
      <el-table
        v-loading="importDialog.loading"
        :data="importDialog.rows"
        row-key="candidate_id"
        size="small"
        stripe
        max-height="280"
        @selection-change="onImportSelectionChange"
      >
        <el-table-column type="selection" width="44" />
        <el-table-column prop="prefix" label="前缀" width="150" />
        <el-table-column label="站点" min-width="120">
          <template #default="{ row }">{{ siteLabel(row.site_id) }}</template>
        </el-table-column>
        <el-table-column label="地址空间" min-width="150">
          <template #default="{ row }">{{ spaceLabel(row.address_space_id) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'to_create' ? 'success' : row.status === 'existing' ? 'info' : 'warning'">
              {{ candidateStatusLabel(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="接口 / IP" width="110">
          <template #default="{ row }">{{ row.interface_count || 0 }} / {{ row.ip_count || 0 }}</template>
        </el-table-column>
        <el-table-column label="示例接口" min-width="220">
          <template #default="{ row }">
            <span class="netops-device-sub">{{ (row.interfaces || []).map((item) => `${item.device_name || item.device_id} ${item.interface_name}`).join('；') || '-' }}</span>
          </template>
        </el-table-column>
      </el-table>
      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="importDialog.page"
          v-model:page-size="importDialog.page_size"
          :total="importDialog.total"
          :page-sizes="[20, 50, 100]"
          small
          layout="total, sizes, prev, pager, next"
          @current-change="loadImportCandidates"
          @size-change="applyImportFilters"
        />
      </div>
      <el-form v-if="importDialog.scopePending" label-width="110px" class="netops-space-form">
        <el-form-item label="待确认归属">
          <el-select v-model="importDialog.targetSpaceId" clearable filterable style="width: 260px">
            <el-option v-for="item in spaces" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
          <span class="netops-device-sub">仅应用于所选“归属待确认”候选</span>
        </el-form-item>
      </el-form>
      <div class="netops-drawer-toolbar">
        <el-button :loading="importDialog.previewing" :disabled="!importDialog.selected.length" @click="runImportPreview">预览导入</el-button>
        <el-button v-if="canManage" type="primary" :loading="importDialog.saving" :disabled="!importDialog.preview?.can_generate" @click="runImportGenerate">确认导入</el-button>
        <span v-if="importDialog.preview" class="netops-device-sub">
          新建前缀 {{ importDialog.preview.new_prefix_count || 0 }} · 新建地址 {{ importDialog.preview.new_address_count || 0 }} · 已有地址 {{ importDialog.preview.existing_address_count || 0 }}
        </span>
      </div>
      <template v-if="importDialog.preview">
        <el-alert
          v-for="(blocker, index) in importDialog.preview.blockers || []"
          :key="`import-blocker-${index}`"
          :title="blocker.message || String(blocker)"
          type="warning"
          :closable="false"
          show-icon
        />
        <el-table :data="importDialog.preview.groups || []" size="small" stripe max-height="220">
          <el-table-column prop="prefix" label="前缀" width="150" />
          <el-table-column prop="status" label="状态" width="100" />
          <el-table-column label="接口 / IP" width="110">
            <template #default="{ row }">{{ row.interface_count || 0 }} / {{ row.ip_count || 0 }}</template>
          </el-table-column>
          <el-table-column label="来源候选" width="110">
            <template #default="{ row }">{{ row.source_count || 0 }}</template>
          </el-table-column>
          <el-table-column label="示例接口" min-width="240">
            <template #default="{ row }">
              <span class="netops-device-sub">{{ (row.interfaces || []).map((item) => `${item.device_name || item.device_id} ${item.interface_name}`).join('；') || '-' }}</span>
            </template>
          </el-table-column>
        </el-table>
      </template>
    </el-dialog>

    <el-dialog v-model="gatewayDialog.visible" title="前缀网关候选" width="780px">
      <div class="netops-drawer-toolbar">
        <el-input v-model="gatewayDialog.gatewayIp" clearable placeholder="网关 IP（可选，用于精确匹配）" style="width: 260px" @keyup.enter="loadGatewayCandidates" />
        <el-button :loading="gatewayDialog.loading" @click="loadGatewayCandidates">刷新候选</el-button>
      </div>
      <el-alert
        v-if="gatewayDialog.data"
        :title="gatewayStatusLabel(gatewayDialog.data.status)"
        :type="gatewayDialog.data.status === 'matched' ? 'success' : gatewayDialog.data.status === 'no_candidate' ? 'info' : 'warning'"
        :closable="false"
        show-icon
      />
      <el-descriptions v-if="gatewayDialog.data?.selected" :column="2" border size="small" class="netops-space-table">
        <el-descriptions-item label="设备">{{ gatewayDialog.data.selected.device_name || gatewayDialog.data.selected.device_id }}</el-descriptions-item>
        <el-descriptions-item label="接口">{{ gatewayDialog.data.selected.interface_name }}</el-descriptions-item>
        <el-descriptions-item label="地址">{{ gatewayDialog.data.selected.address }}</el-descriptions-item>
        <el-descriptions-item label="归属">{{ gatewayDialog.data.selected.scope_status === 'resolved' ? '已解析' : '待确认' }}</el-descriptions-item>
      </el-descriptions>
      <el-table v-loading="gatewayDialog.loading" :data="gatewayDialog.data?.endpoints || []" size="small" stripe max-height="320">
        <el-table-column label="设备" min-width="150">
          <template #default="{ row }">{{ row.device_name || row.device_id }}</template>
        </el-table-column>
        <el-table-column prop="interface_name" label="接口" min-width="150" />
        <el-table-column prop="address" label="地址" width="140" />
        <el-table-column label="归属" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.scope_status === 'resolved' ? 'success' : 'warning'">{{ row.scope_status === 'resolved' ? '已解析' : '待确认' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="上下文" min-width="160">
          <template #default="{ row }">{{ row.context_type || '-' }} {{ row.local_context_key || '' }}</template>
        </el-table-column>
        <template #empty><el-empty description="暂无网关候选" :image-size="70" /></template>
      </el-table>
      <template #footer>
        <el-button @click="gatewayDialog.visible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { LocationInformation, RefreshRight } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import {
  allocateSubnetAddress,
  assignIpamVlanGroup,
  batchDeleteIpamSubnets,
  batchSetIpamNetworkType,
  createIpamAggregate,
  createIpamAsn,
  createIpamRir,
  createIpamRouteTarget,
  createIpamVlanGroup,
  deleteIpamAggregate,
  deleteIpamAsn,
  deleteIpamRir,
  deleteIpamRouteTarget,
  deleteIpamVlanGroup,
  getIpamClassificationSummary,
  getIpamCapacitySummary,
  getIpamUtilizationAnalytics,
  applySubnetAddressSpace,
  applySubnetAddressSpaceBatch,
  createDhcpLease,
  createIpamAddressSpace,
  createIpamPool,
  createIpamSubnet,
  createSubnetAddress,
  deleteDhcpLease,
  deleteIpamPool,
  deleteIpamSubnet,
  deleteIpamAddress,
  detectIpamConflicts,
  generateInterfacePrefixes,
  getIpamScopeIntegrity,
  getSubnetDeletePreview,
  getSubnetGatewayCandidates,
  getSubnetNextAvailableIp,
  getSubnetNextAvailablePrefix,
  getVrfRouteTargets,
  ingestIpamEvent,
  listCmdbSites,
  listCmdbVrfs,
  listDhcpLeases,
  listDevices,
  listInterfacePrefixCandidates,
  listIpamAddressSpaces,
  listIpamEvents,
  listIpamAggregates,
  listIpamAsns,
  listIpamPools,
  listIpamRirs,
  listIpamRouteTargets,
  listIpamSubnets,
  listIpamVlanGroups,
  listSubnetAddresses,
  previewInterfacePrefixImport,
  previewSubnetAddressSpace,
  previewSubnetAddressSpaceBatch,
  releaseIpamAddress,
  setVrfRouteTargets,
  updateDhcpLease,
  updateIpamPool,
  updateIpamSubnet,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.ipam.manage'))

const networkTypeOptions = [
  { value: 'management', label: '管理' },
  { value: 'server', label: '服务器' },
  { value: 'user', label: '用户' },
  { value: 'user_access', label: '用户接入' },
  { value: 'network_service', label: '网络服务' },
  { value: 'wireless', label: '无线' },
  { value: 'voice', label: '语音' },
  { value: 'dmz', label: 'DMZ' },
  { value: 'transit', label: '传输' },
  { value: 'loopback', label: 'Loopback' },
  { value: 'wan', label: '广域网' },
  { value: 'vpn', label: 'VPN' },
  { value: 'storage', label: '存储' },
  { value: 'vip', label: '虚拟 IP' },
  { value: 'p2p', label: '点对点' },
  { value: 'container', label: '容器' },
  { value: 'unclassified', label: '未分类' },
]
const networkTypes = networkTypeOptions.map((item) => item.value)
const classificationOptions = [
  { value: 'auto', label: '自动分类' },
  { value: 'manual', label: '人工分类' },
  { value: 'unclassified', label: '未分类' },
  { value: 'mixed', label: '混合网络' },
  { value: 'conflict', label: '冲突' },
  { value: 'reuse', label: '跨站点复用' },
  { value: 'stale', label: '已失效' },
]

const loading = reactive({ subnets: false, pools: false, leases: false, conflicts: false, native: false, events: false, utilization: false, integrity: false })
const subnets = ref([])
const utilizationScope = ref('all')
const summary = ref({})
const analytics = reactive({ overview: {}, top_utilized_prefixes: [], site_breakdown: [], forecast_trend: [] })
const utilizationTrendRef = ref(null)
let utilizationChart = null
const subnetTotal = ref(0)
const spaces = ref([])
const sites = ref([])
const vrfs = ref([])
const filters = reactive({ q: '', site: '', status: '', family: '', classification: '', page: 1, page_size: 20 })
const classification = reactive({
  total: 0, auto_count: 0, manual_count: 0, unclassified_count: 0,
  mixed_count: 0, conflict_count: 0, reuse_count: 0,
  address_space_pending_count: 0, pending_duplicate_group_count: 0,
  pending_duplicate_record_count: 0, stale_count: 0, scope_limited: false,
})
const classificationStats = computed(() => [
  { key: 'auto', label: '自动', value: classification.auto_count, type: 'success' },
  { key: 'manual', label: '人工', value: classification.manual_count, type: 'primary' },
  { key: 'unclassified', label: '未分类', value: classification.unclassified_count, type: 'info' },
  { key: 'mixed', label: '混合', value: classification.mixed_count, type: 'warning' },
  { key: 'conflict', label: '冲突', value: classification.conflict_count, type: 'danger' },
  { key: 'reuse', label: '跨站点复用', value: classification.reuse_count, type: 'info' },
  { key: 'space_pending', label: '待归属', value: classification.address_space_pending_count, type: 'warning' },
  { key: 'stale', label: '已失效', value: classification.stale_count, type: 'info' },
])
const addressFilters = reactive({ q: '', status: '', page: 1, page_size: 20 })

const subnetDrawer = reactive({
  visible: false,
  loading: false,
  addressesLoading: false,
  subnet: null,
  addresses: [],
  addressTotal: 0,
})

const prefixPools = computed(() => pools.value.filter(
  (row) => row.prefix_id === subnetDrawer.subnet?.id && row.status === 'active',
))
const adviceDialog = reactive({
  visible: false,
  loading: false,
  poolId: '',
  prefixLen: 25,
  ipResult: null,
  prefixResult: null,
})
const deletePreviewDialog = reactive({
  visible: false,
  loading: false,
  row: null,
  result: null,
})
const integrityTab = ref('ip')
const emptyIntegrity = () => ({
  summary: {
    prefix_ip_space_mismatch_count: 0,
    prefix_pool_space_mismatch_count: 0,
    prefix_vip_space_mismatch_count: 0,
    unmapped_legacy_prefix_count: 0,
    duplicate_legacy_cidr_count: 0,
    healthy: false,
  },
  ip_mismatches: [],
  pool_mismatches: [],
  vip_mismatches: [],
  unmapped_legacy_prefixes: [],
  duplicate_legacy_cidrs: [],
  truncated: {},
  scope_limited: false,
})
const integrity = reactive(emptyIntegrity())

const spaceDialog = reactive({ visible: false, saving: false, form: {} })
const subnetDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const addressDialog = reactive({ visible: false, saving: false, form: {} })
const allocateDialog = reactive({ visible: false, saving: false, form: {} })

const subnetSelection = ref([])
const typeDialog = reactive({
  visible: false,
  saving: false,
  rows: [],
  networkType: 'unclassified',
  useRevision: true,
})
const deleteDialog = reactive({
  visible: false,
  saving: false,
  rows: [],
  confirmed: false,
})
const spaceMoveDialog = reactive({
  visible: false,
  mode: 'single',
  row: null,
  targetSpaceId: '',
  preview: null,
  loading: false,
  saving: false,
})
const importDialog = reactive({
  visible: false,
  loading: false,
  previewing: false,
  saving: false,
  status: 'to_create',
  q: '',
  page: 1,
  page_size: 20,
  total: 0,
  rows: [],
  selected: [],
  scopePending: false,
  targetSpaceId: '',
  preview: null,
  idempotencyKey: '',
})
const gatewayDialog = reactive({
  visible: false,
  loading: false,
  gatewayIp: '',
  data: null,
})

const managementModes = ['local_static', 'reserved', 'external_dhcp', 'external_other']
const poolStatuses = ['active', 'inactive', 'reserved', 'deprecated']
const leaseStates = ['active', 'expired', 'released', 'revoked', 'inactive']
const poolTab = ref('pools')
const pools = ref([])
const poolTotal = ref(0)
const poolPrefixes = ref([])
const leases = ref([])
const leaseTotal = ref(0)
const conflicts = reactive({ ip_conflicts: [], mac_conflicts: [], total_conflicts: 0, scope_limited: false })
const poolFilters = reactive({ q: '', status: '', prefix_id: '', page: 1, page_size: 20 })
const leaseFilters = reactive({ q: '', state: '', page: 1, page_size: 20 })
const poolDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const leaseDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const dhcpPools = computed(() => pools.value.filter(
  (row) => row.management_mode === 'external_dhcp' && row.status === 'active' && !row.policy_pending,
))

const nativeTab = ref('vlan-groups')
const nativeLoaded = reactive({ vlanGroups: false, routeTargets: false, rirs: false, aggregates: false, asns: false })
const nativeData = reactive({
  vlanGroups: { items: [], total: 0 },
  routeTargets: { items: [], total: 0 },
  rirs: { items: [], total: 0 },
  aggregates: { items: [], total: 0 },
  asns: { items: [], total: 0 },
})
const vrfTargetForm = reactive({
  vrf_id: '',
  import_target_ids: [],
  export_target_ids: [],
  saving: false,
})
const eventFilters = reactive({ page: 1, page_size: 20 })
const eventData = reactive({ items: [], total: 0 })
const eventForm = reactive({
  event_type: 'auto',
  device_id: '',
  raw_message: '',
  debounce_seconds: 30,
})
const eventDevices = ref([])
const eventDeviceLoading = ref(false)
const eventSubmitting = ref(false)
const eventResult = ref(null)

const nativeDialogs = reactive({
  vlanGroup: { visible: false, saving: false, form: {} },
  routeTarget: { visible: false, saving: false, form: {} },
  rir: { visible: false, saving: false, form: {} },
  aggregate: { visible: false, saving: false, form: {} },
  asn: { visible: false, saving: false, form: {} },
})

function emptyVlanGroupForm() {
  return { name: '', scope_type: '', scope_id: '', min_vid: 1, max_vid: 4094, description: '' }
}

async function loadVlanGroups() {
  loading.native = true
  try {
    nativeData.vlanGroups = await listIpamVlanGroups({ page: 1, page_size: 200 })
    nativeLoaded.vlanGroups = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 VLAN 分组失败'))
  } finally {
    loading.native = false
  }
}

async function loadRouteTargets() {
  loading.native = true
  try {
    nativeData.routeTargets = await listIpamRouteTargets({ page: 1, page_size: 200 })
    nativeLoaded.routeTargets = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载路由目标失败'))
  } finally {
    loading.native = false
  }
}

async function loadRirs() {
  loading.native = true
  try {
    nativeData.rirs = await listIpamRirs({ page: 1, page_size: 200 })
    nativeLoaded.rirs = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 RIR 失败'))
  } finally {
    loading.native = false
  }
}

async function loadAggregates() {
  loading.native = true
  try {
    nativeData.aggregates = await listIpamAggregates({ page: 1, page_size: 200 })
    nativeLoaded.aggregates = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载聚合失败'))
  } finally {
    loading.native = false
  }
}

async function loadAsns() {
  loading.native = true
  try {
    nativeData.asns = await listIpamAsns({ page: 1, page_size: 200 })
    nativeLoaded.asns = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 ASN 失败'))
  } finally {
    loading.native = false
  }
}

function loadNativeTab(name = nativeTab.value) {
  if (name === 'vlan-groups') return loadVlanGroups()
  if (name === 'route-targets') return loadRouteTargets()
  if (name === 'registry') return Promise.all([loadRirs(), loadAggregates(), loadAsns()])
  return Promise.resolve()
}

function reloadNative() {
  nativeLoaded.vlanGroups = false
  nativeLoaded.routeTargets = false
  nativeLoaded.rirs = false
  nativeLoaded.aggregates = false
  nativeLoaded.asns = false
  return loadNativeTab()
}

function onNativeTabChange(name) {
  if (name === 'vlan-groups' && !nativeLoaded.vlanGroups) return loadVlanGroups()
  if (name === 'route-targets' && !nativeLoaded.routeTargets) return loadRouteTargets()
  if (name === 'registry' && !nativeLoaded.rirs) return Promise.all([loadRirs(), loadAggregates(), loadAsns()])
  return Promise.resolve()
}

function openVlanGroupDialog() {
  nativeDialogs.vlanGroup.form = emptyVlanGroupForm()
  nativeDialogs.vlanGroup.visible = true
}

async function saveVlanGroup() {
  nativeDialogs.vlanGroup.saving = true
  try {
    await createIpamVlanGroup({ ...nativeDialogs.vlanGroup.form })
    ElMessage.success('VLAN 分组已创建')
    nativeDialogs.vlanGroup.visible = false
    await loadVlanGroups()
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建 VLAN 分组失败'))
  } finally {
    nativeDialogs.vlanGroup.saving = false
  }
}

async function removeVlanGroup(row) {
  try {
    await ElMessageBox.confirm(`确认删除 VLAN 分组 ${row.name}？`, '删除分组', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteIpamVlanGroup(row.id)
    ElMessage.success('VLAN 分组已删除')
    await loadVlanGroups()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除 VLAN 分组失败'))
  }
}

function openRouteTargetDialog() {
  nativeDialogs.routeTarget.form = { name: '', description: '' }
  nativeDialogs.routeTarget.visible = true
}

async function saveRouteTarget() {
  nativeDialogs.routeTarget.saving = true
  try {
    await createIpamRouteTarget({ ...nativeDialogs.routeTarget.form })
    ElMessage.success('路由目标已创建')
    nativeDialogs.routeTarget.visible = false
    await loadRouteTargets()
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建路由目标失败'))
  } finally {
    nativeDialogs.routeTarget.saving = false
  }
}

async function removeRouteTarget(row) {
  try {
    await ElMessageBox.confirm(`确认删除路由目标 ${row.name}？`, '删除路由目标', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteIpamRouteTarget(row.id)
    ElMessage.success('路由目标已删除')
    await Promise.all([loadRouteTargets(), vrfTargetForm.vrf_id ? loadVrfTargets() : Promise.resolve()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除路由目标失败'))
  }
}

async function loadVrfTargets() {
  if (!vrfTargetForm.vrf_id) {
    vrfTargetForm.import_target_ids = []
    vrfTargetForm.export_target_ids = []
    return
  }
  try {
    const data = await getVrfRouteTargets({ vrf_id: vrfTargetForm.vrf_id })
    vrfTargetForm.import_target_ids = (data?.import_targets || []).map((item) => item.id)
    vrfTargetForm.export_target_ids = (data?.export_targets || []).map((item) => item.id)
  } catch (error) {
    vrfTargetForm.import_target_ids = []
    vrfTargetForm.export_target_ids = []
    ElMessage.error(errorMessage(error, '加载 VRF 路由目标失败'))
  }
}

async function saveVrfTargets() {
  if (!vrfTargetForm.vrf_id) return
  vrfTargetForm.saving = true
  try {
    await setVrfRouteTargets({
      vrf_id: vrfTargetForm.vrf_id,
      import_target_ids: [...vrfTargetForm.import_target_ids],
      export_target_ids: [...vrfTargetForm.export_target_ids],
    })
    ElMessage.success('VRF 路由目标已保存')
    await loadVrfTargets()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存 VRF 路由目标失败'))
  } finally {
    vrfTargetForm.saving = false
  }
}

function openRirDialog() {
  nativeDialogs.rir.form = { name: '', is_private: true, description: '' }
  nativeDialogs.rir.visible = true
}

async function saveRir() {
  nativeDialogs.rir.saving = true
  try {
    await createIpamRir({ ...nativeDialogs.rir.form })
    ElMessage.success('RIR 已创建')
    nativeDialogs.rir.visible = false
    await loadRirs()
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建 RIR 失败'))
  } finally {
    nativeDialogs.rir.saving = false
  }
}

async function removeRir(row) {
  try {
    await ElMessageBox.confirm(`确认删除 RIR ${row.name}？`, '删除 RIR', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteIpamRir(row.id)
    ElMessage.success('RIR 已删除')
    await Promise.all([loadRirs(), loadAggregates(), loadAsns()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除 RIR 失败'))
  }
}

function openAggregateDialog() {
  nativeDialogs.aggregate.form = { prefix: '', rir_id: '', date_added: '', description: '' }
  nativeDialogs.aggregate.visible = true
}

async function saveAggregate() {
  nativeDialogs.aggregate.saving = true
  try {
    await createIpamAggregate({ ...nativeDialogs.aggregate.form })
    ElMessage.success('聚合已创建')
    nativeDialogs.aggregate.visible = false
    await Promise.all([loadAggregates(), loadRirs()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建聚合失败'))
  } finally {
    nativeDialogs.aggregate.saving = false
  }
}

async function removeAggregate(row) {
  try {
    await ElMessageBox.confirm(`确认删除聚合 ${row.prefix}？`, '删除聚合', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteIpamAggregate(row.id)
    ElMessage.success('聚合已删除')
    await Promise.all([loadAggregates(), loadRirs()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除聚合失败'))
  }
}

function openAsnDialog() {
  nativeDialogs.asn.form = { asn: null, rir_id: '', site_id: '', description: '' }
  nativeDialogs.asn.visible = true
}

async function saveAsn() {
  nativeDialogs.asn.saving = true
  try {
    await createIpamAsn({ ...nativeDialogs.asn.form })
    ElMessage.success('ASN 已创建')
    nativeDialogs.asn.visible = false
    await Promise.all([loadAsns(), loadRirs()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建 ASN 失败'))
  } finally {
    nativeDialogs.asn.saving = false
  }
}

async function removeAsn(row) {
  try {
    await ElMessageBox.confirm(`确认删除 ASN ${row.asn}？`, '删除 ASN', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteIpamAsn(row.id)
    ElMessage.success('ASN 已删除')
    await Promise.all([loadAsns(), loadRirs()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除 ASN 失败'))
  }
}

const pageRegisteredIps = computed(() => subnets.value.reduce((sum, row) => sum + Number(row.registered_ips || 0), 0))
const pageUtilization = computed(() => {
  if (!subnets.value.length) return 0
  const total = subnets.value.reduce((sum, row) => sum + Number(row.total_ips || 0), 0)
  const used = subnets.value.reduce((sum, row) => sum + Number(row.effective_used_ips || row.registered_ips || 0), 0)
  if (total <= 0) return 0
  return Math.round((used / total) * 1000) / 10
})

function statusLabel(value) {
  return { active: '启用', container: '容器', reserved: '保留', inactive: '停用' }[value] || value || '-'
}

function candidateStatusLabel(value) {
  return { to_create: '待创建', existing: '已存在', scope_pending: '归属待确认' }[value] || value || '-'
}

function gatewayStatusLabel(value) {
  return {
    matched: '已匹配唯一网关候选',
    ambiguous: '存在多个网关候选，请人工确认',
    scope_pending: '候选存在但地址空间待确认',
    no_candidate: '当前快照中没有匹配候选',
    needs_site: '前缀未绑定站点，无法查询网关候选',
  }[value] || value || '-'
}

function siteLabel(id) {
  if (!id) return '-'
  return sites.value.find((item) => item.id === id)?.site_name || String(id)
}

function spaceLabel(id) {
  if (!id) return '未绑定'
  return spaces.value.find((item) => item.id === id)?.name || String(id)
}

function managementLabel(value) {
  return {
    local_static: '本地静态',
    reserved: '保留',
    external_dhcp: '外部 DHCP',
    external_other: '外部其他',
  }[value] || value || '-'
}

function poolStatusLabel(value) {
  return {
    active: '启用',
    inactive: '停用',
    reserved: '保留',
    deprecated: '废弃',
  }[value] || value || '-'
}

function leaseStateLabel(value) {
  return {
    active: '生效中',
    expired: '已过期',
    released: '已释放',
    revoked: '已撤销',
    inactive: '未启用',
  }[value] || value || '-'
}

function leaseTagType(value) {
  if (value === 'active') return 'success'
  if (value === 'expired') return 'warning'
  return 'info'
}

function onManagementModeChange(value) {
  if (value !== 'local_static') poolDialog.form.allocation_allowed = false
}

async function loadPoolPrefixes() {
  try {
    const data = await listIpamSubnets({ page: 1, page_size: 200 })
    poolPrefixes.value = (data?.items || []).filter((row) => !row.children_count)
  } catch (error) {
    poolPrefixes.value = []
  }
}

async function loadPools() {
  loading.pools = true
  try {
    const params = { ...poolFilters }
    if (!params.status) delete params.status
    if (!params.prefix_id) delete params.prefix_id
    const data = await listIpamPools(params)
    pools.value = data?.items || []
    poolTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载地址池失败'))
  } finally {
    loading.pools = false
  }
}

function applyPoolFilters() {
  poolFilters.page = 1
  loadPools()
}

async function loadLeases() {
  loading.leases = true
  try {
    const params = { ...leaseFilters }
    if (!params.state) delete params.state
    const data = await listDhcpLeases(params)
    leases.value = data?.items || []
    leaseTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 DHCP 租约失败'))
  } finally {
    loading.leases = false
  }
}

function applyLeaseFilters() {
  leaseFilters.page = 1
  loadLeases()
}

async function loadConflicts() {
  loading.conflicts = true
  try {
    const data = await detectIpamConflicts()
    conflicts.ip_conflicts = data?.ip_conflicts || []
    conflicts.mac_conflicts = data?.mac_conflicts || []
    conflicts.total_conflicts = data?.total_conflicts || 0
    conflicts.scope_limited = Boolean(data?.scope_limited)
  } catch (error) {
    ElMessage.error(errorMessage(error, '检测地址冲突失败'))
  } finally {
    loading.conflicts = false
  }
}

function onPoolTabChange(name) {
  if (name === 'pools') loadPools()
  if (name === 'leases') loadLeases()
  if (name === 'conflicts') loadConflicts()
}

function reloadPoolTab() {
  if (poolTab.value === 'leases') return loadLeases()
  if (poolTab.value === 'conflicts') return loadConflicts()
  return Promise.all([loadPools(), loadPoolPrefixes()])
}

function openPoolDialog(row = null) {
  poolDialog.id = row?.id || ''
  poolDialog.form = {
    name: row?.name || '',
    prefix_id: row?.prefix_id || '',
    start_ip: row?.start_ip || '',
    end_ip: row?.end_ip || '',
    management_mode: row?.management_mode || 'local_static',
    allocation_allowed: row ? Boolean(row.allocation_allowed) : true,
    status: row?.status || 'active',
    description: row?.description || '',
    expected_revision: row?.revision || undefined,
  }
  poolDialog.visible = true
  if (!poolPrefixes.value.length) loadPoolPrefixes()
}

async function savePool() {
  const form = poolDialog.form
  if (!form.name) return ElMessage.warning('请填写地址池名称')
  if (!form.prefix_id) return ElMessage.warning('请选择前缀')
  if (!form.start_ip || !form.end_ip) return ElMessage.warning('请填写起始与结束地址')
  poolDialog.saving = true
  try {
    const payload = {
      name: form.name,
      prefix_id: form.prefix_id,
      start_ip: form.start_ip,
      end_ip: form.end_ip,
      management_mode: form.management_mode,
      allocation_allowed: Boolean(form.allocation_allowed),
      status: form.status,
      description: form.description,
    }
    if (poolDialog.id) {
      payload.expected_revision = form.expected_revision
      await updateIpamPool(poolDialog.id, payload)
    } else {
      await createIpamPool(payload)
    }
    ElMessage.success('地址池已保存')
    poolDialog.visible = false
    await loadPools()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存地址池失败'))
  } finally {
    poolDialog.saving = false
  }
}

async function removePool(row) {
  try {
    await ElMessageBox.confirm(`确认删除地址池「${row.name}」？`, '删除地址池', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteIpamPool(row.id, row.revision)
    ElMessage.success('地址池已删除')
    await loadPools()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除地址池失败'))
  }
}

function openLeaseDialog(row = null) {
  leaseDialog.id = row?.id || ''
  leaseDialog.form = {
    address: row?.address || '',
    mac_address: row?.mac_address || '',
    hostname: row?.hostname || '',
    pool_id: row?.pool_id || '',
    dhcp_server: row?.dhcp_server || '',
    external_id: '',
    lease_state: row?.source_lease_state || row?.lease_state || 'active',
    lease_start: row?.lease_start || '',
    lease_end: row?.lease_end || '',
    expected_revision: row?.revision || undefined,
  }
  leaseDialog.visible = true
  if (!pools.value.length) loadPools()
}

async function saveLease() {
  const form = leaseDialog.form
  if (!form.address) return ElMessage.warning('请填写租约地址')
  if (!form.mac_address) return ElMessage.warning('请填写 MAC 地址')
  if (!form.pool_id) return ElMessage.warning('请选择地址池')
  leaseDialog.saving = true
  try {
    const payload = {
      address: form.address,
      mac_address: form.mac_address,
      hostname: form.hostname,
      pool_id: form.pool_id,
      dhcp_server: form.dhcp_server,
      lease_state: form.lease_state,
      lease_start: form.lease_start,
      lease_end: form.lease_end,
    }
    if (form.external_id) payload.external_id = form.external_id
    if (leaseDialog.id) {
      payload.expected_revision = form.expected_revision
      await updateDhcpLease(leaseDialog.id, payload)
    } else {
      await createDhcpLease(payload)
    }
    ElMessage.success('DHCP 租约已保存')
    leaseDialog.visible = false
    await loadLeases()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存 DHCP 租约失败'))
  } finally {
    leaseDialog.saving = false
  }
}

async function removeLease(row) {
  try {
    await ElMessageBox.confirm(`确认删除租约「${row.address}」？`, '删除 DHCP 租约', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteDhcpLease(row.id, row.revision)
    ElMessage.success('DHCP 租约已删除')
    await loadLeases()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除 DHCP 租约失败'))
  }
}

function isPendingPrefix(row) {
  return !row.address_space_id
}

function onSubnetSelectionChange(rows) {
  subnetSelection.value = rows
}

const pendingSelection = computed(() => subnetSelection.value.filter(isPendingPrefix))

function spaceImpact(key) {
  const preview = spaceMoveDialog.preview
  if (!preview) return 0
  if (spaceMoveDialog.mode === 'batch') return preview.totals?.[key] ?? 0
  return preview.impact?.[key] ?? 0
}

function openSpaceMoveDialog(row) {
  spaceMoveDialog.mode = 'single'
  spaceMoveDialog.row = row
  spaceMoveDialog.targetSpaceId = ''
  spaceMoveDialog.preview = null
  spaceMoveDialog.visible = true
}

function openBatchSpaceDialog() {
  if (!pendingSelection.value.length) return
  spaceMoveDialog.mode = 'batch'
  spaceMoveDialog.row = null
  spaceMoveDialog.targetSpaceId = ''
  spaceMoveDialog.preview = null
  spaceMoveDialog.visible = true
}

async function runSpacePreview() {
  if (!spaceMoveDialog.targetSpaceId) return
  spaceMoveDialog.loading = true
  try {
    if (spaceMoveDialog.mode === 'batch') {
      spaceMoveDialog.preview = await previewSubnetAddressSpaceBatch({
        address_space_id: spaceMoveDialog.targetSpaceId,
        prefix_ids: pendingSelection.value.map((row) => row.id),
      })
    } else {
      const payload = { address_space_id: spaceMoveDialog.targetSpaceId }
      if (spaceMoveDialog.row?.tenant_id) payload.tenant_id = spaceMoveDialog.row.tenant_id
      spaceMoveDialog.preview = await previewSubnetAddressSpace(spaceMoveDialog.row.id, payload)
    }
  } catch (error) {
    spaceMoveDialog.preview = null
    ElMessage.error(errorMessage(error, '预览地址空间影响失败'))
  } finally {
    spaceMoveDialog.loading = false
  }
}

async function applySpaceMove() {
  const preview = spaceMoveDialog.preview
  if (!preview?.can_confirm) return
  spaceMoveDialog.saving = true
  try {
    if (spaceMoveDialog.mode === 'batch') {
      await applySubnetAddressSpaceBatch({
        address_space_id: spaceMoveDialog.targetSpaceId,
        expected_target_revision: preview.expected_target_revision,
        confirmed: true,
        items: (preview.items || []).map((item) => ({
          prefix_id: item.prefix_id,
          expected_updated_at: item.expected_updated_at,
          expected_revision: item.expected_revision,
        })),
      })
    } else {
      const row = spaceMoveDialog.row
      const payload = {
        address_space_id: spaceMoveDialog.targetSpaceId,
        expected_updated_at: preview.expected_updated_at,
        expected_revision: preview.expected_revision,
        confirmed: true,
      }
      if (row?.tenant_id) payload.tenant_id = row.tenant_id
      await applySubnetAddressSpace(row.id, payload)
      if (subnetDrawer.subnet?.id === row.id) {
        subnetDrawer.subnet = {
          ...subnetDrawer.subnet,
          address_space_id: spaceMoveDialog.targetSpaceId,
          address_space_name: spaceLabel(spaceMoveDialog.targetSpaceId),
          scope_status: 'resolved',
        }
      }
    }
    ElMessage.success('地址空间已更新')
    spaceMoveDialog.visible = false
    subnetSelection.value = []
    await Promise.all([loadSubnets(), loadOptions()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '更新地址空间失败'))
  } finally {
    spaceMoveDialog.saving = false
  }
}

function openImportDialog() {
  importDialog.visible = true
  importDialog.status = 'to_create'
  importDialog.q = ''
  importDialog.page = 1
  importDialog.rows = []
  importDialog.total = 0
  importDialog.selected = []
  importDialog.scopePending = false
  importDialog.targetSpaceId = ''
  importDialog.preview = null
  importDialog.idempotencyKey = `ui-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  loadImportCandidates()
}

async function loadImportCandidates() {
  importDialog.loading = true
  try {
    const params = {
      page: importDialog.page,
      page_size: importDialog.page_size,
      status: importDialog.status || 'all',
    }
    if (importDialog.q) params.q = importDialog.q
    const data = await listInterfacePrefixCandidates(params)
    importDialog.rows = data?.candidates || []
    importDialog.total = data?.filtered_count || 0
    importDialog.selected = []
    importDialog.scopePending = false
    importDialog.preview = null
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载接口前缀候选失败'))
  } finally {
    importDialog.loading = false
  }
}

function applyImportFilters() {
  importDialog.page = 1
  importDialog.preview = null
  loadImportCandidates()
}

function onImportSelectionChange(rows) {
  importDialog.selected = rows
  importDialog.scopePending = rows.some((row) => row.status === 'scope_pending')
  importDialog.preview = null
}

function importOverrides() {
  const overrides = {}
  if (!importDialog.targetSpaceId) return overrides
  importDialog.selected.forEach((row) => {
    if (row.status === 'scope_pending') {
      overrides[row.candidate_id] = importDialog.targetSpaceId
    }
  })
  return overrides
}

async function runImportPreview() {
  if (!importDialog.selected.length) return
  importDialog.previewing = true
  try {
    importDialog.preview = await previewInterfacePrefixImport({
      candidate_ids: importDialog.selected.map((row) => row.candidate_id),
      address_space_overrides: importOverrides(),
    })
  } catch (error) {
    importDialog.preview = null
    ElMessage.error(errorMessage(error, '预览接口前缀导入失败'))
  } finally {
    importDialog.previewing = false
  }
}

async function runImportGenerate() {
  if (!importDialog.preview?.can_generate) return
  importDialog.saving = true
  try {
    const data = await generateInterfacePrefixes({
      candidate_ids: importDialog.selected.map((row) => row.candidate_id),
      address_space_overrides: importOverrides(),
      idempotency_key: importDialog.idempotencyKey,
    })
    ElMessage.success(`已创建 ${data?.created_prefixes || 0} 个前缀、${data?.created_addresses || 0} 个地址`)
    importDialog.visible = false
    await Promise.all([loadSubnets(), loadOptions()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '导入接口前缀失败'))
  } finally {
    importDialog.saving = false
  }
}

async function openGatewayDialog() {
  if (!subnetDrawer.subnet) return
  gatewayDialog.visible = true
  gatewayDialog.gatewayIp = subnetDrawer.subnet.gateway || ''
  gatewayDialog.data = null
  await loadGatewayCandidates()
}

async function loadGatewayCandidates() {
  if (!subnetDrawer.subnet) return
  gatewayDialog.loading = true
  try {
    const params = {}
    if (gatewayDialog.gatewayIp) params.gateway_ip = gatewayDialog.gatewayIp
    gatewayDialog.data = await getSubnetGatewayCandidates(subnetDrawer.subnet.id, params)
  } catch (error) {
    gatewayDialog.data = null
    ElMessage.error(errorMessage(error, '加载网关候选失败'))
  } finally {
    gatewayDialog.loading = false
  }
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

async function loadSubnets() {
  loading.subnets = true
  try {
    const params = { ...filters }
    if (!params.site) delete params.site
    if (!params.status) delete params.status
    if (!params.family) delete params.family
    if (!params.classification) delete params.classification
    const data = await listIpamSubnets(params)
    subnets.value = data?.items || []
    subnetTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载前缀失败'))
  } finally {
    loading.subnets = false
  }
}

async function loadClassification() {
  try {
    const params = { q: filters.q, site: filters.site, status: filters.status, family: filters.family }
    Object.keys(params).forEach((key) => { if (!params[key]) delete params[key] })
    const data = await getIpamClassificationSummary(params)
    Object.assign(classification, data || {})
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载分类统计失败'))
  }
}

function applyFilters() {
  filters.page = 1
  return Promise.all([loadSubnets(), loadClassification()])
}

const utilizationScopeLabel = computed(() => (utilizationScope.value === 'business' ? '业务' : '全量'))

function formatCount(value) {
  const number = Number(value || 0)
  if (!Number.isFinite(number)) return '0'
  return number.toLocaleString('zh-CN')
}

function formatPercent(value) {
  const number = Number(value || 0)
  if (!Number.isFinite(number)) return '0'
  return Math.round(number * 10) / 10
}

function networkTypeLabel(value) {
  return networkTypeOptions.find((item) => item.value === value)?.label || value || '未分类'
}

async function loadUtilization() {
  loading.utilization = true
  try {
    const [summaryResult, analyticsResult] = await Promise.all([
      getIpamCapacitySummary(),
      getIpamUtilizationAnalytics({ network_scope: utilizationScope.value }),
    ])
    summary.value = summaryResult || {}
    Object.assign(analytics, {
      overview: analyticsResult?.overview || {},
      top_utilized_prefixes: analyticsResult?.top_utilized_prefixes || [],
      site_breakdown: analyticsResult?.site_breakdown || [],
      forecast_trend: analyticsResult?.forecast_trend || [],
    })
    await nextTick()
    renderUtilizationTrend()
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载容量与利用率失败'))
  } finally {
    loading.utilization = false
  }
}

function renderUtilizationTrend() {
  const rows = analytics.forecast_trend || []
  if (!utilizationTrendRef.value || !rows.length) return
  if (!utilizationChart) utilizationChart = echarts.init(utilizationTrendRef.value)
  utilizationChart.setOption({
    tooltip: { trigger: 'axis' },
    grid: { left: 56, right: 24, top: 24, bottom: 36 },
    xAxis: { type: 'category', data: rows.map((item) => item.day), boundaryGap: false },
    yAxis: { type: 'value', name: '累计地址', minInterval: 1 },
    series: [{
      name: '累计分配',
      type: 'line',
      smooth: true,
      showSymbol: false,
      areaStyle: { opacity: 0.12 },
      data: rows.map((item) => Number(item.allocated || 0)),
    }],
  }, true)
}

function resizeUtilizationTrend() {
  utilizationChart?.resize()
}

function openBatchTypeDialog() {
  if (!subnetSelection.value.length) return
  typeDialog.rows = [...subnetSelection.value]
  typeDialog.networkType = 'unclassified'
  typeDialog.useRevision = true
  typeDialog.visible = true
}

async function saveBatchNetworkType() {
  if (!typeDialog.rows.length) return
  typeDialog.saving = true
  try {
    const payload = {
      ids: typeDialog.rows.map((row) => row.id),
      network_type: typeDialog.networkType,
    }
    if (typeDialog.useRevision) {
      payload.expected_revisions = {}
      typeDialog.rows.forEach((row) => { payload.expected_revisions[row.id] = row.revision || 1 })
    }
    const result = await batchSetIpamNetworkType(payload)
    ElMessage.success(`已更新 ${result?.updated || 0} 个前缀的网络类型`)
    typeDialog.visible = false
    subnetSelection.value = []
    await Promise.all([loadSubnets(), loadClassification()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '批量设置网络类型失败'))
  } finally {
    typeDialog.saving = false
  }
}

function openBatchDeleteDialog() {
  if (!subnetSelection.value.length) return
  deleteDialog.rows = [...subnetSelection.value]
  deleteDialog.confirmed = false
  deleteDialog.visible = true
}

async function saveBatchDelete() {
  if (!deleteDialog.rows.length || !deleteDialog.confirmed) return
  deleteDialog.saving = true
  try {
    const payload = {
      ids: deleteDialog.rows.map((row) => row.id),
      expected_revisions: {},
    }
    deleteDialog.rows.forEach((row) => { payload.expected_revisions[row.id] = row.revision || 1 })
    const result = await batchDeleteIpamSubnets(payload)
    ElMessage.success(`已删除 ${result?.deleted || 0} 个前缀`)
    deleteDialog.visible = false
    subnetSelection.value = []
    await Promise.all([loadSubnets(), loadClassification()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '批量删除前缀失败'))
  } finally {
    deleteDialog.saving = false
  }
}

async function loadOptions() {
  const results = await Promise.allSettled([
    listIpamAddressSpaces({ page: 1, page_size: 200 }),
    listCmdbSites({ page: 1, page_size: 200 }),
    listCmdbVrfs({ page: 1, page_size: 200 }),
  ])
  if (results[0].status === 'fulfilled') spaces.value = results[0].value?.items || []
  if (results[1].status === 'fulfilled') sites.value = results[1].value?.items || []
  if (results[2].status === 'fulfilled') vrfs.value = results[2].value?.items || []
}

async function openSubnetDrawer(row) {
  subnetDrawer.visible = true
  subnetDrawer.subnet = row
  subnetDrawer.addresses = []
  subnetDrawer.addressTotal = 0
  addressFilters.page = 1
  addressFilters.q = ''
  addressFilters.status = ''
  await loadAddresses()
}

async function loadAddresses() {
  if (!subnetDrawer.subnet) return
  subnetDrawer.addressesLoading = true
  try {
    const params = { ...addressFilters }
    if (!params.status) delete params.status
    const data = await listSubnetAddresses(subnetDrawer.subnet.id, params)
    subnetDrawer.addresses = data?.items || []
    subnetDrawer.addressTotal = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载地址失败'))
  } finally {
    subnetDrawer.addressesLoading = false
  }
}

function resetSpaceForm() {
  spaceDialog.form = { name: '', kind: 'global', vrf_id: '' }
}

function openAdviceDialog() {
  if (!subnetDrawer.subnet) return
  adviceDialog.poolId = ''
  adviceDialog.ipResult = null
  adviceDialog.prefixResult = null
  const prefixLen = Number(String(subnetDrawer.subnet.prefix || '').split('/')[1] || 24)
  adviceDialog.prefixLen = Math.min(128, prefixLen + 1)
  adviceDialog.visible = true
}

async function loadAddressAdvice() {
  if (!subnetDrawer.subnet) return
  adviceDialog.loading = true
  try {
    const params = {}
    if (adviceDialog.poolId) params.pool_id = adviceDialog.poolId
    adviceDialog.ipResult = await getSubnetNextAvailableIp(subnetDrawer.subnet.id, params)
  } catch (error) {
    ElMessage.error(errorMessage(error, '查询可用地址失败'))
  } finally {
    adviceDialog.loading = false
  }
}

async function loadPrefixAdvice() {
  if (!subnetDrawer.subnet) return
  adviceDialog.loading = true
  try {
    adviceDialog.prefixResult = await getSubnetNextAvailablePrefix(subnetDrawer.subnet.id, {
      prefix_len: adviceDialog.prefixLen,
    })
  } catch (error) {
    ElMessage.error(errorMessage(error, '查询可用子前缀失败'))
  } finally {
    adviceDialog.loading = false
  }
}

async function openDeletePreview() {
  if (!subnetDrawer.subnet) return
  deletePreviewDialog.row = subnetDrawer.subnet
  deletePreviewDialog.result = null
  deletePreviewDialog.visible = true
  deletePreviewDialog.loading = true
  try {
    deletePreviewDialog.result = await getSubnetDeletePreview(subnetDrawer.subnet.id)
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除预检失败'))
  } finally {
    deletePreviewDialog.loading = false
  }
}

async function deleteAfterPreview() {
  const row = deletePreviewDialog.row
  if (!row) return
  try {
    await ElMessageBox.confirm(`确认删除前缀「${row.prefix}」？`, '删除前缀', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteIpamSubnet(row.id)
    ElMessage.success('前缀已删除')
    deletePreviewDialog.visible = false
    subnetDrawer.visible = false
    await loadSubnets()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除前缀失败'))
  }
}

async function loadIntegrity() {
  loading.integrity = true
  try {
    const data = await getIpamScopeIntegrity()
    Object.assign(integrity, emptyIntegrity(), data || {})
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载范围完整性失败'))
  } finally {
    loading.integrity = false
  }
}

function openSpaceDialog() {
  resetSpaceForm()
  spaceDialog.visible = true
}

function onSpaceKindChange(value) {
  if (value !== 'vrf') spaceDialog.form.vrf_id = ''
}

async function saveSpace() {
  if (!spaceDialog.form.name) return ElMessage.warning('请填写地址空间名称')
  if (spaceDialog.form.kind === 'vrf' && !spaceDialog.form.vrf_id) return ElMessage.warning('请选择 VRF')
  spaceDialog.saving = true
  try {
    await createIpamAddressSpace({ ...spaceDialog.form })
    ElMessage.success('地址空间已创建')
    spaceDialog.visible = false
    await loadOptions()
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建地址空间失败'))
  } finally {
    spaceDialog.saving = false
  }
}

function openSubnetDialog(row = null) {
  subnetDialog.id = row?.id || ''
  subnetDialog.form = {
    prefix: row?.prefix || '',
    address_space_id: row?.address_space_id || spaces.value[0]?.id || '',
    name: row?.name || '',
    site_id: row?.site_id || '',
    gateway: row?.gateway || '',
    network_type: row?.network_type || 'unclassified',
    status: row?.status || 'active',
    description: row?.description || '',
  }
  subnetDialog.visible = true
}

async function saveSubnet() {
  if (!subnetDialog.form.prefix) return ElMessage.warning('请填写前缀 CIDR')
  if (!subnetDialog.form.address_space_id) return ElMessage.warning('请选择地址空间')
  subnetDialog.saving = true
  try {
    const payload = { ...subnetDialog.form }
    if (!payload.site_id) delete payload.site_id
    if (subnetDialog.id) {
      await updateIpamSubnet(subnetDialog.id, payload)
    } else {
      await createIpamSubnet(payload)
    }
    ElMessage.success('前缀已保存')
    subnetDialog.visible = false
    await loadSubnets()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存前缀失败'))
  } finally {
    subnetDialog.saving = false
  }
}

async function removeSubnet(row) {
  try {
    await ElMessageBox.confirm(`确认删除前缀「${row.prefix}」？`, '删除前缀', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteIpamSubnet(row.id)
    ElMessage.success('前缀已删除')
    await loadSubnets()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除前缀失败'))
  }
}

function openAddressDialog() {
  addressDialog.form = {
    address: '',
    hostname: '',
    mac_address: '',
    device_type: '',
    purpose: '',
    description: '',
  }
  addressDialog.visible = true
}

async function saveAddress() {
  if (!subnetDrawer.subnet) return
  if (!addressDialog.form.address) return ElMessage.warning('请填写 IP 地址')
  addressDialog.saving = true
  try {
    await createSubnetAddress(subnetDrawer.subnet.id, { ...addressDialog.form })
    ElMessage.success('地址已登记')
    addressDialog.visible = false
    await Promise.all([loadAddresses(), loadSubnets()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '登记地址失败'))
  } finally {
    addressDialog.saving = false
  }
}

function openAllocateDialog() {
  allocateDialog.form = { hostname: '', device_type: '', purpose: '' }
  allocateDialog.visible = true
}

async function allocateAddress() {
  if (!subnetDrawer.subnet) return
  allocateDialog.saving = true
  try {
    const data = await allocateSubnetAddress(subnetDrawer.subnet.id, { ...allocateDialog.form })
    ElMessage.success(`已分配 ${data?.address || '地址'}`)
    allocateDialog.visible = false
    await Promise.all([loadAddresses(), loadSubnets()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '自动分配失败'))
  } finally {
    allocateDialog.saving = false
  }
}

async function releaseAddress(row) {
  try {
    await ElMessageBox.confirm(`确认释放地址 ${row.address}？`, '释放地址', { type: 'warning' })
  } catch {
    return
  }
  try {
    await releaseIpamAddress(row.id)
    ElMessage.success('地址已释放')
    await Promise.all([loadAddresses(), loadSubnets()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '释放地址失败'))
  }
}

async function removeAddress(row) {
  try {
    await ElMessageBox.confirm(`确认删除地址记录 ${row.address}？`, '删除地址', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteIpamAddress(row.id)
    ElMessage.success('地址记录已删除')
    await Promise.all([loadAddresses(), loadSubnets()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除地址失败'))
  }
}

async function searchEventDevices(keyword = '') {
  eventDeviceLoading.value = true
  try {
    const data = await listDevices({ search: keyword, page_size: 50 })
    eventDevices.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载设备列表失败'))
  } finally {
    eventDeviceLoading.value = false
  }
}

async function loadEvents() {
  loading.events = true
  try {
    const params = { page: eventFilters.page, page_size: eventFilters.page_size }
    if (eventForm.device_id) params.device_id = eventForm.device_id
    eventData.items = []
    eventData.total = 0
    const data = await listIpamEvents(params)
    eventData.items = data?.items || []
    eventData.total = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载事件触发记录失败'))
  } finally {
    loading.events = false
  }
}

function onEventSizeChange() {
  eventFilters.page = 1
  loadEvents()
}

async function submitEvent() {
  if (!eventForm.device_id) {
    ElMessage.warning('请先选择设备')
    return
  }
  if (eventForm.event_type === 'auto' && !eventForm.raw_message.trim()) {
    ElMessage.warning('自动识别事件类型时必须填写原始日志')
    return
  }
  eventSubmitting.value = true
  try {
    const payload = {
      device_id: eventForm.device_id,
      debounce_seconds: eventForm.debounce_seconds,
    }
    if (eventForm.event_type !== 'auto') payload.event_type = eventForm.event_type
    if (eventForm.raw_message.trim()) payload.raw_message = eventForm.raw_message.trim()
    const result = await ingestIpamEvent(payload)
    eventResult.value = result
    if (!result?.accepted) {
      ElMessage.warning(result?.reason || '事件未生效')
    } else if (result.debounced) {
      ElMessage.info('去抖窗口内，本次事件已跳过')
    } else {
      ElMessage.success('事件已生效并触发增量刷新')
    }
    eventFilters.page = 1
    await loadEvents()
  } catch (error) {
    ElMessage.error(errorMessage(error, '注入事件失败'))
  } finally {
    eventSubmitting.value = false
  }
}

onMounted(async () => {
  window.addEventListener('resize', resizeUtilizationTrend)
  await Promise.all([
    loadOptions(), loadSubnets(), loadClassification(), loadPools(), loadPoolPrefixes(),
    loadVlanGroups(), loadEvents(), loadUtilization(), loadIntegrity(),
  ])
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeUtilizationTrend)
  utilizationChart?.dispose()
  utilizationChart = null
})
</script>

<style scoped>
.utilization-summary-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
  padding: 4px 16px 16px;
}

.utilization-summary-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px 16px;
  border-radius: 10px;
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-blank);
}

.utilization-summary-item--success {
  border-color: var(--el-color-success-light-5);
  background: var(--el-color-success-light-9);
}

.utilization-summary-item--warning {
  border-color: var(--el-color-warning-light-5);
  background: var(--el-color-warning-light-9);
}

.utilization-summary-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.utilization-summary-value {
  font-size: 22px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.utilization-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  gap: 12px;
  padding: 0 16px;
}

.utilization-panel {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px 16px;
  border-radius: 10px;
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-blank);
}

.utilization-panel-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.utilization-panel-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-regular);
}

.utilization-chart {
  width: 100%;
  height: 240px;
}

@media (max-width: 1200px) {
  .utilization-summary-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .utilization-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 768px) {
  .utilization-summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.integrity-stats {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
  padding: 4px 16px 12px;
}

.integrity-stat {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-blank);
}

.integrity-stat-label {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.integrity-stat-value {
  font-size: 20px;
  font-weight: 600;
}

.integrity-blockers {
  margin: 12px 0 0;
  padding-left: 18px;
  color: var(--el-color-warning);
  font-size: 13px;
  line-height: 1.8;
}

@media (max-width: 1200px) {
  .integrity-stats {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .integrity-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.netops-hint-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  margin-bottom: 8px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.netops-hint-dot {
  flex: 0 0 auto;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--el-color-primary);
}

.event-result-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  margin-bottom: 8px;
  border-radius: 6px;
  background: var(--el-color-success-light-9);
  font-size: 12px;
}

.event-result-strip--muted {
  background: var(--el-fill-color-lighter);
}

.classification-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  margin-bottom: 8px;
  border-radius: 6px;
  background: var(--el-fill-color-lighter);
}

.classification-strip-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--el-text-color-regular);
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

.netops-tag-warning {
  margin-left: 6px;
  color: var(--el-color-warning);
  font-size: 12px;
}

.netops-drawer-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 16px 0 12px;
}

.netops-drawer-toolbar-spacer {
  flex: 1;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.netops-space-summary {
  margin: 12px 0;
  color: var(--el-text-color-regular);
  font-size: 13px;
}

.netops-space-form {
  margin-top: 12px;
}

.netops-space-table {
  margin-top: 12px;
}

.netops-vrf-targets {
  display: flex;
  gap: 16px;
  margin-top: 12px;
}

.netops-vrf-targets-col {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
</style>