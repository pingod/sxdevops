<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Tickets /></el-icon></span>
          <h2>配置模板</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ total }}</div>
        <div class="stat-label">模板总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ officialCount }}</div>
        <div class="stat-label">官方只读</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ customCount }}</div>
        <div class="stat-label">自定义模板</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ averageQuality }}</div>
        <div class="stat-label">平均质量分</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">模板中心</span>
          <span class="toolbar-desc">模板参数由 Jinja2 变量自动推断；已发布模板可预览渲染或直接下发到设备。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canViewDrafts" @click="openDraftsDialog">任务草稿</el-button>
          <el-button v-if="canManage" :loading="importing" @click="triggerImport">
            <el-icon><Upload /></el-icon>
            导入模板
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openEditor()">
            <el-icon><Plus /></el-icon>
            新建模板
          </el-button>
          <input ref="importInput" type="file" accept="application/json,.json" style="display: none" @change="handleImportFile" />
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.keyword" clearable placeholder="搜索名称 / 描述 / 厂商 / 分类" style="width: 280px" @keyup.enter="reload" @clear="reload" />
          <el-select v-model="filters.vendor" clearable filterable placeholder="厂商" style="width: 140px">
            <el-option v-for="item in vendors" :key="item" :label="item" :value="item" />
          </el-select>
          <el-select v-model="filters.category" clearable placeholder="分类" style="width: 140px">
            <el-option v-for="item in categories" :key="item" :label="item" :value="item" />
          </el-select>
          <el-select v-model="filters.sort" style="width: 140px">
            <el-option label="最近更新" value="updated" />
            <el-option label="名称排序" value="name" />
            <el-option label="使用最多" value="usage" />
            <el-option label="质量最高" value="quality" />
          </el-select>
          <el-button @click="reload">查询</el-button>
          <el-button @click="openComparison">
            <el-icon><Tickets /></el-icon>
            跨模板对比
          </el-button>
          <el-button @click="openVarsDialog">全局变量</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column label="模板" min-width="220">
          <template #default="{ row }">
            <div class="netops-template-cell">
              <span class="netops-template-name">
                <el-button
                  link
                  size="small"
                  class="netops-favorite-toggle"
                  :title="row.is_favorite ? '取消收藏' : '收藏'"
                  @click.stop="toggleFavorite(row)"
                >
                  <el-icon><StarFilled v-if="row.is_favorite" /><Star v-else /></el-icon>
                </el-button>
                {{ row.name || row.code }}
                <el-tag v-if="isOfficial(row)" size="small" type="info" style="margin-left: 6px">官方</el-tag>
              </span>
              <span class="netops-template-sub">{{ row.vendor || '-' }} · {{ row.platform_family || '-' }} · {{ row.category || '-' }} · 收藏 {{ row.favorite_count || 0 }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="风险" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="riskTagType(row.risk_level)">{{ riskLabel(row.risk_level) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="variable_count" label="变量" width="80" />
        <el-table-column prop="use_count" label="使用次数" width="100" />
        <el-table-column prop="quality_score" label="质量分" width="90" />
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="340" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="openRender(row)">渲染</el-button>
            <el-button link type="primary" size="small" @click="openPerDevice(row)">按设备渲染</el-button>
            <el-button link type="primary" size="small" @click="openRenderHistory(row)">渲染历史</el-button>
            <el-button link type="primary" size="small" @click="openTests(row)">测试用例</el-button>
            <el-button link type="primary" size="small" @click="openReviews(row)">审核记录</el-button>
            <el-button link type="primary" size="small" @click="exportTemplateRow(row)">导出</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click="copyTemplate(row)">复制</el-button>
            <el-button
              v-if="canManage && row.status === 'published'"
              link
              type="danger"
              size="small"
              @click="openPush(row)"
            >下发</el-button>
            <el-dropdown v-if="lifecycleActions(row).length" trigger="click" @command="(command) => handleLifecycle(command, row)">
              <el-button link type="primary" size="small">
                更多<el-icon class="el-icon--right"><ArrowDown /></el-icon>
              </el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item
                    v-for="action in lifecycleActions(row)"
                    :key="action.command"
                    :command="action.command"
                    :class="{ 'netops-dropdown-danger': action.danger }"
                  >
                    {{ action.label }}
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无配置模板" :image-size="80" />
        </template>
      </el-table>

      <div class="workbench-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="reload"
        />
      </div>
    </div>

    <el-dialog v-model="editorVisible" :title="editingId ? '编辑配置模板' : '新建配置模板'" width="880px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="110px">
        <div class="netops-form-grid">
          <el-form-item label="模板名称" prop="name">
            <el-input v-model="form.name" maxlength="120" />
          </el-form-item>
          <el-form-item label="模板类型">
            <el-select v-model="form.type" style="width: 100%">
              <el-option label="Jinja2" value="Jinja2" />
              <el-option label="Text" value="Text" />
            </el-select>
          </el-form-item>
          <el-form-item label="厂商">
            <el-input v-model="form.vendor" placeholder="如 cisco / huawei" />
          </el-form-item>
          <el-form-item label="平台族">
            <el-input v-model="form.platform_family" placeholder="如 cisco_ios" />
          </el-form-item>
          <el-form-item label="分类">
            <el-input v-model="form.category" placeholder="如 vlan / acl / interface" />
          </el-form-item>
          <el-form-item label="软件版本">
            <el-input v-model="form.software_version" placeholder="可选" />
          </el-form-item>
        </div>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" maxlength="300" />
        </el-form-item>
        <el-form-item label="模板内容" prop="content">
          <el-input v-model="form.content" type="textarea" :rows="12" class="netops-code-input" placeholder="Jinja2 模板内容" />
        </el-form-item>
        <el-form-item label="回滚模板">
          <el-input v-model="form.rollback" type="textarea" :rows="4" class="netops-code-input" placeholder="可选，回滚命令模板" />
        </el-form-item>
        <el-form-item label="示例参数">
          <el-input v-model="form.exampleValuesText" type="textarea" :rows="3" class="netops-code-input" placeholder='JSON 对象，如 {"vlan_id": 100}' />
        </el-form-item>
        <el-form-item label="标签">
          <el-select v-model="form.tags" multiple filterable allow-create default-first-option style="width: 100%" placeholder="输入后回车添加" />
        </el-form-item>
        <el-form-item label="风险说明">
          <el-input v-model="form.risk_notes" type="textarea" :rows="2" maxlength="300" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editorVisible = false">取消</el-button>
        <el-button :loading="validating" @click="validateEditor">校验模板</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" :title="`模板详情 · ${activeTemplate?.name || ''}`" size="62%">
      <div v-if="activeTemplate" v-loading="detailLoading">
        <div class="netops-detail-meta">
          <el-tag size="small" :type="statusTagType(activeTemplate.status)">{{ statusLabel(activeTemplate.status) }}</el-tag>
          <el-tag size="small" :type="riskTagType(activeTemplate.risk_level)">{{ riskLabel(activeTemplate.risk_level) }}</el-tag>
          <span>{{ activeTemplate.vendor || '-' }} / {{ activeTemplate.platform_family || '-' }}</span>
          <span>版本 {{ activeTemplate.current_version || '1.0' }}</span>
          <span>质量分 {{ activeTemplate.quality_score }}</span>
          <el-tag v-if="activeTemplate.is_official" size="small" type="info">官方只读</el-tag>
        </div>
        <el-alert v-if="detailValidation" :type="detailValidation.syntax_valid ? 'success' : 'error'" :closable="false" show-icon style="margin-bottom: 12px">
          <template #title>
            语法校验{{ detailValidation.syntax_valid ? '通过' : '失败' }}；所需变量 {{ (detailValidation.required_variables || []).length }} 个
          </template>
          <div v-for="issue in detailValidation.issues || []" :key="issue.code + issue.message">{{ issue.message }}</div>
        </el-alert>
        <div class="netops-section-title">模板内容</div>
        <pre class="netops-template-pre">{{ activeTemplate.content }}</pre>
        <div class="netops-section-title">变量定义</div>
        <el-table :data="activeTemplate.variable_schema || []" size="small" stripe max-height="300">
          <el-table-column prop="name" label="变量" min-width="150" />
          <el-table-column prop="label" label="标签" min-width="140" />
          <el-table-column prop="type" label="类型" width="130" />
          <el-table-column label="必填" width="80">
            <template #default="{ row }">{{ row.required ? '是' : '否' }}</template>
          </el-table-column>
          <el-table-column label="默认值" min-width="140">
            <template #default="{ row }">{{ row.default_value ?? '-' }}</template>
          </el-table-column>
          <el-table-column prop="group_name" label="分组" width="140" />
          <template #empty>
            <el-empty description="模板中没有可识别变量" :image-size="70" />
          </template>
        </el-table>
      </div>
    </el-drawer>

    <el-dialog v-model="renderVisible" :title="`渲染预览 · ${renderTemplateData?.name || ''}`" width="900px" destroy-on-close>
      <div class="netops-push-actions">
        <el-select
          v-model="renderProfileId"
          clearable
          placeholder="选择参数方案"
          style="width: 220px"
          @change="applyRenderProfile"
        >
          <el-option
            v-for="profile in renderProfiles"
            :key="profile.id"
            :label="profileLabel(profile)"
            :value="profile.id"
          />
        </el-select>
        <el-button @click="openProfileSave">保存为方案</el-button>
        <el-button v-if="renderProfileId" link type="danger" @click="deleteRenderProfile">删除方案</el-button>
        <el-button :disabled="!renderProfileId" @click="exportRenderProfile">导出方案</el-button>
        <el-button :loading="profileImporting" @click="triggerProfileImport">导入方案</el-button>
        <input
          ref="profileImportInput"
          type="file"
          accept="application/json,.json"
          style="display: none"
          @change="handleProfileImport"
        />
        <el-tag v-if="renderStatistics" size="small" type="info">
          渲染 {{ renderStatistics.total_renders }} 次 · 成功率 {{ renderStatistics.success_rate == null ? '-' : `${renderStatistics.success_rate}%` }}
        </el-tag>
        <span class="netops-form-hint">参数方案保存已校验参数，敏感值脱敏存储。</span>
      </div>
      <div class="netops-render-layout">
        <div class="netops-render-form">
          <el-form label-width="110px">
            <el-form-item v-for="field in renderSchema" :key="field.name" :label="field.label || field.name">
              <el-switch v-if="field.type === 'boolean'" v-model="renderValues[field.name]" />
              <el-input-number
                v-else-if="field.type === 'integer' || field.type === 'vlan_id' || field.type === 'asn'"
                v-model="renderValues[field.name]"
                :min="field.validation_rules?.min ?? 0"
                :max="field.validation_rules?.max ?? 2147483647"
                controls-position="right"
                style="width: 100%"
              />
              <el-select v-else-if="field.options?.length" v-model="renderValues[field.name]" style="width: 100%">
                <el-option v-for="option in field.options" :key="option.value ?? option" :label="option.label ?? option" :value="option.value ?? option" />
              </el-select>
              <el-input
                v-else
                v-model="renderValues[field.name]"
                :type="field.allow_multiline || field.type === 'command_block' ? 'textarea' : 'text'"
                :rows="field.allow_multiline || field.type === 'command_block' ? 3 : undefined"
                :show-password="field.is_secret || field.type === 'password'"
                :placeholder="field.placeholder || ''"
              />
              <div v-if="field.description" class="netops-field-desc">{{ field.description }}</div>
            </el-form-item>
          </el-form>
        </div>
        <div class="netops-render-output">
          <div class="netops-render-actions">
            <el-button type="primary" :loading="rendering" @click="runRender">渲染</el-button>
            <el-button
              v-if="canCreateTask"
              :loading="drafting"
              :disabled="!renderResult.success"
              @click="createTaskDraft"
            >
              生成任务草稿
            </el-button>
            <el-tag v-if="renderResult.render_status" size="small" :type="renderResult.success ? 'success' : 'danger'">
              {{ renderResult.success ? '渲染成功' : renderResult.render_status }}
            </el-tag>
            <el-tag v-if="renderResult.risk_level" size="small" :type="riskTagType(renderResult.risk_level)">风险 {{ riskLabel(renderResult.risk_level) }}</el-tag>
          </div>
          <el-alert v-for="error in renderResult.errors || []" :key="error.code + error.message" type="error" :closable="false" :title="error.message" style="margin-bottom: 6px" />
          <el-alert v-for="warning in renderResult.warnings || []" :key="warning.code + warning.message" type="warning" :closable="false" :title="warning.message" style="margin-bottom: 6px" />
          <pre class="netops-template-pre netops-render-pre">{{ renderResult.rendered_output || '点击「渲染」生成预览。' }}</pre>
        </div>
      </div>
    </el-dialog>

    <el-dialog v-model="profileSaveVisible" title="保存参数方案" width="460px" destroy-on-close>
      <el-form label-width="90px">
        <el-form-item label="方案名称">
          <el-input v-model="profileForm.name" maxlength="80" show-word-limit placeholder="例如：总部核心 VLAN" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="profileForm.description" type="textarea" :rows="2" maxlength="400" placeholder="可选，用于说明适用场景" />
        </el-form-item>
        <el-form-item label="范围">
          <el-select v-model="profileForm.scope" style="width: 100%">
            <el-option value="private" label="仅自己" />
            <el-option v-if="canManage" value="team" label="团队共享" />
            <el-option v-if="canManage" value="global" label="全局共享" />
          </el-select>
        </el-form-item>
        <el-form-item label="设为默认">
          <el-switch v-model="profileForm.is_default" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="profileSaveVisible = false">取消</el-button>
        <el-button type="primary" :loading="profileSaving" @click="saveRenderProfile">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="testsVisible" :title="`测试用例 · ${testsTemplate?.name || ''}`" width="880px" destroy-on-close>
      <div class="netops-push-actions">
        <el-button v-if="canManage" type="primary" @click="openTestForm">
          <el-icon><Plus /></el-icon>
          新增用例
        </el-button>
        <el-button :loading="testsLoading" @click="loadTests">
          <el-icon><RefreshRight /></el-icon>
          刷新
        </el-button>
        <span class="netops-form-hint">用例只保存参数与断言；运行只做渲染对比，不连接设备、不下发配置。</span>
      </div>
      <div v-if="testFormVisible" class="netops-test-form">
        <el-form label-width="96px">
          <el-form-item label="用例名称">
            <el-input v-model="testForm.name" maxlength="80" placeholder="例如：VLAN 100 渲染" />
          </el-form-item>
          <el-form-item label="参数 JSON">
            <el-input v-model="testForm.parameters" type="textarea" :rows="3" class="netops-code-input" placeholder='{"vlan_id": 100}' />
          </el-form-item>
          <el-form-item label="期望包含">
            <el-input v-model="testForm.expected_contains" type="textarea" :rows="2" placeholder="每行一条，匹配渲染输出中的原文" />
          </el-form-item>
          <el-form-item label="不应包含">
            <el-input v-model="testForm.expected_not_contains" type="textarea" :rows="2" placeholder="每行一条" />
          </el-form-item>
          <el-form-item label="期望风险">
            <el-select v-model="testForm.expected_risk_level" style="width: 200px">
              <el-option value="" label="不校验" />
              <el-option v-for="item in RISK_LEVELS" :key="item" :value="item" :label="riskLabel(item)" />
            </el-select>
          </el-form-item>
        </el-form>
        <div class="netops-push-actions">
          <el-button type="primary" :loading="testSaving" @click="saveTest">保存用例</el-button>
          <el-button @click="testFormVisible = false">取消</el-button>
        </div>
      </div>
      <el-table v-loading="testsLoading" :data="testItems" size="small" stripe max-height="360">
        <el-table-column prop="name" label="用例" min-width="160" />
        <el-table-column prop="template_version" label="版本" width="80" />
        <el-table-column label="断言" width="120">
          <template #default="{ row }">{{ (row.expected_contains || []).length + (row.expected_not_contains || []).length + (row.expected_risk_level ? 1 : 0) }} 条</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="testStatusType(row.last_status)">{{ testStatusLabel(row.last_status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="最近运行" width="160">
          <template #default="{ row }">{{ row.last_run_at ? formatTime(row.last_run_at) : '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="90">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :loading="testRunningId === row.id" @click="runTest(row)">运行</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无测试用例" :image-size="60" />
        </template>
      </el-table>
      <el-alert
        v-for="failure in testFailures"
        :key="failure"
        type="warning"
        :closable="false"
        :title="failure"
        style="margin-top: 6px"
      />
    </el-dialog>

    <el-dialog v-model="perDeviceVisible" :title="`按设备渲染 · ${perDeviceTemplate?.name || ''}`" width="980px" destroy-on-close>
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="按设备渲染只做预览：设备上下文（主机名、管理 IP、型号、版本）会合入参数，不连接设备、不下发配置、不写渲染历史。"
        style="margin-bottom: 12px"
      />
      <el-form label-width="110px">
        <el-form-item label="目标设备">
          <el-select
            v-model="perDeviceIds"
            multiple
            filterable
            remote
            reserve-keyword
            :remote-method="searchPerDeviceDevices"
            :loading="perDeviceDevicesLoading"
            :multiple-limit="100"
            placeholder="搜索主机名 / IP，最多 100 台"
            style="width: 100%"
          >
            <el-option
              v-for="device in perDeviceDevices"
              :key="device.id"
              :label="`${device.hostname || device.id}（${device.ip_address || '-'}）`"
              :value="device.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-for="field in perDeviceSchema" :key="field.name" :label="field.label || field.name">
          <el-switch v-if="field.type === 'boolean'" v-model="perDeviceValues[field.name]" />
          <el-input-number
            v-else-if="field.type === 'integer' || field.type === 'vlan_id' || field.type === 'asn'"
            v-model="perDeviceValues[field.name]"
            :min="field.validation_rules?.min ?? 0"
            :max="field.validation_rules?.max ?? 2147483647"
            controls-position="right"
            style="width: 100%"
          />
          <el-select v-else-if="field.options?.length" v-model="perDeviceValues[field.name]" style="width: 100%">
            <el-option v-for="option in field.options" :key="option.value ?? option" :label="option.label ?? option" :value="option.value ?? option" />
          </el-select>
          <el-input
            v-else
            v-model="perDeviceValues[field.name]"
            :type="field.allow_multiline || field.type === 'command_block' ? 'textarea' : 'text'"
            :rows="field.allow_multiline || field.type === 'command_block' ? 3 : undefined"
            :show-password="field.is_secret || field.type === 'password'"
            :placeholder="field.placeholder || ''"
          />
          <div v-if="field.description" class="netops-field-desc">{{ field.description }}</div>
        </el-form-item>
      </el-form>
      <div class="netops-push-actions">
        <el-button
          type="primary"
          :loading="perDeviceLoading"
          :disabled="!perDeviceIds.length"
          @click="runPerDeviceRender"
        >开始渲染</el-button>
        <el-tag v-if="perDeviceResult.total" size="small" type="success">
          成功 {{ perDeviceResult.success_count }} / 失败 {{ perDeviceResult.failed_count }}
        </el-tag>
        <span class="netops-form-hint">单次最多 100 台；仅渲染并返回逐台预览。</span>
      </div>
      <el-table v-if="perDeviceResult.items?.length" :data="perDeviceResult.items" size="small" stripe max-height="360" style="margin-top: 12px">
        <el-table-column prop="hostname" label="设备" min-width="150" />
        <el-table-column prop="ip_address" label="管理 IP" width="130" />
        <el-table-column prop="platform" label="平台" width="120" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.success ? 'success' : 'danger'">
              {{ row.success ? '渲染成功' : (row.render_status || '失败') }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="风险" width="80">
          <template #default="{ row }">{{ riskLabel(row.risk_level) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="90">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="showPerDeviceOutput(row)">查看输出</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无渲染结果" :image-size="60" />
        </template>
      </el-table>
      <template v-if="perDeviceActive">
        <div class="netops-section-title">{{ perDeviceActive.hostname || perDeviceActive.device_id }} 渲染输出</div>
        <el-alert v-for="error in perDeviceActive.errors || []" :key="error.code + error.message" type="error" :closable="false" :title="error.message" style="margin-bottom: 6px" />
        <el-alert v-for="warning in perDeviceActive.warnings || []" :key="warning.code + warning.message" type="warning" :closable="false" :title="warning.message" style="margin-bottom: 6px" />
        <pre class="netops-template-pre netops-render-pre">{{ perDeviceActive.rendered_output || '没有渲染输出。' }}</pre>
      </template>
    </el-dialog>

    <el-dialog v-model="historyVisible" :title="`渲染历史 · ${historyTemplate?.name || ''}`" width="880px" destroy-on-close>
      <div class="netops-push-actions">
        <el-select v-model="historyLimit" style="width: 130px" @change="loadRenderHistory">
          <el-option :value="20" label="最近 20 条" />
          <el-option :value="50" label="最近 50 条" />
          <el-option :value="100" label="最近 100 条" />
        </el-select>
        <el-button :loading="historyLoading" @click="loadRenderHistory">
          <el-icon><RefreshRight /></el-icon>
          刷新
        </el-button>
        <span class="netops-form-hint">普通账号只看到自己产生的记录；管理员可查看全部。</span>
      </div>
      <el-table v-loading="historyLoading" :data="historyItems" size="small" stripe max-height="420">
        <el-table-column prop="template_version" label="版本" width="90" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.render_status === 'ok' ? 'success' : 'danger'">{{ row.render_status || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="风险" width="80">
          <template #default="{ row }">{{ riskLabel(row.risk_level) }}</template>
        </el-table-column>
        <el-table-column label="问题" min-width="200">
          <template #default="{ row }">
            <span v-if="(row.errors || []).length">{{ row.errors.length }} 个错误</span>
            <span v-else-if="(row.warnings || []).length">{{ row.warnings.length }} 条告警</span>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column prop="created_by" label="操作人" width="120" />
        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无渲染记录" :image-size="60" />
        </template>
      </el-table>
    </el-dialog>

    <el-dialog v-model="comparisonVisible" title="跨模板渲染对比" width="980px" destroy-on-close>
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="选择 2–5 个模板，用同一组参数分别渲染并对比输出；只做预览，不写渲染历史。"
        style="margin-bottom: 12px"
      />
      <el-form label-width="110px">
        <el-form-item label="对比模板">
          <el-select
            v-model="comparisonIds"
            multiple
            filterable
            :multiple-limit="5"
            placeholder="选择 2–5 个模板"
            style="width: 100%"
          >
            <el-option
              v-for="row in rows"
              :key="row.id"
              :label="`${row.name || row.code}（${row.vendor || '-'} / ${row.platform_family || '-'}）`"
              :value="row.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="参数 JSON">
          <el-input v-model="comparisonParameters" type="textarea" :rows="5" class="netops-code-input" placeholder='{"vlan_id": 100}' />
        </el-form-item>
      </el-form>
      <div class="netops-push-actions">
        <el-button type="primary" :loading="comparisonLoading" :disabled="comparisonIds.length < 2" @click="runComparison">开始对比</el-button>
        <el-tag v-if="comparisonResult.total" size="small" type="info">共 {{ comparisonResult.total }} 个模板</el-tag>
      </div>
      <el-table v-if="comparisonResult.items?.length" :data="comparisonResult.items" size="small" stripe style="margin-top: 12px">
        <el-table-column label="模板" min-width="200">
          <template #default="{ row }">
            <div class="netops-template-cell">
              <span class="netops-template-name">{{ row.name }}</span>
              <span class="netops-template-sub">{{ row.vendor || '-' }} · {{ row.platform || '-' }} · v{{ row.version }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.success ? 'success' : 'danger'">{{ row.success ? '渲染成功' : (row.render_status || '失败') }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="风险" width="80">
          <template #default="{ row }">{{ riskLabel(row.risk_level) }}</template>
        </el-table-column>
        <el-table-column label="问题" width="120">
          <template #default="{ row }">{{ (row.errors || []).length }} 错误 / {{ (row.warnings || []).length }} 告警</template>
        </el-table-column>
        <el-table-column label="操作" width="90">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="showComparisonOutput(row)">查看输出</el-button>
          </template>
        </el-table-column>
      </el-table>
      <template v-if="comparisonActive">
        <div class="netops-section-title">{{ comparisonActive.name }} 渲染输出</div>
        <el-alert v-for="error in comparisonActive.errors || []" :key="error.code + error.message" type="error" :closable="false" :title="error.message" style="margin-bottom: 6px" />
        <el-alert v-for="warning in comparisonActive.warnings || []" :key="warning.code + warning.message" type="warning" :closable="false" :title="warning.message" style="margin-bottom: 6px" />
        <pre class="netops-template-pre netops-render-pre">{{ comparisonActive.rendered_output || '没有渲染输出。' }}</pre>
      </template>
    </el-dialog>

    <el-dialog v-model="pushVisible" :title="`配置下发 · ${pushTemplate?.name || ''}`" width="980px" destroy-on-close>
      <el-alert
        type="warning"
        :closable="false"
        show-icon
        title="直接下发会在目标设备上以配置模式执行渲染后的命令；请核对参数与设备范围，并确认模板已发布。"
        style="margin-bottom: 12px"
      />
      <div class="netops-detail-meta">
        <el-tag size="small" type="success">已发布</el-tag>
        <el-tag size="small" :type="riskTagType(pushTemplate?.risk_level)">风险 {{ riskLabel(pushTemplate?.risk_level) }}</el-tag>
        <span>{{ pushTemplate?.vendor || '-' }} / {{ pushTemplate?.platform_family || '-' }}</span>
        <span>版本 {{ pushTemplate?.current_version || '-' }}</span>
      </div>
      <el-alert
        v-if="pushHasSecret"
        type="error"
        :closable="false"
        show-icon
        title="该模板包含敏感参数，渲染结果会脱敏，不能直接下发；请改用 Playbook 或受控凭据流程。"
        style="margin-bottom: 12px"
      />
      <el-form label-width="110px">
        <el-form-item label="目标设备">
          <el-select
            v-model="pushDeviceIds"
            multiple
            filterable
            remote
            reserve-keyword
            :remote-method="searchPushDevices"
            :loading="pushDevicesLoading"
            :multiple-limit="20"
            placeholder="搜索主机名 / IP，最多 20 台"
            style="width: 100%"
          >
            <el-option
              v-for="device in pushDevices"
              :key="device.id"
              :label="`${device.hostname || device.id}（${device.ip_address || '-'}）`"
              :value="device.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-for="field in pushSchema" :key="field.name" :label="field.label || field.name">
          <el-switch v-if="field.type === 'boolean'" v-model="pushValues[field.name]" />
          <el-input-number
            v-else-if="field.type === 'integer' || field.type === 'vlan_id' || field.type === 'asn'"
            v-model="pushValues[field.name]"
            :min="field.validation_rules?.min ?? 0"
            :max="field.validation_rules?.max ?? 2147483647"
            controls-position="right"
            style="width: 100%"
          />
          <el-select v-else-if="field.options?.length" v-model="pushValues[field.name]" style="width: 100%">
            <el-option v-for="option in field.options" :key="option.value ?? option" :label="option.label ?? option" :value="option.value ?? option" />
          </el-select>
          <el-input
            v-else
            v-model="pushValues[field.name]"
            :type="field.allow_multiline || field.type === 'command_block' ? 'textarea' : 'text'"
            :rows="field.allow_multiline || field.type === 'command_block' ? 3 : undefined"
            :placeholder="field.placeholder || ''"
          />
          <div v-if="field.description" class="netops-field-desc">{{ field.description }}</div>
        </el-form-item>
        <el-form-item label="保存配置">
          <el-checkbox v-model="pushSave">下发后保存启动配置</el-checkbox>
        </el-form-item>
        <el-form-item label="下发保护">
          <div>
            <el-checkbox v-model="pushBackup">下发前备份运行配置并计算差异</el-checkbox>
            <el-checkbox v-model="pushRollback" :disabled="!pushBackup">失败时自动回滚到备份配置</el-checkbox>
          </div>
        </el-form-item>
        <el-form-item label="风险确认">
          <el-checkbox v-model="pushConfirm">我确认在所选设备执行渲染后的配置命令</el-checkbox>
        </el-form-item>
      </el-form>
      <div class="netops-push-actions">
        <el-button
          type="danger"
          :loading="pushing"
          :disabled="!pushConfirm || !pushDeviceIds.length || pushHasSecret"
          @click="runPush"
        >执行下发</el-button>
        <span class="netops-form-hint">单次最多 20 台；逐台独立连接，单台失败不影响其余设备。</span>
      </div>
      <template v-if="pushResult.items?.length">
        <div class="netops-section-title">本次结果</div>
        <el-table :data="pushResult.items" size="small" stripe>
          <el-table-column prop="hostname" label="设备" min-width="150" />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="row.status === 'success' ? 'success' : 'danger'">
                {{ row.status === 'success' ? '成功' : '失败' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="已保存" width="80">
            <template #default="{ row }">{{ row.saved ? '是' : '否' }}</template>
          </el-table-column>
          <el-table-column label="差异" width="100">
            <template #default="{ row }">+{{ row.diff_added || 0 }} / -{{ row.diff_removed || 0 }}</template>
          </el-table-column>
          <el-table-column label="回滚" width="90">
            <template #default="{ row }">{{ row.rollback_status || '-' }}</template>
          </el-table-column>
          <el-table-column prop="error" label="错误" min-width="200" />
        </el-table>
      </template>
      <div class="netops-section-title">最近下发记录</div>
      <el-table v-loading="pushRunsLoading" :data="pushRuns" size="small" stripe max-height="240">
        <el-table-column prop="hostname" label="设备" min-width="150" />
        <el-table-column prop="template_version" label="版本" width="90" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'success' ? 'success' : (row.status === 'running' ? 'warning' : 'danger')">
              {{ row.status === 'success' ? '成功' : (row.status === 'running' ? '执行中' : '失败') }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="保存" width="70">
          <template #default="{ row }">{{ row.saved ? '是' : '否' }}</template>
        </el-table-column>
        <el-table-column label="差异" width="100">
          <template #default="{ row }">+{{ row.diff_added || 0 }} / -{{ row.diff_removed || 0 }}</template>
        </el-table-column>
        <el-table-column label="回滚" width="90">
          <template #default="{ row }">{{ row.rollback_status || '-' }}</template>
        </el-table-column>
        <el-table-column prop="error" label="错误" min-width="180" />
        <el-table-column label="操作人" width="110">
          <template #default="{ row }">{{ row.created_by || '-' }}</template>
        </el-table-column>
        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无下发记录" :image-size="60" />
        </template>
      </el-table>
    </el-dialog>

    <el-dialog v-model="reviewVisible" :title="`模板审批 · ${reviewTarget?.name || ''}`" width="560px" destroy-on-close>
      <el-form label-width="90px">
        <el-form-item label="审批结论">
          <el-radio-group v-model="reviewAction">
            <el-radio-button label="approve">通过</el-radio-button>
            <el-radio-button label="reject">驳回</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="审批意见">
          <el-input
            v-model="reviewNote"
            type="textarea"
            :rows="4"
            maxlength="1000"
            :placeholder="reviewAction === 'reject' ? '驳回必须填写原因' : '可选，填写审批说明'"
          />
        </el-form-item>
      </el-form>
      <el-alert type="info" :closable="false" show-icon title="审批人不能是模板创建人；驳回后模板回到草稿状态。" />
      <template #footer>
        <el-button @click="reviewVisible = false">取消</el-button>
        <el-button type="primary" :loading="reviewing" @click="submitReview">提交审批意见</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="versionsVisible" :title="`版本历史 · ${versionsTemplate?.name || ''}`" size="62%">
      <div v-loading="versionsLoading">
        <div class="netops-detail-meta">
          <el-tag size="small" :type="statusTagType(versionsTemplate?.status)">{{ statusLabel(versionsTemplate?.status) }}</el-tag>
          <span>当前版本 {{ versionsTemplate?.current_version || '-' }}</span>
          <span>共 {{ versions.length }} 个版本</span>
        </div>
        <div class="netops-push-actions">
          <el-select v-model="diffFrom" placeholder="起始版本" style="width: 130px" size="small">
            <el-option v-for="item in versions" :key="`from-${item.id || item.version}`" :label="item.version" :value="item.version" />
          </el-select>
          <span>→</span>
          <el-select v-model="diffTo" placeholder="目标版本" style="width: 130px" size="small">
            <el-option v-for="item in versions" :key="`to-${item.id || item.version}`" :label="item.version" :value="item.version" />
          </el-select>
          <el-button size="small" :loading="diffLoading" :disabled="!diffFrom || !diffTo" @click="runVersionDiff">对比</el-button>
          <el-tag v-if="diffResult" size="small" type="info">
            +{{ diffResult.summary.added }} / -{{ diffResult.summary.removed }}
          </el-tag>
        </div>
        <pre v-if="diffResult" class="netops-template-pre netops-diff-pre">{{ diffResult.diff.length ? diffResult.diff.join('\n') : '两个版本内容一致。' }}</pre>
        <el-table :data="versions" size="small" stripe>
          <el-table-column type="expand">
            <template #default="{ row }">
              <div class="netops-version-expand">
                <pre class="netops-template-pre">{{ row.content || '该版本未保存模板内容快照' }}</pre>
                <pre v-if="row.rollback" class="netops-template-pre">{{ row.rollback }}</pre>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="version" label="版本" width="90" />
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="source" label="来源" width="120" />
          <el-table-column label="创建人" width="110">
            <template #default="{ row }">{{ row.created_by || '-' }}</template>
          </el-table-column>
          <el-table-column label="创建时间" width="170">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
          <el-table-column label="发布信息" min-width="180">
            <template #default="{ row }">
              <span v-if="row.published_at">{{ row.published_by || '-' }} · {{ formatTime(row.published_at) }}</span>
              <span v-else>-</span>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无版本记录" :image-size="70" />
          </template>
        </el-table>
      </div>
    </el-drawer>

    <el-drawer v-model="reviewsVisible" :title="`审核记录 · ${reviewsTemplate?.name || ''}`" size="46%">
      <div v-loading="reviewsLoading">
        <div class="netops-detail-meta">
          <el-tag size="small" :type="statusTagType(reviewsTemplate?.status)">{{ statusLabel(reviewsTemplate?.status) }}</el-tag>
          <span>当前版本 {{ reviewsTemplate?.current_version || '-' }}</span>
          <span>共 {{ reviewTotal }} 条记录</span>
        </div>
        <el-table :data="reviewItems" size="small" stripe>
          <el-table-column label="时间" width="170">
            <template #default="{ row }">{{ formatTime(row.reviewed_at) }}</template>
          </el-table-column>
          <el-table-column prop="template_version" label="版本" width="90" />
          <el-table-column label="动作" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="reviewActionType(row.action)">{{ reviewActionLabel(row.action) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="reviewer" label="审核人" width="120" />
          <el-table-column prop="note" label="备注" min-width="200" show-overflow-tooltip />
          <template #empty>
            <el-empty description="暂无审核记录" :image-size="70" />
          </template>
        </el-table>
      </div>
    </el-drawer>

    <el-dialog v-model="draftsVisible" title="配置模板任务草稿" width="900px" destroy-on-close>
      <div class="netops-push-actions" style="margin-bottom: 12px">
        <el-select v-model="draftStatus" clearable placeholder="全部状态" style="width: 140px" @change="reloadDrafts">
          <el-option label="草稿" value="draft" />
          <el-option label="已提交" value="submitted" />
          <el-option label="已归档" value="archived" />
        </el-select>
        <el-button :loading="draftsLoading" @click="reloadDrafts">刷新</el-button>
        <span class="netops-muted">草稿只保存脱敏参数与渲染结果，不审批、不下发。</span>
      </div>
      <el-table v-loading="draftsLoading" :data="drafts.items" stripe max-height="420">
        <el-table-column label="模板" min-width="190">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.template_name || row.template_id }}</span>
              <span class="netops-device-sub">v{{ row.template_version || '-' }} · {{ row.parameter_profile_id || '无参数方案' }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="行/命令" width="100">
          <template #default="{ row }">{{ row.summary?.line_count || 0 }} / {{ row.summary?.command_count || 0 }}</template>
        </el-table-column>
        <el-table-column label="风险" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.risk_level === 'high' || row.risk_level === 'critical' ? 'danger' : row.risk_level === 'medium' ? 'warning' : 'info'">
              {{ row.risk_level || '-' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="校验" width="110">
          <template #default="{ row }">
            <span v-if="row.summary?.error_count || row.summary?.warning_count">
              {{ row.summary?.error_count || 0 }} 错误 / {{ row.summary?.warning_count || 0 }} 告警
            </span>
            <span v-else class="netops-muted">通过</span>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="90" />
        <el-table-column prop="created_by" label="创建人" width="110" />
        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openDraftDetail(row)">查看</el-button>
            <el-button v-if="canCreateTask" link type="danger" size="small" @click="removeDraft(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无任务草稿" :image-size="70" />
        </template>
      </el-table>
      <div class="netops-pagination">
        <el-pagination
          v-model:current-page="draftPage"
          :page-size="20"
          :total="drafts.total"
          layout="total, prev, pager, next"
          @current-change="loadDrafts"
        />
      </div>
      <template #footer>
        <el-button @click="draftsVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="draftDetailVisible" title="任务草稿详情" width="820px" destroy-on-close>
      <div v-loading="draftDetailLoading">
        <template v-if="draftDetail">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="模板">{{ draftDetail.template_name || draftDetail.template_id }}</el-descriptions-item>
            <el-descriptions-item label="版本">v{{ draftDetail.template_version || '-' }}</el-descriptions-item>
            <el-descriptions-item label="参数方案">{{ draftDetail.parameter_profile_id || '无' }}</el-descriptions-item>
            <el-descriptions-item label="风险级别">{{ draftDetail.risk_level || '-' }}</el-descriptions-item>
            <el-descriptions-item label="状态">{{ draftDetail.status }}</el-descriptions-item>
            <el-descriptions-item label="创建人">{{ draftDetail.created_by || '-' }}</el-descriptions-item>
            <el-descriptions-item label="创建时间">{{ formatTime(draftDetail.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="命令数">{{ draftDetail.summary?.command_count || 0 }}</el-descriptions-item>
          </el-descriptions>
          <div class="netops-section-title" style="margin-top: 14px">脱敏参数</div>
          <pre class="netops-template-pre">{{ JSON.stringify(draftDetail.parameters || {}, null, 2) }}</pre>
          <div class="netops-section-title" style="margin-top: 14px">渲染结果（已脱敏）</div>
          <pre class="netops-template-pre">{{ draftDetail.rendered_output || '无渲染输出' }}</pre>
          <el-alert
            v-for="item in draftDetail.validation?.warnings || []"
            :key="`warn-${item.code || item.message}`"
            type="warning"
            :closable="false"
            show-icon
            :title="item.message || item.code || '渲染告警'"
            style="margin-top: 8px"
          />
        </template>
      </div>
      <template #footer>
        <el-button v-if="canCreateTask && draftDetail?.status === 'draft'" type="primary" @click="openDraftPush">按草稿下发</el-button>
        <el-button @click="draftDetailVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="draftPushVisible" title="按任务草稿下发" width="720px" destroy-on-close>
      <el-form label-width="100px">
        <el-form-item label="模板">
          <span>{{ draftDetail?.template_name || draftDetail?.template_id }} · v{{ draftDetail?.template_version }}</span>
        </el-form-item>
        <el-form-item label="目标设备" required>
          <el-select
            v-model="draftPushForm.device_ids"
            multiple
            filterable
            remote
            reserve-keyword
            :remote-method="searchDraftPushDevices"
            :loading="draftPushDeviceLoading"
            placeholder="搜索主机名并选择设备"
            style="width: 100%"
          >
            <el-option
              v-for="device in draftPushDevices"
              :key="device.id"
              :label="`${device.hostname || device.id} ${device.ip_address || ''}`"
              :value="device.id"
            />
          </el-select>
          <div class="netops-form-hint">
            单次最多 20 台；使用草稿保存的参数重新渲染后下发，模板版本必须与草稿一致。
          </div>
        </el-form-item>
        <el-form-item label="保存配置">
          <el-switch v-model="draftPushForm.save" />
        </el-form-item>
        <el-form-item label="备份与回滚">
          <el-switch v-model="draftPushForm.backup" />
          <el-switch v-model="draftPushForm.rollback" style="margin-left: 12px" />
          <span class="netops-muted" style="margin-left: 8px">左侧备份快照，右侧下发失败时回滚</span>
        </el-form-item>
      </el-form>
      <el-alert
        v-if="draftPushResult"
        :type="draftPushResult.failed ? 'warning' : 'success'"
        :closable="false"
        show-icon
        :title="`下发完成：成功 ${draftPushResult.succeeded || 0} 台，失败 ${draftPushResult.failed || 0} 台`"
      />
      <el-table v-if="draftPushResult" :data="draftPushResult.items || []" size="small" stripe style="margin-top: 10px">
        <el-table-column label="设备" min-width="160">
          <template #default="{ row }">{{ row.hostname || row.device_id }}</template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column label="保存" width="80">
          <template #default="{ row }">{{ row.saved ? '是' : '否' }}</template>
        </el-table-column>
        <el-table-column prop="error" label="错误" min-width="180" show-overflow-tooltip />
      </el-table>
      <template #footer>
        <el-button @click="draftPushVisible = false">关闭</el-button>
        <el-button type="primary" :loading="draftPushSaving" :disabled="Boolean(draftPushResult)" @click="submitDraftPush">确认下发</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="varsVisible" title="全局变量" width="760px" destroy-on-close>
      <div class="workbench-toolbar-left" style="margin-bottom: 10px">
        <el-input
          v-model="varKeyword"
          clearable
          placeholder="搜索变量名"
          style="width: 220px"
          @keyup.enter="loadVars"
          @clear="loadVars"
        />
        <el-button @click="loadVars">查询</el-button>
        <span class="netops-muted">共 {{ varsTotal }} 个变量</span>
      </div>
      <el-form v-if="canManage" inline label-width="72px" style="margin-bottom: 6px">
        <el-form-item label="变量名">
          <el-input v-model="varForm.key" placeholder="如 SITE_CODE" style="width: 180px" />
        </el-form-item>
        <el-form-item label="变量值">
          <el-input v-model="varForm.value" placeholder="变量值" style="width: 240px" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="varsSaving" @click="saveVar">
            {{ varForm.id ? '更新' : '新增' }}
          </el-button>
          <el-button v-if="varForm.id" @click="resetVarForm">取消</el-button>
        </el-form-item>
      </el-form>
      <el-table v-loading="varsLoading" :data="vars" size="small" stripe max-height="420">
        <el-table-column prop="key" label="变量名" min-width="160" show-overflow-tooltip />
        <el-table-column prop="value" label="变量值" min-width="220" show-overflow-tooltip />
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column v-if="canManage" label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="editVar(row)">编辑</el-button>
            <el-button link type="danger" @click="removeVar(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <span class="netops-muted">暂无全局变量</span>
        </template>
      </el-table>
      <div class="netops-form-hint">
        变量名只能以字母或下划线开头，且只包含字母、数字和下划线；变量值按原样保存与返回，请勿存放凭据。
      </div>
      <template #footer>
        <el-button @click="varsVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown, Plus, RefreshRight, Star, StarFilled, Tickets, Upload } from '@element-plus/icons-vue'
import {
  compareConfigTemplates,
  copyConfigTemplate,
  createConfigGlobalVar,
  createConfigTemplate,
  createConfigTemplateVersion,
  deleteConfigGlobalVar,
  deleteConfigTemplate,
  diffConfigTemplateVersions,
  exportConfigTemplateParameterProfile,
  exportConfigTemplate,
  importConfigTemplateParameterProfile,
  importConfigTemplate,
  toggleConfigTemplateFavorite,
  deleteConfigTemplateParameterProfile,
  createConfigTemplateTaskDraft,
  createConfigTemplateTest,
  deleteConfigTemplateTaskDraft,
  getConfigTemplateTaskDraft,
  listConfigTemplateTaskDrafts,
  pushConfigTemplateTaskDraft,
  getConfigTemplate,
  getConfigTemplateStatistics,
  listConfigTemplates,
  listConfigTemplateTests,
  runConfigTemplateTest,
  listConfigGlobalVars,
  listConfigTemplateParameterProfiles,
  listConfigTemplatePushRuns,
  listConfigTemplateRenderHistory,
  listConfigTemplateReviews,
  listConfigTemplateVersions,
  listDevices,
  publishConfigTemplate,
  pushConfigTemplate,
  renderConfigTemplate,
  renderConfigTemplatePerDevice,
  saveConfigTemplateParameterProfile,
  reviewConfigTemplate,
  submitConfigTemplate,
  updateConfigGlobalVar,
  updateConfigTemplate,
  validateConfigTemplate,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.config.manage'))
const canCreateTask = computed(() => authStore.hasPermission('netops.job.manage'))
const canViewDrafts = computed(() => authStore.hasPermission('netops.job.view'))

const varsVisible = ref(false)
const varsLoading = ref(false)
const varsSaving = ref(false)
const vars = ref([])
const varsTotal = ref(0)
const varKeyword = ref('')
const varForm = ref({ id: '', key: '', value: '' })

const loading = ref(false)
const saving = ref(false)
const validating = ref(false)
const importing = ref(false)
const importInput = ref(null)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const filters = ref({ keyword: '', vendor: '', category: '', sort: 'updated' })

const editorVisible = ref(false)
const editingId = ref('')
const formRef = ref(null)
const form = ref(defaultForm())
const rules = {
  name: [{ required: true, message: '请输入模板名称', trigger: 'blur' }],
  content: [{ required: true, message: '请输入模板内容', trigger: 'blur' }],
}

const detailVisible = ref(false)
const detailLoading = ref(false)
const activeTemplate = ref(null)
const detailValidation = ref(null)

const renderVisible = ref(false)
const rendering = ref(false)
const renderTemplateData = ref(null)
const renderValues = ref({})
const renderResult = ref({})
const drafting = ref(false)
const draftsVisible = ref(false)
const draftsLoading = ref(false)
const drafts = ref({ items: [], total: 0 })
const draftPage = ref(1)
const draftStatus = ref('')
const draftDetailVisible = ref(false)
const draftDetailLoading = ref(false)
const draftDetail = ref(null)
const draftPushVisible = ref(false)
const draftPushSaving = ref(false)
const draftPushDeviceLoading = ref(false)
const draftPushDevices = ref([])
const draftPushResult = ref(null)
const draftPushForm = ref({
  device_ids: [],
  save: true,
  backup: true,
  rollback: false,
})
const renderProfiles = ref([])
const renderProfileId = ref('')
const renderStatistics = ref(null)
const profileImportInput = ref(null)
const profileImporting = ref(false)
const profileSaveVisible = ref(false)
const profileSaving = ref(false)
const profileForm = ref(defaultProfileForm())

const perDeviceVisible = ref(false)
const perDeviceLoading = ref(false)
const perDeviceTemplate = ref(null)
const perDeviceValues = ref({})
const perDeviceIds = ref([])
const perDeviceDevices = ref([])
const perDeviceDevicesLoading = ref(false)
const perDeviceResult = ref({})
const perDeviceActive = ref(null)

const testsVisible = ref(false)
const testsLoading = ref(false)
const testsTemplate = ref(null)
const testItems = ref([])
const testFormVisible = ref(false)
const testSaving = ref(false)
const testForm = ref(defaultTestForm())
const testRunningId = ref('')
const testFailures = ref([])

const historyVisible = ref(false)
const historyLoading = ref(false)
const historyTemplate = ref(null)
const historyLimit = ref(20)
const historyItems = ref([])

const comparisonVisible = ref(false)
const comparisonLoading = ref(false)
const comparisonIds = ref([])
const comparisonParameters = ref('')
const comparisonResult = ref({})
const comparisonActive = ref(null)

const pushVisible = ref(false)
const pushing = ref(false)
const pushTemplate = ref(null)
const pushValues = ref({})
const pushDeviceIds = ref([])
const pushDevices = ref([])
const pushDevicesLoading = ref(false)
const pushSave = ref(false)
const pushBackup = ref(true)
const pushRollback = ref(true)
const pushConfirm = ref(false)
const pushResult = ref({})
const pushRuns = ref([])
const pushRunsLoading = ref(false)

const reviewVisible = ref(false)
const reviewing = ref(false)
const reviewTarget = ref(null)
const reviewAction = ref('approve')
const reviewNote = ref('')

const versionsVisible = ref(false)
const versionsLoading = ref(false)
const versionsTemplate = ref(null)
const versions = ref([])
const diffFrom = ref('')
const diffTo = ref('')
const diffLoading = ref(false)
const diffResult = ref(null)

const reviewsVisible = ref(false)
const reviewsLoading = ref(false)
const reviewsTemplate = ref(null)
const reviewItems = ref([])
const reviewTotal = ref(0)

const RISK_LABELS = { critical: '严重', high: '高', medium: '中', low: '低', none: '无' }
const RISK_LEVELS = ['none', 'low', 'medium', 'high', 'critical']
const REVIEW_ACTION_LABELS = { approved: '通过', rejected: '驳回' }

function reviewActionLabel(action) {
  return REVIEW_ACTION_LABELS[action] || action || '-'
}

function reviewActionType(action) {
  if (action === 'approved') return 'success'
  if (action === 'rejected') return 'danger'
  return 'info'
}
const TEST_STATUS_LABELS = { passed: '通过', failed: '失败', never: '未运行' }
const STATUS_LABELS = {
  draft: '草稿',
  pending_review: '待审批',
  approved: '已通过',
  published: '已发布',
  rejected: '已驳回',
  superseded: '已替代',
  archived: '已归档',
}

const officialCount = computed(() => rows.value.filter(isOfficial).length)
const customCount = computed(() => rows.value.length - officialCount.value)
const averageQuality = computed(() => {
  if (!rows.value.length) return '-'
  const value = rows.value.reduce((sum, row) => sum + Number(row.quality_score || 0), 0) / rows.value.length
  return value.toFixed(1)
})
const vendors = computed(() => [...new Set(rows.value.map((row) => row.vendor).filter(Boolean))])
const categories = computed(() => [...new Set(rows.value.map((row) => row.category).filter(Boolean))])
const renderSchema = computed(() => renderTemplateData.value?.variable_schema || [])
const pushSchema = computed(() => pushTemplate.value?.variable_schema || [])
const perDeviceSchema = computed(() => perDeviceTemplate.value?.variable_schema || [])
const pushHasSecret = computed(() =>
  pushSchema.value.some((field) => field.is_secret || ['password', 'secret'].includes(String(field.type || '').toLowerCase())),
)

function isOfficial(row) {
  return Boolean(row?.is_official) || row?.source_type === 'official'
}

function riskLabel(value) {
  return RISK_LABELS[value] || value || '无'
}

function riskTagType(value) {
  return { critical: 'danger', high: 'danger', medium: 'warning', low: 'info', none: 'info' }[value] || 'info'
}

function testStatusLabel(value) {
  return TEST_STATUS_LABELS[value] || value || '未运行'
}

function testStatusType(value) {
  return { passed: 'success', failed: 'danger' }[value] || 'info'
}

function statusLabel(value) {
  return STATUS_LABELS[value] || value || '草稿'
}

function statusTagType(value) {
  return {
    draft: 'info',
    pending_review: 'warning',
    approved: 'success',
    published: 'success',
    rejected: 'danger',
    superseded: 'info',
    archived: 'info',
  }[value] || 'info'
}

function lifecycleActions(row) {
  if (!canManage.value) return []
  const status = row.status || 'draft'
  const official = isOfficial(row)
  if (official) return []
  const actions = []
  if (status === 'draft') {
    actions.push({ command: 'edit', label: '编辑' })
    actions.push({ command: 'submit', label: '提交审批' })
    actions.push({ command: 'delete', label: '删除', danger: true })
  }
  if (status === 'pending_review') {
    actions.push({ command: 'review', label: '审批' })
  }
  if (status === 'approved') {
    actions.push({ command: 'publish', label: '发布' })
  }
  if (status === 'approved' || status === 'published') {
    actions.push({ command: 'new_version', label: '创建新版本' })
  }
  actions.push({ command: 'versions', label: '版本历史' })
  return actions
}

function handleLifecycle(command, row) {
  const handlers = {
    edit: () => openEditor(row),
    submit: () => submitTemplate(row),
    review: () => openReview(row),
    publish: () => publishTemplate(row),
    new_version: () => createVersion(row),
    versions: () => openVersions(row),
    delete: () => remove(row),
  }
  handlers[command]?.()
}

function formatTime(value) {
  if (!value) return '-'
  return String(value).replace('T', ' ').replace(/\.\d+/, '').replace(/(Z|[+-]\d{2}:?\d{2})$/, '')
}

function defaultProfileForm() {
  return { name: '', description: '', scope: 'private', is_default: false }
}

function defaultTestForm() {
  return {
    name: '',
    parameters: '{}',
    expected_contains: '',
    expected_not_contains: '',
    expected_risk_level: '',
  }
}

function defaultForm() {
  return {
    name: '',
    type: 'Jinja2',
    vendor: '',
    platform_family: '',
    category: '',
    software_version: '',
    description: '',
    content: '',
    rollback: '',
    exampleValuesText: '{}',
    tags: [],
    risk_notes: '',
  }
}

async function load() {
  loading.value = true
  try {
    const data = await listConfigTemplates({
      ...filters.value,
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = data?.items || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function resetVarForm() {
  varForm.value = { id: '', key: '', value: '' }
}

async function openVarsDialog() {
  varsVisible.value = true
  resetVarForm()
  await loadVars()
}

async function loadVars() {
  varsLoading.value = true
  try {
    const data = await listConfigGlobalVars({ keyword: varKeyword.value })
    vars.value = data?.items || []
    varsTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '全局变量加载失败')
  } finally {
    varsLoading.value = false
  }
}

function editVar(row) {
  varForm.value = { id: row.id, key: row.key, value: row.value || '' }
}

async function saveVar() {
  const key = (varForm.value.key || '').trim()
  if (!key) {
    ElMessage.warning('请输入变量名')
    return
  }
  if (!/^[A-Za-z_][A-Za-z0-9_]{0,63}$/.test(key)) {
    ElMessage.warning('变量名只能以字母或下划线开头，且只包含字母、数字和下划线')
    return
  }
  varsSaving.value = true
  try {
    const payload = { key, value: varForm.value.value ?? '' }
    if (varForm.value.id) {
      await updateConfigGlobalVar(varForm.value.id, payload)
      ElMessage.success('全局变量已更新')
    } else {
      await createConfigGlobalVar(payload)
      ElMessage.success('全局变量已新增')
    }
    resetVarForm()
    await loadVars()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '全局变量保存失败')
  } finally {
    varsSaving.value = false
  }
}

async function removeVar(row) {
  try {
    await ElMessageBox.confirm(`确认删除全局变量 ${row.key}？`, '删除全局变量', {
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await deleteConfigGlobalVar(row.id)
    ElMessage.success('全局变量已删除')
    if (varForm.value.id === row.id) resetVarForm()
    await loadVars()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '全局变量删除失败')
  }
}

async function openEditor(row = null) {
  if (row && (row.status || 'draft') !== 'draft') {
    ElMessage.warning('仅草稿状态模板可编辑，请先创建新版本')
    return
  }
  editingId.value = row?.id || ''
  form.value = row
    ? {
        name: row.name || '',
        type: row.type || 'Jinja2',
        vendor: row.vendor || '',
        platform_family: row.platform_family || '',
        category: row.category || '',
        software_version: row.software_version || '',
        description: row.description || '',
        content: '',
        rollback: row.rollback || '',
        exampleValuesText: JSON.stringify(row.example_values || {}, null, 2),
        tags: [...(row.tags || [])],
        risk_notes: row.risk_notes || '',
      }
    : defaultForm()
  editorVisible.value = true
  if (row) {
    const detail = await getConfigTemplate(row.id)
    form.value.content = detail.content || ''
    form.value.rollback = detail.rollback || ''
    form.value.exampleValuesText = JSON.stringify(detail.example_values || {}, null, 2)
    form.value.tags = [...(detail.tags || [])]
    form.value.risk_notes = detail.risk_notes || ''
  }
}

function buildPayload() {
  let exampleValues = {}
  try {
    exampleValues = JSON.parse(form.value.exampleValuesText || '{}')
  } catch {
    throw new Error('示例参数必须是合法 JSON')
  }
  return {
    name: form.value.name,
    type: form.value.type,
    vendor: form.value.vendor,
    platform_family: form.value.platform_family,
    category: form.value.category,
    software_version: form.value.software_version,
    description: form.value.description,
    content: form.value.content,
    rollback: form.value.rollback,
    example_values: exampleValues,
    tags: form.value.tags,
    risk_notes: form.value.risk_notes,
  }
}

async function validateEditor() {
  validating.value = true
  try {
    const result = await validateConfigTemplate({
      content: form.value.content,
      vendor: form.value.vendor,
      platform_family: form.value.platform_family,
      rollback: form.value.rollback,
      example_values: JSON.parse(form.value.exampleValuesText || '{}'),
    })
    if (result.syntax_valid) {
      ElMessage.success(`语法校验通过，共识别 ${(result.required_variables || []).length} 个变量`)
    } else {
      ElMessage.error((result.issues || []).map((item) => item.message).join('；') || '模板校验失败')
    }
  } catch (error) {
    if (error instanceof SyntaxError) ElMessage.error('示例参数必须是合法 JSON')
    else throw error
  } finally {
    validating.value = false
  }
}

async function submit() {
  await formRef.value?.validate()
  let payload
  try {
    payload = buildPayload()
  } catch (error) {
    ElMessage.error(error.message)
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await updateConfigTemplate(editingId.value, payload)
      ElMessage.success('模板已更新')
    } else {
      await createConfigTemplate(payload)
      ElMessage.success('模板已创建')
    }
    editorVisible.value = false
    await load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除草稿模板「${row.name}」？删除后该模板的版本历史不再保留。`, '删除模板', { type: 'warning' })
  await deleteConfigTemplate(row.id)
  ElMessage.success('模板已删除')
  await load()
}

async function submitTemplate(row) {
  await ElMessageBox.confirm(`提交模板「${row.name}」进入审批？提交后模板不可直接修改。`, '提交审批', { type: 'warning' })
  await submitConfigTemplate(row.id)
  ElMessage.success('已提交审批')
  await load()
}

function openReview(row) {
  reviewTarget.value = row
  reviewAction.value = 'approve'
  reviewNote.value = ''
  reviewVisible.value = true
}

async function submitReview() {
  if (reviewAction.value === 'reject' && !reviewNote.value.trim()) {
    ElMessage.error('驳回必须填写原因')
    return
  }
  reviewing.value = true
  try {
    await reviewConfigTemplate(reviewTarget.value.id, {
      action: reviewAction.value,
      note: reviewNote.value.trim(),
    })
    ElMessage.success(reviewAction.value === 'approve' ? '模板已审批通过' : '模板已驳回并回到草稿')
    reviewVisible.value = false
    await load()
  } finally {
    reviewing.value = false
  }
}

async function publishTemplate(row) {
  await ElMessageBox.confirm(
    `发布模板「${row.name}」当前版本？发布后旧版本会标记为已替代。`,
    '发布模板',
    { type: 'warning' },
  )
  await publishConfigTemplate(row.id)
  ElMessage.success('模板已发布')
  await load()
}

async function createVersion(row) {
  let changeSummary = ''
  try {
    const { value } = await ElMessageBox.prompt('填写新版本的变更说明（可选）', '创建新版本', {
      confirmButtonText: '创建',
      cancelButtonText: '取消',
      inputPlaceholder: '如 调整 VLAN 配置命令',
    })
    changeSummary = String(value || '')
  } catch {
    return
  }
  const result = await createConfigTemplateVersion(row.id, { change_summary: changeSummary })
  ElMessage.success(`已创建版本 ${result?.version || ''}，模板回到草稿状态`)
  await load()
}

async function openVersions(row) {
  versionsVisible.value = true
  versionsLoading.value = true
  versionsTemplate.value = row
  versions.value = []
  diffFrom.value = ''
  diffTo.value = ''
  diffResult.value = null
  try {
    const data = await listConfigTemplateVersions(row.id)
    versions.value = data?.items || []
    const current = versions.value.find((item) => item.version === row.current_version)
    diffTo.value = current?.version || versions.value[0]?.version || ''
    const other = versions.value.find((item) => item.version !== diffTo.value)
    diffFrom.value = other?.version || diffTo.value
  } finally {
    versionsLoading.value = false
  }
}

async function openReviews(row) {
  reviewsVisible.value = true
  reviewsLoading.value = true
  reviewsTemplate.value = row
  reviewItems.value = []
  reviewTotal.value = 0
  try {
    const data = await listConfigTemplateReviews(row.id, { limit: 50 })
    reviewItems.value = data?.items || []
    reviewTotal.value = data?.total || 0
  } finally {
    reviewsLoading.value = false
  }
}

async function runVersionDiff() {
  if (!versionsTemplate.value || !diffFrom.value || !diffTo.value) return
  diffLoading.value = true
  try {
    diffResult.value = await diffConfigTemplateVersions(versionsTemplate.value.id, {
      from_version: diffFrom.value,
      to_version: diffTo.value,
    })
  } finally {
    diffLoading.value = false
  }
}

async function copyTemplate(row) {
  let name = ''
  try {
    const result = await ElMessageBox.prompt(
      `复制「${row.name}」为新的自定义草稿模板`,
      '复制模板',
      {
        inputValue: `${row.name || '模板'} - 副本`,
        inputPlaceholder: '新模板名称',
        inputValidator: (value) => (String(value || '').trim() ? true : '请输入模板名称'),
      },
    )
    name = String(result.value || '').trim()
  } catch (error) {
    return
  }
  const result = await copyConfigTemplate(row.id, { name })
  ElMessage.success(`已复制为「${result?.name || name}」`)
  await load()
}

async function toggleFavorite(row) {
  const result = await toggleConfigTemplateFavorite(row.id, !row.is_favorite)
  row.is_favorite = Boolean(result?.favorite)
  row.favorite_count = result?.favorite_count ?? row.favorite_count
  ElMessage.success(result?.favorite ? '已收藏模板' : '已取消收藏')
}

async function exportTemplateRow(row) {
  const blob = await exportConfigTemplate(row.id)
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `template-${row.code || row.id}.json`
  link.click()
  window.URL.revokeObjectURL(url)
}

function triggerImport() {
  importInput.value?.click()
}

async function handleImportFile(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  let payload
  try {
    payload = JSON.parse(await file.text())
  } catch {
    ElMessage.error('导入文件不是有效的 JSON')
    return
  }
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    ElMessage.error('导入文件格式不正确')
    return
  }
  const name = payload.template?.name || payload.name || '导入模板'
  try {
    await ElMessageBox.confirm(`确认导入「${name}」为新的自定义草稿模板？`, '导入模板', { type: 'warning' })
  } catch {
    return
  }
  importing.value = true
  try {
    const result = await importConfigTemplate(payload)
    ElMessage.success(`已导入「${result?.name || name}」`)
    await load()
  } finally {
    importing.value = false
  }
}

async function openDetail(row) {
  detailVisible.value = true
  detailLoading.value = true
  detailValidation.value = null
  try {
    activeTemplate.value = await getConfigTemplate(row.id)
    detailValidation.value = await validateConfigTemplate({
      content: activeTemplate.value.content,
      vendor: activeTemplate.value.vendor,
      platform_family: activeTemplate.value.platform_family,
      rollback: activeTemplate.value.rollback,
      example_values: activeTemplate.value.example_values || {},
    })
  } finally {
    detailLoading.value = false
  }
}

function resetParameterValues(template, target) {
  const values = { ...(template.example_values || {}) }
  for (const field of template.variable_schema || []) {
    if (values[field.name] === undefined && field.default_value !== undefined && field.default_value !== null) {
      values[field.name] = field.default_value
    }
    if (values[field.name] === undefined || values[field.name] === null) {
      if (field.type === 'boolean') values[field.name] = false
      else if (['integer', 'vlan_id', 'asn'].includes(field.type)) values[field.name] = null
      else values[field.name] = ''
    }
  }
  target.value = values
}

function resetRenderValues(template) {
  resetParameterValues(template, renderValues)
}

async function searchPushDevices(keyword = '') {
  pushDevicesLoading.value = true
  try {
    const data = await listDevices({ search: keyword, page_size: 50 })
    pushDevices.value = data?.items || []
  } finally {
    pushDevicesLoading.value = false
  }
}

async function loadPushRuns(templateId) {
  pushRunsLoading.value = true
  try {
    const data = await listConfigTemplatePushRuns(templateId, { limit: 50 })
    pushRuns.value = data?.items || []
  } finally {
    pushRunsLoading.value = false
  }
}

async function openPush(row) {
  pushVisible.value = true
  pushResult.value = {}
  pushDeviceIds.value = []
  pushSave.value = false
  pushBackup.value = true
  pushRollback.value = true
  pushConfirm.value = false
  const template = await getConfigTemplate(row.id)
  pushTemplate.value = template
  resetParameterValues(template, pushValues)
  await Promise.all([searchPushDevices(''), loadPushRuns(row.id)])
}

async function runPush() {
  if (!pushTemplate.value || !pushConfirm.value || !pushDeviceIds.value.length) return
  if (pushHasSecret.value) {
    ElMessage.error('包含敏感参数的模板不支持直接下发')
    return
  }
  pushing.value = true
  try {
    const result = await pushConfigTemplate(pushTemplate.value.id, {
      device_ids: pushDeviceIds.value,
      parameters: pushValues.value,
      save: pushSave.value,
      backup: pushBackup.value,
      rollback: pushRollback.value && pushBackup.value,
      confirm: true,
    })
    pushResult.value = result
    if (result.failed) {
      ElMessage.warning(`下发完成：成功 ${result.succeeded || 0} 台，失败 ${result.failed} 台`)
    } else {
      ElMessage.success(`下发成功 ${result.succeeded || 0} 台`)
    }
    await loadPushRuns(pushTemplate.value.id)
  } finally {
    pushing.value = false
  }
}

async function openRender(row) {
  renderVisible.value = true
  renderResult.value = {}
  renderProfiles.value = []
  renderProfileId.value = ''
  renderStatistics.value = null
  const template = await getConfigTemplate(row.id)
  renderTemplateData.value = template
  resetRenderValues(template)
  await Promise.all([loadRenderProfiles(), loadRenderStatistics()])
}

async function loadRenderProfiles() {
  if (!renderTemplateData.value) return
  try {
    const data = await listConfigTemplateParameterProfiles(renderTemplateData.value.id)
    renderProfiles.value = data?.items || []
  } catch (error) {
    renderProfiles.value = []
  }
}

async function loadRenderStatistics() {
  if (!renderTemplateData.value) return
  try {
    renderStatistics.value = await getConfigTemplateStatistics(renderTemplateData.value.id)
  } catch (error) {
    renderStatistics.value = null
  }
}

function profileLabel(profile) {
  return `${profile.name || profile.id}${profile.is_default ? '（默认）' : ''}`
}

function applyRenderProfile(profileId) {
  const profile = renderProfiles.value.find((item) => item.id === profileId)
  if (!profile) return
  renderValues.value = { ...renderValues.value, ...(profile.values || {}) }
}

function openProfileSave() {
  profileForm.value = {
    ...defaultProfileForm(),
    name: renderTemplateData.value?.name ? `${renderTemplateData.value.name} 参数` : '',
  }
  profileSaveVisible.value = true
}

async function saveRenderProfile() {
  if (!renderTemplateData.value) return
  if (!String(profileForm.value.name || '').trim()) {
    ElMessage.error('请输入方案名称')
    return
  }
  profileSaving.value = true
  try {
    const result = await saveConfigTemplateParameterProfile(renderTemplateData.value.id, {
      name: profileForm.value.name,
      description: profileForm.value.description,
      scope: profileForm.value.scope,
      is_default: profileForm.value.is_default,
      values: renderValues.value,
    })
    profileSaveVisible.value = false
    ElMessage.success('参数方案已保存')
    await loadRenderProfiles()
    renderProfileId.value = result?.id || ''
  } finally {
    profileSaving.value = false
  }
}

async function deleteRenderProfile() {
  if (!renderTemplateData.value || !renderProfileId.value) return
  const profile = renderProfiles.value.find((item) => item.id === renderProfileId.value)
  try {
    await ElMessageBox.confirm(
      `确认删除参数方案「${profile?.name || renderProfileId.value}」？`,
      '删除参数方案',
      { type: 'warning' },
    )
  } catch (error) {
    return
  }
  await deleteConfigTemplateParameterProfile(renderTemplateData.value.id, renderProfileId.value)
  renderProfileId.value = ''
  ElMessage.success('参数方案已删除')
  await loadRenderProfiles()
}

async function exportRenderProfile() {
  if (!renderTemplateData.value || !renderProfileId.value) return
  const profile = renderProfiles.value.find((item) => item.id === renderProfileId.value)
  const blob = await exportConfigTemplateParameterProfile(renderTemplateData.value.id, renderProfileId.value)
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  const safeName = String(profile?.name || renderProfileId.value)
    .replace(/[\\/:*?"<>|\s]+/g, '-')
    .slice(0, 60) || 'profile'
  link.href = url
  link.download = `template-profile-${safeName}.json`
  link.click()
  window.URL.revokeObjectURL(url)
}

function triggerProfileImport() {
  profileImportInput.value?.click()
}

async function handleProfileImport(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || !renderTemplateData.value) return
  let payload
  try {
    payload = JSON.parse(await file.text())
  } catch {
    ElMessage.error('导入文件不是有效的 JSON')
    return
  }
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    ElMessage.error('导入文件格式不正确')
    return
  }
  const profile = payload.profile && typeof payload.profile === 'object' ? payload.profile : payload
  const name = profile.name || '导入参数方案'
  try {
    await ElMessageBox.confirm(
      `确认把「${name}」导入为当前模板的私有参数方案？`,
      '导入参数方案',
      { type: 'warning' },
    )
  } catch {
    return
  }
  profileImporting.value = true
  try {
    const result = await importConfigTemplateParameterProfile(renderTemplateData.value.id, payload)
    ElMessage.success(`已导入参数方案「${result?.name || name}」`)
    await loadRenderProfiles()
    renderProfileId.value = result?.id || ''
    if (result?.id) applyRenderProfile(result.id)
  } finally {
    profileImporting.value = false
  }
}

async function runRender() {
  if (!renderTemplateData.value) return
  rendering.value = true
  try {
    renderResult.value = await renderConfigTemplate(renderTemplateData.value.id, {
      parameters: renderValues.value,
    })
    if (!renderResult.value.success) {
      ElMessage.warning('渲染未通过，请检查参数与模板')
    }
    loadRenderStatistics()
  } finally {
    rendering.value = false
  }
}

async function createTaskDraft() {
  if (!renderTemplateData.value || !renderResult.value.success || drafting.value) return
  drafting.value = true
  try {
    const result = await createConfigTemplateTaskDraft({
      template_id: renderTemplateData.value.id,
      parameters: renderValues.value,
      parameter_profile_id: renderProfileId.value || '',
    })
    ElMessage.success(result?.message || '任务草稿已创建')
  } catch {
    // 请求拦截器已统一提示错误原因。
  } finally {
    drafting.value = false
  }
}

async function openDraftsDialog() {
  draftStatus.value = ''
  draftPage.value = 1
  draftsVisible.value = true
  await loadDrafts()
}

async function loadDrafts() {
  draftsLoading.value = true
  try {
    const data = await listConfigTemplateTaskDrafts({
      status: draftStatus.value || undefined,
      page: draftPage.value,
      page_size: 20,
    })
    drafts.value = { items: data?.items || [], total: data?.total || 0 }
  } catch {
    // 请求拦截器已统一提示错误原因。
  } finally {
    draftsLoading.value = false
  }
}

function reloadDrafts() {
  draftPage.value = 1
  loadDrafts()
}

async function openDraftDetail(row) {
  draftDetail.value = null
  draftDetailVisible.value = true
  draftDetailLoading.value = true
  try {
    draftDetail.value = await getConfigTemplateTaskDraft(row.id)
  } catch {
    draftDetailVisible.value = false
  } finally {
    draftDetailLoading.value = false
  }
}

async function removeDraft(row) {
  try {
    await ElMessageBox.confirm(`删除任务草稿 ${row.template_name || row.template_id}？删除后不可恢复。`, '删除草稿', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteConfigTemplateTaskDraft(row.id)
    ElMessage.success('任务草稿已删除')
    await loadDrafts()
  } catch {
    // 请求拦截器已统一提示错误原因。
  }
}

async function openDraftPush() {
  draftPushResult.value = null
  draftPushForm.value = { device_ids: [], save: true, backup: true, rollback: false }
  draftPushDevices.value = []
  draftPushVisible.value = true
  await searchDraftPushDevices('')
}

async function searchDraftPushDevices(keyword = '') {
  draftPushDeviceLoading.value = true
  try {
    const data = await listDevices({ search: keyword, page_size: 50 })
    draftPushDevices.value = data?.items || []
  } catch {
    // 请求拦截器已统一提示错误原因。
  } finally {
    draftPushDeviceLoading.value = false
  }
}

async function submitDraftPush() {
  if (!draftDetail.value) return
  const deviceIds = draftPushForm.value.device_ids || []
  if (!deviceIds.length) {
    ElMessage.warning('请选择目标设备')
    return
  }
  if (deviceIds.length > 20) {
    ElMessage.warning('单次最多下发 20 台设备')
    return
  }
  try {
    await ElMessageBox.confirm(
      `将按草稿参数向 ${deviceIds.length} 台设备下发配置${draftPushForm.value.save ? '并保存' : ''}，确认继续？`,
      '按草稿下发',
      { type: 'warning' },
    )
  } catch {
    return
  }
  draftPushSaving.value = true
  try {
    draftPushResult.value = await pushConfigTemplateTaskDraft(draftDetail.value.id, {
      device_ids: deviceIds,
      save: draftPushForm.value.save,
      backup: draftPushForm.value.backup,
      rollback: draftPushForm.value.rollback,
      confirm: true,
    })
    const failed = draftPushResult.value?.failed || 0
    if (failed) {
      ElMessage.warning(`下发完成，${failed} 台失败`)
    } else {
      ElMessage.success('下发完成')
    }
    await loadDrafts()
  } catch {
    // 请求拦截器已统一提示错误原因。
  } finally {
    draftPushSaving.value = false
  }
}

async function openPerDevice(row) {
  perDeviceVisible.value = true
  perDeviceResult.value = {}
  perDeviceActive.value = null
  perDeviceIds.value = []
  const template = await getConfigTemplate(row.id)
  perDeviceTemplate.value = template
  resetParameterValues(template, perDeviceValues)
  await searchPerDeviceDevices('')
}

async function searchPerDeviceDevices(keyword = '') {
  perDeviceDevicesLoading.value = true
  try {
    const data = await listDevices({ search: keyword, page_size: 50 })
    perDeviceDevices.value = data?.items || []
  } finally {
    perDeviceDevicesLoading.value = false
  }
}

async function runPerDeviceRender() {
  if (!perDeviceTemplate.value || !perDeviceIds.value.length) return
  perDeviceLoading.value = true
  perDeviceActive.value = null
  try {
    const result = await renderConfigTemplatePerDevice(perDeviceTemplate.value.id, {
      device_ids: perDeviceIds.value,
      parameters: perDeviceValues.value,
    })
    perDeviceResult.value = result || {}
    if (result?.failed_count) {
      ElMessage.warning(`渲染完成：成功 ${result.success_count || 0} 台，失败 ${result.failed_count} 台`)
    } else {
      ElMessage.success(`渲染成功 ${result?.success_count || 0} 台`)
    }
    const firstFailed = (result?.items || []).find((item) => !item.success)
    perDeviceActive.value = firstFailed || (result?.items || [])[0] || null
  } finally {
    perDeviceLoading.value = false
  }
}

function showPerDeviceOutput(row) {
  perDeviceActive.value = row
}

async function openTests(row) {
  testsVisible.value = true
  testsTemplate.value = row
  testItems.value = []
  testFailures.value = []
  testFormVisible.value = false
  await loadTests()
}

async function loadTests() {
  if (!testsTemplate.value) return
  testsLoading.value = true
  try {
    const data = await listConfigTemplateTests(testsTemplate.value.id)
    testItems.value = data?.items || []
  } finally {
    testsLoading.value = false
  }
}

function openTestForm() {
  testForm.value = defaultTestForm()
  testFormVisible.value = true
}

function splitPatterns(value) {
  return String(value || '')
    .split(/[\n;；]/)
    .map((item) => item.trim())
    .filter(Boolean)
}

async function saveTest() {
  if (!testsTemplate.value) return
  if (!String(testForm.value.name || '').trim()) {
    ElMessage.error('请输入用例名称')
    return
  }
  let parameters = {}
  const raw = String(testForm.value.parameters || '').trim()
  if (raw) {
    try {
      parameters = JSON.parse(raw)
    } catch (error) {
      ElMessage.error('参数 JSON 格式不正确')
      return
    }
    if (!parameters || typeof parameters !== 'object' || Array.isArray(parameters)) {
      ElMessage.error('参数必须是 JSON 对象')
      return
    }
  }
  testSaving.value = true
  try {
    await createConfigTemplateTest(testsTemplate.value.id, {
      name: testForm.value.name,
      parameters,
      expected_contains: splitPatterns(testForm.value.expected_contains),
      expected_not_contains: splitPatterns(testForm.value.expected_not_contains),
      expected_risk_level: testForm.value.expected_risk_level,
    })
    testFormVisible.value = false
    ElMessage.success('测试用例已保存')
    await loadTests()
  } finally {
    testSaving.value = false
  }
}

async function runTest(row) {
  if (!testsTemplate.value) return
  testRunningId.value = row.id
  testFailures.value = []
  try {
    const result = await runConfigTemplateTest(testsTemplate.value.id, row.id)
    testFailures.value = result?.failures || []
    if (result?.success) {
      ElMessage.success(`用例「${row.name}」通过`)
    } else {
      ElMessage.warning(`用例「${row.name}」未通过`)
    }
    await loadTests()
  } finally {
    testRunningId.value = ''
  }
}

async function openRenderHistory(row) {
  historyVisible.value = true
  historyTemplate.value = row
  historyItems.value = []
  historyLimit.value = 20
  await loadRenderHistory()
}

async function loadRenderHistory() {
  if (!historyTemplate.value) return
  historyLoading.value = true
  try {
    const data = await listConfigTemplateRenderHistory(historyTemplate.value.id, { limit: historyLimit.value })
    historyItems.value = data?.items || []
  } finally {
    historyLoading.value = false
  }
}

function openComparison() {
  comparisonVisible.value = true
  comparisonResult.value = {}
  comparisonActive.value = null
  comparisonIds.value = []
  comparisonParameters.value = '{}'
}

async function runComparison() {
  if (comparisonIds.value.length < 2) return
  let parameters = {}
  const raw = String(comparisonParameters.value || '').trim()
  if (raw) {
    try {
      parameters = JSON.parse(raw)
    } catch (error) {
      ElMessage.error('参数 JSON 格式不正确')
      return
    }
    if (!parameters || typeof parameters !== 'object' || Array.isArray(parameters)) {
      ElMessage.error('参数必须是 JSON 对象')
      return
    }
  }
  comparisonLoading.value = true
  comparisonActive.value = null
  try {
    const result = await compareConfigTemplates({
      template_ids: comparisonIds.value,
      parameters,
    })
    comparisonResult.value = result || {}
    const firstFailed = (result?.items || []).find((item) => !item.success)
    comparisonActive.value = firstFailed || (result?.items || [])[0] || null
  } finally {
    comparisonLoading.value = false
  }
}

function showComparisonOutput(row) {
  comparisonActive.value = row
}

onMounted(load)
</script>

<style scoped>
.netops-template-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.netops-push-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}

.netops-form-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.netops-template-name {
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-favorite-toggle {
  margin-right: 2px;
  vertical-align: middle;
}

.netops-favorite-toggle .el-icon {
  color: var(--el-color-warning);
}

.netops-template-sub {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.netops-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 12px;
}

.netops-code-input :deep(textarea) {
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
}

.netops-detail-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.netops-section-title {
  margin: 18px 0 10px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.netops-template-pre {
  max-height: 380px;
  margin: 0;
  padding: 14px 16px;
  overflow: auto;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  background: var(--el-fill-color-lighter);
  font-family: Consolas, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
  line-height: 1.65;
  white-space: pre-wrap;
}

.netops-diff-pre {
  max-height: 320px;
  margin-bottom: 12px;
}

.netops-render-layout {
  display: grid;
  grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr);
  gap: 18px;
}

.netops-render-form {
  max-height: 560px;
  overflow: auto;
  padding-right: 6px;
}

.netops-render-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.netops-render-pre {
  max-height: 480px;
  margin-top: 10px;
}

.netops-field-desc {
  width: 100%;
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.netops-dropdown-danger {
  color: var(--el-color-danger);
}

.netops-version-expand {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 8px 12px;
}

.netops-version-expand .netops-template-pre {
  max-height: 240px;
}

.netops-test-form {
  margin-bottom: 12px;
  padding: 12px 12px 2px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
}

@media (max-width: 960px) {
  .netops-render-layout {
    grid-template-columns: 1fr;
  }
}
</style>