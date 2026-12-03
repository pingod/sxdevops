<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Guide /></el-icon></span>
          <h2>IP 定位</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ endpointStats.total }}</div>
        <div class="stat-label">活跃终端</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ arpStats.total }}</div>
        <div class="stat-label">ARP 条目</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ arpStats.out_of_scope_total || 0 }}</div>
        <div class="stat-label">域外采集设备</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--danger': locateResult && !locateResult.found }">
        <div class="stat-value">{{ locateResult ? (locateResult.found ? '已定位' : '未命中') : '-' }}</div>
        <div class="stat-label">最近定位</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane label="IP 定位" name="locate">
          <div class="netops-locate-bar">
            <el-input
              v-model="targetIp"
              placeholder="输入 IPv4 / IPv6 地址，例如 10.20.0.15"
              clearable
              style="max-width: 360px"
              @keyup.enter="locate"
            />
            <el-checkbox v-model="forceRefresh">强制刷新</el-checkbox>
            <el-button v-if="canLocate" type="primary" :loading="locating" @click="locate">开始定位</el-button>
            <span class="netops-device-sub">定位会优先读取事实库缓存，未命中时按需连接网络设备采集 ARP / MAC 表。</span>
          </div>

          <template v-if="locateResult">
            <el-descriptions :column="4" border size="small">
              <el-descriptions-item label="目标 IP">{{ locateResult.target_ip }}</el-descriptions-item>
              <el-descriptions-item label="命中">{{ locateResult.found ? '是' : '否' }}</el-descriptions-item>
              <el-descriptions-item label="MAC">{{ locateResult.mac_display || locateResult.mac || '-' }}</el-descriptions-item>
              <el-descriptions-item label="ARP 来源">{{ locateResult.arp_source?.device_name || locateResult.arp_source?.device || '-' }}</el-descriptions-item>
              <el-descriptions-item label="接入设备">{{ locateResult.context?.l2?.switch_name || '-' }}</el-descriptions-item>
              <el-descriptions-item label="端口">{{ locateResult.context?.l2?.port || '-' }}</el-descriptions-item>
              <el-descriptions-item label="VLAN">{{ locateResult.context?.l2?.vlan || '-' }}</el-descriptions-item>
              <el-descriptions-item label="端口可信度">{{ locateResult.context?.l2?.port_confidence || '-' }}</el-descriptions-item>
              <el-descriptions-item label="地址类型">{{ locateResult.context?.address?.network_type || locateResult.address_role || '-' }}</el-descriptions-item>
              <el-descriptions-item label="前缀">{{ locateResult.prefix_info?.prefix || locateResult.context?.address?.prefix || '-' }}</el-descriptions-item>
              <el-descriptions-item label="缓存命中">{{ locateResult.cache?.arp_cache_hit ? '是' : '否' }}</el-descriptions-item>
              <el-descriptions-item label="定位时间">{{ formatTime(locateResult.timestamp) }}</el-descriptions-item>
            </el-descriptions>

            <h4 class="netops-drawer-title">定位位置</h4>
            <el-table :data="locateResult.locations || []" size="small" stripe>
              <el-table-column label="设备" min-width="180">
                <template #default="{ row }">{{ row.switch_name || row.switch_id || '-' }}</template>
              </el-table-column>
              <el-table-column prop="port" label="端口" width="160" />
              <el-table-column prop="vlan" label="VLAN" width="100" />
              <el-table-column label="类型" width="160">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.is_uplink ? 'info' : 'success'">{{ row.type || '-' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="note" label="说明" min-width="260" />
              <template #empty><el-empty description="未发现接入位置" :image-size="70" /></template>
            </el-table>

            <div v-if="locateResult.errors?.length" class="netops-locate-errors">
              <el-alert
                v-for="(item, index) in locateResult.errors"
                :key="index"
                :title="typeof item === 'string' ? item : (item.message || JSON.stringify(item))"
                type="warning"
                :closable="false"
                show-icon
              />
            </div>
          </template>
          <el-empty v-else description="输入 IP 地址开始定位" :image-size="90" />
        </el-tab-pane>

        <el-tab-pane label="MAC 定位" name="mac-locate">
          <div class="netops-locate-bar">
            <el-input
              v-model="macLocateForm.mac"
              placeholder="输入 MAC，例如 aa:bb:cc:dd:ee:ff / aabb.ccdd.eeff"
              clearable
              style="max-width: 360px"
              @keyup.enter="locateMacAddress"
            />
            <el-select
              v-model="macLocateForm.site_id"
              clearable
              filterable
              placeholder="全部站点"
              style="width: 200px"
            >
              <el-option
                v-for="site in macLocateSites"
                :key="site.id"
                :label="site.site_name || site.site_code || site.id"
                :value="site.id"
              />
            </el-select>
            <el-button v-if="canLocate" type="primary" :loading="macLocating" @click="locateMacAddress">开始定位</el-button>
            <span class="netops-device-sub">在最近的 MAC 表快照、拓扑上联与反向 ARP/ND 观测中反查接入位置，不会实时连接设备。</span>
          </div>

          <template v-if="macLocateResult">
            <el-descriptions :column="4" border size="small">
              <el-descriptions-item label="目标 MAC">{{ macLocateResult.mac_display || macLocateResult.mac || '-' }}</el-descriptions-item>
              <el-descriptions-item label="命中">{{ macLocateResult.found ? '是' : '否' }}</el-descriptions-item>
              <el-descriptions-item label="关联 IP">{{ macLocateResult.ip || '-' }}</el-descriptions-item>
              <el-descriptions-item label="厂商">
                <el-tag v-if="macLocateResult.vendor" size="small" type="info">{{ macLocateResult.vendor }}</el-tag>
                <span v-else>-</span>
              </el-descriptions-item>
              <el-descriptions-item label="检索设备">
                {{ (macLocateResult.scope?.authorized_device_count ?? 0) }} 台{{ macLocateResult.scope?.site_id ? ' · 站点过滤' : '' }}
              </el-descriptions-item>
              <el-descriptions-item label="ARP 来源">
                {{ macLocateResult.arp_source?.device || macLocateResult.arp_source?.device_id || '-' }}
              </el-descriptions-item>
              <el-descriptions-item label="来源接口">{{ macLocateResult.arp_source?.interface || '-' }}</el-descriptions-item>
              <el-descriptions-item label="来源 VLAN">{{ macLocateResult.arp_source?.vlan || '-' }}</el-descriptions-item>
              <el-descriptions-item label="耗时">{{ macLocateResult.elapsed_ms }} ms</el-descriptions-item>
            </el-descriptions>

            <el-alert
              v-if="macLocateResult.message"
              :title="macLocateResult.message"
              :type="macLocateResult.found ? 'success' : 'warning'"
              :closable="false"
              show-icon
              class="netops-locate-note"
            />

            <h4 class="netops-drawer-title">接入位置</h4>
            <el-table :data="macLocateResult.locations || []" size="small" stripe>
              <el-table-column label="交换机" min-width="180">
                <template #default="{ row }">{{ row.switch_name || row.switch_id || '-' }}</template>
              </el-table-column>
              <el-table-column prop="port" label="端口" width="170" />
              <el-table-column prop="vlan" label="VLAN" width="90" />
              <el-table-column label="类型" width="90">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.is_uplink ? 'warning' : 'success'" effect="plain">
                    {{ row.is_uplink ? '上联' : '接入' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="上联邻居" min-width="200">
                <template #default="{ row }">
                  <span v-if="!row.uplink_neighbors?.length">-</span>
                  <span v-else>
                    {{ row.uplink_neighbors.map(item => `${item.neighbor_device_name || item.neighbor_device_id}:${item.neighbor_port || '-'}`).join('，') }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column label="停止原因" min-width="200" show-overflow-tooltip>
                <template #default="{ row }">{{ row.stop_reason_label || row.stop_reason || '-' }}</template>
              </el-table-column>
              <el-table-column label="观测时间" width="180">
                <template #default="{ row }">{{ formatTime(row.observed_at) }}</template>
              </el-table-column>
              <template #empty><el-empty description="未发现该 MAC 的接入位置" :image-size="70" /></template>
            </el-table>

            <template v-if="macLocateResult.related_ips?.length">
              <h4 class="netops-drawer-title">关联 IP（反向 ARP / ND）</h4>
              <el-table :data="macLocateResult.related_ips" size="small" stripe max-height="260">
                <el-table-column prop="ip" label="IP" width="160" />
                <el-table-column label="来源" width="90">
                  <template #default="{ row }">{{ row.source === 'ndp' ? 'ND' : 'ARP' }}</template>
                </el-table-column>
                <el-table-column label="设备" min-width="160">
                  <template #default="{ row }">{{ row.device_name || row.device_id || '-' }}</template>
                </el-table-column>
                <el-table-column prop="interface_name" label="接口" width="160" />
                <el-table-column prop="vlan" label="VLAN" width="90" />
                <el-table-column label="观测时间" width="180">
                  <template #default="{ row }">{{ formatTime(row.observed_at) }}</template>
                </el-table-column>
              </el-table>
            </template>

            <template v-if="macLocateResult.trace_steps?.length">
              <h4 class="netops-drawer-title">追踪步骤</h4>
              <el-table :data="macLocateResult.trace_steps" size="small" stripe max-height="260">
                <el-table-column label="步骤" width="120">
                  <template #default="{ row }">{{ row.step || '-' }}</template>
                </el-table-column>
                <el-table-column label="设备" min-width="160">
                  <template #default="{ row }">{{ row.device_name || row.device_id || '-' }}</template>
                </el-table-column>
                <el-table-column prop="port" label="端口" width="160" />
                <el-table-column prop="vlan" label="VLAN" width="90" />
                <el-table-column label="停止原因" min-width="200" show-overflow-tooltip>
                  <template #default="{ row }">{{ row.stop_reason_label || row.stop_reason || '-' }}</template>
                </el-table-column>
                <el-table-column label="观测时间" width="180">
                  <template #default="{ row }">{{ formatTime(row.observed_at) }}</template>
                </el-table-column>
              </el-table>
            </template>
          </template>
          <el-empty v-else description="输入 MAC 地址开始定位" :image-size="90" />
        </el-tab-pane>

        <el-tab-pane label="路径诊断" name="diagnose">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="diagnoseForm.source_ip" placeholder="源 IP" style="width: 170px" />
              <el-input v-model="diagnoseForm.target_ip" placeholder="目标 IP" style="width: 170px" />
              <el-input-number v-model="diagnoseForm.port" :min="1" :max="65535" style="width: 120px" />
              <el-select v-model="diagnoseForm.protocol" style="width: 110px">
                <el-option label="TCP" value="TCP" />
                <el-option label="UDP" value="UDP" />
                <el-option label="ICMP" value="ICMP" />
              </el-select>
              <el-input v-model="diagnoseForm.vrf" placeholder="VRF（可空）" style="width: 140px" />
              <el-button v-if="canLocate" type="primary" :loading="diagnosing" @click="runDiagnose">开始诊断</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canIpamManage" :loading="nsotSyncing" @click="runNsot">NSOT 同步</el-button>
            </div>
          </div>

          <template v-if="diagnoseResult">
            <el-descriptions :column="4" border size="small">
              <el-descriptions-item label="运行编号">{{ diagnoseResult.diagnosis_run_id || '-' }}</el-descriptions-item>
              <el-descriptions-item label="源 / 目标">
                {{ diagnoseResult.source_ip || diagnoseForm.source_ip }} → {{ diagnoseResult.target_ip || diagnoseForm.target_ip }}
              </el-descriptions-item>
              <el-descriptions-item label="端口 / 协议">
                {{ diagnoseResult.port || diagnoseForm.port }} / {{ diagnoseResult.protocol || diagnoseForm.protocol }}
              </el-descriptions-item>
              <el-descriptions-item label="开始时间">{{ formatTime(diagnoseResult.diagnosis_started_at) }}</el-descriptions-item>
            </el-descriptions>

            <h4 class="netops-drawer-title">诊断步骤</h4>
            <el-table :data="diagnoseResult.steps || []" size="small" stripe>
              <el-table-column prop="name" label="步骤" min-width="220" />
              <el-table-column label="状态" width="100">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.status === 'success' ? 'success' : row.status === 'failed' ? 'danger' : 'info'">
                    {{ row.status || '-' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="message" label="说明" min-width="300" show-overflow-tooltip />
              <template #empty><el-empty description="暂无诊断步骤" :image-size="70" /></template>
            </el-table>

            <h4 class="netops-drawer-title">路径跳点</h4>
            <el-table :data="diagnoseResult.hops || []" size="small" stripe>
              <el-table-column label="序号" width="70">
                <template #default="{ $index }">{{ $index + 1 }}</template>
              </el-table-column>
              <el-table-column prop="device_name" label="设备" min-width="180" />
              <el-table-column prop="ingress_interface" label="入接口" width="160" />
              <el-table-column prop="egress_interface" label="出接口" width="160" />
              <el-table-column prop="status" label="状态" width="100" />
              <template #empty><el-empty description="未采集到路径跳点" :image-size="70" /></template>
            </el-table>
          </template>
          <el-empty v-else description="填写源与目标地址开始路径诊断" :image-size="90" />
        </el-tab-pane>

        <el-tab-pane label="连通性探测" name="probe">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="probeForm.target" placeholder="目标地址" style="width: 190px" />
              <el-checkbox-group v-model="probeForm.tests">
                <el-checkbox label="ping" value="ping">Ping</el-checkbox>
                <el-checkbox label="tcp" value="tcp">TCP</el-checkbox>
                <el-checkbox label="traceroute" value="traceroute">Traceroute</el-checkbox>
              </el-checkbox-group>
              <el-input v-model="probePorts" placeholder="TCP 端口，逗号分隔" style="width: 190px" />
              <el-button v-if="canLocate" type="primary" :loading="probing" @click="runProbe">开始探测</el-button>
            </div>
          </div>

          <template v-if="probeResult">
            <el-descriptions :column="3" border size="small">
              <el-descriptions-item label="目标">{{ probeResult.target || '-' }}</el-descriptions-item>
              <el-descriptions-item label="模式">{{ probeResult.mode || '-' }}</el-descriptions-item>
              <el-descriptions-item label="源设备">{{ probeResult.source_device || '-' }}</el-descriptions-item>
            </el-descriptions>
            <h4 class="netops-drawer-title">探测结果</h4>
            <el-table :data="probeRows" size="small" stripe>
              <el-table-column prop="test" label="测试" width="140" />
              <el-table-column prop="target" label="目标" width="180" />
              <el-table-column prop="success" label="成功" width="90" />
              <el-table-column prop="latency" label="时延 / 结果" min-width="240" show-overflow-tooltip />
              <template #empty><el-empty description="暂无探测结果" :image-size="70" /></template>
            </el-table>
          </template>
          <el-empty v-else description="填写目标地址开始连通性探测" :image-size="90" />
        </el-tab-pane>

        <el-tab-pane label="路由上下文" name="routing-contexts">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="routingContextDevice" placeholder="设备 ID（可空表示全部）" style="width: 240px" @keyup.enter="loadRoutingContexts" />
              <el-button @click="loadRoutingContexts">查询</el-button>
              <el-button :disabled="!routingContextDevice.trim()" :loading="routingCandidatesLoading" @click="loadRoutingCandidates">查看候选</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canIpamManage" type="primary" :disabled="!routingContextDevice.trim()" @click="openRoutingContextDialog()">新增映射</el-button>
              <el-button :loading="routingContextsLoading" @click="loadRoutingContexts">刷新</el-button>
            </div>
          </div>
          <el-table v-loading="routingContextsLoading" :data="routingContexts" size="small" stripe max-height="520">
            <el-table-column prop="device_name" label="设备" min-width="170" />
            <el-table-column prop="context_source" label="来源" width="100" />
            <el-table-column prop="context_type" label="类型" width="100" />
            <el-table-column prop="local_context_key" label="本地上下文" width="170" />
            <el-table-column prop="address_space_name" label="地址空间" min-width="170" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">{{ row.status === 'active' ? '启用' : '停用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="revision" label="版本" width="80" />
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canIpamManage" label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="editRoutingContext(row)">编辑</el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无路由上下文映射" :image-size="70" /></template>
          </el-table>

          <template v-if="routingCandidatesVisible">
            <div class="section-toolbar" style="margin-top: 16px">
              <div class="toolbar-head">
                <span class="toolbar-title">候选上下文</span>
                <span class="toolbar-desc">来自最新 ARP/ND 与接口地址快照，确认后写入映射。</span>
              </div>
            </div>
            <el-table v-loading="routingCandidatesLoading" :data="routingCandidates" size="small" stripe max-height="360">
              <el-table-column prop="device_name" label="设备" min-width="160" />
              <el-table-column prop="context_source" label="来源" width="90" />
              <el-table-column prop="context_type" label="类型" width="90" />
              <el-table-column prop="local_context_key" label="本地上下文" width="150" />
              <el-table-column prop="local_context_name" label="名称" min-width="150" />
              <el-table-column prop="observation_count" label="观测数" width="90" />
              <el-table-column label="映射状态" width="120">
                <template #default="{ row }">
                  <el-tag size="small" :type="candidateStatusType(row)">{{ candidateStatusLabel(row) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="120">
                <template #default="{ row }">
                  <el-button v-if="canIpamManage && row.can_confirm && row.mapping_status !== 'mapped'" link type="primary" @click="openRoutingContextDialog(row)">确认映射</el-button>
                  <span v-else class="netops-device-sub">{{ candidateActionText(row) }}</span>
                </template>
              </el-table-column>
              <template #empty><el-empty description="该设备暂无候选上下文" :image-size="70" /></template>
            </el-table>
          </template>
        </el-tab-pane>

        <el-tab-pane label="终端清单" name="endpoints">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="endpointKeyword" clearable placeholder="搜索 IP / MAC / 主机名" style="width: 260px" />
              <span class="netops-device-sub">共 {{ endpointStats.total }} 个活跃终端</span>
            </div>
            <div class="workbench-card-actions">
              <el-button :loading="loading.endpoints" @click="loadEndpoints">刷新</el-button>
            </div>
          </div>
          <el-table v-loading="loading.endpoints" :data="filteredEndpoints" size="small" stripe max-height="560">
            <el-table-column prop="ip" label="IP" width="150" />
            <el-table-column prop="mac" label="MAC" width="160" />
            <el-table-column label="主机名 / 厂商" min-width="190">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.hostname || '-' }}</span>
                  <span class="netops-device-sub">{{ [row.vendor, row.os_type].filter(Boolean).join(' / ') || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="接入设备 / 端口" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.device_name || row.switch_id || '-' }}</span>
                  <span class="netops-device-sub">{{ row.switch_port || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="VLAN / VRF" width="140">
              <template #default="{ row }">{{ [row.vlan, row.vrf].filter(Boolean).join(' / ') || '-' }}</template>
            </el-table-column>
            <el-table-column label="站点" min-width="140">
              <template #default="{ row }">{{ row.site_name || row.site || '-' }}</template>
            </el-table-column>
            <el-table-column prop="confidence" label="置信度" width="100" />
            <el-table-column label="最近发现" width="170">
              <template #default="{ row }">{{ formatTime(row.last_seen) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无终端事实" :image-size="70" /></template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="发现终端" name="discovered-endpoints">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="discoveryFilters.q" clearable placeholder="搜索 IP / MAC / 主机名 / 端口" style="width: 230px" @keyup.enter="searchDiscoveredEndpoints" @clear="searchDiscoveredEndpoints" />
              <el-select v-model="discoveryFilters.site_id" clearable filterable placeholder="站点" style="width: 160px" @change="searchDiscoveredEndpoints">
                <el-option v-for="item in discoveryData.sites" :key="item.id" :label="item.name || item.id" :value="item.id" />
              </el-select>
              <el-select v-model="discoveryFilters.vrf_id" clearable filterable placeholder="VRF" style="width: 150px" @change="searchDiscoveredEndpoints">
                <el-option v-for="item in discoveryData.vrfs" :key="item.id" :label="item.name || item.id" :value="item.id" />
              </el-select>
              <el-select v-model="discoveryFilters.device_id" clearable filterable placeholder="采集设备" style="width: 160px" @change="searchDiscoveredEndpoints">
                <el-option v-for="item in discoveryData.devices" :key="item.id" :label="item.name || item.id" :value="item.id" />
              </el-select>
              <el-select v-model="discoveryFilters.endpoint_class" style="width: 140px" @change="searchDiscoveredEndpoints">
                <el-option v-for="item in discoveryClassOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-select v-model="discoveryFilters.registration_status" clearable placeholder="登记状态" style="width: 130px" @change="searchDiscoveredEndpoints">
                <el-option label="已登记" value="registered" />
                <el-option label="未登记" value="unregistered" />
                <el-option label="范围待确认" value="scope_pending" />
              </el-select>
              <el-select v-model="discoveryFilters.evidence_status" clearable placeholder="取证状态" style="width: 130px" @change="searchDiscoveredEndpoints">
                <el-option label="新鲜" value="recent" />
                <el-option label="过期" value="stale" />
                <el-option label="范围待确认" value="scope_pending" />
                <el-option label="冲突" value="conflict" />
              </el-select>
            </div>
            <div class="workbench-card-actions">
              <el-button type="primary" @click="searchDiscoveredEndpoints">查询</el-button>
              <el-button :loading="discoveryLoading" @click="loadDiscoveredEndpoints">刷新</el-button>
            </div>
          </div>

          <div class="discovery-summary-strip">
            <el-tag size="small" effect="plain">发现 IP {{ discoveryData.summary.discovered_ip_count || 0 }}</el-tag>
            <el-tag size="small" effect="plain" type="success">接入主机 {{ discoveryData.summary.access_host_ip_count || 0 }}</el-tag>
            <el-tag size="small" effect="plain" type="warning">待登记 {{ discoveryData.summary.unregistered_count || 0 }}</el-tag>
            <el-tag v-if="discoveryData.summary.conflict_count" size="small" effect="plain" type="danger">冲突 {{ discoveryData.summary.conflict_count }}</el-tag>
            <span class="netops-device-sub">取证覆盖：{{ discoveryCoverageText }}</span>
            <span class="netops-device-sub">共 {{ discoveryData.total }} 条</span>
            <span v-if="discoveryData.scope_limited" class="netops-device-sub">· 仅显示授权范围</span>
          </div>

          <el-table v-loading="discoveryLoading" :data="discoveryData.items" size="small" stripe max-height="560" @row-click="openDiscoveredEndpoint">
            <el-table-column label="IP / MAC" min-width="190">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.ip || '无 IP（仅 MAC）' }}</span>
                  <span class="netops-device-sub">{{ row.mac || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="分类" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="discoveryClassTagType(row.endpoint_class)">{{ discoveryClassText(row.endpoint_class) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="登记状态" min-width="150">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ discoveryRegistrationText(row.registration_status) }}</span>
                  <span class="netops-device-sub">{{ row.subnet_prefix || row.suggested_subnet_prefix || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="取证" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.evidence_status === 'recent' ? 'success' : 'info'">{{ discoveryEvidenceText(row.evidence_status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="采集设备 / 接口" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.source_device_name || row.source_device_id || '-' }}</span>
                  <span class="netops-device-sub">{{ [row.source_interface_name, row.vlan ? `VLAN ${row.vlan}` : ''].filter(Boolean).join(' · ') || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="站点 / VRF" min-width="170">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.site_name || row.site_id || '-' }}</span>
                  <span class="netops-device-sub">{{ row.vrf_name || (row.vrf_context_status === 'unknown' ? '范围待确认' : '全局/默认') }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="最近观测" width="170">
              <template #default="{ row }">{{ formatTime(row.observed_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无当前发现终端" :image-size="70" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="discoveryFilters.page" v-model:page-size="discoveryFilters.page_size" :total="discoveryData.total" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadDiscoveredEndpoints" @size-change="searchDiscoveredEndpoints" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="ARP 表" name="arp">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="arpKeyword" clearable placeholder="搜索 IP / MAC / 设备" style="width: 260px" />
              <span class="netops-device-sub">共 {{ arpStats.total }} 条，TTL {{ arpStats.ttl_seconds || '-' }} 秒</span>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canLocate" type="primary" :loading="arpSweeping" @click="sweepArp">立即采集</el-button>
              <el-button :loading="loading.arp" @click="loadArp">刷新</el-button>
            </div>
          </div>
          <el-table v-loading="loading.arp" :data="filteredArp" size="small" stripe max-height="560">
            <el-table-column prop="ip" label="IP" width="150" />
            <el-table-column prop="mac" label="MAC" width="160" />
            <el-table-column label="设备 / 接口" min-width="210">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.device_name || row.device_id || '-' }}</span>
                  <span class="netops-device-sub">{{ row.interface || row.interface_name || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="vlan_id" label="VLAN" width="100" />
            <el-table-column prop="source" label="来源" width="120" />
            <el-table-column label="采集范围" width="120">
              <template #default="{ row }">
                <el-tag size="small" :type="row.collection_scope === 'out_of_scope' ? 'warning' : 'info'">{{ row.collection_scope || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at || row.last_seen || row.cached_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无 ARP 事实" :image-size="70" /></template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="IP 资产" name="inventory">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="inventoryKeyword" clearable placeholder="搜索 IP / 掩码 / 设备 / 类型 / 站点" style="width: 280px" />
              <span class="netops-device-sub">共 {{ inventoryStats.total }} 条 IP 资产</span>
            </div>
            <div class="workbench-card-actions">
              <el-button :loading="loading.inventory" @click="loadInventory">刷新</el-button>
            </div>
          </div>
          <div v-if="inventoryTypeRows.length || inventorySiteRows.length" class="netops-inventory-stats">
            <div class="netops-inventory-group">
              <span class="netops-inventory-label">类型分布</span>
              <el-tag v-for="[type, count] in inventoryTypeRows" :key="`type-${type}`" size="small" type="info">
                {{ type || '未知' }} · {{ count }}
              </el-tag>
            </div>
            <div class="netops-inventory-group">
              <span class="netops-inventory-label">站点分布</span>
              <el-tag v-for="[site, count] in inventorySiteRows" :key="`site-${site}`" size="small">
                {{ site || '未归属' }} · {{ count }}
              </el-tag>
            </div>
          </div>
          <el-table v-loading="loading.inventory" :data="filteredInventory" size="small" stripe max-height="560">
            <el-table-column prop="ip" label="IP" width="150" />
            <el-table-column prop="mask" label="掩码" width="140" />
            <el-table-column label="设备 / 接口" min-width="210">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.device_name || row.device_id || '-' }}</span>
                  <span class="netops-device-sub">{{ row.interface || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="类型" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.type === 'static' ? 'success' : 'info'">{{ row.type || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="站点" min-width="140">
              <template #default="{ row }">{{ row.site_name || '-' }}</template>
            </el-table-column>
            <el-table-column label="最近发现" width="170">
              <template #default="{ row }">{{ formatTime(row.last_seen) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无 IP 资产" :image-size="70" /></template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="路由表" name="routes">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="routeFilters.q" clearable placeholder="搜索目的网段 / 下一跳 / 设备" style="width: 260px" @keyup.enter="searchRoutes" @clear="searchRoutes" />
              <el-select v-model="routeFilters.protocol" style="width: 140px" @change="searchRoutes">
                <el-option label="全部协议" value="all" />
                <el-option v-for="(count, protocol) in routeData.protocol_stats" :key="protocol" :label="`${protocol} (${count})`" :value="protocol" />
              </el-select>
              <span class="netops-device-sub">共 {{ routeData.total }} 条路由</span>
            </div>
            <div class="workbench-card-actions">
              <el-button type="primary" @click="searchRoutes">查询</el-button>
              <el-button :loading="routeLoading" @click="loadRoutes">刷新</el-button>
            </div>
          </div>
          <el-table v-loading="routeLoading" :data="routeData.entries" size="small" stripe max-height="560">
            <el-table-column prop="device_name" label="设备" min-width="160">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.device_name || row.device_id || '-' }}</span>
                  <span class="netops-device-sub">{{ row.site_name }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="VRF / 目的网段" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.prefix }}{{ row.mask ? ` / ${row.mask}` : '' }}</span>
                  <span class="netops-device-sub">{{ row.vrf_name || 'default' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="next_hop" label="下一跳" width="150" />
            <el-table-column prop="protocol" label="协议" width="100" />
            <el-table-column prop="interface" label="出接口" width="150" />
            <el-table-column prop="metric" label="Metric" width="90" />
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.last_update) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无路由缓存" :image-size="70" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="routeFilters.page" v-model:page-size="routeFilters.page_size" :total="routeData.total" :page-sizes="[50, 100, 200]" layout="total, sizes, prev, pager, next" @current-change="loadRoutes" @size-change="searchRoutes" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="BGP 路由" name="bgp">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="bgpFilters.q" clearable placeholder="搜索前缀 / 下一跳 / AS Path / 设备" style="width: 280px" @keyup.enter="searchBgp" @clear="searchBgp" />
              <span class="netops-device-sub">共 {{ bgpData.total }} 条 BGP 路由</span>
            </div>
            <div class="workbench-card-actions">
              <el-button type="primary" @click="searchBgp">查询</el-button>
              <el-button :loading="bgpLoading" @click="loadBgp">刷新</el-button>
            </div>
          </div>
          <el-table v-loading="bgpLoading" :data="bgpData.entries" size="small" stripe max-height="560">
            <el-table-column prop="device_name" label="设备" min-width="160">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.device_name || row.device_id || '-' }}</span>
                  <span class="netops-device-sub">{{ row.site_name }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="prefix" label="前缀" width="170" />
            <el-table-column prop="next_hop" label="下一跳" width="150" />
            <el-table-column label="VRF / AS Path" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.as_path || '-' }}</span>
                  <span class="netops-device-sub">{{ row.vrf_name || 'default' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="Local Pref / Weight" width="150">
              <template #default="{ row }">{{ [row.loc_pref, row.weight].filter((v) => v !== null && v !== undefined).join(' / ') || '-' }}</template>
            </el-table-column>
            <el-table-column label="选路" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.is_best ? 'success' : 'info'">{{ row.is_best ? '最优' : '备选' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="metric" label="Metric" width="90" />
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.last_update) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无 BGP 路由" :image-size="70" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="bgpFilters.page" v-model:page-size="bgpFilters.page_size" :total="bgpData.total" :page-sizes="[50, 100, 200]" layout="total, sizes, prev, pager, next" @current-change="loadBgp" @size-change="searchBgp" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="路由邻居" name="neighbors">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="neighborFilters.q" clearable placeholder="搜索邻居 / 接口 / 状态 / 设备" style="width: 260px" @keyup.enter="searchNeighbors" @clear="searchNeighbors" />
              <el-select v-model="neighborFilters.protocol" style="width: 140px" @change="searchNeighbors">
                <el-option label="全部协议" value="all" />
                <el-option v-for="(count, protocol) in neighborData.protocol_stats" :key="protocol" :label="`${protocol} (${count})`" :value="protocol" />
              </el-select>
              <span class="netops-device-sub">共 {{ neighborData.total }} 个邻居</span>
            </div>
            <div class="workbench-card-actions">
              <el-button type="primary" @click="searchNeighbors">查询</el-button>
              <el-button :loading="neighborLoading" @click="loadNeighbors">刷新</el-button>
            </div>
          </div>
          <div v-if="canLocate" class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select
                v-model="collectForm.device_id"
                filterable
                remote
                reserve-keyword
                :remote-method="searchCollectDevices"
                :loading="collectDevicesLoading"
                placeholder="搜索主机名 / IP 选择设备"
                style="width: 280px"
              >
                <el-option
                  v-for="device in collectDevices"
                  :key="device.id"
                  :label="`${device.hostname || device.id}（${device.ip_address || '-'}）`"
                  :value="device.id"
                />
              </el-select>
              <el-select v-model="collectForm.protocol" style="width: 120px">
                <el-option label="BGP" value="bgp" />
                <el-option label="OSPF" value="ospf" />
              </el-select>
              <span class="netops-device-sub">采集会按协议替换该设备的邻居事实</span>
            </div>
            <div class="workbench-card-actions">
              <el-button type="primary" :loading="collecting" :disabled="!collectForm.device_id" @click="runCollectNeighbors">采集邻居</el-button>
            </div>
          </div>
          <el-table v-loading="neighborLoading" :data="neighborData.entries" size="small" stripe max-height="560">
            <el-table-column prop="device_name" label="设备" min-width="160">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.device_name || row.device_id || '-' }}</span>
                  <span class="netops-device-sub">{{ row.site_name }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="protocol" label="协议" width="90" />
            <el-table-column label="邻居" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.neighbor_ip || '-' }}</span>
                  <span class="netops-device-sub">{{ row.neighbor_id || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="local_interface" label="本地接口" width="150" />
            <el-table-column label="状态" width="120">
              <template #default="{ row }">
                <el-tag size="small" :type="neighborStateType(row.state)">{{ row.state || '-' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="AS / Area" width="140">
              <template #default="{ row }">{{ [row.local_as, row.remote_as, row.area_id].filter(Boolean).join(' / ') || '-' }}</template>
            </el-table-column>
            <el-table-column prop="uptime" label="Uptime" min-width="140" />
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.last_update) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无路由邻居" :image-size="70" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="neighborFilters.page" v-model:page-size="neighborFilters.page_size" :total="neighborData.total" :page-sizes="[50, 100, 200]" layout="total, sizes, prev, pager, next" @current-change="loadNeighbors" @size-change="searchNeighbors" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="MAC 变更" name="mac-changes">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="macFilters.q" clearable placeholder="搜索 IP / MAC / 设备" style="width: 260px" @keyup.enter="searchMac" @clear="searchMac" />
              <span class="netops-device-sub">共 {{ macData.total }} 条 MAC 变更</span>
            </div>
            <div class="workbench-card-actions">
              <el-button type="primary" @click="searchMac">查询</el-button>
              <el-button :loading="macLoading" @click="loadMac">刷新</el-button>
            </div>
          </div>
          <el-table v-loading="macLoading" :data="macData.entries" size="small" stripe max-height="560">
            <el-table-column prop="ip" label="IP" width="150" />
            <el-table-column label="原 MAC" width="170">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.old_mac || '-' }}</span>
                  <span class="netops-device-sub">{{ row.old_vendor || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="新 MAC" width="170">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.new_mac || '-' }}</span>
                  <span class="netops-device-sub">{{ row.new_vendor || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="原设备" min-width="160">
              <template #default="{ row }">{{ row.old_device || '-' }}</template>
            </el-table-column>
            <el-table-column label="新设备" min-width="160">
              <template #default="{ row }">{{ row.new_device || '-' }}</template>
            </el-table-column>
            <el-table-column label="检测时间" width="180">
              <template #default="{ row }">{{ formatTime(row.detected_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无 MAC 变更记录" :image-size="70" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="macFilters.page" v-model:page-size="macFilters.page_size" :total="macData.total" :page-sizes="[50, 100, 200]" layout="total, sizes, prev, pager, next" @current-change="loadMac" @size-change="searchMac" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="位置漂移" name="endpoint-history">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="driftFilters.q" clearable placeholder="搜索 IP / MAC / 接入设备" style="width: 240px" @keyup.enter="searchDrift" @clear="searchDrift" />
              <el-select v-model="driftFilters.hours" clearable placeholder="时间窗" style="width: 140px" @change="searchDrift">
                <el-option label="最近 1 小时" :value="1" />
                <el-option label="最近 24 小时" :value="24" />
                <el-option label="最近 7 天" :value="168" />
                <el-option label="最近 30 天" :value="720" />
              </el-select>
              <span class="netops-device-sub">
                共 {{ driftData.total }} 条漂移 · 涉及设备 {{ driftData.device_count }} 台
                <template v-if="driftData.scope_limited"> · 仅授权范围</template>
              </span>
            </div>
            <div class="workbench-card-actions">
              <el-button type="primary" @click="searchDrift">查询</el-button>
              <el-button :loading="driftLoading" @click="loadDrift">刷新</el-button>
            </div>
          </div>
          <el-alert
            v-if="driftData.truncated"
            type="warning"
            :closable="false"
            show-icon
            title="记录超过扫描上限，已按最近检测时间截断，请缩小时间窗或关键词"
          />
          <el-table v-loading="driftLoading" :data="driftData.items" size="small" stripe max-height="560">
            <el-table-column prop="ip" label="IP" width="150" />
            <el-table-column prop="mac" label="MAC" width="160" />
            <el-table-column label="原接入位置" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.old_device_name || row.old_device_id || '-' }}</span>
                  <span class="netops-device-sub">{{ [row.old_port, row.old_vlan].filter(Boolean).join(' · ') || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="新接入位置" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span>{{ row.new_device_name || row.new_device_id || '-' }}</span>
                  <span class="netops-device-sub">{{ [row.new_port, row.new_vlan].filter(Boolean).join(' · ') || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="类型" width="90">
              <template #default="{ row }">{{ driftTypeLabel(row.drift_type) }}</template>
            </el-table-column>
            <el-table-column label="检测时间" width="180">
              <template #default="{ row }">{{ formatTime(row.detected_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无位置漂移记录" :image-size="70" /></template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination v-model:current-page="driftFilters.page" v-model:page-size="driftFilters.page_size" :total="driftData.total" :page-sizes="[50, 100, 200]" layout="total, sizes, prev, pager, next" @current-change="loadDrift" @size-change="searchDrift" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="定位任务" name="locator-runs">
          <div class="netops-locate-bar">
            <el-input v-model="runForm.ip" placeholder="目标 IPv4 / IPv6" style="width: 200px" @keyup.enter="submitRun" />
            <el-input v-model="runForm.site_id" placeholder="站点（可空）" style="width: 140px" />
            <el-input v-model="runForm.vrf" placeholder="VRF（默认 default）" style="width: 160px" />
            <el-checkbox v-model="runForm.force_refresh">强制刷新</el-checkbox>
            <el-button v-if="canLocate" :loading="tracing" @click="submitTrace">同步定位</el-button>
            <el-button v-if="canLocate" type="primary" :loading="creatingRun" @click="submitRun">创建任务</el-button>
            <el-button :loading="healthLoading" @click="loadHealth">运行健康</el-button>
          </div>

          <div v-if="health" class="locator-health-strip">
            <el-tag size="small" :type="health.redis?.available ? 'success' : 'info'">
              缓存 {{ health.redis?.status_label || '未知' }}
            </el-tag>
            <span class="netops-device-sub">
              后端 {{ health.redis?.backend || '-' }}
              <template v-if="health.redis?.latency_ms !== null && health.redis?.latency_ms !== undefined">
                · 时延 {{ health.redis.latency_ms }} ms
              </template>
            </span>
            <el-tag size="small" :type="health.ssh_session_pool?.active_commands ? 'warning' : 'info'">
              会话 {{ health.ssh_session_pool?.active_sessions || 0 }}/{{ health.ssh_session_pool?.max_sessions || 0 }}
            </el-tag>
            <span class="netops-device-sub">命令占用 {{ health.ssh_session_pool?.active_commands || 0 }}</span>
            <span class="netops-device-sub">传输 {{ health.transport || '-' }} · SNMP {{ health.snmp_used ? '启用' : '未使用' }}</span>
          </div>

          <template v-if="runDetail">
            <el-descriptions :column="4" border size="small">
              <el-descriptions-item label="运行编号">{{ runDetail.id }}</el-descriptions-item>
              <el-descriptions-item label="状态">
                <el-tag size="small" :type="runStatusType(runDetail.status)">
                  {{ runDetail.status_label || runDetail.status }}
                </el-tag>
              </el-descriptions-item>
              <el-descriptions-item label="目标">{{ runDetail.target_ip }}</el-descriptions-item>
              <el-descriptions-item label="VRF / 站点">{{ runDetail.vrf_name || '-' }} / {{ runDetail.site_id || '-' }}</el-descriptions-item>
              <el-descriptions-item label="创建时间">{{ formatTime(runDetail.created_at) }}</el-descriptions-item>
              <el-descriptions-item label="开始时间">{{ formatTime(runDetail.started_at) }}</el-descriptions-item>
              <el-descriptions-item label="完成时间">{{ formatTime(runDetail.completed_at) }}</el-descriptions-item>
              <el-descriptions-item label="截止时间">{{ formatTime(runDetail.deadline_at) }}</el-descriptions-item>
            </el-descriptions>
            <div class="netops-locate-bar" style="margin-top: 8px">
              <el-button :loading="runDetailLoading" @click="refreshRun">刷新</el-button>
              <el-button
                v-if="canLocate"
                type="danger"
                plain
                :disabled="runTerminal"
                :loading="cancellingRun"
                @click="cancelRun"
              >取消任务</el-button>
              <span class="netops-device-sub">
                {{ runTerminal ? '任务已结束' : '任务执行中，页面每 3 秒自动刷新' }}
              </span>
            </div>
          </template>

          <template v-if="runDetail?.result">
            <h4 class="netops-drawer-title">定位结果</h4>
            <el-descriptions :column="4" border size="small">
              <el-descriptions-item label="结论">{{ runDetail.result.conclusion || '-' }}</el-descriptions-item>
              <el-descriptions-item label="命中">{{ runDetail.result.found ? '是' : '否' }}</el-descriptions-item>
              <el-descriptions-item label="追踪状态">{{ runDetail.result.trace_status || '-' }}</el-descriptions-item>
              <el-descriptions-item label="MAC">{{ runDetail.result.mac_display || runDetail.result.mac || '-' }}</el-descriptions-item>
            </el-descriptions>
            <el-table :data="runDetail.result.locations || []" size="small" stripe>
              <el-table-column label="设备" min-width="180">
                <template #default="{ row }">{{ row.switch_name || row.switch_id || '-' }}</template>
              </el-table-column>
              <el-table-column prop="port" label="端口" width="150" />
              <el-table-column prop="vlan" label="VLAN" width="90" />
              <el-table-column prop="type" label="类型" width="150" />
              <el-table-column prop="note" label="说明" min-width="240" />
              <template #empty><el-empty description="未发现接入位置" :image-size="70" /></template>
            </el-table>
            <div v-if="runDetail.result.coverage_gaps?.length" class="netops-locate-errors">
              <el-alert
                v-for="(item, index) in runDetail.result.coverage_gaps"
                :key="index"
                :title="item"
                type="warning"
                :closable="false"
                show-icon
              />
            </div>
          </template>

          <template v-if="traceResult">
            <h4 class="netops-drawer-title">同步定位结果</h4>
            <el-descriptions :column="4" border size="small">
              <el-descriptions-item label="结论">{{ traceResult.conclusion || '-' }}</el-descriptions-item>
              <el-descriptions-item label="命中">{{ traceResult.found ? '是' : '否' }}</el-descriptions-item>
              <el-descriptions-item label="状态">{{ traceResult.status || '-' }}</el-descriptions-item>
              <el-descriptions-item label="追踪状态">{{ traceResult.trace_status || '-' }}</el-descriptions-item>
            </el-descriptions>
            <el-table :data="traceResult.l3_paths || []" size="small" stripe>
              <el-table-column label="设备" min-width="170">
                <template #default="{ row }">{{ row.device || row.device_id || '-' }}</template>
              </el-table-column>
              <el-table-column prop="prefix" label="前缀" width="180" />
              <el-table-column prop="protocol" label="协议" width="110" />
              <el-table-column prop="next_hop" label="下一跳" width="150" />
              <el-table-column prop="interface" label="出接口" min-width="150" />
              <template #empty><el-empty description="未采集到三层路径" :image-size="70" /></template>
            </el-table>
          </template>

          <el-empty
            v-if="!runDetail && !traceResult"
            description="输入目标 IP 后可同步定位或创建可轮询的持久任务"
            :image-size="90"
          />
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="routingContextDialogVisible" :title="routingContextForm.id ? '编辑路由上下文映射' : '新增路由上下文映射'" width="560px">
      <el-form label-width="110px">
        <el-form-item label="设备 ID">
          <el-input v-model="routingContextForm.device_id" :disabled="Boolean(routingContextForm.id)" placeholder="网络设备 ID" />
        </el-form-item>
        <el-form-item label="上下文来源">
          <el-select v-model="routingContextForm.context_source" :disabled="Boolean(routingContextForm.id)" style="width: 100%">
            <el-option label="CLI" value="cli" />
            <el-option label="SNMP" value="snmp" />
          </el-select>
        </el-form-item>
        <el-form-item label="上下文类型">
          <el-select v-model="routingContextForm.context_type" :disabled="Boolean(routingContextForm.id)" style="width: 100%">
            <el-option label="VRF" value="vrf" />
            <el-option label="全局路由表" value="global" />
          </el-select>
        </el-form-item>
        <el-form-item label="本地上下文">
          <el-input v-model="routingContextForm.local_context_key" :disabled="Boolean(routingContextForm.id)" placeholder="VRF 名或 default" />
        </el-form-item>
        <el-form-item label="显示名称">
          <el-input v-model="routingContextForm.local_context_name" placeholder="可选" />
        </el-form-item>
        <el-form-item label="地址空间">
          <el-select v-model="routingContextForm.address_space_id" filterable placeholder="选择地址空间" style="width: 100%">
            <el-option v-for="space in addressSpaces" :key="space.id" :label="space.name || space.id" :value="space.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="routingContextForm.id" label="状态">
          <el-select v-model="routingContextForm.status" style="width: 100%">
            <el-option label="启用" value="active" />
            <el-option label="停用" value="disabled" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="routingContextDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="routingContextSaving" @click="submitRoutingContext">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="discoveryDetailVisible" :title="`发现终端 · ${discoveryDetail?.ip || discoveryDetail?.mac || ''}`" size="54%">
      <template v-if="discoveryDetail">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="IP">{{ discoveryDetail.ip || '-' }}</el-descriptions-item>
          <el-descriptions-item label="MAC">{{ discoveryDetail.mac || '-' }}</el-descriptions-item>
          <el-descriptions-item label="终端分类">{{ discoveryClassText(discoveryDetail.endpoint_class) }}</el-descriptions-item>
          <el-descriptions-item label="分类依据">{{ discoveryDetail.endpoint_class_reason || '-' }}</el-descriptions-item>
          <el-descriptions-item label="登记状态">{{ discoveryRegistrationText(discoveryDetail.registration_status) }}</el-descriptions-item>
          <el-descriptions-item label="已登记前缀">{{ discoveryDetail.subnet_prefix || '-' }}</el-descriptions-item>
          <el-descriptions-item label="建议前缀">{{ discoveryDetail.suggested_subnet_prefix || discoveryDetail.suggested_subnet_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="取证状态">
            <el-tag size="small" :type="discoveryDetail.evidence_status === 'recent' ? 'success' : 'info'">{{ discoveryEvidenceText(discoveryDetail.evidence_status) }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="覆盖度">{{ discoveryDetail.coverage_status || '-' }}（{{ discoveryDetail.coverage_reason || '-' }}）</el-descriptions-item>
          <el-descriptions-item label="范围状态">{{ discoveryDetail.scope_status || '-' }}</el-descriptions-item>
          <el-descriptions-item label="站点">{{ discoveryDetail.site_name || discoveryDetail.site_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="VRF">{{ discoveryDetail.vrf_name || (discoveryDetail.vrf_context_status === 'unknown' ? '范围待确认' : '全局/默认') }}</el-descriptions-item>
          <el-descriptions-item label="采集设备">{{ discoveryDetail.source_device_name || discoveryDetail.source_device_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="接口 / VLAN">{{ [discoveryDetail.source_interface_name, discoveryDetail.vlan].filter(Boolean).join(' · ') || '-' }}</el-descriptions-item>
          <el-descriptions-item label="已登记地址">{{ discoveryDetail.ipam_address_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="MAC 冲突">{{ discoveryDetail.mac_mismatch ? '是' : '否' }}</el-descriptions-item>
          <el-descriptions-item label="最近观测">{{ formatTime(discoveryDetail.observed_at) }}</el-descriptions-item>
          <el-descriptions-item label="取证行数">{{ discoveryDetail.source_evidence_count || 0 }}</el-descriptions-item>
        </el-descriptions>

        <div v-if="canIpamManage" class="discovery-actions">
          <el-button
            type="primary"
            :disabled="discoveryDetail.registration_status === 'registered' || !discoveryDetail.observed_at || (!discoveryDetail.suggested_subnet_id && !discoveryDetail.subnet_id)"
            @click="openRegisterDialog"
          >登记为 IP 地址</el-button>
          <el-button
            :disabled="!discoveryDetail.ipam_address_id || !discoveryDetail.mac_mismatch || !discoveryDetail.calibration_safe || !discoveryDetail.observed_at"
            @click="openCalibrateDialog"
          >校准 MAC</el-button>
          <span class="netops-device-sub">登记与校准都会校验观测版本；已登记地址不会重复创建。</span>
        </div>

        <h4 class="netops-drawer-title">当前取证行</h4>
        <el-table :data="discoveryDetail.observations || []" size="small" stripe max-height="360">
          <el-table-column label="来源" width="120">
            <template #default="{ row }">{{ row.observation_source || row.source_type || '-' }}</template>
          </el-table-column>
          <el-table-column prop="ip" label="IP" width="140" />
          <el-table-column prop="mac" label="MAC" width="160" />
          <el-table-column label="设备 / 接口" min-width="190">
            <template #default="{ row }">
              <div class="netops-device-cell">
                <span>{{ row.source_device_name || row.source_device_id || '-' }}</span>
                <span class="netops-device-sub">{{ [row.interface_name, row.vlan ? `VLAN ${row.vlan}` : ''].filter(Boolean).join(' · ') || '-' }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="范围" width="110">
            <template #default="{ row }">{{ row.scope_status || '-' }}</template>
          </el-table-column>
          <el-table-column label="覆盖" width="120">
            <template #default="{ row }">
              <el-tag size="small" :type="row.coverage_complete ? 'success' : 'info'">{{ row.coverage_status || '-' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="观测时间" width="170">
            <template #default="{ row }">{{ formatTime(row.observed_at) }}</template>
          </el-table-column>
          <template #empty><el-empty description="暂无取证行" :image-size="60" /></template>
        </el-table>
      </template>
      <el-empty v-else description="请选择一条发现终端" :image-size="80" />
    </el-drawer>

    <el-dialog v-model="registerDialogVisible" title="登记当前发现终端" width="520px">
      <el-form label-width="110px">
        <el-form-item label="终端 IP / MAC">{{ discoveryDetail?.ip || '-' }} / {{ discoveryDetail?.mac || '-' }}</el-form-item>
        <el-form-item label="目标前缀">
          <el-input v-model="registerForm.subnet_id" placeholder="输入前缀 ID 或使用建议前缀" />
          <span class="netops-device-sub">
            建议前缀：{{ discoveryDetail?.suggested_subnet_prefix || discoveryDetail?.suggested_subnet_id || '无' }}
          </span>
        </el-form-item>
        <el-form-item label="观测时间">{{ formatTime(discoveryDetail?.observed_at) }}</el-form-item>
        <el-form-item label="确认范围">
          <el-checkbox v-model="registerForm.confirmed_scope">已确认目标前缀与终端实际范围一致</el-checkbox>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="registerDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="registerSubmitting" @click="submitRegister">登记</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="calibrateDialogVisible" title="校准 IPAM MAC" width="520px">
      <el-form label-width="120px">
        <el-form-item label="终端 IP">{{ discoveryDetail?.ip || '-' }}</el-form-item>
        <el-form-item label="IPAM 当前 MAC">{{ discoveryDetail?.ipam_mac || '-' }}</el-form-item>
        <el-form-item label="观测 MAC">{{ discoveryDetail?.observed_mac || discoveryDetail?.mac || '-' }}</el-form-item>
        <el-form-item label="确认校准">
          <el-checkbox v-model="calibrateForm.confirmed">确认把 IPAM MAC 更新为当前观测值</el-checkbox>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="calibrateDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="calibrateSubmitting" @click="submitCalibrate">校准</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Guide } from '@element-plus/icons-vue'
import {
  calibrateIpamDiscoveredEndpoint,
  diagnoseIpPath,
  getArpTable,
  getBgpRoutes,
  getIpInventory,
  getIpamDiscoveredEndpoint,
  triggerArpSweep,
  getMacChanges,
  listEndpointHistory,
  listIpamDiscoveredEndpoints,
  registerIpamDiscoveredEndpoint,
  getRouteCache,
  getRoutingNeighbors,
  collectRoutingNeighbors,
  listCmdbSites,
  listDevices,
  listNetworkEndpoints,
  listIpamRoutingContexts,
  listIpamRoutingContextCandidates,
  createIpamRoutingContext,
  updateIpamRoutingContext,
  listIpamAddressSpaces,
  locateIp,
  locateMac,
  probeConnectivity,
  runNsotSync,
  traceIpLocator,
  createLocatorRun,
  getLocatorRun,
  cancelLocatorRun,
  getLocatorHealth,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canLocate = computed(() => authStore.hasPermission('netops.locate.operate'))
const canIpamManage = computed(() => authStore.hasPermission('netops.ipam.manage'))

const diagnoseForm = reactive({
  source_ip: '',
  target_ip: '',
  port: 443,
  protocol: 'TCP',
  vrf: '',
})
const diagnosing = ref(false)
const diagnoseResult = ref(null)
const nsotSyncing = ref(false)

const runForm = reactive({ ip: '', site_id: '', vrf: '', force_refresh: false })
const tracing = ref(false)
const traceResult = ref(null)
const creatingRun = ref(false)
const runDetail = ref(null)
const runDetailLoading = ref(false)
const cancellingRun = ref(false)
const health = ref(null)
const healthLoading = ref(false)
let runPollTimer = null

const RUN_TERMINAL_STATUSES = ['completed', 'partial', 'failed', 'cancelled']
const runTerminal = computed(() => RUN_TERMINAL_STATUSES.includes(runDetail.value?.status))

const probeForm = reactive({ target: '', tests: ['ping'] })
const probePorts = ref('22,80,443')
const probing = ref(false)
const probeResult = ref(null)

const routingContexts = ref([])
const routingContextsLoading = ref(false)
const routingContextDevice = ref('')
const routingCandidates = ref([])
const routingCandidatesLoading = ref(false)
const routingCandidatesVisible = ref(false)
const addressSpaces = ref([])
const routingContextDialogVisible = ref(false)
const routingContextSaving = ref(false)
const routingContextForm = reactive({
  id: '',
  device_id: '',
  context_source: 'cli',
  context_type: 'vrf',
  local_context_key: '',
  local_context_name: '',
  address_space_id: '',
  status: 'active',
  expected_revision: null,
})

const probeRows = computed(() => {
  const tests = probeResult.value?.tests || {}
  const rows = []
  for (const [name, value] of Object.entries(tests)) {
    if (name === 'tcp' && Array.isArray(value)) {
      value.forEach(item => rows.push({
        test: 'TCP',
        target: item.target || item.port || '-',
        success: item.success ? '是' : '否',
        latency: item.error || (item.latency_ms == null ? '-' : `${Number(item.latency_ms).toFixed(1)} ms`),
      }))
      continue
    }
    if (name === 'traceroute' && Array.isArray(value)) {
      rows.push({
        test: 'Traceroute',
        target: probeResult.value?.target || '-',
        success: value.length ? '是' : '否',
        latency: value.map(hop => hop.hop || hop.address || '').filter(Boolean).join(' → ') || '-',
      })
      continue
    }
    if (value && typeof value === 'object') {
      rows.push({
        test: name.toUpperCase(),
        target: value.target || probeResult.value?.target || '-',
        success: value.success ? '是' : '否',
        latency: value.error || (value.avg_rtt_ms == null ? '-' : `${Number(value.avg_rtt_ms).toFixed(1)} ms`),
      })
    }
  }
  return rows
})

const activeTab = ref('locate')
const targetIp = ref('')
const forceRefresh = ref(false)
const locating = ref(false)
const locateResult = ref(null)
const macLocateForm = reactive({ mac: '', site_id: '' })
const macLocating = ref(false)
const macLocateResult = ref(null)
const macLocateSites = ref([])
const macLocateSitesLoaded = ref(false)
const loading = reactive({ endpoints: false, arp: false, inventory: false })
const loaded = reactive({ endpoints: false, arp: false, inventory: false, routes: false, bgp: false, neighbors: false, mac: false, discovered: false })
const routeLoading = ref(false)
const bgpLoading = ref(false)
const neighborLoading = ref(false)
const macLoading = ref(false)
const routeFilters = reactive({ q: '', protocol: 'all', page: 1, page_size: 50 })
const bgpFilters = reactive({ q: '', page: 1, page_size: 50 })
const neighborFilters = reactive({ q: '', protocol: 'all', page: 1, page_size: 50 })
const macFilters = reactive({ q: '', page: 1, page_size: 50 })
const routeData = reactive({ entries: [], total: 0, protocol_stats: {} })
const bgpData = reactive({ entries: [], total: 0 })
const neighborData = reactive({ entries: [], total: 0, protocol_stats: {} })
const collectForm = reactive({ device_id: '', protocol: 'bgp' })
const collectDevices = ref([])
const collectDevicesLoading = ref(false)
const collecting = ref(false)
const macData = reactive({ entries: [], total: 0 })
const driftLoading = ref(false)
const driftFilters = reactive({ q: '', hours: '', page: 1, page_size: 50 })
const driftData = reactive({ items: [], total: 0, device_count: 0, scope_limited: false, truncated: false })
const discoveryLoading = ref(false)
const discoveryDetailVisible = ref(false)
const discoveryDetail = ref(null)
const discoveryFilters = reactive({
  q: '', site_id: '', vrf_id: '', device_id: '',
  endpoint_class: 'all', registration_status: '', evidence_status: '',
  page: 1, page_size: 20,
})
const discoveryData = reactive({
  items: [], total: 0, page: 1, page_size: 20, has_more: false,
  sites: [], vrfs: [], devices: [], summary: {}, scope_limited: false,
})
const discoveryClassOptions = [
  { value: 'all', label: '全部分类' },
  { value: 'terminal', label: '终端' },
  { value: 'access_host', label: '接入主机' },
  { value: 'infrastructure', label: '基础设施' },
  { value: 'candidate', label: '候选' },
]
const registerDialogVisible = ref(false)
const registerSubmitting = ref(false)
const registerForm = reactive({ subnet_id: '', confirmed_scope: false })
const calibrateDialogVisible = ref(false)
const calibrateSubmitting = ref(false)
const calibrateForm = reactive({ confirmed: false })
const discoveryCoverageText = computed(() => {
  const status = discoveryData.summary.coverage_status
  if (status === 'complete') return '完整'
  if (status === 'partial') return '部分'
  return '不可用'
})
const endpointStats = reactive({ total: 0 })
const arpStats = reactive({ total: 0, out_of_scope_total: 0, ttl_seconds: 0 })
const endpoints = ref([])
const arpEntries = ref([])
const endpointKeyword = ref('')
const arpKeyword = ref('')
const arpSweeping = ref(false)
const inventoryEntries = ref([])
const inventoryKeyword = ref('')
const inventoryStats = reactive({ total: 0, type_stats: {}, site_stats: {}, table_name: 'ip_inventory', generated_at: '' })

const filteredEndpoints = computed(() => {
  const keyword = endpointKeyword.value.trim().toLowerCase()
  if (!keyword) return endpoints.value
  return endpoints.value.filter((row) => ['ip', 'mac', 'hostname', 'device_name', 'site_name']
    .some((key) => String(row[key] || '').toLowerCase().includes(keyword)))
})

const filteredArp = computed(() => {
  const keyword = arpKeyword.value.trim().toLowerCase()
  if (!keyword) return arpEntries.value
  return arpEntries.value.filter((row) => ['ip', 'mac', 'device_name', 'device_id', 'interface']
    .some((key) => String(row[key] || '').toLowerCase().includes(keyword)))
})

const filteredInventory = computed(() => {
  const keyword = inventoryKeyword.value.trim().toLowerCase()
  if (!keyword) return inventoryEntries.value
  return inventoryEntries.value.filter((row) => ['ip', 'mask', 'device_name', 'device_id', 'interface', 'type', 'site_name']
    .some((key) => String(row[key] || '').toLowerCase().includes(keyword)))
})

const inventoryTypeRows = computed(() => Object.entries(inventoryStats.type_stats || {}))
const inventorySiteRows = computed(() => Object.entries(inventoryStats.site_stats || {}).slice(0, 6))

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function locate() {
  if (!targetIp.value.trim()) return ElMessage.warning('请输入目标 IP')
  locating.value = true
  try {
    const data = await locateIp({
      target_ip: targetIp.value.trim(),
      force_refresh: forceRefresh.value,
    })
    locateResult.value = data
    if (!data?.found) ElMessage.warning('未定位到该 IP 的接入位置')
  } catch (error) {
    ElMessage.error(errorMessage(error, 'IP 定位失败'))
  } finally {
    locating.value = false
  }
}

async function locateMacAddress() {
  const mac = macLocateForm.mac.trim()
  if (!mac) return ElMessage.warning('请输入 MAC 地址')
  macLocating.value = true
  try {
    const data = await locateMac({
      mac,
      site_id: macLocateForm.site_id || '',
    })
    macLocateResult.value = data
    if (!data?.found) ElMessage.warning('未定位到该 MAC 的接入位置')
  } catch (error) {
    ElMessage.error(errorMessage(error, 'MAC 定位失败'))
  } finally {
    macLocating.value = false
  }
}

async function loadMacLocateSites() {
  if (macLocateSitesLoaded.value) return
  macLocateSitesLoaded.value = true
  try {
    const data = await listCmdbSites({ page: 1, page_size: 200 })
    macLocateSites.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载站点失败'))
  }
}

async function runDiagnose() {
  if (!diagnoseForm.source_ip.trim() || !diagnoseForm.target_ip.trim()) {
    ElMessage.warning('请填写源 IP 与目标 IP')
    return
  }
  diagnosing.value = true
  try {
    const data = await diagnoseIpPath({
      source_ip: diagnoseForm.source_ip.trim(),
      target_ip: diagnoseForm.target_ip.trim(),
      port: diagnoseForm.port,
      protocol: diagnoseForm.protocol,
      vrf: diagnoseForm.vrf.trim(),
    })
    diagnoseResult.value = data
  } catch (error) {
    ElMessage.error(errorMessage(error, '路径诊断失败'))
  } finally {
    diagnosing.value = false
  }
}

async function runProbe() {
  if (!probeForm.target.trim()) {
    ElMessage.warning('请填写目标地址')
    return
  }
  probing.value = true
  try {
    const ports = probePorts.value
      .split(',')
      .map(item => Number(item.trim()))
      .filter(item => Number.isInteger(item) && item > 0)
    probeResult.value = await probeConnectivity({
      target: probeForm.target.trim(),
      tests: probeForm.tests,
      tcp_ports: ports,
    })
  } catch (error) {
    ElMessage.error(errorMessage(error, '连通性探测失败'))
  } finally {
    probing.value = false
  }
}

async function runNsot() {
  nsotSyncing.value = true
  try {
    await runNsotSync({})
    ElMessage.success('NSOT 同步已触发，结果会写入事件墙')
  } catch (error) {
    ElMessage.error(errorMessage(error, 'NSOT 同步失败'))
  } finally {
    nsotSyncing.value = false
  }
}

async function loadRoutingContexts() {
  routingContextsLoading.value = true
  try {
    const params = {}
    if (routingContextDevice.value.trim()) params.device_id = routingContextDevice.value.trim()
    const data = await listIpamRoutingContexts(params)
    routingContexts.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载路由上下文失败'))
  } finally {
    routingContextsLoading.value = false
  }
}

async function loadRoutingCandidates() {
  const deviceId = routingContextDevice.value.trim()
  if (!deviceId) {
    ElMessage.warning('请先填写设备 ID')
    return
  }
  routingCandidatesLoading.value = true
  routingCandidatesVisible.value = true
  try {
    const data = await listIpamRoutingContextCandidates(deviceId)
    routingCandidates.value = data?.items || []
  } catch (error) {
    routingCandidates.value = []
    ElMessage.error(errorMessage(error, '加载候选上下文失败'))
  } finally {
    routingCandidatesLoading.value = false
  }
}

function candidateStatusLabel(row) {
  if (row.mapping_status === 'mapped') return '已映射'
  if (row.mapping_status === 'pending') return '待确认'
  if (row.mapping_status === 'unknown_context') return '上下文未知'
  return row.mapping_status || '未知'
}

function candidateStatusType(row) {
  if (row.mapping_status === 'mapped') return 'success'
  if (row.mapping_status === 'pending') return 'warning'
  return 'info'
}

function candidateActionText(row) {
  if (row.mapping_status === 'mapped') return '已映射'
  if (!row.can_confirm) return '不可确认'
  return ''
}

async function ensureAddressSpaces() {
  if (addressSpaces.value.length) return
  try {
    const data = await listIpamAddressSpaces({ page: 1, page_size: 200 })
    addressSpaces.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载地址空间失败'))
  }
}

async function openRoutingContextDialog(candidate = null) {
  await ensureAddressSpaces()
  Object.assign(routingContextForm, {
    id: '',
    device_id: candidate?.device_id || routingContextDevice.value.trim(),
    context_source: candidate?.context_source || 'cli',
    context_type: candidate?.context_type || 'vrf',
    local_context_key: candidate?.local_context_key || '',
    local_context_name: candidate?.local_context_name || '',
    address_space_id: '',
    status: 'active',
    expected_revision: null,
  })
  routingContextDialogVisible.value = true
}

async function editRoutingContext(row) {
  await ensureAddressSpaces()
  Object.assign(routingContextForm, {
    id: row.id,
    device_id: row.device_id,
    context_source: row.context_source,
    context_type: row.context_type,
    local_context_key: row.local_context_key,
    local_context_name: row.local_context_name || '',
    address_space_id: row.address_space_id || '',
    status: row.status || 'active',
    expected_revision: row.revision,
  })
  routingContextDialogVisible.value = true
}

async function submitRoutingContext() {
  const form = routingContextForm
  if (!form.device_id.trim() || !form.local_context_key.trim() || !form.address_space_id) {
    ElMessage.warning('请填写设备、本地上下文与地址空间')
    return
  }
  routingContextSaving.value = true
  try {
    if (form.id) {
      await updateIpamRoutingContext(form.id, {
        expected_revision: Number(form.expected_revision || 0),
        address_space_id: form.address_space_id,
        local_context_name: form.local_context_name,
        status: form.status,
      })
      ElMessage.success('路由上下文映射已更新')
    } else {
      await createIpamRoutingContext({
        device_id: form.device_id.trim(),
        context_source: form.context_source,
        context_type: form.context_type,
        local_context_key: form.local_context_key.trim(),
        local_context_name: form.local_context_name,
        address_space_id: form.address_space_id,
      })
      ElMessage.success('路由上下文映射已创建')
    }
    routingContextDialogVisible.value = false
    await loadRoutingContexts()
    if (routingCandidatesVisible.value) await loadRoutingCandidates()
  } catch (error) {
    ElMessage.error(errorMessage(error, form.id ? '更新路由上下文失败' : '创建路由上下文失败'))
  } finally {
    routingContextSaving.value = false
  }
}

async function loadEndpoints() {
  loading.endpoints = true
  try {
    const data = await listNetworkEndpoints()
    endpoints.value = data?.entries || []
    endpointStats.total = data?.total ?? endpoints.value.length
    loaded.endpoints = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载终端清单失败'))
  } finally {
    loading.endpoints = false
  }
}

async function loadArp() {
  loading.arp = true
  try {
    const data = await getArpTable()
    arpEntries.value = data?.entries || []
    arpStats.total = data?.total ?? arpEntries.value.length
    arpStats.out_of_scope_total = data?.out_of_scope_total || 0
    arpStats.ttl_seconds = data?.ttl_seconds || 0
    loaded.arp = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 ARP 表失败'))
  } finally {
    loading.arp = false
  }
}

async function sweepArp() {
  arpSweeping.value = true
  try {
    const data = await triggerArpSweep()
    const table = data?.data || {}
    arpEntries.value = table.entries || []
    arpStats.total = table.total ?? arpEntries.value.length
    arpStats.out_of_scope_total = table.out_of_scope_total || 0
    arpStats.ttl_seconds = table.ttl_seconds || 0
    loaded.arp = true
    if (data?.message) ElMessage.success(data.message)
  } catch (error) {
    ElMessage.error(errorMessage(error, '触发 ARP 采集失败'))
  } finally {
    arpSweeping.value = false
  }
}

async function loadInventory() {
  loading.inventory = true
  try {
    const data = await getIpInventory()
    inventoryEntries.value = data?.entries || []
    inventoryStats.total = data?.total ?? inventoryEntries.value.length
    inventoryStats.type_stats = data?.type_stats || {}
    inventoryStats.site_stats = data?.site_stats || {}
    inventoryStats.table_name = data?.table_name || 'ip_inventory'
    inventoryStats.generated_at = data?.generated_at || ''
    loaded.inventory = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 IP 资产明细失败'))
  } finally {
    loading.inventory = false
  }
}

function neighborStateType(state) {
  const value = String(state || '').toLowerCase()
  if (['established', 'full', 'up', 'two-way'].includes(value)) return 'success'
  if (['idle', 'down', 'init', 'attempt'].includes(value)) return 'danger'
  return 'info'
}

function queryParams(filters) {
  const params = { page: filters.page, page_size: filters.page_size }
  if (filters.q) params.q = filters.q
  if (filters.protocol && filters.protocol !== 'all') params.protocol = filters.protocol
  return params
}

async function loadRoutes() {
  routeLoading.value = true
  try {
    const data = await getRouteCache(queryParams(routeFilters))
    routeData.entries = data?.entries || []
    routeData.total = data?.total || 0
    routeData.protocol_stats = data?.protocol_stats || {}
    loaded.routes = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载路由表失败'))
  } finally {
    routeLoading.value = false
  }
}

function searchRoutes() {
  routeFilters.page = 1
  loadRoutes()
}

async function loadBgp() {
  bgpLoading.value = true
  try {
    const data = await getBgpRoutes(queryParams(bgpFilters))
    bgpData.entries = data?.entries || []
    bgpData.total = data?.total || 0
    loaded.bgp = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 BGP 路由失败'))
  } finally {
    bgpLoading.value = false
  }
}

function searchBgp() {
  bgpFilters.page = 1
  loadBgp()
}

async function loadNeighbors() {
  neighborLoading.value = true
  try {
    const data = await getRoutingNeighbors(queryParams(neighborFilters))
    neighborData.entries = data?.entries || []
    neighborData.total = data?.total || 0
    neighborData.protocol_stats = data?.protocol_stats || {}
    loaded.neighbors = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载路由邻居失败'))
  } finally {
    neighborLoading.value = false
  }
}

function searchNeighbors() {
  neighborFilters.page = 1
  loadNeighbors()
}

async function searchCollectDevices(keyword = '') {
  collectDevicesLoading.value = true
  try {
    const data = await listDevices({ search: keyword, page_size: 50 })
    collectDevices.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载设备列表失败'))
  } finally {
    collectDevicesLoading.value = false
  }
}

async function runCollectNeighbors() {
  if (!collectForm.device_id) {
    ElMessage.warning('请先选择设备')
    return
  }
  collecting.value = true
  try {
    const result = await collectRoutingNeighbors(collectForm.device_id, {
      protocol: collectForm.protocol,
    })
    const label = result?.protocol ? result.protocol.toUpperCase() : collectForm.protocol.toUpperCase()
    const host = result?.device?.hostname || result?.device?.id || collectForm.device_id
    const stateText = result?.status === 'no_neighbors' ? '未发现邻居' : `写入 ${result?.inserted ?? 0} 条`
    ElMessage.success(`${host} ${label} 采集完成：${stateText}`)
    neighborFilters.protocol = 'all'
    neighborFilters.page = 1
    await loadNeighbors()
  } catch (error) {
    ElMessage.error(errorMessage(error, '路由邻居采集失败'))
  } finally {
    collecting.value = false
  }
}

async function loadMac() {
  macLoading.value = true
  try {
    const data = await getMacChanges(queryParams(macFilters))
    macData.entries = data?.entries || []
    macData.total = data?.total || 0
    loaded.mac = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 MAC 变更失败'))
  } finally {
    macLoading.value = false
  }
}

function searchMac() {
  macFilters.page = 1
  loadMac()
}

function driftTypeLabel(value) {
  return value === 'drift' ? '位置漂移' : (value || '-')
}

async function loadDrift() {
  driftLoading.value = true
  try {
    const params = { page: driftFilters.page, page_size: driftFilters.page_size }
    if (driftFilters.q.trim()) params.q = driftFilters.q.trim()
    if (driftFilters.hours) params.hours = driftFilters.hours
    const data = await listEndpointHistory(params)
    driftData.items = data?.items || []
    driftData.total = data?.total || 0
    driftData.device_count = data?.device_count || 0
    driftData.scope_limited = Boolean(data?.scope_limited)
    driftData.truncated = Boolean(data?.truncated)
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载位置漂移失败'))
  } finally {
    driftLoading.value = false
  }
}

function searchDrift() {
  driftFilters.page = 1
  loadDrift()
}

function discoveryParams() {
  return {
    q: discoveryFilters.q.trim() || undefined,
    site_id: discoveryFilters.site_id || undefined,
    vrf_id: discoveryFilters.vrf_id || undefined,
    device_id: discoveryFilters.device_id || undefined,
    endpoint_class: discoveryFilters.endpoint_class || 'all',
    registration_status: discoveryFilters.registration_status || undefined,
    evidence_status: discoveryFilters.evidence_status || undefined,
    page: discoveryFilters.page,
    page_size: discoveryFilters.page_size,
  }
}

async function loadDiscoveredEndpoints() {
  discoveryLoading.value = true
  try {
    const data = await listIpamDiscoveredEndpoints(discoveryParams())
    discoveryData.items = data?.items || []
    discoveryData.total = Number(data?.total || 0)
    discoveryData.page = Number(data?.page || discoveryFilters.page)
    discoveryData.page_size = Number(data?.page_size || discoveryFilters.page_size)
    discoveryData.has_more = Boolean(data?.has_more)
    discoveryData.sites = data?.sites || []
    discoveryData.vrfs = data?.vrfs || []
    discoveryData.devices = data?.devices || []
    discoveryData.summary = data?.summary || {}
    discoveryData.scope_limited = Boolean(data?.scope_limited)
    loaded.discovered = true
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载发现终端失败'))
  } finally {
    discoveryLoading.value = false
  }
}

function searchDiscoveredEndpoints() {
  discoveryFilters.page = 1
  loadDiscoveredEndpoints()
}

async function openDiscoveredEndpoint(row) {
  const observationId = row?.observation_id || row?.id
  if (!observationId) return
  discoveryDetail.value = row
  discoveryDetailVisible.value = true
  try {
    const detail = await getIpamDiscoveredEndpoint(observationId)
    discoveryDetail.value = { ...row, ...(detail || {}) }
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载发现终端详情失败'))
  }
}

function openRegisterDialog() {
  const detail = discoveryDetail.value
  if (!detail) return
  registerForm.subnet_id = detail.suggested_subnet_id || detail.subnet_id || ''
  registerForm.confirmed_scope = false
  registerDialogVisible.value = true
}

function openCalibrateDialog() {
  calibrateForm.confirmed = false
  calibrateDialogVisible.value = true
}

async function refreshDiscoveryDetail() {
  const detail = discoveryDetail.value
  const observationId = detail?.observation_id || detail?.id
  if (!observationId) return
  try {
    const data = await getIpamDiscoveredEndpoint(observationId)
    discoveryDetail.value = { ...detail, ...(data || {}) }
  } catch (error) {
    // 观测可能在提交后失效，保留当前详情并等待列表刷新。
  }
}

async function submitRegister() {
  const detail = discoveryDetail.value
  if (!detail) return
  const subnetId = registerForm.subnet_id.trim()
  if (!subnetId) {
    ElMessage.warning('请输入目标前缀 ID')
    return
  }
  if (!registerForm.confirmed_scope) {
    ElMessage.warning('请先确认目标前缀与终端实际范围一致')
    return
  }
  registerSubmitting.value = true
  try {
    await registerIpamDiscoveredEndpoint({
      observation_id: detail.observation_id || detail.id,
      subnet_id: subnetId,
      expected_observed_at: detail.observed_at,
      confirmed_scope: true,
    })
    ElMessage.success('已登记为 IP 地址')
    registerDialogVisible.value = false
    await loadDiscoveredEndpoints()
    await refreshDiscoveryDetail()
  } catch (error) {
    ElMessage.error(errorMessage(error, '登记失败'))
  } finally {
    registerSubmitting.value = false
  }
}

async function submitCalibrate() {
  const detail = discoveryDetail.value
  if (!detail) return
  if (!calibrateForm.confirmed) {
    ElMessage.warning('请先确认将 IPAM MAC 更新为当前观测值')
    return
  }
  calibrateSubmitting.value = true
  try {
    await calibrateIpamDiscoveredEndpoint({
      observation_id: detail.observation_id || detail.id,
      ipam_address_id: detail.ipam_address_id,
      expected_observed_at: detail.observed_at,
      expected_mac_address: detail.ipam_mac,
      confirmed: true,
    })
    ElMessage.success('IPAM MAC 已校准')
    calibrateDialogVisible.value = false
    await loadDiscoveredEndpoints()
    await refreshDiscoveryDetail()
  } catch (error) {
    ElMessage.error(errorMessage(error, 'MAC 校准失败'))
  } finally {
    calibrateSubmitting.value = false
  }
}

function discoveryClassText(value) {
  const labels = {
    all: '全部', terminal: '终端', access_host: '接入主机',
    infrastructure: '基础设施', candidate: '候选', mac_only: '仅 MAC',
  }
  return labels[value] || value || '-'
}

function discoveryClassTagType(value) {
  if (value === 'access_host') return 'success'
  if (value === 'infrastructure') return 'info'
  if (value === 'candidate') return 'warning'
  return ''
}

function discoveryRegistrationText(value) {
  const labels = {
    registered: '已登记', unregistered: '未登记', scope_pending: '范围待确认',
  }
  return labels[value] || value || '-'
}

function discoveryEvidenceText(value) {
  const labels = {
    recent: '新鲜', stale: '过期', scope_pending: '范围待确认',
    conflict: '冲突', unknown: '未知',
  }
  return labels[value] || value || '-'
}

function runStatusType(value) {
  if (value === 'completed') return 'success'
  if (value === 'partial') return 'warning'
  if (value === 'failed') return 'danger'
  if (value === 'cancelled') return 'info'
  return 'primary'
}

function stopRunPolling() {
  if (runPollTimer) {
    clearTimeout(runPollTimer)
    runPollTimer = null
  }
}

function scheduleRunPolling() {
  stopRunPolling()
  if (!runDetail.value || runTerminal.value) return
  runPollTimer = setTimeout(async () => {
    try {
      await refreshRun()
    } finally {
      if (runDetail.value && !runTerminal.value) scheduleRunPolling()
    }
  }, 3000)
}

function applyRunDetail(data) {
  runDetail.value = data || null
  if (!data || runTerminal.value) stopRunPolling()
}

async function refreshRun() {
  const runId = runDetail.value?.id
  if (!runId) return
  runDetailLoading.value = true
  try {
    applyRunDetail(await getLocatorRun(runId))
  } catch (error) {
    stopRunPolling()
    ElMessage.error(errorMessage(error, '刷新定位任务失败'))
  } finally {
    runDetailLoading.value = false
  }
}

function runPayload() {
  const payload = { ip: runForm.ip.trim(), force_refresh: runForm.force_refresh }
  if (runForm.site_id.trim()) payload.site_id = runForm.site_id.trim()
  if (runForm.vrf.trim()) payload.vrf = runForm.vrf.trim()
  return payload
}

async function submitTrace() {
  if (!runForm.ip.trim()) {
    ElMessage.warning('请先输入目标 IP')
    return
  }
  tracing.value = true
  try {
    traceResult.value = await traceIpLocator(runPayload())
    ElMessage.success(traceResult.value?.found ? '定位命中' : '定位完成，未命中')
  } catch (error) {
    ElMessage.error(errorMessage(error, '同步定位失败'))
  } finally {
    tracing.value = false
  }
}

async function submitRun() {
  if (!runForm.ip.trim()) {
    ElMessage.warning('请先输入目标 IP')
    return
  }
  creatingRun.value = true
  try {
    const data = await createLocatorRun(runPayload())
    applyRunDetail(data)
    ElMessage.success('定位任务已创建')
    scheduleRunPolling()
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建定位任务失败'))
  } finally {
    creatingRun.value = false
  }
}

async function cancelRun() {
  const runId = runDetail.value?.id
  if (!runId) return
  cancellingRun.value = true
  try {
    applyRunDetail(await cancelLocatorRun(runId))
    ElMessage.success('已提交取消请求')
    scheduleRunPolling()
  } catch (error) {
    ElMessage.error(errorMessage(error, '取消定位任务失败'))
  } finally {
    cancellingRun.value = false
  }
}

async function loadHealth() {
  healthLoading.value = true
  try {
    health.value = await getLocatorHealth()
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载运行健康失败'))
  } finally {
    healthLoading.value = false
  }
}

function onTabChange(name) {
  if (name === 'mac-locate') loadMacLocateSites()
  if (name === 'endpoints' && !loaded.endpoints) loadEndpoints()
  if (name === 'arp' && !loaded.arp) loadArp()
  if (name === 'inventory' && !loaded.inventory) loadInventory()
  if (name === 'routes' && !loaded.routes) loadRoutes()
  if (name === 'bgp' && !loaded.bgp) loadBgp()
  if (name === 'neighbors' && !loaded.neighbors) loadNeighbors()
  if (name === 'neighbors' && canLocate.value && !collectDevices.value.length) searchCollectDevices('')
  if (name === 'mac-changes' && !loaded.mac) loadMac()
  if (name === 'endpoint-history' && !driftData.items.length) loadDrift()
  if (name === 'discovered-endpoints' && !loaded.discovered) loadDiscoveredEndpoints()
  if (name === 'routing-contexts' && !routingContexts.value.length) loadRoutingContexts()
  if (name === 'locator-runs' && !health.value) loadHealth()
}

onMounted(() => {
  loadEndpoints()
})

onUnmounted(() => {
  stopRunPolling()
})
</script>

<style scoped>
.netops-device-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.netops-device-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-locate-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 0 16px;
  flex-wrap: wrap;
}

.netops-drawer-title {
  margin: 20px 0 12px;
}

.netops-locate-note {
  margin: 8px 0 4px;
}

.netops-locate-errors {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 16px;
}

.locator-health-strip {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 12px;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.netops-inventory-stats {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 4px 0 12px;
}

.netops-inventory-group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.netops-inventory-label {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  min-width: 64px;
}

.discovery-summary-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin: 8px 0 12px;
}

.discovery-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin: 12px 0 4px;
}
</style>