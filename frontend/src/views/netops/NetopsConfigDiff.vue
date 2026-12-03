<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><DocumentCopy /></el-icon></span>
          <h2>配置 Diff</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ result.summary?.changed_objects ?? 0 }}</div>
        <div class="stat-label">变更对象</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ result.summary?.added_lines ?? 0 }} / {{ result.summary?.removed_lines ?? 0 }}</div>
        <div class="stat-label">新增 / 删除行</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ result.summary?.high_risk_changes ?? 0 }}</div>
        <div class="stat-label">高风险变更</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ result.compliance?.compliance_rate != null ? `${result.compliance.compliance_rate}%` : '-' }}</div>
        <div class="stat-label">合规率</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">快照对比</span>
          <span class="toolbar-desc">选择同一设备的两份快照，按对象级结构化解析展示配置变化、风险与变更来源。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loadingSnapshots" @click="reloadSnapshots">
            <el-icon><RefreshRight /></el-icon>
            刷新快照
          </el-button>
          <el-button v-if="canManage" @click="openBaselineDialog">
            <el-icon><Files /></el-icon>
            黄金基线
          </el-button>
          <el-button v-if="canManage" :disabled="!canExport" @click="openConfirmDialog">确认差异</el-button>
          <el-button v-if="canManage" :disabled="!canExport" @click="openSourceLinkDialog">关联来源</el-button>
          <el-button @click="openReports">
            <el-icon><DocumentChecked /></el-icon>
            报告审批
          </el-button>
          <el-button
            v-if="canManage"
            type="primary"
            plain
            :disabled="!canExport"
            :loading="reportGenerating"
            @click="generateReport"
          >
            <el-icon><DocumentAdd /></el-icon>
            生成审批报告
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-select
            v-model="deviceId"
            filterable
            clearable
            placeholder="选择设备"
            style="width: 220px"
            @change="onDeviceChange"
          >
            <el-option
              v-for="item in devices"
              :key="item.id"
              :label="`${item.hostname || item.ip_address || item.id}${item.ip_address ? ` · ${item.ip_address}` : ''}`"
              :value="item.id"
            />
          </el-select>
          <el-select v-model="snapshotA" placeholder="快照 A" style="width: 230px" :disabled="!snapshots.length">
            <el-option v-for="item in snapshots" :key="item.id" :label="snapshotLabel(item)" :value="item.id" />
          </el-select>
          <el-icon class="netops-diff-arrow"><Right /></el-icon>
          <el-select v-model="snapshotB" placeholder="快照 B" style="width: 230px" :disabled="!snapshots.length">
            <el-option v-for="item in snapshots" :key="item.id" :label="snapshotLabel(item)" :value="item.id" />
          </el-select>
          <el-select v-model="mode" style="width: 120px">
            <el-option label="归一化" value="normalized" />
            <el-option label="原始文本" value="raw" />
          </el-select>
          <el-button type="primary" :loading="analyzing" :disabled="!snapshotA || !snapshotB || snapshotA === snapshotB" @click="analyze">
            <el-icon><DataAnalysis /></el-icon>
            开始对比
          </el-button>
        </div>
      </div>

      <el-alert
        v-if="result.direction_reversed"
        type="warning"
        :closable="false"
        show-icon
        title="快照 A 的时间晚于快照 B，当前展示的是反向差异。"
        style="margin-bottom: 12px"
      />
      <el-alert
        v-if="result.source_correlation?.out_of_band_suspected"
        type="warning"
        :closable="false"
        show-icon
        :title="result.source_correlation.message"
        style="margin-bottom: 12px"
      />

      <div v-if="result.device" class="netops-diff-meta">
        <span>{{ result.device.hostname || result.device.ip_address }}</span>
        <span>{{ result.device.platform || result.device.vendor || '-' }}</span>
        <span>A：{{ formatTime(result.snapshot_a?.timestamp) }}</span>
        <span>B：{{ formatTime(result.snapshot_b?.timestamp) }}</span>
        <el-tag v-if="result.cache?.hit" size="small" type="info">缓存命中</el-tag>
        <el-tag v-if="result.has_changes" size="small" type="warning">存在变化</el-tag>
        <el-tag v-else size="small" type="success">无变化</el-tag>
      </div>

      <el-tabs v-model="activeTab" class="netops-diff-tabs">
        <el-tab-pane label="对象变更" name="objects">
          <el-table :data="result.objects || []" stripe size="small" max-height="520">
            <el-table-column label="风险" width="86">
              <template #default="{ row }">
                <el-tag size="small" :type="riskTagType(row.risk_level)">{{ riskLabel(row.risk_level) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="object_type" label="对象类型" width="130" />
            <el-table-column prop="object_name" label="对象名称" min-width="180" show-overflow-tooltip />
            <el-table-column label="变化" width="90">
              <template #default="{ row }">{{ changeTypeLabel(row.change_type) }}</template>
            </el-table-column>
            <el-table-column prop="risk_reason" label="风险说明" min-width="220" show-overflow-tooltip />
            <el-table-column label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openObject(row)">查看</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无差异对象" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="统一差异" name="diff">
          <pre v-if="result.unified_diff?.length" class="netops-diff-pre"><code><span
            v-for="(line, index) in result.unified_diff"
            :key="index"
            :class="diffLineClass(line)"
          >{{ line }}
</span></code></pre>
          <el-empty v-else description="暂无差异内容" :image-size="80" />
        </el-tab-pane>

        <el-tab-pane label="风险与合规" name="risks">
          <div class="netops-risk-summary">
            <el-tag v-for="(count, level) in (result.summary?.risk_counts || {})" :key="level" :type="riskTagType(level)" effect="plain">
              {{ riskLabel(level) }} {{ count }}
            </el-tag>
          </div>
          <el-table :data="result.risks || []" stripe size="small" max-height="360">
            <el-table-column label="级别" width="86">
              <template #default="{ row }">
                <el-tag size="small" :type="riskTagType(row.severity)">{{ riskLabel(row.severity) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="object_type" label="对象类型" width="130" />
            <el-table-column prop="object_name" label="对象" min-width="150" show-overflow-tooltip />
            <el-table-column prop="message" label="风险" min-width="260" show-overflow-tooltip />
            <el-table-column label="二次审批" width="100">
              <template #default="{ row }">{{ row.requires_secondary_approval ? '需要' : '否' }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="未命中风险规则" :image-size="80" />
            </template>
          </el-table>

          <div class="netops-section-title netops-section-title--actions">
            <span>合规检查</span>
            <div>
              <el-button v-if="canManage" size="small" @click="openScanDialog">合规扫描</el-button>
              <el-button size="small" @click="openRulesDialog">规则管理</el-button>
            </div>
          </div>
          <el-table :data="result.compliance?.findings || []" stripe size="small" max-height="260">
            <el-table-column prop="name" label="规则" min-width="180" />
            <el-table-column prop="severity" label="级别" width="90" />
            <el-table-column label="结果" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.compliant ? 'success' : 'danger'">{{ row.compliant ? '通过' : '未通过' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="message" label="说明" min-width="220" show-overflow-tooltip />
            <template #empty>
              <el-empty description="暂无启用的合规规则" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="变更来源" name="sources">
          <el-alert type="info" :closable="false" show-icon :title="result.source_correlation?.message || '尚未执行对比'" />
          <el-table :data="result.source_correlation?.correlations || []" stripe size="small" style="margin-top: 12px">
            <el-table-column prop="source_type" label="来源类型" width="150" />
            <el-table-column prop="label" label="来源" min-width="240" show-overflow-tooltip />
            <el-table-column prop="status" label="状态" width="120" />
            <el-table-column prop="actor" label="操作人" width="130" />
            <el-table-column label="时间" width="170">
              <template #default="{ row }">{{ formatTime(row.timestamp) }}</template>
            </el-table-column>
            <template #empty>
              <el-empty description="四小时窗口内未关联到平台操作" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="验证工作流" name="workflows">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <span class="toolbar-desc">按设备记录变更前后快照、预检结果与执行阶段。</span>
            </div>
            <div class="workbench-card-actions">
              <el-button :loading="workflowsLoading" @click="loadWorkflows">刷新</el-button>
              <el-button v-if="canManage" type="primary" :disabled="!deviceId" @click="openWorkflowDialog">新建工作流</el-button>
            </div>
          </div>
          <el-table v-loading="workflowsLoading" :data="workflows" size="small" stripe max-height="480">
            <el-table-column label="设备" min-width="160">
              <template #default="{ row }">{{ deviceLabel(row.device_id) }}</template>
            </el-table-column>
            <el-table-column label="变更工单" width="140">
              <template #default="{ row }">{{ row.change_order_id || '-' }}</template>
            </el-table-column>
            <el-table-column label="阶段" width="110">
              <template #default="{ row }"><el-tag size="small">{{ stageLabel(row.stage) }}</el-tag></template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }"><el-tag size="small" type="info">{{ stageLabel(row.status) }}</el-tag></template>
            </el-table-column>
            <el-table-column label="预演" min-width="190">
              <template #default="{ row }">
                <span v-if="row.dry_run && Object.keys(row.dry_run).length">
                  变更 {{ row.dry_run.changed_objects ?? 0 }} 个对象 · {{ row.dry_run.has_changes ? '有差异' : '无差异' }}
                </span>
                <span v-else class="netops-device-sub">未预演</span>
              </template>
            </el-table-column>
            <el-table-column label="执行人" width="120">
              <template #default="{ row }">{{ row.executed_by || '-' }}</template>
            </el-table-column>
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <template #empty><el-empty description="暂无变更验证工作流" :image-size="80" /></template>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="confirmVisible" title="确认差异" width="520px">
      <el-form label-width="100px">
        <el-form-item label="确认状态">
          <el-select v-model="confirmForm.status" style="width: 100%">
            <el-option label="确认变更" value="confirmed" />
            <el-option label="预期内变更" value="expected" />
            <el-option label="接受风险" value="accepted_risk" />
            <el-option label="误报" value="false_positive" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="confirmForm.note" type="textarea" :rows="3" maxlength="2000" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="confirmVisible = false">取消</el-button>
        <el-button type="primary" :loading="confirmSaving" @click="submitConfirm">提交确认</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="sourceLinkVisible" title="关联变更来源" width="560px">
      <el-form label-width="100px">
        <el-form-item label="来源类型">
          <el-select v-model="sourceLinkForm.source_type" style="width: 100%">
            <el-option label="变更工单" value="change_order" />
            <el-option label="自动化任务" value="automation_task" />
            <el-option label="审计事件" value="audit_event" />
            <el-option label="外部工单" value="external_ticket" />
          </el-select>
        </el-form-item>
        <el-form-item label="来源 ID">
          <el-input v-model="sourceLinkForm.source_id" placeholder="工单号 / 任务 ID / 事件 ID" />
        </el-form-item>
        <el-form-item label="来源说明">
          <el-input v-model="sourceLinkForm.source_label" maxlength="240" placeholder="可选，展示给审计人员" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="sourceLinkVisible = false">取消</el-button>
        <el-button type="primary" :loading="sourceLinkSaving" @click="submitSourceLink">保存关联</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="workflowVisible" title="新建变更验证工作流" width="600px">
      <el-form label-width="110px">
        <el-form-item label="设备">
          <el-input :model-value="deviceLabel(workflowForm.device_id)" disabled />
        </el-form-item>
        <el-form-item label="变更工单">
          <el-input v-model="workflowForm.change_order_id" placeholder="可选，关联变更工单号" />
        </el-form-item>
        <el-form-item label="变更前快照">
          <el-select v-model="workflowForm.before_snapshot_id" clearable filterable style="width: 100%">
            <el-option v-for="item in snapshots" :key="item.id" :label="snapshotLabel(item)" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="期望快照">
          <el-select v-model="workflowForm.expected_snapshot_id" clearable filterable style="width: 100%">
            <el-option v-for="item in snapshots" :key="item.id" :label="snapshotLabel(item)" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="执行阶段">
          <el-select v-model="workflowForm.stage" style="width: 100%">
            <el-option v-for="stage in stageOptions" :key="stage.value" :label="stage.label" :value="stage.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="差异预演">
          <el-switch v-model="workflowForm.dry_run" />
          <span class="netops-device-sub" style="margin-left: 10px">选择前后快照后立即比较一次</span>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="workflowForm.note" type="textarea" :rows="2" maxlength="2000" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="workflowVisible = false">取消</el-button>
        <el-button type="primary" :loading="workflowSaving" @click="submitWorkflow">创建工作流</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="objectVisible" title="对象差异详情" size="62%">
      <template v-if="activeObject">
        <div class="netops-diff-meta">
          <span>{{ activeObject.object_type }} · {{ activeObject.object_name }}</span>
          <el-tag size="small" :type="riskTagType(activeObject.risk_level)">{{ riskLabel(activeObject.risk_level) }}</el-tag>
        </div>
        <el-alert type="info" :closable="false" :title="activeObject.risk_reason" :description="activeObject.potential_impact" show-icon />
        <div class="netops-object-columns">
          <div>
            <div class="netops-section-title">A 配置</div>
            <pre class="netops-object-pre">{{ (activeObject.before_lines || []).join('\n') || '（空）' }}</pre>
          </div>
          <div>
            <div class="netops-section-title">B 配置</div>
            <pre class="netops-object-pre">{{ (activeObject.after_lines || []).join('\n') || '（空）' }}</pre>
          </div>
        </div>
      </template>
    </el-drawer>

    <el-dialog v-model="baselineVisible" title="黄金基线" width="860px">
      <div class="netops-baseline-toolbar">
        <el-input v-model="baselineForm.name" placeholder="基线名称" style="width: 220px" />
        <el-input v-model="baselineForm.description" placeholder="说明（可选）" style="width: 260px" />
        <el-select v-model="baselineForm.snapshot_id" placeholder="选择快照" filterable style="width: 260px">
          <el-option v-for="item in snapshots" :key="item.id" :label="snapshotLabel(item)" :value="item.id" />
        </el-select>
        <el-button type="primary" :loading="baselineSaving" :disabled="!baselineForm.name || !baselineForm.snapshot_id" @click="createBaseline">
          新增基线
        </el-button>
      </div>
      <el-table v-loading="baselineLoading" :data="baselines" stripe size="small" max-height="420">
        <el-table-column prop="name" label="名称" min-width="170" />
        <el-table-column prop="description" label="说明" min-width="200" show-overflow-tooltip />
        <el-table-column label="来源" width="110">
          <template #default="{ row }">{{ row.source_type }}</template>
        </el-table-column>
        <el-table-column prop="snapshot_id" label="快照" min-width="180" show-overflow-tooltip />
        <el-table-column label="启用" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="80" fixed="right">
          <template #default="{ row }">
            <el-button link type="danger" size="small" @click="removeBaseline(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无黄金基线" :image-size="80" />
        </template>
      </el-table>
    </el-dialog>

    <el-dialog v-model="rulesVisible" title="合规规则" width="920px">
      <div v-if="canManage" class="netops-baseline-toolbar">
        <el-input v-model="ruleForm.name" maxlength="160" placeholder="规则名称" style="width: 190px" />
        <el-select v-model="ruleForm.rule_type" style="width: 118px">
          <el-option label="要求存在" value="require" />
          <el-option label="禁止出现" value="forbid" />
        </el-select>
        <el-select v-model="ruleForm.severity" style="width: 108px">
          <el-option v-for="item in ruleSeverityOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-input v-model="ruleForm.pattern" maxlength="2000" placeholder="匹配内容（正则）" style="width: 220px" />
        <el-input-number v-model="ruleForm.minimum_count" :min="1" :max="1000" controls-position="right" style="width: 110px" />
        <el-button
          type="primary"
          :loading="ruleSaving"
          :disabled="!ruleForm.name.trim() || !ruleForm.pattern.trim()"
          @click="saveRule"
        >
          {{ ruleForm.id ? '保存修改' : '新增规则' }}
        </el-button>
        <el-button v-if="ruleForm.id" @click="resetRuleForm">取消编辑</el-button>
      </div>
      <div v-if="canManage" class="netops-baseline-toolbar">
        <el-input v-model="ruleForm.description" maxlength="2000" placeholder="说明（可选）" style="width: 330px" />
        <el-input v-model="ruleForm.remediation" maxlength="2000" placeholder="整改建议（可选）" style="width: 330px" />
      </div>
      <el-table v-loading="rulesLoading" :data="rules" stripe size="small" max-height="420">
        <el-table-column prop="name" label="规则" min-width="170" show-overflow-tooltip />
        <el-table-column label="类型" width="96">
          <template #default="{ row }">{{ row.rule_type === 'forbid' ? '禁止出现' : '要求存在' }}</template>
        </el-table-column>
        <el-table-column label="级别" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="ruleSeverityTag(row.severity)" effect="plain">{{ ruleSeverityLabel(row.severity) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="pattern" label="匹配内容" min-width="200" show-overflow-tooltip />
        <el-table-column prop="minimum_count" label="最少次数" width="88" />
        <el-table-column label="启用" width="76">
          <template #default="{ row }">
            <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="160">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column v-if="canManage" label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="editRule(row)">编辑</el-button>
            <el-button link type="danger" size="small" @click="removeRule(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无合规规则" :image-size="80" />
        </template>
      </el-table>
    </el-dialog>

    <el-dialog v-model="scanVisible" title="合规扫描" width="820px">
      <div class="netops-baseline-toolbar">
        <el-select
          v-model="scanDevices"
          multiple
          filterable
          collapse-tags
          clearable
          placeholder="留空扫描全部设备（最多 500 台）"
          style="width: 380px"
        >
          <el-option v-for="item in devices" :key="item.id" :label="deviceLabel(item.id)" :value="item.id" />
        </el-select>
        <el-button type="primary" :loading="scanLoading" @click="runComplianceScan">开始扫描</el-button>
        <span class="netops-scan-hint">按每台设备最新有效运行配置评估启用中的合规规则。</span>
      </div>
      <div v-if="scanSummary.total != null" class="netops-risk-summary">
        <el-tag effect="plain">设备 {{ scanSummary.total }}</el-tag>
        <el-tag type="success" effect="plain">完成 {{ scanSummary.completed }}</el-tag>
        <el-tag type="info" effect="plain">未扫描 {{ scanSummary.total - scanSummary.completed }}</el-tag>
      </div>
      <el-table v-loading="scanLoading" :data="scanResults" stripe size="small" max-height="420">
        <el-table-column label="设备" min-width="160">
          <template #default="{ row }">{{ row.hostname || deviceLabel(row.device_id) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="scanStatusTag(row.status)">{{ scanStatusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="compliant_count" label="合规项" width="88" />
        <el-table-column prop="noncompliant_count" label="不合规项" width="96" />
        <el-table-column label="合规率" width="92">
          <template #default="{ row }">{{ row.compliance_rate != null ? `${row.compliance_rate}%` : '-' }}</template>
        </el-table-column>
        <el-table-column label="说明" min-width="220" show-overflow-tooltip>
          <template #default="{ row }">
            {{ row.message || (row.findings?.length ? `命中 ${row.findings.length} 条规则明细` : '-') }}
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="尚未执行扫描" :image-size="80" />
        </template>
      </el-table>
    </el-dialog>

    <el-drawer v-model="reportDrawerVisible" title="Diff 报告审批" size="76%">
      <div class="netops-report-toolbar">
        <el-select
          v-model="reportStatusFilter"
          clearable
          placeholder="全部状态"
          style="width: 150px"
          @change="loadReports"
        >
          <el-option label="待审批" value="pending" />
          <el-option label="已通过" value="approved" />
          <el-option label="已驳回" value="rejected" />
        </el-select>
        <el-button :loading="reportLoading" @click="loadReports">
          <el-icon><RefreshRight /></el-icon>
          刷新
        </el-button>
        <div class="netops-report-stats">
          <el-tag type="warning" effect="plain">待审批 {{ reportStats.pending || 0 }}</el-tag>
          <el-tag type="success" effect="plain">已通过 {{ reportStats.approved || 0 }}</el-tag>
          <el-tag type="danger" effect="plain">已驳回 {{ reportStats.rejected || 0 }}</el-tag>
        </div>
        <div class="netops-report-spacer" />
        <el-button
          v-if="canManage"
          type="primary"
          :disabled="!canExport"
          :loading="reportGenerating"
          @click="generateReport"
        >
          <el-icon><DocumentAdd /></el-icon>
          生成当前对比报告
        </el-button>
      </div>

      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="报告需由生成人以外的管理员审批通过后，才可作为变更依据导出；驳回的报告需重新生成。"
        style="margin-bottom: 12px"
      />

      <el-table v-loading="reportLoading" :data="reports" stripe size="small" max-height="560">
        <el-table-column label="生成时间" width="170">
          <template #default="{ row }">{{ formatTime(row.generated_at) }}</template>
        </el-table-column>
        <el-table-column label="设备" min-width="170" show-overflow-tooltip>
          <template #default="{ row }">{{ row.device?.hostname || row.device_id }}</template>
        </el-table-column>
        <el-table-column label="快照 A → B" min-width="250" show-overflow-tooltip>
          <template #default="{ row }">
            {{ formatTime(row.snapshot_a?.timestamp) }} → {{ formatTime(row.snapshot_b?.timestamp) }}
          </template>
        </el-table-column>
        <el-table-column label="变更行" width="110">
          <template #default="{ row }">
            <span class="netops-report-delta">+{{ row.summary?.added_lines ?? 0 }} / -{{ row.summary?.removed_lines ?? 0 }}</span>
          </template>
        </el-table-column>
        <el-table-column label="高风险" width="80">
          <template #default="{ row }">{{ row.high_risk_changes ?? 0 }}</template>
        </el-table-column>
        <el-table-column label="审批状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="approvalTagType(row)">{{ approvalLabel(row) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="generated_by" label="生成人" width="110" show-overflow-tooltip />
        <el-table-column label="审批人" width="110" show-overflow-tooltip>
          <template #default="{ row }">{{ row.approved_by || row.rejected_by || '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="viewReport(row)">查看</el-button>
            <el-button
              v-if="canManage && row.approval_status === 'pending'"
              link
              type="success"
              size="small"
              @click="approveReport(row)"
            >通过</el-button>
            <el-button
              v-if="canManage && row.approval_status === 'pending'"
              link
              type="danger"
              size="small"
              @click="rejectReport(row)"
            >驳回</el-button>
            <el-dropdown
              v-if="row.approval_status === 'approved'"
              trigger="click"
              @command="(format) => exportReportFile(row, format)"
            >
              <el-button link type="primary" size="small">
                导出<el-icon><ArrowDown /></el-icon>
              </el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="markdown">Markdown</el-dropdown-item>
                  <el-dropdown-item command="html">HTML</el-dropdown-item>
                  <el-dropdown-item command="json">JSON</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无 Diff 报告" :image-size="80" />
        </template>
      </el-table>
    </el-drawer>

    <el-dialog v-model="reportDetailVisible" title="Diff 报告详情" width="920px">
      <div v-loading="reportDetailLoading">
        <template v-if="reportDetail">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="报告">{{ reportDetail.id }}</el-descriptions-item>
            <el-descriptions-item label="设备">{{ reportDetail.device?.hostname || reportDetail.device_id }}</el-descriptions-item>
            <el-descriptions-item label="对比模式">{{ reportDetail.mode === 'raw' ? '原始文本' : '归一化' }}</el-descriptions-item>
            <el-descriptions-item label="快照 A">{{ formatTime(reportDetail.snapshot_a?.timestamp) }}</el-descriptions-item>
            <el-descriptions-item label="快照 B">{{ formatTime(reportDetail.snapshot_b?.timestamp) }}</el-descriptions-item>
            <el-descriptions-item label="生成">{{ reportDetail.generated_by || '-' }} · {{ formatTime(reportDetail.generated_at) }}</el-descriptions-item>
            <el-descriptions-item label="审批状态">
              <el-tag size="small" :type="approvalTagType(reportDetail)">{{ approvalLabel(reportDetail) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="审批人">{{ reportDetail.approved_by || reportDetail.rejected_by || '-' }}</el-descriptions-item>
            <el-descriptions-item label="审批时间">{{ formatTime(reportDetail.approved_at || reportDetail.rejected_at) }}</el-descriptions-item>
            <el-descriptions-item v-if="reportDetail.approval_note" label="审批意见" :span="3">{{ reportDetail.approval_note }}</el-descriptions-item>
            <el-descriptions-item v-if="reportDetail.rejected_reason" label="驳回原因" :span="3">{{ reportDetail.rejected_reason }}</el-descriptions-item>
          </el-descriptions>

          <el-alert
            v-if="!reportDetail.change_basis_eligible"
            type="warning"
            :closable="false"
            show-icon
            title="该报告尚未审批通过或已过期，不能作为变更依据。"
            style="margin-top: 12px"
          />

          <div class="netops-risk-summary" style="margin-top: 16px">
            <el-tag type="info" effect="plain">变更对象 {{ reportDetail.summary?.changed_objects ?? 0 }}</el-tag>
            <el-tag type="success" effect="plain">新增 {{ reportDetail.summary?.added_lines ?? 0 }}</el-tag>
            <el-tag type="danger" effect="plain">删除 {{ reportDetail.summary?.removed_lines ?? 0 }}</el-tag>
            <el-tag type="warning" effect="plain">高风险 {{ reportDetail.high_risk_changes ?? 0 }}</el-tag>
            <el-tag effect="plain">合规率 {{ reportDetail.compliance?.compliance_rate ?? '-' }}%</el-tag>
          </div>

          <el-table :data="reportDetail.analysis?.objects || []" stripe size="small" max-height="260">
            <el-table-column label="风险" width="86">
              <template #default="{ row }">
                <el-tag size="small" :type="riskTagType(row.risk_level)">{{ riskLabel(row.risk_level) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="object_type" label="对象类型" width="130" />
            <el-table-column prop="object_name" label="对象名称" min-width="180" show-overflow-tooltip />
            <el-table-column label="变化" width="90">
              <template #default="{ row }">{{ changeTypeLabel(row.change_type) }}</template>
            </el-table-column>
            <el-table-column prop="risk_reason" label="风险说明" min-width="220" show-overflow-tooltip />
            <template #empty>
              <el-empty description="暂无差异对象" :image-size="80" />
            </template>
          </el-table>

          <div class="netops-section-title">统一差异</div>
          <pre v-if="reportDetail.analysis?.unified_diff?.length" class="netops-diff-pre"><code><span
            v-for="(line, index) in reportDetail.analysis.unified_diff"
            :key="index"
            :class="diffLineClass(line)"
          >{{ line }}
</span></code></pre>
          <el-empty v-else description="暂无差异内容" :image-size="80" />
        </template>
      </div>
      <template #footer>
        <el-button @click="reportDetailVisible = false">关闭</el-button>
        <el-button
          v-if="canManage && reportDetail?.approval_status === 'pending'"
          type="success"
          @click="approveReport(reportDetail)"
        >通过</el-button>
        <el-button
          v-if="canManage && reportDetail?.approval_status === 'pending'"
          type="danger"
          @click="rejectReport(reportDetail)"
        >驳回</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ArrowDown,
  DataAnalysis,
  DocumentAdd,
  DocumentChecked,
  DocumentCopy,
  Files,
  RefreshRight,
  Right,
} from '@element-plus/icons-vue'
import {
  analyzeConfigDiff,
  approveConfigDiffReport,
  confirmConfigDiff,
  createConfigComplianceRule,
  createConfigDiffWorkflow,
  createGoldenBaseline,
  deleteConfigComplianceRule,
  deleteGoldenBaseline,
  exportConfigDiffReport,
  generateConfigDiffReport,
  getConfigDiffReport,
  listConfigComplianceRules,
  listConfigDiffReports,
  listConfigDiffWorkflows,
  listGoldenBaselines,
  linkConfigDiffSource,
  listSnapshots,
  rejectConfigDiffReport,
  scanConfigCompliance,
  updateConfigComplianceRule,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.config.manage'))

const devices = ref([])
const snapshots = ref([])
const baselines = ref([])
const deviceId = ref('')
const snapshotA = ref('')
const snapshotB = ref('')
const mode = ref('normalized')
const result = ref({})
const activeTab = ref('objects')
const loadingSnapshots = ref(false)
const analyzing = ref(false)

const reportDrawerVisible = ref(false)
const reportLoading = ref(false)
const reportGenerating = ref(false)
const reportStatusFilter = ref('')
const reportStats = ref({})
const reports = ref([])
const reportDetailVisible = ref(false)
const reportDetailLoading = ref(false)
const reportDetail = ref(null)

const objectVisible = ref(false)
const activeObject = ref(null)

const baselineVisible = ref(false)
const baselineLoading = ref(false)
const baselineSaving = ref(false)
const baselineForm = ref({ name: '', description: '', snapshot_id: '' })

const scanVisible = ref(false)
const scanLoading = ref(false)
const scanDevices = ref([])
const scanResults = ref([])
const scanSummary = ref({})

const rulesVisible = ref(false)
const rulesLoading = ref(false)
const ruleSaving = ref(false)
const rules = ref([])
const ruleForm = ref(emptyRuleForm())

const ruleSeverityOptions = [
  { value: 'critical', label: '严重' },
  { value: 'high', label: '高' },
  { value: 'medium', label: '中' },
  { value: 'low', label: '低' },
  { value: 'info', label: '提示' },
]

function emptyRuleForm() {
  return {
    id: '',
    name: '',
    pattern: '',
    rule_type: 'require',
    severity: 'medium',
    minimum_count: 1,
    description: '',
    remediation: '',
    scope: {},
    enabled: true,
  }
}

const canExport = computed(() => Boolean(result.value.device && result.value.snapshot_a && result.value.snapshot_b))

const confirmVisible = ref(false)
const confirmSaving = ref(false)
const confirmForm = ref({ status: 'confirmed', note: '' })

const sourceLinkVisible = ref(false)
const sourceLinkSaving = ref(false)
const sourceLinkForm = ref({ source_type: 'external_ticket', source_id: '', source_label: '' })

const workflowVisible = ref(false)
const workflowSaving = ref(false)
const workflows = ref([])
const workflowsLoading = ref(false)
const workflowForm = ref({
  device_id: '',
  change_order_id: '',
  before_snapshot_id: '',
  expected_snapshot_id: '',
  after_snapshot_id: '',
  stage: 'precheck',
  dry_run: true,
  note: '',
})

const stageOptions = [
  { value: 'precheck', label: '预检' },
  { value: 'dry_run', label: '差异预演' },
  { value: 'approval', label: '审批' },
  { value: 'executing', label: '执行中' },
  { value: 'postcheck', label: '执行后检查' },
  { value: 'rollback', label: '回滚' },
  { value: 'closed', label: '已关闭' },
]

const RISK_LABELS = { critical: '严重', high: '高', medium: '中', low: '低', info: '提示', none: '无' }
const CHANGE_LABELS = { added: '新增', deleted: '删除', modified: '修改' }

function riskLabel(value) {
  return RISK_LABELS[value] || value || '提示'
}

const SCAN_STATUS_LABELS = { completed: '完成', no_valid_snapshot: '无有效快照', error: '失败' }

function scanStatusLabel(value) {
  return SCAN_STATUS_LABELS[value] || value || '-'
}

function scanStatusTag(value) {
  return { completed: 'success', no_valid_snapshot: 'info', error: 'danger' }[value] || 'info'
}

function ruleSeverityLabel(value) {
  return ruleSeverityOptions.find(item => item.value === value)?.label || value || '-'
}

function ruleSeverityTag(value) {
  return { critical: 'danger', high: 'danger', medium: 'warning', low: 'info', info: 'info' }[value] || 'info'
}

function riskTagType(value) {
  return { critical: 'danger', high: 'danger', medium: 'warning', low: 'info', info: 'info' }[value] || 'info'
}

function changeTypeLabel(value) {
  return CHANGE_LABELS[value] || value || '-'
}

function approvalLabel(row) {
  if (row?.expired && row?.approval_status === 'approved') return '已过期'
  return { pending: '待审批', approved: '已通过', rejected: '已驳回' }[row?.approval_status] || '待审批'
}

function approvalTagType(row) {
  if (row?.expired && row?.approval_status === 'approved') return 'info'
  return { pending: 'warning', approved: 'success', rejected: 'danger' }[row?.approval_status] || 'info'
}

function formatTime(value) {
  if (!value) return '-'
  const text = String(value)
  return text.replace('T', ' ').replace(/\.\d+/, '').replace(/(Z|[+-]\d{2}:?\d{2})$/, '')
}

function snapshotLabel(item) {
  return `${formatTime(item.timestamp)} · ${item.config_type || 'running'} · ${item.trigger || 'manual'}`
}

function diffLineClass(line) {
  if (line.startsWith('+++') || line.startsWith('---')) return 'is-header'
  if (line.startsWith('@@')) return 'is-hunk'
  if (line.startsWith('+')) return 'is-add'
  if (line.startsWith('-')) return 'is-remove'
  return ''
}

async function loadDevices() {
  // 只依赖快照接口：仅有配置查看权限的用户也能使用 Diff。
  const data = await listSnapshots({ page: 1, page_size: 200 })
  const map = new Map()
  for (const item of data?.items || []) {
    if (item.device_id && !map.has(item.device_id)) {
      map.set(item.device_id, {
        id: item.device_id,
        hostname: item.hostname || '',
        ip_address: item.ip_address || '',
      })
    }
  }
  devices.value = [...map.values()]
  if (!deviceId.value && devices.value.length) {
    deviceId.value = devices.value[0].id
    await reloadSnapshots()
  }
}

async function reloadSnapshots() {
  if (!deviceId.value) {
    snapshots.value = []
    return
  }
  loadingSnapshots.value = true
  try {
    const data = await listSnapshots({ device_id: deviceId.value, page: 1, page_size: 100 })
    snapshots.value = data?.items || []
    const ids = new Set(snapshots.value.map((item) => item.id))
    if (!ids.has(snapshotA.value)) snapshotA.value = snapshots.value[0]?.id || ''
    if (!ids.has(snapshotB.value) || snapshotB.value === snapshotA.value) {
      snapshotB.value = snapshots.value[1]?.id || snapshots.value[0]?.id || ''
    }
  } finally {
    loadingSnapshots.value = false
  }
}

async function onDeviceChange() {
  result.value = {}
  activeTab.value = 'objects'
  snapshotA.value = ''
  snapshotB.value = ''
  await reloadSnapshots()
}

async function analyze() {
  if (!deviceId.value || !snapshotA.value || !snapshotB.value) return
  analyzing.value = true
  try {
    result.value = await analyzeConfigDiff({
      device_id: deviceId.value,
      snapshot_a_id: snapshotA.value,
      snapshot_b_id: snapshotB.value,
      mode: mode.value,
    })
    ElMessage.success('差异分析完成')
  } finally {
    analyzing.value = false
  }
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

function openReports() {
  reportDrawerVisible.value = true
  loadReports()
}

async function loadReports() {
  reportLoading.value = true
  try {
    const data = await listConfigDiffReports({
      page: 1,
      page_size: 100,
      approval_status: reportStatusFilter.value || undefined,
    })
    reports.value = data?.items || []
    reportStats.value = data?.stats || {}
  } finally {
    reportLoading.value = false
  }
}

async function generateReport() {
  if (!canExport.value) return
  reportGenerating.value = true
  try {
    await generateConfigDiffReport({
      device_id: deviceId.value,
      snapshot_a_id: snapshotA.value,
      snapshot_b_id: snapshotB.value,
      mode: mode.value,
    })
    ElMessage.success('报告已生成，等待审批')
    reportDrawerVisible.value = true
    reportStatusFilter.value = 'pending'
    await loadReports()
  } finally {
    reportGenerating.value = false
  }
}

async function viewReport(row) {
  reportDetail.value = null
  reportDetailVisible.value = true
  reportDetailLoading.value = true
  try {
    reportDetail.value = await getConfigDiffReport(row.id)
  } finally {
    reportDetailLoading.value = false
  }
}

async function refreshAfterDecision(row) {
  await loadReports()
  if (reportDetailVisible.value && reportDetail.value?.id === row.id) {
    await viewReport(row)
  }
}

async function approveReport(row) {
  let note = ''
  try {
    const { value } = await ElMessageBox.prompt('审批意见（可选）', '通过报告', {
      confirmButtonText: '通过',
      cancelButtonText: '取消',
      inputPlaceholder: '审批意见（可选）',
    })
    note = value || ''
  } catch {
    return
  }
  await approveConfigDiffReport(row.id, { note })
  ElMessage.success('报告已通过')
  await refreshAfterDecision(row)
}

async function rejectReport(row) {
  let reason = ''
  try {
    const { value } = await ElMessageBox.prompt('请填写驳回原因', '驳回报告', {
      confirmButtonText: '驳回',
      cancelButtonText: '取消',
      inputPlaceholder: '驳回原因（必填）',
      inputValidator: (value) => Boolean(String(value || '').trim()) || '驳回原因不能为空',
    })
    reason = String(value || '').trim()
  } catch {
    return
  }
  await rejectConfigDiffReport(row.id, { reason })
  ElMessage.success('报告已驳回')
  await refreshAfterDecision(row)
}

async function exportReportFile(row, format) {
  if (row.approval_status !== 'approved') return
  const blob = await exportConfigDiffReport(row.id, { fmt: format })
  const suffix = format === 'markdown' ? 'md' : format
  downloadBlob(blob, `${row.id}.${suffix}`)
  ElMessage.success('报告已导出')
}

function openObject(row) {
  activeObject.value = row
  objectVisible.value = true
}

async function loadBaselines() {
  baselineLoading.value = true
  try {
    const data = await listGoldenBaselines()
    baselines.value = data?.items || []
  } finally {
    baselineLoading.value = false
  }
}

function openBaselineDialog() {
  baselineForm.value = {
    name: '',
    description: '',
    snapshot_id: snapshotB.value || snapshotA.value || '',
  }
  baselineVisible.value = true
  loadBaselines()
}

async function createBaseline() {
  baselineSaving.value = true
  try {
    await createGoldenBaseline({
      ...baselineForm.value,
      source_type: 'snapshot',
    })
    ElMessage.success('黄金基线已创建')
    baselineForm.value = { name: '', description: '', snapshot_id: '' }
    await loadBaselines()
  } finally {
    baselineSaving.value = false
  }
}

async function removeBaseline(row) {
  await ElMessageBox.confirm(`确认删除黄金基线「${row.name}」？`, '删除基线', { type: 'warning' })
  await deleteGoldenBaseline(row.id)
  ElMessage.success('黄金基线已删除')
  await loadBaselines()
}

async function loadRules() {
  rulesLoading.value = true
  try {
    const data = await listConfigComplianceRules()
    rules.value = data?.items || []
  } finally {
    rulesLoading.value = false
  }
}

function openScanDialog() {
  scanVisible.value = true
  scanDevices.value = deviceId.value ? [deviceId.value] : []
  scanResults.value = []
  scanSummary.value = {}
}

async function runComplianceScan() {
  if (scanLoading.value) return
  scanLoading.value = true
  try {
    const data = await scanConfigCompliance({ device_ids: scanDevices.value })
    scanResults.value = data?.items || []
    scanSummary.value = { total: data?.total ?? 0, completed: data?.completed ?? 0 }
    ElMessage.success(`合规扫描完成：${scanSummary.value.completed} / ${scanSummary.value.total} 台`)
  } catch {
    // 请求拦截器已统一提示错误原因。
  } finally {
    scanLoading.value = false
  }
}

function openRulesDialog() {
  resetRuleForm()
  rulesVisible.value = true
  loadRules()
}

function resetRuleForm() {
  ruleForm.value = emptyRuleForm()
}

function editRule(row) {
  ruleForm.value = {
    id: row.id,
    name: row.name || '',
    pattern: row.pattern || '',
    rule_type: row.rule_type || 'require',
    severity: row.severity || 'medium',
    minimum_count: row.minimum_count || 1,
    description: row.description || '',
    remediation: row.remediation || '',
    scope: row.scope || {},
    enabled: row.enabled !== false,
  }
}

async function saveRule() {
  if (!canManage.value || ruleSaving.value) return
  ruleSaving.value = true
  try {
    const payload = {
      name: ruleForm.value.name.trim(),
      pattern: ruleForm.value.pattern,
      rule_type: ruleForm.value.rule_type,
      severity: ruleForm.value.severity,
      minimum_count: ruleForm.value.minimum_count,
      description: ruleForm.value.description,
      remediation: ruleForm.value.remediation,
      scope: ruleForm.value.scope || {},
      enabled: ruleForm.value.enabled,
    }
    if (ruleForm.value.id) {
      await updateConfigComplianceRule(ruleForm.value.id, payload)
      ElMessage.success('合规规则已更新')
    } else {
      await createConfigComplianceRule(payload)
      ElMessage.success('合规规则已创建')
    }
    resetRuleForm()
    await loadRules()
  } finally {
    ruleSaving.value = false
  }
}

async function removeRule(row) {
  await ElMessageBox.confirm(`确认删除合规规则「${row.name}」？`, '删除规则', { type: 'warning' })
  await deleteConfigComplianceRule(row.id)
  ElMessage.success('合规规则已删除')
  if (ruleForm.value.id === row.id) resetRuleForm()
  await loadRules()
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail
    || error?.response?.data?.message
    || error?.message
    || fallback
}

function stageLabel(value) {
  return stageOptions.find(item => item.value === value)?.label || value || '-'
}

function deviceLabel(id) {
  const item = devices.value.find(device => device.id === id)
  return item ? (item.hostname || item.ip_address || item.id) : (id || '-')
}

function currentPair() {
  const device = result.value.device || {}
  const a = result.value.snapshot_a || {}
  const b = result.value.snapshot_b || {}
  return {
    device_id: device.id || deviceId.value || '',
    snapshot_a_id: a.id || snapshotA.value || '',
    snapshot_b_id: b.id || snapshotB.value || '',
  }
}

function openConfirmDialog() {
  const pair = currentPair()
  if (!pair.device_id || !pair.snapshot_a_id || !pair.snapshot_b_id) {
    ElMessage.warning('请先完成一次快照对比')
    return
  }
  confirmForm.value = { status: 'confirmed', note: '' }
  confirmVisible.value = true
}

async function submitConfirm() {
  const pair = currentPair()
  confirmSaving.value = true
  try {
    await confirmConfigDiff({ ...pair, ...confirmForm.value })
    ElMessage.success('差异确认已记录')
    confirmVisible.value = false
  } catch (error) {
    ElMessage.error(errorMessage(error, '差异确认失败'))
  } finally {
    confirmSaving.value = false
  }
}

function openSourceLinkDialog() {
  const pair = currentPair()
  if (!pair.device_id || !pair.snapshot_a_id || !pair.snapshot_b_id) {
    ElMessage.warning('请先完成一次快照对比')
    return
  }
  sourceLinkForm.value = { source_type: 'external_ticket', source_id: '', source_label: '' }
  sourceLinkVisible.value = true
}

async function submitSourceLink() {
  if (!sourceLinkForm.value.source_id.trim()) {
    ElMessage.warning('请填写来源 ID')
    return
  }
  const pair = currentPair()
  sourceLinkSaving.value = true
  try {
    await linkConfigDiffSource({ ...pair, ...sourceLinkForm.value, source_id: sourceLinkForm.value.source_id.trim() })
    ElMessage.success('变更来源已关联，后续对比会重新计算')
    sourceLinkVisible.value = false
    await analyze()
  } catch (error) {
    ElMessage.error(errorMessage(error, '关联变更来源失败'))
  } finally {
    sourceLinkSaving.value = false
  }
}

function openWorkflowDialog() {
  const pair = currentPair()
  workflowForm.value = {
    device_id: pair.device_id || deviceId.value || '',
    change_order_id: '',
    before_snapshot_id: pair.snapshot_a_id || '',
    expected_snapshot_id: pair.snapshot_b_id || '',
    after_snapshot_id: '',
    stage: 'precheck',
    dry_run: true,
    note: '',
  }
  workflowVisible.value = true
}

async function submitWorkflow() {
  if (!workflowForm.value.device_id) {
    ElMessage.warning('请先选择设备')
    return
  }
  workflowSaving.value = true
  try {
    const data = await createConfigDiffWorkflow(workflowForm.value)
    const changed = data?.dry_run?.changed_objects
    ElMessage.success(changed == null ? '变更验证工作流已创建' : `工作流已创建，预演变更 ${changed} 个对象`)
    workflowVisible.value = false
    await loadWorkflows()
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建工作流失败'))
  } finally {
    workflowSaving.value = false
  }
}

async function loadWorkflows() {
  workflowsLoading.value = true
  try {
    const params = {}
    if (deviceId.value) params.device_id = deviceId.value
    const data = await listConfigDiffWorkflows(params)
    workflows.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载变更验证工作流失败'))
  } finally {
    workflowsLoading.value = false
  }
}

watch(activeTab, (tab) => {
  if (tab === 'workflows') loadWorkflows()
})

onMounted(loadDevices)
</script>

<style scoped>
.netops-diff-arrow {
  color: var(--el-text-color-placeholder);
}

.netops-diff-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.netops-diff-tabs {
  margin-top: 4px;
}

.netops-diff-pre {
  max-height: 520px;
  margin: 0;
  padding: 14px 16px;
  overflow: auto;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  background: var(--el-fill-color-lighter);
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
  line-height: 1.65;
}

.netops-diff-pre code {
  display: block;
  white-space: pre;
}

.netops-diff-pre .is-add {
  color: var(--el-color-success);
}

.netops-diff-pre .is-remove {
  color: var(--el-color-danger);
}

.netops-diff-pre .is-hunk {
  color: var(--el-color-primary);
}

.netops-diff-pre .is-header {
  color: var(--el-text-color-secondary);
}

.netops-risk-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.netops-section-title {
  margin: 18px 0 10px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-section-title--actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.netops-scan-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-object-columns {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  margin-top: 16px;
}

.netops-object-pre {
  max-height: 460px;
  margin: 0;
  padding: 12px 14px;
  overflow: auto;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  background: var(--el-fill-color-lighter);
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
  white-space: pre-wrap;
}

.netops-baseline-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 14px;
}

.netops-report-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}

.netops-report-spacer {
  flex: 1;
}

.netops-report-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.netops-report-delta {
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
}

@media (max-width: 960px) {
  .netops-object-columns {
    grid-template-columns: 1fr;
  }
}
</style>