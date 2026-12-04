<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><OfficeBuilding /></el-icon></span>
          <h2>网络 CMDB</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.sites }}</div>
        <div class="stat-label">站点</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.racks }}</div>
        <div class="stat-label">机架</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ stats.vlans }}</div>
        <div class="stat-label">VLAN</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ stats.vrfs }}</div>
        <div class="stat-label">VRF</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane label="站点" name="sites">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="siteFilters.q" clearable placeholder="搜索站点名称 / 编码" style="width: 240px" @keyup.enter="loadSites" />
              <el-button type="primary" @click="loadSites">查询</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button @click="exportSites">导出 CSV</el-button>
              <el-button v-if="canManage" @click="downloadSiteTemplate">下载模板</el-button>
              <el-button v-if="canManage" @click="openSiteImport">导入站点</el-button>
              <el-button v-if="canManage" type="primary" @click="openSiteDialog()">新建站点</el-button>
            </div>
          </div>
          <el-table v-loading="loading.sites" :data="sites" stripe>
            <el-table-column label="站点" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.site_name }}</span>
                  <span class="netops-device-sub">{{ row.site_code || row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="位置" min-width="180">
              <template #default="{ row }">{{ [row.country, row.state_province, row.city, row.district].filter(Boolean).join(' / ') || '-' }}</template>
            </el-table-column>
            <el-table-column prop="contact_name" label="联系人" width="120" />
            <el-table-column prop="contact_phone" label="联系电话" width="150" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">{{ row.status || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage" link type="primary" size="small" @click="openSiteDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeSite(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无站点" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="siteFilters.page" v-model:page-size="siteFilters.page_size" :total="siteTotal" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadSites" @size-change="loadSites" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="机架" name="racks">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="rackFilters.q" clearable placeholder="搜索机架 / 设备" style="width: 220px" @keyup.enter="loadRacks" />
              <el-select v-model="rackFilters.site_id" clearable placeholder="站点" style="width: 180px" filterable>
                <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
              </el-select>
              <el-select v-model="rackFilters.health" clearable placeholder="健康状态" style="width: 130px">
                <el-option label="健康" value="healthy" />
                <el-option label="部分异常" value="partial" />
                <el-option label="离线" value="offline" />
                <el-option label="未知" value="unknown" />
                <el-option label="空机架" value="empty" />
              </el-select>
              <el-button type="primary" @click="loadRacks">查询</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button @click="openRackHall()">三维编排</el-button>
              <el-button v-if="canManage" @click="openRackBatchDialog()">批量新建</el-button>
              <el-button v-if="canManage" type="primary" @click="openRackDialog()">新建机架</el-button>
            </div>
          </div>
          <el-table v-loading="loading.racks" :data="racks" stripe>
            <el-table-column label="机架" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ row.rack_code || row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="站点" min-width="150">
              <template #default="{ row }">{{ row.site_name || row.datacenter || '-' }}</template>
            </el-table-column>
            <el-table-column label="位置" min-width="150">
              <template #default="{ row }">{{ [row.floor, row.room, row.row].filter(Boolean).join(' / ') || '-' }}</template>
            </el-table-column>
            <el-table-column label="U 位" width="170">
              <template #default="{ row }">
                <el-progress :percentage="Math.min(100, Number(row.u_utilization_pct || 0))" :stroke-width="8" />
                <span class="netops-device-sub">{{ row.used_u || 0 }} / {{ row.total_u || 0 }}U</span>
              </template>
            </el-table-column>
            <el-table-column prop="device_count" label="设备" width="80" />
            <el-table-column label="健康" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="healthType(row.health_status)">{{ healthLabel(row.health_status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="190" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openRackLayout(row)">布局</el-button>
                <el-button v-if="canManage" link type="primary" size="small" @click="openRackDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeRack(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无机架" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="rackFilters.page" v-model:page-size="rackFilters.page_size" :total="rackTotal" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadRacks" @size-change="loadRacks" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="数据质量" name="rackQuality">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="rackQualityFilters.status" style="width: 130px" @change="resetRackQuality">
                <el-option label="未解决" value="open" />
                <el-option label="已解决" value="resolved" />
                <el-option label="全部" value="all" />
              </el-select>
              <el-select v-model="rackQualityFilters.severity" clearable placeholder="级别" style="width: 120px">
                <el-option label="严重" value="error" />
                <el-option label="提醒" value="warning" />
              </el-select>
              <el-select v-model="rackQualityFilters.issue_code" clearable placeholder="问题类型" style="width: 190px">
                <el-option v-for="item in qualityIssueCodeOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-select v-model="rackQualityFilters.rack_id" clearable filterable placeholder="机架" style="width: 200px">
                <el-option v-for="item in racks" :key="item.id" :label="item.name || item.id" :value="item.id" />
              </el-select>
              <el-button type="primary" @click="resetRackQuality">查询</el-button>
              <span class="netops-device-sub">
                未解决 {{ rackQuality.summary.open || 0 }} · 合计 {{ rackQuality.summary.total || 0 }}
                · 严重 {{ rackQuality.summary.by_severity?.error || 0 }}
              </span>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" :loading="loading.rackQuality" @click="runRackQualityAudit">执行审计</el-button>
            </div>
          </div>
          <el-table v-loading="loading.rackQuality" :data="rackQuality.items" stripe>
            <el-table-column label="问题" min-width="210">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ qualityCodeLabel(row.issue_code) }}</span>
                  <span class="netops-device-sub">{{ row.issue_code }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="级别" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.severity === 'error' ? 'danger' : 'warning'">
                  {{ row.severity === 'error' ? '严重' : '提醒' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="对象" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.entity_name || row.entity_id }}</span>
                  <span class="netops-device-sub">
                    {{ entityTypeLabel(row.entity_type) }}{{ row.rack_name ? ` · ${row.rack_name}` : '' }}
                  </span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="详情" min-width="220">
              <template #default="{ row }">{{ formatQualityDetails(row.details) }}</template>
            </el-table-column>
            <el-table-column label="发现时间" width="165">
              <template #default="{ row }">{{ formatDateTime(row.detected_at) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'resolved' ? 'success' : 'warning'" effect="plain">
                  {{ row.status === 'resolved' ? '已解决' : '未解决' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="110" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage && row.status === 'open'" link type="primary" @click="openQualityDialog(row)">处置</el-button>
                <span v-else-if="row.status === 'resolved'" class="netops-device-sub">{{ row.resolved_by || '已处理' }}</span>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无数据质量问题" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="rackQualityFilters.page" v-model:page-size="rackQualityFilters.page_size" :total="rackQuality.total" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadRackQuality" @size-change="resetRackQuality" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="资源检索" name="resources">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="resourceFilters.q" clearable placeholder="关键词" style="width: 200px" @keyup.enter="resetResources" />
              <el-select v-model="resourceFilters.search_field" style="width: 130px">
                <el-option v-for="item in resourceSearchFieldOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-select v-model="resourceFilters.search_mode" style="width: 110px">
                <el-option label="模糊" value="fuzzy" />
                <el-option label="精确" value="exact" />
              </el-select>
              <el-select v-model="resourceFilters.asset_type" style="width: 130px">
                <el-option label="全部类型" value="all" />
                <el-option label="网络设备" value="network_device" />
                <el-option label="服务器" value="server" />
              </el-select>
              <el-select v-model="resourceFilters.lifecycle_status" style="width: 130px">
                <el-option label="全部生命周期" value="all" />
                <el-option label="生产" value="production" />
                <el-option label="预发" value="staging" />
                <el-option label="维护中" value="maintenance" />
                <el-option label="已退役" value="retired" />
              </el-select>
              <el-select v-model="resourceFilters.tag_ids" multiple collapse-tags clearable placeholder="标签" style="width: 200px">
                <el-option v-for="item in resourceTagOptions" :key="item.id" :label="item.label_zh || item.label" :value="item.id" />
              </el-select>
              <el-button type="primary" @click="resetResources">查询</el-button>
              <span class="netops-device-sub">共 {{ resourceTotal }} 条</span>
            </div>
            <div class="workbench-card-actions">
              <el-button :loading="loading.fieldAuthority" @click="loadFieldAuthority">刷新字段权威</el-button>
              <el-button
                v-if="canManage"
                type="primary"
                plain
                :loading="loading.fieldBackfill"
                @click="runFieldBackfill"
              >回填字段权威</el-button>
            </div>
          </div>

          <div v-if="fieldAuthority.summary" class="resource-authority-card">
            <div class="resource-authority-head">
              <span class="resource-authority-title">字段权威质量</span>
              <span class="netops-device-sub">
                设备 {{ fieldAuthority.summary.devices || 0 }} · 接口 {{ fieldAuthority.summary.interfaces || 0 }}
                · 地址 {{ fieldAuthority.summary.ip_addresses || 0 }} · 链路 {{ fieldAuthority.summary.topology_links || 0 }}
                · 问题 {{ fieldAuthority.summary.issue_count || 0 }}
              </span>
              <el-tag size="small" type="info" effect="plain">{{ canManage ? '统计只读，回填需显式执行' : '只读统计' }}</el-tag>
            </div>
            <div v-if="fieldAuthority.issues?.length" class="resource-authority-issues">
              <el-tag
                v-for="item in fieldAuthority.issues.filter((entry) => entry.count > 0)"
                :key="item.code"
                size="small"
                type="warning"
                effect="plain"
              >{{ item.label }} {{ item.count }}</el-tag>
              <span v-if="!fieldAuthority.issues.some((entry) => entry.count > 0)" class="netops-device-sub">当前未发现字段权威问题</span>
            </div>
            <ul v-if="fieldAuthority.recommendations?.length" class="resource-authority-advice">
              <li v-for="(item, index) in fieldAuthority.recommendations" :key="index">{{ item }}</li>
            </ul>
          </div>

          <el-table v-loading="loading.resources" :data="resources" stripe>
            <el-table-column label="设备" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.hostname || row.device_id }}</span>
                  <span class="netops-device-sub">{{ row.site_name || row.site_code || '-' }}{{ row.platform ? ` · ${row.platform}` : '' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="资产" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.asset_tag || '-' }}</span>
                  <span class="netops-device-sub">{{ row.serial_number || row.asset_id || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="型号" min-width="170">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ [row.vendor, row.model].filter(Boolean).join(' ') || '-' }}</span>
                  <span class="netops-device-sub">{{ row.device_category || row.device_role || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="地址" min-width="160">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.management_ip || '-' }}</span>
                  <span class="netops-device-sub">{{ row.business_ip || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="150">
              <template #default="{ row }">
                <el-tag size="small" :type="row.online_status === 'online' ? 'success' : 'info'" effect="plain">
                  {{ row.online_status === 'online' ? '在线' : (row.online_status || '未知') }}
                </el-tag>
                <el-tag size="small" type="info" effect="plain" style="margin-left: 6px">
                  {{ lifecycleLabel(row.lifecycle_status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="接口 / 链路" width="110">
              <template #default="{ row }">{{ row.interface_count || 0 }} / {{ row.link_count || 0 }}</template>
            </el-table-column>
            <el-table-column label="标签" min-width="200">
              <template #default="{ row }">
                <template v-if="row.tags?.length">
                  <el-tag
                    v-for="tag in row.tags"
                    :key="tag.id"
                    size="small"
                    :color="tag.color || undefined"
                    effect="plain"
                    style="margin: 0 4px 4px 0"
                  >{{ tag.label_zh || tag.label || tag.code }}</el-tag>
                </template>
                <span v-else class="netops-device-sub">-</span>
              </template>
            </el-table-column>
            <template #empty><el-empty description="未检索到匹配资源" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="resourceFilters.page" v-model:page-size="resourceFilters.page_size" :total="resourceTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadResources" @size-change="resetResources" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="接口" name="interfaces">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="interfaceFilters.search" clearable placeholder="搜索接口 / 设备" style="width: 200px" @keyup.enter="resetInterfaces" />
              <el-select v-model="interfaceFilters.device_id" clearable filterable placeholder="设备" style="width: 220px">
                <el-option v-for="item in interfaceDeviceOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-select v-model="interfaceFilters.has_ip" clearable placeholder="地址状态" style="width: 130px">
                <el-option label="已配地址" value="true" />
                <el-option label="未配地址" value="false" />
              </el-select>
              <el-button type="primary" @click="resetInterfaces">查询</el-button>
              <span class="netops-device-sub">共 {{ interfaceTotal }} 条</span>
            </div>
            <div class="workbench-card-actions">
              <el-tag size="small" type="info" effect="plain">
                已配地址 {{ interfaceSummary.with_ip || 0 }} · UP {{ interfaceSummary.oper_up || 0 }} · 有链路 {{ interfaceSummary.with_links || 0 }}
              </el-tag>
              <el-button v-if="canManage" :loading="interfaceSync.loading" @click="startInterfaceSync">采集接口状态</el-button>
            </div>
          </div>
          <el-table v-loading="loading.interfaces" :data="interfaces" stripe>
            <el-table-column label="设备" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.device_hostname || row.device_id }}</span>
                  <span class="netops-device-sub">{{ row.device_ip || '-' }}{{ row.device_platform ? ` · ${row.device_platform}` : '' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="接口" min-width="190">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.interface_name }}</span>
                  <span class="netops-device-sub">{{ row.description || row.interface_type || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="地址" min-width="170">
              <template #default="{ row }">
                <span v-if="row.has_ip">{{ row.interface_ip || '-' }}{{ row.ip_prefix_length ? `/${row.ip_prefix_length}` : '' }}</span>
                <span v-else class="netops-device-sub">未配置</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="140">
              <template #default="{ row }">
                <el-tag size="small" :type="row.oper_status === 'up' ? 'success' : 'info'" effect="plain">
                  {{ row.oper_status || '-' }}
                </el-tag>
                <el-tag size="small" type="info" effect="plain" style="margin-left: 6px">
                  {{ row.admin_status || '-' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="角色" width="100">
              <template #default="{ row }">{{ interfaceRoleLabel(row.interface_role) }}</template>
            </el-table-column>
            <el-table-column label="监控阈值" width="150">
              <template #default="{ row }">
                <span class="netops-device-sub">
                  {{ formatPercent(row.utilization_warn_pct) }} / {{ formatPercent(row.utilization_high_pct) }} / {{ formatPercent(row.utilization_critical_pct) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="110" fixed="right">
              <template #default="{ row }">
                <el-button
                  v-if="canManage"
                  link
                  type="primary"
                  size="small"
                  :disabled="!row.profile_editable"
                  @click="openInterfaceProfile(row)"
                >阈值档案</el-button>
                <span v-else class="netops-device-sub">-</span>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无接口台账" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="interfaceFilters.page" v-model:page-size="interfaceFilters.page_size" :total="interfaceTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadInterfaces" @size-change="resetInterfaces" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="VLAN" name="vlans">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="vlanFilters.q" clearable placeholder="搜索 VLAN 名称" style="width: 220px" @keyup.enter="loadVlans" />
              <el-select v-model="vlanFilters.site_id" clearable placeholder="站点" style="width: 180px" filterable>
                <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
              </el-select>
              <el-select v-model="vlanFilters.status" clearable placeholder="状态" style="width: 130px">
                <el-option label="启用" value="active" />
                <el-option label="停用" value="inactive" />
              </el-select>
              <el-button type="primary" @click="loadVlans">查询</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button :loading="vlanExport.loading" @click="exportVlanInventory">导出清单</el-button>
              <el-button v-if="canManage" :loading="vlanReconcile.loading" @click="runVlanReconcile">重算目录</el-button>
              <el-button v-if="canManage" type="primary" @click="openVlanDialog()">新建 VLAN</el-button>
            </div>
          </div>
          <el-table v-loading="loading.vlans" :data="vlans" stripe>
            <el-table-column prop="vlan_id" label="VLAN ID" width="110" />
            <el-table-column prop="name" label="名称" min-width="180" />
            <el-table-column label="站点" min-width="150">
              <template #default="{ row }">{{ row.site_name || row.site_code || '-' }}</template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">{{ row.status || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="discovery_source" label="来源" width="120" />
            <el-table-column label="操作" width="290" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openVlanDetails(row)">端口与终端</el-button>
                <el-button link type="primary" size="small" @click="openVlanEvidence(row)">来源证据</el-button>
                <el-button v-if="canManage" link type="primary" size="small" @click="openVlanDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeVlan(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无 VLAN" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="vlanFilters.page" v-model:page-size="vlanFilters.page_size" :total="vlanTotal" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadVlans" @size-change="loadVlans" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="业务归属" name="bindings">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="bindingFilters.q" clearable placeholder="搜索业务系统 / 部门 / 负责人 / VLAN" style="width: 250px" @keyup.enter="resetBindings" />
              <el-select v-model="bindingFilters.site_id" clearable placeholder="站点" style="width: 170px" filterable>
                <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
              </el-select>
              <el-select v-model="bindingFilters.vrf_id" clearable placeholder="VRF" style="width: 160px" filterable>
                <el-option v-for="item in vrfs" :key="item.id" :label="item.vrf_name || item.id" :value="item.id" />
              </el-select>
              <el-input v-model="bindingFilters.vlan_id" clearable placeholder="VLAN ID" style="width: 110px" @keyup.enter="resetBindings" />
              <el-select v-model="bindingFilters.status" clearable placeholder="状态" style="width: 120px">
                <el-option label="启用" value="active" />
                <el-option label="规划中" value="planned" />
                <el-option label="已退役" value="retired" />
              </el-select>
              <el-button type="primary" @click="resetBindings">查询</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" type="primary" @click="openBindingDialog()">新建归属</el-button>
            </div>
          </div>
          <el-table v-loading="loading.bindings" :data="bindings" stripe>
            <el-table-column label="业务系统" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.business_system }}</span>
                  <span class="netops-device-sub">{{ row.description || '未填写描述' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="VLAN" width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">VLAN {{ row.vlan_id }}</span>
                  <span class="netops-device-sub">{{ row.vlan_name || row.site_name || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="范围" min-width="180">
              <template #default="{ row }">
                {{ row.site_name || row.site_code || '全局' }}<span v-if="row.vrf_name"> · {{ row.vrf_name }}</span>
              </template>
            </el-table-column>
            <el-table-column label="部门 / 负责人" min-width="160">
              <template #default="{ row }">{{ [row.department, row.owner].filter(Boolean).join(' / ') || '-' }}</template>
            </el-table-column>
            <el-table-column label="等级" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.business_level === 'P1' ? 'danger' : row.business_level === 'P2' ? 'warning' : 'info'" effect="plain">
                  {{ row.business_level || '-' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'active' ? 'success' : row.status === 'retired' ? 'info' : 'warning'" effect="plain">
                  {{ bindingStatusLabel(row.status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage" link type="primary" @click="openBindingDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" @click="removeBinding(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无 VLAN 业务归属" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="bindingFilters.page" v-model:page-size="bindingFilters.page_size" :total="bindingTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadBindings" @size-change="resetBindings" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="VRF" name="vrfs">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="vrfFilters.q" clearable placeholder="搜索 VRF / RD / 描述" style="width: 240px" @keyup.enter="loadVrfs" />
              <el-button type="primary" @click="loadVrfs">查询</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" type="primary" @click="openVrfDialog()">新建 VRF</el-button>
            </div>
          </div>
          <el-table v-loading="loading.vrfs" :data="vrfs" stripe>
            <el-table-column label="VRF" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.vrf_name }}</span>
                  <span class="netops-device-sub">{{ row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="rd" label="RD" width="160" />
            <el-table-column prop="description" label="描述" min-width="220" />
            <el-table-column prop="tenant_id" label="租户" width="150" />
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage" link type="primary" size="small" @click="openVrfDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeVrf(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无 VRF" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="vrfFilters.page" v-model:page-size="vrfFilters.page_size" :total="vrfTotal" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @current-change="loadVrfs" @size-change="loadVrfs" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="设备类型" name="deviceTypes">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="deviceTypeFilters.q" clearable placeholder="搜索厂商 / 型号 / 角色" style="width: 240px" @keyup.enter="loadDeviceTypes" />
              <el-button type="primary" @click="loadDeviceTypes">查询</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" type="primary" @click="openDeviceTypeDialog()">新建设备类型</el-button>
            </div>
          </div>
          <el-table v-loading="loading.deviceTypes" :data="deviceTypes" stripe>
            <el-table-column label="型号" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.model }}</span>
                  <span class="netops-device-sub">{{ row.vendor || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="device_role" label="角色" width="130" />
            <el-table-column label="U 高 / 功率" width="150">
              <template #default="{ row }">{{ row.u_height || 0 }}U / {{ row.power_watts || 0 }}W</template>
            </el-table-column>
            <el-table-column prop="depth_class" label="深度" width="100" />
            <el-table-column prop="description" label="描述" min-width="200" />
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage" link type="primary" size="small" @click="openDeviceTypeDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeDeviceType(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无设备类型" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="deviceTypeFilters.page" v-model:page-size="deviceTypeFilters.page_size" :total="deviceTypeTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadDeviceTypes" @size-change="loadDeviceTypes" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="机架类型" name="rackTypes">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="rackTypeFilters.q" clearable placeholder="搜索名称 / 厂商 / 型号" style="width: 240px" @keyup.enter="loadRackTypes" />
              <el-button type="primary" @click="loadRackTypes">查询</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" type="primary" @click="openRackTypeDialog()">新建机架类型</el-button>
            </div>
          </div>
          <el-table v-loading="loading.rackTypes" :data="rackTypes" stripe>
            <el-table-column label="名称" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ [row.vendor, row.model].filter(Boolean).join(' ') || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="total_u" label="U 数" width="80" />
            <el-table-column label="尺寸" width="150">
              <template #default="{ row }">{{ row.width_mm || 0 }} × {{ row.depth_mm || 0 }} mm</template>
            </el-table-column>
            <el-table-column label="承重 / 功率" width="170">
              <template #default="{ row }">{{ row.max_weight_kg || 0 }} kg / {{ row.power_capacity_watts || 0 }} W</template>
            </el-table-column>
            <el-table-column label="挂载策略" width="120">
              <template #default="{ row }">{{ mountPolicyLabel(row.mount_policy) }}</template>
            </el-table-column>
            <el-table-column prop="description" label="描述" min-width="180" show-overflow-tooltip />
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage" link type="primary" size="small" @click="openRackTypeDialog(row)">编辑</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeRackType(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无机架类型" :image-size="80" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="rackTypeFilters.page" v-model:page-size="rackTypeFilters.page_size" :total="rackTypeTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadRackTypes" @size-change="loadRackTypes" />
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="siteDialog.visible" :title="siteDialog.id ? '编辑站点' : '新建站点'" width="560px">
      <el-form label-width="92px">
        <el-form-item label="站点名称"><el-input v-model="siteDialog.form.site_name" /></el-form-item>
        <el-form-item label="城市"><el-input v-model="siteDialog.form.city" /></el-form-item>
        <el-form-item label="地址"><el-input v-model="siteDialog.form.address" /></el-form-item>
        <el-form-item label="联系人"><el-input v-model="siteDialog.form.contact_name" /></el-form-item>
        <el-form-item label="联系电话"><el-input v-model="siteDialog.form.contact_phone" /></el-form-item>
        <el-form-item label="状态">
          <el-select v-model="siteDialog.form.status" style="width: 100%">
            <el-option label="启用" value="active" />
            <el-option label="停用" value="inactive" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="siteDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="siteDialog.saving" @click="saveSite">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="siteImportDialog.visible" title="批量导入站点" width="760px" destroy-on-close>
      <div class="site-import-hint">
        使用 UTF-8 CSV，站点名称为必填列，单次最多 2000 行 / 5 MB；文件内或台账内重名站点会在写入前被拒绝。
      </div>
      <div class="site-import-toolbar">
        <el-button :loading="siteImportDialog.templateLoading" @click="downloadSiteTemplate">下载模板</el-button>
        <el-upload
          v-model:file-list="siteImportDialog.files"
          :auto-upload="false"
          :limit="1"
          accept=".csv"
          :on-change="onSiteImportFileChange"
          :on-remove="onSiteImportFileRemove"
          :on-exceed="onSiteImportExceed"
        >
          <el-button>选择 CSV 文件</el-button>
        </el-upload>
      </div>
      <div v-if="siteImportDialog.result" class="site-import-result">
        <el-alert
          :type="siteImportDialog.result.failed ? 'warning' : 'success'"
          :closable="false"
          show-icon
          :title="siteImportSummary"
        />
        <div v-if="siteImportDialog.result.errors?.length" class="site-import-error-head">
          <span>失败明细</span>
          <el-button link type="primary" size="small" @click="downloadSiteImportErrors">下载错误清单</el-button>
        </div>
        <el-table v-if="siteImportDialog.result.errors?.length" :data="siteImportDialog.result.errors" size="small" max-height="240">
          <el-table-column prop="row" label="行号" width="70" />
          <el-table-column prop="site_name" label="站点名称" min-width="140" />
          <el-table-column prop="message" label="原因" min-width="240" show-overflow-tooltip />
        </el-table>
      </div>
      <template #footer>
        <el-button @click="siteImportDialog.visible = false">关闭</el-button>
        <el-button :disabled="!siteImportDialog.file" :loading="siteImportDialog.saving === 'dry'" @click="submitSiteImport(true)">仅校验</el-button>
        <el-button type="primary" :disabled="!siteImportDialog.file" :loading="siteImportDialog.saving === 'run'" @click="submitSiteImport(false)">开始导入</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="rackDialog.visible" :title="rackDialog.id ? '编辑机架' : '新建机架'" width="600px">
      <el-form label-width="100px">
        <el-form-item label="机架名称"><el-input v-model="rackDialog.form.name" /></el-form-item>
        <el-form-item label="所属站点">
          <el-select v-model="rackDialog.form.site_id" filterable style="width: 100%">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="机架类型">
          <el-select v-model="rackDialog.form.rack_type_id" clearable filterable placeholder="可选，按类型预填尺寸" style="width: 100%" @change="onRackTypeChange">
            <el-option v-for="item in rackTypes" :key="item.id" :label="`${item.name}${item.total_u ? ` · ${item.total_u}U` : ''}`" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="机架编码"><el-input v-model="rackDialog.form.rack_code" placeholder="留空自动生成" /></el-form-item>
        <el-form-item label="楼层"><el-input v-model="rackDialog.form.floor" /></el-form-item>
        <el-form-item label="机房"><el-input v-model="rackDialog.form.room" /></el-form-item>
        <el-form-item label="列"><el-input v-model="rackDialog.form.row" /></el-form-item>
        <el-form-item label="U 数"><el-input-number v-model="rackDialog.form.total_u" :min="1" :max="100" /></el-form-item>
        <el-form-item label="功率上限"><el-input-number v-model="rackDialog.form.power_capacity_watts" :min="0" :step="500" /></el-form-item>
        <el-form-item label="状态">
          <el-select v-model="rackDialog.form.status" style="width: 100%">
            <el-option label="启用" value="active" />
            <el-option label="停用" value="inactive" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="rackDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="rackDialog.saving" @click="saveRack">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="rackBatchDialog.visible" title="批量新建机架" width="960px">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="单次最多 50 个机架，任一行失败整体回滚"
        description="可先勾选「仅校验」确认站点、U 数与类型可用，再取消勾选正式创建。"
        style="margin-bottom: 12px"
      />
      <el-table :data="rackBatchDialog.rows" size="small" stripe>
        <el-table-column label="名称" min-width="130">
          <template #default="{ row }"><el-input v-model="row.name" placeholder="必填" /></template>
        </el-table-column>
        <el-table-column label="站点" min-width="150">
          <template #default="{ row }">
            <el-select v-model="row.site_id" filterable style="width: 100%" placeholder="必填">
              <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="机架类型" min-width="140">
          <template #default="{ row }">
            <el-select v-model="row.rack_type_id" filterable clearable style="width: 100%" placeholder="可选">
              <el-option v-for="item in rackTypes" :key="item.id" :label="item.name" :value="item.id" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="楼层" width="90">
          <template #default="{ row }"><el-input v-model="row.floor" /></template>
        </el-table-column>
        <el-table-column label="机房" width="100">
          <template #default="{ row }"><el-input v-model="row.room" /></template>
        </el-table-column>
        <el-table-column label="列" width="80">
          <template #default="{ row }"><el-input v-model="row.row" /></template>
        </el-table-column>
        <el-table-column label="U 数" width="100">
          <template #default="{ row }"><el-input-number v-model="row.total_u" :min="1" :max="100" controls-position="right" style="width: 100%" /></template>
        </el-table-column>
        <el-table-column label="功率" width="110">
          <template #default="{ row }"><el-input-number v-model="row.power_capacity_watts" :min="0" :step="500" controls-position="right" style="width: 100%" /></template>
        </el-table-column>
        <el-table-column label="" width="60">
          <template #default="{ $index }">
            <el-button link type="danger" :disabled="rackBatchDialog.rows.length <= 1" @click="rackBatchDialog.rows.splice($index, 1)">移除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-button link type="primary" style="margin-top: 8px" @click="addRackBatchRow">+ 添加一行</el-button>
      <template #footer>
        <el-checkbox v-model="rackBatchDialog.dryRun" style="margin-right: 12px">仅校验（不落库）</el-checkbox>
        <el-button @click="rackBatchDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="rackBatchDialog.saving" @click="submitRackBatch">执行</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="rackLayout.visible" :title="`机架布局 · ${rackLayout.rack?.name || ''}`" size="72%">
      <div v-loading="rackLayout.loading">
        <el-descriptions :column="4" border size="small">
          <el-descriptions-item label="站点">{{ rackLayout.rack?.site_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="位置">{{ [rackLayout.rack?.floor, rackLayout.rack?.room, rackLayout.rack?.row].filter(Boolean).join(' / ') || '-' }}</el-descriptions-item>
          <el-descriptions-item label="U 数">{{ rackLayout.rack?.total_u || '-' }}</el-descriptions-item>
          <el-descriptions-item label="占用 / 可用">{{ rackLayout.rack?.total_used || 0 }} / {{ rackLayout.rack?.available_u || 0 }} U</el-descriptions-item>
          <el-descriptions-item label="功率占用">{{ rackLayout.rack?.power_used_watts || 0 }} W</el-descriptions-item>
          <el-descriptions-item label="功率上限">{{ rackLayout.rack?.power_capacity_watts || '-' }} W</el-descriptions-item>
          <el-descriptions-item label="数据质量">{{ qualityLabel(rackLayout.rack?.data_quality?.status) }}</el-descriptions-item>
          <el-descriptions-item label="布局版本">{{ rackLayout.rack?.meta?.layout_revision ?? '-' }}</el-descriptions-item>
        </el-descriptions>

        <div class="netops-drawer-toolbar">
          <span class="netops-drawer-title netops-drawer-title--inline">U 位视图</span>
          <span class="netops-device-sub">拖动设备到目标 U 位即可调整安装位置</span>
          <div class="netops-drawer-toolbar-spacer" />
          <el-button size="small" @click="openRackQualityFromDrawer">数据质量</el-button>
          <el-button v-if="canManage" size="small" :loading="rackLayout.auditing" @click="auditCurrentRackQuality">审计本机架</el-button>
          <el-button v-if="canManage" size="small" @click="openBatchDialog">批量上架</el-button>
          <el-button v-if="canManage" type="primary" size="small" @click="openInstallDialog">上架设备</el-button>
        </div>

        <div class="rack-u-grid">
          <div v-for="row in rackRows" :key="row.u" class="rack-u-row">
            <span class="rack-u-label">U{{ row.u }}</span>
            <div
              v-for="face in ['front', 'rear']"
              :key="face"
              class="rack-u-cell"
              :class="{
                'rack-u-cell--hover': dragHover === `${face}-${row.u}`,
                'rack-u-cell--busy': row[face].length,
              }"
              @dragover.prevent="dragHover = `${face}-${row.u}`"
              @dragleave="dragHover = ''"
              @drop.prevent="dropDevice(row, face)"
            >
              <div
                v-for="dev in row[face]"
                :key="`${dev.id}-${row.u}`"
                class="rack-device-chip"
                :class="{ 'rack-device-chip--draggable': canManage, 'rack-device-chip--continues': Number(dev.start_u) !== row.u }"
                :draggable="canManage"
                @dragstart="onDragStart(dev)"
                @dragend="onDragEnd"
                @click="openPorts(dev)"
              >
                <template v-if="Number(dev.start_u) === row.u">
                  {{ dev.name }}
                  <span v-if="Number(dev.height_u) > 1" class="rack-device-chip-sub">{{ dev.height_u }}U</span>
                </template>
                <template v-else>↕</template>
              </div>
              <span v-if="!row[face].length" class="rack-u-empty">{{ face === 'front' ? '前' : '后' }}</span>
            </div>
          </div>
        </div>
        <el-empty v-if="!rackRows.length" description="机架未设置 U 数" :image-size="70" />

        <template v-if="nonUDevices.length">
          <h4 class="netops-drawer-title">非 U 位设备</h4>
          <div class="rack-non-u">
            <el-tag v-for="dev in nonUDevices" :key="dev.id" size="small" type="info">
              {{ dev.name }} · {{ dev.mount_kind || 'unknown' }}
            </el-tag>
          </div>
        </template>

        <h4 class="netops-drawer-title">机架设备</h4>
        <el-table :data="rackLayout.devices" size="small" stripe>
          <el-table-column prop="name" label="设备" min-width="180" />
          <el-table-column prop="start_u" label="起始 U" width="90" />
          <el-table-column prop="height_u" label="高度" width="80" />
          <el-table-column prop="position" label="安装面" width="100" />
          <el-table-column label="视觉资产" width="150">
            <template #default="{ row }">
              <el-button
                v-if="row.resolved_asset_key"
                link
                type="primary"
                size="small"
                @click="openRackAssets(); resolveRackAsset(row)"
              >
                {{ rackAssetFidelityLabels[row.asset_resolution_level] || row.asset_resolution_level }}
                <span class="rack-asset-inline">{{ row.asset_available ? '可渲染' : '程序化' }}</span>
              </el-button>
              <span v-else>-</span>
            </template>
          </el-table-column>
          <el-table-column label="端口" width="90">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="openPorts(row)">档案</el-button>
            </template>
          </el-table-column>
          <el-table-column prop="asset_id" label="资产 ID" min-width="150" />
          <el-table-column v-if="canManage" label="操作" width="90" fixed="right">
            <template #default="{ row }">
              <el-button link type="danger" size="small" @click="removeRackDevice(row)">下架</el-button>
            </template>
          </el-table-column>
          <template #empty><el-empty description="机架内暂无设备" :image-size="70" /></template>
        </el-table>
      </div>
    </el-drawer>

    <el-drawer v-model="rackHall.visible" :title="`机架三维编排${rackHall.siteName ? ` · ${rackHall.siteName}` : ''}`" size="94%">
      <div v-loading="rackHall.loading">
        <div class="netops-drawer-toolbar">
          <span class="netops-drawer-title netops-drawer-title--inline">机房机柜视图</span>
          <span class="netops-device-sub">拖动机柜内设备到另一机柜的 U 位即可加入迁移批次；同机柜内调整请用布局视图</span>
          <div class="netops-drawer-toolbar-spacer" />
          <el-checkbox v-model="rackHall.perspective">透视</el-checkbox>
          <el-button size="small" @click="openRackUCheck">U 位校验</el-button>
          <el-button size="small" @click="openRackAssets">资产目录</el-button>
          <el-button size="small" @click="loadRackHall">刷新</el-button>
        </div>
        <el-alert
          v-if="rackHall.errors.length"
          type="error"
          :closable="false"
          show-icon
          title="编排校验未通过"
          style="margin-bottom: 12px"
        >
          <div v-for="item in rackHall.errors" :key="`${item.index}-${item.error}`">
            第 {{ item.index }} 条：{{ item.error }}{{ item.details?.message ? ` · ${item.details.message}` : '' }}
          </div>
        </el-alert>
        <el-alert
          v-if="rackHall.truncated"
          type="info"
          :closable="false"
          show-icon
          :title="`共 ${rackHall.total} 个机架，当前仅展示前 ${rackHall.racks.length} 个；可按站点或搜索词缩小范围后重开`"
          style="margin-bottom: 12px"
        />
        <div class="rack-hall" :class="{ 'rack-hall--perspective': rackHall.perspective }">
          <div v-for="rack in rackHall.racks" :key="rack.id" class="rack-hall-cabinet">
            <div class="rack-hall-head">
              <strong>{{ rack.name }}</strong>
              <span>{{ [rack.floor, rack.room, rack.row].filter(Boolean).join(' / ') || rack.site_name || '-' }}</span>
              <span>{{ rack.total_used || 0 }} / {{ rack.total_u || 0 }} U</span>
            </div>
            <div class="rack-hall-faces">
              <span>前</span>
              <span>后</span>
            </div>
            <div
              class="rack-hall-grid"
              :style="{ gridTemplateRows: `repeat(${rack.total_u || 42}, 11px)` }"
              @dragover.prevent="onHallDragOver(rack, $event)"
              @drop.prevent="dropHallDevice(rack, $event)"
            >
              <template v-for="face in ['front', 'rear']" :key="`${rack.id}-${face}`">
                <div
                  v-for="u in (Number(rack.total_u) || 0)"
                  :key="`${rack.id}-${face}-${u}`"
                  class="rack-hall-slot"
                  :class="{
                    'rack-hall-slot--rear': face === 'rear',
                    'rack-hall-slot--hover': hallHover === `${rack.id}-${face}-${u}`,
                  }"
                  :style="{ gridColumn: face === 'front' ? 1 : 2, gridRow: `${(rack.total_u || 0) - u + 1} / span 1` }"
                />
              </template>
              <div
                v-for="dev in hallUDevices(rack)"
                :key="`${rack.id}-${dev.id}`"
                class="rack-hall-device"
                :class="{ 'rack-hall-device--draggable': canManage, 'rack-hall-device--rear': dev.position === 'rear' }"
                :draggable="canManage"
                :style="hallDeviceStyle(rack, dev)"
                :title="`${dev.name} · U${dev.start_u} · ${dev.height_u}U${assetBadge(dev) ? ` · ${assetBadge(dev)}` : ''}`"
                @dragstart="onHallDragStart(dev, rack)"
                @dragend="onHallDragEnd"
              >
                <span>{{ dev.name }}</span>
                <i
                  v-if="dev.resolved_asset_key"
                  class="rack-hall-asset-dot"
                  :class="{ 'rack-hall-asset-dot--ready': dev.asset_available }"
                />
              </div>
            </div>
          </div>
          <el-empty v-if="!rackHall.racks.length" description="没有可编排的机架" :image-size="70" />
        </div>

        <div v-if="canViewTopology" class="netops-detail-section">
          <div class="netops-detail-head">
            <span>跨柜链路{{ rackHall.crossRackSummary ? `（${rackHall.crossRackSummary.linkCount}）` : '' }}</span>
            <el-button link type="primary" size="small" :loading="rackHall.crossRackLoading" @click="loadHallCrossRackLinks">刷新</el-button>
          </div>
          <el-alert
            v-if="rackHall.crossRackError"
            type="warning"
            :closable="false"
            show-icon
            :title="rackHall.crossRackError"
          />
          <div v-else-if="rackHall.crossRackSummary" class="netops-device-sub" style="margin-bottom: 8px">
            覆盖 {{ rackHall.crossRackSummary.pairCount }} 组机架、{{ rackHall.crossRackSummary.linkCount }} 条已发现物理链路{{ rackHall.crossRackSummary.truncated ? `，仅展示前 ${HALL_CROSS_RACK_MAX_ROWS} 条` : '' }}
          </div>
          <el-table v-loading="rackHall.crossRackLoading" :data="rackHall.crossRackLinks" size="small" max-height="240">
            <el-table-column prop="source_rack" label="源机架" min-width="120" show-overflow-tooltip />
            <el-table-column label="源设备" min-width="170" show-overflow-tooltip>
              <template #default="{ row }">{{ row.source_device }} · {{ row.source_port }}</template>
            </el-table-column>
            <el-table-column prop="target_rack" label="目标机架" min-width="120" show-overflow-tooltip />
            <el-table-column label="目标设备" min-width="170" show-overflow-tooltip>
              <template #default="{ row }">{{ row.target_device }} · {{ row.target_port }}</template>
            </el-table-column>
            <el-table-column prop="state" label="状态" width="110" />
            <template #empty>
              <el-empty
                :description="rackHall.crossRackLoading ? '正在加载跨柜链路' : '当前机架间没有已发现的物理链路'"
                :image-size="60"
              />
            </template>
          </el-table>
        </div>

        <div class="netops-drawer-toolbar">
          <span class="netops-drawer-title netops-drawer-title--inline">迁移批次</span>
          <span class="netops-device-sub">{{ rackHall.pending.length }} 条待提交</span>
          <div class="netops-drawer-toolbar-spacer" />
          <el-button size="small" :disabled="!rackHall.pending.length" @click="resetRackHall">重置</el-button>
          <el-button size="small" :disabled="!rackHall.pending.length || !canManage" :loading="rackHall.validating" @click="validateRackHall">仅校验</el-button>
          <el-button type="primary" size="small" :disabled="!rackHall.pending.length || !canManage" :loading="rackHall.saving" @click="submitRackHall">提交编排</el-button>
        </div>
        <el-table :data="rackHall.pending" size="small" stripe>
          <el-table-column prop="name" label="设备" min-width="150" />
          <el-table-column prop="from_rack_name" label="原机架" min-width="130" />
          <el-table-column prop="to_rack_name" label="目标机架" min-width="130" />
          <el-table-column label="目标 U 位" width="110">
            <template #default="{ row }">U{{ row.start_u }} · {{ row.height_u }}U</template>
          </el-table-column>
          <el-table-column label="安装面" width="90">
            <template #default="{ row }">{{ row.position === 'rear' ? '后面' : '前面' }}</template>
          </el-table-column>
          <el-table-column label="" width="80">
            <template #default="{ $index }">
              <el-button link type="danger" size="small" @click="removeHallMove($index)">移除</el-button>
            </template>
          </el-table-column>
          <template #empty><el-empty description="拖动机柜内设备加入迁移批次" :image-size="60" /></template>
        </el-table>
      </div>
    </el-drawer>

    <el-dialog v-model="rackUCheck.visible" title="U 位占用校验" width="560px">
      <el-form label-width="96px">
        <el-form-item label="机架">
          <el-select v-model="rackUCheck.form.rack_ref" filterable placeholder="选择机架" style="width: 100%">
            <el-option
              v-for="rack in rackHall.racks"
              :key="rack.id"
              :label="rack.rack_code ? `${rack.name} · ${rack.rack_code}` : rack.name"
              :value="String(rack.id)"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="起始 U">
          <el-input-number v-model="rackUCheck.form.start_u" :min="1" :max="200" controls-position="right" style="width: 100%" />
        </el-form-item>
        <el-form-item label="占用高度">
          <el-input-number v-model="rackUCheck.form.u_height" :min="1" :max="100" controls-position="right" style="width: 100%" />
        </el-form-item>
        <el-form-item label="安装面">
          <el-select v-model="rackUCheck.form.position" style="width: 100%">
            <el-option label="前面板" value="front" />
            <el-option label="后面板" value="rear" />
            <el-option label="全深" value="full_depth" />
          </el-select>
        </el-form-item>
        <el-form-item label="挂载方式">
          <el-select v-model="rackUCheck.form.mount_kind" style="width: 100%">
            <el-option label="U 位安装" value="u_mount" />
            <el-option label="零 U 安装" value="zero_u" />
            <el-option label="侧挂" value="side_mount" />
            <el-option label="落地" value="floor" />
          </el-select>
        </el-form-item>
      </el-form>
      <el-alert
        v-if="rackUCheck.result"
        :type="rackUCheck.result.valid ? 'success' : 'error'"
        :closable="false"
        show-icon
        :title="rackUCheck.result.valid ? 'U 位可用' : `U 位不可用：${rackUCheck.result.reason || '存在占用冲突'}`"
        style="margin-bottom: 12px"
      />
      <el-descriptions v-if="rackUCheck.result" :column="2" border size="small">
        <el-descriptions-item label="机架">{{ rackUCheck.result.rack_name || rackUCheck.result.rack_id }}</el-descriptions-item>
        <el-descriptions-item label="机架编码">{{ rackUCheck.result.rack_code || '-' }}</el-descriptions-item>
        <el-descriptions-item label="范围">U{{ rackUCheck.result.start_u }} · {{ rackUCheck.result.u_height }}U</el-descriptions-item>
        <el-descriptions-item label="安装面">{{ rackUCheck.result.position }}</el-descriptions-item>
      </el-descriptions>
      <ul v-if="rackUCheck.result?.warnings?.length" class="rack-ucheck-warnings">
        <li v-for="(item, index) in rackUCheck.result.warnings" :key="index">{{ item }}</li>
      </ul>
      <template #footer>
        <el-button @click="rackUCheck.visible = false">关闭</el-button>
        <el-button type="primary" :loading="rackUCheck.loading" @click="runRackUCheck">校验</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="rackAsset.visible" title="机架视觉资产目录" width="1080px">
      <div class="netops-drawer-toolbar">
        <el-input v-model="rackAsset.filters.vendor" clearable placeholder="厂商（如 h3c）" style="width: 180px" />
        <el-input v-model="rackAsset.filters.device_type" clearable placeholder="设备类型（如 switch）" style="width: 200px" />
        <el-select v-model="rackAsset.filters.status" clearable placeholder="发布状态" style="width: 140px">
          <el-option label="草稿" value="draft" />
          <el-option label="待审" value="review" />
          <el-option label="已发布" value="approved" />
          <el-option label="已弃用" value="deprecated" />
        </el-select>
        <el-button type="primary" size="small" @click="loadRackAssets">查询</el-button>
        <div class="netops-drawer-toolbar-spacer" />
        <el-input v-model="rackAsset.resolveModel" clearable placeholder="按型号试算，如 S6800-54QF" style="width: 240px" />
        <el-button size="small" :loading="rackAsset.resolveLoading" @click="resolveRackAsset()">试算</el-button>
      </div>
      <div v-if="rackAsset.summary" class="rack-asset-summary">
        <span>共 {{ rackAsset.summary.total }} 个资产</span>
        <span>可渲染 {{ rackAsset.summary.available }}</span>
        <span>厂商 {{ (rackAsset.summary.vendors || []).join(' / ') || '-' }}</span>
        <span>类型 {{ (rackAsset.summary.device_types || []).join(' / ') || '-' }}</span>
      </div>
      <el-alert
        v-if="rackAsset.resolve"
        type="info"
        :closable="true"
        show-icon
        style="margin-bottom: 12px"
        :title="`${rackAsset.resolve.asset_key} · ${rackAsset.resolve.fidelity_label || rackAsset.resolve.fidelity} · ${rackAsset.resolve.available ? '可渲染 GLB' : '程序化回退'}`"
        @close="rackAsset.resolve = null"
      >
        <div>请求：{{ [rackAsset.resolve.request?.vendor, rackAsset.resolve.request?.model, rackAsset.resolve.request?.device_type].filter(Boolean).join(' / ') || '-' }}</div>
        <div>系列 {{ rackAsset.resolve.family || '-' }} · 渲染策略 {{ rackAsset.resolve.render_strategy || '-' }} · 状态 {{ rackAsset.resolve.status_label || rackAsset.resolve.status || '-' }}</div>
        <div v-if="rackAsset.resolve.fallback_reason">回退原因：{{ rackAsset.resolve.fallback_reason }}</div>
        <div>公开路径：{{ rackAsset.resolve.asset_url || '无（尚未发布 GLB）' }}</div>
      </el-alert>
      <el-table v-loading="rackAsset.loading" :data="rackAsset.items" size="small" stripe max-height="480">
        <el-table-column prop="asset_key" label="资产键" min-width="200" />
        <el-table-column prop="vendor" label="厂商" width="100" />
        <el-table-column prop="family" label="系列" min-width="150" />
        <el-table-column prop="device_type" label="类型" width="120" />
        <el-table-column label="型号" width="100">
          <template #default="{ row }">{{ row.model_count }}{{ row.models_truncated ? '+' : '' }}</template>
        </el-table-column>
        <el-table-column label="高度" width="80">
          <template #default="{ row }">{{ row.height_u ? `${row.height_u}U` : '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">{{ row.status_label || row.status || '-' }}</template>
        </el-table-column>
        <el-table-column label="可渲染" width="90">
          <template #default="{ row }">
            <el-tag :type="row.available ? 'success' : 'info'" size="small">{{ row.available ? '是' : '否' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="resolveRackAsset({ model: (row.exact_models || [])[0] || row.family, vendor: row.vendor, device_type: row.device_type, height_u: row.height_u, model_key: row.asset_key })">试算</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="没有匹配的视觉资产" :image-size="70" /></template>
      </el-table>
    </el-dialog>

    <el-dialog v-model="batchDialog.visible" title="批量上架" width="920px">
      <el-alert
        v-if="batchDialog.errors.length"
        type="error"
        :closable="false"
        show-icon
        title="批量操作未执行"
        style="margin-bottom: 12px"
      >
        <div v-for="item in batchDialog.errors" :key="`${item.index}-${item.error}`">
          第 {{ item.index }} 条：{{ item.error }}{{ item.details?.message ? ` · ${item.details.message}` : '' }}
        </div>
      </el-alert>
      <el-table :data="batchDialog.rows" size="small" stripe>
        <el-table-column label="#" width="45">
          <template #default="{ $index }">{{ $index + 1 }}</template>
        </el-table-column>
        <el-table-column label="设备名称" min-width="140">
          <template #default="{ row }"><el-input v-model="row.name" placeholder="设备名称" /></template>
        </el-table-column>
        <el-table-column label="设备类型" min-width="170">
          <template #default="{ row }">
            <el-select v-model="row.device_type_id" filterable style="width: 100%" placeholder="选择类型">
              <el-option v-for="item in deviceTypes" :key="item.id" :label="`${item.vendor || ''} ${item.model || ''}`.trim() || item.id" :value="item.id" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="起始 U" width="100">
          <template #default="{ row }"><el-input-number v-model="row.start_u" :min="1" :max="rackLayout.rack?.total_u || 100" controls-position="right" style="width: 100%" /></template>
        </el-table-column>
        <el-table-column label="高度" width="90">
          <template #default="{ row }"><el-input-number v-model="row.height_u" :min="1" :max="20" controls-position="right" style="width: 100%" /></template>
        </el-table-column>
        <el-table-column label="安装面" width="100">
          <template #default="{ row }">
            <el-select v-model="row.position" style="width: 100%">
              <el-option label="前面" value="front" />
              <el-option label="后面" value="rear" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="资产 ID" min-width="150">
          <template #default="{ row }"><el-input v-model="row.asset_id" placeholder="用于幂等去重" /></template>
        </el-table-column>
        <el-table-column label="" width="60">
          <template #default="{ $index }">
            <el-button link type="danger" :disabled="batchDialog.rows.length <= 1" @click="batchDialog.rows.splice($index, 1)">移除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-button link type="primary" style="margin-top: 8px" @click="addBatchRow">+ 添加一行</el-button>
      <template #footer>
        <el-checkbox v-model="batchDialog.dryRun" style="margin-right: 12px">仅校验（不落库）</el-checkbox>
        <el-button @click="batchDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="batchDialog.saving" @click="submitBatch">执行</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="portDialog.visible" :title="`端口档案 · ${portDialog.device?.name || ''}`" width="820px">
      <div v-loading="portDialog.loading">
        <el-descriptions :column="4" border size="small">
          <el-descriptions-item label="端口总数">{{ portDialog.profile?.total_ports || 0 }}</el-descriptions-item>
          <el-descriptions-item label="在线">{{ portDialog.profile?.up_count || 0 }}</el-descriptions-item>
          <el-descriptions-item label="离线">{{ portDialog.profile?.down_count || 0 }}</el-descriptions-item>
          <el-descriptions-item label="采样时间">{{ portDialog.profile?.sampled_at || '-' }}</el-descriptions-item>
        </el-descriptions>
        <el-table :data="portDialog.profile?.ports || []" size="small" stripe max-height="420" style="margin-top: 12px">
          <el-table-column prop="name" label="接口" min-width="170" />
          <el-table-column prop="short_name" label="简称" width="110" />
          <el-table-column prop="port_type" label="类型" width="90" />
          <el-table-column label="速率" width="100">
            <template #default="{ row }">{{ row.speed_mbps ? `${row.speed_mbps} Mbps` : '-' }}</template>
          </el-table-column>
          <el-table-column label="状态" width="80">
            <template #default="{ row }">
              <el-tag size="small" :type="row.oper_status === 'up' ? 'success' : 'info'">{{ row.oper_status }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="入 / 出" width="150">
            <template #default="{ row }">{{ formatBps(row.in_bps) }} / {{ formatBps(row.out_bps) }}</template>
          </el-table-column>
          <el-table-column prop="description" label="描述" min-width="160" />
          <template #empty><el-empty description="暂无接口观测数据" :image-size="70" /></template>
        </el-table>
      </div>
    </el-dialog>

    <el-drawer v-model="vlanEvidence.visible" :title="vlanEvidenceTitle" size="640px">
      <div v-loading="vlanEvidence.loading" class="vlan-evidence">
        <div class="vlan-evidence-head">
          <el-tag :type="vlanEvidence.live ? 'success' : 'info'" effect="plain">
            {{ vlanEvidence.live ? '仍有实时来源' : '已无实时来源' }}
          </el-tag>
          <span class="vlan-evidence-sub">
            设备 {{ vlanEvidence.deviceCount }} 台 · 证据 {{ vlanEvidence.total }} 条
          </span>
        </div>
        <div class="vlan-evidence-sources">
          <el-tag v-for="item in vlanEvidence.sources" :key="item.source" effect="plain" size="small">
            {{ item.label }} {{ item.count }}
          </el-tag>
          <span v-if="!vlanEvidence.sources.length" class="vlan-evidence-sub">暂无观测来源</span>
        </div>
        <el-table :data="vlanEvidence.items" stripe size="small">
          <el-table-column prop="hostname" label="设备" min-width="150">
            <template #default="{ row }">{{ row.hostname || row.device_id }}</template>
          </el-table-column>
          <el-table-column label="证据来源" width="150">
            <template #default="{ row }">{{ evidenceSourceLabel(row.source) }}</template>
          </el-table-column>
          <el-table-column prop="interface_name" label="接口 / VLAN 名称" min-width="160" />
          <el-table-column prop="observed_at" label="最近观测" width="170" />
          <template #empty><el-empty description="暂无观测证据" :image-size="70" /></template>
        </el-table>
        <div class="netops-pagination">
          <el-pagination
            v-model:current-page="vlanEvidence.page"
            v-model:page-size="vlanEvidence.pageSize"
            :total="vlanEvidence.total"
            :page-sizes="[20, 50, 100]"
            layout="total, sizes, prev, pager, next"
            @current-change="loadVlanEvidence"
            @size-change="reloadVlanEvidence"
          />
        </div>
      </div>
    </el-drawer>

    <el-drawer v-model="vlanDetail.visible" :title="vlanDetailTitle" size="760px">
      <div v-loading="vlanDetail.loading" class="vlan-evidence">
        <div class="vlan-evidence-head">
          <el-tag v-if="vlanDetail.data.observed_only" type="warning" effect="plain">仅观测</el-tag>
          <el-tag type="info" effect="plain">端口 {{ vlanDetail.data.meta.port_count }}</el-tag>
          <el-tag v-if="vlanDetail.data.meta.undocumented_port_count" type="warning" effect="plain">
            无描述端口 {{ vlanDetail.data.meta.undocumented_port_count }}
          </el-tag>
          <el-tag type="info" effect="plain">ARP {{ vlanDetail.data.meta.arp_count }}</el-tag>
          <el-tag type="info" effect="plain">MAC {{ vlanDetail.data.meta.mac_count }}</el-tag>
          <span class="vlan-evidence-sub">{{ vlanDetailGeneratedAt }}</span>
        </div>
        <div class="vlan-evidence-sources">
          <el-tag v-if="vlanDetail.data.meta.interface_collected_at" effect="plain" size="small">
            接口采集 {{ vlanDetail.data.meta.interface_collected_at }}
          </el-tag>
          <el-tag v-if="vlanDetail.data.meta.arp_collected_at" effect="plain" size="small">
            ARP 采集 {{ vlanDetail.data.meta.arp_collected_at }}
          </el-tag>
          <el-tag v-if="vlanDetail.data.meta.mac_collected_at" effect="plain" size="small">
            MAC 采集 {{ vlanDetail.data.meta.mac_collected_at }}
          </el-tag>
          <el-tag v-if="vlanDetail.data.meta.endpoint_last_seen_at" effect="plain" size="small">
            终端最近观测 {{ vlanDetail.data.meta.endpoint_last_seen_at }}
          </el-tag>
        </div>
        <div class="netops-drawer-title">接入端口</div>
        <el-table :data="vlanDetail.data.port_detail_rows" stripe size="small">
          <el-table-column label="设备" min-width="150">
            <template #default="{ row }">
              <div class="netops-device-cell">
                <span class="netops-device-name">{{ row.device_hostname || row.device_id || '-' }}</span>
                <span class="netops-device-sub">{{ row.device_ip || '-' }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="interface_name" label="接口" width="130" />
          <el-table-column prop="description" label="描述" min-width="140" />
          <el-table-column prop="port_mode" label="端口模式" width="100" />
          <el-table-column prop="tagging" label="打标" width="90" />
          <el-table-column label="来源" width="140">
            <template #default="{ row }">{{ evidenceSourceLabel(row.source) }}</template>
          </el-table-column>
          <template #empty><el-empty description="暂无接入端口" :image-size="70" /></template>
        </el-table>
        <div class="netops-drawer-title">ARP / MAC 终端</div>
        <el-table :data="vlanDetail.data.endpoint_details" stripe size="small">
          <el-table-column prop="source" label="来源" width="80" />
          <el-table-column prop="ip_address" label="地址" width="140" />
          <el-table-column prop="mac_address" label="MAC" width="160" />
          <el-table-column prop="interface_name" label="接口" width="120" />
          <el-table-column label="设备" min-width="130">
            <template #default="{ row }">{{ row.device_hostname || row.device_ip || '-' }}</template>
          </el-table-column>
          <el-table-column prop="last_updated" label="最近更新" width="170" />
          <template #empty><el-empty description="暂无终端明细" :image-size="70" /></template>
        </el-table>
      </div>
    </el-drawer>

    <el-dialog v-model="vlanDialog.visible" :title="vlanDialog.id ? '编辑 VLAN' : '新建 VLAN'" width="520px">
      <el-form label-width="90px">
        <el-form-item label="VLAN ID"><el-input-number v-model="vlanDialog.form.vlan_id" :min="1" :max="4094" /></el-form-item>
        <el-form-item label="名称"><el-input v-model="vlanDialog.form.name" /></el-form-item>
        <el-form-item label="站点">
          <el-select v-model="vlanDialog.form.site_id" clearable filterable style="width: 100%">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="vlanDialog.form.status" style="width: 100%">
            <el-option label="启用" value="active" />
            <el-option label="停用" value="inactive" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="vlanDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="vlanDialog.saving" @click="saveVlan">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="bindingDialog.visible" :title="bindingDialog.id ? '编辑 VLAN 业务归属' : '新建 VLAN 业务归属'" width="560px">
      <el-form label-width="100px">
        <el-form-item label="站点">
          <el-select v-model="bindingDialog.form.site_id" clearable filterable style="width: 100%">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="VRF">
          <el-select v-model="bindingDialog.form.vrf_id" clearable filterable style="width: 100%">
            <el-option v-for="item in vrfs" :key="item.id" :label="item.vrf_name || item.id" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="VLAN ID">
          <el-input-number v-model="bindingDialog.form.vlan_id" :min="1" :max="4094" />
          <span class="netops-device-sub" style="margin-left: 10px">须为同站点已存在的 VLAN</span>
        </el-form-item>
        <el-form-item label="业务系统" required>
          <el-input v-model="bindingDialog.form.business_system" maxlength="160" show-word-limit />
        </el-form-item>
        <el-form-item label="部门"><el-input v-model="bindingDialog.form.department" maxlength="128" /></el-form-item>
        <el-form-item label="负责人"><el-input v-model="bindingDialog.form.owner" maxlength="128" /></el-form-item>
        <el-form-item label="业务等级">
          <el-select v-model="bindingDialog.form.business_level" style="width: 100%">
            <el-option label="P1" value="P1" />
            <el-option label="P2" value="P2" />
            <el-option label="P3" value="P3" />
            <el-option label="P4" value="P4" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="bindingDialog.form.status" style="width: 100%">
            <el-option label="启用" value="active" />
            <el-option label="规划中" value="planned" />
            <el-option label="已退役" value="retired" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="bindingDialog.form.description" type="textarea" :rows="3" maxlength="500" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="bindingDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="bindingDialog.saving" @click="saveBinding">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="vrfDialog.visible" :title="vrfDialog.id ? '编辑 VRF' : '新建 VRF'" width="520px">
      <el-form label-width="90px">
        <el-form-item label="VRF 名称"><el-input v-model="vrfDialog.form.vrf_name" /></el-form-item>
        <el-form-item label="RD"><el-input v-model="vrfDialog.form.rd" placeholder="如 65000:100" /></el-form-item>
        <el-form-item label="描述"><el-input v-model="vrfDialog.form.description" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="vrfDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="vrfDialog.saving" @click="saveVrf">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="deviceTypeDialog.visible" :title="deviceTypeDialog.id ? '编辑设备类型' : '新建设备类型'" width="560px">
      <el-form label-width="100px">
        <el-form-item label="厂商"><el-input v-model="deviceTypeDialog.form.vendor" /></el-form-item>
        <el-form-item label="型号"><el-input v-model="deviceTypeDialog.form.model" /></el-form-item>
        <el-form-item label="设备角色"><el-input v-model="deviceTypeDialog.form.device_role" placeholder="switch / router / server" /></el-form-item>
        <el-form-item label="U 高"><el-input-number v-model="deviceTypeDialog.form.u_height" :min="0" :max="100" /></el-form-item>
        <el-form-item label="功率 (W)"><el-input-number v-model="deviceTypeDialog.form.power_watts" :min="0" :step="50" /></el-form-item>
        <el-form-item label="深度">
          <el-select v-model="deviceTypeDialog.form.depth_class" style="width: 100%">
            <el-option label="全深" value="full" />
            <el-option label="半深" value="half" />
            <el-option label="未知" value="unknown" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述"><el-input v-model="deviceTypeDialog.form.description" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="deviceTypeDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="deviceTypeDialog.saving" @click="saveDeviceType">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="rackTypeDialog.visible" :title="rackTypeDialog.id ? '编辑机架类型' : '新建机架类型'" width="560px">
      <el-form label-width="100px">
        <el-form-item label="名称"><el-input v-model="rackTypeDialog.form.name" placeholder="例如 标准 42U 服务器机柜" /></el-form-item>
        <el-form-item label="厂商"><el-input v-model="rackTypeDialog.form.vendor" /></el-form-item>
        <el-form-item label="型号"><el-input v-model="rackTypeDialog.form.model" /></el-form-item>
        <el-form-item label="U 数"><el-input-number v-model="rackTypeDialog.form.total_u" :min="1" :max="100" /></el-form-item>
        <el-form-item label="宽度 (mm)"><el-input-number v-model="rackTypeDialog.form.width_mm" :min="100" :max="2000" :step="50" /></el-form-item>
        <el-form-item label="深度 (mm)"><el-input-number v-model="rackTypeDialog.form.depth_mm" :min="100" :max="3000" :step="50" /></el-form-item>
        <el-form-item label="最大承重"><el-input-number v-model="rackTypeDialog.form.max_weight_kg" :min="0" :max="100000" :step="50" /></el-form-item>
        <el-form-item label="功率上限"><el-input-number v-model="rackTypeDialog.form.power_capacity_watts" :min="0" :max="1000000" :step="500" /></el-form-item>
        <el-form-item label="挂载策略">
          <el-select v-model="rackTypeDialog.form.mount_policy" style="width: 100%">
            <el-option label="仅前面板" value="front_only" />
            <el-option label="前后挂载" value="front_rear" />
            <el-option label="全深度" value="full_depth" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述"><el-input v-model="rackTypeDialog.form.description" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="rackTypeDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="rackTypeDialog.saving" @click="saveRackType">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="installDialog.visible" title="机架上架设备" width="560px">
      <el-form label-width="110px">
        <el-form-item label="设备名称"><el-input v-model="installDialog.form.name" /></el-form-item>
        <el-form-item label="设备类型">
          <el-select v-model="installDialog.form.device_type_id" filterable style="width: 100%">
            <el-option
              v-for="item in deviceTypes"
              :key="item.id"
              :label="`${item.vendor || ''} ${item.model}`"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="起始 U"><el-input-number v-model="installDialog.form.start_u" :min="1" :max="100" /></el-form-item>
        <el-form-item label="安装面">
          <el-select v-model="installDialog.form.position" style="width: 100%">
            <el-option label="前面板" value="front" />
            <el-option label="后面板" value="rear" />
            <el-option label="全深" value="full_depth" />
          </el-select>
        </el-form-item>
        <el-form-item label="资产 ID"><el-input v-model="installDialog.form.asset_id" /></el-form-item>
        <el-form-item label="序列号"><el-input v-model="installDialog.form.serial_number" /></el-form-item>
        <el-form-item label="状态">
          <el-select v-model="installDialog.form.status" style="width: 100%">
            <el-option label="启用" value="active" />
            <el-option label="停用" value="inactive" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="installDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="installDialog.saving" @click="saveInstall">上架</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="interfaceProfileDialog.visible" title="接口监控阈值档案" width="560px">
      <div class="netops-device-cell">
        <span class="netops-device-name">{{ interfaceProfileDialog.row?.interface_name }}</span>
        <span class="netops-device-sub">
          {{ interfaceProfileDialog.row?.device_hostname || interfaceProfileDialog.row?.device_id }}
          {{ interfaceProfileDialog.row?.interface_ip ? ` · ${interfaceProfileDialog.row.interface_ip}` : '' }}
        </span>
      </div>
      <el-alert
        type="info"
        :closable="false"
        show-icon
        style="margin: 12px 0"
        title="阈值仅影响监控告警口径，不修改接口本身；告警 < 高水位 < 严重，且均在 0–100 之间。"
      />
      <el-form label-width="110px">
        <el-form-item label="接口角色">
          <el-select v-model="interfaceProfileDialog.form.interface_role" style="width: 100%">
            <el-option v-for="item in interfaceRoleOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="告警阈值">
          <el-input-number v-model="interfaceProfileDialog.form.utilization_warn_pct" :min="0" :max="100" :precision="2" />
        </el-form-item>
        <el-form-item label="高水位阈值">
          <el-input-number v-model="interfaceProfileDialog.form.utilization_high_pct" :min="0" :max="100" :precision="2" />
        </el-form-item>
        <el-form-item label="严重阈值">
          <el-input-number v-model="interfaceProfileDialog.form.utilization_critical_pct" :min="0" :max="100" :precision="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="interfaceProfileDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="interfaceProfileDialog.saving" @click="saveInterfaceProfile">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="interfaceSync.visible" title="接口状态采集" width="780px" @closed="stopInterfaceSyncPolling">
      <div class="netops-diff-meta">
        <span>{{ interfaceSync.job?.task_name || '接口状态采集' }}</span>
        <el-tag size="small" :type="interfaceSyncTagType">{{ interfaceSyncStatusLabel }}</el-tag>
        <span>进度 {{ interfaceSync.job?.progress ?? 0 }}%</span>
        <span>成功 {{ interfaceSync.job?.success_count || 0 }} · 失败 {{ interfaceSync.job?.failed_count || 0 }} / 共 {{ interfaceSync.job?.total_targets || 0 }}</span>
      </div>
      <el-alert
        v-if="interfaceSync.message"
        type="info"
        :closable="false"
        show-icon
        style="margin: 12px 0"
        :title="interfaceSync.message"
      />
      <el-alert
        v-if="interfaceSync.job?.targets_truncated"
        type="warning"
        :closable="false"
        show-icon
        style="margin-bottom: 12px"
        title="目标过多，仅展示前 100 台设备的进度。"
      />
      <el-table v-loading="interfaceSync.polling && !interfaceSync.job" :data="interfaceSync.job?.targets || []" size="small" stripe max-height="420">
        <el-table-column label="设备" min-width="170">
          <template #default="{ row }">
            <span class="netops-device-name">{{ row.target_hostname || row.target_id }}</span>
            <span class="netops-device-sub">{{ row.target_ip || '' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="interfaceSyncTagTypeOf(row.status)">{{ interfaceSyncStatusLabelOf(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="开始" width="170">
          <template #default="{ row }">{{ formatDateTime(row.started_at) }}</template>
        </el-table-column>
        <el-table-column label="结束" width="170">
          <template #default="{ row }">{{ formatDateTime(row.finished_at) }}</template>
        </el-table-column>
        <el-table-column label="失败原因" min-width="200" show-overflow-tooltip>
          <template #default="{ row }">{{ row.error_message || '-' }}</template>
        </el-table-column>
        <template #empty><el-empty description="暂无采集目标" :image-size="80" /></template>
      </el-table>
      <template #footer>
        <el-button :loading="interfaceSync.polling" @click="refreshInterfaceSync">刷新</el-button>
        <el-button type="primary" @click="interfaceSync.visible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="qualityDialog.visible" title="处置数据质量问题" width="540px">
      <div class="netops-device-cell">
        <span class="netops-device-name">{{ qualityCodeLabel(qualityDialog.row?.issue_code) }}</span>
        <span class="netops-device-sub">
          {{ qualityDialog.row?.entity_name || qualityDialog.row?.entity_id }}
          {{ qualityDialog.row?.rack_name ? ` · ${qualityDialog.row.rack_name}` : '' }}
        </span>
      </div>
      <el-alert
        type="info"
        :closable="false"
        show-icon
        style="margin: 12px 0"
        title="标记解决只关闭该问题记录，不会修改机架、设备或资产数据；请先在台账中修复后再关闭。"
      />
      <el-input
        v-model="qualityDialog.note"
        type="textarea"
        :rows="3"
        maxlength="2000"
        show-word-limit
        placeholder="处置说明（写入问题记录与事件墙）"
      />
      <template #footer>
        <el-button @click="qualityDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="qualityDialog.saving" @click="saveQualityResolve">标记已解决</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { OfficeBuilding } from '@element-plus/icons-vue'
import {
  auditRackQuality,
  auditRackQualityByRack,
  backfillCmdbFieldAuthority,
  batchCreateCmdbRacks,
  batchRackDevices,
  createCmdbDeviceType,
  createCmdbRack,
  createCmdbRackType,
  createCmdbSite,
  createCmdbVlan,
  createCmdbVrf,
  createRackDevice,
  createVlanBusinessBinding,
  deleteCmdbDeviceType,
  deleteCmdbRack,
  deleteCmdbRackType,
  deleteCmdbSite,
  deleteCmdbVlan,
  deleteCmdbVrf,
  deleteRackDevice,
  deleteVlanBusinessBinding,
  downloadCmdbSiteImportTemplate,
  exportCmdbSites,
  exportCmdbVlans,
  getCmdbFieldAuthority,
  getCmdbInterfaceSync,
  getCmdbRackDeviceIndex,
  getCmdbRackLayout,
  getCmdbRacksHall,
  getCmdbVlanDetails,
  getCmdbVlanEvidence,
  getRackDevicePorts,
  getTopologyLinks,
  importCmdbSites,
  listCmdbDeviceTypes,
  listCmdbInterfaces,
  listCmdbRackTypes,
  listCmdbRacks,
  listCmdbResources,
  listCmdbSites,
  listCmdbVlans,
  listCmdbVrfs,
  listRackQualityIssues,
  listRackVisualAssets,
  listTagDefinitions,
  listVlanBusinessBindings,
  reconcileCmdbVlans,
  resolveRackQualityIssue,
  resolveRackVisualAsset,
  syncCmdbInterfaces,
  updateCmdbDeviceType,
  updateCmdbInterfaceMonitoringProfile,
  updateCmdbRack,
  updateCmdbRackType,
  updateCmdbSite,
  updateCmdbVlan,
  updateCmdbVrf,
  updateRackDevice,
  updateVlanBusinessBinding,
  validateRackPlacement,
  validateRackUPlacement,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.cmdb.manage'))
const canViewTopology = computed(() => authStore.hasPermission('netops.topology.view'))

const activeTab = ref('sites')
const stats = reactive({ sites: 0, racks: 0, vlans: 0, vrfs: 0 })
const loading = reactive({ sites: false, racks: false, vlans: false, vrfs: false, bindings: false, deviceTypes: false, rackTypes: false, rackQuality: false, resources: false, fieldAuthority: false, fieldBackfill: false, interfaces: false })
const loaded = reactive({ racks: false, vlans: false, vrfs: false, bindings: false, deviceTypes: false, rackTypes: false, rackQuality: false, resources: false, interfaces: false })

const sites = ref([])
const siteTotal = ref(0)
const siteFilters = reactive({ q: '', page: 1, page_size: 20 })

const racks = ref([])
const rackTotal = ref(0)
const rackFilters = reactive({ q: '', site_id: '', health: '', page: 1, page_size: 20 })

const vlans = ref([])
const vlanTotal = ref(0)
const vlanFilters = reactive({ q: '', site_id: '', status: '', page: 1, page_size: 20 })

const vrfs = ref([])
const vrfTotal = ref(0)
const vrfFilters = reactive({ q: '', page: 1, page_size: 20 })

const bindings = ref([])
const bindingTotal = ref(0)
const bindingFilters = reactive({
  q: '', site_id: '', vrf_id: '', vlan_id: '', status: '', page: 1, page_size: 20,
})

const deviceTypes = ref([])
const deviceTypeTotal = ref(0)
const deviceTypeFilters = reactive({ q: '', page: 1, page_size: 50 })

const rackTypes = ref([])
const rackTypeTotal = ref(0)
const rackTypeFilters = reactive({ q: '', page: 1, page_size: 50 })

const rackQuality = reactive({
  items: [], total: 0,
  summary: { total: 0, open: 0, by_code: {}, by_severity: {} },
})

const resources = ref([])
const resourceTotal = ref(0)
const resourceFilters = reactive({
  q: '', search_field: 'all', search_mode: 'fuzzy', asset_type: 'all',
  lifecycle_status: 'all', tag_ids: [], page: 1, page_size: 20,
})
const resourceSearchFieldOptions = [
  { value: 'all', label: '全部字段' },
  { value: 'hostname', label: '主机名' },
  { value: 'asset_tag', label: '资产标签' },
  { value: 'serial_number', label: '序列号' },
  { value: 'ip', label: '任意 IP' },
  { value: 'management_ip', label: '管理 IP' },
  { value: 'business_ip', label: '业务 IP' },
  { value: 'vendor', label: '厂商' },
  { value: 'model', label: '型号' },
  { value: 'platform', label: '平台' },
]
const resourceTagOptions = ref([])

const interfaces = ref([])
const interfaceTotal = ref(0)
const interfaceFilters = reactive({
  search: '', device_id: '', has_ip: '', page: 1, page_size: 20,
})
const interfaceDeviceOptions = ref([])
const interfaceSummary = reactive({ total: 0, with_ip: 0, oper_up: 0, with_links: 0 })
const interfaceRoleOptions = [
  { value: 'uplink', label: '上联' },
  { value: 'wan', label: '广域' },
  { value: 'transit', label: '传输' },
  { value: 'server', label: '服务器' },
  { value: 'storage', label: '存储' },
  { value: 'management', label: '管理' },
  { value: 'access', label: '接入' },
  { value: 'loopback', label: '环回' },
  { value: 'other', label: '其他' },
  { value: 'unclassified', label: '未分类' },
]
const interfaceProfileDialog = reactive({
  visible: false, saving: false, row: null,
  form: { interface_role: 'unclassified', utilization_warn_pct: 60, utilization_high_pct: 75, utilization_critical_pct: 90 },
})
const INTERFACE_SYNC_ACTIVE = ['queued', 'running']
const interfaceSyncStatusLabels = {
  queued: '排队中',
  running: '执行中',
  succeeded: '已完成',
  partially_failed: '部分失败',
  failed: '失败',
  cancelled: '已取消',
  timeout: '超时',
}
const interfaceSyncTagTypes = {
  queued: 'info',
  running: 'warning',
  succeeded: 'success',
  partially_failed: 'warning',
  failed: 'danger',
  cancelled: 'info',
  timeout: 'danger',
}
const interfaceSync = reactive({
  visible: false, loading: false, polling: false, jobId: '', job: null, message: '',
})
let interfaceSyncTimer = null

const interfaceSyncStatusLabel = computed(
  () => interfaceSyncStatusLabels[interfaceSync.job?.status] || interfaceSync.job?.status || '-',
)
const interfaceSyncTagType = computed(
  () => interfaceSyncTagTypes[interfaceSync.job?.status] || 'info',
)

const fieldAuthority = reactive({
  summary: null,
  issues: [],
  recommendations: [],
})
const rackQualityFilters = reactive({
  status: 'open', severity: '', issue_code: '', rack_id: '', page: 1, page_size: 20,
})
const qualityIssueCodeOptions = [
  { value: 'ASSET_NOT_FOUND', label: '关联资产不存在' },
  { value: 'DEVICE_TYPE_NOT_FOUND', label: '设备类型不存在' },
  { value: 'DUPLICATE_ASSET_INSTALLATION', label: '同一资产重复上架' },
  { value: 'LEGACY_LOCATION_CONFLICT', label: '旧位置投影冲突' },
  { value: 'POWER_FIELD_CONFLICT', label: '功率字段不一致' },
  { value: 'RACK_NOT_FOUND', label: '关联机架不存在' },
  { value: 'RACK_TYPE_NOT_FOUND', label: '机架类型不存在' },
  { value: 'SITE_SCOPE_MISSING', label: '站点范围缺失' },
  { value: 'UNKNOWN_HEIGHT', label: '设备高度未知' },
]
const qualityDialog = reactive({ visible: false, saving: false, row: null, note: '' })

const siteDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const siteImportDialog = reactive({
  visible: false,
  file: null,
  files: [],
  result: null,
  saving: '',
  templateLoading: false,
})
const siteImportSummary = computed(() => {
  const result = siteImportDialog.result
  if (!result) return ''
  if (result.dry_run) {
    return result.failed
      ? `校验完成：共 ${result.total} 行，${result.failed} 行有问题`
      : `校验通过：共 ${result.total} 行，可全部导入`
  }
  return `导入完成：共 ${result.total} 行，新增 ${result.imported}，失败 ${result.failed}`
})
const rackDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const rackBatchDialog = reactive({ visible: false, saving: false, dryRun: false, rows: [] })
const vlanDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const vlanEvidence = reactive({
  visible: false, loading: false, vlan: null, live: false, total: 0, deviceCount: 0,
  sources: [], items: [], page: 1, pageSize: 20,
})
const emptyVlanDetail = () => ({
  observed_only: false,
  port_detail_rows: [],
  endpoint_details: [],
  meta: {
    port_count: 0, undocumented_port_count: 0, arp_count: 0, mac_count: 0,
    endpoint_last_seen_at: '', interface_collected_at: '',
    arp_collected_at: '', mac_collected_at: '',
  },
  generated_at: '',
})
const vlanDetail = reactive({ visible: false, loading: false, vlan: null, data: emptyVlanDetail() })
const vlanExport = reactive({ loading: false })
const vlanReconcile = reactive({ loading: false })
const bindingDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const vrfDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const deviceTypeDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const rackTypeDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const installDialog = reactive({ visible: false, saving: false, form: {} })
const rackLayout = reactive({ visible: false, loading: false, auditing: false, rack: null, devices: [] })
const dragDeviceId = ref('')
const dragHover = ref('')
const batchDialog = reactive({ visible: false, saving: false, dryRun: false, errors: [], rows: [] })
const portDialog = reactive({ visible: false, loading: false, device: null, profile: null })
const rackHall = reactive({
  visible: false,
  loading: false,
  saving: false,
  validating: false,
  perspective: true,
  siteId: '',
  siteName: '',
  racks: [],
  base: [],
  pending: [],
  errors: [],
  total: 0,
  truncated: false,
  crossRackLoading: false,
  crossRackLinks: [],
  crossRackSummary: null,
  crossRackError: '',
})
const HALL_CROSS_RACK_MAX_ROWS = 300

const rackUCheck = reactive({
  visible: false,
  loading: false,
  result: null,
  form: { rack_ref: '', start_u: 1, u_height: 1, position: 'front', mount_kind: 'u_mount' },
})
const hallDrag = reactive({ deviceId: '', rackId: '' })
const hallHover = ref('')

const rackAsset = reactive({
  visible: false,
  loading: false,
  filters: { vendor: '', device_type: '', status: '' },
  items: [],
  summary: null,
  resolve: null,
  resolveLoading: false,
  resolveModel: '',
})
const rackAssetFidelityLabels = { exact: '精确型号', family: '同系列', vendor: '厂商通用', generic: '全局通用' }

const rackRows = computed(() => {
  const total = Number(rackLayout.rack?.total_u) || 0
  const devices = (rackLayout.devices || []).filter(
    (item) => (item.mount_kind || 'u_mount') === 'u_mount' && item.start_u,
  )
  const rows = []
  for (let u = total; u >= 1; u -= 1) {
    const cover = (face) => devices.filter((item) => {
      const position = item.position === 'rear' ? 'rear' : 'front'
      const start = Number(item.start_u)
      const height = Math.max(1, Number(item.height_u) || 1)
      return position === face && start <= u && u < start + height
    })
    rows.push({ u, front: cover('front'), rear: cover('rear') })
  }
  return rows
})

const nonUDevices = computed(() => (rackLayout.devices || []).filter(
  (item) => (item.mount_kind || 'u_mount') !== 'u_mount',
))

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

function qualityLabel(value) {
  return { complete: '完整', partial: '部分缺失', invalid: '存在冲突', empty: '空机架' }[value] || value || '-'
}

function qualityCodeLabel(value) {
  return qualityIssueCodeOptions.find((item) => item.value === value)?.label || value || '-'
}

function entityTypeLabel(value) {
  return { rack: '机架', rack_device: '机架设备', physical_asset: '资产' }[value] || value || '-'
}

function lifecycleLabel(value) {
  return {
    production: '生产',
    staging: '预发',
    maintenance: '维护中',
    retired: '已退役',
    decommissioned: '已下线',
  }[value] || value || '-'
}

function bindingStatusLabel(value) {
  return { active: '启用', planned: '规划中', retired: '已退役' }[value] || value || '-'
}

function mountPolicyLabel(value) {
  return { front_only: '仅前面板', front_rear: '前后挂载', full_depth: '全深度' }[value] || value || '-'
}

function formatQualityDetails(details) {
  if (!details || typeof details !== 'object') return '-'
  const text = Object.entries(details)
    .map(([key, value]) => `${key}: ${typeof value === 'object' && value !== null ? JSON.stringify(value) : value}`)
    .join('；')
  if (!text) return '-'
  return text.length > 160 ? `${text.slice(0, 160)}…` : text
}

function formatDateTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function formatBps(value) {
  const number = Number(value) || 0
  if (number >= 1e9) return `${(number / 1e9).toFixed(2)} Gbps`
  if (number >= 1e6) return `${(number / 1e6).toFixed(1)} Mbps`
  if (number >= 1e3) return `${(number / 1e3).toFixed(1)} Kbps`
  return `${number} bps`
}

function healthLabel(value) {
  return {
    healthy: '健康',
    partial: '部分异常',
    offline: '离线',
    unknown: '未知',
    empty: '空机架',
  }[value] || value || '-'
}

function healthType(value) {
  return { healthy: 'success', partial: 'warning', offline: 'danger', empty: 'info' }[value] || 'info'
}

async function loadStats() {
  const requests = [
    listCmdbSites({ page: 1, page_size: 1 }),
    listCmdbRacks({ page: 1, page_size: 1 }),
    listCmdbVlans({ page: 1, page_size: 1 }),
    listCmdbVrfs({ page: 1, page_size: 1 }),
  ]
  const results = await Promise.allSettled(requests)
  const keys = ['sites', 'racks', 'vlans', 'vrfs']
  results.forEach((result, index) => {
    if (result.status === 'fulfilled') {
      stats[keys[index]] = result.value?.total || 0
    }
  })
}

async function loadSites() {
  loading.sites = true
  try {
    const data = await listCmdbSites({ ...siteFilters })
    sites.value = data?.items || []
    siteTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载站点失败'))
  } finally {
    loading.sites = false
  }
}

async function loadRacks() {
  loading.racks = true
  try {
    const data = await listCmdbRacks({ ...rackFilters })
    racks.value = data?.items || []
    rackTotal.value = data?.total || 0
    stats.racks = data?.total || 0
    loaded.racks = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载机架失败'))
  } finally {
    loading.racks = false
  }
}

async function loadVlans() {
  loading.vlans = true
  try {
    const params = { ...vlanFilters }
    if (!params.status) delete params.status
    const data = await listCmdbVlans(params)
    vlans.value = data?.items || []
    vlanTotal.value = data?.total || 0
    stats.vlans = data?.total || 0
    loaded.vlans = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 VLAN 失败'))
  } finally {
    loading.vlans = false
  }
}

async function loadVrfs() {
  loading.vrfs = true
  try {
    const data = await listCmdbVrfs({ ...vrfFilters })
    vrfs.value = data?.items || []
    vrfTotal.value = data?.total || 0
    stats.vrfs = data?.total || 0
    loaded.vrfs = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 VRF 失败'))
  } finally {
    loading.vrfs = false
  }
}

async function loadResources() {
  loading.resources = true
  try {
    const params = {
      q: resourceFilters.q,
      search_field: resourceFilters.search_field,
      search_mode: resourceFilters.search_mode,
      asset_type: resourceFilters.asset_type,
      lifecycle_status: resourceFilters.lifecycle_status,
      page: resourceFilters.page,
      page_size: resourceFilters.page_size,
    }
    if (resourceFilters.tag_ids.length) params.tag_ids = resourceFilters.tag_ids.join(',')
    const data = await listCmdbResources(params)
    resources.value = data?.items || []
    resourceTotal.value = data?.total || 0
    loaded.resources = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载资源检索失败'))
  } finally {
    loading.resources = false
  }
}

function resetResources() {
  resourceFilters.page = 1
  loadResources()
}

async function loadInterfaces() {
  loading.interfaces = true
  try {
    const params = {
      page: interfaceFilters.page,
      page_size: interfaceFilters.page_size,
    }
    if (interfaceFilters.search) params.search = interfaceFilters.search
    if (interfaceFilters.device_id) params.device_id = interfaceFilters.device_id
    if (interfaceFilters.has_ip) params.has_ip = interfaceFilters.has_ip
    const data = await listCmdbInterfaces(params)
    interfaces.value = data?.items || []
    interfaceTotal.value = data?.total || 0
    Object.assign(interfaceSummary, data?.summary || {
      total: 0, with_ip: 0, oper_up: 0, with_links: 0,
    })
    if (data?.device_options?.length) interfaceDeviceOptions.value = data.device_options
    loaded.interfaces = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载接口台账失败'))
  } finally {
    loading.interfaces = false
  }
}

function resetInterfaces() {
  interfaceFilters.page = 1
  loadInterfaces()
}

function interfaceRoleLabel(value) {
  return interfaceRoleOptions.find((item) => item.value === value)?.label || value || '-'
}

function formatPercent(value) {
  const number = Number(value)
  return Number.isFinite(number) ? `${number}%` : '-'
}

function openInterfaceProfile(row) {
  interfaceProfileDialog.row = row
  interfaceProfileDialog.form = {
    interface_role: row.interface_role || 'unclassified',
    utilization_warn_pct: Number(row.utilization_warn_pct ?? 60),
    utilization_high_pct: Number(row.utilization_high_pct ?? 75),
    utilization_critical_pct: Number(row.utilization_critical_pct ?? 90),
  }
  interfaceProfileDialog.visible = true
}

async function saveInterfaceProfile() {
  const form = interfaceProfileDialog.form
  if (!(form.utilization_warn_pct < form.utilization_high_pct
    && form.utilization_high_pct < form.utilization_critical_pct)) {
    ElMessage.warning('利用率阈值必须满足 告警 < 高水位 < 严重')
    return
  }
  interfaceProfileDialog.saving = true
  try {
    const data = await updateCmdbInterfaceMonitoringProfile(
      interfaceProfileDialog.row.id, { ...form },
    )
    Object.assign(interfaceProfileDialog.row, data || {})
    ElMessage.success('监控阈值已更新')
    interfaceProfileDialog.visible = false
  } catch (error) {
    ElMessage.error(errorMessage(error, '更新监控阈值失败'))
  } finally {
    interfaceProfileDialog.saving = false
  }
}

async function loadResourceTags() {
  if (resourceTagOptions.value.length) return
  try {
    const data = await listTagDefinitions({ page: 1, page_size: 200 })
    resourceTagOptions.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载标签目录失败'))
  }
}

async function loadFieldAuthority() {
  loading.fieldAuthority = true
  try {
    const data = await getCmdbFieldAuthority()
    fieldAuthority.summary = data?.summary || null
    fieldAuthority.issues = data?.issues || []
    fieldAuthority.recommendations = data?.recommendations || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载字段权威质量失败'))
  } finally {
    loading.fieldAuthority = false
  }
}

async function runFieldBackfill() {
  try {
    await ElMessageBox.confirm(
      '将按唯一匹配关系补齐设备站点 ID、地址接口 ID 与链路源/目标接口 ID；存在多义匹配的记录会跳过，不回写任何口令或地址字段。',
      '回填字段权威',
      { type: 'warning', confirmButtonText: '执行回填' },
    )
  } catch {
    return
  }
  loading.fieldBackfill = true
  try {
    const payload = await backfillCmdbFieldAuthority()
    const details = (payload?.updated || [])
      .filter((item) => item.count > 0)
      .map((item) => `${item.label} ${item.count}`)
      .join('，')
    ElMessage.success(
      payload?.changed
        ? `回填完成：变更 ${payload.changed} 条（${details}）`
        : '回填完成：没有需要补齐的权威字段',
    )
    await loadFieldAuthority()
  } catch (error) {
    ElMessage.error(errorMessage(error, '回填字段权威失败'))
  } finally {
    loading.fieldBackfill = false
  }
}

async function onTabChange(name) {
  if (name === 'sites') return
  if (name === 'racks' && !loaded.racks) return loadRacks()
  if (name === 'resources') {
    loadResourceTags()
    if (!loaded.resources) loadResources()
    if (!fieldAuthority.summary) loadFieldAuthority()
    return
  }
  if (name === 'interfaces' && !loaded.interfaces) return loadInterfaces()
  if (name === 'vlans' && !loaded.vlans) return loadVlans()
  if (name === 'bindings') {
    if (!loaded.vrfs) loadVrfs()
    return loadBindings()
  }
  if (name === 'vrfs' && !loaded.vrfs) return loadVrfs()
  if (name === 'deviceTypes' && !loaded.deviceTypes) return loadDeviceTypes()
  if (name === 'rackTypes' && !loaded.rackTypes) return loadRackTypes()
  if (name === 'rackQuality') {
    if (!loaded.racks) loadRacks()
    if (!loaded.rackQuality) loadRackQuality()
  }
}

async function loadRackQuality() {
  loading.rackQuality = true
  try {
    const params = {
      status: rackQualityFilters.status,
      page: rackQualityFilters.page,
      page_size: rackQualityFilters.page_size,
    }
    if (rackQualityFilters.severity) params.severity = rackQualityFilters.severity
    if (rackQualityFilters.issue_code) params.issue_code = rackQualityFilters.issue_code
    if (rackQualityFilters.rack_id) params.rack_id = rackQualityFilters.rack_id
    const data = await listRackQualityIssues(params)
    rackQuality.items = data?.items || []
    rackQuality.total = data?.total || 0
    rackQuality.summary = data?.summary || { total: 0, open: 0, by_code: {}, by_severity: {} }
    loaded.rackQuality = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载机架数据质量问题失败'))
  } finally {
    loading.rackQuality = false
  }
}

function resetRackQuality() {
  rackQualityFilters.page = 1
  loadRackQuality()
}

async function runRackQualityAudit() {
  const scope = rackQualityFilters.rack_id
  try {
    await ElMessageBox.confirm(
      scope
        ? '将对当前筛选的机架重新执行数据质量审计，只更新问题清单，不修改机架或资产数据。'
        : '将对全部机架重新执行数据质量审计，只更新问题清单，不修改机架或资产数据。',
      '执行机架数据质量审计',
      { type: 'warning', confirmButtonText: '执行审计' },
    )
  } catch {
    return
  }
  loading.rackQuality = true
  try {
    const payload = await auditRackQuality(scope ? { rack_id: scope } : {})
    ElMessage.success(
      `审计完成：检查机架 ${payload?.racks_checked || 0} 个，发现 ${payload?.issues_detected || 0} 项`,
    )
    rackQualityFilters.page = 1
    await loadRackQuality()
  } catch (error) {
    ElMessage.error(errorMessage(error, '执行机架数据质量审计失败'))
  } finally {
    loading.rackQuality = false
  }
}

function openQualityDialog(row) {
  qualityDialog.row = row
  qualityDialog.note = ''
  qualityDialog.visible = true
}

async function saveQualityResolve() {
  const note = qualityDialog.note.trim()
  if (!note) return ElMessage.warning('请填写处置说明')
  qualityDialog.saving = true
  try {
    await resolveRackQualityIssue(qualityDialog.row.id, { resolution_note: note })
    ElMessage.success('问题已标记为已解决')
    qualityDialog.visible = false
    await loadRackQuality()
  } catch (error) {
    ElMessage.error(errorMessage(error, '处置数据质量问题失败'))
  } finally {
    qualityDialog.saving = false
  }
}

function openRackQualityFromDrawer() {
  rackQualityFilters.rack_id = rackLayout.rack?.id || ''
  rackQualityFilters.status = 'open'
  rackQualityFilters.page = 1
  rackLayout.visible = false
  activeTab.value = 'rackQuality'
  loadRackQuality()
}

async function auditCurrentRackQuality() {
  const rack = rackLayout.rack
  if (!rack?.id) return
  try {
    await ElMessageBox.confirm(
      `确认审计机架「${rack.name || rack.id}」的数据质量？只更新问题清单，不修改机架或资产数据。`,
      '审计本机架',
      { type: 'warning', confirmButtonText: '审计' },
    )
  } catch {
    return
  }
  rackLayout.auditing = true
  try {
    const payload = await auditRackQualityByRack(rack.id)
    ElMessage.success(`审计完成，发现 ${payload?.issues_detected || 0} 项问题`)
    rackQualityFilters.rack_id = rack.id
    rackQualityFilters.status = 'open'
    rackQualityFilters.page = 1
    loaded.rackQuality = false
    await loadRackQuality()
  } catch (error) {
    ElMessage.error(errorMessage(error, '审计机架数据质量失败'))
  } finally {
    rackLayout.auditing = false
  }
}

async function loadDeviceTypes() {
  loading.deviceTypes = true
  try {
    const data = await listCmdbDeviceTypes({ ...deviceTypeFilters })
    deviceTypes.value = data?.items || []
    deviceTypeTotal.value = data?.total || 0
    loaded.deviceTypes = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载设备类型失败'))
  } finally {
    loading.deviceTypes = false
  }
}

async function loadRackTypes() {
  loading.rackTypes = true
  try {
    const data = await listCmdbRackTypes({ ...rackTypeFilters })
    rackTypes.value = data?.items || []
    rackTypeTotal.value = data?.total || 0
    loaded.rackTypes = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载机架类型失败'))
  } finally {
    loading.rackTypes = false
  }
}

function openSiteDialog(row = null) {
  siteDialog.id = row?.id || ''
  siteDialog.form = {
    site_name: row?.site_name || '',
    city: row?.city || '',
    address: row?.address || '',
    contact_name: row?.contact_name || '',
    contact_phone: row?.contact_phone || '',
    status: row?.status || 'active',
  }
  siteDialog.visible = true
}

async function saveSite() {
  if (!siteDialog.form.site_name) return ElMessage.warning('请填写站点名称')
  siteDialog.saving = true
  try {
    if (siteDialog.id) {
      await updateCmdbSite(siteDialog.id, siteDialog.form)
    } else {
      await createCmdbSite(siteDialog.form)
    }
    ElMessage.success('站点已保存')
    siteDialog.visible = false
    await Promise.all([loadSites(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存站点失败'))
  } finally {
    siteDialog.saving = false
  }
}

async function removeSite(row) {
  try {
    await ElMessageBox.confirm(`确认删除站点「${row.site_name}」？`, '删除站点', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteCmdbSite(row.id)
    ElMessage.success('站点已删除')
    await Promise.all([loadSites(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除站点失败'))
  }
}

function downloadBlob(blob, filename) {
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.URL.revokeObjectURL(url)
}

function csvCell(value) {
  return `"${String(value ?? '').replace(/"/g, '""')}"`
}

async function exportSites() {
  try {
    const params = siteFilters.q ? { q: siteFilters.q } : {}
    const blob = await exportCmdbSites(params)
    downloadBlob(blob, 'sites_export.csv')
  } catch (error) {
    ElMessage.error(errorMessage(error, '导出站点失败'))
  }
}

async function downloadSiteTemplate() {
  siteImportDialog.templateLoading = true
  try {
    const blob = await downloadCmdbSiteImportTemplate()
    downloadBlob(blob, 'netops-site-import-template.csv')
  } catch (error) {
    ElMessage.error(errorMessage(error, '下载模板失败'))
  } finally {
    siteImportDialog.templateLoading = false
  }
}

function openSiteImport() {
  siteImportDialog.visible = true
  siteImportDialog.file = null
  siteImportDialog.files = []
  siteImportDialog.result = null
  siteImportDialog.saving = ''
}

function onSiteImportFileChange(file) {
  siteImportDialog.file = file?.raw || null
  siteImportDialog.files = file ? [file] : []
  siteImportDialog.result = null
}

function onSiteImportFileRemove() {
  siteImportDialog.file = null
  siteImportDialog.result = null
}

function onSiteImportExceed() {
  ElMessage.warning('一次只能选择一个 CSV 文件，请先移除已选文件。')
}

async function submitSiteImport(dryRun) {
  if (!siteImportDialog.file) return
  siteImportDialog.saving = dryRun ? 'dry' : 'run'
  try {
    const result = await importCmdbSites(siteImportDialog.file, {
      dry_run: dryRun ? 'true' : 'false',
    })
    siteImportDialog.result = result
    if (!dryRun && result.imported) {
      await Promise.all([loadSites(), loadStats()])
      ElMessage.success(`已导入 ${result.imported} 个站点`)
    } else if (!dryRun && !result.failed) {
      ElMessage.success('没有需要导入的站点')
    }
  } catch (error) {
    ElMessage.error(errorMessage(error, '导入站点失败'))
  } finally {
    siteImportDialog.saving = ''
  }
}

function downloadSiteImportErrors() {
  const errors = siteImportDialog.result?.errors || []
  if (!errors.length) return
  const lines = [
    ['行号', '站点名称', '原因'],
    ...errors.map((item) => [item.row, item.site_name, item.message]),
  ]
  const csv = `\ufeff${lines.map((line) => line.map(csvCell).join(',')).join('\n')}`
  const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, '')
  downloadBlob(
    new Blob([csv], { type: 'text/csv;charset=utf-8' }),
    `site-import-errors-${stamp}.csv`,
  )
}

function openRackDialog(row = null) {
  if (!loaded.rackTypes) loadRackTypes()
  rackDialog.id = row?.id || ''
  rackDialog.form = {
    name: row?.name || '',
    site_id: row?.site_id || sites.value[0]?.id || '',
    rack_type_id: row?.rack_type_id || '',
    rack_code: row?.rack_code || '',
    floor: row?.floor || '',
    room: row?.room || '',
    row: row?.row || '',
    total_u: row?.total_u || 42,
    power_capacity_watts: row?.power_capacity_watts || 0,
    status: row?.status || 'active',
  }
  rackDialog.visible = true
}

function onRackTypeChange(typeId) {
  const type = rackTypes.value.find((item) => item.id === typeId)
  if (!type || rackDialog.id) return
  rackDialog.form.total_u = type.total_u || rackDialog.form.total_u
  rackDialog.form.power_capacity_watts = type.power_capacity_watts || 0
}

async function saveRack() {
  if (!rackDialog.form.name) return ElMessage.warning('请填写机架名称')
  if (!rackDialog.form.site_id) return ElMessage.warning('请选择所属站点')
  rackDialog.saving = true
  try {
    if (rackDialog.id) {
      await updateCmdbRack(rackDialog.id, rackDialog.form)
    } else {
      await createCmdbRack(rackDialog.form)
    }
    ElMessage.success('机架已保存')
    rackDialog.visible = false
    await Promise.all([loadRacks(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存机架失败'))
  } finally {
    rackDialog.saving = false
  }
}

async function removeRack(row) {
  try {
    await ElMessageBox.confirm(`确认删除机架「${row.name}」？`, '删除机架', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteCmdbRack(row.id)
    ElMessage.success('机架已删除')
    await Promise.all([loadRacks(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除机架失败'))
  }
}

function newRackBatchRow() {
  return {
    name: '',
    site_id: sites.value[0]?.id || '',
    rack_type_id: '',
    floor: '',
    room: '',
    row: '',
    total_u: 42,
    power_capacity_watts: 0,
  }
}

function openRackBatchDialog() {
  if (!loaded.rackTypes) loadRackTypes()
  rackBatchDialog.rows = [newRackBatchRow()]
  rackBatchDialog.dryRun = false
  rackBatchDialog.visible = true
}

function addRackBatchRow() {
  if (rackBatchDialog.rows.length >= 50) {
    return ElMessage.warning('单次最多 50 个机架')
  }
  rackBatchDialog.rows.push(newRackBatchRow())
}

async function submitRackBatch() {
  if (!rackBatchDialog.rows.length) return ElMessage.warning('请至少添加一行机架')
  for (let index = 0; index < rackBatchDialog.rows.length; index += 1) {
    const row = rackBatchDialog.rows[index]
    if (!row.name) return ElMessage.warning(`第 ${index + 1} 行请填写机架名称`)
    if (!row.site_id) return ElMessage.warning(`第 ${index + 1} 行请选择所属站点`)
  }
  rackBatchDialog.saving = true
  try {
    const data = await batchCreateCmdbRacks({
      items: rackBatchDialog.rows,
      dry_run: rackBatchDialog.dryRun,
    })
    const count = data?.items?.length || 0
    ElMessage.success(
      rackBatchDialog.dryRun ? `校验通过 ${count} 个机架（未落库）` : `已创建 ${count} 个机架`,
    )
    rackBatchDialog.visible = false
    if (!rackBatchDialog.dryRun) {
      await Promise.all([loadRacks(), loadStats()])
    }
  } catch (error) {
    ElMessage.error(errorMessage(error, '批量创建机架失败'))
  } finally {
    rackBatchDialog.saving = false
  }
}

async function openRackLayout(row) {
  rackLayout.visible = true
  rackLayout.rackId = row.id
  await loadRackLayout(row)
}

async function loadRackLayout(row = null) {
  rackLayout.loading = true
  try {
    const data = await getCmdbRackLayout(rackLayout.rackId)
    rackLayout.rack = data || row || rackLayout.rack
    rackLayout.devices = data?.devices || data?.placements || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载机架布局失败'))
  } finally {
    rackLayout.loading = false
  }
}

async function ensureDeviceTypes() {
  if (!deviceTypes.value.length) await loadDeviceTypes()
}

async function openInstallDialog() {
  await ensureDeviceTypes()
  installDialog.form = {
    name: '',
    device_type_id: deviceTypes.value[0]?.id || '',
    start_u: 1,
    position: 'front',
    asset_id: '',
    serial_number: '',
    status: 'active',
  }
  installDialog.visible = true
}

async function saveInstall() {
  if (!installDialog.form.name) return ElMessage.warning('请填写设备名称')
  if (!installDialog.form.device_type_id) return ElMessage.warning('请选择设备类型')
  installDialog.saving = true
  try {
    await createRackDevice({
      ...installDialog.form,
      rack_id: rackLayout.rackId,
      placement_source: 'manual',
    })
    ElMessage.success('设备已上架')
    installDialog.visible = false
    await Promise.all([loadRackLayout(), loadRacks()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '上架设备失败'))
  } finally {
    installDialog.saving = false
  }
}

function onDragStart(device) {
  if (!canManage.value) return
  dragDeviceId.value = device.id
}

function onDragEnd() {
  dragDeviceId.value = ''
  dragHover.value = ''
}

async function dropDevice(row, face) {
  dragHover.value = ''
  const deviceId = dragDeviceId.value
  dragDeviceId.value = ''
  if (!deviceId || !canManage.value) return
  const device = (rackLayout.devices || []).find((item) => item.id === deviceId)
  if (!device) return
  if (Number(device.start_u) === row.u && (device.position || 'front') === face) return
  try {
    const check = await validateRackPlacement({
      rack_id: rackLayout.rackId,
      device_type_id: device.device_type_id,
      start_u: row.u,
      position: face,
      height_u: device.height_u,
      asset_id: device.asset_id || '',
      exclude_device_id: device.id,
    })
    if (check?.valid === false) {
      ElMessage.warning((check.errors || []).join('；') || '目标位置存在冲突')
      return
    }
    await updateRackDevice(device.id, { start_u: row.u, position: face })
    ElMessage.success(`${device.name} 已移动到 U${row.u}`)
    await Promise.all([loadRackLayout(), loadRacks()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '调整设备位置失败'))
  }
}

function batchBlankRow() {
  return {
    name: '',
    device_type_id: deviceTypes.value[0]?.id || '',
    start_u: 1,
    height_u: 1,
    position: 'front',
    asset_id: '',
  }
}

async function openBatchDialog() {
  await ensureDeviceTypes()
  batchDialog.rows = [batchBlankRow()]
  batchDialog.errors = []
  batchDialog.dryRun = false
  batchDialog.visible = true
}

function addBatchRow() {
  batchDialog.rows.push(batchBlankRow())
}

async function submitBatch() {
  const items = batchDialog.rows
    .filter((row) => String(row.name || '').trim() && row.device_type_id)
    .map((row) => ({
      action: 'install',
      rack_id: rackLayout.rackId,
      name: String(row.name).trim(),
      device_type_id: row.device_type_id,
      start_u: row.start_u,
      height_u: row.height_u,
      position: row.position,
      asset_id: String(row.asset_id || '').trim(),
      placement_source: 'manual',
    }))
  if (!items.length) return ElMessage.warning('请至少填写一条设备名称与类型')
  batchDialog.saving = true
  batchDialog.errors = []
  try {
    const data = await batchRackDevices({ items, dry_run: batchDialog.dryRun })
    if (batchDialog.dryRun) {
      ElMessage.success(`校验通过，共 ${data?.items?.length || 0} 条，未写入数据库`)
    } else {
      ElMessage.success(`已处理 ${data?.items?.length || 0} 条机架操作`)
      batchDialog.visible = false
      await Promise.all([loadRackLayout(), loadRacks()])
    }
  } catch (error) {
    const payload = error?.response?.data || {}
    batchDialog.errors = payload.errors || []
    ElMessage.error(payload.detail || '批量上架失败')
  } finally {
    batchDialog.saving = false
  }
}

async function openPorts(device) {
  portDialog.visible = true
  portDialog.loading = true
  portDialog.device = device
  portDialog.profile = null
  try {
    const data = await getRackDevicePorts(device.id)
    portDialog.profile = data?.profile || null
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载端口档案失败'))
  } finally {
    portDialog.loading = false
  }
}

async function removeRackDevice(row) {
  try {
    await ElMessageBox.confirm(`确认将设备「${row.name}」下架？`, '下架设备', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteRackDevice(row.id)
    ElMessage.success('设备已下架')
    await Promise.all([loadRackLayout(), loadRacks()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '下架设备失败'))
  }
}

function normalizeHallRack(rack) {
  return {
    ...rack,
    total_u: Number(rack.total_u) || 42,
    devices: (rack.devices || rack.placements || []).map((device) => ({ ...device })),
  }
}

async function openRackHall(row = null) {
  const siteId = row?.site_id || rackFilters.site_id || ''
  const site = sites.value.find((item) => item.id === siteId)
  rackHall.siteId = siteId
  rackHall.siteName = site?.site_name || row?.site_name || ''
  rackHall.visible = true
  await loadRackHall()
}

async function loadRackHall() {
  rackHall.loading = true
  try {
    const data = await getCmdbRacksHall({ site_id: rackHall.siteId })
    rackHall.base = (data?.items || []).map(normalizeHallRack)
    rackHall.racks = JSON.parse(JSON.stringify(rackHall.base))
    rackHall.pending = []
    rackHall.errors = []
    rackHall.total = data?.total || rackHall.base.length
    rackHall.truncated = Boolean(data?.truncated)
    loadHallCrossRackLinks()
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载机房机柜视图失败'))
  } finally {
    rackHall.loading = false
  }
}

function openRackUCheck() {
  const firstRack = (rackHall.racks || [])[0]
  rackUCheck.visible = true
  rackUCheck.result = null
  rackUCheck.form.rack_ref = firstRack ? String(firstRack.id || '') : ''
  rackUCheck.form.start_u = 1
  rackUCheck.form.u_height = 1
  rackUCheck.form.position = 'front'
  rackUCheck.form.mount_kind = 'u_mount'
}

async function runRackUCheck() {
  if (!rackUCheck.form.rack_ref) {
    ElMessage.warning('请选择机架')
    return
  }
  rackUCheck.loading = true
  try {
    rackUCheck.result = await validateRackUPlacement({
      rack: rackUCheck.form.rack_ref,
      start_u: rackUCheck.form.start_u,
      u_height: rackUCheck.form.u_height,
      position: rackUCheck.form.position,
      mount_kind: rackUCheck.form.mount_kind,
    })
  } catch (error) {
    rackUCheck.result = null
    ElMessage.error(errorMessage(error, '校验 U 位失败'))
  } finally {
    rackUCheck.loading = false
  }
}

function hallRackIds() {
  return (rackHall.racks || [])
    .map((rack) => String(rack.id || '').trim())
    .filter(Boolean)
}

function hallDeviceRackMap(indexRacks) {
  const map = new Map()
  Object.entries(indexRacks || {}).forEach(([rackId, entries]) => {
    (entries || []).forEach((entry) => {
      [
        entry.id,
        entry.network_device_id,
        entry.name,
        entry.network_hostname,
        entry.physical_hostname,
      ]
        .map((key) => String(key || '').trim().toLowerCase())
        .filter(Boolean)
        .forEach((key) => map.set(key, String(rackId)))
    })
  })
  return map
}

async function loadHallCrossRackLinks() {
  rackHall.crossRackLinks = []
  rackHall.crossRackSummary = null
  rackHall.crossRackError = ''
  const rackIds = hallRackIds()
  if (rackIds.length < 2 || !canViewTopology.value) return
  rackHall.crossRackLoading = true
  try {
    const linkParams = { limit: 2000 }
    if (rackHall.siteId) linkParams.site_id = rackHall.siteId
    const [index, linkPayload] = await Promise.all([
      getCmdbRackDeviceIndex({ rack_ids: rackIds.join(',') }),
      getTopologyLinks(linkParams),
    ])
    const deviceToRack = hallDeviceRackMap(index?.racks)
    const rackNames = new Map(
      (rackHall.racks || []).map((rack) => [
        String(rack.id || ''),
        rack.name || rack.rack_code || String(rack.id || ''),
      ]),
    )
    const rackOf = (deviceId, hostname) => deviceToRack.get(
      String(deviceId || '').trim().toLowerCase(),
    ) || deviceToRack.get(String(hostname || '').trim().toLowerCase())
    const pairs = new Set()
    const rows = []
    for (const link of linkPayload?.links || []) {
      if (!link || link.is_unmanaged) continue
      const sourceRack = rackOf(link.source_device_id, link.source_hostname)
      const targetRack = rackOf(link.target_device_id, link.target_hostname)
      if (!sourceRack || !targetRack || sourceRack === targetRack) continue
      pairs.add([sourceRack, targetRack].sort().join('|'))
      rows.push({
        id: link.id || link.link_key || `${sourceRack}-${targetRack}-${rows.length}`,
        source_rack: rackNames.get(sourceRack) || sourceRack,
        source_device: link.source_hostname || link.source_device_id || '-',
        source_port: link.source_port || '-',
        target_rack: rackNames.get(targetRack) || targetRack,
        target_device: link.target_hostname || link.target_device_id || '-',
        target_port: link.target_port || '-',
        state: link.operational_state || link.status || '-',
      })
    }
    rackHall.crossRackLinks = rows.slice(0, HALL_CROSS_RACK_MAX_ROWS)
    rackHall.crossRackSummary = {
      linkCount: rows.length,
      pairCount: pairs.size,
      truncated: rows.length > HALL_CROSS_RACK_MAX_ROWS,
    }
  } catch (error) {
    rackHall.crossRackError = errorMessage(error, '加载跨柜链路失败')
  } finally {
    rackHall.crossRackLoading = false
  }
}

function openRackAssets() {
  rackAsset.visible = true
  rackAsset.resolve = null
  loadRackAssets()
}

async function loadRackAssets() {
  rackAsset.loading = true
  try {
    const data = await listRackVisualAssets({ ...rackAsset.filters })
    rackAsset.items = data?.items || []
    rackAsset.summary = data?.summary || null
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载机架视觉资产目录失败'))
  } finally {
    rackAsset.loading = false
  }
}

async function resolveRackAsset(device = null) {
  const params = device
    ? {
        vendor: device.vendor || '',
        model: device.model || '',
        device_type: device.device_role || device.device_type || 'other',
        height_u: device.height_u || device.u_height || undefined,
        model_key: device.model_key || '',
      }
    : { model: rackAsset.resolveModel, vendor: rackAsset.filters.vendor }
  rackAsset.resolveLoading = true
  try {
    rackAsset.resolve = await resolveRackVisualAsset(params)
  } catch (error) {
    ElMessage.error(errorMessage(error, '试算视觉资产失败'))
  } finally {
    rackAsset.resolveLoading = false
  }
}

function assetBadge(device) {
  if (!device?.resolved_asset_key) return ''
  const level = rackAssetFidelityLabels[device.asset_resolution_level] || device.asset_resolution_level
  return device.asset_available ? `${level} · 可渲染` : `${level} · 程序化`
}

function hallUDevices(rack) {
  return (rack.devices || []).filter(
    (device) => (device.mount_kind || 'u_mount') === 'u_mount' && device.start_u,
  )
}

function hallDeviceStyle(rack, device) {
  const total = Number(rack.total_u) || 1
  const start = Math.max(1, Number(device.start_u) || 1)
  const height = Math.min(
    Math.max(1, Number(device.height_u) || 1),
    Math.max(1, total - start + 1),
  )
  return {
    gridColumn: device.position === 'rear' ? 2 : 1,
    gridRow: `${total - start - height + 2} / span ${height}`,
  }
}

function hallRackOf(deviceId) {
  return rackHall.racks.find((rack) => (rack.devices || []).some((device) => device.id === deviceId))
}

function hallBaseRackOf(deviceId) {
  return rackHall.base.find((rack) => (rack.devices || []).some((device) => device.id === deviceId))
}

function hallDropTarget(rack, event) {
  const rect = event.currentTarget.getBoundingClientRect()
  const total = Number(rack.total_u) || 1
  const rowHeight = rect.height / total
  const topRow = Math.min(total - 1, Math.max(0, Math.floor((event.clientY - rect.top) / rowHeight)))
  return {
    u: total - topRow,
    face: event.clientX - rect.left < rect.width / 2 ? 'front' : 'rear',
  }
}

function onHallDragOver(rack, event) {
  if (!hallDrag.deviceId) return
  const { u, face } = hallDropTarget(rack, event)
  hallHover.value = `${rack.id}-${face}-${u}`
}

function onHallDragStart(device, rack) {
  if (!canManage.value) return
  hallDrag.deviceId = device.id
  hallDrag.rackId = rack.id
}

function onHallDragEnd() {
  hallDrag.deviceId = ''
  hallDrag.rackId = ''
  hallHover.value = ''
}

function rebuildHallModel() {
  const racks = JSON.parse(JSON.stringify(rackHall.base))
  for (const move of rackHall.pending) {
    let device = null
    for (const rack of racks) {
      const index = (rack.devices || []).findIndex((item) => item.id === move.device_id)
      if (index >= 0) {
        device = rack.devices.splice(index, 1)[0]
        break
      }
    }
    const target = racks.find((rack) => rack.id === move.to_rack_id)
    if (!device || !target) continue
    target.devices.push({
      ...device,
      rack_id: target.id,
      start_u: move.start_u,
      position: move.position,
    })
  }
  rackHall.racks = racks
}

function dropHallDevice(targetRack, event) {
  const deviceId = hallDrag.deviceId
  onHallDragEnd()
  if (!deviceId || !canManage.value) return
  const sourceRack = hallRackOf(deviceId)
  if (!sourceRack) return
  if (sourceRack.id === targetRack.id) {
    ElMessage.info('同一机柜内调整请使用布局视图')
    return
  }
  const device = (sourceRack.devices || []).find((item) => item.id === deviceId)
  const { u, face } = hallDropTarget(targetRack, event)
  const height = Math.max(1, Number(device.height_u) || 1)
  const startU = Math.max(1, Math.min(u, targetRack.total_u - height + 1))
  const baseRack = hallBaseRackOf(deviceId) || sourceRack
  const entry = {
    device_id: deviceId,
    name: device.name,
    height_u: height,
    from_rack_id: baseRack.id,
    from_rack_name: baseRack.name,
    to_rack_id: targetRack.id,
    to_rack_name: targetRack.name,
    start_u: startU,
    position: face,
  }
  const existing = rackHall.pending.find((item) => item.device_id === deviceId)
  if (existing) Object.assign(existing, entry)
  else rackHall.pending.push(entry)
  rackHall.errors = []
  rebuildHallModel()
}

function removeHallMove(index) {
  rackHall.pending.splice(index, 1)
  rackHall.errors = []
  rebuildHallModel()
}

function resetRackHall() {
  rackHall.pending = []
  rackHall.errors = []
  rackHall.racks = JSON.parse(JSON.stringify(rackHall.base))
}

function hallBatchItems() {
  return rackHall.pending.map((move) => ({
    action: 'move',
    id: move.device_id,
    rack_id: move.to_rack_id,
    start_u: move.start_u,
    position: move.position,
  }))
}

async function validateRackHall() {
  if (!rackHall.pending.length) return
  rackHall.validating = true
  rackHall.errors = []
  try {
    await batchRackDevices({ items: hallBatchItems(), dry_run: true })
    ElMessage.success(`校验通过，共 ${rackHall.pending.length} 条，未写入数据库`)
  } catch (error) {
    const payload = error?.response?.data || {}
    rackHall.errors = payload.errors || []
    ElMessage.error(payload.detail || '编排校验失败')
  } finally {
    rackHall.validating = false
  }
}

async function submitRackHall() {
  if (!rackHall.pending.length) return
  rackHall.saving = true
  rackHall.errors = []
  try {
    const data = await batchRackDevices({ items: hallBatchItems() })
    ElMessage.success(`已提交 ${data?.items?.length || 0} 条机架迁移`)
    await Promise.all([loadRackHall(), loadRacks()])
  } catch (error) {
    const payload = error?.response?.data || {}
    rackHall.errors = payload.errors || []
    ElMessage.error(payload.detail || '提交编排失败')
  } finally {
    rackHall.saving = false
  }
}

function openDeviceTypeDialog(row = null) {
  deviceTypeDialog.id = row?.id || ''
  deviceTypeDialog.form = {
    vendor: row?.vendor || '',
    model: row?.model || '',
    device_role: row?.device_role || 'switch',
    u_height: row?.u_height || 1,
    power_watts: row?.power_watts || 0,
    depth_class: row?.depth_class || 'unknown',
    description: row?.description || '',
  }
  deviceTypeDialog.visible = true
}

async function saveDeviceType() {
  if (!deviceTypeDialog.form.model) return ElMessage.warning('请填写设备型号')
  deviceTypeDialog.saving = true
  try {
    if (deviceTypeDialog.id) {
      await updateCmdbDeviceType(deviceTypeDialog.id, deviceTypeDialog.form)
    } else {
      await createCmdbDeviceType(deviceTypeDialog.form)
    }
    ElMessage.success('设备类型已保存')
    deviceTypeDialog.visible = false
    await loadDeviceTypes()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存设备类型失败'))
  } finally {
    deviceTypeDialog.saving = false
  }
}

async function removeDeviceType(row) {
  try {
    await ElMessageBox.confirm(`确认删除设备类型「${row.model}」？`, '删除设备类型', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteCmdbDeviceType(row.id)
    ElMessage.success('设备类型已删除')
    await loadDeviceTypes()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除设备类型失败'))
  }
}

function openRackTypeDialog(row = null) {
  rackTypeDialog.id = row?.id || ''
  rackTypeDialog.form = {
    name: row?.name || '',
    vendor: row?.vendor || '',
    model: row?.model || '',
    total_u: row?.total_u || 42,
    width_mm: row?.width_mm || 600,
    depth_mm: row?.depth_mm || 1000,
    max_weight_kg: row?.max_weight_kg || 0,
    power_capacity_watts: row?.power_capacity_watts || 0,
    mount_policy: row?.mount_policy || 'front_rear',
    description: row?.description || '',
  }
  rackTypeDialog.visible = true
}

async function saveRackType() {
  if (!rackTypeDialog.form.name) return ElMessage.warning('请填写机架类型名称')
  rackTypeDialog.saving = true
  try {
    const payload = {
      ...rackTypeDialog.form,
      allow_front_rear_mount: rackTypeDialog.form.mount_policy !== 'front_only',
    }
    if (rackTypeDialog.id) {
      await updateCmdbRackType(rackTypeDialog.id, payload)
    } else {
      await createCmdbRackType(payload)
    }
    ElMessage.success('机架类型已保存')
    rackTypeDialog.visible = false
    await loadRackTypes()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存机架类型失败'))
  } finally {
    rackTypeDialog.saving = false
  }
}

async function removeRackType(row) {
  try {
    await ElMessageBox.confirm(`确认删除机架类型「${row.name}」？`, '删除机架类型', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteCmdbRackType(row.id)
    ElMessage.success('机架类型已删除')
    await loadRackTypes()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除机架类型失败'))
  }
}

function openVlanDialog(row = null) {
  vlanDialog.id = row?.id || ''
  vlanDialog.form = {
    vlan_id: row?.vlan_id || 1,
    name: row?.name || '',
    site_id: row?.site_id || '',
    status: row?.status || 'active',
  }
  vlanDialog.visible = true
}

async function saveVlan() {
  if (!vlanDialog.form.name) return ElMessage.warning('请填写 VLAN 名称')
  vlanDialog.saving = true
  try {
    const payload = { ...vlanDialog.form }
    if (!payload.site_id) delete payload.site_id
    if (vlanDialog.id) {
      await updateCmdbVlan(vlanDialog.id, payload)
    } else {
      await createCmdbVlan(payload)
    }
    ElMessage.success('VLAN 已保存')
    vlanDialog.visible = false
    await Promise.all([loadVlans(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存 VLAN 失败'))
  } finally {
    vlanDialog.saving = false
  }
}

async function removeVlan(row) {
  try {
    await ElMessageBox.confirm(`确认删除 VLAN ${row.vlan_id}「${row.name}」？`, '删除 VLAN', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteCmdbVlan(row.id)
    ElMessage.success('VLAN 已删除')
    await Promise.all([loadVlans(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除 VLAN 失败'))
  }
}

const vlanEvidenceTitle = computed(() => {
  const vlan = vlanEvidence.vlan
  if (!vlan) return 'VLAN 来源证据'
  const site = vlan.site_name || vlan.site_id
  return `VLAN ${vlan.vlan_id}${vlan.name ? ` · ${vlan.name}` : ''}${site ? ` · ${site}` : ''} 来源证据`
})

const vlanDetailTitle = computed(() => {
  const vlan = vlanDetail.vlan
  if (!vlan) return 'VLAN 端口与终端'
  const site = vlan.site_name || vlan.site_id
  return `VLAN ${vlan.vlan_id}${vlan.name ? ` · ${vlan.name}` : ''}${site ? ` · ${site}` : ''} 端口与终端`
})

const vlanDetailGeneratedAt = computed(() => {
  const value = vlanDetail.data.generated_at
  return value ? `生成于 ${value.replace('T', ' ').replace('+00:00', ' UTC')}` : ''
})

function openVlanDetails(row) {
  vlanDetail.visible = true
  vlanDetail.vlan = row
  vlanDetail.data = emptyVlanDetail()
  loadVlanDetail()
}

async function loadVlanDetail() {
  if (!vlanDetail.vlan?.id) return
  vlanDetail.loading = true
  try {
    const params = {}
    if (vlanFilters.site_id) params.site_id = vlanFilters.site_id
    const data = await getCmdbVlanDetails(vlanDetail.vlan.id, params)
    vlanDetail.data = { ...emptyVlanDetail(), ...(data || {}) }
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 VLAN 端口与终端明细失败'))
  } finally {
    vlanDetail.loading = false
  }
}

async function exportVlanInventory() {
  vlanExport.loading = true
  try {
    const params = {}
    if (vlanFilters.site_id) params.site_id = vlanFilters.site_id
    const blob = await exportCmdbVlans(params)
    downloadBlob(blob, 'vlan_inventory.csv')
  } catch (error) {
    ElMessage.error(errorMessage(error, '导出 VLAN 清单失败'))
  } finally {
    vlanExport.loading = false
  }
}

const EVIDENCE_SOURCE_LABELS = {
  interface_access: '接口 access/native VLAN',
  interface_trunk: '接口 allowed VLAN',
  interface_svi: 'SVI 接口名',
  arp_table: 'ARP 表',
  mac_table: 'MAC 地址表',
  cli_vlan: 'CLI VLAN 快照',
  shared_interface: '共享接口',
  arp: 'ARP 表',
  mac: 'MAC 地址表',
}

function evidenceSourceLabel(source) {
  return EVIDENCE_SOURCE_LABELS[source] || source || '-'
}

function openVlanEvidence(row) {
  vlanEvidence.visible = true
  vlanEvidence.vlan = row
  vlanEvidence.page = 1
  loadVlanEvidence()
}

async function loadVlanEvidence() {
  if (!vlanEvidence.vlan?.id) return
  vlanEvidence.loading = true
  try {
    const data = await getCmdbVlanEvidence(vlanEvidence.vlan.id, {
      page: vlanEvidence.page,
      page_size: vlanEvidence.pageSize,
    })
    vlanEvidence.vlan = data?.vlan || vlanEvidence.vlan
    vlanEvidence.live = Boolean(data?.live)
    vlanEvidence.total = data?.total || 0
    vlanEvidence.deviceCount = data?.device_count || 0
    vlanEvidence.sources = data?.source_counts || []
    vlanEvidence.items = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 VLAN 来源证据失败'))
  } finally {
    vlanEvidence.loading = false
  }
}

function reloadVlanEvidence() {
  vlanEvidence.page = 1
  loadVlanEvidence()
}

async function runVlanReconcile() {
  const siteId = vlanFilters.site_id || ''
  try {
    await ElMessageBox.confirm(
      siteId
        ? '将按所选站点重算 VLAN 目录，清理已无实时来源的自动 VLAN，确认继续？'
        : '将按全部可见站点重算 VLAN 目录，清理已无实时来源的自动 VLAN，确认继续？',
      '重算 VLAN 目录',
      { type: 'warning' },
    )
  } catch {
    return
  }
  vlanReconcile.loading = true
  try {
    const result = await reconcileCmdbVlans(siteId ? { site_id: siteId } : {})
    ElMessage.success(
      `重算完成：观测 ${result?.observed || 0}，新建 ${result?.created || 0}，`
      + `更新 ${result?.updated || 0}，删除 ${result?.deleted || 0}，关联前缀 ${result?.linked_prefixes || 0}`,
    )
    await Promise.all([loadVlans(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '重算 VLAN 目录失败'))
  } finally {
    vlanReconcile.loading = false
  }
}

async function loadBindings() {
  loading.bindings = true
  try {
    const params = {
      page: bindingFilters.page,
      page_size: bindingFilters.page_size,
    }
    for (const key of ['q', 'site_id', 'vrf_id', 'vlan_id', 'status']) {
      if (bindingFilters[key]) params[key] = bindingFilters[key]
    }
    const data = await listVlanBusinessBindings(params)
    bindings.value = data?.items || []
    bindingTotal.value = data?.total || 0
    loaded.bindings = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 VLAN 业务归属失败'))
  } finally {
    loading.bindings = false
  }
}

function resetBindings() {
  bindingFilters.page = 1
  loadBindings()
}

function openBindingDialog(row = null) {
  bindingDialog.id = row?.id || ''
  bindingDialog.form = {
    site_id: row?.site_id || '',
    vrf_id: row?.vrf_id || '',
    vlan_id: row?.vlan_id || 1,
    business_system: row?.business_system || '',
    department: row?.department || '',
    owner: row?.owner || '',
    business_level: row?.business_level || 'P3',
    status: row?.status || 'active',
    description: row?.description || '',
  }
  bindingDialog.visible = true
}

async function saveBinding() {
  const form = bindingDialog.form
  if (!String(form.business_system || '').trim()) return ElMessage.warning('请填写业务系统')
  bindingDialog.saving = true
  try {
    const payload = {
      site_id: form.site_id || '',
      vrf_id: form.vrf_id || '',
      vlan_id: Number(form.vlan_id),
      business_system: String(form.business_system).trim(),
      department: form.department || '',
      owner: form.owner || '',
      business_level: form.business_level || 'P3',
      status: form.status || 'active',
      description: form.description || '',
    }
    if (bindingDialog.id) {
      await updateVlanBusinessBinding(bindingDialog.id, payload)
    } else {
      await createVlanBusinessBinding(payload)
    }
    ElMessage.success('业务归属已保存')
    bindingDialog.visible = false
    await loadBindings()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存业务归属失败'))
  } finally {
    bindingDialog.saving = false
  }
}

async function removeBinding(row) {
  try {
    await ElMessageBox.confirm(
      `确认删除 VLAN ${row.vlan_id} 的业务归属「${row.business_system}」？`,
      '删除业务归属',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await deleteVlanBusinessBinding(row.id)
    ElMessage.success('业务归属已删除')
    await loadBindings()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除业务归属失败'))
  }
}

function openVrfDialog(row = null) {
  vrfDialog.id = row?.id || ''
  vrfDialog.form = {
    vrf_name: row?.vrf_name || '',
    rd: row?.rd || '',
    description: row?.description || '',
  }
  vrfDialog.visible = true
}

async function saveVrf() {
  if (!vrfDialog.form.vrf_name) return ElMessage.warning('请填写 VRF 名称')
  vrfDialog.saving = true
  try {
    if (vrfDialog.id) {
      await updateCmdbVrf(vrfDialog.id, vrfDialog.form)
    } else {
      await createCmdbVrf(vrfDialog.form)
    }
    ElMessage.success('VRF 已保存')
    vrfDialog.visible = false
    await Promise.all([loadVrfs(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存 VRF 失败'))
  } finally {
    vrfDialog.saving = false
  }
}

async function removeVrf(row) {
  try {
    await ElMessageBox.confirm(`确认删除 VRF「${row.vrf_name}」？`, '删除 VRF', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteCmdbVrf(row.id)
    ElMessage.success('VRF 已删除')
    await Promise.all([loadVrfs(), loadStats()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除 VRF 失败'))
  }
}

function interfaceSyncStatusLabelOf(status) {
  return interfaceSyncStatusLabels[status] || status || '-'
}

function interfaceSyncTagTypeOf(status) {
  return interfaceSyncTagTypes[status] || 'info'
}

function stopInterfaceSyncPolling() {
  if (interfaceSyncTimer) {
    clearInterval(interfaceSyncTimer)
    interfaceSyncTimer = null
  }
  interfaceSync.polling = false
}

async function refreshInterfaceSync() {
  if (!interfaceSync.jobId) return
  interfaceSync.polling = true
  try {
    const data = await getCmdbInterfaceSync(interfaceSync.jobId)
    interfaceSync.job = data || null
    if (!INTERFACE_SYNC_ACTIVE.includes(data?.status)) {
      stopInterfaceSyncPolling()
      if (data?.status === 'succeeded' || data?.status === 'partially_failed') {
        loadInterfaces()
      }
    }
  } catch (error) {
    stopInterfaceSyncPolling()
    ElMessage.error(errorMessage(error, '加载采集进度失败'))
  } finally {
    interfaceSync.polling = false
  }
}

function startInterfaceSyncPolling() {
  stopInterfaceSyncPolling()
  refreshInterfaceSync()
  interfaceSyncTimer = setInterval(refreshInterfaceSync, 3000)
}

async function startInterfaceSync() {
  interfaceSync.loading = true
  try {
    const data = await syncCmdbInterfaces()
    interfaceSync.jobId = data?.job_id || ''
    interfaceSync.job = data?.job || null
    interfaceSync.message = data?.reused
      ? '已有接口采集任务在执行，已为你打开进度。'
      : '接口采集任务已入队，由后台 worker 执行。'
    interfaceSync.visible = true
    if (interfaceSync.jobId) startInterfaceSyncPolling()
    ElMessage.success(data?.reused ? '已复用执行中的采集任务' : '接口采集任务已入队')
  } catch (error) {
    ElMessage.error(errorMessage(error, '触发接口采集失败'))
  } finally {
    interfaceSync.loading = false
  }
}

onBeforeUnmount(stopInterfaceSyncPolling)

onMounted(async () => {
  await Promise.all([loadSites(), loadStats()])
})
</script>

<style scoped>
.vlan-evidence {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.vlan-evidence-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.vlan-evidence-sources {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.vlan-evidence-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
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

.netops-drawer-title {
  margin: 20px 0 12px;
}

.netops-drawer-title--inline {
  margin: 0;
}

.netops-drawer-toolbar {
  align-items: center;
  display: flex;
  margin: 20px 0 12px;
}

.netops-drawer-toolbar-spacer {
  flex: 1;
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.rack-u-grid {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  max-height: 420px;
  overflow-y: auto;
  padding: 6px;
}

.rack-u-row {
  align-items: stretch;
  display: grid;
  gap: 6px;
  grid-template-columns: 44px 1fr 1fr;
  margin-bottom: 4px;
}

.rack-u-label {
  align-items: center;
  color: var(--el-text-color-secondary);
  display: flex;
  font-size: 12px;
  justify-content: flex-end;
  padding-right: 4px;
}

.rack-u-cell {
  align-items: center;
  background: var(--el-fill-color-lighter);
  border: 1px dashed var(--el-border-color-lighter);
  border-radius: 4px;
  display: flex;
  gap: 4px;
  min-height: 24px;
  padding: 2px 4px;
}

.rack-u-cell--busy {
  background: var(--el-fill-color-light);
  border-style: solid;
}

.rack-u-cell--hover {
  background: var(--el-color-primary-light-9);
  border-color: var(--el-color-primary);
}

.rack-u-empty {
  color: var(--el-text-color-placeholder);
  font-size: 11px;
}

.rack-device-chip {
  background: var(--el-color-primary-light-8);
  border-radius: 4px;
  color: var(--el-color-primary-dark-2);
  cursor: pointer;
  font-size: 12px;
  overflow: hidden;
  padding: 1px 6px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rack-device-chip--draggable {
  cursor: grab;
}

.rack-device-chip--continues {
  opacity: 0.55;
}

.rack-device-chip-sub {
  color: var(--el-text-color-secondary);
  margin-left: 4px;
}

.rack-non-u {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.rack-ucheck-warnings {
  color: var(--el-color-warning);
  font-size: 12px;
  margin: 8px 0 0;
  padding-left: 18px;
}

.rack-hall {
  align-items: flex-start;
  display: flex;
  gap: 18px;
  overflow-x: auto;
  padding: 16px 10px 22px;
}

.rack-hall--perspective {
  perspective: 1500px;
}

.rack-hall-cabinet {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  box-shadow: 0 10px 24px rgb(0 0 0 / 8%);
  flex: 0 0 188px;
  padding: 10px;
  transition: transform 0.2s ease;
}

.rack-hall--perspective .rack-hall-cabinet {
  transform: rotateY(-14deg) rotateX(2deg);
}

.rack-hall-head {
  display: flex;
  flex-direction: column;
  font-size: 12px;
  gap: 2px;
  margin-bottom: 6px;
}

.rack-hall-head strong {
  font-size: 13px;
}

.rack-hall-head span {
  color: var(--el-text-color-secondary);
  font-size: 11px;
}

.rack-hall-faces {
  color: var(--el-text-color-placeholder);
  display: grid;
  font-size: 10px;
  grid-template-columns: 1fr 1fr;
  margin-bottom: 2px;
  text-align: center;
}

.rack-hall-grid {
  border-radius: 4px;
  column-gap: 2px;
  display: grid;
  grid-template-columns: 1fr 1fr;
  overflow: hidden;
}

.rack-hall-slot {
  background: var(--el-fill-color-lighter);
  pointer-events: none;
}

.rack-hall-slot--rear {
  background: var(--el-fill-color);
}

.rack-hall-slot--hover {
  background: var(--el-color-primary-light-7);
}

.rack-hall-device {
  align-items: center;
  background: linear-gradient(180deg, var(--el-color-primary-light-7), var(--el-color-primary-light-8));
  border: 1px solid var(--el-color-primary-light-5);
  border-radius: 3px;
  color: var(--el-color-primary-dark-2);
  display: flex;
  font-size: 10px;
  margin: 0 1px;
  overflow: hidden;
  padding: 0 3px;
  white-space: nowrap;
  z-index: 2;
}

.rack-hall-device--rear {
  opacity: 0.85;
}

.rack-hall-device--draggable {
  cursor: grab;
}

.rack-hall-device span {
  overflow: hidden;
  text-overflow: ellipsis;
}

.rack-hall-asset-dot {
  background: var(--el-color-info-light-5);
  border-radius: 50%;
  flex: 0 0 5px;
  height: 5px;
  margin-left: auto;
  width: 5px;
}

.rack-hall-asset-dot--ready {
  background: var(--el-color-success);
}

.rack-asset-inline {
  color: var(--el-text-color-secondary);
  font-size: 11px;
  margin-left: 4px;
}

.rack-asset-summary {
  color: var(--el-text-color-secondary);
  display: flex;
  flex-wrap: wrap;
  font-size: 12px;
  gap: 16px;
  margin-bottom: 10px;
}

.site-import-hint {
  margin-bottom: 12px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.site-import-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.site-import-result {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.site-import-error-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.resource-authority-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 14px;
  padding: 12px 14px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
}

.resource-authority-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.resource-authority-title {
  font-weight: 600;
}

.resource-authority-issues {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.resource-authority-advice {
  margin: 0;
  padding-left: 18px;
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.7;
}
</style>