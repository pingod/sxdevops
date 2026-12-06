<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Share /></el-icon></span>
          <h2>网络拓扑</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ nodes.length }}</div>
        <div class="stat-label">拓扑节点</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ edges.length }}</div>
        <div class="stat-label">拓扑链路</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ anchors.length }}</div>
        <div class="stat-label">锚点</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ staleEdgeCount }}</div>
        <div class="stat-label">失效链路</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">证据拓扑</span>
          <span class="toolbar-desc">
            节点与链路来自拓扑采集结果；拖动可查看局部关系，节点颜色按角色区分。
          </span>
        </div>
        <div class="workbench-card-actions">
          <el-input
            v-model="searchKeyword"
            clearable
            placeholder="搜索节点 / IP / MAC"
            style="width: 210px"
            @keyup.enter="searchTopology"
          />
          <el-button :loading="searching" @click="searchTopology">搜索</el-button>
          <el-button @click="openPathDialog">路径追踪</el-button>
          <el-checkbox v-model="includeStale" @change="load">显示失效链路</el-checkbox>
          <el-checkbox v-model="useSavedLayout" @change="renderChart">应用全局布局</el-checkbox>
          <el-button v-if="canManage" :loading="savingLayout" :disabled="!nodes.length" @click="saveLayout">
            保存布局
          </el-button>
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openDiscoveryDialog">发起采集</el-button>
          <el-button @click="openRunsDrawer">采集记录</el-button>
          <el-button @click="openProtocolDrawer">协议证据</el-button>
          <el-button @click="openLinksDialog">链路清单</el-button>
          <el-button @click="openSitesDialog">站点概览</el-button>
          <el-button v-if="canManage" @click="openIconsDialog">图标管理</el-button>
        </div>
      </div>

      <el-alert
        v-if="errorMessage"
        type="warning"
        :closable="false"
        show-icon
        :title="errorMessage"
        style="margin-bottom: 12px"
      />

      <div ref="chartRef" v-loading="loading" class="netops-topology-canvas" />
      <el-empty
        v-if="!loading && !nodes.length"
        description="暂无拓扑数据，完成拓扑采集后会自动生成"
        :image-size="80"
      />
    </div>

    <el-drawer v-model="detailVisible" :title="`拓扑节点 · ${activeNode?.display_name || activeNode?.canonical_key || ''}`" size="48%">
      <el-descriptions v-if="activeNode" :column="1" border size="small">
        <el-descriptions-item label="节点类型">{{ activeNode.node_type || '-' }}</el-descriptions-item>
        <el-descriptions-item label="角色">{{ activeNode.role_identity || '-' }}</el-descriptions-item>
        <el-descriptions-item label="设备">{{ activeNode.device_id || '-' }}</el-descriptions-item>
        <el-descriptions-item label="站点">{{ activeNode.site_id || '-' }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ activeNode.status || '-' }}</el-descriptions-item>
        <el-descriptions-item label="首次发现">{{ formatTime(activeNode.first_seen) }}</el-descriptions-item>
        <el-descriptions-item label="最近发现">{{ formatTime(activeNode.last_seen) }}</el-descriptions-item>
      </el-descriptions>

      <h4 class="netops-drawer-title">相邻链路</h4>
      <el-table :data="connectedEdges" size="small" stripe>
        <el-table-column prop="relation_type" label="关系" width="140" />
        <el-table-column label="对端" min-width="150">
          <template #default="{ row }">{{ peerName(row) }}</template>
        </el-table-column>
        <el-table-column label="接口" min-width="160">
          <template #default="{ row }">{{ edgeInterface(row) }}</template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="90" />
      </el-table>
    </el-drawer>

    <el-dialog v-model="searchDialogVisible" title="拓扑搜索结果" width="640px">
      <el-table
        :data="searchResults"
        size="small"
        stripe
        max-height="380"
        @row-click="focusSearchedNode"
      >
        <el-table-column label="名称" min-width="200">
          <template #default="{ row }">
            <span class="netops-node-name">{{ row.display_name || row.canonical_key || row.id }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="node_type" label="类型" width="100" />
        <el-table-column prop="device_id" label="设备" min-width="140" show-overflow-tooltip />
        <el-table-column prop="site_id" label="站点" min-width="120" show-overflow-tooltip />
        <el-table-column prop="status" label="状态" width="90" />
        <template #empty>
          <el-empty description="未找到匹配节点" :image-size="70" />
        </template>
      </el-table>
      <template #footer>
        <el-button @click="searchDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="pathDialogVisible" title="路径追踪" width="760px">
      <el-form label-width="80px">
        <el-form-item label="起始节点">
          <el-select v-model="pathForm.source" filterable placeholder="选择起始节点" style="width: 100%">
            <el-option v-for="node in nodeOptions" :key="node.id" :label="node.label" :value="node.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="目标节点">
          <el-select v-model="pathForm.target" filterable placeholder="选择目标节点" style="width: 100%">
            <el-option v-for="node in nodeOptions" :key="node.id" :label="node.label" :value="node.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <div class="netops-form-hint" style="margin-left: 0">
        按当前拓扑中的活动链路做无向最短路径，只读查询，不修改拓扑数据；结果会在画布中高亮节点。
      </div>
      <el-table v-if="pathRows.length" :data="pathRows" size="small" stripe max-height="360">
        <el-table-column type="index" label="#" width="50" />
        <el-table-column prop="type" label="类型" width="80" />
        <el-table-column prop="name" label="内容" min-width="240" show-overflow-tooltip />
        <el-table-column prop="detail" label="详情" min-width="220" show-overflow-tooltip />
      </el-table>
      <el-empty
        v-else-if="pathSearched"
        description="未找到可用路径"
        :image-size="70"
      />
      <template #footer>
        <el-button @click="pathDialogVisible = false">关闭</el-button>
        <el-button
          type="primary"
          :loading="pathLoading"
          :disabled="!pathForm.source || !pathForm.target"
          @click="runPathSearch"
        >
          查找路径
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="edgeDialogVisible" title="人工确认链路关系" width="520px">
      <el-descriptions v-if="activeEdge" :column="1" border size="small">
        <el-descriptions-item label="链路">{{ edgeNodeName(activeEdge.source_node_id) }} → {{ edgeNodeName(activeEdge.target_node_id) }}</el-descriptions-item>
        <el-descriptions-item label="当前关系">{{ relationLabel(activeEdge.relation_type) }}</el-descriptions-item>
        <el-descriptions-item label="来源">{{ activeEdge.is_manual ? '人工确认' : '自动发现' }}</el-descriptions-item>
      </el-descriptions>
      <el-form label-width="90px" style="margin-top: 16px">
        <el-form-item label="关系类型">
          <el-select v-model="edgeForm.relation_type" style="width: 100%" filterable>
            <el-option v-for="item in relationOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </el-form-item>
      </el-form>
      <div class="netops-form-hint" style="margin-left: 0">
        人工确认后该链路会标记为 manual，自动采集不会覆盖；变更会写入拓扑历史。
      </div>
      <template #footer>
        <el-button @click="edgeDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="edgeSaving" @click="saveEdgeRelation">保存关系</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="discoveryDialogVisible" title="发起拓扑采集" width="560px">
      <el-form label-width="100px">
        <el-form-item label="采集范围">
          <el-select v-model="discoveryForm.scope" style="width: 100%">
            <el-option label="全部在线设备" value="full" />
            <el-option label="指定站点" value="site" />
            <el-option label="指定设备" value="devices" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="discoveryForm.scope === 'site'" label="站点 ID">
          <el-input v-model="discoveryForm.site_id" />
        </el-form-item>
        <el-form-item v-if="discoveryForm.scope === 'devices'" label="设备 ID">
          <el-input v-model="discoveryForm.device_ids" placeholder="多个设备 ID 用逗号分隔" />
        </el-form-item>
        <div class="netops-form-hint">采集在后台逐个设备执行，单台失败只标记该设备失败，不影响其他设备。</div>
      </el-form>
      <template #footer>
        <el-button @click="discoveryDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="discoveryStarting" @click="startDiscovery">开始采集</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="runsDrawerVisible" title="拓扑采集记录" size="72%">
      <div class="netops-detail-toolbar">
        <el-button :loading="runsLoading" @click="loadRuns">刷新</el-button>
        <span class="netops-device-sub">最近 20 次采集；点击记录查看设备结果与 LLDP 证据。</span>
      </div>
      <el-table v-loading="runsLoading" :data="runs" stripe @row-click="openRunDetail">
        <el-table-column label="开始" width="170">
          <template #default="{ row }">{{ formatTime(row.started_at) }}</template>
        </el-table-column>
        <el-table-column prop="scope" label="范围" width="90" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="runTag(row.status)">{{ runLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="进度" width="110">
          <template #default="{ row }">{{ row.processed_devices || 0 }} / {{ row.total_devices || 0 }}</template>
        </el-table-column>
        <el-table-column label="成功 / 部分 / 失败" width="150">
          <template #default="{ row }">{{ row.success_devices || 0 }} / {{ row.partial_devices || 0 }} / {{ row.failed_devices || 0 }}</template>
        </el-table-column>
        <el-table-column prop="requested_by" label="发起人" width="120" />
        <el-table-column v-if="canManage" label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="warning" size="small" :disabled="!['pending', 'running'].includes(row.status)" @click.stop="cancelRun(row)">取消</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无采集记录" :image-size="80" />
        </template>
      </el-table>

      <template v-if="activeRun">
        <h4 class="netops-drawer-title">运行详情 · {{ activeRun.run?.id }}</h4>
        <el-descriptions :column="3" border size="small">
          <el-descriptions-item label="状态">{{ runLabel(activeRun.run?.status) }}</el-descriptions-item>
          <el-descriptions-item label="设备数">{{ activeRun.run?.total_devices ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="观测数">{{ activeRun.run?.total_observations ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="生成链路">{{ activeRun.run?.total_links ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="错误码">{{ activeRun.run?.last_error_code || '-' }}</el-descriptions-item>
          <el-descriptions-item label="完成时间">{{ formatTime(activeRun.run?.completed_at) }}</el-descriptions-item>
        </el-descriptions>
        <el-table :data="activeRun.devices || []" size="small" stripe style="margin-top: 12px" max-height="260">
          <el-table-column prop="hostname" label="设备" min-width="150" />
          <el-table-column prop="status" label="状态" width="90" />
          <el-table-column prop="attempt_count" label="尝试" width="70" />
          <el-table-column prop="error_code" label="错误码" min-width="160" />
          <el-table-column prop="error_message" label="错误信息" min-width="240" show-overflow-tooltip />
        </el-table>
      </template>
    </el-drawer>

    <el-drawer v-model="protocolDrawerVisible" title="拓扑协议证据" size="76%">
      <div class="netops-detail-toolbar">
        <el-select v-model="protocolFilters.protocol" style="width: 150px" @change="loadProtocolEvidence">
          <el-option label="全部协议" value="" />
          <el-option
            v-for="item in protocolOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
        <el-input
          v-model="protocolFilters.query"
          clearable
          placeholder="对端 / 设备 / IP"
          style="width: 200px"
          @keyup.enter="loadProtocolEvidence"
        />
        <el-checkbox v-model="protocolFilters.include_inactive" @change="loadProtocolEvidence">
          包含失效
        </el-checkbox>
        <el-button :loading="protocolLoading" @click="loadProtocolEvidence">刷新</el-button>
        <el-button v-if="canManage" type="primary" :loading="protocolCollecting" :disabled="!activeNode?.device_id" @click="collectProtocolEvidence">
          采集当前节点
        </el-button>
        <span class="netops-device-sub">
          仅展示拓扑节点选择后对应设备的协议观测；采集会通过设备凭据执行只读命令。
        </span>
      </div>

      <div class="protocol-summary-grid">
        <div class="audit-card audit-card--inline">
          <div class="stat-value">{{ protocolSummary.active || 0 }}</div>
          <div class="stat-label">活动观测</div>
        </div>
        <div class="audit-card audit-card--inline audit-card--warning">
          <div class="stat-value">{{ protocolSummary.stale || 0 }}</div>
          <div class="stat-label">失效观测</div>
        </div>
        <div class="audit-card audit-card--inline audit-card--success">
          <div class="stat-value">{{ protocolSummary.total || 0 }}</div>
          <div class="stat-label">观测总数</div>
        </div>
      </div>

      <div v-if="protocolSummary.by_protocol?.length" class="protocol-tag-row">
        <el-tag
          v-for="item in protocolSummary.by_protocol"
          :key="item.protocol"
          size="small"
          effect="plain"
        >
          {{ item.label }} · 活动 {{ item.active }} / 失效 {{ item.stale }}
        </el-tag>
      </div>

      <el-table v-loading="protocolLoading" :data="protocolItems" size="small" stripe max-height="520">
        <el-table-column label="协议" width="110">
          <template #default="{ row }">{{ protocolLabel(row.protocol) }}</template>
        </el-table-column>
        <el-table-column label="源设备" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.source_hostname || row.source_device_id }}</template>
        </el-table-column>
        <el-table-column label="对端" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.target_hostname || row.target_identity || row.target_ip || '-' }}</template>
        </el-table-column>
        <el-table-column label="接口" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.source_interface || '-' }} ↔ {{ row.target_interface || '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">{{ protocolState(row) }}</template>
        </el-table-column>
        <el-table-column prop="relation_type" label="关系" width="120" />
        <el-table-column label="置信度" width="90">
          <template #default="{ row }">{{ Math.round((row.confidence || 0) * 100) }}%</template>
        </el-table-column>
        <el-table-column label="最近观测" width="170">
          <template #default="{ row }">{{ formatTime(row.last_seen) }}</template>
        </el-table-column>
        <el-table-column label="有效" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '活动' : '失效' }}</el-tag>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无协议证据，请先对设备执行协议证据采集" :image-size="80" />
        </template>
      </el-table>

      <div class="protocol-pagination">
        <el-pagination
          v-model:current-page="protocolFilters.page"
          :page-size="protocolFilters.page_size"
          :total="protocolTotal"
          layout="total, prev, pager, next"
          background
          @current-change="loadProtocolEvidence"
        />
      </div>
    </el-drawer>

    <el-dialog v-model="sitesDialogVisible" title="站点概览" width="1040px">
      <div class="link-summary-row">
        <el-tag size="small" effect="plain">站点 {{ siteCards.length }} 个</el-tag>
        <el-tag size="small" effect="plain">设备 {{ siteTotals.devices }} 台</el-tag>
        <el-tag size="small" effect="plain">链路 {{ siteTotals.links }} 条</el-tag>
        <el-tag v-if="siteTotals.stale" size="small" type="warning" effect="plain">
          失效链路 {{ siteTotals.stale }} 条
        </el-tag>
        <el-button size="small" :loading="sitesLoading" @click="loadSites">刷新</el-button>
      </div>
      <el-table v-loading="sitesLoading" :data="siteCards" size="small" stripe max-height="520">
        <el-table-column label="站点" min-width="170" show-overflow-tooltip>
          <template #default="{ row }">{{ row.site_name || row.site_code || '未分配' }}</template>
        </el-table-column>
        <el-table-column prop="site_code" label="编码" width="120" show-overflow-tooltip />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.site_status === 'active' ? 'success' : 'info'">
              {{ row.site_status || 'active' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="device_count" label="设备" width="80" />
        <el-table-column label="在线 / 离线" width="120">
          <template #default="{ row }">{{ row.online_devices }} / {{ row.offline_devices }}</template>
        </el-table-column>
        <el-table-column prop="link_count" label="链路" width="80" />
        <el-table-column prop="cross_site_links" label="跨站点" width="90" />
        <el-table-column prop="stale_links" label="失效" width="80" />
        <el-table-column prop="orphan_devices" label="未解析" width="90" />
        <el-table-column label="最近采集" width="170">
          <template #default="{ row }">{{ formatTime(row.last_discovery_at) }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无站点拓扑数据" :image-size="70" />
        </template>
      </el-table>
      <template #footer>
        <el-button @click="sitesDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="linksDialogVisible" title="物理链路清单" width="1080px">
      <div class="netops-detail-toolbar">
        <el-select v-model="linkFilters.site_id" clearable placeholder="全部站点" style="width: 170px">
          <el-option v-for="site in topologySiteOptions" :key="site" :label="site" :value="site" />
        </el-select>
        <el-input v-model="linkFilters.rack_id" clearable placeholder="机架 ID / 编码" style="width: 170px" />
        <el-input v-model="linkFilters.limit" clearable placeholder="limit（不填返回全部）" style="width: 170px" />
        <el-checkbox v-model="linkFilters.include_stale">包含失效链路</el-checkbox>
        <el-button :loading="linksLoading" @click="loadLinks">查询</el-button>
      </div>
      <div class="link-summary-row">
        <el-tag size="small" effect="plain">共 {{ linkSummary.total }} 条链路</el-tag>
        <el-tag v-if="linkSummary.readModel" size="small" effect="plain">
          读取模型：{{ linkSummary.readModel }}
        </el-tag>
        <el-tag v-if="linkSummary.unmanagedCount" size="small" type="warning" effect="plain">
          未管理链路 {{ linkSummary.unmanagedCount }} 条
        </el-tag>
        <el-tag v-if="linkSummary.collectionAnomalies" size="small" type="danger" effect="plain">
          采集异常设备 {{ linkSummary.collectionAnomalies }} 台
        </el-tag>
      </div>
      <el-alert
        v-if="linkSummary.truncated"
        type="warning"
        :closable="false"
        show-icon
        title="结果已按 limit 截断，请缩小站点或机架范围。"
        style="margin-bottom: 12px"
      />
      <el-table v-loading="linksLoading" :data="linkItems" size="small" stripe max-height="520">
        <el-table-column label="源设备" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.source_hostname || row.source_device_id || '-' }}</template>
        </el-table-column>
        <el-table-column label="源接口" width="120" show-overflow-tooltip>
          <template #default="{ row }">{{ row.source_port_normalized || row.source_port || '-' }}</template>
        </el-table-column>
        <el-table-column label="对端设备" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.target_hostname || row.target_device_id || '-' }}</template>
        </el-table-column>
        <el-table-column label="对端接口" width="120" show-overflow-tooltip>
          <template #default="{ row }">{{ row.target_port_normalized || row.target_port || '-' }}</template>
        </el-table-column>
        <el-table-column label="站点" min-width="120" show-overflow-tooltip>
          <template #default="{ row }">{{ row.source_site_name || row.source_site_id || '-' }}</template>
        </el-table-column>
        <el-table-column label="类型" width="100">
          <template #default="{ row }">{{ row.link_kind || 'physical' }}</template>
        </el-table-column>
        <el-table-column label="链路状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="linkStateType(row.operational_state || row.status)">
              {{ linkStateLabel(row.operational_state || row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="证据" width="130">
          <template #default="{ row }">{{ evidenceLabel(row.evidence_status) }}</template>
        </el-table-column>
        <el-table-column label="最近观测" width="170">
          <template #default="{ row }">{{ formatTime(row.last_seen) }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无物理链路，请先执行拓扑采集" :image-size="70" />
        </template>
      </el-table>
      <template #footer>
        <el-button @click="linksDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="iconsDialogVisible" title="拓扑图标与布局" width="760px">
      <div class="netops-detail-toolbar">
        <el-select v-model="iconForm.device_type" style="width: 150px">
          <el-option v-for="item in deviceTypes" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-input v-model="iconForm.name" placeholder="图标名称" style="width: 180px" />
        <input ref="iconFileRef" type="file" accept=".svg,.png" />
        <el-button v-if="canManage" type="primary" :loading="iconUploading" @click="uploadIcon">上传图标</el-button>
      </div>
      <el-table :data="icons" size="small" stripe max-height="300">
        <el-table-column prop="name" label="图标" min-width="150" />
        <el-table-column prop="device_type" label="适用类型" width="130" />
        <el-table-column prop="content_type" label="格式" width="120" />
        <el-table-column label="类型默认" width="100">
          <template #default="{ row }">
            <el-tag v-if="iconDefaults[row.device_type] === row.id" size="small" type="success">默认</el-tag>
            <el-button v-else-if="canManage" link type="primary" size="small" @click="setDefaultIcon(row)">设为默认</el-button>
          </template>
        </el-table-column>
        <el-table-column label="设备图标" width="90">
          <template #default="{ row }">
            <el-button v-if="canManage" link type="primary" size="small" @click="assignIcon(row)">应用</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无自定义图标" :image-size="60" />
        </template>
      </el-table>
      <div class="netops-form-hint">点击“应用”把图标绑定到当前选中节点对应的设备；未绑定设备时使用类型默认图标。</div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { RefreshRight, Share } from '@element-plus/icons-vue'
import echarts from '@/lib/echarts'
import {
  cancelTopologyDiscoveryRun,
  collectTopologyProtocolEvidence,
  findTopologyPath,
  getTopologyDiscoveryRun,
  getTopologyGraph,
  getTopologyLinks,
  getTopologyNodeLayouts,
  getTopologySites,
  listTopologyDiscoveryRuns,
  listTopologyIcons,
  listTopologyProtocolEvidence,
  overrideTopologyEdgeRelation,
  saveTopologyNodeLayouts,
  searchTopologyGraph,
  setTopologyDeviceIcon,
  setTopologyIconDefault,
  triggerTopologyDiscovery,
  uploadTopologyIcon,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.topology.manage'))

const loading = ref(false)
const includeStale = ref(false)
const errorMessage = ref('')
const graph = ref({ nodes: [], edges: [], anchors: [] })
const chartRef = ref(null)

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}
let chart = null

const nodes = computed(() => graph.value.nodes || [])
const edges = computed(() => graph.value.edges || [])
const anchors = computed(() => graph.value.anchors || [])
const staleEdgeCount = computed(
  () => edges.value.filter(edge => edge.status === 'stale').length,
)

const detailVisible = ref(false)
const activeNode = ref(null)

const nodeLayouts = ref({})
const useSavedLayout = ref(true)
const savingLayout = ref(false)

const edgeDialogVisible = ref(false)
const edgeSaving = ref(false)
const activeEdge = ref(null)
const edgeForm = reactive({ relation_type: 'L2_NEIGHBOR' })

const searchKeyword = ref('')
const searching = ref(false)
const searchDialogVisible = ref(false)
const searchResults = ref([])

const pathDialogVisible = ref(false)
const pathLoading = ref(false)
const pathSearched = ref(false)
const pathForm = reactive({ source: '', target: '' })
const pathRows = ref([])

const nodeOptions = computed(() => [...nodes.value]
  .filter(node => node?.id)
  .sort((left, right) => nodeLabel(left).localeCompare(nodeLabel(right), 'zh-CN'))
  .map(node => ({ id: String(node.id), label: nodeLabel(node) })))

const topologySiteOptions = computed(() => [...new Set(
  nodes.value.map(node => String(node.site_id || '').trim()).filter(Boolean),
)].sort((left, right) => left.localeCompare(right, 'zh-CN')))

const relationOptions = [
  { value: 'L2_NEIGHBOR', label: 'L2 邻居（直连）' },
  { value: 'L3_NEIGHBOR', label: 'L3 邻居（路由）' },
  { value: 'PHYSICAL', label: '物理连接' },
  { value: 'HIERARCHICAL', label: '上下级' },
  { value: 'PEER', label: '对等互联' },
  { value: 'HA', label: 'HA 主备' },
  { value: 'HA_PEER', label: 'HA 对等' },
  { value: 'VRRP_HSRP', label: 'VRRP/HSRP' },
  { value: 'STACK', label: '堆叠' },
  { value: 'IRF', label: 'IRF' },
  { value: 'CSS', label: 'CSS' },
  { value: 'VC', label: 'VC' },
  { value: 'MLAG_PEER', label: 'M-LAG 对等' },
  { value: 'VPC_PEER', label: 'vPC 对等' },
  { value: 'TUNNEL', label: '隧道' },
  { value: 'WAN', label: 'WAN 链路' },
  { value: 'INTER_SITE', label: '跨站点' },
  { value: 'OOB', label: '带外管理' },
  { value: 'UNKNOWN', label: '未知' },
]

const discoveryDialogVisible = ref(false)
const discoveryStarting = ref(false)
const discoveryForm = reactive({ scope: 'full', site_id: '', device_ids: '' })

const runsDrawerVisible = ref(false)
const runsLoading = ref(false)
const runs = ref([])
const activeRun = ref(null)

const protocolDrawerVisible = ref(false)
const protocolLoading = ref(false)
const protocolCollecting = ref(false)
const protocolItems = ref([])
const protocolTotal = ref(0)
const protocolOptions = ref([])
const protocolSummary = ref({ active: 0, stale: 0, total: 0, by_protocol: [] })
const protocolFilters = reactive({
  protocol: '',
  query: '',
  include_inactive: false,
  page: 1,
  page_size: 20,
})

const iconsDialogVisible = ref(false)
const iconUploading = ref(false)
const icons = ref([])
const iconDefaults = ref({})
const iconOverrides = ref({})
const iconFileRef = ref(null)
const iconForm = reactive({ device_type: 'switch', name: '' })

const linksDialogVisible = ref(false)
const linksLoading = ref(false)
const linkItems = ref([])
const linkFilters = reactive({ site_id: '', rack_id: '', limit: '2000', include_stale: false })
const linkSummary = ref({
  total: 0,
  truncated: false,
  readModel: '',
  unmanagedCount: 0,
  collectionAnomalies: 0,
})

const sitesDialogVisible = ref(false)
const sitesLoading = ref(false)
const siteCards = ref([])
const siteTotals = computed(() => siteCards.value.reduce((acc, card) => ({
  devices: acc.devices + (card.device_count || 0),
  links: acc.links + (card.link_count || 0),
  stale: acc.stale + (card.stale_links || 0),
}), { devices: 0, links: 0, stale: 0 }))

const deviceTypes = [
  { value: 'switch', label: '交换机' },
  { value: 'router', label: '路由器' },
  { value: 'firewall', label: '防火墙' },
  { value: 'load_balancer', label: '负载均衡' },
  { value: 'waf', label: 'WAF' },
  { value: 'vpn_gateway', label: 'VPN 网关' },
  { value: 'server', label: '服务器' },
  { value: 'wireless_ap', label: '无线 AP' },
  { value: 'wireless_controller', label: '无线控制器' },
  { value: 'wireless', label: '无线' },
  { value: 'generic', label: '通用' },
]

const nodeNames = computed(() => {
  const map = {}
  nodes.value.forEach((node) => {
    map[node.id] = node.display_name || node.canonical_key || node.id
  })
  return map
})

const connectedEdges = computed(() => {
  if (!activeNode.value) return []
  return edges.value.filter(
    edge => edge.source_node_id === activeNode.value.id || edge.target_node_id === activeNode.value.id,
  )
})

function peerName(edge) {
  const peerId = edge.source_node_id === activeNode.value?.id
    ? edge.target_node_id
    : edge.source_node_id
  return nodeNames.value[peerId] || peerId
}

function edgeInterface(edge) {
  if (edge.source_node_id === activeNode.value?.id) {
    return edge.source_interface || edge.target_interface || '-'
  }
  return edge.target_interface || edge.source_interface || '-'
}

function edgeNodeName(nodeId) {
  return nodeNames.value[nodeId] || nodeId
}

function relationLabel(value) {
  const found = relationOptions.find(item => item.value === value)
  return found ? found.label : (value || '-')
}

function normalizeRelation(value) {
  const raw = String(value || '').toUpperCase()
  if (raw === 'L2') return 'L2_NEIGHBOR'
  if (raw === 'L3') return 'L3_NEIGHBOR'
  return raw || 'L2_NEIGHBOR'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function errorText(error, fallback) {
  const data = error?.response?.data
  if (typeof data === 'string' && data) return data
  if (data?.detail) return data.detail
  return fallback
}

function linkStateType(state) {
  return {
    up: 'success',
    degraded: 'warning',
    down: 'danger',
    stale: 'info',
    unknown: 'info',
  }[state] || 'info'
}

function linkStateLabel(state) {
  return {
    up: '正常',
    degraded: '降级',
    down: '中断',
    stale: '失效',
    unknown: '未知',
  }[state] || '未知'
}

function evidenceLabel(status) {
  return {
    bidirectional_confirmed: '双向确认',
    single_sided_evidence: '单向证据',
    'neighbor_mismatch': '对端不一致',
    stale: '证据过期',
    not_applicable: '不适用',
    unknown: '未知',
  }[status] || '未知'
}

function openLinksDialog() {
  linksDialogVisible.value = true
  loadLinks()
}

async function loadLinks() {
  linksLoading.value = true
  try {
    const params = {}
    if (linkFilters.site_id) params.site_id = linkFilters.site_id
    const rackId = String(linkFilters.rack_id || '').trim()
    if (rackId) params.rack_id = rackId
    const limit = String(linkFilters.limit || '').trim()
    if (limit) params.limit = limit
    if (linkFilters.include_stale) params.include_stale = 'true'
    const data = await getTopologyLinks(params)
    linkItems.value = data?.links || []
    linkSummary.value = {
      total: linkItems.value.length,
      truncated: Boolean(data?.truncated),
      readModel: data?.graph_read_model || '',
      unmanagedCount: (data?.unmanaged_links || []).length,
      collectionAnomalies: Object.keys(data?.device_collection_status || {}).length,
    }
  } catch (error) {
    linkItems.value = []
    linkSummary.value = {
      total: 0,
      truncated: false,
      readModel: '',
      unmanagedCount: 0,
      collectionAnomalies: 0,
    }
    ElMessage.error(errorText(error, '链路清单加载失败'))
  } finally {
    linksLoading.value = false
  }
}

function openSitesDialog() {
  sitesDialogVisible.value = true
  loadSites()
}

async function loadSites() {
  sitesLoading.value = true
  try {
    const data = await getTopologySites()
    siteCards.value = data?.items || []
  } catch (error) {
    siteCards.value = []
    ElMessage.error(errorText(error, '站点概览加载失败'))
  } finally {
    sitesLoading.value = false
  }
}

function nodeLabel(node) {
  if (!node) return ''
  const name = node.display_name || node.canonical_key || node.id
  const metadata = node.metadata || {}
  const address = metadata.management_ip || metadata.ip_address || metadata.ip || ''
  const suffix = [address, node.node_type].filter(Boolean).join(' · ')
  return suffix ? `${name} · ${suffix}` : String(name)
}

async function searchTopology() {
  const keyword = searchKeyword.value.trim()
  if (!keyword) {
    ElMessage.warning('请输入搜索关键词')
    return
  }
  searching.value = true
  try {
    const data = await searchTopologyGraph({ q: keyword, limit: 30 })
    searchResults.value = data?.nodes || []
    searchDialogVisible.value = true
  } catch (error) {
    ElMessage.error(errorText(error, '拓扑搜索失败'))
  } finally {
    searching.value = false
  }
}

function focusSearchedNode(row) {
  const full = nodes.value.find(node => String(node.id) === String(row.id))
  searchDialogVisible.value = false
  if (!full) return
  activeNode.value = full
  detailVisible.value = true
  const index = nodes.value.findIndex(node => String(node.id) === String(full.id))
  if (chart && index >= 0) {
    chart.dispatchAction({ type: 'downplay', seriesIndex: 0 })
    chart.dispatchAction({ type: 'highlight', seriesIndex: 0, dataIndex: index })
  }
}

function openPathDialog() {
  pathForm.source = activeNode.value?.id ? String(activeNode.value.id) : ''
  pathForm.target = ''
  pathRows.value = []
  pathSearched.value = false
  pathDialogVisible.value = true
}

function buildPathRows(path) {
  return (path || []).map((item) => {
    if (item?.type === 'node') {
      const node = item.data || {}
      return {
        type: '节点',
        name: node.display_name || node.canonical_key || node.id,
        detail: [node.node_type, node.device_id, node.site_id].filter(Boolean).join(' · '),
      }
    }
    const edge = item?.data || {}
    return {
      type: '链路',
      name: relationLabel(edge.relation_type),
      detail: `${edge.source_interface || '-'} ↔ ${edge.target_interface || '-'}`,
    }
  })
}

function highlightPath(path) {
  if (!chart) return
  chart.dispatchAction({ type: 'downplay', seriesIndex: 0 })
  ;(path || []).filter(item => item?.type === 'node').forEach((item) => {
    const index = nodes.value.findIndex(node => String(node.id) === String(item.data?.id))
    if (index >= 0) {
      chart.dispatchAction({ type: 'highlight', seriesIndex: 0, dataIndex: index })
    }
  })
}

async function runPathSearch() {
  if (!pathForm.source || !pathForm.target) return
  pathLoading.value = true
  pathSearched.value = false
  try {
    const data = await findTopologyPath({
      source: pathForm.source,
      target: pathForm.target,
    })
    pathRows.value = buildPathRows(data?.path)
    pathSearched.value = true
    highlightPath(data?.path)
  } catch (error) {
    pathRows.value = []
    pathSearched.value = true
    if (error?.response?.status === 404) {
      ElMessage.warning(errorText(error, '未找到可用路径'))
    } else {
      ElMessage.error(errorText(error, '路径追踪失败'))
    }
  } finally {
    pathLoading.value = false
  }
}

function runTag(status) {
  return {
    pending: 'info',
    running: 'warning',
    completed: 'success',
    partial: 'warning',
    failed: 'danger',
    cancelled: 'info',
  }[status] || 'info'
}

function runLabel(status) {
  return {
    pending: '待执行',
    running: '采集中',
    completed: '已完成',
    partial: '部分完成',
    failed: '失败',
    cancelled: '已取消',
  }[status] || status || '-'
}

function openDiscoveryDialog() {
  Object.assign(discoveryForm, { scope: 'full', site_id: '', device_ids: '' })
  discoveryDialogVisible.value = true
}

async function startDiscovery() {
  const payload = { scope: discoveryForm.scope }
  if (discoveryForm.scope === 'site') payload.site_id = discoveryForm.site_id.trim()
  if (discoveryForm.scope === 'devices') {
    payload.device_ids = discoveryForm.device_ids
      .split(',')
      .map(item => item.trim())
      .filter(Boolean)
  }
  discoveryStarting.value = true
  try {
    const data = await triggerTopologyDiscovery(payload)
    ElMessage.success(`采集已启动，共 ${data?.device_count ?? 0} 台设备`)
    discoveryDialogVisible.value = false
    await loadRuns()
    runsDrawerVisible.value = true
  } catch (error) {
    ElMessage.error(errorText(error, '发起拓扑采集失败'))
  } finally {
    discoveryStarting.value = false
  }
}

function openRunsDrawer() {
  runsDrawerVisible.value = true
  loadRuns()
}

async function loadRuns() {
  runsLoading.value = true
  try {
    const data = await listTopologyDiscoveryRuns({ limit: 20 })
    runs.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorText(error, '读取采集记录失败'))
  } finally {
    runsLoading.value = false
  }
}

async function openRunDetail(row) {
  try {
    activeRun.value = await getTopologyDiscoveryRun(row.id, { device_limit: 100 })
  } catch (error) {
    ElMessage.error(errorText(error, '读取采集详情失败'))
  }
}

async function cancelRun(row) {
  try {
    await ElMessageBox.confirm('取消本次拓扑采集？已完成的设备结果会保留。', '取消采集', { type: 'warning' })
  } catch {
    return
  }
  try {
    await cancelTopologyDiscoveryRun(row.id)
    ElMessage.success('已请求取消采集')
    await loadRuns()
  } catch (error) {
    ElMessage.error(errorText(error, '取消采集失败'))
  }
}

function openProtocolDrawer() {
  protocolDrawerVisible.value = true
  loadProtocolEvidence()
}

function protocolLabel(value) {
  const found = protocolOptions.value.find(item => item.value === value)
  return found ? found.label : (value || '-')
}

function protocolState(row) {
  const metadata = row.metadata || {}
  return metadata.state || metadata.role || metadata.session_type || metadata.area || '-'
}

async function loadProtocolEvidence() {
  protocolLoading.value = true
  try {
    const params = {
      protocol: protocolFilters.protocol || undefined,
      query: protocolFilters.query.trim() || undefined,
      include_inactive: protocolFilters.include_inactive ? 'true' : undefined,
      page: protocolFilters.page,
      page_size: protocolFilters.page_size,
    }
    if (activeNode.value?.device_id) params.device_id = activeNode.value.device_id
    const data = await listTopologyProtocolEvidence(params)
    protocolItems.value = data?.items || []
    protocolTotal.value = data?.total || 0
    protocolOptions.value = data?.protocols || protocolOptions.value
    protocolSummary.value = data?.summary || { active: 0, stale: 0, total: 0, by_protocol: [] }
  } catch (error) {
    protocolItems.value = []
    protocolTotal.value = 0
    ElMessage.error(errorText(error, '读取协议证据失败'))
  } finally {
    protocolLoading.value = false
  }
}

async function collectProtocolEvidence() {
  const deviceId = activeNode.value?.device_id
  if (!deviceId) {
    ElMessage.warning('请先在拓扑图中选择一台设备节点')
    return
  }
  try {
    await ElMessageBox.confirm(
      '将通过设备凭据执行只读 show 命令采集 OSPF / IS-IS / BGP / 路由表 / 接口描述 / STP 证据，可能耗时数十秒。',
      '采集协议证据',
      { type: 'warning' },
    )
  } catch {
    return
  }
  protocolCollecting.value = true
  try {
    const data = await collectTopologyProtocolEvidence(deviceId)
    ElMessage.success(`采集完成，写入 ${data?.observations_count ?? 0} 条协议观测`)
    await loadProtocolEvidence()
  } catch (error) {
    ElMessage.error(errorText(error, '协议证据采集失败'))
  } finally {
    protocolCollecting.value = false
  }
}

function openIconsDialog() {
  iconsDialogVisible.value = true
  loadIcons()
}

async function loadIcons() {
  try {
    const data = await listTopologyIcons()
    icons.value = data?.icons || []
    iconDefaults.value = data?.type_defaults || {}
    iconOverrides.value = data?.device_overrides || {}
    if (graph.value.nodes?.length) renderChart()
  } catch (error) {
    ElMessage.error(errorText(error, '读取拓扑图标失败'))
  }
}

async function uploadIcon() {
  const file = iconFileRef.value?.files?.[0]
  if (!file) {
    ElMessage.warning('请选择 SVG 或 PNG 文件')
    return
  }
  if (!iconForm.name.trim()) {
    ElMessage.warning('请输入图标名称')
    return
  }
  const formData = new FormData()
  formData.append('file', file)
  formData.append('device_type', iconForm.device_type)
  formData.append('name', iconForm.name.trim())
  iconUploading.value = true
  try {
    await uploadTopologyIcon(formData)
    ElMessage.success('图标已上传')
    iconForm.name = ''
    if (iconFileRef.value) iconFileRef.value.value = ''
    await loadIcons()
  } catch (error) {
    ElMessage.error(errorText(error, '上传图标失败'))
  } finally {
    iconUploading.value = false
  }
}

async function setDefaultIcon(row) {
  try {
    await setTopologyIconDefault(row.device_type, row.id)
    ElMessage.success('已设为类型默认图标')
    await loadIcons()
  } catch (error) {
    ElMessage.error(errorText(error, '设置默认图标失败'))
  }
}

function nodeDeviceType(node) {
  const metadata = node?.metadata || {}
  return String(
    metadata.device_type || metadata.device_category || metadata.type || 'generic',
  ).toLowerCase()
}

function iconForNode(node) {
  const override = iconOverrides.value?.[node.device_id]
  const iconId = override?.icon_id || iconDefaults.value?.[nodeDeviceType(node)]
  const icon = (icons.value || []).find(item => item.id === iconId)
  return icon ? `image://${icon.content_url}` : null
}

async function assignIcon(row) {
  const node = activeNode.value
  if (!node?.device_id) {
    ElMessage.warning('请先在拓扑图中选择一台设备节点')
    return
  }
  try {
    await setTopologyDeviceIcon(node.device_id, {
      device_type: row.device_type,
      icon_id: row.id,
    })
    ElMessage.success('设备图标已更新')
    await loadIcons()
  } catch (error) {
    ElMessage.error(errorText(error, '设置设备图标失败'))
  }
}

function captureLayout() {
  const series = chart?.getModel?.()?.getSeriesByIndex?.(0)
  const data = series?.getData?.()
  if (!data) return {}
  const positions = {}
  data.each((idx) => {
    const item = data.getRawDataItem(idx) || {}
    const layout = data.getItemLayout(idx)
    if (!item.id || !Array.isArray(layout)) return
    const x = Number(layout[0])
    const y = Number(layout[1])
    if (!Number.isFinite(x) || !Number.isFinite(y)) return
    positions[String(item.id)] = {
      x: Math.round(x * 100) / 100,
      y: Math.round(y * 100) / 100,
    }
  })
  return positions
}

async function saveLayout() {
  const positions = captureLayout()
  if (!Object.keys(positions).length) {
    ElMessage.warning('当前没有可保存的节点坐标，请先等待图布局完成')
    return
  }
  savingLayout.value = true
  try {
    const data = await saveTopologyNodeLayouts(positions)
    nodeLayouts.value = { ...nodeLayouts.value, ...(data?.positions || positions) }
    ElMessage.success(`已保存 ${data?.saved ?? Object.keys(positions).length} 个节点布局，所有用户共享`)
    renderChart()
  } catch (error) {
    ElMessage.error(errorText(error, '保存拓扑布局失败'))
  } finally {
    savingLayout.value = false
  }
}

function renderChart() {
  if (!chartRef.value) return
  if (!chart) chart = echarts.init(chartRef.value)
  const categories = [...new Set(nodes.value.map(node => node.node_type || 'unknown'))]
  const pinned = {}
  nodes.value.forEach((node) => {
    const saved = useSavedLayout.value
      ? (nodeLayouts.value[node.id] || node.layout_override || {})
      : {}
    const x = Number(saved?.x)
    const y = Number(saved?.y)
    if (Number.isFinite(x) && Number.isFinite(y)) pinned[node.id] = { x, y }
  })
  const fixedLayout = Object.keys(pinned).length > 0
  const unpositioned = nodes.value.filter(node => !pinned[node.id])
  chart.setOption({
    tooltip: {
      formatter: (params) => {
        if (params.dataType === 'edge') {
          return `${escapeHtml(params.data.relation_type || '链路')}<br/>${escapeHtml(params.data.label || '')}`
        }
        return `${escapeHtml(params.data.name)}<br/>${escapeHtml(params.data.nodeType || '')}`
      },
    },
    legend: [{ data: categories, bottom: 0 }],
    series: [{
      type: 'graph',
      layout: fixedLayout ? 'none' : 'force',
      roam: true,
      draggable: true,
      label: { show: true, fontSize: 11 },
      edgeSymbol: ['none', 'arrow'],
      force: { repulsion: 420, edgeLength: [80, 200], gravity: 0.08 },
      categories: categories.map(name => ({ name })),
      data: nodes.value.map((node) => {
        const iconUrl = iconForNode(node)
        let position = pinned[node.id]
        if (!position && fixedLayout) {
          const index = unpositioned.findIndex(item => item.id === node.id)
          const angle = (index / Math.max(unpositioned.length, 1)) * Math.PI * 2
          position = { x: Math.cos(angle) * 320, y: Math.sin(angle) * 320 }
        }
        return {
          id: String(node.id),
          name: node.display_name || node.canonical_key || node.id,
          category: categories.indexOf(node.node_type || 'unknown'),
          nodeType: node.node_type || '',
          raw: node,
          ...(position ? { x: position.x, y: position.y } : {}),
          ...(iconUrl ? { symbol: iconUrl, symbolSize: [28, 28] } : { symbolSize: node.node_type === 'site' ? 30 : 20 }),
          itemStyle: node.status === 'stale' ? { opacity: 0.45 } : undefined,
        }
      }),
      links: edges.value.map((edge) => ({
        source: String(edge.source_node_id),
        target: String(edge.target_node_id),
        relation_type: edge.relation_type || '',
        raw: edge,
        label: {
          show: Boolean(edge.is_manual),
          formatter: edge.is_manual ? relationLabel(edge.relation_type) : '',
          fontSize: 10,
        },
        lineStyle: {
          type: edge.status === 'stale' ? 'dashed' : 'solid',
          opacity: edge.status === 'stale' ? 0.45 : 0.8,
          width: edge.is_manual ? 2 : 1,
        },
      })),
    }],
  }, true)
  chart.off('click')
  chart.on('click', (params) => {
    if (params.dataType === 'node') {
      activeNode.value = params.data.raw || null
      detailVisible.value = true
    } else if (params.dataType === 'edge' && params.data?.raw) {
      activeEdge.value = params.data.raw
      edgeForm.relation_type = normalizeRelation(params.data.raw.relation_type)
      edgeDialogVisible.value = true
    }
  })
}

async function saveEdgeRelation() {
  const edge = activeEdge.value
  if (!edge?.id) return
  edgeSaving.value = true
  try {
    const data = await overrideTopologyEdgeRelation(edge.id, edgeForm.relation_type)
    const target = edges.value.find(item => item.id === edge.id)
    if (target) {
      target.relation_type = data?.relation_type || edgeForm.relation_type
      target.is_manual = true
      target.manual_confirmed = true
    }
    edgeDialogVisible.value = false
    ElMessage.success('链路关系已人工确认')
    renderChart()
  } catch (error) {
    ElMessage.error(errorText(error, '保存链路关系失败'))
  } finally {
    edgeSaving.value = false
  }
}

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await getTopologyGraph({ include_stale: includeStale.value, limit: 2000 })
    graph.value = data || { nodes: [], edges: [], anchors: [] }
    try {
      const layoutData = await getTopologyNodeLayouts()
      nodeLayouts.value = layoutData?.positions || {}
    } catch {
      nodeLayouts.value = {}
    }
    await loadIcons()
    await nextTick()
    renderChart()
    if (!nodes.value.length) {
      errorMessage.value = '尚未生成拓扑节点。需要先运行拓扑采集或导入 LLDP/邻居证据。'
    }
  } catch (error) {
    graph.value = { nodes: [], edges: [], anchors: [] }
    errorMessage.value = error?.response?.data?.detail || '读取拓扑失败'
    renderChart()
  } finally {
    loading.value = false
  }
}

function handleResize() {
  chart?.resize()
}

onMounted(() => {
  load()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
.netops-node-name {
  font-weight: 600;
}

.netops-topology-canvas {
  width: 100%;
  height: 620px;
}

.netops-drawer-title {
  margin: 20px 0 12px;
}

.netops-detail-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.link-summary-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.netops-device-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-form-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
  margin-left: 100px;
}

.protocol-summary-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}

.protocol-tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.protocol-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

@media (max-width: 768px) {
  .protocol-summary-grid {
    grid-template-columns: 1fr;
  }
}
</style>