<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><DataLine /></el-icon></span>
          <h2>Telemetry</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ subscriptions.total }}</div>
        <div class="stat-label">订阅</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ publishedTemplates }}</div>
        <div class="stat-label">已发布模板</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ collectors.length }}</div>
        <div class="stat-label">采集器</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ profiles.length }}</div>
        <div class="stat-label">协议档案</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">Telemetry 配置</span>
          <span class="toolbar-desc">设备配置与订阅变更会生成发布任务；发布后写入采集器接收器配置，并回写订阅运行态。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="loadAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openTemplateDialog()">
            <el-icon><Plus /></el-icon>
            新增模板
          </el-button>
          <el-button v-if="canManage" @click="openCollectorDialog()">
            <el-icon><Plus /></el-icon>
            新增采集器
          </el-button>
          <el-button @click="openPublishDrawer">发布任务</el-button>
        </div>
      </div>

      <el-alert
        v-if="errorMessage"
        type="info"
        :closable="false"
        show-icon
        :title="errorMessage"
        style="margin-bottom: 12px"
      />

      <el-tabs v-model="activeTab">
        <el-tab-pane label="订阅" name="subscriptions">
          <div v-if="canManage" class="netops-tab-actions">
            <el-button size="small" type="primary" @click="openSubscriptionDialog">
              <el-icon><Plus /></el-icon>
              新增订阅
            </el-button>
            <el-button size="small" @click="openDeviceValidate">配置预检</el-button>
          </div>
          <el-table v-loading="loading" :data="subscriptions.items" stripe @row-click="openSubscription">
            <el-table-column label="设备" min-width="180">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.device_name || row.device_id }}</span>
                  <span class="netops-device-sub">{{ row.profile_name || '-' }} · {{ row.collector_name || '-' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="template_name" label="订阅模板" min-width="160" />
            <el-table-column label="连接状态" width="120">
              <template #default="{ row }">
                <el-tag size="small" :type="stateTagType(row.runtime?.connection_state)">
                  {{ stateLabel(row.runtime?.connection_state) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="数据状态" width="120">
              <template #default="{ row }">
                <el-tag size="small" :type="stateTagType(row.runtime?.data_state)">
                  {{ stateLabel(row.runtime?.data_state) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="runtime.publish_state" label="发布状态" width="120" />
            <el-table-column label="序列数" width="90">
              <template #default="{ row }">{{ row.runtime?.active_series || 0 }}</template>
            </el-table-column>
            <el-table-column label="最近接收" width="170">
              <template #default="{ row }">{{ formatTime(row.runtime?.last_received_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="300" fixed="right">
              <template #default="{ row }">
                <el-button
                  link
                  type="primary"
                  size="small"
                  :disabled="row.desired_enabled"
                  @click.stop="toggleSubscription(row, true)"
                >启用</el-button>
                <el-button
                  link
                  type="warning"
                  size="small"
                  :disabled="!row.desired_enabled"
                  @click.stop="toggleSubscription(row, false)"
                >停用</el-button>
                <el-button
                  link
                  type="success"
                  size="small"
                  :loading="simulatingId === row.id"
                  @click.stop="runSimulation(row)"
                >模拟推送</el-button>
                <el-button link type="danger" size="small" @click.stop="removeSubscription(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 Telemetry 订阅" :image-size="80" />
            </template>
          </el-table>
          <div class="netops-pagination">
            <el-pagination
              v-model:current-page="subscriptionPage"
              :page-size="20"
              :total="subscriptions.total"
              layout="total, prev, pager, next"
              @current-change="loadSubscriptions"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="订阅模板" name="templates">
          <el-table :data="templates" stripe>
            <el-table-column prop="template_key" label="模板键" min-width="180" />
            <el-table-column prop="name" label="名称" min-width="180" />
            <el-table-column prop="vendor" label="厂商" width="110" />
            <el-table-column prop="version" label="版本" width="80" />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'PUBLISHED' ? 'success' : 'info'">
                  {{ row.status || '-' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="指标映射" width="100">
              <template #default="{ row }">{{ (row.metric_mappings || []).length }}</template>
            </el-table-column>
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <template v-if="row.status === 'DRAFT'">
                  <el-button link type="primary" size="small" @click.stop="openTemplateDialog(row)">编辑</el-button>
                  <el-button link type="success" size="small" @click.stop="publishTemplateRow(row)">发布</el-button>
                </template>
                <span v-else class="netops-muted">已冻结</span>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无订阅模板" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="采集器" name="collectors">
          <el-table :data="collectors" stripe>
            <el-table-column prop="name" label="采集器" min-width="180" />
            <el-table-column prop="collector_type" label="类型" width="140" />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'CONNECTED' ? 'success' : 'info'">
                  {{ row.status || '-' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="启用" width="80">
              <template #default="{ row }">{{ row.enabled ? '是' : '否' }}</template>
            </el-table-column>
            <el-table-column prop="device_limit" label="设备上限" width="100" />
            <el-table-column prop="series_limit" label="序列上限" width="100" />
            <el-table-column label="容量" width="90">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openCapacity(row)">查看</el-button>
              </template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="240" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="publishCollector(row)">发布</el-button>
                <el-button link type="primary" size="small" @click.stop="openEndpoint(row)">校验端点</el-button>
                <el-button link type="primary" size="small" @click.stop="openCollectorDialog(row)">编辑</el-button>
                <el-button
                  link
                  type="danger"
                  size="small"
                  :disabled="row.id === 'telemetry-collector-local'"
                  @click.stop="removeCollector(row)"
                >删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无采集器" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="协议档案" name="profiles">
          <el-table :data="profiles" stripe>
            <el-table-column prop="profile_key" label="档案键" min-width="200" />
            <el-table-column prop="vendor" label="厂商" width="110" />
            <el-table-column prop="model_scope" label="型号范围" min-width="150" />
            <el-table-column prop="version_scope" label="版本范围" min-width="150" />
            <el-table-column label="指标路径" width="100">
              <template #default="{ row }">{{ (row.paths || []).length }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无协议档案" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="detailVisible" :title="`Telemetry 订阅 · ${activeSubscription?.device_name || ''}`" size="52%">
      <div v-loading="detailLoading">
        <template v-if="activeSubscription">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="设备">{{ activeSubscription.device_name || activeSubscription.device_id }}</el-descriptions-item>
            <el-descriptions-item label="模板">{{ activeSubscription.template_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="采集器">{{ activeSubscription.collector_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="协议档案">{{ activeSubscription.profile_name || '-' }}</el-descriptions-item>
            <el-descriptions-item label="发布状态">{{ runtime?.publish_state || '-' }}</el-descriptions-item>
            <el-descriptions-item label="连接状态">{{ runtime?.connection_state || '-' }}</el-descriptions-item>
            <el-descriptions-item label="数据状态">{{ runtime?.data_state || '-' }}</el-descriptions-item>
            <el-descriptions-item label="采样率">{{ runtime?.samples_per_second ?? '-' }} /s</el-descriptions-item>
            <el-descriptions-item label="期望版本">{{ runtime?.desired_version ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="已应用版本">{{ runtime?.applied_version ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="最近接收">{{ formatTime(runtime?.last_received_at) }}</el-descriptions-item>
            <el-descriptions-item label="最近有效">{{ formatTime(runtime?.last_valid_at) }}</el-descriptions-item>
          </el-descriptions>
          <el-alert
            v-if="runtime?.error?.message"
            type="error"
            :closable="false"
            show-icon
            :title="runtime.error.message"
            style="margin-top: 12px"
          />
        </template>
      </div>
    </el-drawer>

    <el-dialog v-model="publishJobVisible" title="发布任务详情" width="620px">
      <el-descriptions v-if="publishJob" :column="2" border size="small">
        <el-descriptions-item label="任务">{{ publishJob.id || '-' }}</el-descriptions-item>
        <el-descriptions-item label="采集器">{{ publishJob.collector_id || '-' }}</el-descriptions-item>
        <el-descriptions-item label="动作">{{ publishJob.action || '-' }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag size="small" :type="publishStateType(publishJob.state)">{{ publishJob.state || '-' }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="目标版本">v{{ publishJob.desired_version ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="尝试次数">{{ publishJob.attempt ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="设备配置">{{ publishJob.device_config_id || '-' }}</el-descriptions-item>
        <el-descriptions-item label="订阅">{{ publishJob.subscription_id || '-' }}</el-descriptions-item>
        <el-descriptions-item label="错误码" :span="2">{{ publishJob.error_code || '-' }}</el-descriptions-item>
        <el-descriptions-item label="创建时间">{{ formatTime(publishJob.created_at) }}</el-descriptions-item>
        <el-descriptions-item label="更新时间">{{ formatTime(publishJob.updated_at) }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>

    <el-dialog v-model="capacityVisible" title="采集器容量" width="520px">
      <el-descriptions v-if="capacity" :column="1" border size="small">
        <el-descriptions-item label="设备数">{{ capacity.devices ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="序列数">{{ capacity.series ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="采样率">{{ capacity.samples_per_second ?? '-' }} /s</el-descriptions-item>
        <el-descriptions-item label="消息字节">{{ capacity.message_bytes ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="队列字节">{{ capacity.queue_bytes ?? '-' }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>

    <el-dialog v-model="endpointVisible" title="采集器端点校验" width="560px">
      <template v-if="endpoint">
        <el-alert
          v-if="!endpoint.valid"
          type="warning"
          :closable="false"
          show-icon
          :title="endpoint.message || '设备侧端点尚未配置'"
          style="margin-bottom: 12px"
        />
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="采集器">{{ endpoint.collector_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="可用性">
            <el-tag size="small" :type="endpoint.valid ? 'success' : 'warning'">
              {{ endpoint.valid ? '可用' : '不可用' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="目标地址">{{ endpoint.target_address || '-' }}</el-descriptions-item>
          <el-descriptions-item label="gRPC 端口">{{ endpoint.grpc_port ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="端点已配置">{{ endpoint.endpoint_configured ? '是' : '否' }}</el-descriptions-item>
          <el-descriptions-item label="错误码">{{ endpoint.error_code || '-' }}</el-descriptions-item>
        </el-descriptions>
      </template>
    </el-dialog>

    <el-dialog v-model="simulateVisible" title="模拟推送结果" width="720px">
      <div>
        <template v-if="simulateResult">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="设备">{{ simulateResult.hostname || simulateResult.device_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="厂商">{{ simulateResult.vendor || '-' }}</el-descriptions-item>
            <el-descriptions-item label="协议档案">{{ simulateResult.protocol_profile || '-' }}</el-descriptions-item>
            <el-descriptions-item label="wire 格式">{{ simulateResult.wire_format || '-' }}</el-descriptions-item>
            <el-descriptions-item label="模拟路径">{{ simulateResult.simulated_paths?.length || 0 }} 条</el-descriptions-item>
            <el-descriptions-item label="解码帧">{{ simulateResult.frame_count || 0 }} 帧</el-descriptions-item>
            <el-descriptions-item label="活动序列">{{ simulateResult.active_series ?? 0 }}</el-descriptions-item>
            <el-descriptions-item label="采样率">{{ simulateResult.sample_rate ?? 0 }} /s</el-descriptions-item>
            <el-descriptions-item label="写入指标库">
              <el-tag size="small" :type="simulateResult.metrics_written_to_vm ? 'success' : 'info'">
                {{ simulateResult.metrics_written_to_vm ? '已写入' : '未写入（指标库不可达）' }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="订阅运行态">
              {{ simulateResult.runtime?.data_state || '-' }} / {{ simulateResult.runtime?.connection_state || '-' }}
            </el-descriptions-item>
          </el-descriptions>
          <div v-if="simulateResult.simulated_paths?.length" class="netops-form-hint" style="margin-top: 10px">
            {{ simulateResult.simulated_paths.join('、') }}
          </div>
          <el-table :data="simulateResult.decoded_frames || []" size="small" stripe style="margin-top: 12px">
            <el-table-column prop="sensor_path" label="sensor path" min-width="220" />
            <el-table-column label="wire 字节" width="110">
              <template #default="{ row }">{{ row.wire_bytes ?? '-' }}</template>
            </el-table-column>
            <el-table-column label="样本数" width="90">
              <template #default="{ row }">{{ row.sample_count ?? '-' }}</template>
            </el-table-column>
            <el-table-column label="编码" min-width="180">
              <template #default="{ row }">{{ row.encoding || (row.request_id ? `request ${row.request_id}` : '-') }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="没有可解码的帧" :image-size="60" />
            </template>
          </el-table>
        </template>
      </div>
      <template #footer>
        <el-button @click="simulateVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="templateDialogVisible"
      :title="templateEditing ? '编辑 Telemetry 模板草稿' : '新增 Telemetry 模板'"
      width="680px"
    >
      <el-form label-width="110px">
        <el-form-item label="协议档案" required>
          <el-select v-model="templateForm.profile_id" :disabled="Boolean(templateEditing)" filterable style="width: 100%">
            <el-option
              v-for="profile in supportedProfiles"
              :key="profile.id"
              :label="`${profile.vendor || '-'} · ${profile.profile_key}`"
              :value="profile.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="模板键" required>
          <el-input v-model="templateForm.template_key" :disabled="Boolean(templateEditing)" maxlength="160" />
        </el-form-item>
        <el-form-item label="版本" required>
          <el-input-number v-model="templateForm.version" :min="1" :disabled="Boolean(templateEditing)" />
        </el-form-item>
        <el-form-item label="默认间隔(秒)" required>
          <el-input-number v-model="templateForm.default_interval_seconds" :min="5" />
        </el-form-item>
        <el-form-item label="预估序列数">
          <el-input-number v-model="templateForm.estimated_series" :min="0" />
        </el-form-item>
        <el-form-item label="指标映射 JSON">
          <el-input v-model="templateForm.mappingsText" type="textarea" :rows="10" spellcheck="false" />
          <div class="netops-form-hint">
            每条映射需包含 metric_key、source_path、value_type、support_status 与 evidence；发布时未核实路径会被拒绝。
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="templateDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="templateSaving" @click="saveTemplate">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="subscriptionDialogVisible" title="新增 Telemetry 订阅" width="620px">
      <el-form label-width="110px">
        <el-form-item label="设备" required>
          <el-select v-model="subscriptionForm.device_id" filterable style="width: 100%">
            <el-option
              v-for="device in deviceOptions"
              :key="device.id"
              :label="`${device.hostname || device.id} ${device.ip_address || ''}`"
              :value="device.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="订阅模板" required>
          <el-select v-model="subscriptionForm.template_id" filterable style="width: 100%">
            <el-option
              v-for="template in publishedTemplateOptions"
              :key="template.id"
              :label="`${template.template_key} · v${template.version}`"
              :value="template.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="订阅名称" required>
          <el-input v-model="subscriptionForm.name" maxlength="160" />
        </el-form-item>
        <el-form-item label="采集间隔(秒)" required>
          <el-input-number v-model="subscriptionForm.interval_seconds" :min="5" />
        </el-form-item>
        <el-form-item label="路径过滤">
          <el-input v-model="subscriptionForm.pathFiltersText" placeholder="多个路径用逗号分隔，留空表示全部" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="subscriptionDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="subscriptionSaving" @click="saveSubscription">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="deviceValidateVisible" title="Telemetry 设备配置预检" width="640px">
      <el-form label-width="110px">
        <el-form-item label="设备" required>
          <el-select v-model="deviceValidateForm.device_id" filterable style="width: 100%">
            <el-option
              v-for="device in deviceOptions"
              :key="device.id"
              :label="`${device.hostname || device.id} ${device.ip_address || ''}`"
              :value="device.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="协议档案" required>
          <el-select v-model="deviceValidateForm.profile_id" filterable style="width: 100%">
            <el-option
              v-for="profile in profiles"
              :key="profile.id"
              :label="`${profile.profile_key || profile.id} ${profile.vendor || ''}`"
              :value="profile.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="采集器" required>
          <el-select v-model="deviceValidateForm.collector_id" filterable style="width: 100%">
            <el-option
              v-for="collector in collectors"
              :key="collector.id"
              :label="collector.name || collector.code || collector.id"
              :value="collector.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="允许来源">
          <el-input
            v-model="deviceValidateForm.allowed_sources_text"
            type="textarea"
            :rows="2"
            placeholder="多个来源地址用逗号或换行分隔；TLS 档案模式至少需要一个"
          />
        </el-form-item>
        <el-form-item label="按启用校验">
          <el-switch v-model="deviceValidateForm.enabled" />
        </el-form-item>
      </el-form>
      <template v-if="deviceValidateResult">
        <el-alert
          v-if="!deviceValidateResult.endpoint_configured"
          type="warning"
          :closable="false"
          show-icon
          title="采集器设备侧端点尚未配置，启用后设备无法推送"
          style="margin-bottom: 12px"
        />
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="校验结果">
            <el-tag size="small" :type="deviceValidateResult.valid ? 'success' : 'warning'">
              {{ deviceValidateResult.valid ? '通过' : '未通过' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="状态">{{ deviceValidateResult.state || '-' }}</el-descriptions-item>
          <el-descriptions-item label="支持状态">{{ deviceValidateResult.support_status || '-' }}</el-descriptions-item>
          <el-descriptions-item label="档案匹配">{{ deviceValidateResult.profile_match_state || '-' }}</el-descriptions-item>
          <el-descriptions-item label="估算序列">{{ deviceValidateResult.estimated_series ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="估算采样率">{{ deviceValidateResult.estimated_samples_per_second ?? '-' }} /s</el-descriptions-item>
          <el-descriptions-item label="允许来源数">{{ deviceValidateResult.allowed_source_count ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="需确认版本">{{ deviceValidateResult.version_confirmation_required ? '是' : '否' }}</el-descriptions-item>
          <el-descriptions-item label="目标地址">{{ deviceValidateResult.target_address || '-' }}</el-descriptions-item>
          <el-descriptions-item label="gRPC 端口">{{ deviceValidateResult.grpc_port ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="匹配说明" :span="2">{{ deviceValidateResult.profile_match_message || '-' }}</el-descriptions-item>
        </el-descriptions>
      </template>
      <template #footer>
        <el-button @click="deviceValidateVisible = false">关闭</el-button>
        <el-button type="primary" :loading="deviceValidateLoading" @click="runDeviceValidate">预检</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="collectorDialogVisible"
      :title="collectorEditing ? '编辑采集器' : '新增采集器'"
      width="620px"
    >
      <el-form label-width="120px">
        <el-form-item label="名称" required>
          <el-input v-model="collectorForm.name" maxlength="160" />
        </el-form-item>
        <el-form-item label="编码" required>
          <el-input v-model="collectorForm.code" maxlength="160" :disabled="Boolean(collectorEditing)" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="collectorForm.collector_type" style="width: 100%">
            <el-option label="本地" value="LOCAL" />
            <el-option label="远程" value="REMOTE" />
          </el-select>
        </el-form-item>
        <el-form-item label="管理地址">
          <el-input v-model="collectorForm.management_address" />
        </el-form-item>
        <el-form-item label="远程写地址">
          <el-input v-model="collectorForm.remote_write_endpoint" />
        </el-form-item>
        <el-form-item label="最大并发">
          <el-input-number v-model="collectorForm.max_concurrency" :min="1" :max="1024" />
        </el-form-item>
        <el-form-item label="队列上限(MB)">
          <el-input-number v-model="collectorForm.queue_disk_limit_mb" :min="128" :max="1048576" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="collectorForm.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="collectorDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="collectorSaving" @click="saveCollector">保存</el-button>
      </template>
    </el-dialog>
    <el-drawer v-model="publishDrawerVisible" title="Telemetry 发布任务" size="72%">
      <div class="netops-detail-toolbar">
        <el-button :loading="publishLoading" @click="loadPublishJobs">刷新</el-button>
        <el-button v-if="canManage" type="primary" :loading="publishing" @click="drainPublishJobs">
          执行待发布
        </el-button>
        <span class="netops-device-sub">设备配置与订阅变更进入队列，由 worker 定时执行，也可在此手动触发。</span>
      </div>
      <el-descriptions :column="4" border size="small" style="margin-bottom: 12px">
        <el-descriptions-item label="接收器文件">
          <el-tag size="small" :type="receiverStatus.exists ? 'success' : 'info'">
            {{ receiverStatus.exists ? '已生成' : '未生成' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="配置版本">{{ receiverStatus.version || '-' }}</el-descriptions-item>
        <el-descriptions-item label="来源数">{{ receiverStatus.source_count ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="更新时间">{{ formatTime(receiverStatus.modified_at) }}</el-descriptions-item>
      </el-descriptions>
      <el-table v-loading="publishLoading" :data="publishJobs" stripe max-height="420">
        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="采集器" min-width="150">
          <template #default="{ row }">{{ row.collector_name || row.collector_id }}</template>
        </el-table-column>
        <el-table-column prop="action" label="动作" width="100" />
        <el-table-column label="目标版本" width="90">
          <template #default="{ row }">v{{ row.desired_version }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="publishStateType(row.state)">{{ row.state }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="attempt" label="尝试" width="70" />
        <el-table-column prop="error_code" label="错误码" min-width="140" />
        <el-table-column label="操作" width="80" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openPublishJob(row)">详情</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无发布任务" :image-size="70" />
        </template>
      </el-table>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DataLine, Plus, RefreshRight } from '@element-plus/icons-vue'
import {
  createTelemetryCollector,
  drainTelemetryPublishJobs,
  createTelemetrySubscription,
  createTelemetryTemplate,
  deleteTelemetryCollector,
  deleteTelemetrySubscription,
  disableTelemetrySubscription,
  enableTelemetrySubscription,
  getTelemetryCollectorCapacity,
  getTelemetryPublishJob,
  getTelemetryReceiverStatus,
  getTelemetrySubscription,
  listDevices,
  listTelemetryCollectors,
  listTelemetryPublishJobs,
  listTelemetryProfiles,
  listTelemetrySubscriptions,
  listTelemetryTemplates,
  publishTelemetryCollector,
  publishTelemetryTemplate,
  simulateTelemetrySubscription,
  updateTelemetryCollector,
  updateTelemetryTemplate,
  validateTelemetryCollectorEndpoint,
  validateTelemetryDeviceConfig,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.monitoring.manage'))

const loading = ref(false)
const activeTab = ref('subscriptions')
const errorMessage = ref('')
const subscriptions = ref({ items: [], total: 0 })
const subscriptionPage = ref(1)
const templates = ref([])
const collectors = ref([])
const profiles = ref([])

const publishDrawerVisible = ref(false)
const publishLoading = ref(false)
const publishing = ref(false)
const publishJobs = ref([])
const publishJobVisible = ref(false)
const publishJob = ref(null)
const receiverStatus = ref({})

const detailVisible = ref(false)
const detailLoading = ref(false)
const activeSubscription = ref(null)
const runtime = ref({})

const capacityVisible = ref(false)
const capacity = ref(null)

const endpointVisible = ref(false)
const endpoint = ref(null)

const deviceValidateVisible = ref(false)
const deviceValidateLoading = ref(false)
const deviceValidateResult = ref(null)
const deviceValidateForm = reactive({
  device_id: '',
  profile_id: '',
  collector_id: '',
  allowed_sources_text: '',
  enabled: false,
})

const simulateVisible = ref(false)
const simulatingId = ref('')
const simulateResult = ref(null)

const templateDialogVisible = ref(false)
const templateSaving = ref(false)
const templateEditing = ref(null)
const templateForm = reactive({
  profile_id: '',
  template_key: '',
  version: 1,
  default_interval_seconds: 30,
  estimated_series: 0,
  mappingsText: '[]',
})

const subscriptionDialogVisible = ref(false)
const subscriptionSaving = ref(false)
const subscriptionForm = reactive({
  device_id: '',
  template_id: '',
  name: '',
  interval_seconds: 30,
  pathFiltersText: '',
})
const deviceOptions = ref([])

const collectorDialogVisible = ref(false)
const collectorSaving = ref(false)
const collectorEditing = ref(null)
const collectorForm = reactive({
  name: '',
  code: '',
  collector_type: 'LOCAL',
  management_address: '',
  remote_write_endpoint: '',
  max_concurrency: 8,
  queue_disk_limit_mb: 2048,
  enabled: true,
})

const publishedTemplates = computed(
  () => templates.value.filter(item => item.status === 'PUBLISHED').length,
)
const supportedProfiles = computed(
  () => profiles.value.filter(item => !['UNKNOWN', 'UNSUPPORTED'].includes(String(item.support_status || '').toUpperCase())),
)
const publishedTemplateOptions = computed(
  () => templates.value.filter(item => item.status === 'PUBLISHED'),
)

function stateTagType(state) {
  return {
    CONNECTED: 'success',
    PUBLISHING: 'warning',
    FAILED: 'danger',
    DISABLED: 'info',
    NO_DATA: 'info',
    STREAMING: 'success',
  }[state] || 'info'
}

function stateLabel(state) {
  return {
    CONNECTED: '已连接',
    PUBLISHING: '下发中',
    FAILED: '失败',
    DISABLED: '停用',
    NO_DATA: '无数据',
    STREAMING: '采集中',
  }[state] || state || '-'
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function loadSubscriptions() {
  const data = await listTelemetrySubscriptions({
    page: subscriptionPage.value,
    page_size: 20,
  })
  subscriptions.value = data || { items: [], total: 0 }
}

async function loadAll() {
  loading.value = true
  errorMessage.value = ''
  const results = await Promise.allSettled([
    loadSubscriptions(),
    listTelemetryTemplates({ page: 1, page_size: 100 }),
    listTelemetryCollectors(),
    listTelemetryProfiles(),
  ])
  if (results[1].status === 'fulfilled') {
    templates.value = results[1].value?.items || []
  }
  if (results[2].status === 'fulfilled') {
    collectors.value = results[2].value?.items || []
  }
  if (results[3].status === 'fulfilled') {
    profiles.value = results[3].value?.items || []
  }
  const failed = results.filter(item => item.status === 'rejected')
  if (failed.length) {
    errorMessage.value = '部分 Telemetry 数据读取失败，请确认采集器与订阅配置已初始化。'
  }
  loading.value = false
}

async function openSubscription(row) {
  detailVisible.value = true
  detailLoading.value = true
  activeSubscription.value = row
  runtime.value = row.runtime || {}
  try {
    const data = await getTelemetrySubscription(row.id)
    activeSubscription.value = data?.subscription || row
    runtime.value = data?.runtime || row.runtime || {}
  } finally {
    detailLoading.value = false
  }
}

function openDeviceValidate() {
  deviceValidateResult.value = null
  Object.assign(deviceValidateForm, {
    device_id: deviceOptions.value[0]?.id || '',
    profile_id: profiles.value[0]?.id || '',
    collector_id: collectors.value[0]?.id || '',
    allowed_sources_text: '',
    enabled: false,
  })
  deviceValidateVisible.value = true
}

async function runDeviceValidate() {
  if (!deviceValidateForm.device_id || !deviceValidateForm.profile_id || !deviceValidateForm.collector_id) {
    ElMessage.warning('请选择设备、协议档案与采集器')
    return
  }
  deviceValidateLoading.value = true
  try {
    const allowedSources = deviceValidateForm.allowed_sources_text
      .split(/[,，\n]/)
      .map((item) => item.trim())
      .filter(Boolean)
    const data = await validateTelemetryDeviceConfig(deviceValidateForm.device_id, {
      profile_id: deviceValidateForm.profile_id,
      collector_id: deviceValidateForm.collector_id,
      allowed_sources: allowedSources,
      enabled: deviceValidateForm.enabled,
    })
    deviceValidateResult.value = data || {}
  } catch (error) {
    deviceValidateResult.value = null
    ElMessage.error(errorText(error, '设备配置预检失败'))
  } finally {
    deviceValidateLoading.value = false
  }
}

async function openEndpoint(row) {
  endpoint.value = null
  endpointVisible.value = true
  try {
    const data = await validateTelemetryCollectorEndpoint(row.id)
    endpoint.value = data || {}
  } catch (error) {
    ElMessage.error(errorText(error, '校验采集器端点失败'))
    endpointVisible.value = false
  }
}

async function openCapacity(row) {
  capacity.value = null
  capacityVisible.value = true
  try {
    const data = await getTelemetryCollectorCapacity(row.id)
    capacity.value = data || {}
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '读取采集器容量失败')
    capacityVisible.value = false
  }
}

function errorText(error, fallback) {
  const data = error?.response?.data
  if (typeof data === 'string' && data) return data
  if (Array.isArray(data) && data.length) return data.join('；')
  if (data?.detail) return data.detail
  return fallback
}

function openTemplateDialog(row = null) {
  templateEditing.value = row?.id || null
  Object.assign(templateForm, {
    profile_id: row?.profile_id || supportedProfiles.value[0]?.id || '',
    template_key: row?.template_key || '',
    version: row?.version || 1,
    default_interval_seconds: row?.default_interval_seconds || 30,
    estimated_series: row?.estimated_series || 0,
    mappingsText: JSON.stringify(row?.metric_mappings || [], null, 2),
  })
  templateDialogVisible.value = true
}

function parseMappings() {
  try {
    const value = JSON.parse(templateForm.mappingsText || '[]')
    if (!Array.isArray(value)) throw new Error('must be an array')
    return value
  } catch {
    throw new Error('指标映射必须是合法的 JSON 数组。')
  }
}

async function saveTemplate() {
  if (!templateEditing.value && !templateForm.profile_id) {
    ElMessage.warning('请选择协议档案')
    return
  }
  if (!templateEditing.value && !templateForm.template_key.trim()) {
    ElMessage.warning('请输入模板键')
    return
  }
  let mappings
  try {
    mappings = parseMappings()
  } catch (error) {
    ElMessage.error(error.message)
    return
  }
  templateSaving.value = true
  try {
    if (templateEditing.value) {
      await updateTelemetryTemplate(templateEditing.value, {
        metric_mappings: mappings,
        estimated_series: templateForm.estimated_series,
        default_interval_seconds: templateForm.default_interval_seconds,
      })
      ElMessage.success('模板草稿已更新')
    } else {
      await createTelemetryTemplate({
        profile_id: templateForm.profile_id,
        template_key: templateForm.template_key.trim(),
        version: templateForm.version,
        metric_mappings: mappings,
        estimated_series: templateForm.estimated_series,
        default_interval_seconds: templateForm.default_interval_seconds,
      })
      ElMessage.success('模板草稿已创建')
    }
    templateDialogVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '保存模板失败'))
  } finally {
    templateSaving.value = false
  }
}

async function publishTemplateRow(row) {
  try {
    await ElMessageBox.confirm(
      `发布模板 ${row.template_key} v${row.version} 后版本将冻结，确定继续？`,
      '发布模板',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await publishTelemetryTemplate(row.id)
    ElMessage.success('模板已发布')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '发布模板失败'))
  }
}

async function loadDeviceOptions() {
  try {
    const data = await listDevices({ page: 1, page_size: 200 })
    deviceOptions.value = data?.items || []
  } catch {
    deviceOptions.value = []
  }
}

async function openSubscriptionDialog() {
  Object.assign(subscriptionForm, {
    device_id: '',
    template_id: '',
    name: '',
    interval_seconds: 30,
    pathFiltersText: '',
  })
  subscriptionDialogVisible.value = true
  await loadDeviceOptions()
}

async function saveSubscription() {
  if (!subscriptionForm.device_id) {
    ElMessage.warning('请选择设备')
    return
  }
  if (!subscriptionForm.template_id) {
    ElMessage.warning('请选择订阅模板')
    return
  }
  if (!subscriptionForm.name.trim()) {
    ElMessage.warning('请输入订阅名称')
    return
  }
  const template = templates.value.find(item => item.id === subscriptionForm.template_id)
  const paths = subscriptionForm.pathFiltersText
    .split(',')
    .map(item => item.trim())
    .filter(Boolean)
  subscriptionSaving.value = true
  try {
    await createTelemetrySubscription({
      device_id: subscriptionForm.device_id,
      name: subscriptionForm.name.trim(),
      template_id: subscriptionForm.template_id,
      template_version: template?.version || 1,
      interval_seconds: subscriptionForm.interval_seconds,
      path_filters: paths,
    })
    ElMessage.success('订阅已创建')
    subscriptionDialogVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '创建订阅失败'))
  } finally {
    subscriptionSaving.value = false
  }
}

async function toggleSubscription(row, enabled) {
  try {
    await (enabled ? enableTelemetrySubscription(row.id) : disableTelemetrySubscription(row.id))
    ElMessage.success(enabled ? '已提交启用任务' : '已提交停用任务')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, enabled ? '启用订阅失败' : '停用订阅失败'))
  }
}

async function removeSubscription(row) {
  try {
    await ElMessageBox.confirm(`删除订阅 ${row.name}？删除会先停用并提交回收任务。`, '删除订阅', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteTelemetrySubscription(row.id)
    ElMessage.success('订阅已删除')
    detailVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '删除订阅失败'))
  }
}

async function runSimulation(row) {
  try {
    await ElMessageBox.confirm(
      `按订阅 ${row.name} 的协议档案模拟推送一次官方 wire frame？模拟会回写订阅运行态，必要时自动启用配置与订阅。`,
      '模拟推送',
      { type: 'info' },
    )
  } catch {
    return
  }
  simulatingId.value = row.id
  try {
    simulateResult.value = await simulateTelemetrySubscription(row.id)
    simulateVisible.value = true
    const series = simulateResult.value?.active_series || 0
    ElMessage.success(`模拟推送完成，解码 ${series} 条序列`)
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '模拟推送失败'))
  } finally {
    simulatingId.value = ''
  }
}

function openCollectorDialog(row = null) {
  collectorEditing.value = row?.id || null
  Object.assign(collectorForm, {
    name: row?.name || '',
    code: row?.code || '',
    collector_type: row?.collector_type || 'LOCAL',
    management_address: row?.management_address || '',
    remote_write_endpoint: row?.remote_write_endpoint || '',
    max_concurrency: row?.max_concurrency || 8,
    queue_disk_limit_mb: row?.queue_disk_limit_mb || 2048,
    enabled: row?.enabled !== false,
  })
  collectorDialogVisible.value = true
}

async function saveCollector() {
  if (!collectorForm.name.trim() || !collectorForm.code.trim()) {
    ElMessage.warning('请填写采集器名称与编码')
    return
  }
  collectorSaving.value = true
  const payload = {
    name: collectorForm.name.trim(),
    code: collectorForm.code.trim(),
    collector_type: collectorForm.collector_type,
    management_address: collectorForm.management_address,
    remote_write_endpoint: collectorForm.remote_write_endpoint,
    max_concurrency: collectorForm.max_concurrency,
    queue_disk_limit_mb: collectorForm.queue_disk_limit_mb,
    enabled: collectorForm.enabled,
  }
  try {
    if (collectorEditing.value) {
      await updateTelemetryCollector(collectorEditing.value, payload)
      ElMessage.success('采集器已更新')
    } else {
      await createTelemetryCollector(payload)
      ElMessage.success('采集器已创建')
    }
    collectorDialogVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '保存采集器失败'))
  } finally {
    collectorSaving.value = false
  }
}

async function removeCollector(row) {
  try {
    await ElMessageBox.confirm(`删除采集器 ${row.name}？`, '删除采集器', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteTelemetryCollector(row.id)
    ElMessage.success('采集器已删除')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '删除采集器失败'))
  }
}

function publishStateType(state) {
  return {
    QUEUED: 'warning',
    RUNNING: 'info',
    SUCCEEDED: 'success',
    FAILED: 'danger',
    CANCELLED: 'info',
  }[state] || 'info'
}

function openPublishDrawer() {
  publishDrawerVisible.value = true
  loadPublishJobs()
}

async function openPublishJob(row) {
  publishJob.value = null
  publishJobVisible.value = true
  try {
    const data = await getTelemetryPublishJob(row.id)
    publishJob.value = data || {}
  } catch (error) {
    ElMessage.error(errorText(error, '读取发布任务详情失败'))
    publishJobVisible.value = false
  }
}

async function loadPublishJobs() {
  publishLoading.value = true
  try {
    const [jobs, status] = await Promise.all([
      listTelemetryPublishJobs({ limit: 50 }),
      getTelemetryReceiverStatus(),
    ])
    publishJobs.value = jobs?.items || []
    receiverStatus.value = status || {}
  } catch (error) {
    ElMessage.error(errorText(error, '读取发布任务失败'))
  } finally {
    publishLoading.value = false
  }
}

function publishResultText(data) {
  return `已处理 ${data?.processed ?? 0} 个任务（成功 ${data?.succeeded ?? 0} / 失败 ${data?.failed ?? 0}）`
}

async function drainPublishJobs() {
  publishing.value = true
  try {
    const data = await drainTelemetryPublishJobs({ limit: 20 })
    ElMessage.success(publishResultText(data))
    await loadPublishJobs()
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '执行发布任务失败'))
  } finally {
    publishing.value = false
  }
}

async function publishCollector(row) {
  try {
    await ElMessageBox.confirm(`发布采集器 ${row.name} 的 Telemetry 配置？`, '发布配置', { type: 'warning' })
  } catch {
    return
  }
  try {
    const data = await publishTelemetryCollector(row.id)
    ElMessage.success(publishResultText(data))
    await loadAll()
    if (publishDrawerVisible.value) await loadPublishJobs()
  } catch (error) {
    ElMessage.error(errorText(error, '发布采集器配置失败'))
  }
}

onMounted(loadAll)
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

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.netops-tab-actions {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 10px;
}

.netops-form-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
  margin-top: 4px;
}

.netops-muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>