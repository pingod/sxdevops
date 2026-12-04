<template>
  <div class="health-panel">
    <div class="section-toolbar">
      <div class="toolbar-head">
        <span class="toolbar-title">AI 模型健康</span>
        <span class="toolbar-desc">按天汇总模型巡检成功率与延迟；探测复用生产 AI 网关，只记录状态、延迟与错误码，不保存提示词或模型输出</span>
      </div>
      <div class="health-toolbar">
        <el-select v-model="windowDays" size="small" style="width: 120px" @change="load">
          <el-option label="最近 7 天" :value="7" />
          <el-option label="最近 30 天" :value="30" />
          <el-option label="最近 90 天" :value="90" />
        </el-select>
        <el-button size="small" :loading="loading" @click="load">刷新</el-button>
        <el-button
          v-if="canManage"
          size="small"
          type="primary"
          :loading="checkingAll"
          @click="checkAll"
        >
          巡检全部
        </el-button>
      </div>
    </div>

    <div class="health-stats">
      <div class="health-stat">
        <span class="health-stat-label">整体状态</span>
        <el-tag size="small" :type="statusType(summary.overall_status)">
          {{ statusLabel(summary.overall_status) }}
        </el-tag>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">受监控模型</span>
        <span class="health-stat-value">{{ summary.monitored_service_count || 0 }} / {{ summary.service_count || 0 }}</span>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">窗口巡检</span>
        <span class="health-stat-value">{{ summary.total_check_count || 0 }} 次</span>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">窗口可用率</span>
        <span class="health-stat-value">{{ formatPercent(summary.availability_percent) }}</span>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">平均延迟</span>
        <span class="health-stat-value">{{ formatLatency(summary.avg_latency_ms) }}</span>
      </div>
    </div>

    <div class="health-hint">
      <el-icon><InfoFilled /></el-icon>
      <span>巡检按钮仅在开启 AI_ENABLED 后可用；未开启时接口返回 403，不会调用任何模型。已停用的模型与 Provider 不参与巡检。</span>
    </div>

    <el-table v-loading="loading" :data="services" stripe size="small" class="console-table">
      <el-table-column label="模型" min-width="220">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.model_name || row.model_code || row.model_id }}</span>
            <span class="netops-device-sub">{{ row.provider_name }} · {{ row.model_code || row.model_id }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="类型" width="96">
        <template #default="{ row }">
          <el-tag size="small" effect="plain">{{ row.model_type }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="当前状态" width="110">
        <template #default="{ row }">
          <el-tag size="small" :type="statusType(row.health_status)">
            {{ statusLabel(row.health_status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="窗口可用率" width="110">
        <template #default="{ row }">
          {{ formatPercent(row.window_availability_percent) }}
        </template>
      </el-table-column>
      <el-table-column label="平均延迟" width="100">
        <template #default="{ row }">
          {{ formatLatency(row.window_avg_latency_ms) }}
        </template>
      </el-table-column>
      <el-table-column label="巡检次数" width="96">
        <template #default="{ row }">
          {{ row.window_check_count || 0 }}
        </template>
      </el-table-column>
      <el-table-column label="最近巡检" width="170">
        <template #default="{ row }">
          {{ row.last_health_check_at || '-' }}
        </template>
      </el-table-column>
      <el-table-column label="时间线" min-width="180">
        <template #default="{ row }">
          <div class="health-timeline">
            <span
              v-for="bucket in row.timeline"
              :key="bucket.bucket_date"
              class="health-bucket"
              :class="`is-${bucket.status}`"
              :title="`${bucket.bucket_date} · ${statusLabel(bucket.status)} · ${bucket.check_count} 次`"
            />
          </div>
        </template>
      </el-table-column>
      <el-table-column v-if="canManage" label="操作" width="90" fixed="right">
        <template #default="{ row }">
          <el-button
            size="small"
            link
            type="primary"
            :loading="checkingId === row.model_id"
            :disabled="!row.enabled || !['chat', 'reasoning', 'embedding'].includes(row.model_type)"
            @click="checkOne(row)"
          >
            巡检
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <div class="health-summary">
      窗口 {{ summary.window_days || windowDays }} 天；时间线每格为一天，灰色表示当日无巡检记录。
    </div>

    <div class="section-toolbar catalog-toolbar">
      <div class="toolbar-head">
        <span class="toolbar-title">语义嵌入</span>
        <span class="toolbar-desc">只读展示语义嵌入引擎状态、已配置 embedding 模型与知识分块向量覆盖；不返回提供商地址或密钥</span>
      </div>
      <div class="health-toolbar">
        <el-button size="small" :loading="embeddingLoading" @click="loadEmbeddingStatus">刷新</el-button>
      </div>
    </div>

    <div class="health-stats">
      <div class="health-stat">
        <span class="health-stat-label">引擎状态</span>
        <el-tag size="small" :type="embeddingStatusType(embedding.engine.status)">
          {{ embedding.engine.status || 'unknown' }}
        </el-tag>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">提供商</span>
        <span class="health-stat-value">{{ embedding.engine.provider || '-' }}</span>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">模型</span>
        <span class="health-stat-value">{{ embedding.engine.model || '-' }}</span>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">维度</span>
        <span class="health-stat-value">{{ embedding.engine.dimensions || '-' }}</span>
      </div>
      <div class="health-stat">
        <span class="health-stat-label">语义覆盖</span>
        <span class="health-stat-value">{{ embeddingCoverage }}%（{{ embedding.chunk_stats.semantic_v2_chunks }}/{{ embedding.chunk_stats.total_chunks }}）</span>
      </div>
    </div>

    <div class="health-hint">
      <el-icon><InfoFilled /></el-icon>
      <span v-if="!embedding.chunk_stats.semantic_column_present">
        语义向量列尚未建立，当前分块不含语义向量；知识检索会回退到关键词或本地向量。
      </span>
      <span v-else>
        活跃分块 {{ embedding.chunk_stats.total_chunks }} 个，语义向量 {{ embedding.chunk_stats.semantic_v2_chunks }} 个，旧版本地向量 {{ embedding.chunk_stats.local_v1_chunks }} 个。
      </span>
    </div>

    <el-table
      v-if="embedding.configured_models.length"
      v-loading="embeddingLoading"
      :data="embedding.configured_models"
      stripe
      size="small"
      class="console-table"
    >
      <el-table-column label="模型" min-width="200">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.name || row.model_code || row.id }}</span>
            <span class="netops-device-sub">{{ row.provider_name }} · {{ row.model_code || row.id }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="启用" width="96">
        <template #default="{ row }">
          <el-tag size="small" :type="row.enabled ? 'success' : 'info'" effect="plain">
            {{ row.enabled ? '已启用' : '已停用' }}
          </el-tag>
        </template>
      </el-table-column>
    </el-table>

    <div class="section-toolbar catalog-toolbar">
      <div class="toolbar-head">
        <span class="toolbar-title">模型目录</span>
        <span class="toolbar-desc">浏览与维护已配置模型的类型、能力、上下文与成本；按租户 ACL 过滤，不返回提供商地址、密钥或租户标识</span>
      </div>
      <div class="health-toolbar">
        <el-input
          v-model="catalogSearch"
          size="small"
          placeholder="搜索名称 / 编码"
          clearable
          style="width: 160px"
          @keyup.enter="applyCatalogFilters"
          @clear="applyCatalogFilters"
        />
        <el-select
          v-model="catalogProvider"
          size="small"
          placeholder="全部提供商"
          clearable
          filterable
          allow-create
          default-first-option
          style="width: 160px"
          @change="applyCatalogFilters"
          @clear="applyCatalogFilters"
        >
          <el-option
            v-for="item in providers"
            :key="item.id"
            :label="`${item.name} (${item.id})`"
            :value="item.id"
          >
            <span>{{ item.name }}</span>
            <span class="provider-option-sub">{{ item.id }}</span>
          </el-option>
        </el-select>
        <el-select
          v-model="catalogType"
          size="small"
          clearable
          placeholder="全部类型"
          style="width: 120px"
          @change="applyCatalogFilters"
        >
          <el-option label="对话" value="chat" />
          <el-option label="推理" value="reasoning" />
          <el-option label="向量" value="embedding" />
        </el-select>
        <el-select
          v-model="catalogEnabled"
          size="small"
          clearable
          placeholder="启用状态"
          style="width: 110px"
          @change="applyCatalogFilters"
        >
          <el-option label="已启用" :value="true" />
          <el-option label="已停用" :value="false" />
        </el-select>
        <el-button size="small" :loading="catalogLoading" @click="loadCatalog">查询</el-button>
        <el-button
          v-if="canManage"
          size="small"
          type="primary"
          @click="openCreate"
        >
          新增模型
        </el-button>
        <el-button
          v-if="preference.model_id && canSetDefault"
          size="small"
          :loading="clearingPreference"
          @click="clearPreference"
        >
          清除默认
        </el-button>
        <el-button size="small" :loading="catalogExporting" @click="exportCatalog">导出</el-button>
      </div>
    </div>

    <el-table
      v-loading="catalogLoading"
      :data="catalogModels"
      stripe
      size="small"
      class="console-table"
    >
      <el-table-column label="模型" min-width="200">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.name || row.model_code || row.id }}</span>
            <span class="netops-device-sub">{{ row.provider_id }} · {{ row.model_code || row.id }}</span>
            <el-tag
              v-if="preference.model_id === row.id"
              size="small"
              type="warning"
              effect="plain"
              class="catalog-cap"
            >
              我的默认
            </el-tag>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="类型" width="88">
        <template #default="{ row }">
          <el-tag size="small" effect="plain">{{ row.model_type }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="能力" min-width="170">
        <template #default="{ row }">
          <el-tag
            v-for="cap in capabilities(row)"
            :key="cap"
            size="small"
            effect="plain"
            class="catalog-cap"
          >
            {{ cap }}
          </el-tag>
          <span v-if="!capabilities(row).length" class="netops-device-sub">-</span>
        </template>
      </el-table-column>
      <el-table-column label="上下文" width="110">
        <template #default="{ row }">{{ formatTokens(row.context_length) }}</template>
      </el-table-column>
      <el-table-column label="成本/1K" width="120">
        <template #default="{ row }">
          {{ formatCost(row.cost_input_per_1k) }} / {{ formatCost(row.cost_output_per_1k) }}
        </template>
      </el-table-column>
      <el-table-column label="优先级" width="84">
        <template #default="{ row }">{{ row.priority }}</template>
      </el-table-column>
      <el-table-column label="启用" width="84">
        <template #default="{ row }">
          <el-tag size="small" :type="row.enabled ? 'success' : 'info'" effect="plain">
            {{ row.enabled ? '已启用' : '已停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="默认" width="72">
        <template #default="{ row }">
          <el-tag v-if="row.is_default" size="small" type="warning" effect="plain">默认</el-tag>
          <span v-else class="netops-device-sub">-</span>
        </template>
      </el-table-column>
      <el-table-column label="健康" width="96">
        <template #default="{ row }">
          <el-tag size="small" :type="statusType(row.health_status)">
            {{ statusLabel(row.health_status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column
        v-if="canManage || canSetDefault"
        label="操作"
        width="250"
        fixed="right"
      >
        <template #default="{ row }">
          <el-button
            v-if="canManage"
            size="small"
            link
            type="primary"
            @click="openEdit(row)"
          >
            编辑
          </el-button>
          <el-button
            v-if="canSetDefault"
            size="small"
            link
            type="primary"
            :loading="preferenceId === row.id"
            :disabled="!row.enabled"
            @click="setAsDefault(row)"
          >
            设为默认
          </el-button>
          <el-button
            v-if="canManage"
            size="small"
            link
            type="primary"
            :loading="accessLoading"
            @click="openAccessControl(row)"
          >
            访问控制
          </el-button>
          <el-button
            v-if="canManage"
            size="small"
            link
            type="primary"
            :loading="deletePreviewId === row.id"
            @click="openDeletePreview(row)"
          >
            删除预检
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <div class="catalog-footer">
      <span class="health-summary">
        共 {{ catalogTotal }} 个模型；目录按当前筛选展示，停用模型仍会显示。我的默认模型：{{ preference.model_name || preference.model_id || '未设置' }}
      </span>
      <el-pagination
        v-if="catalogTotal > catalogPageSize"
        v-model:current-page="catalogPage"
        small
        background
        layout="prev, pager, next"
        :page-size="catalogPageSize"
        :total="catalogTotal"
        @current-change="loadCatalog"
      />
    </div>

    <div class="section-toolbar catalog-toolbar provider-toolbar">
      <div class="toolbar-head">
        <span class="toolbar-title">提供商</span>
        <span class="toolbar-desc">只读展示启用、健康、数据区域与密钥配置；不返回地址或密钥内容</span>
      </div>
    </div>

    <el-table
      :data="providers"
      stripe
      size="small"
      class="console-table"
      empty-text="暂无提供商"
    >
      <el-table-column label="提供商" min-width="180">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.name || row.id }}</span>
            <span class="netops-device-sub">{{ row.id }} · {{ row.provider_type || '-' }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="数据区域" width="100">
        <template #default="{ row }">{{ row.data_region || '-' }}</template>
      </el-table-column>
      <el-table-column label="健康" width="96">
        <template #default="{ row }">
          <el-tag size="small" :type="statusType(row.health_status)">
            {{ statusLabel(row.health_status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="密钥" width="96">
        <template #default="{ row }">
          <el-tag size="small" :type="row.has_api_key ? 'success' : 'info'" effect="plain">
            {{ row.has_api_key ? '已配置' : '未配置' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="row.enabled ? 'success' : 'info'" effect="plain">
            {{ row.enabled ? '已启用' : '已停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="200" fixed="right">
        <template #default="{ row }">
          <el-button size="small" link type="primary" @click="openProviderDetail(row)">
            详情
          </el-button>
          <el-button
            v-if="canManage"
            size="small"
            link
            type="primary"
            @click="openProviderEdit(row)"
          >
            编辑
          </el-button>
          <el-button
            v-if="canManage"
            size="small"
            link
            type="primary"
            @click="openKeyHistory(row)"
          >
            密钥历史
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog
      v-model="providerDetailVisible"
      :title="`提供商详情 · ${providerDetail.name || providerDetail.id || '-'}`"
      width="760px"
    >
      <div v-loading="providerDetailLoading" class="delete-preview">
        <div class="health-hint">
          <el-icon><InfoFilled /></el-icon>
          <span>只展示运行配置、最近健康与引用关系；不返回地址、代理、密钥或审批信息。</span>
        </div>

        <div class="key-history-block">运行配置</div>
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="标识">{{ providerDetail.id || '-' }}</el-descriptions-item>
          <el-descriptions-item label="类型">{{ providerDetail.provider_type || '-' }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag size="small" :type="providerDetail.enabled ? 'success' : 'info'" effect="plain">
              {{ providerDetail.enabled ? '已启用' : '已停用' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="密钥">
            <el-tag size="small" :type="providerDetail.has_api_key ? 'success' : 'info'" effect="plain">
              {{ providerDetail.has_api_key ? '已配置' : '未配置' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="超时">{{ providerDetail.timeout || '-' }} 秒</el-descriptions-item>
          <el-descriptions-item label="最大重试">{{ providerDetail.max_retries ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="数据区域">{{ providerDetail.data_region || '-' }}</el-descriptions-item>
          <el-descriptions-item label="数据分级">{{ providerDetail.allowed_data_classification || '-' }}</el-descriptions-item>
          <el-descriptions-item label="禁止训练确认">{{ providerDetail.no_training_confirmed ? '是' : '否' }}</el-descriptions-item>
          <el-descriptions-item label="数据保留天数">{{ providerDetail.retention_days ?? '未声明' }}</el-descriptions-item>
          <el-descriptions-item label="标签" :span="2">
            <template v-if="providerDetail.tags?.length">
              <el-tag v-for="tag in providerDetail.tags" :key="tag" size="small" effect="plain" class="provider-detail-tag">
                {{ tag }}
              </el-tag>
            </template>
            <span v-else>-</span>
          </el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ providerDetail.created_at || '-' }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ providerDetail.updated_at || '-' }}</el-descriptions-item>
        </el-descriptions>

        <div class="key-history-block">最近健康</div>
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="状态">
            <el-tag size="small" :type="statusType(providerDetail.health_status)">
              {{ statusLabel(providerDetail.health_status) }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="最近巡检">{{ providerDetail.last_health_check_at || '-' }}</el-descriptions-item>
          <el-descriptions-item label="最近成功">{{ providerDetail.last_success_at || '-' }}</el-descriptions-item>
          <el-descriptions-item label="最近错误">{{ providerDetail.last_error_code || '-' }}</el-descriptions-item>
          <el-descriptions-item label="错误时间" :span="2">{{ providerDetail.last_error_at || '-' }}</el-descriptions-item>
        </el-descriptions>

        <template v-if="canManage">
          <div class="key-history-block">引用关系</div>
          <div class="provider-reference-summary">
            <span>模型 {{ providerPreview.model_count }} 个 · 场景路由 {{ providerPreview.route_count }} 条</span>
            <el-tag size="small" :type="providerPreview.can_delete ? 'success' : 'warning'" effect="plain">
              {{ providerPreview.can_delete ? '无引用，可删除' : '存在引用，暂不可删除' }}
            </el-tag>
          </div>
          <el-table :data="providerPreview.models" size="small" class="console-table" empty-text="暂无关联模型">
            <el-table-column prop="id" label="模型标识" min-width="140" />
            <el-table-column prop="name" label="模型名称" min-width="160" />
            <el-table-column label="状态" width="90">
              <template #default="{ row }">{{ row.enabled ? '已启用' : '已停用' }}</template>
            </el-table-column>
          </el-table>
          <el-table :data="providerPreview.routes" size="small" class="console-table" empty-text="暂无场景路由">
            <el-table-column prop="scene" label="场景" width="140" />
            <el-table-column prop="model_id" label="主模型" min-width="140" />
            <el-table-column prop="fallback_model_id" label="回退模型" min-width="140" />
          </el-table>
        </template>
      </div>
      <template #footer>
        <el-button size="small" @click="providerDetailVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="providerEditVisible" title="编辑提供商配置" width="560px">
      <el-form label-width="130px">
        <el-form-item label="名称" required>
          <el-input v-model="providerEditForm.name" maxlength="128" placeholder="提供商名称" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="providerEditForm.enabled" />
        </el-form-item>
        <el-form-item label="超时（秒）">
          <el-input-number v-model="providerEditForm.timeout" :min="1" :max="600" controls-position="right" />
        </el-form-item>
        <el-form-item label="最大重试">
          <el-input-number v-model="providerEditForm.max_retries" :min="0" :max="10" controls-position="right" />
        </el-form-item>
        <el-form-item label="数据区域">
          <el-input v-model="providerEditForm.data_region" maxlength="64" placeholder="例如 cn / global；留空记为 unknown" />
        </el-form-item>
        <el-form-item label="数据分级">
          <el-select v-model="providerEditForm.allowed_data_classification" style="width: 100%">
            <el-option label="PUBLIC" value="PUBLIC" />
            <el-option label="INTERNAL" value="INTERNAL" />
            <el-option label="CONFIDENTIAL" value="CONFIDENTIAL" />
          </el-select>
        </el-form-item>
        <el-form-item label="禁止训练确认">
          <el-switch v-model="providerEditForm.no_training_confirmed" />
        </el-form-item>
        <el-form-item label="数据保留天数">
          <el-input-number
            v-model="providerEditForm.retention_days"
            :min="0"
            :max="3650"
            controls-position="right"
            placeholder="留空表示未声明"
          />
        </el-form-item>
        <el-form-item label="标签">
          <el-input v-model="providerEditForm.tags" maxlength="1024" placeholder="逗号分隔，最多 32 个" />
        </el-form-item>
      </el-form>
      <div class="health-hint">
        <el-icon><InfoFilled /></el-icon>
        <span>这里只维护运行配置；地址、代理、密钥与审批信息不在此修改，也不会返回。</span>
      </div>
      <template #footer>
        <el-button size="small" @click="providerEditVisible = false">取消</el-button>
        <el-button size="small" type="primary" :loading="providerEditSaving" @click="saveProviderEdit">
          保存
        </el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="keyHistoryVisible"
      :title="`密钥历史 · ${keyHistory.provider_name || keyHistory.provider_id || '-'}`"
      width="720px"
    >
      <div v-loading="keyHistoryLoading" class="delete-preview">
        <div class="health-hint">
          <el-icon><InfoFilled /></el-icon>
          <span>仅展示密钥版本与操作轨迹，不返回密钥明文、密文或掩码值。</span>
        </div>

        <div class="key-history-block">密钥版本</div>
        <el-table
          :data="keyHistory.versions"
          size="small"
          class="console-table"
          empty-text="暂无密钥版本记录"
        >
          <el-table-column label="版本" width="80">
            <template #default="{ row }">{{ row.key_version ?? '-' }}</template>
          </el-table-column>
          <el-table-column label="状态" width="96">
            <template #default="{ row }">
              <el-tag size="small" :type="keyStatusType(row.status)" effect="plain">
                {{ keyStatusLabel(row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="created_by" label="创建人" width="110" />
          <el-table-column prop="created_at" label="创建时间" min-width="160" />
          <el-table-column prop="retired_at" label="退役时间" min-width="160" />
          <el-table-column prop="invalidated_at" label="失效时间" min-width="160" />
          <el-table-column label="密文保留" width="90">
            <template #default="{ row }">
              {{ row.ciphertext_retained ? '是' : '否' }}
            </template>
          </el-table-column>
        </el-table>

        <div class="key-history-block">审计轨迹</div>
        <el-table
          :data="keyHistory.audit"
          size="small"
          class="console-table"
          empty-text="暂无审计记录"
        >
          <el-table-column label="版本" width="80">
            <template #default="{ row }">{{ row.key_version ?? '-' }}</template>
          </el-table-column>
          <el-table-column label="动作" width="96">
            <template #default="{ row }">{{ keyActionLabel(row.action) }}</template>
          </el-table-column>
          <el-table-column prop="actor" label="操作人" width="110" />
          <el-table-column prop="reason_code" label="原因" width="130" />
          <el-table-column prop="created_at" label="时间" min-width="160" />
        </el-table>
      </div>
      <template #footer>
        <el-button size="small" @click="keyHistoryVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="deletePreviewVisible" title="模型删除预检" width="560px">
      <div v-loading="deletePreviewLoading" class="delete-preview">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="模型">
            {{ deletePreview.model_name || deletePreview.model_id || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="编码">
            {{ deletePreview.model_code || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="路由引用">
            {{ deletePreview.route_count ?? 0 }}
          </el-descriptions-item>
          <el-descriptions-item label="历史消息">
            {{ deletePreview.message_count ?? 0 }}
          </el-descriptions-item>
          <el-descriptions-item label="结论">
            <el-tag size="small" :type="deletePreview.can_delete ? 'success' : 'warning'">
              {{ deletePreview.can_delete ? '无依赖，可删除' : '存在依赖，建议停用' }}
            </el-tag>
          </el-descriptions-item>
        </el-descriptions>

        <el-table
          v-if="deletePreview.routes?.length"
          :data="deletePreview.routes"
          size="small"
          class="console-table delete-preview-routes"
        >
          <el-table-column prop="scene" label="场景" min-width="140" />
          <el-table-column prop="model_id" label="主模型" min-width="140" />
          <el-table-column label="回退模型" min-width="140">
            <template #default="{ row }">{{ row.fallback_model_id || '-' }}</template>
          </el-table-column>
        </el-table>

        <div class="health-hint">
          <el-icon><InfoFilled /></el-icon>
          <span>预检只读取依赖信息；无路由与历史消息引用时可删除，存在引用时应改为停用以保留溯源。</span>
        </div>
      </div>
      <template #footer>
        <el-button size="small" @click="deletePreviewVisible = false">关闭</el-button>
        <el-button
          size="small"
          type="danger"
          :disabled="!deletePreview.can_delete"
          :loading="deletePreviewDeleting"
          @click="confirmDeleteModel"
        >
          删除模型
        </el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="editVisible"
      :title="editModelId ? '编辑模型' : '新增模型'"
      width="640px"
    >
      <div v-loading="editSaving" class="delete-preview">
        <el-form label-width="110px" size="small">
          <el-row :gutter="12">
            <el-col v-if="!editModelId" :span="12">
              <el-form-item label="提供商标识">
                <el-select
                  v-model="editForm.provider_id"
                  filterable
                  allow-create
                  default-first-option
                  placeholder="选择或填写提供商"
                  style="width: 100%"
                >
                  <el-option
                    v-for="item in providers"
                    :key="item.id"
                    :label="`${item.name} (${item.id})`"
                    :value="item.id"
                  />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="名称">
                <el-input v-model="editForm.name" maxlength="128" />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="模型编码">
                <el-input v-model="editForm.model_code" maxlength="256" />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="显示名称">
                <el-input v-model="editForm.display_name" maxlength="128" />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="类型">
                <el-select v-model="editForm.model_type" style="width: 100%">
                  <el-option
                    v-for="item in MODEL_TYPES"
                    :key="item"
                    :label="item"
                    :value="item"
                  />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="上下文">
                <el-input-number
                  v-model="editForm.context_length"
                  :min="1024"
                  :step="1024"
                  controls-position="right"
                  style="width: 100%"
                />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="最大输出">
                <el-input-number
                  v-model="editForm.max_output_tokens"
                  :min="128"
                  :step="128"
                  controls-position="right"
                  style="width: 100%"
                />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="默认最大 Tokens">
                <el-input-number
                  v-model="editForm.default_max_tokens"
                  :min="1"
                  :step="256"
                  controls-position="right"
                  style="width: 100%"
                />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="默认温度">
                <el-input-number
                  v-model="editForm.default_temperature"
                  :min="0"
                  :max="2"
                  :step="0.1"
                  :precision="2"
                  controls-position="right"
                  style="width: 100%"
                />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="优先级">
                <el-input-number
                  v-model="editForm.priority"
                  :min="1"
                  :step="1"
                  controls-position="right"
                  style="width: 100%"
                />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="输入成本/1K">
                <el-input-number
                  v-model="editForm.cost_input_per_1k"
                  :min="0"
                  :step="0.001"
                  :precision="4"
                  controls-position="right"
                  style="width: 100%"
                />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="输出成本/1K">
                <el-input-number
                  v-model="editForm.cost_output_per_1k"
                  :min="0"
                  :step="0.001"
                  :precision="4"
                  controls-position="right"
                  style="width: 100%"
                />
              </el-form-item>
            </el-col>
          </el-row>
          <el-form-item label="状态">
            <el-switch v-model="editForm.enabled" active-text="启用" inactive-text="停用" />
            <span class="edit-switch-gap" />
            <el-switch v-model="editForm.is_default" active-text="全局默认" inactive-text="非默认" />
          </el-form-item>
          <el-form-item label="能力">
            <el-checkbox v-model="editForm.thinking_supported">推理</el-checkbox>
            <el-checkbox v-model="editForm.tool_call_supported">工具调用</el-checkbox>
            <el-checkbox v-model="editForm.json_supported">JSON</el-checkbox>
            <el-checkbox v-model="editForm.stream_supported">流式</el-checkbox>
          </el-form-item>
        </el-form>
        <div class="health-hint">
          <el-icon><InfoFilled /></el-icon>
          <span>设为全局默认会清除其他模型的默认位；停用后对话与场景路由不会再选用该模型。</span>
        </div>
      </div>
      <template #footer>
        <el-button size="small" @click="editVisible = false">取消</el-button>
        <el-button size="small" type="primary" :loading="editSaving" @click="saveEdit">
          保存
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="accessVisible" title="模型访问控制" width="620px">
      <div v-loading="accessLoading" class="delete-preview">
        <div class="health-hint">
          <el-icon><InfoFilled /></el-icon>
          <span v-if="accessOpenToAll">
            当前租户未配置访问控制，模型对所有账号可见；新增条目后将按角色、用户或租户放行。
          </span>
          <span v-else>
            当前租户已配置访问控制，仅显式允许且主体匹配的账号可见。
          </span>
        </div>

        <el-table
          v-if="accessEntries.length"
          :data="accessEntries"
          size="small"
          class="console-table"
        >
          <el-table-column label="主体类型" width="110">
            <template #default="{ row }">
              <el-tag size="small" effect="plain">{{ subjectTypeLabel(row.subject_type) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="subject_id" label="主体" min-width="140" />
          <el-table-column label="允许" width="90">
            <template #default="{ row }">
              <el-tag size="small" :type="row.allow_access ? 'success' : 'danger'" effect="plain">
                {{ row.allow_access ? '允许' : '拒绝' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="created_by" label="操作人" width="110" />
          <el-table-column prop="created_at" label="更新时间" min-width="170" />
          <el-table-column label="操作" width="80" fixed="right">
            <template #default="{ row }">
              <el-button
                size="small"
                link
                type="danger"
                :loading="accessRemovingId === `${row.subject_type}:${row.subject_id}`"
                @click="removeAccess(row)"
              >
                移除
              </el-button>
            </template>
          </el-table-column>
        </el-table>

        <el-divider content-position="left">新增或更新条目</el-divider>
        <div class="access-form">
          <el-select v-model="accessForm.subject_type" size="small" style="width: 100px">
            <el-option label="角色" value="role" />
            <el-option label="用户" value="user" />
            <el-option label="租户" value="tenant" />
          </el-select>
          <el-input
            v-model="accessForm.subject_id"
            size="small"
            placeholder="角色编码 / 用户名 / 租户标识"
            style="flex: 1; min-width: 180px"
          />
          <el-switch
            v-model="accessForm.allow_access"
            size="small"
            active-text="允许"
            inactive-text="拒绝"
          />
          <el-button size="small" type="primary" :loading="accessSaving" @click="saveAccess">
            保存
          </el-button>
        </div>
      </div>
      <template #footer>
        <el-button size="small" @click="accessVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  clearAiModelPreference,
  createAiModel,
  deleteAiModel,
  deleteAiModelAccess,
  exportAiModels,
  getAiModelAccess,
  getAiModelDeletePreview,
  getAiModelHealthSummary,
  getAiModelPreference,
  getAiModels,
  getAiProvider,
  getAiProviderDeletePreview,
  getAiProviderHealth,
  getAiProviderKeyHistory,
  getAiProviders,
  getAiSemanticEmbeddingStatus,
  setAiModelAccess,
  setAiModelPreference,
  updateAiModel,
  updateAiProvider,
  runAiModelHealthCheck,
  runAiModelHealthCheckAll,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

defineProps({
  canManage: { type: Boolean, default: false },
})

const authStore = useAuthStore()
const canSetDefault = computed(() => authStore.hasPermission('aiops.chat.analyze'))
const canUseChat = computed(() => authStore.hasPermission('aiops.chat.view'))

const windowDays = ref(30)
const loading = ref(false)
const checkingAll = ref(false)
const checkingId = ref('')
const summary = reactive({
  window_days: 30,
  overall_status: 'unknown',
  service_count: 0,
  monitored_service_count: 0,
  total_check_count: 0,
  availability_percent: null,
  avg_latency_ms: null,
  services: [],
})

const services = computed(() => summary.services || [])

const catalogLoading = ref(false)
const catalogModels = ref([])
const catalogTotal = ref(0)
const catalogPage = ref(1)
const catalogPageSize = 50
const catalogSearch = ref('')
const catalogProvider = ref('')
const catalogType = ref('')
const catalogEnabled = ref(null)
const providers = ref([])
const providerEditVisible = ref(false)
const providerEditSaving = ref(false)
const providerEditId = ref('')
const providerEditForm = reactive({
  name: '',
  enabled: true,
  timeout: 30,
  max_retries: 3,
  data_region: 'unknown',
  allowed_data_classification: 'PUBLIC',
  no_training_confirmed: false,
  retention_days: null,
  tags: '',
})
const providerDetailVisible = ref(false)
const providerDetailLoading = ref(false)
const providerDetail = reactive({
  id: '',
  name: '',
  provider_type: '',
  enabled: false,
  timeout: 0,
  max_retries: 0,
  data_region: '',
  allowed_data_classification: '',
  no_training_confirmed: false,
  retention_days: null,
  tags: [],
  has_api_key: false,
  created_at: '',
  updated_at: '',
  health_status: 'unknown',
  last_health_check_at: '',
  last_success_at: '',
  last_error_code: '',
  last_error_at: '',
})
const providerPreview = reactive({
  model_count: 0,
  models: [],
  route_count: 0,
  routes: [],
  can_delete: false,
})
const keyHistoryVisible = ref(false)
const keyHistoryLoading = ref(false)
const keyHistory = reactive({
  provider_id: '',
  provider_name: '',
  versions: [],
  audit: [],
})

const embeddingLoading = ref(false)
const embedding = reactive({
  engine: {
    provider: '',
    status: 'unknown',
    model: '',
    dimensions: 0,
    version: '',
    contract_verified: false,
    cooling_down: false,
    available: false,
  },
  configured_models: [],
  chunk_stats: {
    total_chunks: 0,
    semantic_v2_chunks: 0,
    local_v1_chunks: 0,
    semantic_coverage_percent: 0,
    semantic_column_present: false,
  },
})

const embeddingCoverage = computed(() => embedding.chunk_stats.semantic_coverage_percent ?? 0)

function embeddingStatusType(value) {
  if (value === 'ready') return 'success'
  if (value === 'misconfigured' || value === 'degraded') return 'warning'
  return 'info'
}

const preferenceId = ref('')
const clearingPreference = ref(false)
const catalogExporting = ref(false)
const preference = reactive({ model_id: '', model_name: '', model_code: '' })

const accessVisible = ref(false)
const accessLoading = ref(false)
const accessSaving = ref(false)
const accessRemovingId = ref('')
const accessModel = ref(null)
const accessOpenToAll = ref(true)
const accessEntries = ref([])
const accessForm = reactive({ subject_type: 'role', subject_id: '', allow_access: true })

const SUBJECT_TYPE_LABELS = { role: '角色', user: '用户', tenant: '租户' }

function subjectTypeLabel(value) {
  return SUBJECT_TYPE_LABELS[value] || value || '-'
}

const deletePreviewVisible = ref(false)
const deletePreviewLoading = ref(false)
const deletePreviewDeleting = ref(false)
const deletePreviewId = ref('')
const deletePreview = reactive({
  model_id: '',
  model_name: '',
  model_code: '',
  route_count: 0,
  routes: [],
  message_count: 0,
  can_delete: true,
})

const MODEL_TYPES = ['chat', 'reasoning', 'embedding', 'rerank']
const editVisible = ref(false)
const editSaving = ref(false)
const editModelId = ref('')
const editForm = reactive({
  provider_id: '',
  name: '',
  display_name: '',
  model_code: '',
  model_type: 'chat',
  context_length: 131072,
  max_output_tokens: 16384,
  default_max_tokens: 4096,
  default_temperature: 0.7,
  priority: 10,
  cost_input_per_1k: 0,
  cost_output_per_1k: 0,
  enabled: true,
  is_default: false,
  thinking_supported: false,
  tool_call_supported: true,
  json_supported: true,
  stream_supported: true,
})

const CAPABILITY_LABELS = [
  ['thinking_supported', '推理'],
  ['tool_call_supported', '工具调用'],
  ['json_supported', 'JSON'],
  ['stream_supported', '流式'],
]

function capabilities(row) {
  return CAPABILITY_LABELS.filter(([key]) => row[key]).map(([, label]) => label)
}

function formatTokens(value) {
  const tokens = Number(value) || 0
  if (tokens >= 1000000) return `${(tokens / 1000000).toFixed(1)}M`
  if (tokens >= 1000) return `${Math.round(tokens / 1000)}K`
  return String(tokens)
}

function formatCost(value) {
  const cost = Number(value) || 0
  return cost ? cost.toFixed(4).replace(/0+$/, '').replace(/\.$/, '') : '0'
}

const STATUS_LABELS = {
  healthy: '健康',
  degraded: '降级',
  unhealthy: '异常',
  unknown: '未知',
  disabled: '已停用',
  not_supported: '不支持',
}

function statusLabel(value) {
  return STATUS_LABELS[value] || value || '未知'
}

function statusType(value) {
  if (value === 'healthy') return 'success'
  if (value === 'degraded') return 'warning'
  if (value === 'unhealthy') return 'danger'
  return 'info'
}

function formatPercent(value) {
  return value === null || value === undefined ? '-' : `${value}%`
}

function formatLatency(value) {
  return value === null || value === undefined ? '-' : `${value} ms`
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || error?.response?.data?.message || error?.message || fallback
}

async function load() {
  loading.value = true
  try {
    const data = await getAiModelHealthSummary({ window_days: windowDays.value })
    Object.assign(summary, data || {})
    if (data?.window_days) windowDays.value = data.window_days
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载模型健康汇总失败'))
  } finally {
    loading.value = false
  }
}

async function checkAll() {
  checkingAll.value = true
  try {
    const result = await runAiModelHealthCheckAll()
    ElMessage.success(`巡检完成：受检 ${result?.checked || 0} 个，异常 ${result?.unhealthy || 0} 个`)
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '执行模型巡检失败'))
  } finally {
    checkingAll.value = false
  }
}

async function checkOne(row) {
  checkingId.value = row.model_id
  try {
    const result = await runAiModelHealthCheck(row.model_id)
    if (result?.success) {
      ElMessage.success(`${row.model_name || row.model_id} 巡检通过（${result.latency_ms} ms）`)
    } else {
      ElMessage.warning(`${row.model_name || row.model_id} 巡检未通过：${result?.error_code || result?.message || '未知原因'}`)
    }
    await load()
  } catch (error) {
    ElMessage.error(errorMessage(error, '执行模型巡检失败'))
  } finally {
    checkingId.value = ''
  }
}

function applyCatalogFilters() {
  catalogPage.value = 1
  loadCatalog()
}

async function loadPreference() {
  if (!canUseChat.value) return
  try {
    const data = await getAiModelPreference()
    Object.assign(preference, {
      model_id: data?.model_id || '',
      model_name: data?.model_name || '',
      model_code: data?.model_code || '',
    })
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载默认模型失败'))
  }
}

async function exportCatalog() {
  catalogExporting.value = true
  try {
    const params = {}
    if (catalogSearch.value.trim()) params.search = catalogSearch.value.trim()
    if (catalogProvider.value.trim()) params.provider_id = catalogProvider.value.trim()
    if (catalogType.value) params.model_type = catalogType.value
    if (catalogEnabled.value !== null && catalogEnabled.value !== '') {
      params.enabled = catalogEnabled.value
    }
    const blob = await exportAiModels(params)
    const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, '')
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `ai-models-${stamp}.csv`
    link.click()
    window.URL.revokeObjectURL(url)
    ElMessage.success('模型目录已导出')
  } catch (error) {
    ElMessage.error(errorMessage(error, '导出模型目录失败'))
  } finally {
    catalogExporting.value = false
  }
}

async function clearPreference() {
  try {
    await ElMessageBox.confirm(
      '清除后对话将回到系统场景路由，确定清除我的默认模型？',
      '清除默认模型',
      { type: 'warning', confirmButtonText: '清除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  clearingPreference.value = true
  try {
    await clearAiModelPreference()
    ElMessage.success('已清除个人默认模型')
    await loadPreference()
  } catch (error) {
    ElMessage.error(errorMessage(error, '清除默认模型失败'))
  } finally {
    clearingPreference.value = false
  }
}

async function setAsDefault(row) {
  preferenceId.value = row.id
  try {
    await setAiModelPreference({ model_id: row.id })
    ElMessage.success(`已将 ${row.name || row.id} 设为我的默认模型`)
    await loadPreference()
  } catch (error) {
    ElMessage.error(errorMessage(error, '设置默认模型失败'))
  } finally {
    preferenceId.value = ''
  }
}

async function loadAccess() {
  if (!accessModel.value) return
  accessLoading.value = true
  try {
    const data = await getAiModelAccess(accessModel.value.id)
    accessEntries.value = data?.entries || []
    accessOpenToAll.value = Boolean(data?.open_to_all)
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载访问控制失败'))
  } finally {
    accessLoading.value = false
  }
}

async function openAccessControl(row) {
  accessModel.value = row
  accessForm.subject_id = ''
  accessVisible.value = true
  await loadAccess()
}

async function removeAccess(row) {
  const key = `${row.subject_type}:${row.subject_id}`
  try {
    await ElMessageBox.confirm(
      `确定移除 ${subjectTypeLabel(row.subject_type)} ${row.subject_id} 的访问控制条目？移除后该主体将回到默认可见性判断。`,
      '移除访问控制',
      { type: 'warning', confirmButtonText: '移除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  accessRemovingId.value = key
  try {
    await deleteAiModelAccess(accessModel.value.id, {
      subject_type: row.subject_type,
      subject_id: row.subject_id,
    })
    ElMessage.success('访问控制条目已移除')
    await loadAccess()
    await loadCatalog()
  } catch (error) {
    ElMessage.error(errorMessage(error, '移除访问控制失败'))
  } finally {
    accessRemovingId.value = ''
  }
}

async function saveAccess() {
  const subjectId = accessForm.subject_id.trim()
  if (!subjectId) {
    ElMessage.warning('请填写主体标识')
    return
  }
  accessSaving.value = true
  try {
    await setAiModelAccess(accessModel.value.id, {
      subject_type: accessForm.subject_type,
      subject_id: subjectId,
      allow_access: accessForm.allow_access,
    })
    ElMessage.success('访问控制已保存')
    accessForm.subject_id = ''
    await loadAccess()
    await loadCatalog()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存访问控制失败'))
  } finally {
    accessSaving.value = false
  }
}

async function loadEmbeddingStatus() {
  embeddingLoading.value = true
  try {
    const data = await getAiSemanticEmbeddingStatus()
    if (data?.engine) Object.assign(embedding.engine, data.engine)
    if (data?.chunk_stats) Object.assign(embedding.chunk_stats, data.chunk_stats)
    embedding.configured_models = data?.configured_models || []
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载语义嵌入状态失败'))
  } finally {
    embeddingLoading.value = false
  }
}

async function openDeletePreview(row) {
  deletePreviewId.value = row.id
  deletePreviewVisible.value = true
  deletePreviewLoading.value = true
  Object.assign(deletePreview, {
    model_id: row.id,
    model_name: row.name,
    model_code: row.model_code,
    route_count: 0,
    routes: [],
    message_count: 0,
    can_delete: true,
  })
  try {
    const data = await getAiModelDeletePreview(row.id)
    Object.assign(deletePreview, data || {})
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载删除预检失败'))
  } finally {
    deletePreviewLoading.value = false
    deletePreviewId.value = ''
  }
}

async function confirmDeleteModel() {
  if (!deletePreview.can_delete || !deletePreview.model_id) return
  const label = deletePreview.model_name || deletePreview.model_code || deletePreview.model_id
  try {
    await ElMessageBox.confirm(
      `确认物理删除模型「${label}」？该操作不可恢复，历史引用与场景路由需已清空。`,
      '删除模型',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  deletePreviewDeleting.value = true
  try {
    await deleteAiModel(deletePreview.model_id)
    ElMessage.success('模型已删除')
    deletePreviewVisible.value = false
    await loadCatalog()
    await loadPreference()
  } catch (error) {
    ElMessage.error(errorMessage(error, '删除模型失败'))
  } finally {
    deletePreviewDeleting.value = false
  }
}

function resetEditForm(overrides = {}) {
  Object.assign(editForm, {
    provider_id: '',
    name: '',
    display_name: '',
    model_code: '',
    model_type: 'chat',
    context_length: 131072,
    max_output_tokens: 16384,
    default_max_tokens: 4096,
    default_temperature: 0.7,
    priority: 10,
    cost_input_per_1k: 0,
    cost_output_per_1k: 0,
    enabled: true,
    is_default: false,
    thinking_supported: false,
    tool_call_supported: true,
    json_supported: true,
    stream_supported: true,
    ...overrides,
  })
}

function openCreate() {
  editModelId.value = ''
  resetEditForm()
  editVisible.value = true
}

function openEdit(row) {
  editModelId.value = row.id
  resetEditForm({
    name: row.name || '',
    display_name: row.display_name || '',
    model_code: row.model_code || '',
    model_type: row.model_type || 'chat',
    context_length: Number(row.context_length) || 1024,
    max_output_tokens: Number(row.max_output_tokens) || 128,
    default_max_tokens: Number(row.default_max_tokens) || 1,
    default_temperature: Number(row.default_temperature) || 0,
    priority: Number(row.priority) || 1,
    cost_input_per_1k: Number(row.cost_input_per_1k) || 0,
    cost_output_per_1k: Number(row.cost_output_per_1k) || 0,
    enabled: Boolean(row.enabled),
    is_default: Boolean(row.is_default),
    thinking_supported: Boolean(row.thinking_supported),
    tool_call_supported: Boolean(row.tool_call_supported),
    json_supported: Boolean(row.json_supported),
    stream_supported: Boolean(row.stream_supported),
  })
  editVisible.value = true
}

async function saveEdit() {
  const creating = !editModelId.value
  if (creating && !editForm.provider_id.trim()) {
    ElMessage.warning('提供商标识不能为空')
    return
  }
  if (!editForm.name.trim()) {
    ElMessage.warning('名称不能为空')
    return
  }
  if (!editForm.model_code.trim()) {
    ElMessage.warning('模型编码不能为空')
    return
  }
  const body = {
    name: editForm.name.trim(),
    display_name: editForm.display_name.trim(),
    model_code: editForm.model_code.trim(),
    model_type: editForm.model_type,
    context_length: editForm.context_length,
    max_output_tokens: editForm.max_output_tokens,
    default_max_tokens: editForm.default_max_tokens,
    default_temperature: editForm.default_temperature,
    priority: editForm.priority,
    cost_input_per_1k: editForm.cost_input_per_1k,
    cost_output_per_1k: editForm.cost_output_per_1k,
    enabled: editForm.enabled,
    is_default: editForm.is_default,
    thinking_supported: editForm.thinking_supported,
    tool_call_supported: editForm.tool_call_supported,
    json_supported: editForm.json_supported,
    stream_supported: editForm.stream_supported,
  }
  editSaving.value = true
  try {
    if (creating) {
      await createAiModel({ provider_id: editForm.provider_id.trim(), ...body })
      ElMessage.success('模型已创建')
      catalogPage.value = 1
    } else {
      await updateAiModel(editModelId.value, body)
      ElMessage.success('模型已更新')
    }
    editVisible.value = false
    await loadCatalog()
    if (!creating && preference.model_id === editModelId.value) await loadPreference()
  } catch (error) {
    ElMessage.error(errorMessage(error, creating ? '创建模型失败' : '更新模型失败'))
  } finally {
    editSaving.value = false
  }
}

const KEY_STATUS_LABELS = { active: '使用中', retired: '已退役', invalidated: '已失效' }

function keyStatusLabel(value) {
  return KEY_STATUS_LABELS[value] || value || '-'
}

function keyStatusType(value) {
  if (value === 'active') return 'success'
  if (value === 'invalidated') return 'danger'
  return 'info'
}

const KEY_ACTION_LABELS = {
  create: '创建',
  rotate: '轮换',
  invalidate: '失效',
  retire: '退役',
}

function keyActionLabel(value) {
  return KEY_ACTION_LABELS[value] || value || '-'
}

async function openProviderDetail(row) {
  Object.assign(providerDetail, {
    id: row.id,
    name: row.name || '',
    provider_type: row.provider_type || '',
    enabled: Boolean(row.enabled),
    timeout: 0,
    max_retries: 0,
    data_region: '',
    allowed_data_classification: '',
    no_training_confirmed: false,
    retention_days: null,
    tags: [],
    has_api_key: false,
    created_at: '',
    updated_at: '',
    health_status: row.health_status || 'unknown',
    last_health_check_at: '',
    last_success_at: '',
    last_error_code: '',
    last_error_at: '',
  })
  Object.assign(providerPreview, {
    model_count: 0, models: [], route_count: 0, routes: [], can_delete: false,
  })
  providerDetailVisible.value = true
  providerDetailLoading.value = true
  try {
    const [detail, health, preview] = await Promise.all([
      getAiProvider(row.id),
      getAiProviderHealth(row.id),
      canManage.value ? getAiProviderDeletePreview(row.id) : Promise.resolve(null),
    ])
    Object.assign(providerDetail, detail || {}, health || {})
    if (preview) Object.assign(providerPreview, preview)
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载提供商详情失败'))
  } finally {
    providerDetailLoading.value = false
  }
}

function openProviderEdit(row) {
  providerEditId.value = row.id
  Object.assign(providerEditForm, {
    name: row.name || '',
    enabled: Boolean(row.enabled),
    timeout: Number(row.timeout) || 30,
    max_retries: Number(row.max_retries) || 0,
    data_region: row.data_region || 'unknown',
    allowed_data_classification: row.allowed_data_classification || 'PUBLIC',
    no_training_confirmed: Boolean(row.no_training_confirmed),
    retention_days: row.retention_days ?? null,
    tags: (row.tags || []).join(', '),
  })
  providerEditVisible.value = true
}

function providerTags(value) {
  const seen = new Set()
  const result = []
  for (const item of String(value || '').replace(/，/g, ',').split(',')) {
    const text = item.trim()
    if (!text || seen.has(text)) continue
    seen.add(text)
    result.push(text)
  }
  return result
}

async function saveProviderEdit() {
  const name = providerEditForm.name.trim()
  if (!name) {
    ElMessage.warning('请填写提供商名称')
    return
  }
  const retention = providerEditForm.retention_days
  providerEditSaving.value = true
  try {
    await updateAiProvider(providerEditId.value, {
      name,
      enabled: providerEditForm.enabled,
      timeout: Number(providerEditForm.timeout),
      max_retries: Number(providerEditForm.max_retries),
      data_region: providerEditForm.data_region.trim() || 'unknown',
      allowed_data_classification: providerEditForm.allowed_data_classification,
      no_training_confirmed: providerEditForm.no_training_confirmed,
      retention_days: retention === null || retention === '' ? null : Number(retention),
      tags: providerTags(providerEditForm.tags),
    })
    ElMessage.success('提供商配置已更新')
    providerEditVisible.value = false
    await Promise.all([loadProviders(), loadCatalog()])
  } catch (error) {
    ElMessage.error(errorMessage(error, '更新提供商配置失败'))
  } finally {
    providerEditSaving.value = false
  }
}

async function openKeyHistory(row) {
  Object.assign(keyHistory, {
    provider_id: row.id,
    provider_name: row.name || '',
    versions: [],
    audit: [],
  })
  keyHistoryVisible.value = true
  keyHistoryLoading.value = true
  try {
    const data = await getAiProviderKeyHistory(row.id)
    Object.assign(keyHistory, data || {})
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载密钥历史失败'))
  } finally {
    keyHistoryLoading.value = false
  }
}

async function loadProviders() {
  try {
    const data = await getAiProviders({ page: 1, page_size: 100 })
    providers.value = data?.items || []
  } catch {
    providers.value = []
  }
}

async function loadCatalog() {
  catalogLoading.value = true
  try {
    const params = {
      page: catalogPage.value,
      page_size: catalogPageSize,
    }
    if (catalogSearch.value.trim()) params.search = catalogSearch.value.trim()
    if (catalogProvider.value.trim()) params.provider_id = catalogProvider.value.trim()
    if (catalogType.value) params.model_type = catalogType.value
    if (catalogEnabled.value !== null && catalogEnabled.value !== '') {
      params.enabled = catalogEnabled.value
    }
    const data = await getAiModels(params)
    catalogModels.value = data?.items || []
    catalogTotal.value = Number(data?.total) || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载模型目录失败'))
  } finally {
    catalogLoading.value = false
  }
}

onMounted(() => {
  load()
  loadEmbeddingStatus()
  loadPreference()
  loadProviders()
  loadCatalog()
})

defineExpose({ reload: load, reloadCatalog: loadCatalog, reloadEmbedding: loadEmbeddingStatus })
</script>

<style scoped>
.health-panel {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.health-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.health-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 24px;
  margin: 4px 0 8px;
}

.health-stat {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.health-stat-value {
  font-size: 14px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.health-hint {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  padding: 6px 10px;
  border-radius: 6px;
  background: var(--el-fill-color-lighter);
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.health-timeline {
  display: flex;
  gap: 1px;
  align-items: stretch;
  height: 14px;
}

.health-bucket {
  flex: 1;
  min-width: 2px;
  border-radius: 1px;
  background: var(--el-fill-color);
}

.health-bucket.is-healthy {
  background: var(--el-color-success);
}

.health-bucket.is-degraded {
  background: var(--el-color-warning);
}

.health-bucket.is-unhealthy {
  background: var(--el-color-danger);
}

.health-bucket.is-unknown {
  background: var(--el-fill-color-darker);
}

.health-summary {
  margin-top: 8px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.catalog-toolbar {
  margin-top: 16px;
}

.catalog-cap {
  margin-right: 4px;
}

.catalog-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.edit-switch-gap {
  display: inline-block;
  width: 16px;
}

.provider-toolbar {
  margin-top: 14px;
}

.key-history-block {
  margin: 12px 0 6px;
  font-weight: 600;
}

.provider-option-sub {
  float: right;
  margin-left: 12px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.delete-preview {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.delete-preview-routes {
  margin-top: 4px;
}

.access-form {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.provider-detail-tag {
  margin-right: 6px;
}

.provider-reference-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
</style>
