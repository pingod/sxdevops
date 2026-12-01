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
          <el-button v-if="canManage" :disabled="!subnetSelection.length" @click="openBatchSpaceDialog">批量归位</el-button>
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
          <el-button type="primary" @click="applyFilters">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading.subnets" :data="subnets" row-key="id" stripe @row-click="openSubnetDrawer" @selection-change="onSubnetSelectionChange">
        <el-table-column v-if="canManage" type="selection" width="44" :selectable="isPendingPrefix" />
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
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { LocationInformation, RefreshRight } from '@element-plus/icons-vue'
import {
  allocateSubnetAddress,
  applySubnetAddressSpace,
  applySubnetAddressSpaceBatch,
  createIpamAddressSpace,
  createIpamSubnet,
  createSubnetAddress,
  deleteIpamSubnet,
  deleteIpamAddress,
  generateInterfacePrefixes,
  getSubnetGatewayCandidates,
  listCmdbSites,
  listCmdbVrfs,
  listInterfacePrefixCandidates,
  listIpamAddressSpaces,
  listIpamSubnets,
  listSubnetAddresses,
  previewInterfacePrefixImport,
  previewSubnetAddressSpace,
  previewSubnetAddressSpaceBatch,
  releaseIpamAddress,
  updateIpamSubnet,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.ipam.manage'))

const networkTypes = ['business', 'management', 'storage', 'loopback', 'interconnect', 'unclassified']

const loading = reactive({ subnets: false })
const subnets = ref([])
const subnetTotal = ref(0)
const spaces = ref([])
const sites = ref([])
const vrfs = ref([])
const filters = reactive({ q: '', site: '', status: '', family: '', page: 1, page_size: 20 })
const addressFilters = reactive({ q: '', status: '', page: 1, page_size: 20 })

const subnetDrawer = reactive({
  visible: false,
  loading: false,
  addressesLoading: false,
  subnet: null,
  addresses: [],
  addressTotal: 0,
})

const spaceDialog = reactive({ visible: false, saving: false, form: {} })
const subnetDialog = reactive({ visible: false, id: '', saving: false, form: {} })
const addressDialog = reactive({ visible: false, saving: false, form: {} })
const allocateDialog = reactive({ visible: false, saving: false, form: {} })

const subnetSelection = ref([])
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

function isPendingPrefix(row) {
  return !row.address_space_id
}

function onSubnetSelectionChange(rows) {
  subnetSelection.value = rows
}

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
  if (!subnetSelection.value.length) return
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
        prefix_ids: subnetSelection.value.map((row) => row.id),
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
    const data = await listIpamSubnets(params)
    subnets.value = data?.items || []
    subnetTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载前缀失败'))
  } finally {
    loading.subnets = false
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

function applyFilters() {
  filters.page = 1
  loadSubnets()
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

onMounted(async () => {
  await Promise.all([loadOptions(), loadSubnets()])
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
</style>