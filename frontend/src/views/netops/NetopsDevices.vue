<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Monitor /></el-icon></span>
          <h2>网络设备</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <button type="button" class="audit-card audit-card--inline audit-card--action" @click="applyStatusFilter('')">
        <div class="stat-value">{{ summary.total }}</div>
        <div class="stat-label">设备总数</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--success audit-card--action" @click="applyStatusFilter('online')">
        <div class="stat-value">{{ summary.online }}</div>
        <div class="stat-label">在线</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--danger audit-card--action" @click="applyStatusFilter('offline')">
        <div class="stat-value">{{ summary.offline }}</div>
        <div class="stat-label">离线</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ summary.platforms.length }}</div>
        <div class="stat-label">平台类型</div>
      </button>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">设备台账</span>
          <span class="toolbar-desc">设备凭据从凭据中心引用，不在设备记录中保存明文密码。</span>
        </div>
        <div class="workbench-card-actions">
          <span v-if="selectedRows.length" class="netops-selection-hint">
            已选 {{ selectedRows.length }} 台
          </span>
          <el-button
            v-if="canManage"
            :disabled="!selectedRows.length"
            :loading="batchDiscovering"
            @click="discoverBatch"
          >
            批量发现
          </el-button>
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" @click="openImport">
            <el-icon><Upload /></el-icon>
            批量导入
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openDialog()">
            <el-icon><Plus /></el-icon>
            新增设备
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.search" clearable placeholder="搜索主机名、IP、型号或序列号" style="width: 260px" @keyup.enter="reload" @clear="reload" />
          <el-select v-model="filters.platform" clearable placeholder="平台" style="width: 130px" @change="reload">
            <el-option v-for="item in summary.platforms" :key="item.platform" :label="item.platform || '未标注'" :value="item.platform" />
          </el-select>
          <el-select v-model="filters.status" clearable placeholder="状态" style="width: 120px" @change="reload">
            <el-option label="在线" value="online" />
            <el-option label="离线" value="offline" />
          </el-select>
          <el-select v-model="filters.vendor" clearable placeholder="厂商" style="width: 120px" @change="reload">
            <el-option v-for="item in vendorOptions" :key="item" :label="item" :value="item" />
          </el-select>
          <el-button @click="reload">查询</el-button>
        </div>
      </div>

      <el-table
        ref="deviceTableRef"
        v-loading="loading"
        :data="rows"
        row-key="id"
        stripe
        @selection-change="handleSelectionChange"
      >
        <el-table-column type="selection" width="44" />
        <el-table-column prop="hostname" label="主机名" min-width="160">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">{{ row.hostname || '-' }}</el-button>
          </template>
        </el-table-column>
        <el-table-column prop="ip_address" label="管理 IP" width="140" />
        <el-table-column label="平台/厂商" min-width="150">
          <template #default="{ row }">{{ [row.platform, row.vendor].filter(Boolean).join(' / ') || '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'online' ? 'success' : 'info'">{{ row.status || '未知' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="site" label="站点" min-width="120" />
        <el-table-column label="登录凭据" min-width="150">
          <template #default="{ row }">{{ credentialName(row.credential_id) }}</template>
        </el-table-column>
        <el-table-column prop="lifecycle_status" label="生命周期" width="110" />
        <el-table-column label="操作" width="550" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <el-button link type="primary" size="small" @click="openConnectivity(row)">连通性</el-button>
            <el-button link type="primary" size="small" @click="openSnmpDiagnostics(row)">SNMP 诊断</el-button>
            <el-button link type="primary" size="small" @click="openOperationalData(row)">运营数据</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openParsedCommand(row)">自定义查询</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openOnboard(row)">入网</el-button>
            <el-button v-if="canViewPanorama" link type="primary" size="small" @click="openPanorama(row)">全息视图</el-button>
            <el-button
              v-if="canManage"
              link
              type="primary"
              size="small"
              :loading="discoveringId === row.id"
              @click="discoverSingle(row)"
            >
              发现
            </el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openDialog(row)">编辑</el-button>
            <el-button v-if="canManage" link type="danger" size="small" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无网络设备" :image-size="80" />
        </template>
      </el-table>

      <div class="workbench-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="load"
        />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑设备' : '新增设备'" width="720px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="110px">
        <div class="netops-form-grid">
          <el-form-item label="主机名" prop="hostname">
            <el-input v-model="form.hostname" maxlength="120" />
          </el-form-item>
          <el-form-item label="管理 IP" prop="ip_address">
            <el-input v-model="form.ip_address" maxlength="64" />
          </el-form-item>
          <el-form-item label="平台">
            <el-input v-model="form.platform" placeholder="如 cisco_ios / huawei_vrp" />
          </el-form-item>
          <el-form-item label="厂商">
            <el-input v-model="form.vendor" />
          </el-form-item>
          <el-form-item label="型号">
            <el-input v-model="form.model" />
          </el-form-item>
          <el-form-item label="序列号">
            <el-input v-model="form.sn" />
          </el-form-item>
          <el-form-item label="角色">
            <el-input v-model="form.role" placeholder="如 core / access / firewall" />
          </el-form-item>
          <el-form-item label="站点">
            <el-input v-model="form.site" />
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="form.status" style="width: 100%">
              <el-option label="在线" value="online" />
              <el-option label="离线" value="offline" />
              <el-option label="未知" value="" />
            </el-select>
          </el-form-item>
          <el-form-item label="生命周期">
            <el-select v-model="form.lifecycle_status" style="width: 100%">
              <el-option label="规划" value="planned" />
              <el-option label="上线中" value="staging" />
              <el-option label="生产中" value="production" />
              <el-option label="维护" value="maintenance" />
              <el-option label="下线" value="retired" />
            </el-select>
          </el-form-item>
          <el-form-item label="登录凭据">
            <el-select v-model="form.credential_id" clearable filterable style="width: 100%" placeholder="选择 SSH 凭据">
              <el-option v-for="item in sshCredentials" :key="item.id" :label="item.credential_name" :value="item.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="管理员凭据">
            <el-select v-model="form.admin_credential_id" clearable filterable style="width: 100%">
              <el-option v-for="item in sshCredentials" :key="item.id" :label="item.credential_name" :value="item.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="SNMP 凭据">
            <el-select v-model="form.snmp_credential_id" clearable filterable style="width: 100%">
              <el-option v-for="item in snmpCredentials" :key="item.id" :label="item.credential_name" :value="item.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="管理端口">
            <el-input-number v-model="form.management_port" :min="1" :max="65535" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="SNMP 端口">
            <el-input-number v-model="form.snmp_port" :min="1" :max="65535" controls-position="right" style="width: 100%" />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="importVisible" title="批量导入设备" width="780px" destroy-on-close>
      <div class="netops-import-hint">
        使用 UTF-8 CSV 或 Excel（.xlsx），主机名与管理 IP 必填，单次最多 2000 行；重复设备可选择跳过或更新既有台账。
      </div>
      <div class="netops-import-toolbar">
        <el-dropdown trigger="click" @command="downloadTemplate">
          <el-button :loading="templateLoading">下载模板</el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="csv">下载 CSV 模板</el-dropdown-item>
              <el-dropdown-item command="xlsx">下载 Excel 模板</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <el-upload
          v-model:file-list="importFiles"
          :auto-upload="false"
          :limit="1"
          accept=".csv,.xlsx"
          :on-change="onImportFileChange"
          :on-remove="onImportFileRemove"
          :on-exceed="onImportExceed"
        >
          <el-button>选择 CSV / Excel 文件</el-button>
        </el-upload>
      </div>
      <el-form label-width="100px" class="netops-import-options">
        <el-form-item label="重复设备">
          <el-radio-group v-model="importOptions.on_duplicate">
            <el-radio value="skip">跳过已存在设备</el-radio>
            <el-radio value="update">更新已存在设备</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="后台任务">
          <el-checkbox v-model="importOptions.background">
            大文件后台导入（最多 25 MB / 20000 行，完成后自动刷新）
          </el-checkbox>
        </el-form-item>
      </el-form>
      <div v-if="importResult" class="netops-import-result">
        <el-alert
          :type="importResult.failed ? 'warning' : 'success'"
          :closable="false"
          show-icon
          :title="importSummary"
        />
        <div v-if="importResult.errors?.length" class="netops-import-error-head">
          <span>失败明细</span>
          <el-button link type="primary" size="small" @click="downloadImportErrors">下载错误清单</el-button>
        </div>
        <el-table v-if="importResult.errors?.length" :data="importResult.errors" size="small" max-height="240">
          <el-table-column prop="row" label="行号" width="70" />
          <el-table-column prop="hostname" label="主机名" min-width="120" />
          <el-table-column prop="ip_address" label="管理 IP" width="130" />
          <el-table-column prop="message" label="原因" min-width="240" show-overflow-tooltip />
        </el-table>
      </div>
      <template #footer>
        <el-button @click="importVisible = false">关闭</el-button>
        <el-button :disabled="!importFile" :loading="importSaving === 'dry'" @click="submitImport(true)">仅校验</el-button>
        <el-button type="primary" :disabled="!importFile" :loading="importSaving === 'run'" @click="submitImport(false)">开始导入</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="connectivityVisible" :title="`连通性测试 · ${connectivityDevice.hostname || connectivityDevice.ip_address || ''}`" width="680px" destroy-on-close>
      <div class="netops-connectivity-toolbar">
        <el-radio-group v-model="connectivityMode" @change="runConnectivity">
          <el-radio value="quick">快速（ICMP + TCP）</el-radio>
          <el-radio value="deep">深度（ICMP + TCP + SSH）</el-radio>
          <el-radio value="snmp">SNMP</el-radio>
        </el-radio-group>
        <el-button :loading="connectivityLoading" @click="runConnectivity">开始测试</el-button>
      </div>
      <el-alert
        v-if="connectivityResult"
        :type="connectivityResult.success ? 'success' : 'error'"
        :closable="false"
        show-icon
        :title="connectivityResult.message"
      />
      <el-table v-if="connectivityResult" :data="connectivityResult.stages" size="small" class="netops-connectivity-stages">
        <el-table-column prop="label" label="阶段" width="150" />
        <el-table-column label="结果" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.ok ? 'success' : 'danger'">{{ row.ok ? '通过' : '失败' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="detail" label="详情" min-width="260" show-overflow-tooltip />
        <el-table-column label="耗时" width="90">
          <template #default="{ row }">{{ row.latency_ms != null ? `${row.latency_ms} ms` : '-' }}</template>
        </el-table-column>
      </el-table>
      <div v-if="connectivityResult?.checked_at" class="netops-connectivity-time">测试时间：{{ formatTime(connectivityResult.checked_at) }}</div>
    </el-dialog>

    <el-dialog v-model="snmpDiagVisible" :title="`SNMP 诊断 · ${snmpDiagDevice.hostname || snmpDiagDevice.ip_address || ''}`" width="760px" destroy-on-close>
      <div class="netops-connectivity-toolbar">
        <span class="netops-snmp-hint">只读读取 MIB-2 系统信息与 LLDP 邻居，LLDP 最长等待约 35 秒。</span>
        <el-button :loading="snmpDiagLoading" @click="runSnmpDiagnostics">开始诊断</el-button>
      </div>
      <el-alert
        v-if="snmpDiagResult"
        :type="snmpDiagAlertType"
        :closable="false"
        show-icon
        :title="snmpDiagMessage"
      />
      <template v-if="snmpDiagResult">
        <el-descriptions :column="2" border size="small" class="netops-snmp-summary">
          <el-descriptions-item label="诊断状态">{{ snmpStatusLabel(snmpDiagResult.status) }}</el-descriptions-item>
          <el-descriptions-item label="SNMP 版本">{{ snmpDiagResult.version || '-' }}</el-descriptions-item>
          <el-descriptions-item label="目标地址">{{ snmpDiagResult.host || '-' }}</el-descriptions-item>
          <el-descriptions-item label="sysName">{{ snmpDiagResult.system_info?.sys_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="sysObjectID">{{ snmpDiagResult.system_info?.sys_object_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="运行时长">{{ snmpDiagResult.system_info?.uptime || '-' }}</el-descriptions-item>
          <el-descriptions-item label="位置">{{ snmpDiagResult.system_info?.sys_location || '-' }}</el-descriptions-item>
          <el-descriptions-item label="联系人">{{ snmpDiagResult.system_info?.sys_contact || '-' }}</el-descriptions-item>
          <el-descriptions-item label="系统描述" :span="2">{{ snmpDiagResult.system_info?.sys_descr || '-' }}</el-descriptions-item>
        </el-descriptions>

        <div class="netops-detail-head netops-snmp-lldp-head">
          <span>LLDP 邻居（{{ snmpDiagResult.lldp?.neighbors?.length || 0 }}）</span>
          <el-tag size="small" :type="snmpLldpTagType(snmpDiagResult.lldp?.status)">
            {{ snmpLldpLabel(snmpDiagResult.lldp?.status) }}
          </el-tag>
        </div>
        <el-table :data="snmpDiagResult.lldp?.neighbors || []" size="small" max-height="320">
          <el-table-column prop="local_interface" label="本端接口" min-width="130" />
          <el-table-column prop="neighbor_name" label="邻居" min-width="140" />
          <el-table-column prop="neighbor_interface" label="邻居接口" min-width="130" />
          <el-table-column prop="mgmt_address" label="管理地址" min-width="130" />
          <el-table-column prop="chassis_id" label="Chassis ID" min-width="140" show-overflow-tooltip />
          <el-table-column prop="neighbor_platform" label="平台" min-width="120" show-overflow-tooltip />
          <template #empty>
            <el-empty :description="snmpDiagResult.lldp?.message || '暂无 LLDP 邻居'" :image-size="60" />
          </template>
        </el-table>
        <div v-if="snmpDiagResult.checked_at" class="netops-connectivity-time">诊断时间：{{ formatTime(snmpDiagResult.checked_at) }}</div>
        <div v-if="snmpDiagResult.lldp?.truncated_oids?.length" class="netops-connectivity-time">
          截断的 LLDP 表：{{ snmpDiagResult.lldp.truncated_oids.join('、') }}
        </div>
      </template>
    </el-dialog>

    <el-dialog v-model="librenmsProbeVisible" :title="`LibreNMS 规则探测 · ${librenmsProbeDevice.hostname || librenmsProbeDevice.ip_address || ''}`" width="820px" destroy-on-close>
      <div class="netops-connectivity-toolbar">
        <span class="netops-snmp-hint">按固定 LibreNMS 规则做一次只读探测；只接受受管设备，不接收自定义 OID 或目标凭据。</span>
        <el-button :loading="librenmsProbeLoading" @click="runLibrenmsProbe">开始探测</el-button>
      </div>
      <el-alert
        v-if="librenmsProbeResult"
        :type="librenmsProbeResult.success ? 'success' : 'warning'"
        :closable="false"
        show-icon
        :title="librenmsProbeResult.success ? '规则与传感器来源校验通过' : (librenmsProbeResult.message || '规则未通过来源校验或设备不可探测')"
      />
      <template v-if="librenmsProbeResult">
        <el-descriptions :column="2" border size="small" class="netops-snmp-summary">
          <el-descriptions-item label="探测状态">{{ librenmsProbeResult.status || '-' }}</el-descriptions-item>
          <el-descriptions-item label="传感器数">{{ librenmsProbeResult.sensor_count || 0 }}</el-descriptions-item>
          <el-descriptions-item label="sysName">{{ librenmsProbeResult.identity?.sys_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="OS 规则">{{ librenmsProbeResult.rule?.os_key || '-' }}</el-descriptions-item>
          <el-descriptions-item label="厂商 / 平台">{{ librenmsProbeResult.rule?.vendor || '-' }} / {{ librenmsProbeResult.rule?.platform || '-' }}</el-descriptions-item>
          <el-descriptions-item label="规则提交">{{ librenmsProbeResult.rule?.source_commit || '-' }}</el-descriptions-item>
          <el-descriptions-item label="规则文件" :span="2">{{ librenmsProbeResult.rule?.source_path || '-' }}</el-descriptions-item>
        </el-descriptions>
        <div class="netops-detail-head netops-snmp-lldp-head">
          <span>类别结果（{{ librenmsProbeResult.category_results?.length || 0 }}）</span>
        </div>
        <el-table :data="librenmsProbeResult.category_results || []" size="small" max-height="200">
          <el-table-column prop="component_class" label="部件类别" min-width="130" />
          <el-table-column prop="status" label="状态" width="100" />
          <el-table-column prop="sensor_count" label="传感器" width="90" />
          <el-table-column prop="reason_code" label="原因码" min-width="160" show-overflow-tooltip />
          <template #empty>
            <el-empty description="暂无类别结果" :image-size="60" />
          </template>
        </el-table>
        <div class="netops-detail-head netops-snmp-lldp-head">
          <span>传感器（{{ librenmsProbeResult.sensors?.length || 0 }}）</span>
          <el-tag v-if="librenmsProbeResult.truncated" size="small" type="warning">已截断</el-tag>
        </div>
        <el-table :data="librenmsProbeResult.sensors || []" size="small" max-height="260">
          <el-table-column prop="sensor_key" label="键" min-width="160" show-overflow-tooltip />
          <el-table-column prop="sensor_name" label="名称" min-width="140" show-overflow-tooltip />
          <el-table-column prop="component_class" label="类别" width="120" />
          <el-table-column label="值" width="100">
            <template #default="{ row }">{{ row.value ?? row.last_value ?? '-' }} {{ row.unit || '' }}</template>
          </el-table-column>
          <el-table-column prop="status" label="状态" width="100" />
          <template #empty>
            <el-empty description="未发现通过来源校验的传感器" :image-size="60" />
          </template>
        </el-table>
      </template>
    </el-dialog>

    <NetopsOperationalDataDialog v-model="opDataVisible" :device="opDataDevice" />

    <NetopsParsedCommandDialog v-model="parsedCommandVisible" :device="parsedCommandDevice" />

    <NetopsDeviceOnboardDialog
      v-model="onboardVisible"
      :device="onboardTarget"
      :credentials="sshCredentials"
      @done="handleOnboardDone"
    />

    <NetopsHardwareSensorsDialog v-model="hardwareVisible" :device="hardwareDevice" />

    <el-dialog v-model="snmpDiscoveryVisible" title="硬件发现交接状态" width="620px">
      <div v-loading="snmpDiscoveryLoading">
        <el-alert
          v-if="snmpDiscoveryResult"
          type="info"
          :closable="false"
          show-icon
          :title="snmpDiscoveryResult.reason"
        />
        <el-descriptions v-if="snmpDiscoveryResult" :column="2" border size="small" style="margin-top: 12px">
          <el-descriptions-item label="设备">{{ snmpDiscoveryResult.device_id }}</el-descriptions-item>
          <el-descriptions-item label="状态">由 LibreNMS 接管</el-descriptions-item>
          <el-descriptions-item label="厂商">{{ snmpDiscoveryResult.identity?.vendor || '-' }}</el-descriptions-item>
          <el-descriptions-item label="平台">{{ snmpDiscoveryResult.identity?.platform || '-' }}</el-descriptions-item>
          <el-descriptions-item label="型号">{{ snmpDiscoveryResult.identity?.model || '-' }}</el-descriptions-item>
          <el-descriptions-item label="序列号">{{ snmpDiscoveryResult.serial_number || '-' }}</el-descriptions-item>
        </el-descriptions>
        <div v-if="snmpDiscoveryResult" class="netops-snmp-hint" style="margin-top: 10px">
          本平台不直接执行 SNMP 硬件发现与轮询；指标、接口与导出模块由绑定的 LibreNMS 运行时提供，因此此页不展示这些数据。
        </div>
      </div>
      <template #footer>
        <el-button @click="snmpDiscoveryVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <NetopsDeviceDiagnosticDialog
      v-model="diagnosticVisible"
      :device="diagnosticDevice"
      :can-manage="canManage"
    />

    <NetopsDevicePanoramaDialog v-model="panoramaVisible" :device="panoramaDevice" />

    <el-dialog v-model="stackImportVisible" title="导入堆叠成员" width="860px" destroy-on-close>
      <el-form label-position="top">
        <el-form-item label="成员数据（CSV，首行可为表头）">
          <el-input
            v-model="stackImportText"
            type="textarea"
            :rows="7"
            placeholder="stack_asset_tag,member_number,physical_asset_tag,serial_number,model,rack_name,u_start,u_height,notes"
          />
        </el-form-item>
      </el-form>
      <div class="netops-stack-hint">
        堆叠资产标签可填逻辑堆叠设备的资产标签或主机名；U 位、型号与备注可留空；单次最多 1000 行。
      </div>
      <div v-if="stackPreview" class="netops-stack-summary">
        共 {{ stackPreview.summary.total }} 行，新增 {{ stackPreview.summary.create }}，
        更新 {{ stackPreview.summary.update }}，不变 {{ stackPreview.summary.existing }}，
        冲突 {{ stackPreview.summary.conflict }}
      </div>
      <el-table
        v-if="stackPreview?.conflicts?.length"
        :data="stackPreview.conflicts"
        size="small"
        max-height="200"
        class="netops-stack-summary"
      >
        <el-table-column prop="row_number" label="行" width="60" />
        <el-table-column prop="field_label" label="字段" width="120" />
        <el-table-column prop="message" label="冲突" min-width="280" show-overflow-tooltip />
      </el-table>
      <template #footer>
        <el-button @click="stackImportVisible = false">取消</el-button>
        <el-button :loading="stackPreviewLoading" @click="runStackPreview">预览</el-button>
        <el-button
          type="primary"
          :loading="stackCommitLoading"
          :disabled="!stackPreview?.can_commit"
          @click="submitStackImport"
        >提交</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="stackReplaceVisible"
      :title="`更换堆叠成员 #${stackReplaceTarget.member_number || ''}`"
      width="520px"
      destroy-on-close
    >
      <el-form label-width="110px">
        <el-form-item label="原序列号">{{ stackReplaceTarget.serial_number || '-' }}</el-form-item>
        <el-form-item label="新序列号" required>
          <el-input v-model="stackReplaceForm.new_serial_number" placeholder="必填，且不能与旧序列号相同" />
        </el-form-item>
        <el-form-item label="物理资产标签">
          <el-input v-model="stackReplaceForm.new_physical_asset_tag" />
        </el-form-item>
        <el-form-item label="型号">
          <el-input v-model="stackReplaceForm.new_model" placeholder="留空沿用原型号" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="stackReplaceForm.notes" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="stackReplaceVisible = false">取消</el-button>
        <el-button type="primary" :loading="stackReplaceLoading" @click="submitStackReplace">确认更换</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" :title="detail.hostname || '设备详情'" size="640px">
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="管理 IP">{{ detail.ip_address || '-' }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ detail.status || '-' }}</el-descriptions-item>
        <el-descriptions-item label="平台">{{ detail.platform || '-' }}</el-descriptions-item>
        <el-descriptions-item label="厂商">{{ detail.vendor || '-' }}</el-descriptions-item>
        <el-descriptions-item label="型号">{{ detail.model || '-' }}</el-descriptions-item>
        <el-descriptions-item label="序列号">{{ detail.sn || detail.serial_number || '-' }}</el-descriptions-item>
        <el-descriptions-item label="站点">{{ detail.site || '-' }}</el-descriptions-item>
        <el-descriptions-item label="生命周期">{{ detail.lifecycle_status || '-' }}</el-descriptions-item>
        <el-descriptions-item label="入网状态">{{ onboardingLabel(detail.onboarding_status) }}</el-descriptions-item>
      </el-descriptions>

      <div class="netops-detail-section">
        <div class="netops-detail-head">
          <span>诊断</span>
          <div>
            <el-button link type="primary" size="small" @click="openConnectivity(detail)">连通性测试</el-button>
            <el-button link type="primary" size="small" @click="openSnmpDiagnostics(detail)">SNMP 诊断</el-button>
            <el-button link type="primary" size="small" @click="openLibrenmsProbe(detail)">规则探测</el-button>
            <el-button link type="primary" size="small" @click="openOperationalData(detail)">运营数据</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openParsedCommand(detail)">自定义查询</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openOnboard(detail)">入网</el-button>
            <el-button link type="primary" size="small" @click="openDeviceDiagnostic(detail)">只读诊断</el-button>
            <el-button link type="primary" size="small" @click="openHardwareSensors(detail)">硬件传感器</el-button>
            <el-button link type="primary" size="small" @click="openSnmpDiscovery(detail)">硬件发现</el-button>
            <el-button v-if="canViewPanorama" link type="primary" size="small" @click="openPanorama(detail)">全息视图</el-button>
          </div>
        </div>
      </div>

      <div class="netops-detail-section">
        <div class="netops-detail-head">
          <span>接口（{{ interfaceTotal }}）</span>
          <div v-if="canManage">
            <el-button
              link
              type="primary"
              size="small"
              :loading="interfaceRefreshMode === 'inventory'"
              :disabled="Boolean(interfaceRefreshMode)"
              @click="refreshInterfaces('inventory')"
            >刷新清单</el-button>
            <el-button
              link
              type="primary"
              size="small"
              :loading="interfaceRefreshMode === 'status'"
              :disabled="Boolean(interfaceRefreshMode)"
              @click="refreshInterfaces('status')"
            >刷新状态</el-button>
          </div>
        </div>
        <el-table :data="interfaces" size="small" max-height="280">
          <el-table-column prop="interface_name" label="接口" min-width="130" />
          <el-table-column prop="description" label="描述" min-width="150" show-overflow-tooltip />
          <el-table-column label="状态" width="110">
            <template #default="{ row }">{{ row.admin_status }} / {{ row.oper_status }}</template>
          </el-table-column>
          <el-table-column prop="primary_ip" label="主 IP" width="130" />
          <el-table-column label="操作" width="100">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="openInterfaceHistory(row)">状态历史</el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-if="!interfaces.length" description="暂无接口数据" :image-size="70" />
      </div>

      <el-dialog v-model="interfaceHistoryVisible" title="接口状态时间线" width="560px" append-to-body>
        <div class="netops-detail-head" style="margin-bottom: 8px">
          <span>{{ interfaceHistoryTarget?.interface_name || '' }}</span>
          <el-button link type="primary" size="small" :loading="interfaceHistoryLoading" @click="loadInterfaceHistory">刷新</el-button>
        </div>
        <el-table :data="interfaceHistory" size="small" max-height="360" empty-text="暂无状态变更记录">
          <el-table-column prop="time" label="时间" width="190" />
          <el-table-column prop="old_status" label="原状态" width="90" />
          <el-table-column prop="new_status" label="新状态" width="90" />
          <el-table-column prop="reason" label="原因" min-width="160" show-overflow-tooltip />
        </el-table>
      </el-dialog>

      <div class="netops-detail-section">
        <div class="netops-detail-head">
          <span>堆叠成员（{{ stackMembers.length }}）</span>
          <div>
            <el-switch
              v-model="stackIncludeHistory"
              size="small"
              active-text="含历史"
              style="margin-right: 10px"
              @change="loadStackMembers(detail.id)"
            />
            <el-button link type="primary" size="small" :loading="stackLoading" @click="loadStackMembers(detail.id)">刷新</el-button>
            <el-button
              v-if="canManage"
              link
              type="primary"
              size="small"
              :disabled="!stackLinked"
              :loading="stackReconcileLoading"
              @click="reconcileStack"
            >SNMP 对账</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openStackImport">导入</el-button>
          </div>
        </div>
        <el-alert v-if="stackError" type="error" :closable="false" show-icon :title="stackError" />
        <el-alert
          v-else-if="!stackLinked"
          type="info"
          :closable="false"
          show-icon
          title="当前设备未关联物理资产，无法维护堆叠成员或进行 SNMP 对账。"
        />
        <template v-else>
          <el-table :data="stackMembers" size="small" max-height="260">
            <el-table-column prop="member_number" label="成员" width="62" />
            <el-table-column prop="serial_number" label="序列号" min-width="130" show-overflow-tooltip />
            <el-table-column prop="model" label="型号" min-width="110" show-overflow-tooltip />
            <el-table-column label="机架" min-width="110">
              <template #default="{ row }">{{ row.rack_name || '-' }}{{ row.u_start ? ` U${row.u_start}` : '' }}</template>
            </el-table-column>
            <el-table-column label="对账" width="100">
              <template #default="{ row }">{{ stackReconcileLabel(row.reconciliation_status) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="76">
              <template #default="{ row }">{{ stackStatusLabel(row.status) }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="64">
              <template #default="{ row }">
                <el-button v-if="row.status === 'active'" link type="primary" size="small" @click="openStackReplace(row)">更换</el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-empty v-if="!stackMembers.length" description="暂无堆叠成员数据" :image-size="70" />
        </template>
      </div>

      <div class="netops-detail-section">
        <div class="netops-detail-head">
          <span>标签</span>
          <el-button v-if="canManageTags" link type="primary" size="small" :loading="tagSaving" @click="saveTags">保存标签</el-button>
        </div>
        <el-select v-model="selectedTagIds" multiple filterable style="width: 100%" placeholder="选择设备标签">
          <el-option v-for="item in tagDefinitions" :key="item.id" :label="`${item.category} / ${item.label}`" :value="item.id" />
        </el-select>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Monitor, Plus, RefreshRight, Upload } from '@element-plus/icons-vue'
import {
  commitStackMemberImport,
  createDevice,
  deleteDevice,
  discoverDevice,
  discoverDevices,
  downloadDeviceImportTemplate,
  getDevice,
  getDeviceSummary,
  getDeviceTags,
  importDevices,
  getDeviceImportJob,
  getDeviceSnmpDiscovery,
  getInterfaceStatusHistory,
  listCredentials,
  listDeviceInterfaces,
  listDeviceStackMembers,
  listDevices,
  listTagDefinitions,
  previewStackMemberImport,
  reconcileDeviceStackMembers,
  refreshDeviceInterfaceInventory,
  refreshDeviceInterfaceStatus,
  replaceStackMember,
  runDeviceLibrenmsRuleProbe,
  runDeviceSnmpDiagnostics,
  setDeviceTags,
  testDeviceConnectivity,
  updateDevice,
} from '@/api/modules/netops'
import NetopsDevicePanoramaDialog from '@/components/netops/NetopsDevicePanoramaDialog.vue'
import NetopsOperationalDataDialog from '@/components/netops/NetopsOperationalDataDialog.vue'
import NetopsParsedCommandDialog from '@/components/netops/NetopsParsedCommandDialog.vue'
import NetopsDeviceOnboardDialog from '@/components/netops/NetopsDeviceOnboardDialog.vue'
import NetopsHardwareSensorsDialog from '@/components/netops/NetopsHardwareSensorsDialog.vue'
import NetopsDeviceDiagnosticDialog from '@/components/netops/NetopsDeviceDiagnosticDialog.vue'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.device.manage'))
const canManageTags = computed(() => authStore.hasPermission('netops.tag.manage'))
const canViewPanorama = computed(() => authStore.hasPermission('netops.locate.view'))

const loading = ref(false)
const saving = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const filters = ref({ search: '', platform: '', status: '', vendor: '' })
const deviceTableRef = ref(null)
const selectedRows = ref([])
const discoveringId = ref('')
const batchDiscovering = ref(false)
const summary = ref({ total: 0, online: 0, offline: 0, platforms: [] })
const vendorOptions = computed(() => [...new Set(rows.value.map((row) => row.vendor).filter(Boolean))])

const credentials = ref([])
const sshCredentials = computed(() => credentials.value.filter((item) => String(item.credential_type || '').startsWith('ssh')))
const snmpCredentials = computed(() => credentials.value.filter((item) => String(item.credential_type || '').startsWith('snmp')))

const dialogVisible = ref(false)
const editingId = ref('')
const formRef = ref(null)
const form = ref(defaultForm())
const rules = {
  hostname: [{ required: true, message: '请输入主机名', trigger: 'blur' }],
  ip_address: [{ required: true, message: '请输入管理 IP', trigger: 'blur' }],
}

const detailVisible = ref(false)
const detail = ref({})
const interfaces = ref([])
const interfaceTotal = ref(0)
const interfaceRefreshMode = ref('')
const interfaceHistoryVisible = ref(false)
const interfaceHistoryLoading = ref(false)
const interfaceHistoryTarget = ref(null)
const interfaceHistory = ref([])
const tagDefinitions = ref([])
const selectedTagIds = ref([])
const tagSaving = ref(false)

const stackMembers = ref([])
const stackLinked = ref(true)
const stackIncludeHistory = ref(false)
const stackLoading = ref(false)
const stackError = ref('')
const stackReconcileLoading = ref(false)
const stackImportVisible = ref(false)
const stackImportText = ref('')
const stackPreview = ref(null)
const stackPreviewLoading = ref(false)
const stackCommitLoading = ref(false)
const stackReplaceVisible = ref(false)
const stackReplaceTarget = ref({})
const stackReplaceForm = ref(defaultStackReplaceForm())
const stackReplaceLoading = ref(false)

const importVisible = ref(false)
const importFiles = ref([])
const importFile = ref(null)
const importOptions = ref({ on_duplicate: 'skip', background: false })
const importResult = ref(null)
const importSaving = ref('')
const templateLoading = ref(false)
const importSummary = computed(() => {
  const result = importResult.value
  if (!result) return ''
  const prefix = result.dry_run ? '校验完成' : '导入完成'
  return `${prefix}：共 ${result.total} 行，新增 ${result.created}，更新 ${result.updated}，跳过 ${result.skipped}，失败 ${result.failed}`
})

const connectivityVisible = ref(false)
const connectivityDevice = ref({})
const connectivityMode = ref('quick')
const connectivityLoading = ref(false)
const connectivityResult = ref(null)

const opDataVisible = ref(false)
const opDataDevice = ref({})

const parsedCommandVisible = ref(false)
const parsedCommandDevice = ref({})

const onboardVisible = ref(false)
const onboardTarget = ref({})

const hardwareVisible = ref(false)
const hardwareDevice = ref({})

const snmpDiscoveryVisible = ref(false)
const snmpDiscoveryDevice = ref({})
const snmpDiscoveryLoading = ref(false)
const snmpDiscoveryResult = ref(null)

const diagnosticVisible = ref(false)
const diagnosticDevice = ref({})

const panoramaVisible = ref(false)
const panoramaDevice = ref({})

const librenmsProbeVisible = ref(false)
const librenmsProbeDevice = ref({})
const librenmsProbeLoading = ref(false)
const librenmsProbeResult = ref(null)

const snmpDiagVisible = ref(false)
const snmpDiagDevice = ref({})
const snmpDiagLoading = ref(false)
const snmpDiagResult = ref(null)
const snmpDiagAlertType = computed(() => {
  const status = snmpDiagResult.value?.status
  if (status === 'success') return 'success'
  if (status === 'partial' || status === 'unsupported') return 'warning'
  return 'error'
})
const snmpDiagMessage = computed(() => {
  const result = snmpDiagResult.value
  if (!result) return ''
  if (result.message) return result.message
  if (result.status === 'success') return '系统信息与 LLDP 邻居采集完成。'
  if (result.status === 'partial') return result.lldp?.message || '诊断部分成功，请查看明细。'
  return result.lldp?.message || 'SNMP 诊断失败。'
})

function snmpStatusLabel(status) {
  return { success: '成功', partial: '部分成功', unsupported: '不支持', failed: '失败' }[status] || status || '-'
}

function snmpLldpLabel(status) {
  return { success: '成功', partial: '部分成功', unsupported: '不支持', failed: '失败' }[status] || status || '-'
}

function snmpLldpTagType(status) {
  if (status === 'success') return 'success'
  if (status === 'partial' || status === 'unsupported') return 'warning'
  return 'danger'
}

function defaultForm() {
  return {
    hostname: '',
    ip_address: '',
    platform: '',
    vendor: '',
    model: '',
    sn: '',
    role: '',
    site: '',
    status: 'online',
    lifecycle_status: 'staging',
    credential_id: '',
    admin_credential_id: '',
    snmp_credential_id: '',
    management_port: 22,
    snmp_port: 161,
  }
}

function defaultStackReplaceForm() {
  return {
    new_serial_number: '',
    new_physical_asset_tag: '',
    new_model: '',
    notes: '',
  }
}

function credentialName(id) {
  if (!id) return '-'
  return credentials.value.find((item) => item.id === id)?.credential_name || id
}

async function load() {
  loading.value = true
  try {
    const data = await listDevices({ ...filters.value, page: page.value, page_size: pageSize.value })
    rows.value = data?.items || []
    total.value = data?.total || 0
    const stats = await getDeviceSummary()
    summary.value = stats || summary.value
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function applyStatusFilter(status) {
  filters.value.status = status
  reload()
}

async function loadOptions() {
  const [credentialData, tagData] = await Promise.all([
    listCredentials({ page: 1, page_size: 200 }),
    listTagDefinitions(),
  ])
  credentials.value = credentialData?.items || []
  tagDefinitions.value = tagData?.items || []
}

function openDialog(row = null) {
  editingId.value = row?.id || ''
  form.value = row
    ? {
        hostname: row.hostname || '',
        ip_address: row.ip_address || '',
        platform: row.platform || '',
        vendor: row.vendor || '',
        model: row.model || '',
        sn: row.sn || row.serial_number || '',
        role: row.role || '',
        site: row.site || '',
        status: row.status || '',
        lifecycle_status: row.lifecycle_status || 'staging',
        credential_id: row.credential_id || '',
        admin_credential_id: row.admin_credential_id || '',
        snmp_credential_id: row.snmp_credential_id || '',
        management_port: row.management_port || 22,
        snmp_port: row.snmp_port || 161,
      }
    : defaultForm()
  dialogVisible.value = true
}

async function submit() {
  await formRef.value?.validate()
  saving.value = true
  try {
    if (editingId.value) {
      await updateDevice(editingId.value, form.value)
      ElMessage.success('设备已更新')
    } else {
      await createDevice(form.value)
      ElMessage.success('设备已创建')
    }
    dialogVisible.value = false
    await load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除设备「${row.hostname}」？`, '删除设备', { type: 'warning' })
  await deleteDevice(row.id)
  ElMessage.success('设备已删除')
  await load()
}

async function loadInterfaces(deviceId) {
  const data = await listDeviceInterfaces(deviceId, { page: 1, page_size: 200 })
  interfaces.value = data?.items || []
  interfaceTotal.value = data?.total || 0
}

async function openInterfaceHistory(row) {
  interfaceHistoryTarget.value = row
  interfaceHistoryVisible.value = true
  await loadInterfaceHistory()
}

async function loadInterfaceHistory() {
  const id = interfaceHistoryTarget.value?.id
  if (!id) return
  interfaceHistoryLoading.value = true
  try {
    const data = await getInterfaceStatusHistory(id, { limit: 100 })
    interfaceHistory.value = data?.items || []
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载接口状态历史失败')
    interfaceHistory.value = []
  } finally {
    interfaceHistoryLoading.value = false
  }
}

async function refreshInterfaces(mode) {
  const deviceId = detail.value?.id
  if (!deviceId) return
  interfaceRefreshMode.value = mode
  try {
    const result = mode === 'status'
      ? await refreshDeviceInterfaceStatus(deviceId)
      : await refreshDeviceInterfaceInventory(deviceId)
    const parts = [
      `接口 ${result?.interface_count ?? 0} 个`,
      `更新 ${result?.updated_count ?? 0} 条`,
    ]
    if (mode === 'status') parts.push(`MAC ${result?.mac_count ?? 0} 个`)
    ElMessage.success(`${mode === 'status' ? '接口状态' : '接口清单'}刷新完成：${parts.join('，')}`)
    if ((result?.skipped_interfaces || []).length) {
      ElMessage.info(`已跳过 ${result.skipped_interfaces.length} 个未识别端口名`)
    }
    await loadInterfaces(deviceId)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '接口刷新失败，请检查 SNMP 凭据与网络连通性')
  } finally {
    interfaceRefreshMode.value = ''
  }
}

async function openDetail(row) {
  detail.value = await getDevice(row.id)
  selectedTagIds.value = (detail.value.tags || []).map((item) => item.id)
  await loadInterfaces(row.id)
  stackMembers.value = []
  stackPreview.value = null
  stackError.value = ''
  detailVisible.value = true
  await loadStackMembers(row.id)
}

async function loadStackMembers(deviceId) {
  if (!deviceId) return
  stackLoading.value = true
  stackError.value = ''
  try {
    const data = await listDeviceStackMembers(deviceId, {
      include_history: stackIncludeHistory.value ? 1 : 0,
    })
    stackMembers.value = data?.items || []
    stackLinked.value = data?.linked !== false
  } catch (error) {
    stackMembers.value = []
    stackError.value = error?.response?.data?.detail || '堆叠成员加载失败'
  } finally {
    stackLoading.value = false
  }
}

function stackStatusLabel(status) {
  return { active: '活动', replaced: '已更换', retired: '已退役' }[status] || status || '-'
}

function stackReconcileLabel(status) {
  return {
    unverified: '未核对',
    matched: '一致',
    missing_in_snmp: 'SNMP 缺失',
    sn_mismatch: '序列号不一致',
  }[status] || status || '-'
}

async function reconcileStack() {
  if (!detail.value.id) return
  await ElMessageBox.confirm(
    '将按 SNMP 机箱观测更新成员对账状态，不会改写人工维护的资产标签与机架位置。继续？',
    '堆叠成员对账',
    { type: 'info' },
  )
  stackReconcileLoading.value = true
  try {
    const result = await reconcileDeviceStackMembers(detail.value.id)
    ElMessageBox.alert(
      `匹配 ${result.matched_count || 0}，SNMP 缺失 ${result.missing_count || 0}，`
        + `序列号不一致 ${result.mismatch_count || 0}，未登记机箱 ${result.unregistered_count || 0}。`,
      '对账完成',
      { type: 'success' },
    )
    await loadStackMembers(detail.value.id)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '堆叠成员对账失败')
  } finally {
    stackReconcileLoading.value = false
  }
}

const STACK_IMPORT_HEADERS = [
  'stack_asset_tag', 'member_number', 'physical_asset_tag', 'serial_number',
  'model', 'rack_name', 'u_start', 'u_height', 'notes',
]

function parseStackImport(text) {
  const lines = String(text || '').split(/\r?\n/).map((line) => line.trim()).filter(Boolean)
  if (!lines.length) return []
  let headers = STACK_IMPORT_HEADERS
  let start = 0
  const first = lines[0].split(',').map((cell) => cell.trim().toLowerCase())
  if (first.includes('stack_asset_tag') || first.includes('member_number')) {
    headers = first
    start = 1
  }
  const rows = []
  for (let index = start; index < lines.length; index += 1) {
    const cells = lines[index].split(',').map((cell) => cell.trim())
    if (cells.every((cell) => !cell)) continue
    const row = {}
    headers.forEach((key, column) => {
      if (key) row[key] = cells[column] ?? ''
    })
    if (headers[headers.length - 1] === 'notes' && cells.length > headers.length) {
      row.notes = cells.slice(headers.length - 1).join(',')
    }
    rows.push(row)
  }
  return rows
}

function openStackImport() {
  stackImportVisible.value = true
  stackPreview.value = null
  stackImportText.value = `${STACK_IMPORT_HEADERS.join(',')}\n`
}

async function runStackPreview() {
  const rows = parseStackImport(stackImportText.value)
  if (!rows.length) {
    ElMessage.warning('请粘贴堆叠成员数据。')
    return
  }
  stackPreviewLoading.value = true
  try {
    stackPreview.value = await previewStackMemberImport(rows)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '导入预览失败')
  } finally {
    stackPreviewLoading.value = false
  }
}

async function submitStackImport() {
  const rows = parseStackImport(stackImportText.value)
  if (!rows.length) {
    ElMessage.warning('请粘贴堆叠成员数据。')
    return
  }
  stackCommitLoading.value = true
  try {
    const result = await commitStackMemberImport(rows)
    ElMessage.success(
      `导入完成：新增 ${result.created || 0}，更新 ${result.updated || 0}，不变 ${result.unchanged || 0}`,
    )
    stackImportVisible.value = false
    if (detail.value.id) await loadStackMembers(detail.value.id)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '堆叠成员导入失败')
  } finally {
    stackCommitLoading.value = false
  }
}

function openStackReplace(row) {
  stackReplaceTarget.value = row
  stackReplaceForm.value = {
    new_serial_number: '',
    new_physical_asset_tag: row.physical_asset_tag || '',
    new_model: row.model || '',
    notes: '',
  }
  stackReplaceVisible.value = true
}

async function submitStackReplace() {
  if (!stackReplaceForm.value.new_serial_number.trim()) {
    ElMessage.warning('请输入新序列号。')
    return
  }
  stackReplaceLoading.value = true
  try {
    await replaceStackMember(stackReplaceTarget.value.id, stackReplaceForm.value)
    ElMessage.success('堆叠成员已更换。')
    stackReplaceVisible.value = false
    if (detail.value.id) await loadStackMembers(detail.value.id)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '堆叠成员更换失败')
  } finally {
    stackReplaceLoading.value = false
  }
}

async function saveTags() {
  tagSaving.value = true
  try {
    await setDeviceTags(detail.value.id, selectedTagIds.value)
    ElMessage.success('标签已保存')
  } finally {
    tagSaving.value = false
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

function openImport() {
  importVisible.value = true
  importFiles.value = []
  importFile.value = null
  importOptions.value = { on_duplicate: 'skip', background: false }
  importResult.value = null
}

function onImportFileChange(file) {
  importFile.value = file?.raw || null
  importFiles.value = file ? [file] : []
  importResult.value = null
}

function onImportFileRemove() {
  importFile.value = null
  importResult.value = null
}

function onImportExceed() {
  ElMessage.warning('一次只能选择一个 CSV 或 Excel 文件，请先移除已选文件。')
}

async function downloadTemplate(format = 'csv') {
  const target = format === 'xlsx' ? 'xlsx' : 'csv'
  templateLoading.value = true
  try {
    const blob = await downloadDeviceImportTemplate(target)
    downloadBlob(blob, `netops-device-import-template.${target}`)
  } finally {
    templateLoading.value = false
  }
}

async function waitImportJob(jobId) {
  for (let attempt = 0; attempt < 120; attempt += 1) {
    await new Promise(resolve => setTimeout(resolve, 1000))
    const job = await getDeviceImportJob(jobId)
    if (job.status === 'completed' || job.status === 'failed') return job
  }
  throw new Error('导入任务仍在后台执行，请稍后重新打开页面查看结果。')
}

async function submitImport(dryRun) {
  if (!importFile.value) return
  importSaving.value = dryRun ? 'dry' : 'run'
  try {
    const { background, ...options } = importOptions.value
    const result = await importDevices(importFile.value, {
      ...options,
      dry_run: dryRun ? 'true' : 'false',
      ...(background ? { async: 'true' } : {}),
    })
    if (!background) {
      importResult.value = result
      if (!dryRun) {
        await load()
        if (!result.failed) ElMessage.success('设备导入完成')
      }
      return
    }
    ElMessage.info(`已提交后台导入任务 ${result.id}`)
    const job = await waitImportJob(result.id)
    if (job.status === 'failed') {
      importResult.value = {
        ...job,
        failed: job.failed || 1,
        errors: job.errors?.length ? job.errors : [{ row: '', message: job.message }],
      }
      ElMessage.error(job.message || '后台导入失败')
      return
    }
    importResult.value = job
    if (!dryRun) {
      await load()
      if (!job.failed) ElMessage.success('设备导入完成')
    }
  } catch (error) {
    ElMessage.error(error?.message || '后台导入失败')
  } finally {
    importSaving.value = ''
  }
}

function csvCell(value) {
  return `"${String(value ?? '').replace(/"/g, '""')}"`
}

function downloadImportErrors() {
  const errors = importResult.value?.errors || []
  if (!errors.length) return
  const lines = [
    ['行号', '主机名', '管理 IP', '字段', '原因'],
    ...errors.map((item) => [item.row, item.hostname, item.ip_address, item.field, item.message]),
  ]
  const csv = `\ufeff${lines.map((line) => line.map(csvCell).join(',')).join('\n')}`
  downloadBlob(
    new Blob([csv], { type: 'text/csv;charset=utf-8' }),
    `device-import-errors-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '')}.csv`,
  )
}

async function openConnectivity(row) {
  if (!row?.id) return
  connectivityDevice.value = row
  connectivityMode.value = 'quick'
  connectivityResult.value = null
  connectivityVisible.value = true
  await runConnectivity()
}

async function runConnectivity() {
  if (!connectivityDevice.value?.id || connectivityLoading.value) return
  connectivityLoading.value = true
  try {
    connectivityResult.value = await testDeviceConnectivity(
      connectivityDevice.value.id,
      connectivityMode.value,
    )
  } finally {
    connectivityLoading.value = false
  }
}

function openOperationalData(row) {
  if (!row?.id) return
  opDataDevice.value = row
  opDataVisible.value = true
}

function openParsedCommand(row) {
  if (!row?.id) return
  parsedCommandDevice.value = row
  parsedCommandVisible.value = true
}

const ONBOARDING_LABELS = {
  pending_credentials: '待配置凭据',
  credentials_set: '凭据已配置',
  verified: '已验证',
  active: '已启用',
}

function onboardingLabel(status) {
  return ONBOARDING_LABELS[status] || status || '-'
}

function openOnboard(row) {
  if (!row?.id) return
  onboardTarget.value = row
  onboardVisible.value = true
}

async function handleOnboardDone(result) {
  await load()
  if (detail.value?.id && detail.value.id === result.device_id) {
    detail.value = await getDevice(result.device_id)
  }
}

function openHardwareSensors(row) {
  if (!row?.id) return
  hardwareDevice.value = row
  hardwareVisible.value = true
}

async function openSnmpDiscovery(row) {
  if (!row?.id) return
  snmpDiscoveryDevice.value = row
  snmpDiscoveryResult.value = null
  snmpDiscoveryVisible.value = true
  snmpDiscoveryLoading.value = true
  try {
    snmpDiscoveryResult.value = await getDeviceSnmpDiscovery(row.id)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载硬件发现状态失败')
  } finally {
    snmpDiscoveryLoading.value = false
  }
}

function openPanorama(row) {
  if (!row?.id) return
  panoramaDevice.value = row
  panoramaVisible.value = true
}

async function openSnmpDiagnostics(row) {
  if (!row?.id) return
  snmpDiagDevice.value = row
  snmpDiagResult.value = null
  snmpDiagVisible.value = true
  await runSnmpDiagnostics()
}

function openDeviceDiagnostic(row) {
  if (!row?.id) return
  diagnosticDevice.value = row
  diagnosticVisible.value = true
}

async function openLibrenmsProbe(row) {
  if (!row?.id) return
  librenmsProbeDevice.value = row
  librenmsProbeResult.value = null
  librenmsProbeVisible.value = true
  await runLibrenmsProbe()
}

async function runLibrenmsProbe() {
  if (!librenmsProbeDevice.value?.id || librenmsProbeLoading.value) return
  librenmsProbeLoading.value = true
  try {
    librenmsProbeResult.value = await runDeviceLibrenmsRuleProbe(librenmsProbeDevice.value.id)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || 'LibreNMS 规则探测失败')
  } finally {
    librenmsProbeLoading.value = false
  }
}

async function runSnmpDiagnostics() {
  if (!snmpDiagDevice.value?.id || snmpDiagLoading.value) return
  snmpDiagLoading.value = true
  try {
    snmpDiagResult.value = await runDeviceSnmpDiagnostics(snmpDiagDevice.value.id)
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || 'SNMP 诊断失败')
  } finally {
    snmpDiagLoading.value = false
  }
}

function handleSelectionChange(rows) {
  selectedRows.value = rows
}

function clearSelection() {
  selectedRows.value = []
  deviceTableRef.value?.clearSelection()
}

async function discoverSingle(row) {
  if (!row?.id || discoveringId.value) return
  try {
    await ElMessageBox.confirm(
      `将连接 ${row.hostname || row.id} 执行只读发现命令，并把差异写入对账发现；不会修改设备权威字段。`,
      '主动发现',
      { type: 'info', confirmButtonText: '开始发现', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  discoveringId.value = row.id
  try {
    const data = await discoverDevice(row.id)
    if (data?.success) {
      ElMessage.success(
        `发现完成：观察 ${data.observations || 0} 条，新增差异 ${data.findings || 0} 条`,
      )
    } else {
      ElMessage.warning(data?.error || '设备发现失败')
    }
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '设备发现失败')
  } finally {
    discoveringId.value = ''
  }
}

async function discoverBatch() {
  if (!canManage.value || !selectedRows.value.length || batchDiscovering.value) return
  try {
    await ElMessageBox.confirm(
      `将把选中的 ${selectedRows.value.length} 台设备排入发现队列，由后台逐台执行只读命令；结果进入对账发现，不修改设备权威字段。`,
      '批量主动发现',
      { type: 'info', confirmButtonText: '加入队列', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  batchDiscovering.value = true
  try {
    const data = await discoverDevices({
      device_ids: selectedRows.value.map((row) => row.id),
    })
    ElMessage.success(
      `已创建发现作业 ${data?.job_id || '-'}，共 ${data?.device_count || 0} 台设备`,
    )
    clearSelection()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '批量发现入队失败')
  } finally {
    batchDiscovering.value = false
  }
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { hour12: false })
}

onMounted(async () => {
  await Promise.all([load(), loadOptions()])
})
</script>

<style scoped>
.netops-selection-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  margin-right: 4px;
}

.netops-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 12px;
}

.netops-detail-section {
  margin-top: 18px;
}

.netops-detail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-import-hint {
  margin-bottom: 12px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
  line-height: 1.6;
}

.netops-import-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
}

.netops-import-options {
  margin-top: 12px;
}

.netops-import-result {
  margin-top: 8px;
}

.netops-import-error-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 14px 0 6px;
  font-weight: 600;
}

.netops-connectivity-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.netops-connectivity-stages {
  margin-top: 12px;
}

.netops-connectivity-time {
  margin-top: 10px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-snmp-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.netops-snmp-summary {
  margin-top: 12px;
}

.netops-snmp-lldp-head {
  margin-top: 16px;
}

.netops-stack-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.netops-stack-summary {
  margin-top: 10px;
  color: var(--el-text-color-regular);
  font-size: 13px;
}
</style>