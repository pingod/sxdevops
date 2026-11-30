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
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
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

    <el-dialog v-model="rackDialog.visible" :title="rackDialog.id ? '编辑机架' : '新建机架'" width="600px">
      <el-form label-width="100px">
        <el-form-item label="机架名称"><el-input v-model="rackDialog.form.name" /></el-form-item>
        <el-form-item label="所属站点">
          <el-select v-model="rackDialog.form.site_id" filterable style="width: 100%">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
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

    <el-drawer v-model="rackLayout.visible" :title="`机架布局 · ${rackLayout.rack?.name || ''}`" size="55%">
      <div v-loading="rackLayout.loading">
        <el-descriptions :column="3" border size="small">
          <el-descriptions-item label="站点">{{ rackLayout.rack?.site_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="位置">{{ [rackLayout.rack?.floor, rackLayout.rack?.room, rackLayout.rack?.row].filter(Boolean).join(' / ') || '-' }}</el-descriptions-item>
          <el-descriptions-item label="U 数">{{ rackLayout.rack?.total_u || '-' }}</el-descriptions-item>
        </el-descriptions>
        <div class="netops-drawer-toolbar">
          <span class="netops-drawer-title netops-drawer-title--inline">机架设备</span>
          <div class="netops-drawer-toolbar-spacer" />
          <el-button v-if="canManage" type="primary" size="small" @click="openInstallDialog">上架设备</el-button>
        </div>
        <el-table :data="rackLayout.devices" size="small" stripe>
          <el-table-column prop="name" label="设备" min-width="180" />
          <el-table-column prop="start_u" label="起始 U" width="90" />
          <el-table-column prop="height_u" label="高度" width="80" />
          <el-table-column prop="position" label="安装面" width="100" />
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
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { OfficeBuilding } from '@element-plus/icons-vue'
import {
  createCmdbDeviceType,
  createCmdbRack,
  createCmdbSite,
  createCmdbVlan,
  createCmdbVrf,
  createRackDevice,
  deleteCmdbDeviceType,
  deleteCmdbRack,
  deleteCmdbSite,
  deleteCmdbVlan,
  deleteCmdbVrf,
  deleteRackDevice,
  getCmdbRackLayout,
  listCmdbDeviceTypes,
  listCmdbRacks,
  listCmdbSites,
  listCmdbVlans,
  listCmdbVrfs,
  updateCmdbDeviceType,
  updateCmdbRack,
  updateCmdbSite,
  updateCmdbVlan,
  updateCmdbVrf,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.cmdb.manage'))

const activeTab = ref('sites')
const stats = reactive({ sites: 0, racks: 0, vlans: 0, vrfs: 0 })
const loading = reactive({ sites: false, racks: false, vlans: false, vrfs: false, deviceTypes: false })
const loaded = reactive({ racks: false, vlans: false, vrfs: false, deviceTypes: false })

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

const deviceTypes = ref([])
const deviceTypeTotal = ref(0)
const deviceTypeFilters = reactive({ q: '', page: 1, page_size: 50 })

const siteDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const rackDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const vlanDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const vrfDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const deviceTypeDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const installDialog = reactive({ visible: false, saving: false, form: {} })
const rackLayout = reactive({ visible: false, loading: false, rack: null, devices: [] })

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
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
      stats[keys[index]] = result.value.data?.total || 0
    }
  })
}

async function loadSites() {
  loading.sites = true
  try {
    const { data } = await listCmdbSites({ ...siteFilters })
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
    const { data } = await listCmdbRacks({ ...rackFilters })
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
    const { data } = await listCmdbVlans(params)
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
    const { data } = await listCmdbVrfs({ ...vrfFilters })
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

async function onTabChange(name) {
  if (name === 'sites') return
  if (name === 'racks' && !loaded.racks) return loadRacks()
  if (name === 'vlans' && !loaded.vlans) return loadVlans()
  if (name === 'vrfs' && !loaded.vrfs) return loadVrfs()
  if (name === 'deviceTypes' && !loaded.deviceTypes) return loadDeviceTypes()
}

async function loadDeviceTypes() {
  loading.deviceTypes = true
  try {
    const { data } = await listCmdbDeviceTypes({ ...deviceTypeFilters })
    deviceTypes.value = data?.items || []
    deviceTypeTotal.value = data?.total || 0
    loaded.deviceTypes = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载设备类型失败'))
  } finally {
    loading.deviceTypes = false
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

function openRackDialog(row = null) {
  rackDialog.id = row?.id || ''
  rackDialog.form = {
    name: row?.name || '',
    site_id: row?.site_id || sites.value[0]?.id || '',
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

async function openRackLayout(row) {
  rackLayout.visible = true
  rackLayout.rackId = row.id
  await loadRackLayout(row)
}

async function loadRackLayout(row = null) {
  rackLayout.loading = true
  try {
    const { data } = await getCmdbRackLayout(rackLayout.rackId)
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

onMounted(async () => {
  await Promise.all([loadSites(), loadStats()])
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
</style>