<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Connection /></el-icon></span>
          <h2>SNMP 采集</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ plans.length }}</div>
        <div class="stat-label">采集计划</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ enabledPlans }}</div>
        <div class="stat-label">启用中</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ modules.length }}</div>
        <div class="stat-label">采集模块</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--danger">
        <div class="stat-value">{{ enabledModules }}</div>
        <div class="stat-label">已启用模块</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">SNMP 采集配置</span>
          <span class="toolbar-desc">采集计划保存前会校验模块、变体与采集周期；预览按当前在线设备计算调度覆盖范围。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="loadAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button @click="openCatalog">
            <el-icon><Collection /></el-icon>
            内置目录
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openPlanDialog()">
            <el-icon><Plus /></el-icon>
            新建计划
          </el-button>
          <el-button v-if="canManage" @click="openModuleDialog()">
            <el-icon><Plus /></el-icon>
            新建模块
          </el-button>
          <el-button v-if="canManage && activeTab === 'variants'" type="primary" @click="openVariantDialog()">
            <el-icon><Plus /></el-icon>
            新建变体
          </el-button>
          <el-button v-if="canManage && activeTab === 'collectors'" type="primary" @click="openCollectorDialog()">
            <el-icon><Plus /></el-icon>
            新建采集器
          </el-button>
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
        <el-tab-pane label="采集计划" name="plans">
          <el-table v-loading="loading" :data="plans" stripe>
            <el-table-column label="计划" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ row.description || '未填写说明' }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="cli_platform" label="平台" width="140" />
            <el-table-column label="模块数" width="90">
              <template #default="{ row }">{{ row.module_count || 0 }}</template>
            </el-table-column>
            <el-table-column label="启用" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '是' : '否' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="基线" width="90">
              <template #default="{ row }">
                <el-tag v-if="row.is_canonical" size="small" type="warning">基线</el-tag>
                <span v-else class="netops-muted">-</span>
              </template>
            </el-table-column>
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="300" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openPreview(row)">预览</el-button>
                <el-button link type="primary" size="small" @click="openCompileTest(row)">编译自检</el-button>
                <template v-if="canManage">
                  <el-button link type="primary" size="small" @click="openPlanDialog(row)">编辑</el-button>
                  <el-button
                    link
                    type="danger"
                    size="small"
                    :disabled="row.is_canonical"
                    @click="removePlan(row)"
                  >删除</el-button>
                </template>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 SNMP 采集计划" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="采集模块" name="modules">
          <el-table v-loading="loading" :data="modules" stripe>
            <el-table-column prop="module_key" label="模块键" min-width="190" />
            <el-table-column prop="display_name" label="名称" min-width="180" />
            <el-table-column prop="vendor" label="厂商" width="110" />
            <el-table-column prop="cli_platform" label="平台" width="130" />
            <el-table-column prop="metric_group" label="指标组" width="130" />
            <el-table-column label="启用" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '是' : '否' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="内置" width="80">
              <template #default="{ row }">{{ row.built_in ? '是' : '否' }}</template>
            </el-table-column>
            <el-table-column label="操作" width="290" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="validateModule(row)">校验</el-button>
                <template v-if="canManage">
                  <el-button link type="primary" size="small" @click="testModule(row)">测试</el-button>
                  <el-button link type="success" size="small" @click="publishModule(row)">发布</el-button>
                  <el-button link type="primary" size="small" @click="openModuleDialog(row)">编辑</el-button>
                  <el-button
                    link
                    type="danger"
                    size="small"
                    :disabled="row.built_in"
                    @click="removeModule(row)"
                  >删除</el-button>
                </template>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无采集模块" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="采集变体" name="variants">
          <el-table v-loading="loading" :data="variants" stripe>
            <el-table-column prop="variant_key" label="变体键" min-width="170" />
            <el-table-column prop="display_name" label="名称" min-width="160" />
            <el-table-column label="所属模块" width="180">
              <template #default="{ row }">{{ moduleLabel(row.module_id) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="variantStatusType(row.status)">{{ row.status || 'DRAFT' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="启用" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '是' : '否' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="机型 / 平台" min-width="200">
              <template #default="{ row }">
                <span>{{ (row.supported_models || []).join(', ') || '不限机型' }}</span>
                <span v-if="(row.supported_platforms || []).length" class="netops-device-sub">
                  {{ (row.supported_platforms || []).join(', ') }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="230" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="testVariant(row)">测试</el-button>
                <el-button link type="success" size="small" @click="publishVariant(row)">发布</el-button>
                <el-button link type="primary" size="small" @click="openVariantDialog(row)">编辑</el-button>
                <el-button link type="danger" size="small" @click="removeVariant(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无采集变体" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="采集器" name="collectors">
          <el-table v-loading="loading" :data="collectors" stripe>
            <el-table-column label="采集器" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ row.code }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="collector_type" label="类型" width="110" />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'CONNECTED' ? 'success' : 'info'">
                  {{ row.status || 'UNKNOWN' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="启用" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '是' : '否' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="配置版本" width="170">
              <template #default="{ row }">
                <span v-if="row.last_config_version">v{{ row.last_config_version }}</span>
                <span v-else class="netops-muted">未编译</span>
                <el-tag v-if="row.last_config_status" size="small" style="margin-left: 6px"
                  :type="configStatusType(row.last_config_status)">
                  {{ row.last_config_status }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="并发上限" width="100">
              <template #default="{ row }">{{ row.max_concurrency ?? '-' }}</template>
            </el-table-column>
            <el-table-column label="操作" width="270" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="validateCollectorConfig(row)">配置校验</el-button>
                <el-button link type="primary" size="small" @click="openConfigDialog(row)">配置</el-button>
                <template v-if="canManage">
                  <el-button link type="primary" size="small" @click="openCollectorDialog(row)">编辑</el-button>
                  <el-button link type="danger" size="small" @click="removeCollector(row)">删除</el-button>
                </template>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无 SNMP 采集器" :image-size="80" />
            </template>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="指标模板" name="metric-profiles" lazy>
          <NetopsMetricProfiles />
        </el-tab-pane>

        <el-tab-pane label="MIB 资源库" name="mibs" lazy>
          <NetopsMibRepository />
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog
      v-model="planDialogVisible"
      :title="planEditing ? '编辑 SNMP 采集计划' : '新建 SNMP 采集计划'"
      width="960px"
    >
      <el-form label-width="100px">
        <el-form-item label="名称" required>
          <el-input v-model="planForm.name" maxlength="160" />
        </el-form-item>
        <el-form-item label="平台">
          <el-input v-model="planForm.cli_platform" placeholder="例如 huawei_vrp、cisco_iosxe，留空表示通用" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="planForm.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="planForm.enabled" />
        </el-form-item>
        <el-form-item label="采集模块">
          <div class="netops-plan-modules">
            <div v-for="(entry, index) in planForm.modules" :key="index" class="netops-plan-module-row">
              <el-select v-model="entry.module" placeholder="模块" filterable style="width: 210px" @change="onPlanModuleChange(entry)">
                <el-option
                  v-for="module in enabledModulesList"
                  :key="module.module_key"
                  :label="`${module.module_key} · ${module.display_name}`"
                  :value="module.module_key"
                />
              </el-select>
              <el-select v-model="entry.variant" placeholder="变体（可选）" clearable filterable style="width: 190px">
                <el-option
                  v-for="variant in variantsFor(entry.module)"
                  :key="variant.variant_key"
                  :label="`${variant.variant_key} · ${variant.status || 'DRAFT'}`"
                  :value="variant.variant_key"
                />
              </el-select>
              <el-input v-model="entry.vendor" placeholder="厂商筛选" style="width: 130px" />
              <el-input v-model="entry.platform" placeholder="平台筛选" style="width: 140px" />
              <el-input-number v-model="entry.interval" :min="5" controls-position="right" style="width: 120px" />
              <el-input-number v-model="entry.scrape_timeout" :min="1" controls-position="right" style="width: 120px" />
              <el-switch v-model="entry.enabled" />
              <el-button link type="danger" :disabled="planForm.modules.length === 1" @click="removePlanModule(index)">移除</el-button>
            </div>
            <el-button size="small" @click="addPlanModule">添加模块</el-button>
            <div class="netops-form-hint">两个数字依次为采集间隔与超时（秒），超时必须小于间隔；筛选条件留空表示不限制。</div>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="planDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="planSaving" @click="savePlan">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="moduleDialogVisible"
      :title="moduleEditing ? '编辑 SNMP 采集模块' : '新建 SNMP 采集模块'"
      width="640px"
    >
      <el-form label-width="110px">
        <el-form-item label="模块键" required>
          <el-input v-model="moduleForm.module_key" :disabled="Boolean(moduleEditing)" maxlength="160" />
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="moduleForm.display_name" maxlength="200" />
        </el-form-item>
        <el-form-item label="厂商">
          <el-input v-model="moduleForm.vendor" />
        </el-form-item>
        <el-form-item label="平台">
          <el-input v-model="moduleForm.cli_platform" />
        </el-form-item>
        <el-form-item label="功能域">
          <el-input v-model="moduleForm.feature_domain" />
        </el-form-item>
        <el-form-item label="指标组">
          <el-input v-model="moduleForm.metric_group" />
        </el-form-item>
        <el-form-item label="WALK 指纹">
          <el-input v-model="moduleForm.walk_fingerprint" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="moduleForm.description" type="textarea" :rows="3" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="moduleForm.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="moduleDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="moduleSaving" @click="saveModule">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="variantDialogVisible"
      :title="variantEditing ? '编辑 SNMP 采集变体' : '新建 SNMP 采集变体'"
      width="680px"
    >
      <el-form label-width="120px">
        <el-form-item label="所属模块" required>
          <el-select v-model="variantForm.module_id" filterable placeholder="选择采集模块" style="width: 100%">
            <el-option
              v-for="module in modules"
              :key="module.id"
              :label="`${module.module_key} · ${module.display_name}`"
              :value="module.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="变体键" required>
          <el-input v-model="variantForm.variant_key" :disabled="Boolean(variantEditing)" maxlength="160" />
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="variantForm.display_name" maxlength="200" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="variantForm.status" style="width: 100%">
            <el-option label="草稿（DRAFT）" value="DRAFT" />
            <el-option label="已验证（TESTED）" value="TESTED" />
            <el-option label="已发布（PUBLISHED）" value="PUBLISHED" />
          </el-select>
        </el-form-item>
        <el-form-item label="支持机型">
          <el-input v-model="variantForm.supported_models" placeholder="逗号分隔，留空表示不限机型" />
        </el-form-item>
        <el-form-item label="支持平台">
          <el-input v-model="variantForm.supported_platforms" placeholder="逗号分隔，例如 huawei_vrp, cisco_iosxe" />
        </el-form-item>
        <el-form-item label="最大重复次数">
          <el-input-number v-model="variantForm.max_repetitions" :min="1" controls-position="right" />
        </el-form-item>
        <el-form-item label="重试次数">
          <el-input-number v-model="variantForm.retries" :min="0" controls-position="right" />
        </el-form-item>
        <el-form-item label="请求超时 ms">
          <el-input-number v-model="variantForm.request_timeout_ms" :min="100" :step="100" controls-position="right" />
        </el-form-item>
        <el-form-item label="采集超时 ms">
          <el-input-number v-model="variantForm.scrape_timeout_ms" :min="100" :step="100" controls-position="right" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="variantForm.enabled" />
        </el-form-item>
        <div class="netops-form-hint">
          采集计划只编译 TESTED / PUBLISHED 状态的变体；变体键创建后不可修改，采集超时必须大于请求超时。
        </div>
      </el-form>
      <template #footer>
        <el-button @click="variantDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="variantSaving" @click="saveVariant">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="previewVisible" title="采集计划预览" width="860px">
      <div v-loading="previewLoading">
        <el-descriptions v-if="preview" :column="3" border size="small">
          <el-descriptions-item label="计划">{{ preview.plan?.name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="命中设备">{{ preview.coverage?.target_count ?? 0 }}</el-descriptions-item>
          <el-descriptions-item label="在线设备">{{ preview.coverage?.online_devices ?? 0 }}</el-descriptions-item>
          <el-descriptions-item label="未命中">{{ preview.coverage?.unmatched_online_devices ?? 0 }}</el-descriptions-item>
          <el-descriptions-item label="可用采集器">{{ preview.collectors_enabled ?? 0 }}</el-descriptions-item>
          <el-descriptions-item label="模式">只读预览</el-descriptions-item>
        </el-descriptions>
        <el-table v-if="preview" :data="preview.devices || []" size="small" stripe style="margin-top: 12px">
          <el-table-column prop="hostname" label="设备" min-width="160" />
          <el-table-column prop="vendor" label="厂商" width="110" />
          <el-table-column prop="platform" label="平台" width="130" />
          <el-table-column label="变体" min-width="180">
            <template #default="{ row }">{{ (row.variants || []).join(', ') || '-' }}</template>
          </el-table-column>
          <el-table-column label="命中原因" min-width="220">
            <template #default="{ row }">{{ (row.match_reasons || []).join('; ') || '-' }}</template>
          </el-table-column>
          <template #empty>
            <el-empty description="当前没有在线设备命中该计划" :image-size="70" />
          </template>
        </el-table>
      </div>
    </el-dialog>
    <el-dialog v-model="compileTestVisible" title="采集计划编译自检" width="900px">
      <div v-loading="compileTestLoading">
        <el-alert
          v-if="compileTestResult"
          :type="compileTestResult.valid ? 'success' : 'error'"
          :closable="false"
          show-icon
          :title="compileTestResult.valid
            ? '编译校验通过，计划可按当前启用目录编译。'
            : `发现 ${compileTestResult.error_count} 项问题，需先处理后再编译。`"
        />
        <el-descriptions v-if="compileTestResult" :column="3" border size="small" style="margin-top: 12px">
          <el-descriptions-item label="计划">{{ compileTestResult.plan_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="模块条目">{{ compileTestResult.module_count ?? 0 }}</el-descriptions-item>
          <el-descriptions-item label="可编译模块">{{ compileTestResult.exported_module_count ?? 0 }}</el-descriptions-item>
          <el-descriptions-item label="启用模块">{{ compileTestResult.enabled_module_count ?? 0 }}</el-descriptions-item>
          <el-descriptions-item label="启用变体">{{ compileTestResult.enabled_variant_count ?? 0 }}</el-descriptions-item>
          <el-descriptions-item label="计划状态">
            <el-tag size="small" :type="compileTestResult.plan_enabled ? 'success' : 'info'">
              {{ compileTestResult.plan_enabled ? '启用' : '停用' }}
            </el-tag>
          </el-descriptions-item>
        </el-descriptions>
        <el-table
          v-if="compileTestResult && compileTestResult.errors.length"
          :data="compileTestResult.errors"
          size="small"
          stripe
          style="margin-top: 12px"
        >
          <el-table-column prop="code" label="问题码" width="220" />
          <el-table-column prop="module_key" label="模块" width="150" />
          <el-table-column prop="variant_key" label="变体" width="150" />
          <el-table-column prop="message" label="说明" min-width="240" />
        </el-table>
        <el-table
          v-if="compileTestResult && compileTestResult.checks.length"
          :data="compileTestResult.checks"
          size="small"
          stripe
          style="margin-top: 12px"
        >
          <el-table-column prop="module_key" label="模块" min-width="150" />
          <el-table-column prop="variant_key" label="变体" min-width="150" />
          <el-table-column label="变体状态" width="110">
            <template #default="{ row }">
              <el-tag v-if="row.variant_status" size="small" :type="variantStatusType(row.variant_status)">
                {{ row.variant_status }}
              </el-tag>
              <span v-else class="netops-muted">-</span>
            </template>
          </el-table-column>
          <el-table-column prop="interval" label="周期(s)" width="90" />
          <el-table-column prop="scrape_timeout" label="超时(s)" width="90" />
          <el-table-column label="结果" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="row.ok ? 'success' : 'danger'">{{ row.ok ? '通过' : '异常' }}</el-tag>
            </template>
          </el-table-column>
        </el-table>
        <div v-if="compileTestResult && compileTestResult.truncated" class="netops-muted" style="margin-top: 8px">
          问题条目过多，仅展示前 100 条。
        </div>
      </div>
      <template #footer>
        <el-button @click="compileTestVisible = false">关闭</el-button>
        <el-button type="primary" :loading="compileTestLoading" @click="runCompileTest">重新自检</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="catalogVisible" title="内置 SNMP 指标目录" width="1080px">
      <div class="netops-catalog-toolbar">
        <el-input
          v-model="catalogQuery.search"
          placeholder="模块、变体、指标名或 OID"
          clearable
          style="width: 250px"
          @keyup.enter="applyCatalogFilters"
        />
        <el-select
          v-model="catalogQuery.vendor"
          clearable
          placeholder="厂商"
          style="width: 150px"
          @change="applyCatalogFilters"
        >
          <el-option
            v-for="vendor in catalogVendors"
            :key="vendor"
            :label="vendor.toUpperCase()"
            :value="vendor"
          />
        </el-select>
        <el-select
          v-model="catalogQuery.local_state"
          clearable
          placeholder="本地目录"
          style="width: 160px"
          @change="applyCatalogFilters"
        >
          <el-option label="已导入本地" value="imported" />
          <el-option label="尚未导入" value="missing" />
        </el-select>
        <el-button :loading="catalogLoading" @click="applyCatalogFilters">查询</el-button>
        <span class="netops-muted">目录版本 {{ catalog.catalog_version || '-' }}</span>
      </div>
      <div v-if="catalog.summary" class="netops-catalog-stats">
        <span>内置模块 <b>{{ catalog.summary.module_count }}</b></span>
        <span>内置变体 <b>{{ catalog.summary.variant_count }}</b></span>
        <span>覆盖厂商 <b>{{ catalog.summary.vendor_count }}</b></span>
        <span>指标条目 <b>{{ catalog.summary.metric_count }}</b></span>
        <span>已导入模块 <b>{{ catalog.summary.imported_module_count }}</b></span>
        <span>已导入变体 <b>{{ catalog.summary.imported_variant_count }}</b></span>
      </div>
      <el-table
        v-loading="catalogLoading"
        :data="catalog.items"
        size="small"
        stripe
        style="margin-top: 8px"
      >
        <el-table-column prop="module_key" label="模块键" min-width="180" />
        <el-table-column prop="display_name" label="名称" min-width="170" />
        <el-table-column label="厂商" width="100">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ (row.vendor || '-').toUpperCase() }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="feature_domain" label="指标域" width="100" />
        <el-table-column label="变体" min-width="190">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.variant.variant_key }}</span>
              <span class="netops-device-sub">{{ row.variant.status }} · {{ row.variant.metric_count }} 项指标</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="本地" width="110">
          <template #default="{ row }">
            <el-tag
              v-if="row.local.variant_exists"
              size="small"
              :type="row.local.variant_enabled ? 'success' : 'info'"
            >
              {{ row.local.variant_enabled ? '已启用' : '已停用' }}
            </el-tag>
            <el-tag v-else-if="row.local.module_exists" size="small" type="warning">仅模块</el-tag>
            <el-tag v-else size="small" type="info">未导入</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openCatalogEntry(row)">详情</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="没有匹配的内置模块" :image-size="70" />
        </template>
      </el-table>
      <el-pagination
        v-if="catalog.total > catalogQuery.page_size"
        v-model:current-page="catalogQuery.page"
        :page-size="catalogQuery.page_size"
        :total="catalog.total"
        layout="prev, pager, next, total"
        style="margin-top: 10px"
        @current-change="loadCatalog"
      />
      <template #footer>
        <el-button @click="catalogVisible = false">关闭</el-button>
      </template>
    </el-dialog>
    <el-dialog
      v-model="catalogEntryVisible"
      :title="catalogEntryTitle"
      width="960px"
      append-to-body
    >
      <div v-loading="catalogEntryLoading">
        <el-descriptions v-if="catalogEntry" :column="3" border size="small">
          <el-descriptions-item label="模块键">{{ catalogEntry.module_key }}</el-descriptions-item>
          <el-descriptions-item label="厂商">{{ (catalogEntry.vendor || '-').toUpperCase() }}</el-descriptions-item>
          <el-descriptions-item label="平台">{{ catalogEntry.cli_platform || '-' }}</el-descriptions-item>
          <el-descriptions-item label="指标域">{{ catalogEntry.feature_domain || '-' }}</el-descriptions-item>
          <el-descriptions-item label="MIB 包">{{ catalogEntry.variant.mib_bundle_id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="变体状态">
            <el-tag size="small" :type="variantStatusType(catalogEntry.variant.status)">
              {{ catalogEntry.variant.status }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="支持平台">
            {{ catalogEntry.variant.supported_platforms.join('、') || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="支持型号">
            {{ catalogEntry.variant.supported_models.join('、') || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="本地状态">
            {{ catalogEntry.local.variant_exists
              ? `已导入（${catalogEntry.local.variant_enabled ? '启用' : '停用'}）`
              : catalogEntry.local.module_exists ? '仅模块' : '未导入' }}
          </el-descriptions-item>
        </el-descriptions>
        <template v-if="catalogEntry">
          <div class="netops-catalog-lists">
            <div>
              <span class="netops-muted">WALK</span>
              <div>{{ catalogEntry.oid_config.walk.join('、') || '-' }}</div>
            </div>
            <div>
              <span class="netops-muted">GET</span>
              <div>{{ catalogEntry.oid_config.get.join('、') || '-' }}</div>
            </div>
            <div>
              <span class="netops-muted">MIB 来源</span>
              <div>{{ catalogEntry.oid_config.mib_sources.join('、') || '-' }}</div>
            </div>
          </div>
          <el-table
            :data="catalogEntry.oid_config.metrics"
            size="small"
            stripe
            style="margin-top: 12px"
          >
            <el-table-column prop="name" label="指标" width="180" />
            <el-table-column prop="oid" label="OID" min-width="200" />
            <el-table-column prop="type" label="类型" width="110" />
            <el-table-column label="单位" width="80">
              <template #default="{ row }">{{ row.unit || '-' }}</template>
            </el-table-column>
            <el-table-column label="索引" width="100">
              <template #default="{ row }">{{ (row.indexes || []).join(',') || '-' }}</template>
            </el-table-column>
            <el-table-column prop="help" label="说明" min-width="220" show-overflow-tooltip />
          </el-table>
          <div
            v-if="catalogEntry.oid_config.metrics_truncated"
            class="netops-muted"
            style="margin-top: 8px"
          >
            指标条目过多，仅展示前 200 条。
          </div>
        </template>
      </div>
      <template #footer>
        <el-button @click="catalogEntryVisible = false">关闭</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="collectorDialogVisible"
      :title="collectorEditing ? '编辑 SNMP 采集器' : '新建 SNMP 采集器'" width="560px">
      <el-form label-width="110px">
        <el-form-item label="名称" required>
          <el-input v-model="collectorForm.name" maxlength="160" />
        </el-form-item>
        <el-form-item label="编码" required>
          <el-input v-model="collectorForm.code" maxlength="160" :disabled="Boolean(collectorEditing)" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="collectorForm.collector_type" style="width: 100%">
            <el-option label="本地采集器" value="LOCAL" />
            <el-option label="远程采集器" value="REMOTE" />
          </el-select>
        </el-form-item>
        <el-form-item label="管理地址">
          <el-input v-model="collectorForm.management_address" placeholder="留空表示本机" />
        </el-form-item>
        <el-form-item label="远程写地址">
          <el-input v-model="collectorForm.remote_write_endpoint" placeholder="远程采集器的 remote write 地址" />
        </el-form-item>
        <el-form-item label="并发上限">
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

    <el-dialog v-model="configDialogVisible" :title="`采集配置 · ${configCollector?.name || ''}`" width="820px">
      <div class="netops-detail-toolbar">
        <el-button :loading="configLoading" @click="loadConfigs">刷新</el-button>
        <el-button type="primary" :loading="configBusy === 'compile'" @click="compileConfig">编译</el-button>
        <el-button type="success" :loading="configBusy === 'publish'" @click="publishConfig">下发</el-button>
        <el-button type="warning" :loading="configBusy === 'rollback'" @click="rollbackConfig">回滚</el-button>
        <span class="netops-device-sub">编译生成版本化配置包；下发写入采集器运行目录并尝试热加载。</span>
      </div>
      <el-table v-loading="configLoading" :data="configs" size="small" stripe max-height="360">
        <el-table-column label="版本" width="80">
          <template #default="{ row }">v{{ row.config_version }}</template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="configStatusType(row.status)">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="采集目标" width="100">
          <template #default="{ row }">{{ row.manifest?.assignment_count ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="生成时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="应用时间" width="170">
          <template #default="{ row }">{{ formatTime(row.applied_at) }}</template>
        </el-table-column>
        <el-table-column label="校验和" min-width="150">
          <template #default="{ row }">{{ (row.checksum || '').slice(0, 16) || '-' }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="还没有编译记录" :image-size="70" />
        </template>
      </el-table>
      <div class="netops-form-hint">
        回滚会恢复到上一个已编译/已应用的版本；运行目录保留版本历史。
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Collection, Connection, Plus, RefreshRight } from '@element-plus/icons-vue'
import {
  compileSnmpCollector,
  compileTestSnmpPlan,
  createSnmpCollector,
  createSnmpModule,
  createSnmpModuleVariant,
  createSnmpPlan,
  deleteSnmpCollector,
  deleteSnmpModule,
  deleteSnmpModuleVariant,
  deleteSnmpPlan,
  getSnmpOidCatalogEntry,
  listSnmpCollectorConfigs,
  listSnmpCollectors,
  listSnmpModuleVariants,
  listSnmpModules,
  listSnmpOidCatalog,
  listSnmpPlans,
  previewSnmpPlan,
  publishSnmpCollector,
  publishSnmpModule,
  publishSnmpModuleVariant,
  rollbackSnmpCollector,
  testSnmpModule,
  testSnmpModuleVariant,
  updateSnmpCollector,
  validateSnmpCollector,
  updateSnmpModule,
  updateSnmpModuleVariant,
  updateSnmpPlan,
  validateSnmpModule,
} from '@/api/modules/netops'
import NetopsMibRepository from '@/components/netops/NetopsMibRepository.vue'
import NetopsMetricProfiles from '@/components/netops/NetopsMetricProfiles.vue'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.monitoring.manage'))

const loading = ref(false)
const errorMessage = ref('')
const activeTab = ref('plans')
const plans = ref([])
const modules = ref([])
const variants = ref([])
const collectors = ref([])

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

const configDialogVisible = ref(false)
const configCollector = ref(null)
const configs = ref([])
const configLoading = ref(false)
const configBusy = ref('')

const planDialogVisible = ref(false)
const planSaving = ref(false)
const planEditing = ref(null)
const planForm = reactive({
  name: '',
  cli_platform: '',
  description: '',
  enabled: true,
  modules: [],
})

const moduleDialogVisible = ref(false)
const moduleSaving = ref(false)
const moduleEditing = ref(null)
const moduleForm = reactive({
  module_key: '',
  display_name: '',
  vendor: '',
  cli_platform: '',
  feature_domain: '',
  metric_group: '',
  walk_fingerprint: '',
  description: '',
  enabled: true,
})

const variantDialogVisible = ref(false)
const variantSaving = ref(false)
const variantEditing = ref(null)
const variantForm = reactive({
  module_id: '',
  variant_key: '',
  display_name: '',
  status: 'DRAFT',
  supported_models: '',
  supported_platforms: '',
  max_repetitions: 25,
  retries: 2,
  request_timeout_ms: 3000,
  scrape_timeout_ms: 20000,
  enabled: true,
})

const previewVisible = ref(false)
const previewLoading = ref(false)
const preview = ref(null)

const compileTestVisible = ref(false)
const compileTestLoading = ref(false)
const compileTestPlanId = ref('')
const compileTestResult = ref(null)

const catalogVisible = ref(false)
const catalogLoading = ref(false)
const catalog = ref({
  items: [],
  total: 0,
  summary: null,
  vendors: [],
  catalog_version: '',
})
const catalogQuery = reactive({
  search: '',
  vendor: '',
  local_state: '',
  page: 1,
  page_size: 20,
})
const catalogVendors = computed(() => catalog.value.vendors || [])

const catalogEntryVisible = ref(false)
const catalogEntryLoading = ref(false)
const catalogEntry = ref(null)
const catalogEntryTitle = computed(() => (
  catalogEntry.value
    ? `内置目录 · ${catalogEntry.value.display_name || catalogEntry.value.module_key}`
    : '内置目录详情'
))

const enabledPlans = computed(() => plans.value.filter(item => item.enabled).length)
const enabledModulesList = computed(() => modules.value.filter(item => item.enabled))
const enabledModules = computed(() => enabledModulesList.value.length)

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function errorText(error, fallback) {
  const data = error?.response?.data
  if (typeof data === 'string' && data) return data
  if (Array.isArray(data) && data.length) return data.join('；')
  if (data?.detail) return data.detail
  return fallback
}

function variantsFor(moduleKey) {
  const module = modules.value.find(item => item.module_key === moduleKey)
  if (!module) return []
  return variants.value.filter(item => item.module_id === module.id)
}

function moduleLabel(moduleId) {
  const module = modules.value.find(item => item.id === moduleId)
  return module ? `${module.module_key} · ${module.display_name}` : '未知模块'
}

function variantStatusType(status) {
  return { PUBLISHED: 'success', TESTED: 'primary', DRAFT: 'info' }[status] || 'info'
}

function onPlanModuleChange(entry) {
  entry.variant = ''
}

async function loadAll() {
  loading.value = true
  errorMessage.value = ''
  const results = await Promise.allSettled([
    listSnmpPlans(),
    listSnmpModules(),
    listSnmpModuleVariants(),
    listSnmpCollectors(),
  ])
  if (results[0].status === 'fulfilled') {
    plans.value = results[0].value?.items || []
  }
  if (results[1].status === 'fulfilled') {
    modules.value = results[1].value?.items || []
  }
  if (results[2].status === 'fulfilled') {
    variants.value = results[2].value?.items || []
  }
  if (results[3].status === 'fulfilled') {
    collectors.value = results[3].value?.items || []
  }
  if (results.some(item => item.status === 'rejected')) {
    errorMessage.value = '部分 SNMP 采集数据读取失败，请确认采集模块与计划已初始化。'
  }
  loading.value = false
}

function emptyPlanEntry() {
  return {
    module: '',
    variant: '',
    vendor: '',
    platform: '',
    interval: 60,
    scrape_timeout: 20,
    enabled: true,
  }
}

function openPlanDialog(row = null) {
  planEditing.value = row?.id || null
  const entries = (row?.config?.modules || []).map(item => ({
    module: item.module || item.module_key || '',
    variant: item.variant || item.variant_key || '',
    vendor: item.vendor || '',
    platform: item.platform || '',
    interval: item.interval || 60,
    scrape_timeout: item.scrape_timeout || 20,
    enabled: item.enabled !== false,
  }))
  Object.assign(planForm, {
    name: row?.name || '',
    cli_platform: row?.cli_platform || '',
    description: row?.description || '',
    enabled: row?.enabled !== false,
    modules: entries.length ? entries : [emptyPlanEntry()],
  })
  planDialogVisible.value = true
}

function addPlanModule() {
  planForm.modules.push(emptyPlanEntry())
}

function removePlanModule(index) {
  if (planForm.modules.length > 1) {
    planForm.modules.splice(index, 1)
  }
}

async function savePlan() {
  if (!planForm.name.trim()) {
    ElMessage.warning('请输入计划名称')
    return
  }
  if (!planForm.modules.length || planForm.modules.some(entry => !entry.module)) {
    ElMessage.warning('请为每个采集条目选择模块')
    return
  }
  const payload = {
    name: planForm.name.trim(),
    cli_platform: planForm.cli_platform,
    description: planForm.description,
    enabled: planForm.enabled,
    config: {
      modules: planForm.modules.map(entry => ({
        module: entry.module,
        variant: entry.variant || '',
        vendor: entry.vendor || '',
        platform: entry.platform || '',
        interval: entry.interval,
        scrape_timeout: entry.scrape_timeout,
        enabled: entry.enabled,
      })),
    },
  }
  planSaving.value = true
  try {
    if (planEditing.value) {
      await updateSnmpPlan(planEditing.value, payload)
      ElMessage.success('采集计划已更新')
    } else {
      await createSnmpPlan(payload)
      ElMessage.success('采集计划已创建')
    }
    planDialogVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '保存采集计划失败'))
  } finally {
    planSaving.value = false
  }
}

async function removePlan(row) {
  try {
    await ElMessageBox.confirm(`删除采集计划 ${row.name}？会同时清理该计划编译出的采集分配。`, '删除计划', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteSnmpPlan(row.id)
    ElMessage.success('采集计划已删除')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '删除采集计划失败'))
  }
}

async function openPreview(row) {
  preview.value = null
  previewVisible.value = true
  previewLoading.value = true
  try {
    preview.value = await previewSnmpPlan(row.id)
  } catch (error) {
    ElMessage.error(errorText(error, '读取采集计划预览失败'))
    previewVisible.value = false
  } finally {
    previewLoading.value = false
  }
}

function openCompileTest(row) {
  compileTestPlanId.value = row.id
  compileTestResult.value = null
  compileTestVisible.value = true
  runCompileTest()
}

async function runCompileTest() {
  if (!compileTestPlanId.value) return
  compileTestLoading.value = true
  try {
    compileTestResult.value = await compileTestSnmpPlan(compileTestPlanId.value)
  } catch (error) {
    ElMessage.error(errorText(error, '采集计划编译自检失败'))
    compileTestVisible.value = false
  } finally {
    compileTestLoading.value = false
  }
}

function openCatalog() {
  catalogVisible.value = true
  loadCatalog()
}

function applyCatalogFilters() {
  catalogQuery.page = 1
  loadCatalog()
}

async function loadCatalog() {
  catalogLoading.value = true
  try {
    const data = await listSnmpOidCatalog({
      search: catalogQuery.search.trim() || undefined,
      vendor: catalogQuery.vendor || undefined,
      local_state: catalogQuery.local_state || undefined,
      page: catalogQuery.page,
      page_size: catalogQuery.page_size,
    })
    catalog.value = {
      items: data?.items || [],
      total: data?.total || 0,
      summary: data?.summary || null,
      vendors: data?.vendors || [],
      catalog_version: data?.catalog_version || '',
    }
  } catch (error) {
    ElMessage.error(errorText(error, '读取内置指标目录失败'))
  } finally {
    catalogLoading.value = false
  }
}

async function openCatalogEntry(row) {
  catalogEntry.value = null
  catalogEntryVisible.value = true
  catalogEntryLoading.value = true
  try {
    catalogEntry.value = await getSnmpOidCatalogEntry(row.module_key)
  } catch (error) {
    ElMessage.error(errorText(error, '读取内置目录详情失败'))
    catalogEntryVisible.value = false
  } finally {
    catalogEntryLoading.value = false
  }
}

function openModuleDialog(row = null) {
  moduleEditing.value = row?.id || null
  Object.assign(moduleForm, {
    module_key: row?.module_key || '',
    display_name: row?.display_name || '',
    vendor: row?.vendor || '',
    cli_platform: row?.cli_platform || '',
    feature_domain: row?.feature_domain || '',
    metric_group: row?.metric_group || '',
    walk_fingerprint: row?.walk_fingerprint || '',
    description: row?.description || '',
    enabled: row?.enabled !== false,
  })
  moduleDialogVisible.value = true
}

async function saveModule() {
  if (!moduleForm.module_key.trim() || !moduleForm.display_name.trim()) {
    ElMessage.warning('请填写模块键与名称')
    return
  }
  const payload = { ...moduleForm }
  moduleSaving.value = true
  try {
    if (moduleEditing.value) {
      delete payload.module_key
      await updateSnmpModule(moduleEditing.value, payload)
      ElMessage.success('采集模块已更新')
    } else {
      await createSnmpModule(payload)
      ElMessage.success('采集模块已创建')
    }
    moduleDialogVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '保存采集模块失败'))
  } finally {
    moduleSaving.value = false
  }
}

async function removeModule(row) {
  try {
    await ElMessageBox.confirm(`删除采集模块 ${row.module_key}？`, '删除模块', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteSnmpModule(row.id)
    ElMessage.success('采集模块已删除')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '删除采集模块失败'))
  }
}

function moduleCheckSummary(payload) {
  return `启用变体 ${payload.variant_count ?? 0} 个，通过指标 ${payload.metric_count ?? 0} 项`
}

async function validateModule(row) {
  try {
    const payload = await validateSnmpModule(row.id)
    const summary = moduleCheckSummary(payload)
    if (payload.valid) {
      ElMessage.success(`模块校验通过：${summary}`)
      return
    }
    const errors = (payload.errors || []).join('；') || '未返回具体原因'
    ElMessage.warning(`模块校验未通过：${errors}（${summary}）`)
  } catch (error) {
    ElMessage.error(errorText(error, '模块校验失败，请稍后重试'))
  }
}

async function testModule(row) {
  try {
    const payload = await testSnmpModule(row.id)
    const summary = moduleCheckSummary(payload)
    if (payload.status === 'SUCCESS') {
      ElMessage.success(`模块测试通过：${summary}`)
      return
    }
    const errors = (payload.errors || []).join('；')
    ElMessage.warning(
      `模块测试未通过：${payload.error_code || 'VALIDATION_FAILED'}${errors ? `（${errors}）` : ''}；${summary}`,
    )
  } catch (error) {
    ElMessage.error(errorText(error, '模块测试失败，请稍后重试'))
  }
}

async function publishModule(row) {
  try {
    await ElMessageBox.confirm(
      `发布前会校验模块下所有启用变体的 OID 配置，通过后启用模块「${row.module_key}」。是否继续？`,
      '发布采集模块',
      { type: 'warning', confirmButtonText: '发布', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await publishSnmpModule(row.id)
    ElMessage.success('采集模块已发布并启用')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '发布采集模块失败，请先处理校验问题'))
  }
}

function openVariantDialog(row = null) {
  variantEditing.value = row?.id || null
  Object.assign(variantForm, {
    module_id: row?.module_id || '',
    variant_key: row?.variant_key || '',
    display_name: row?.display_name || '',
    status: row?.status || 'DRAFT',
    supported_models: (row?.supported_models || []).join(', '),
    supported_platforms: (row?.supported_platforms || []).join(', '),
    max_repetitions: row?.max_repetitions ?? 25,
    retries: row?.retries ?? 2,
    request_timeout_ms: row?.request_timeout_ms ?? 3000,
    scrape_timeout_ms: row?.scrape_timeout_ms ?? 20000,
    enabled: row ? Boolean(row.enabled) : true,
  })
  variantDialogVisible.value = true
}

function splitList(value) {
  return String(value || '')
    .split(/[,，]/)
    .map(item => item.trim())
    .filter(Boolean)
}

async function saveVariant() {
  if (!variantForm.module_id || !variantForm.variant_key.trim() || !variantForm.display_name.trim()) {
    ElMessage.warning('请填写所属模块、变体键与名称')
    return
  }
  if (variantForm.scrape_timeout_ms <= variantForm.request_timeout_ms) {
    ElMessage.warning('采集超时必须大于请求超时')
    return
  }
  const payload = {
    module_id: variantForm.module_id,
    display_name: variantForm.display_name.trim(),
    status: variantForm.status,
    supported_models: splitList(variantForm.supported_models),
    supported_platforms: splitList(variantForm.supported_platforms),
    max_repetitions: variantForm.max_repetitions,
    retries: variantForm.retries,
    request_timeout_ms: variantForm.request_timeout_ms,
    scrape_timeout_ms: variantForm.scrape_timeout_ms,
    enabled: variantForm.enabled,
  }
  variantSaving.value = true
  try {
    if (variantEditing.value) {
      await updateSnmpModuleVariant(variantEditing.value, payload)
      ElMessage.success('采集变体已更新')
    } else {
      await createSnmpModuleVariant({ ...payload, variant_key: variantForm.variant_key.trim() })
      ElMessage.success('采集变体已创建')
    }
    variantDialogVisible.value = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '保存采集变体失败'))
  } finally {
    variantSaving.value = false
  }
}

async function removeVariant(row) {
  try {
    await ElMessageBox.confirm(
      `删除采集变体 ${row.variant_key}？仍被采集计划或分配引用时不能删除。`,
      '删除变体',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await deleteSnmpModuleVariant(row.id)
    ElMessage.success('采集变体已删除')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '删除采集变体失败'))
  }
}

async function testVariant(row) {
  try {
    const payload = await testSnmpModuleVariant(row.id)
    if (payload.status === 'SUCCESS') {
      ElMessage.success(
        `变体测试通过：解析 ${payload.oid_metric_count ?? 0} 项指标，重试 ${payload.snmp_retries ?? 0} 次`,
      )
      return
    }
    ElMessage.warning(`变体测试未通过：${payload.error_code || 'VALIDATION_FAILED'}`)
  } catch (error) {
    ElMessage.error(errorText(error, '变体测试失败，请稍后重试'))
  }
}

async function publishVariant(row) {
  try {
    await ElMessageBox.confirm(
      `发布前会校验变体「${row.variant_key}」的 OID 配置，通过后标记为 PUBLISHED 并启用。是否继续？`,
      '发布采集变体',
      { type: 'warning', confirmButtonText: '发布', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await publishSnmpModuleVariant(row.id)
    ElMessage.success('采集变体已发布并启用')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '发布采集变体失败，请先修正 OID 配置'))
  }
}


function configStatusType(status) {
  return {
    APPLIED: 'success',
    COMPILED: 'info',
    ROLLED_BACK: 'warning',
    FAILED: 'danger',
  }[status] || 'info'
}

function openCollectorDialog(row = null) {
  collectorEditing.value = row?.id || null
  Object.assign(collectorForm, {
    name: row?.name || '',
    code: row?.code || '',
    collector_type: row?.collector_type || 'LOCAL',
    management_address: row?.management_address || '',
    remote_write_endpoint: row?.remote_write_endpoint || '',
    max_concurrency: row?.max_concurrency ?? 8,
    queue_disk_limit_mb: row?.queue_disk_limit_mb ?? 2048,
    enabled: row ? Boolean(row.enabled) : true,
  })
  collectorDialogVisible.value = true
}

async function saveCollector() {
  if (!collectorForm.name.trim() || !collectorForm.code.trim()) {
    ElMessage.warning('请填写采集器名称与编码')
    return
  }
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
  collectorSaving.value = true
  try {
    if (collectorEditing.value) {
      delete payload.code
      await updateSnmpCollector(collectorEditing.value, payload)
      ElMessage.success('采集器已更新')
    } else {
      await createSnmpCollector(payload)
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
    await deleteSnmpCollector(row.id)
    ElMessage.success('采集器已删除')
    await loadAll()
  } catch (error) {
    ElMessage.error(errorText(error, '删除采集器失败'))
  }
}

async function validateCollectorConfig(row) {
  try {
    const payload = await validateSnmpCollector(row.id)
    const version = payload.config_version ? `v${payload.config_version}` : '未编译'
    if (payload.valid) {
      ElMessage.success(`配置校验通过：${version}，核对 ${payload.checked_files ?? 0} 个文件`)
      return
    }
    const errors = (payload.errors || []).join('；') || '未返回具体原因'
    ElMessage.warning(`配置校验未通过（${version}）：${errors}`)
  } catch (error) {
    ElMessage.error(errorText(error, '配置校验失败，请确认采集器已编译配置'))
  }
}

function openConfigDialog(row) {
  configCollector.value = row
  configDialogVisible.value = true
  loadConfigs()
}

async function loadConfigs() {
  if (!configCollector.value?.id) return
  configLoading.value = true
  try {
    const data = await listSnmpCollectorConfigs(configCollector.value.id)
    configs.value = data?.items || []
  } catch (error) {
    ElMessage.error(errorText(error, '读取采集配置版本失败'))
  } finally {
    configLoading.value = false
  }
}

async function runConfigAction(action, label) {
  if (!configCollector.value?.id) return
  configBusy.value = action
  try {
    const data = action === 'compile'
      ? await compileSnmpCollector(configCollector.value.id)
      : action === 'publish'
        ? await publishSnmpCollector(configCollector.value.id)
        : await rollbackSnmpCollector(configCollector.value.id)
    const reload = data?.reload?.status
    ElMessage.success(`${label} v${data?.config_version ?? '-'}${reload === 'reloaded' ? '（已热加载）' : ''}`)
    await Promise.all([loadConfigs(), loadAll()])
  } catch (error) {
    ElMessage.error(errorText(error, `${label}失败`))
  } finally {
    configBusy.value = ''
  }
}

function compileConfig() {
  runConfigAction('compile', '已编译')
}

function publishConfig() {
  runConfigAction('publish', '已下发')
}

async function rollbackConfig() {
  try {
    await ElMessageBox.confirm('回滚到上一个配置版本？', '回滚采集配置', { type: 'warning' })
  } catch {
    return
  }
  runConfigAction('rollback', '已回滚到')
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

.netops-plan-modules {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
}

.netops-plan-module-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.netops-form-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
}

.netops-muted {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-catalog-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.netops-catalog-stats {
  display: flex;
  align-items: center;
  gap: 18px;
  flex-wrap: wrap;
  margin-top: 10px;
  padding: 8px 12px;
  border-radius: 6px;
  background: var(--el-fill-color-lighter);
  color: var(--el-text-color-regular);
  font-size: 12px;
}

.netops-catalog-stats b {
  color: var(--el-text-color-primary);
  font-size: 14px;
}

.netops-catalog-lists {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-top: 12px;
  font-size: 12px;
  line-height: 1.6;
  word-break: break-all;
}
</style>
