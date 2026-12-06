<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Reading /></el-icon></span>
          <h2>知识库</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.total_documents }}</div>
        <div class="stat-label">启用文档</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.total_chunks }}</div>
        <div class="stat-label">文档分块</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.total_vendors }}</div>
        <div class="stat-label">覆盖厂商</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ stats.ready_indexes }}</div>
        <div class="stat-label">就绪索引</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">知识库与 AI 中心</span>
          <span class="toolbar-desc">文档治理、智能问答、诊断案例、模型配置与 UAT 验收；模型默认关闭，需显式启用。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.stats && loading.documents" @click="refreshAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage && activeTab === 'directories'" type="primary" @click="openCreateDirectory()">新建目录</el-button>
          <el-button v-if="canManage && activeTab === 'bases'" type="primary" @click="openCreateBase">新建知识库</el-button>
          <el-button v-if="canManage && activeTab === 'documents'" :loading="exporting" @click="exportDocuments">
            <el-icon><Download /></el-icon>
            导出当前筛选
          </el-button>
          <el-button v-if="canManage && activeTab === 'documents'" :loading="importing" @click="triggerImport">
            <el-icon><Upload /></el-icon>
            导入 ZIP
          </el-button>
          <el-button v-if="canManage && activeTab === 'documents'" type="primary" plain @click="openUploadDialog">
            <el-icon><Upload /></el-icon>
            上传文档
          </el-button>
          <el-button
            v-if="canManage && activeTab === 'documents'"
            type="danger"
            plain
            :disabled="!selectedDocuments.length"
            @click="batchDeleteDocuments"
          >批量删除{{ selectedDocuments.length ? `（${selectedDocuments.length}）` : '' }}</el-button>
          <el-button v-if="canManage && activeTab === 'diagnostic'" type="primary" @click="openCreateDiagnostic">新建案例</el-button>
          <el-button v-if="canManage && activeTab === 'assistant'" :loading="loading.assistant" @click="loadAssistantContext">刷新模型状态</el-button>
        </div>
      </div>

      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane label="文档库" name="documents">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="filters.search" clearable placeholder="搜索文档名称" style="width: 220px" @keyup.enter="resetDocuments" />
              <el-input v-model="filters.vendor" clearable placeholder="厂商" style="width: 140px" @keyup.enter="resetDocuments" />
              <el-select v-model="filters.sourceType" clearable placeholder="来源类型" style="width: 150px">
                <el-option label="用户文档" value="user_document" />
                <el-option label="样例数据" value="sample" />
              </el-select>
              <el-select v-model="filters.status" style="width: 130px">
                <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
              <el-button type="primary" :loading="loading.documents" @click="resetDocuments">查询</el-button>
            </div>
          </div>

          <el-alert
            v-if="reindexJob.id"
            class="netops-knowledge-job"
            :type="reindexJobType"
            :closable="false"
            show-icon
          >
            <template #title>
              重建任务 {{ reindexJob.id }}：{{ reindexJobStatusLabel(reindexJob.status) }}，
              {{ reindexJob.processed || 0 }} / {{ reindexJob.total || 0 }}，进度 {{ reindexJob.progress_percent ?? 0 }}%
              <span v-if="reindexJob.errors?.length">，错误 {{ reindexJob.errors.length }} 条</span>
            </template>
          </el-alert>

          <el-table
            v-loading="loading.documents"
            :data="documents.items"
            stripe
            row-key="id"
            empty-text="没有符合条件的文档"
            @selection-change="onDocumentSelection"
          >
            <el-table-column v-if="canManage" type="selection" width="46" />
            <el-table-column label="文档" min-width="260">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name || row.document_id || row.id }}</span>
                  <span class="netops-device-sub">{{ row.document_id || row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="厂商 / 平台" min-width="160">
              <template #default="{ row }">
                <span>{{ row.vendor || '-' }}</span>
                <span class="netops-device-sub">{{ row.platform || '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="来源" min-width="130">
              <template #default="{ row }">
                <span>{{ sourceTypeLabel(row.knowledge_source_type) }}</span>
                <span class="netops-device-sub">{{ trustLabel(row.source_trust_level) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="分块" width="90">
              <template #default="{ row }">{{ row.chunk_count ?? 0 }}</template>
            </el-table-column>
            <el-table-column label="更新时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="230" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openDocument(row)">详情</el-button>
                <el-button link type="primary" size="small" @click.stop="openVersionsDialog(row)">版本</el-button>
                <el-button
                  v-if="canManage"
                  link
                  type="primary"
                  size="small"
                  @click.stop="documentAction(row, row.status === 'active' ? 'disable' : 'enable')"
                >{{ row.status === 'active' ? '停用' : '启用' }}</el-button>
                <el-button v-if="canManage" link type="primary" size="small" @click.stop="openReindexDialog(row)">索引</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click.stop="documentAction(row, 'delete')">删除</el-button>
              </template>
            </el-table-column>
          </el-table>

          <div class="netops-knowledge-pager">
            <el-pagination
              background
              layout="total, sizes, prev, pager, next"
              :total="documents.total"
              :current-page="documents.page"
              :page-size="documents.pageSize"
              :page-sizes="[20, 50, 100]"
              @current-change="changePage"
              @size-change="changePageSize"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="目录管理" name="directories">
          <div class="netops-knowledge-directory">
            <div class="netops-knowledge-tree" v-loading="loading.directories">
              <el-tree
                :data="directories.items"
                node-key="id"
                :props="{ label: 'name', children: 'children' }"
                default-expand-all
                empty-text="暂无目录"
              >
                <template #default="{ node, data }">
                  <div class="netops-knowledge-node">
                    <span class="netops-knowledge-node-label">
                      {{ data.name }}
                      <el-tag v-if="data.is_system" size="small" type="info">系统</el-tag>
                    </span>
                    <span class="netops-knowledge-node-actions" v-if="canManage">
                      <el-button link type="primary" size="small" @click.stop="openCreateDirectory(data)">新建子目录</el-button>
                      <el-button link type="primary" size="small" @click.stop="openRenameDirectory(data)">重命名</el-button>
                      <el-button link type="danger" size="small" @click.stop="removeDirectory(data)">删除</el-button>
                    </span>
                    <span class="netops-device-sub netops-knowledge-node-path">{{ data.path }}</span>
                  </div>
                </template>
              </el-tree>
            </div>
            <div class="netops-knowledge-tree-summary">
              <div class="stat-value">{{ directories.total }}</div>
              <div class="stat-label">目录节点</div>
              <p class="netops-knowledge-hint">删除目录会移除整棵子树，文档本身保留。目录用于文档归类，不影响已有分块。</p>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane label="知识库" name="bases">
          <el-table v-loading="loading.bases" :data="bases.items" stripe empty-text="暂无知识库">
            <el-table-column label="知识库" min-width="240">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name }}</span>
                  <span class="netops-device-sub">{{ row.id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="description" label="说明" min-width="280" show-overflow-tooltip />
            <el-table-column label="创建人" width="140">
              <template #default="{ row }">{{ row.created_by || '-' }}</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="创建时间" min-width="170">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      <el-tab-pane label="知识来源" name="sources">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="sourceStatus" style="width: 140px" @change="loadSources">
                <el-option label="全部" value="all" />
                <el-option label="草稿" value="draft" />
                <el-option label="启用" value="active" />
                <el-option label="停用" value="disabled" />
                <el-option label="隔离" value="quarantined" />
              </el-select>
              <el-input v-model="sourceSearch" clearable placeholder="筛选名称 / URL" style="width: 220px" />
              <el-button type="primary" :loading="loading.sources" @click="loadSources">刷新</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" type="primary" @click="openSourceDialog">新建来源</el-button>
            </div>
          </div>

          <el-table v-loading="loading.sources" :data="filteredSources" stripe empty-text="暂无知识来源">
            <el-table-column label="来源" min-width="260">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name || row.canonical_url }}</span>
                  <span class="netops-device-sub">{{ row.canonical_url }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="类型" min-width="150">
              <template #default="{ row }">
                <span>{{ registryTypeLabel(row.source_type) }}</span>
                <span class="netops-device-sub">{{ row.source_kind || '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="厂商 / 平台" min-width="150">
              <template #default="{ row }">
                <span>{{ row.metadata?.vendor || '-' }}</span>
                <span class="netops-device-sub">{{ row.metadata?.platform_code || '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="校验" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.validation_status === 'valid' ? 'success' : row.validation_status === 'invalid' ? 'danger' : 'info'">
                  {{ row.validation_status === 'valid' ? '通过' : row.validation_status === 'invalid' ? '未通过' : '待校验' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="更新时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="300" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openSourceDetail(row)">详情</el-button>
                <el-button link type="primary" size="small" @click="sourceAction(row, 'validate')">校验</el-button>
                <el-button v-if="canManage && row.status !== 'active'" link type="primary" size="small" @click="sourceAction(row, 'enable')">启用</el-button>
                <el-button v-if="canManage && row.status === 'active'" link type="warning" size="small" @click="sourceAction(row, 'disable')">停用</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="sourceAction(row, 'delete')">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="产品目录" name="catalog">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="catalogSearch" clearable placeholder="搜索厂商 / 系列 / 型号" style="width: 240px" @keyup.enter="loadCatalog" />
              <el-select v-model="catalogStatus" style="width: 130px" @change="loadCatalog">
                <el-option label="全部" value="all" />
                <el-option label="启用" value="active" />
                <el-option label="草稿" value="draft" />
                <el-option label="停用" value="disabled" />
              </el-select>
              <el-button type="primary" :loading="loading.catalog" @click="loadCatalog">查询</el-button>
              <el-input v-model="aliasQuery" clearable placeholder="型号别名解析，如 S5735" style="width: 220px" @keyup.enter="resolveAlias" />
              <el-button :loading="loading.alias" @click="resolveAlias">解析</el-button>
              <el-button v-if="canManage" type="primary" plain @click="openCatalogDialog()">新建自定义型号</el-button>
            </div>
          </div>

          <el-alert
            v-if="aliasResult.length"
            class="netops-knowledge-job"
            type="success"
            :closable="true"
            show-icon
            :title="`别名解析命中 ${aliasResult.length} 个型号`"
            @close="aliasResult = []"
          >
            <div class="netops-tag-row">
              <el-tag v-for="item in aliasResult" :key="item.product_model_id || item.model_code" size="small">
                {{ item.model?.vendor_name || item.model?.vendor_id }} {{ item.model?.series_name || '' }} {{ item.model?.model_code || '' }}
              </el-tag>
            </div>
          </el-alert>

          <el-table v-loading="loading.catalog" :data="catalog.items" stripe empty-text="没有匹配的产品型号">
            <el-table-column label="厂商" min-width="120">
              <template #default="{ row }">{{ row.vendor_name || row.vendor_id }}</template>
            </el-table-column>
            <el-table-column label="系列 / 型号" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.display_name || row.model_code }}</span>
                  <span class="netops-device-sub">{{ row.family_name || row.family_code }} / {{ row.series_name || row.series_code }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="软件范围" min-width="180">
              <template #default="{ row }">
                <span>{{ row.software_scope?.os_family || '-' }}</span>
                <span class="netops-device-sub">{{ row.software_scope?.primary_version || row.software_scope?.software_train || '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="来源" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.mutable ? 'success' : 'info'">{{ row.mutable ? '自定义' : '官方' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="120" fixed="right">
              <template #default="{ row }">
                <template v-if="row.mutable">
                  <el-button link type="primary" size="small" @click="openCatalogDialog(row)">编辑</el-button>
                  <el-button link type="danger" size="small" @click="archiveCatalogModel(row)">归档</el-button>
                </template>
                <span v-else class="netops-device-sub">官方只读</span>
              </template>
            </el-table-column>
          </el-table>
          <div class="netops-knowledge-pager">
            <span class="netops-device-sub">共 {{ catalog.total }} 个型号；目录 {{ catalog.collectionKind || '-' }}</span>
          </div>

          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar" style="margin-top: 18px">
            <div class="workbench-toolbar-left">
              <span class="netops-device-name">自定义集合</span>
              <el-select v-model="collectionStatus" style="width: 140px" @change="loadCollections">
                <el-option label="全部" value="all" />
                <el-option label="草稿" value="draft" />
                <el-option label="启用" value="active" />
                <el-option label="停用" value="disabled" />
                <el-option label="已归档" value="archived" />
              </el-select>
              <el-button :loading="loading.collections" @click="loadCollections">刷新</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" type="primary" plain @click="openCollectionDialog()">新建集合</el-button>
            </div>
          </div>

          <el-alert
            v-if="collectionBoundary.persistence_notice"
            type="warning"
            :closable="false"
            show-icon
            class="netops-ai-alert"
            :title="collectionBoundary.persistence_notice"
          >
            <span class="netops-device-sub">
              官方目录只读；自定义集合仅保存对目录型号的引用，并按租户隔离。
            </span>
          </el-alert>

          <el-table v-loading="loading.collections" :data="collections.items" stripe empty-text="暂无自定义集合">
            <el-table-column label="集合" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.name || row.code }}</span>
                  <span class="netops-device-sub">{{ row.code }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="说明" min-width="200">
              <template #default="{ row }">{{ row.description || '-' }}</template>
            </el-table-column>
            <el-table-column label="型号引用" width="110">
              <template #default="{ row }">{{ (row.catalog_model_refs || []).length }} 项</template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="statusTagType(row.status)">{{ statusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="更新时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="130" fixed="right">
              <template #default="{ row }">
                <el-button
                  v-if="row.status !== 'archived'"
                  link type="primary" size="small"
                  @click="openCollectionDialog(row)"
                >编辑</el-button>
                <el-button
                  v-if="row.status !== 'archived'"
                  link type="danger" size="small"
                  @click="archiveCollection(row)"
                >归档</el-button>
                <span v-else class="netops-device-sub">已归档</span>
              </template>
            </el-table-column>
          </el-table>

          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar" style="margin-top: 18px">
            <div class="workbench-toolbar-left">
              <span class="netops-device-name">目录版本</span>
              <el-button :loading="loading.catalogVersions" @click="loadCatalogVersions">刷新</el-button>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" type="primary" plain @click="openVersionPreviewDialog">预览导入</el-button>
            </div>
          </div>

          <el-alert
            v-if="catalogVersions.persistence_notice"
            type="warning"
            :closable="false"
            show-icon
            class="netops-ai-alert"
            :title="catalogVersions.persistence_notice"
          >
            <span class="netops-device-sub">
              当前版本 {{ catalogVersions.activeVersionId || '-' }}；导入与回滚都会切换租户的生效目录。
            </span>
          </el-alert>

          <el-table v-loading="loading.catalogVersions" :data="catalogVersions.items" stripe empty-text="暂无目录版本">
            <el-table-column label="版本" min-width="220">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.version }}</span>
                  <span class="netops-device-sub">{{ row.version_id }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="型号 / 别名" width="130">
              <template #default="{ row }">{{ row.model_count }} / {{ row.alias_count }}</template>
            </el-table-column>
            <el-table-column label="来源" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.is_seed ? 'info' : 'success'">{{ row.is_seed ? '种子' : '导入' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.active ? 'success' : 'info'">{{ row.active ? '当前' : '历史' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="创建时间" min-width="160">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column v-if="canManage" label="操作" width="110" fixed="right">
              <template #default="{ row }">
                <el-button
                  v-if="!row.active"
                  link type="primary" size="small"
                  @click="rollbackCatalogVersion(row)"
                >回滚</el-button>
                <span v-else class="netops-device-sub">生效中</span>
              </template>
            </el-table-column>
          </el-table>

          <el-dialog v-model="catalogVersionDialog.visible" title="预览目录版本导入" width="720px">
            <el-form label-width="90px">
              <el-form-item label="版本标签">
                <el-input v-model="catalogVersionDialog.version" maxlength="64" placeholder="1–64 位字母、数字、点、下划线或连字符" />
              </el-form-item>
              <el-form-item label="版本包">
                <el-input
                  v-model="catalogVersionDialog.bundle"
                  type="textarea" :rows="10"
                  placeholder='JSON：{"version":"...","models":[...],"aliases":[...]}'
                />
              </el-form-item>
            </el-form>
            <el-alert
              v-if="catalogVersionDialog.result"
              :type="catalogVersionDialog.result.valid ? 'success' : 'error'"
              :closable="false"
              show-icon
              :title="catalogVersionDialog.result.valid
                ? `校验通过，变更 ${catalogVersionDialog.result.diff.total_changes} 项`
                : '版本包校验未通过'"
            >
              <div v-for="item in catalogVersionDialog.result.validation.errors" :key="item.code">
                {{ item.message }}
              </div>
            </el-alert>
            <template #footer>
              <el-button @click="catalogVersionDialog.visible = false">取消</el-button>
              <el-button :loading="catalogVersionDialog.previewing" @click="previewCatalogVersion">校验</el-button>
              <el-button
                v-if="canManage"
                type="primary"
                :disabled="!catalogVersionDialog.result?.can_import"
                :loading="catalogVersionDialog.importing"
                @click="importCatalogVersion"
              >导入</el-button>
            </template>
          </el-dialog>
        </el-tab-pane>
      <el-tab-pane v-if="canManage" label="智能问答" name="assistant">
          <el-alert
            v-if="assistantStatus.message"
            class="netops-ai-alert"
            :title="assistantStatus.message"
            :type="assistantStatus.ready ? 'success' : 'warning'"
            :closable="false"
            show-icon
          />
          <div class="netops-chat-layout">
            <div class="netops-chat-list" v-loading="loading.conversations">
              <div class="netops-chat-list-head">
                <span>对话</span>
                <el-button link type="primary" size="small" @click="newConversation">新建</el-button>
              </div>
              <div
                v-for="item in conversations.items"
                :key="item.id"
                class="netops-chat-item"
                :class="{ 'is-active': item.id === activeConversationId }"
                @click="openConversation(item)"
              >
                <span class="netops-chat-item-title">{{ item.title || '未命名对话' }}</span>
                <span class="netops-device-sub">{{ formatTime(item.updated_at) }}</span>
                <el-button link type="danger" size="small" @click.stop="removeConversation(item)">删除</el-button>
              </div>
              <el-empty v-if="!conversations.items.length" description="暂无对话" :image-size="60" />
            </div>

            <div class="netops-chat-panel">
              <div class="netops-chat-toolbar">
                <span class="netops-device-sub">对话模型</span>
                <el-select
                  v-model="selectedModelId"
                  clearable
                  size="small"
                  placeholder="默认模型（按配置路由）"
                  style="width: 230px"
                  @change="applyConversationModel"
                >
                  <el-option
                    v-for="item in chatModels.items"
                    :key="item.id"
                    :label="`${item.display_name || item.name || item.model_code} · ${item.provider_name || item.provider_type}`"
                    :value="item.id"
                  />
                </el-select>
                <span class="netops-device-sub">模型默认关闭；无密钥时仅返回明确提示。</span>
              </div>
              <div ref="chatMessagesRef" class="netops-chat-messages" v-loading="loading.messages">
                <el-empty v-if="!chatMessages.length && !streamState.active" description="选择或新建对话后开始提问" :image-size="80" />
                <div v-for="(message, index) in chatMessages" :key="message.id || index" class="netops-chat-message" :class="`is-${message.role}`">
                  <div class="netops-chat-role">{{ message.role === 'assistant' ? '助手' : '我' }}</div>
                  <div class="netops-chat-content">{{ message.content }}</div>
                  <div v-if="message.citations?.length" class="netops-tag-row">
                    <el-tag v-for="(cite, citeIndex) in message.citations" :key="citeIndex" size="small" effect="plain">
                      {{ cite.document_name || cite.name || cite.source || '引用' }}
                    </el-tag>
                  </div>
                  <div v-if="message.role === 'assistant' && message.id" class="netops-chat-message-actions">
                    <el-tag v-if="feedbackMap[message.id]" size="small" :type="feedbackMap[message.id].rating === 'positive' ? 'success' : 'danger'" effect="plain">
                      {{ feedbackMap[message.id].rating === 'positive' ? '已标记有用' : '已标记需改进' }}
                    </el-tag>
                    <el-button link type="success" size="small" @click="openFeedback(message, 'positive')">有用</el-button>
                    <el-button link type="warning" size="small" @click="openFeedback(message, 'negative')">需改进</el-button>
                    <el-button link type="primary" size="small" @click="openDiagnosticFromMessage(message)">转诊断案例</el-button>
                  </div>
                </div>
                <div v-if="streamState.active || streamState.answer || streamState.error" class="netops-chat-message is-assistant">
                  <div class="netops-chat-role">助手 · 流式</div>
                  <div v-if="streamState.progress.length" class="netops-tag-row">
                    <el-tag v-for="step in streamState.progress" :key="step.id" size="small" effect="plain" :type="step.status === 'error' ? 'danger' : 'info'">
                      {{ step.label }} · {{ step.status }}
                    </el-tag>
                  </div>
                  <div class="netops-chat-content">{{ streamState.answer || (streamState.error ? '' : '正在生成…') }}</div>
                  <el-alert v-if="streamState.error" :title="streamState.error" type="error" :closable="false" show-icon />
                  <div v-if="streamState.citations.length" class="netops-tag-row">
                    <el-tag v-for="(cite, citeIndex) in streamState.citations" :key="citeIndex" size="small" effect="plain">
                      {{ cite.document_name || cite.name || cite.source || '引用' }}
                    </el-tag>
                  </div>
                </div>
                <div v-if="pendingClarification" class="netops-clarification-card">
                  <div class="netops-clarification-title">需要补充信息</div>
                  <div class="netops-device-sub">{{ pendingClarification.question || '请补充以下信息后继续。' }}</div>
                  <div v-if="pendingClarification.options?.length" class="netops-tag-row">
                    <el-button
                      v-for="option in pendingClarification.options"
                      :key="`${option.field}-${option.value}`"
                      size="small"
                      plain
                      @click="answerClarification(option.field, option.value)"
                    >{{ option.label || option.value }}</el-button>
                  </div>
                  <div v-if="clarificationFields.length" class="netops-clarification-fields">
                    <el-input
                      v-for="field in clarificationFields"
                      :key="field"
                      v-model="clarificationValues[field]"
                      size="small"
                      :placeholder="field"
                    />
                  </div>
                  <div class="netops-chat-actions">
                    <el-button size="small" @click="cancelClarification">取消引导</el-button>
                    <el-button type="primary" size="small" :disabled="!clarificationHasValue" @click="submitClarification">提交补充</el-button>
                  </div>
                </div>
              </div>
              <div class="netops-chat-input">
                <el-input
                  v-model="chatMessage"
                  type="textarea"
                  :rows="3"
                  maxlength="8000"
                  placeholder="描述问题，例如：S5735 如何查看接口光模块信息？"
                  @keydown.enter.exact.prevent="sendChat"
                />
                <div class="netops-chat-actions">
                  <span class="netops-device-sub">Enter 发送；Shift+Enter 换行。流式回答会实时写入对话记录。</span>
                  <div class="netops-tag-row">
                    <el-button v-if="sending" size="small" @click="stopStreaming">停止</el-button>
                    <el-button type="primary" :loading="sending" :disabled="!chatMessage.trim() || sending" @click="sendChat">发送</el-button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane label="诊断案例" name="diagnostic">
          <div class="netops-diagnostic-stats">
            <div class="netops-diagnostic-stat" v-for="item in diagnosticStatusCards" :key="item.value">
              <span class="stat-value">{{ diagnosticCases.counts[item.value] || 0 }}</span>
              <span class="stat-label">{{ item.label }}</span>
            </div>
          </div>
          <div class="netops-toolbar">
            <el-select v-model="diagnosticStatus" style="width: 150px" @change="loadDiagnosticCases">
              <el-option label="全部状态" value="all" />
              <el-option v-for="item in diagnosticStatusCards" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
            <el-input v-model="diagnosticSearch" clearable placeholder="搜索标题 / 现象 / 编号" style="width: 240px" @keyup.enter="loadDiagnosticCases" />
            <el-button :loading="loading.diagnostic" @click="loadDiagnosticCases">查询</el-button>
          </div>
          <el-table v-loading="loading.diagnostic" :data="diagnosticCases.items" size="small" empty-text="暂无诊断案例">
            <el-table-column prop="title" label="案例" min-width="200">
              <template #default="{ row }">
                <span class="netops-device-name">{{ row.title }}</span>
                <span class="netops-device-sub">{{ row.id }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="symptom" label="现象" min-width="220" show-overflow-tooltip />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="diagnosticStatusType(row.status)">{{ diagnosticStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="conversation_id" label="关联对话" width="180" show-overflow-tooltip />
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column label="流转" width="250" fixed="right">
              <template #default="{ row }">
                <el-button
                  v-for="next in diagnosticTransitions(row.status)"
                  :key="next.value"
                  link
                  type="primary"
                  size="small"
                  @click="transitionDiagnostic(row, next.value)"
                >{{ next.label }}</el-button>
              </template>
            </el-table-column>
          </el-table>
          <div class="netops-knowledge-pager">
            <span class="netops-device-sub">共 {{ diagnosticCases.total }} 个案例</span>
          </div>
        </el-tab-pane>

        <el-tab-pane v-if="canManage" label="模型配置" name="modelConfig">
          <el-alert
            v-if="assistantStatus.message"
            class="netops-ai-alert"
            :title="assistantStatus.message"
            :type="assistantStatus.ready ? 'success' : 'warning'"
            :closable="false"
            show-icon
          />
          <div class="netops-ai-config-grid">
            <div class="netops-ai-config-card">
              <div class="netops-ai-config-head">
                <div>
                  <div class="toolbar-title">Provider</div>
                  <span class="netops-device-sub">新建 Provider 默认关闭，完成安全评估后才能启用。</span>
                </div>
                <el-button type="primary" size="small" @click="openProviderDialog()">新增 Provider</el-button>
              </div>
              <el-table v-loading="loading.providers" :data="providers.items" size="small" empty-text="尚未配置 Provider">
                <el-table-column label="名称" min-width="150">
                  <template #default="{ row }">
                    <span class="netops-device-name">{{ row.name }}</span>
                    <span class="netops-device-sub">{{ row.provider_type }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="状态" width="140">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '已启用' : '默认关闭' }}</el-tag>
                    <el-tag size="small" :type="row.has_api_key ? 'success' : 'warning'" effect="plain">{{ row.has_api_key ? '已配置密钥' : '无密钥' }}</el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="安全评估" width="130">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.security?.complete ? 'success' : 'warning'">
                      {{ row.security?.complete ? '已完成' : '待补充' }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="240" fixed="right">
                  <template #default="{ row }">
                    <el-button link type="primary" size="small" @click="openProviderDialog(row)">编辑</el-button>
                    <el-button link type="primary" size="small" @click="openSecurityDialog(row)">安全评估</el-button>
                    <el-button link :type="row.enabled ? 'warning' : 'success'" size="small" @click="toggleProvider(row)">{{ row.enabled ? '停用' : '启用' }}</el-button>
                    <el-button link type="danger" size="small" @click="removeProvider(row)">删除</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>
            <div class="netops-ai-config-card">
              <div class="netops-ai-config-head">
                <div>
                  <div class="toolbar-title">模型</div>
                  <span class="netops-device-sub">新模型默认关闭；启用后可被对话选择或在安全评估后设为默认。</span>
                </div>
                <el-button type="primary" size="small" :disabled="!providers.items.length" @click="openModelDialog()">新增模型</el-button>
              </div>
              <el-table v-loading="loading.aiModels" :data="aiModels.items" size="small" empty-text="尚未配置模型">
                <el-table-column label="模型" min-width="170">
                  <template #default="{ row }">
                    <span class="netops-device-name">{{ row.display_name || row.name || row.model_code }}</span>
                    <span class="netops-device-sub">{{ row.model_code }} · {{ row.model_type }}</span>
                  </template>
                </el-table-column>
                <el-table-column prop="provider_name" label="Provider" width="150" show-overflow-tooltip />
                <el-table-column label="状态" width="160">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '已启用' : '默认关闭' }}</el-tag>
                    <el-tag v-if="row.is_default" size="small" type="warning" effect="plain">默认</el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="250" fixed="right">
                  <template #default="{ row }">
                    <el-button link type="primary" size="small" @click="openModelDialog(row)">编辑</el-button>
                    <el-button link :type="row.enabled ? 'warning' : 'success'" size="small" @click="toggleModel(row)">{{ row.enabled ? '停用' : '启用' }}</el-button>
                    <el-button link type="primary" size="small" :disabled="!row.enabled || row.is_default" @click="makeDefaultModel(row)">设为默认</el-button>
                    <el-button link type="danger" size="small" @click="removeAiModel(row)">删除</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane label="UAT 验收" name="uat">
          <div class="netops-diagnostic-stats">
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ uat.summary?.approved || 0 }}</span>
              <span class="stat-label">已通过</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ uat.summary?.partial || 0 }}</span>
              <span class="stat-label">部分通过</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ uat.summary?.rejected || 0 }}</span>
              <span class="stat-label">未通过</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ uat.summary?.pending || 0 }}</span>
              <span class="stat-label">待签署</span>
            </div>
          </div>
          <div class="netops-toolbar">
            <span class="netops-device-sub">{{ uat.campaign_label || '浏览器 UAT' }} · {{ uat.evidence_ref || '证据包' }}</span>
            <el-select v-model="uatFilters.suite" clearable placeholder="套件" style="width: 130px" @change="loadUat">
              <el-option v-for="item in uat.suites || []" :key="item.id" :label="item.label" :value="item.id" />
            </el-select>
            <el-select v-model="uatFilters.vendor" clearable placeholder="厂商" style="width: 130px" @change="loadUat">
              <el-option v-for="item in uat.vendors || []" :key="item" :label="item" :value="item" />
            </el-select>
            <el-select v-model="uatFilters.status" style="width: 130px" @change="loadUat">
              <el-option label="全部" value="all" />
              <el-option label="待签署" value="pending" />
              <el-option label="已通过" value="approved" />
              <el-option label="部分通过" value="partial" />
              <el-option label="未通过" value="rejected" />
            </el-select>
            <el-input v-model="uatFilters.search" clearable placeholder="搜索用例 / 范围" style="width: 220px" @keyup.enter="loadUat" />
            <el-button :loading="loading.uat" @click="loadUat">查询</el-button>
          </div>
          <el-table v-loading="loading.uat" :data="uat.items" size="small" empty-text="暂无 UAT 用例">
            <el-table-column prop="case_id" label="用例" width="160" />
            <el-table-column prop="suite" label="套件" width="90" />
            <el-table-column prop="vendor" label="厂商" width="100" />
            <el-table-column prop="scope_summary" label="范围" min-width="220" show-overflow-tooltip />
            <el-table-column prop="observed_status" label="观察结果" width="130" />
            <el-table-column label="签署状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="uatStatusType(row.signoff_status)">{{ uatStatusLabel(row.signoff_status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="180" fixed="right">
              <template #default="{ row }">
                <el-button v-if="canManage" link type="primary" size="small" @click="openUatSign(row)">签署</el-button>
                <el-button link type="primary" size="small" @click="openUatHistory(row)">历史</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="检索轨迹" name="traces">
          <div class="netops-diagnostic-stats">
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ traces.items.length }}</span>
              <span class="stat-label">当前返回</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ traceStatusSummary.hit }}</span>
              <span class="stat-label">命中</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ traceStatusSummary.no_match }}</span>
              <span class="stat-label">未命中</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ traceStatusSummary.clarification_required }}</span>
              <span class="stat-label">需澄清</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ traceStatusSummary.not_run }}</span>
              <span class="stat-label">未运行</span>
            </div>
          </div>
          <div class="netops-toolbar">
            <span class="netops-device-sub">轨迹仅保存在产生检索的进程内（最多 200 条），重启后清空；字段均为脱敏元数据。</span>
            <el-select v-model="traceFilters.status" style="width: 150px" @change="loadTraces">
              <el-option label="全部状态" value="all" />
              <el-option label="命中" value="hit" />
              <el-option label="未命中" value="no_match" />
              <el-option label="需澄清" value="clarification_required" />
              <el-option label="未运行" value="not_run" />
            </el-select>
            <el-select v-model="traceFilters.limit" style="width: 110px" @change="loadTraces">
              <el-option v-for="size in [20, 50, 100, 200]" :key="size" :label="`${size} 条`" :value="size" />
            </el-select>
            <el-button :loading="loading.traces" @click="loadTraces">刷新</el-button>
          </div>
          <el-table v-loading="loading.traces" :data="traces.items" size="small" empty-text="暂无检索轨迹">
            <el-table-column label="时间" width="180">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="traceStatusType(row.status)">{{ traceStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="source" label="来源" width="120" />
            <el-table-column label="候选 / 去重 / 最终" width="160">
              <template #default="{ row }">{{ row.candidate_count || 0 }} / {{ row.dedup_document_count || 0 }} / {{ row.final_document_count || 0 }}</template>
            </el-table-column>
            <el-table-column label="澄清" width="80">
              <template #default="{ row }">{{ row.clarification_required ? '是' : '否' }}</template>
            </el-table-column>
            <el-table-column prop="trace_id" label="轨迹标识" min-width="180" show-overflow-tooltip />
            <el-table-column label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openTraceDetail(row)">详情</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="评测观测" name="evaluation">
          <div class="netops-diagnostic-stats">
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ evaluation.runs.length }}</span>
              <span class="stat-label">实验运行</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ evaluation.rollouts.length }}</span>
              <span class="stat-label">灰度指针</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ evaluation.shadow_observations.length }}</span>
              <span class="stat-label">影子观测</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ evaluation.redacted ? '是' : '否' }}</span>
              <span class="stat-label">已脱敏</span>
            </div>
          </div>
          <div class="netops-toolbar">
            <span class="netops-device-sub">
              {{ evaluation.database || 'PostgreSQL' }} · 实验运行、灰度与影子观测只读展示，不含提示词、答案或文档标识；持久化不可用时返回 503。
            </span>
            <el-select v-model="evaluationLimit" style="width: 110px" @change="loadEvaluation">
              <el-option :value="20" label="20 条" />
              <el-option :value="50" label="50 条" />
              <el-option :value="100" label="100 条" />
            </el-select>
            <el-button :loading="loading.evaluation" @click="loadEvaluation">刷新</el-button>
            <el-button v-if="canManage" type="primary" :loading="runningEvaluation" @click="runEvaluation">
              运行评测
            </el-button>
          </div>
          <div v-if="evaluationError" class="netops-device-sub">{{ evaluationError }}</div>
          <div v-if="evaluationRunError" class="netops-device-sub">{{ evaluationRunError }}</div>
          <template v-if="evaluationRun">
            <div class="netops-toolbar">
              <el-tag size="small" :type="evaluationRun.status === 'passed' ? 'success' : 'danger'" effect="plain">
                {{ evaluationRun.status === 'passed' ? '通过' : '未通过' }}
              </el-tag>
              <span class="netops-device-sub">
                用例 {{ evaluationRun.case_count }} · 耗时 {{ evaluationRun.duration_ms }} ms
                <template v-if="evaluationRun.started_at"> · {{ evaluationRun.started_at }}</template>
              </span>
            </div>
            <el-table :data="evaluationRun.gates || []" size="small" empty-text="暂无阈值结论">
              <el-table-column prop="metric" label="指标" min-width="180" />
              <el-table-column prop="actual" label="实际值" width="110" />
              <el-table-column prop="threshold" label="阈值" width="110" />
              <el-table-column label="结论" width="100">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.passed ? 'success' : 'danger'" effect="plain">
                    {{ row.passed ? '通过' : '未通过' }}
                  </el-tag>
                </template>
              </el-table-column>
            </el-table>
          </template>
          <el-table v-loading="loading.evaluation" :data="evaluation.runs" size="small" empty-text="暂无实验运行">
            <el-table-column prop="run_id" label="运行" width="180" show-overflow-tooltip />
            <el-table-column prop="status" label="状态" width="100" />
            <el-table-column prop="dataset_id" label="数据集" min-width="150" show-overflow-tooltip />
            <el-table-column prop="provider_model" label="提供方模型" min-width="150" show-overflow-tooltip />
            <el-table-column prop="embedding_model" label="嵌入模型" min-width="140" show-overflow-tooltip />
            <el-table-column prop="created_at" label="创建时间" min-width="160" />
            <el-table-column prop="updated_at" label="更新时间" min-width="160" />
          </el-table>
          <div class="netops-device-sub evaluation-block-title">灰度指针</div>
          <el-table :data="evaluation.rollouts" size="small" empty-text="暂无灰度指针">
            <el-table-column prop="component" label="组件" width="140" />
            <el-table-column prop="mode" label="模式" width="100" />
            <el-table-column label="灰度比例" width="100">
              <template #default="{ row }">{{ row.rollout_percent }}%</template>
            </el-table-column>
            <el-table-column prop="baseline_version" label="基线版本" min-width="140" show-overflow-tooltip />
            <el-table-column prop="candidate_version" label="候选版本" min-width="140" show-overflow-tooltip />
            <el-table-column label="熔断" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.kill_switch ? 'danger' : 'info'" effect="plain">
                  {{ row.kill_switch ? '已熔断' : '正常' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="updated_at" label="更新时间" min-width="160" />
          </el-table>
          <div class="netops-device-sub evaluation-block-title">影子观测</div>
          <el-table :data="evaluation.shadow_observations" size="small" empty-text="暂无影子观测">
            <el-table-column prop="observation_id" label="观测" width="180" show-overflow-tooltip />
            <el-table-column prop="component" label="组件" width="140" />
            <el-table-column label="排序变化" width="96">
              <template #default="{ row }">{{ row.order_changed ? '是' : '否' }}</template>
            </el-table-column>
            <el-table-column label="基线/候选条数" width="130">
              <template #default="{ row }">{{ row.baseline_count }} / {{ row.candidate_count }}</template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="100" />
            <el-table-column prop="reason_code" label="原因" width="130" />
            <el-table-column prop="observed_at" label="观测时间" min-width="160" />
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="导入任务" name="ingestion">
          <div class="netops-diagnostic-stats">
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ ingestionJobs.total }}</span>
              <span class="stat-label">作业总数</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ ingestionStatusSummary.running }}</span>
              <span class="stat-label">执行中</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ ingestionStatusSummary.succeeded }}</span>
              <span class="stat-label">已完成</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ ingestionStatusSummary.failed }}</span>
              <span class="stat-label">已失败</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ ingestionStatusSummary.cancelled }}</span>
              <span class="stat-label">已取消</span>
            </div>
          </div>
          <div class="netops-toolbar">
            <span class="netops-device-sub">导入作业由引擎管线执行，取消与重试均为显式动作；重试会生成新的子作业。企业 SOP 固定 INTERNAL 分类，本地官方文件需命中官方白名单并完成条款复核。</span>
            <el-select v-model="ingestionFilters.execution_state" style="width: 140px" @change="loadIngestionJobs">
              <el-option label="全部状态" value="all" />
              <el-option label="排队中" value="queued" />
              <el-option label="执行中" value="running" />
              <el-option label="等待重试" value="retry_wait" />
              <el-option label="已暂停" value="paused" />
              <el-option label="已取消" value="cancelled" />
              <el-option label="已完成" value="succeeded" />
              <el-option label="已失败" value="failed" />
            </el-select>
            <el-select v-model="ingestionFilters.job_kind" style="width: 160px" @change="loadIngestionJobs">
              <el-option label="全部类型" value="all" />
              <el-option label="文档导入" value="document_import" />
              <el-option label="文档重建索引" value="document_reindex" />
              <el-option label="分块重建" value="chunk_rebuild" />
              <el-option label="向量重建" value="embedding_rebuild" />
              <el-option label="索引构建" value="index_build" />
              <el-option label="范围刷新" value="scope_refresh" />
              <el-option label="目录回填" value="catalog_backfill" />
              <el-option label="试运行校验" value="dry_run_validation" />
            </el-select>
            <el-input
              v-model="ingestionFilters.search"
              placeholder="搜索作业标识或标题"
              clearable
              style="width: 220px"
              @keyup.enter="loadIngestionJobs"
              @clear="loadIngestionJobs"
            />
            <el-button :loading="loading.ingestion" @click="loadIngestionJobs">查询</el-button>
            <el-button v-if="canManage" type="primary" plain @click="openSopDialog">导入企业 SOP</el-button>
            <el-button v-if="canManage" type="primary" plain @click="openOfficialDialog">导入本地官方文件</el-button>
          </div>
          <el-table v-loading="loading.ingestion" :data="ingestionJobs.items" size="small" empty-text="暂无导入作业">
            <el-table-column label="创建时间" width="170">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column prop="job_kind" label="类型" width="150" show-overflow-tooltip />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="ingestionStateType(row.execution_state)">
                  {{ row.execution_state_label || row.execution_state || '-' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="阶段" width="110">
              <template #default="{ row }">{{ row.phase_label || row.phase || '-' }}</template>
            </el-table-column>
            <el-table-column label="进度" width="180">
              <template #default="{ row }">
                <el-progress
                  :percentage="Number(row.progress_percent || 0)"
                  :status="row.execution_state === 'failed' ? 'exception' : (row.execution_state === 'succeeded' ? 'success' : undefined)"
                  :stroke-width="8"
                />
              </template>
            </el-table-column>
            <el-table-column label="计数（总/成/败）" width="150">
              <template #default="{ row }">{{ row.total_count || 0 }} / {{ row.succeeded_count || 0 }} / {{ row.failed_count || 0 }}</template>
            </el-table-column>
            <el-table-column label="重试" width="110">
              <template #default="{ row }">{{ row.retry_count || 0 }} / {{ row.max_retries || 0 }}</template>
            </el-table-column>
            <el-table-column prop="id" label="作业标识" min-width="180" show-overflow-tooltip />
            <el-table-column label="操作" width="220" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openIngestionJob(row)">详情</el-button>
                <el-button
                  v-if="canManage && ['queued', 'running', 'retry_wait', 'paused'].includes(row.execution_state)"
                  link
                  type="warning"
                  size="small"
                  @click="cancelIngestionJob(row)"
                >取消</el-button>
                <el-button
                  v-if="canManage && row.execution_state === 'failed'"
                  link
                  type="primary"
                  size="small"
                  @click="retryIngestionJob(row)"
                >重试</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="官方来源" name="official">
          <div class="netops-diagnostic-stats">
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ officialSuggestionSummary.pending }}</span>
              <span class="stat-label">待复核</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ officialSuggestionSummary.approved }}</span>
              <span class="stat-label">已通过</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ officialSuggestionSummary.rejected }}</span>
              <span class="stat-label">已驳回</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ officialSuggestionSummary.imported }}</span>
              <span class="stat-label">已导入</span>
            </div>
            <div class="netops-diagnostic-stat">
              <span class="stat-value">{{ officialSiteAlerts.items.length }}</span>
              <span class="stat-label">站点告警</span>
            </div>
          </div>
          <div class="netops-toolbar">
            <span class="netops-device-sub">检索未命中时引擎会把白名单官方来源建议写入待复核队列；通过后触发官方 URL 导入与回检，已复核的 URL 可按限速批量采集。</span>
            <el-select v-model="officialSuggestions.status" style="width: 140px" @change="loadOfficialSuggestions">
              <el-option label="待复核" value="pending" />
              <el-option label="已通过" value="approved" />
              <el-option label="已驳回" value="rejected" />
              <el-option label="已导入" value="imported" />
              <el-option label="采集中" value="collecting" />
              <el-option label="导入失败" value="failed" />
              <el-option label="全部状态" value="all" />
            </el-select>
            <el-input
              v-model="officialSuggestions.search"
              placeholder="搜索厂商、型号或 URL"
              clearable
              style="width: 220px"
              @keyup.enter="loadOfficialSuggestions"
              @clear="loadOfficialSuggestions"
            />
            <el-button :loading="loading.officialSuggestions" @click="loadOfficialSuggestions">查询</el-button>
            <el-button v-if="canManage" type="primary" plain @click="openOfficialUrlDialog">导入官方 URL</el-button>
            <el-button v-if="canManage" type="primary" plain @click="openOfficialSeedDialog">批量采集 Seed</el-button>
            <el-button :loading="loading.officialAlerts" @click="loadOfficialSiteAlerts">刷新站点告警</el-button>
          </div>
          <el-table v-loading="loading.officialSuggestions" :data="officialSuggestions.items" size="small" empty-text="暂无官方来源建议">
            <el-table-column label="创建时间" width="170">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column prop="vendor" label="厂商" width="130" show-overflow-tooltip />
            <el-table-column prop="product_model" label="型号" width="150" show-overflow-tooltip />
            <el-table-column prop="software_release" label="软件版本" width="130" show-overflow-tooltip />
            <el-table-column prop="feature" label="特性" width="120" show-overflow-tooltip />
            <el-table-column prop="suggested_url" label="建议 URL" min-width="240" show-overflow-tooltip />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="officialSuggestionType(row.status)">
                  {{ row.status_label || row.status || '-' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="error_code" label="错误码" width="140" show-overflow-tooltip />
            <el-table-column label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button
                  v-if="canManage && row.status === 'pending'"
                  link
                  type="primary"
                  size="small"
                  @click="openOfficialReview(row)"
                >复核</el-button>
                <span v-else class="netops-device-sub">-</span>
              </template>
            </el-table-column>
          </el-table>

          <div class="netops-device-sub" style="margin: 16px 0 6px">站点采集告警（{{ officialSiteAlerts.items.length }}）</div>
          <el-table v-loading="loading.officialAlerts" :data="officialSiteAlerts.items" size="small" empty-text="暂无站点告警">
            <el-table-column label="最近发现" width="170">
              <template #default="{ row }">{{ formatTime(row.last_seen_at) }}</template>
            </el-table-column>
            <el-table-column prop="host" label="站点" width="200" show-overflow-tooltip />
            <el-table-column label="级别" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.severity === 'major' ? 'danger' : 'warning'">
                  {{ row.severity_label || row.severity || '-' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="title" label="告警" min-width="200" show-overflow-tooltip />
            <el-table-column prop="alert_code" label="错误码" width="150" show-overflow-tooltip />
            <el-table-column label="观测 / 失败" width="120">
              <template #default="{ row }">{{ row.observed_count || 0 }} / {{ row.failure_count || 0 }}</template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="100" />
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-drawer v-model="detail.visible" size="70%" :destroy-on-close="true">
      <template #header>
        <div class="netops-drawer-title">
          <span>{{ detail.document?.name || '文档详情' }}</span>
          <el-tag v-if="detail.document" size="small" :type="statusTagType(detail.document.status)">
            {{ statusLabel(detail.document.status) }}
          </el-tag>
        </div>
      </template>
      <div v-loading="detail.loading">
        <template v-if="detail.document">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="文档 ID">{{ detail.document.document_id || detail.document.id }}</el-descriptions-item>
            <el-descriptions-item label="知识库">{{ detail.document.knowledge_base_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="来源类型">{{ sourceTypeLabel(detail.document.knowledge_source_type) }}</el-descriptions-item>
            <el-descriptions-item label="厂商">{{ detail.document.vendor || '-' }}</el-descriptions-item>
            <el-descriptions-item label="平台">{{ detail.document.platform || '-' }}</el-descriptions-item>
            <el-descriptions-item label="信任级别">{{ trustLabel(detail.document.source_trust_level) }}</el-descriptions-item>
            <el-descriptions-item label="文档版本">{{ detail.document.document_version || '-' }}</el-descriptions-item>
            <el-descriptions-item label="索引版本">{{ detail.document.index_version || '-' }}</el-descriptions-item>
            <el-descriptions-item label="分块数">{{ detail.document.chunk_count ?? 0 }}</el-descriptions-item>
            <el-descriptions-item label="来源">{{ detail.document.source || '-' }}</el-descriptions-item>
            <el-descriptions-item label="创建时间">{{ formatTime(detail.document.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="更新时间">{{ formatTime(detail.document.updated_at) }}</el-descriptions-item>
            <el-descriptions-item label="元数据治理" :span="3">
              {{ governanceLabel(detail.document.metadata_governance_status) }}
              <span v-if="detail.document.metadata_governance_reason" class="netops-device-sub">
                {{ detail.document.metadata_governance_reason }}
              </span>
            </el-descriptions-item>
          </el-descriptions>

          <el-tabs v-model="detail.tab" class="netops-knowledge-detail-tabs">
            <el-tab-pane :label="`分块（${detail.document.chunks?.length || 0}）`" name="chunks">
              <el-table :data="detail.document.chunks || []" size="small" row-key="id" empty-text="没有分块">
                <el-table-column type="expand">
                  <template #default="{ row }">
                    <pre class="netops-knowledge-content">{{ row.content || '（空分块）' }}</pre>
                  </template>
                </el-table-column>
                <el-table-column prop="ordinal" label="#" width="64" />
                <el-table-column prop="page" label="页" width="64" />
                <el-table-column prop="section" label="章节" min-width="180" show-overflow-tooltip />
                <el-table-column label="角色 / 类型" width="150">
                  <template #default="{ row }">
                    <span>{{ row.chunk_role || '-' }}</span>
                    <span class="netops-device-sub">{{ row.chunk_type || '-' }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="Token" width="90">
                  <template #default="{ row }">{{ row.token_count ?? 0 }}</template>
                </el-table-column>
                <el-table-column label="内容摘要" min-width="260">
                  <template #default="{ row }">
                    <span class="netops-knowledge-excerpt">{{ excerpt(row.content) }}</span>
                  </template>
                </el-table-column>
              </el-table>
            </el-tab-pane>
            <el-tab-pane label="元数据" name="metadata">
              <pre class="netops-knowledge-content">{{ prettyJson(detail.document.metadata) }}</pre>
            </el-tab-pane>
            <el-tab-pane label="原文" name="content">
              <pre class="netops-knowledge-content">{{ detail.document.normalized_content || detail.document.original_content || '（无正文）' }}</pre>
            </el-tab-pane>
          </el-tabs>
        </template>
      </div>
      <template #footer>
        <el-button @click="detail.visible = false">关闭</el-button>
        <el-button
          v-if="detail.document"
          @click="openVersionsDialog(detail.document)"
        >版本与生命周期</el-button>
        <el-button
          v-if="canManage && detail.document"
          type="primary"
          @click="documentAction(detail.document, detail.document.status === 'active' ? 'disable' : 'enable')"
        >{{ detail.document.status === 'active' ? '停用文档' : '启用文档' }}</el-button>
      </template>
    </el-drawer>

    <el-dialog v-model="directoryDialog.visible" :title="directoryDialog.title" width="460px">
      <el-form label-width="90px">
        <el-form-item v-if="directoryDialog.parentName" label="上级目录">
          <span>{{ directoryDialog.parentName }}</span>
        </el-form-item>
        <el-form-item label="目录名称" required>
          <el-input v-model="directoryDialog.name" maxlength="80" show-word-limit placeholder="不超过 80 个字符，不能包含 / 或 \\" @keyup.enter="submitDirectory" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="directoryDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="directoryDialog.saving" @click="submitDirectory">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="baseDialog.visible" title="新建知识库" width="520px">
      <el-form label-width="90px">
        <el-form-item label="名称" required>
          <el-input v-model="baseDialog.name" maxlength="256" placeholder="知识库名称" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="baseDialog.description" type="textarea" :rows="3" maxlength="4000" placeholder="用途与范围（可选）" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="baseDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="baseDialog.saving" @click="submitBase">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="reindexDialog.visible" title="重建索引" width="480px">
      <el-form label-width="100px">
        <el-form-item label="文档">
          <span>{{ reindexDialog.documentName || reindexDialog.documentId }}</span>
        </el-form-item>
        <el-form-item label="操作">
          <el-radio-group v-model="reindexDialog.operation">
            <el-radio value="reparse">重新解析</el-radio>
            <el-radio value="rechunk">重新分块</el-radio>
            <el-radio value="reindex">全量重建</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="仅预演">
          <el-switch v-model="reindexDialog.dryRun" />
        </el-form-item>
      </el-form>
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="重新解析只更新元数据；重新分块与全量重建会调用向量化，未配置外部模型时使用本地降级向量。"
      />
      <template #footer>
        <el-button @click="reindexDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="reindexDialog.saving" @click="submitReindex">开始</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="catalogDialog.visible" :title="catalogDialog.id ? '编辑自定义型号' : '新建自定义型号'" width="640px">
      <el-form label-width="110px">
        <el-form-item label="厂商编码" required>
          <el-input v-model="catalogDialog.vendorCode" maxlength="64" :disabled="Boolean(catalogDialog.id)" placeholder="例如 demo-vendor" />
        </el-form-item>
        <el-form-item label="厂商名称" required>
          <el-input v-model="catalogDialog.vendorName" maxlength="256" :disabled="Boolean(catalogDialog.id)" />
        </el-form-item>
        <el-form-item label="系列编码" required>
          <el-input v-model="catalogDialog.familyCode" maxlength="64" :disabled="Boolean(catalogDialog.id)" placeholder="产品族编码" />
        </el-form-item>
        <el-form-item label="系列名称" required>
          <el-input v-model="catalogDialog.familyName" maxlength="256" :disabled="Boolean(catalogDialog.id)" />
        </el-form-item>
        <el-form-item label="子系列编码" required>
          <el-input v-model="catalogDialog.seriesCode" maxlength="64" :disabled="Boolean(catalogDialog.id)" placeholder="子系列编码" />
        </el-form-item>
        <el-form-item label="子系列名称" required>
          <el-input v-model="catalogDialog.seriesName" maxlength="256" :disabled="Boolean(catalogDialog.id)" />
        </el-form-item>
        <el-form-item label="型号编码" required>
          <el-input v-model="catalogDialog.modelCode" maxlength="128" :disabled="Boolean(catalogDialog.id)" />
        </el-form-item>
        <el-form-item label="显示名称" required>
          <el-input v-model="catalogDialog.displayName" maxlength="256" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="catalogDialog.status" style="width: 100%">
            <el-option label="草稿" value="draft" />
            <el-option label="启用" value="active" />
            <el-option label="停用" value="disabled" />
            <el-option label="归档" value="archived" />
          </el-select>
        </el-form-item>
        <el-form-item label="软件族">
          <el-input v-model="catalogDialog.osFamily" maxlength="128" :disabled="Boolean(catalogDialog.id)" placeholder="software_scope.os_family" />
        </el-form-item>
        <el-form-item label="主版本">
          <el-input v-model="catalogDialog.primaryVersion" maxlength="128" :disabled="Boolean(catalogDialog.id)" placeholder="software_scope.primary_version" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="catalogDialog.description" type="textarea" :rows="2" maxlength="4000" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="catalogDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="catalogDialog.saving" @click="saveCatalogModel">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="collectionDialog.visible" :title="collectionDialog.id ? '编辑自定义集合' : '新建自定义集合'" width="600px">
      <el-form label-width="110px">
        <el-form-item label="编码" required>
          <el-input v-model="collectionDialog.code" maxlength="64" :disabled="Boolean(collectionDialog.id)" placeholder="3–64 位小写字母、数字、下划线或连字符" />
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="collectionDialog.name" maxlength="128" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="collectionDialog.description" type="textarea" :rows="2" maxlength="1024" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="collectionDialog.status" style="width: 100%">
            <el-option label="草稿" value="draft" />
            <el-option label="启用" value="active" />
            <el-option label="停用" value="disabled" />
          </el-select>
        </el-form-item>
        <el-form-item label="允许角色">
          <el-select v-model="collectionDialog.allowedRoles" multiple filterable allow-create default-first-option style="width: 100%" placeholder="可留空" />
        </el-form-item>
        <el-form-item label="允许站点">
          <el-select v-model="collectionDialog.allowedSites" multiple filterable allow-create default-first-option style="width: 100%" placeholder="可留空" />
        </el-form-item>
        <el-form-item label="型号引用">
          <el-select v-model="collectionDialog.modelRefs" multiple filterable allow-create default-first-option style="width: 100%" placeholder="目录型号 ID，最多 500 项" />
        </el-form-item>
        <el-form-item label="更新令牌" v-if="collectionDialog.id">
          <el-input v-model="collectionDialog.expectedUpdatedAt" maxlength="64" placeholder="expected_updated_at，可留空" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="collectionDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="collectionDialog.saving" @click="saveCollection">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="sourceDetail.visible" title="知识来源详情" size="68%">
      <div v-loading="sourceDetail.loading">
        <template v-if="sourceDetail.source">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="来源" :span="2">{{ sourceDetail.source.name || sourceDetail.source.canonical_url }}</el-descriptions-item>
            <el-descriptions-item label="URL" :span="2">{{ sourceDetail.source.canonical_url || '-' }}</el-descriptions-item>
            <el-descriptions-item label="类型">{{ registryTypeLabel(sourceDetail.source.source_type) }}</el-descriptions-item>
            <el-descriptions-item label="子类型">{{ sourceDetail.source.source_kind || '-' }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag size="small" :type="statusTagType(sourceDetail.source.status)">{{ statusLabel(sourceDetail.source.status) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="校验">
              <el-tag size="small" :type="sourceDetail.source.validation_status === 'valid' ? 'success' : sourceDetail.source.validation_status === 'invalid' ? 'danger' : 'info'">
                {{ sourceDetail.source.validation_status === 'valid' ? '通过' : sourceDetail.source.validation_status === 'invalid' ? '未通过' : '待校验' }}
              </el-tag>
            </el-descriptions-item>
          </el-descriptions>

          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar" style="margin-top: 16px">
            <div class="workbench-toolbar-left">
              <span class="netops-device-sub">刷新健康度</span>
              <el-tag v-if="sourceDetail.status" size="small" :type="freshnessTagType(sourceDetail.status.freshness_status)">
                {{ freshnessLabel(sourceDetail.status.freshness_status) }}
              </el-tag>
              <span class="netops-device-sub" v-if="sourceDetail.status">
                最近检查 {{ formatTime(sourceDetail.status.last_checked_at) }} · 结果 {{ sourceDetail.status.last_outcome || '-' }} · 观测 {{ sourceDetail.status.observation_count || 0 }} 条
              </span>
            </div>
            <div class="workbench-card-actions">
              <el-button v-if="canManage" :loading="sourceFetchDialog.running" @click="openSourceFetch">
                <el-icon><Download /></el-icon>
                手动抓取
              </el-button>
              <el-button v-if="canManage" @click="openSourceVersionDialog">登记版本</el-button>
              <el-button :loading="sourceDetail.loading" @click="reloadSourceDetail">刷新</el-button>
            </div>
          </div>
          <el-alert
            v-if="sourceDetail.status && sourceDetail.status.last_error_code"
            type="warning"
            :closable="false"
            show-icon
            style="margin-bottom: 12px"
            :title="`最近一次抓取错误：${sourceDetail.status.last_error_code}`"
          />

          <el-tabs v-model="sourceDetail.tab">
            <el-tab-pane :label="`版本（${sourceDetail.versions.total}）`" name="versions">
              <el-table v-loading="sourceDetail.loading" :data="sourceDetail.versions.items" stripe empty-text="暂无抓取版本">
                <el-table-column label="版本" width="70">
                  <template #default="{ row }">v{{ row.version_no || '-' }}</template>
                </el-table-column>
                <el-table-column label="抓取时间" min-width="165">
                  <template #default="{ row }">{{ formatTime(row.fetched_at) }}</template>
                </el-table-column>
                <el-table-column label="状态" width="100">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.status === 'verified' ? 'success' : 'info'">{{ row.status || '-' }}</el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="解析器" min-width="120">
                  <template #default="{ row }">
                    <span>{{ row.parser_name || '-' }}</span>
                    <span class="netops-device-sub">{{ row.parser_version || '' }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="HTTP" width="80">
                  <template #default="{ row }">{{ row.http_status || '-' }}</template>
                </el-table-column>
                <el-table-column label="字节" width="100">
                  <template #default="{ row }">{{ formatBytes(row.byte_size) }}</template>
                </el-table-column>
                <el-table-column label="内容哈希" min-width="180">
                  <template #default="{ row }"><span class="netops-device-sub">{{ shortHash(row.content_hash) }}</span></template>
                </el-table-column>
                <el-table-column label="错误码" width="120">
                  <template #default="{ row }">{{ row.error_code || '-' }}</template>
                </el-table-column>
              </el-table>
              <el-pagination
                v-if="sourceDetail.versions.total > sourceDetail.versions.pageSize"
                layout="prev, pager, next"
                :current-page="sourceDetail.versions.page"
                :page-size="sourceDetail.versions.pageSize"
                :total="sourceDetail.versions.total"
                style="margin-top: 12px"
                @current-change="(page) => changeSourceDetailPage('versions', page)"
              />
            </el-tab-pane>

            <el-tab-pane :label="`刷新观测（${sourceDetail.observations.total}）`" name="observations">
              <el-table v-loading="sourceDetail.loading" :data="sourceDetail.observations.items" stripe empty-text="暂无刷新观测">
                <el-table-column label="检查时间" min-width="165">
                  <template #default="{ row }">{{ formatTime(row.checked_at) }}</template>
                </el-table-column>
                <el-table-column label="结果" width="110">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.outcome === 'failed' ? 'danger' : row.outcome === 'changed' ? 'warning' : 'success'">
                      {{ observationOutcomeLabel(row.outcome) }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="检测类型" min-width="130">
                  <template #default="{ row }">{{ detectionLabel(row.detection_type) }}</template>
                </el-table-column>
                <el-table-column label="方法" width="80">
                  <template #default="{ row }">{{ row.request_method || '-' }}</template>
                </el-table-column>
                <el-table-column label="HTTP" width="80">
                  <template #default="{ row }">{{ row.http_status || '-' }}</template>
                </el-table-column>
                <el-table-column label="字节" width="100">
                  <template #default="{ row }">{{ formatBytes(row.byte_size) }}</template>
                </el-table-column>
                <el-table-column label="内容哈希" min-width="180">
                  <template #default="{ row }"><span class="netops-device-sub">{{ shortHash(row.content_hash) }}</span></template>
                </el-table-column>
                <el-table-column label="错误码" width="120">
                  <template #default="{ row }">{{ row.error_code || '-' }}</template>
                </el-table-column>
                <el-table-column label="替换地址" min-width="180">
                  <template #default="{ row }">{{ row.replacement_url || '-' }}</template>
                </el-table-column>
              </el-table>
              <el-pagination
                v-if="sourceDetail.observations.total > sourceDetail.observations.pageSize"
                layout="prev, pager, next"
                :current-page="sourceDetail.observations.page"
                :page-size="sourceDetail.observations.pageSize"
                :total="sourceDetail.observations.total"
                style="margin-top: 12px"
                @current-change="(page) => changeSourceDetailPage('observations', page)"
              />
            </el-tab-pane>
          </el-tabs>
        </template>
        <el-empty v-else-if="!sourceDetail.loading" description="来源不存在或已被删除" />
      </div>
    </el-drawer>

    <el-dialog v-model="sourceDialog.visible" title="新建知识来源" width="560px">
      <el-form label-width="110px">
        <el-form-item label="名称" required>
          <el-input v-model="sourceDialog.name" maxlength="256" placeholder="来源名称" />
        </el-form-item>
        <el-form-item label="URL" required>
          <el-input v-model="sourceDialog.canonicalUrl" maxlength="500" placeholder="https://..." />
        </el-form-item>
        <el-form-item label="来源类型">
          <el-select v-model="sourceDialog.sourceType" style="width: 100%">
            <el-option label="厂商官网" value="official_vendor" />
            <el-option label="官方产品资料" value="official_product" />
            <el-option label="企业资料" value="enterprise" />
            <el-option label="内部资料" value="internal" />
            <el-option label="用户上传" value="user_upload" />
            <el-option label="API 来源" value="api" />
          </el-select>
        </el-form-item>
        <el-form-item label="信任级别">
          <el-select v-model="sourceDialog.trustLevel" style="width: 100%">
            <el-option label="官方" value="official" />
            <el-option label="已复核" value="reviewed" />
            <el-option label="内部" value="internal" />
            <el-option label="未验证" value="untrusted" />
          </el-select>
        </el-form-item>
        <el-form-item label="厂商">
          <el-select
            v-model="sourceDialog.vendor"
            filterable
            allow-create
            default-first-option
            clearable
            :loading="knowledgeOptions.loading"
            placeholder="可选，如 Huawei"
            style="width: 100%"
          >
            <el-option v-for="vendor in vendorOptionValues" :key="vendor" :label="vendor" :value="vendor" />
          </el-select>
        </el-form-item>
        <el-form-item label="平台编码">
          <el-select
            v-model="sourceDialog.platform"
            filterable
            allow-create
            default-first-option
            clearable
            :loading="knowledgeOptions.loading"
            placeholder="可选，如 huawei_vrp"
            style="width: 100%"
          >
            <el-option
              v-for="platform in platformOptionValues(sourceDialog.vendor)"
              :key="platform"
              :label="platform"
              :value="platform"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="sourceDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="sourceDialog.saving" @click="submitSource">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="sourceFetchDialog.visible" title="手动抓取知识来源" width="600px">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 14px"
        title="抓取会先按来源登记的 robots 与白名单策略执行一次受控 GET/HEAD 请求；成功时自动登记版本，不保存正文。"
      />
      <el-form label-width="100px">
        <el-form-item label="抓取方式">
          <el-radio-group v-model="sourceFetchDialog.method">
            <el-radio value="GET">GET（抓取并登记版本）</el-radio>
            <el-radio value="HEAD">HEAD（仅探测可访问性）</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <div v-if="sourceFetchDialog.result" class="source-fetch-result">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="抓取结果">
            {{ sourceFetchDialog.result.refresh?.outcome || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="HTTP 状态">
            {{ sourceFetchDialog.result.fetch?.status_code ?? '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="内容未变化">
            {{ sourceFetchDialog.result.fetch?.not_modified ? '是' : '否' }}
          </el-descriptions-item>
          <el-descriptions-item label="读取字节">
            {{ sourceFetchDialog.result.fetch?.bytes_read ?? 0 }}
          </el-descriptions-item>
          <el-descriptions-item label="robots 结果">
            {{ sourceFetchDialog.result.robots?.outcome || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="检测类型">
            {{ sourceFetchDialog.result.refresh?.detection_type || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="版本" :span="2">
            {{ sourceFetchDialog.result.version?.id || '未产生新版本' }}
          </el-descriptions-item>
        </el-descriptions>
      </div>
      <template #footer>
        <el-button @click="sourceFetchDialog.visible = false">关闭</el-button>
        <el-button
          type="primary"
          :loading="sourceFetchDialog.running"
          @click="submitSourceFetch"
        >
          开始抓取
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="sourceVersionDialog.visible" title="登记知识来源版本" width="620px">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 14px"
        title="登记版本只接收内容哈希与解析器固定信息；同一哈希会按幂等重放处理，不重复建版本。"
      />
      <el-form label-width="120px">
        <el-form-item label="content_hash" required>
          <el-input v-model="sourceVersionDialog.contentHash" maxlength="64" placeholder="64 位十六进制 SHA-256" />
        </el-form-item>
        <el-form-item label="parser_name" required>
          <el-input v-model="sourceVersionDialog.parserName" maxlength="128" placeholder="如 html" />
        </el-form-item>
        <el-form-item label="parser_version" required>
          <el-input v-model="sourceVersionDialog.parserVersion" maxlength="64" placeholder="如 1.0.0" />
        </el-form-item>
        <el-form-item label="HTTP 状态">
          <el-input-number v-model="sourceVersionDialog.httpStatus" :min="100" :max="599" />
        </el-form-item>
        <el-form-item label="字节数">
          <el-input-number v-model="sourceVersionDialog.byteSize" :min="0" :max="100000000" />
        </el-form-item>
        <el-form-item label="版本状态">
          <el-select v-model="sourceVersionDialog.status" style="width: 100%">
            <el-option label="已抓取" value="fetched" />
            <el-option label="已校验" value="verified" />
            <el-option label="草稿" value="draft" />
            <el-option label="失败" value="failed" />
            <el-option label="已隔离" value="quarantined" />
          </el-select>
        </el-form-item>
        <el-form-item label="抓取时间">
          <el-input v-model="sourceVersionDialog.fetchedAt" maxlength="128" placeholder="可选，ISO 时间" />
        </el-form-item>
      </el-form>
      <el-descriptions
        v-if="sourceVersionDialog.result"
        :column="2"
        border
        size="small"
        style="margin-top: 8px"
      >
        <el-descriptions-item label="版本">{{ sourceVersionDialog.result.id || '-' }}</el-descriptions-item>
        <el-descriptions-item label="版本号">{{ sourceVersionDialog.result.version_no ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="幂等重放">
          {{ sourceVersionDialog.result.deduplicated ? '是（内容未变化）' : '否' }}
        </el-descriptions-item>
        <el-descriptions-item label="状态">
          {{ sourceVersionDialog.result.status_label || sourceVersionDialog.result.status || '-' }}
        </el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button @click="sourceVersionDialog.visible = false">关闭</el-button>
        <el-button
          type="primary"
          :loading="sourceVersionDialog.saving"
          :disabled="!sourceVersionDialog.contentHash.trim() || !sourceVersionDialog.parserName.trim() || !sourceVersionDialog.parserVersion.trim()"
          @click="submitSourceVersion"
        >
          登记
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="feedbackDialog.visible" title="回答反馈" width="520px">
      <el-form label-width="90px">
        <el-form-item label="评价">
          <el-radio-group v-model="feedbackDialog.rating">
            <el-radio value="positive">有用</el-radio>
            <el-radio value="negative">需改进</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="原因">
          <el-checkbox-group v-model="feedbackDialog.reasons">
            <el-checkbox value="incorrect">内容不准确</el-checkbox>
            <el-checkbox value="outdated">内容过时</el-checkbox>
            <el-checkbox value="unsafe">安全风险</el-checkbox>
            <el-checkbox value="unclear">表述不清</el-checkbox>
            <el-checkbox value="missing_citation">缺少引用</el-checkbox>
            <el-checkbox value="other">其他</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="feedbackDialog.comment" type="textarea" :rows="3" maxlength="2000" show-word-limit placeholder="可补充具体问题；敏感凭据不会写入反馈。" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="feedbackDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="feedbackDialog.saving" @click="submitFeedback">提交反馈</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="diagnosisDialog.visible" :title="diagnosisDialog.id ? '编辑诊断案例' : '新建诊断案例'" width="560px">
      <el-form label-width="90px">
        <el-form-item label="标题" required>
          <el-input v-model="diagnosisDialog.title" maxlength="200" placeholder="简要描述故障" />
        </el-form-item>
        <el-form-item label="现象">
          <el-input v-model="diagnosisDialog.symptom" type="textarea" :rows="5" maxlength="8000" show-word-limit placeholder="记录可复核的现象、范围和已收集证据" />
        </el-form-item>
        <el-form-item label="关联对话">
          <el-input v-model="diagnosisDialog.conversationId" disabled placeholder="可选" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="diagnosisDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="diagnosisDialog.saving" :disabled="!diagnosisDialog.title.trim()" @click="submitDiagnostic">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="providerDialog.visible" :title="providerDialog.id ? '编辑 Provider' : '新增 Provider'" width="560px">
      <el-form label-width="110px">
        <el-form-item label="名称" required>
          <el-input v-model="providerDialog.name" maxlength="128" placeholder="例如 内网 Ollama" />
        </el-form-item>
        <el-form-item label="类型" required>
          <el-select v-model="providerDialog.providerType" style="width: 100%">
            <el-option v-for="item in providerTypes" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="Base URL">
          <el-input v-model="providerDialog.baseUrl" maxlength="500" placeholder="https://..." />
        </el-form-item>
        <el-form-item label="API Key">
          <el-input v-model="providerDialog.apiKey" type="password" show-password maxlength="4096" :placeholder="providerDialog.id ? '留空表示不修改' : '可留空，稍后配置'" />
        </el-form-item>
        <el-form-item v-if="providerDialog.id" label="清除密钥">
          <el-switch v-model="providerDialog.clearApiKey" />
        </el-form-item>
        <el-form-item label="超时（秒）">
          <el-input-number v-model="providerDialog.timeout" :min="1" :max="600" />
        </el-form-item>
        <el-form-item label="最大重试">
          <el-input-number v-model="providerDialog.maxRetries" :min="0" :max="10" />
        </el-form-item>
        <el-form-item v-if="providerDialog.id" label="启用">
          <el-switch v-model="providerDialog.enabled" />
          <span class="netops-device-sub">启用前必须完成安全评估（外部 Provider 还需 API Key）。</span>
        </el-form-item>
        <el-alert
          v-else
          type="info"
          :closable="false"
          show-icon
          title="新建 Provider 默认关闭；请先保存，再完成安全评估并启用。"
        />
      </el-form>
      <template #footer>
        <el-button @click="providerDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="providerDialog.saving" :disabled="!providerDialog.name.trim()" @click="submitProvider">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="securityDialog.visible" title="Provider 安全评估" width="620px">
      <el-form label-width="150px">
        <el-form-item label="数据区域">
          <el-select v-model="securityDialog.dataRegion" style="width: 100%">
            <el-option label="未知（未完成）" value="unknown" />
            <el-option label="中国境内" value="cn" />
            <el-option label="全球" value="global" />
            <el-option label="本地/内网" value="on_premise" />
          </el-select>
        </el-form-item>
        <el-form-item label="允许数据级别">
          <el-select v-model="securityDialog.classification" style="width: 100%">
            <el-option label="PUBLIC" value="PUBLIC" />
            <el-option label="INTERNAL" value="INTERNAL" />
            <el-option label="CONFIDENTIAL" value="CONFIDENTIAL" />
          </el-select>
        </el-form-item>
        <el-form-item label="确认不再训练">
          <el-switch v-model="securityDialog.noTraining" />
        </el-form-item>
        <el-form-item label="保留天数">
          <el-input-number v-model="securityDialog.retentionDays" :min="0" :max="3650" />
        </el-form-item>
        <el-form-item label="协议/评估编号">
          <el-input v-model="securityDialog.agreementRef" maxlength="512" placeholder="例如 DPA-2026-001（不要填写密钥）" />
        </el-form-item>
        <el-form-item label="评估时间">
          <el-input v-model="securityDialog.reviewedAt" maxlength="64" placeholder="ISO 时间，留空则使用当前时间" />
        </el-form-item>
        <el-form-item label="允许的端点">
          <el-input v-model="securityDialog.endpointPatterns" type="textarea" :rows="2" placeholder="每行一个地址前缀；留空时使用 Base URL" />
        </el-form-item>
        <el-form-item label="紧急停用">
          <el-switch v-model="securityDialog.killSwitch" />
        </el-form-item>
        <el-form-item label="原因/说明">
          <el-input v-model="securityDialog.reasonCode" maxlength="128" placeholder="可选" />
        </el-form-item>
      </el-form>
      <el-alert
        type="warning"
        :closable="false"
        show-icon
        title="安全评估是启用外部模型的前置条件；记录中不要写入真实密钥、账号或内网地址。"
      />
      <template #footer>
        <el-button @click="securityDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="securityDialog.saving" @click="submitSecurity">保存评估</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="modelDialog.visible" :title="modelDialog.id ? '编辑模型' : '新增模型'" width="560px">
      <el-form label-width="120px">
        <el-form-item label="Provider" required>
          <el-select v-model="modelDialog.providerId" style="width: 100%" :disabled="Boolean(modelDialog.id)">
            <el-option v-for="item in providers.items" :key="item.id" :label="`${item.name} · ${item.provider_type}`" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="展示名称">
          <el-input v-model="modelDialog.displayName" maxlength="128" placeholder="例如 Qwen 2.5 72B" />
        </el-form-item>
        <el-form-item label="模型编码" required>
          <el-input v-model="modelDialog.modelCode" maxlength="128" placeholder="例如 qwen2.5:72b" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="modelDialog.modelType" style="width: 100%">
            <el-option label="对话（chat）" value="chat" />
            <el-option label="向量化（embedding）" value="embedding" />
          </el-select>
        </el-form-item>
        <el-form-item label="上下文长度">
          <el-input-number v-model="modelDialog.contextLength" :min="1024" :max="2000000" :step="1024" />
        </el-form-item>
        <el-form-item label="最大输出">
          <el-input-number v-model="modelDialog.maxOutputTokens" :min="1" :max="200000" />
        </el-form-item>
        <el-form-item label="优先级">
          <el-input-number v-model="modelDialog.priority" :min="0" :max="1000" />
        </el-form-item>
        <el-form-item v-if="modelDialog.id" label="启用">
          <el-switch v-model="modelDialog.enabled" />
        </el-form-item>
        <el-form-item v-if="modelDialog.id" label="设为默认">
          <el-switch v-model="modelDialog.isDefault" />
        </el-form-item>
        <el-alert
          v-if="!modelDialog.id"
          type="info"
          :closable="false"
          show-icon
          title="新模型默认关闭；Provider 完成安全评估后可显式启用。"
        />
      </el-form>
      <template #footer>
        <el-button @click="modelDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="modelDialog.saving" :disabled="!modelDialog.providerId || !modelDialog.modelCode.trim()" @click="submitAiModel">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="uatSignDialog.visible" title="UAT 用例签署" width="520px">
      <el-form label-width="100px">
        <el-form-item label="用例">
          <span>{{ uatSignDialog.caseId }}</span>
        </el-form-item>
        <el-form-item label="结论">
          <el-radio-group v-model="uatSignDialog.decision">
            <el-radio value="approved">通过</el-radio>
            <el-radio value="partial">部分通过</el-radio>
            <el-radio value="rejected">未通过</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="uatSignDialog.comment" type="textarea" :rows="3" maxlength="4000" placeholder="部分通过或未通过时必须填写" />
        </el-form-item>
        <el-form-item label="证据引用">
          <el-input v-model="uatSignDialog.evidenceRef" maxlength="1024" placeholder="可选，默认使用证据包路径" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uatSignDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="uatSignDialog.saving" @click="submitUatSign">签署</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="uatHistoryDialog.visible" title="UAT 签署历史" width="720px">
      <div class="netops-device-sub">用例 {{ uatHistoryDialog.caseId }}</div>
      <el-table v-loading="uatHistoryDialog.loading" :data="uatHistoryDialog.items" size="small" empty-text="暂无签署记录">
        <el-table-column label="变更" width="150">
          <template #default="{ row }">{{ uatStatusLabel(row.previous_status) }} → {{ uatStatusLabel(row.new_status) }}</template>
        </el-table-column>
        <el-table-column prop="reviewer_name" label="签署人" width="130" />
        <el-table-column prop="comment" label="备注" min-width="220" show-overflow-tooltip />
        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <el-drawer v-model="traceDetail.visible" title="检索轨迹详情" size="60%">
      <div v-loading="traceDetail.loading">
        <template v-if="traceDetail.item">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="轨迹标识" :span="2">{{ traceDetail.item.trace_id }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag size="small" :type="traceStatusType(traceDetail.item.status)">{{ traceStatusLabel(traceDetail.item.status) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="来源">{{ traceDetail.item.source || '-' }}</el-descriptions-item>
            <el-descriptions-item label="记录时间">{{ formatTime(traceDetail.item.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="请求标识">{{ traceDetail.item.request_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="候选 / 去重 / 最终">
              {{ traceDetail.item.candidate_count || 0 }} / {{ traceDetail.item.dedup_document_count || 0 }} / {{ traceDetail.item.final_document_count || 0 }}
            </el-descriptions-item>
            <el-descriptions-item label="需澄清">{{ traceDetail.item.clarification_required ? '是' : '否' }}</el-descriptions-item>
            <el-descriptions-item label="查询哈希" :span="2">{{ traceDetail.item.query_hash || '-' }}</el-descriptions-item>
            <el-descriptions-item label="操作者哈希" :span="2">{{ traceDetail.item.actor_hash || '-' }}</el-descriptions-item>
          </el-descriptions>
          <div class="netops-device-sub" style="margin: 14px 0 6px">完整元数据（已脱敏，不含原始查询、分块与凭据）</div>
          <pre class="netops-trace-json">{{ traceDetailJson }}</pre>
        </template>
        <el-empty v-else-if="!traceDetail.loading" description="检索轨迹不存在或已被清理" />
      </div>
    </el-drawer>

    <el-drawer v-model="ingestionDetail.visible" title="导入作业详情" size="62%">
      <div v-loading="ingestionDetail.loading">
        <template v-if="ingestionDetail.item">
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="作业标识" :span="2">{{ ingestionDetail.item.id }}</el-descriptions-item>
            <el-descriptions-item label="类型">{{ ingestionDetail.item.job_kind || '-' }}</el-descriptions-item>
            <el-descriptions-item label="执行状态">
              <el-tag size="small" :type="ingestionStateType(ingestionDetail.item.execution_state)">
                {{ ingestionDetail.item.execution_state_label || ingestionDetail.item.execution_state || '-' }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="阶段">{{ ingestionDetail.item.phase_label || ingestionDetail.item.phase || '-' }}</el-descriptions-item>
            <el-descriptions-item label="进度">{{ Number(ingestionDetail.item.progress_percent || 0) }}%</el-descriptions-item>
            <el-descriptions-item label="创建时间">{{ formatTime(ingestionDetail.item.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="开始时间">{{ formatTime(ingestionDetail.item.started_at) }}</el-descriptions-item>
            <el-descriptions-item label="结束时间">{{ formatTime(ingestionDetail.item.finished_at) }}</el-descriptions-item>
            <el-descriptions-item label="总数">{{ ingestionDetail.item.total_count || 0 }}</el-descriptions-item>
            <el-descriptions-item label="成功">{{ ingestionDetail.item.succeeded_count || 0 }}</el-descriptions-item>
            <el-descriptions-item label="失败">{{ ingestionDetail.item.failed_count || 0 }}</el-descriptions-item>
            <el-descriptions-item label="重试">{{ ingestionDetail.item.retry_count || 0 }} / {{ ingestionDetail.item.max_retries || 0 }}</el-descriptions-item>
            <el-descriptions-item label="重试来源">{{ ingestionDetail.item.retry_of_job_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="取消原因">{{ ingestionDetail.item.cancellation_reason || '-' }}</el-descriptions-item>
          </el-descriptions>

          <div class="netops-device-sub" style="margin: 14px 0 6px">阶段流转</div>
          <el-table :data="ingestionDetail.item.phase_history || []" size="small" empty-text="暂无阶段记录">
            <el-table-column label="时间" width="180">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column prop="before" label="原阶段" width="140" />
            <el-table-column prop="after_label" label="新阶段" width="140" />
            <el-table-column prop="after" label="阶段标识" min-width="140" />
          </el-table>

          <div class="netops-device-sub" style="margin: 14px 0 6px">错误明细（{{ (ingestionDetail.item.errors || []).length }}）</div>
          <el-table :data="ingestionDetail.item.errors || []" size="small" empty-text="没有错误">
            <el-table-column label="时间" width="180">
              <template #default="{ row }">{{ formatTime(row.occurred_at) }}</template>
            </el-table-column>
            <el-table-column prop="code_label" label="错误" width="160" show-overflow-tooltip />
            <el-table-column prop="safe_message" label="说明" min-width="200" show-overflow-tooltip />
            <el-table-column prop="phase" label="阶段" width="110" />
            <el-table-column label="可重试" width="90">
              <template #default="{ row }">{{ row.retryable ? '是' : '否' }}</template>
            </el-table-column>
          </el-table>

          <div class="netops-device-sub" style="margin: 14px 0 6px">审计事件</div>
          <el-table :data="ingestionDetail.item.audit_events || []" size="small" empty-text="暂无审计事件">
            <el-table-column label="时间" width="180">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column prop="event_type" label="事件" width="200" />
            <el-table-column prop="attempt_no" label="尝试次数" width="110" />
          </el-table>
        </template>
        <el-empty v-else-if="!ingestionDetail.loading" description="导入作业不存在或已清理" />
      </div>
    </el-drawer>

    <el-dialog v-model="sopDialog.visible" title="导入企业 SOP" width="560px">
      <el-form label-width="96px">
        <el-form-item label="SOP 文件" required>
          <el-upload
            :auto-upload="false"
            :limit="1"
            :on-change="(file) => (sopDialog.file = file.raw)"
            :on-remove="() => (sopDialog.file = null)"
            accept=".md,.markdown,.txt,.log,.html,.htm,.json,.yaml,.yml,.csv,.xml,.conf,.cfg,.ini,.pdf,.docx"
          >
            <el-button>选择文件</el-button>
            <template #tip>
              <div class="el-upload__tip">分类由引擎固定为 INTERNAL，不接受外部来源 URL；单文件 ≤20 MB。</div>
            </template>
          </el-upload>
        </el-form-item>
        <el-form-item label="标题">
          <el-input v-model="sopDialog.title" placeholder="可选，例如 交换机割接标准流程" maxlength="256" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="sopDialog.description" type="textarea" :rows="3" placeholder="可选" maxlength="4000" />
        </el-form-item>
        <el-form-item label="负责人">
          <el-input v-model="sopDialog.owner" placeholder="可选" maxlength="256" />
        </el-form-item>
        <el-form-item label="部门">
          <el-input v-model="sopDialog.department" placeholder="可选" maxlength="256" />
        </el-form-item>
        <el-form-item label="最大重试">
          <el-input-number v-model="sopDialog.maxRetries" :min="0" :max="5" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="sopDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="sopDialog.saving" :disabled="!sopDialog.file" @click="submitSopImport">导入</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="officialDialog.visible" title="导入本地官方文件" width="600px">
      <el-form label-width="110px">
        <el-form-item label="官方文件" required>
          <el-upload
            :auto-upload="false"
            :limit="1"
            :on-change="(file) => (officialDialog.file = file.raw)"
            :on-remove="() => (officialDialog.file = null)"
            accept=".md,.markdown,.txt,.log,.html,.htm,.json,.yaml,.yml,.csv,.xml,.conf,.cfg,.ini,.pdf,.docx"
          >
            <el-button>选择文件</el-button>
            <template #tip>
              <div class="el-upload__tip">需命中官方来源白名单，且条款复核状态为 approved / waived / not_required；单文件 ≤20 MB。</div>
            </template>
          </el-upload>
        </el-form-item>
        <el-form-item label="来源 URL" required>
          <el-input v-model="officialDialog.sourceUrl" placeholder="https://vendor.example/docs/page" maxlength="4096" />
        </el-form-item>
        <el-form-item label="来源类型">
          <el-select v-model="officialDialog.sourceKind" style="width: 100%">
            <el-option label="产品页" value="product_page" />
            <el-option label="发行说明" value="release_notes" />
            <el-option label="配置指南" value="configuration_guide" />
            <el-option label="命令参考" value="command_reference" />
          </el-select>
        </el-form-item>
        <el-form-item label="厂商" required>
          <el-input v-model="officialDialog.vendor" placeholder="例如 VendorA" maxlength="128" />
        </el-form-item>
        <el-form-item label="产品族" required>
          <el-input v-model="officialDialog.productFamily" placeholder="例如 核心交换机" maxlength="256" />
        </el-form-item>
        <el-form-item label="主版本" required>
          <el-input v-model="officialDialog.versionPrimary" placeholder="例如 V200R010" maxlength="128" />
        </el-form-item>
        <el-form-item label="兼容版本" required>
          <el-input v-model="officialDialog.versionCompatibility" placeholder="例如 V200R008,V200R009" maxlength="128" />
        </el-form-item>
        <el-form-item label="条款复核">
          <el-select v-model="officialDialog.termsReviewStatus" style="width: 100%">
            <el-option label="已批准" value="approved" />
            <el-option label="已豁免" value="waived" />
            <el-option label="无需复核" value="not_required" />
          </el-select>
        </el-form-item>
        <el-form-item label="复核人">
          <el-input v-model="officialDialog.reviewer" placeholder="可选" maxlength="256" />
        </el-form-item>
        <el-form-item label="证据 URL">
          <el-input v-model="officialDialog.evidenceUrl" placeholder="可选，需与来源 URL 一致" maxlength="4096" />
        </el-form-item>
        <el-form-item label="最大重试">
          <el-input-number v-model="officialDialog.maxRetries" :min="0" :max="5" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="officialDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="officialDialog.saving" :disabled="!officialDialog.file" @click="submitOfficialImport">导入</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="officialUrlDialog.visible" title="导入官方 URL" width="640px">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 14px"
        title="URL 需命中官方来源白名单并通过 robots 预检；仅登记版本时作业停在「已获取」，勾选同步发布后会在同一请求内完成解析、分块与索引。"
      />
      <el-form label-width="120px">
        <el-form-item label="官方 URL" required>
          <el-input v-model="officialUrlDialog.url" maxlength="4096" placeholder="https://..." />
        </el-form-item>
        <el-form-item label="厂商" required>
          <el-input v-model="officialUrlDialog.vendor" maxlength="128" />
        </el-form-item>
        <el-form-item label="产品系列" required>
          <el-input v-model="officialUrlDialog.productFamily" maxlength="256" />
        </el-form-item>
        <el-form-item label="主版本" required>
          <el-input v-model="officialUrlDialog.versionPrimary" maxlength="128" placeholder="如 10.1" />
        </el-form-item>
        <el-form-item label="兼容版本" required>
          <el-input v-model="officialUrlDialog.versionCompatibility" maxlength="128" placeholder="如 10.0" />
        </el-form-item>
        <el-form-item label="条款复核" required>
          <el-select v-model="officialUrlDialog.termsReviewStatus" style="width: 100%">
            <el-option label="已批准" value="approved" />
            <el-option label="已豁免" value="waived" />
            <el-option label="无需条款" value="not_required" />
          </el-select>
        </el-form-item>
        <el-form-item label="来源类型">
          <el-select v-model="officialUrlDialog.sourceKind" style="width: 100%">
            <el-option label="产品页面" value="product_page" />
            <el-option label="官方链接" value="official_url" />
            <el-option label="配置指南" value="configuration_guide" />
            <el-option label="命令参考" value="command_reference" />
            <el-option label="版本说明" value="release_note" />
            <el-option label="排障指南" value="troubleshooting_guide" />
            <el-option label="产品支持" value="product_support" />
          </el-select>
        </el-form-item>
        <el-form-item label="复核人">
          <el-input v-model="officialUrlDialog.reviewer" maxlength="256" placeholder="可选，默认当前账号" />
        </el-form-item>
        <el-form-item label="名称">
          <el-input v-model="officialUrlDialog.name" maxlength="256" placeholder="可选，例如「厂商 型号 特性」" />
        </el-form-item>
        <el-form-item label="同步发布">
          <el-switch v-model="officialUrlDialog.publish" />
          <span class="netops-device-sub" style="margin-left: 8px">开启后立即解析、分块并写入知识库</span>
        </el-form-item>
      </el-form>
      <el-descriptions v-if="officialUrlDialog.result" :column="2" border size="small">
        <el-descriptions-item label="结果">
          {{ officialUrlDialog.result.success ? '已受理' : '导入失败' }}
        </el-descriptions-item>
        <el-descriptions-item label="作业">
          {{ officialUrlDialog.result.job?.id || '-' }} / {{ officialUrlDialog.result.job?.execution_state_label || '-' }}
        </el-descriptions-item>
        <el-descriptions-item label="续流">
          {{ officialUrlDialog.result.continuation_required ? '需要' : '已完成' }}
        </el-descriptions-item>
        <el-descriptions-item label="发布">
          {{ officialUrlDialog.result.published ? `已发布，分块 ${officialUrlDialog.result.publication?.chunk_count || 0}` : '未发布' }}
        </el-descriptions-item>
        <el-descriptions-item label="版本" :span="2">
          {{ officialUrlDialog.result.version?.id || '未登记版本' }}
          <span v-if="officialUrlDialog.result.version?.content_hash"> · {{ officialUrlDialog.result.version.content_hash.slice(0, 12) }}…</span>
        </el-descriptions-item>
        <el-descriptions-item v-if="officialUrlDialog.result.error" label="错误" :span="2">
          {{ officialUrlDialog.result.error.code_label || officialUrlDialog.result.error.code }}（{{ officialUrlDialog.result.error.code }}）
        </el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button @click="officialUrlDialog.visible = false">关闭</el-button>
        <el-button
          type="primary"
          :loading="officialUrlDialog.saving"
          :disabled="!officialUrlCanSubmit"
          @click="submitOfficialUrl"
        >
          开始导入
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="officialReviewDialog.visible" title="复核官方来源建议" width="620px">
      <el-form label-width="110px">
        <el-form-item label="建议标识">
          <span class="netops-device-sub">{{ officialReviewDialog.id }}</span>
        </el-form-item>
        <el-form-item label="建议 URL">
          <span class="netops-device-sub" style="word-break: break-all">{{ officialReviewDialog.suggestedUrl || '-' }}</span>
        </el-form-item>
        <el-form-item label="复核结论" required>
          <el-radio-group v-model="officialReviewDialog.decision">
            <el-radio value="approve">通过并导入</el-radio>
            <el-radio value="reject">驳回</el-radio>
          </el-radio-group>
        </el-form-item>
        <template v-if="officialReviewDialog.decision === 'approve'">
          <el-form-item label="厂商" required>
            <el-input v-model="officialReviewDialog.vendor" maxlength="128" />
          </el-form-item>
          <el-form-item label="型号" required>
            <el-input v-model="officialReviewDialog.productModel" maxlength="256" />
          </el-form-item>
          <el-form-item label="软件版本" required>
            <el-input v-model="officialReviewDialog.softwareRelease" maxlength="128" />
          </el-form-item>
          <el-form-item label="特性" required>
            <el-input v-model="officialReviewDialog.feature" maxlength="128" />
          </el-form-item>
          <el-form-item label="官方 URL" required>
            <el-input v-model="officialReviewDialog.url" maxlength="4096" placeholder="默认沿用建议 URL" />
          </el-form-item>
          <el-form-item label="来源类型">
            <el-select v-model="officialReviewDialog.sourceKind" style="width: 100%">
              <el-option label="产品页" value="product_page" />
              <el-option label="配置指南" value="configuration_guide" />
              <el-option label="命令参考" value="command_reference" />
              <el-option label="发行说明" value="release_note" />
              <el-option label="排障指南" value="troubleshooting_guide" />
              <el-option label="产品支持" value="product_support" />
            </el-select>
          </el-form-item>
        </template>
      </el-form>
      <template #footer>
        <el-button @click="officialReviewDialog.visible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="officialReviewDialog.saving"
          :disabled="!officialReviewCanSubmit"
          @click="submitOfficialReview"
        >{{ officialReviewDialog.decision === 'approve' ? '通过并导入' : '驳回' }}</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="officialSeedDialog.visible" title="批量采集官方 Seed" width="820px">
      <el-form label-width="96px">
        <el-form-item label="采集参数">
          <div class="netops-inline-fields">
            <span>限速（次/分）</span>
            <el-input-number v-model="officialSeedDialog.rate" :min="1" :max="30" size="small" />
            <span>并发</span>
            <el-input-number v-model="officialSeedDialog.concurrency" :min="1" :max="4" size="small" />
            <span>退避基数（秒）</span>
            <el-input-number v-model="officialSeedDialog.backoff" :min="0" :max="5" :step="0.25" :precision="2" size="small" />
          </div>
        </el-form-item>
      </el-form>
      <div class="netops-toolbar">
        <span class="netops-device-sub">每条 Seed 必须是已复核的官方 URL（1–20 条），URL 规范化后不能重复；任一条未通过白名单预检时整批拒绝。</span>
        <el-button v-if="canManage" size="small" plain :disabled="officialSeedDialog.items.length >= 20" @click="addOfficialSeedItem">添加条目</el-button>
      </div>
      <div class="netops-seed-list">
        <div v-for="(item, index) in officialSeedDialog.items" :key="index" class="netops-seed-item">
          <div class="netops-seed-head">
            <span class="netops-device-sub">第 {{ index + 1 }} 条</span>
            <el-button link type="danger" size="small" @click="removeOfficialSeedItem(index)">移除</el-button>
          </div>
          <el-form label-width="96px" size="small">
            <el-form-item label="官方 URL" required>
              <el-input v-model="item.url" maxlength="4096" placeholder="https://vendor.example/docs/page" />
            </el-form-item>
            <el-form-item label="厂商" required>
              <el-input v-model="item.vendor" maxlength="128" />
            </el-form-item>
            <el-form-item label="产品族" required>
              <el-input v-model="item.productFamily" maxlength="256" />
            </el-form-item>
            <el-form-item label="主版本" required>
              <el-input v-model="item.versionPrimary" maxlength="128" />
            </el-form-item>
            <el-form-item label="兼容版本" required>
              <el-input v-model="item.versionCompatibility" maxlength="128" />
            </el-form-item>
            <el-form-item label="来源类型">
              <el-select v-model="item.sourceKind" style="width: 100%">
                <el-option label="产品页" value="product_page" />
                <el-option label="配置指南" value="configuration_guide" />
                <el-option label="命令参考" value="command_reference" />
                <el-option label="发行说明" value="release_note" />
                <el-option label="排障指南" value="troubleshooting_guide" />
                <el-option label="产品支持" value="product_support" />
              </el-select>
            </el-form-item>
            <el-form-item label="条款复核">
              <el-select v-model="item.termsReviewStatus" style="width: 100%">
                <el-option label="已批准" value="approved" />
                <el-option label="已豁免" value="waived" />
                <el-option label="无需复核" value="not_required" />
              </el-select>
            </el-form-item>
            <el-form-item label="复核人">
              <el-input v-model="item.reviewer" maxlength="256" placeholder="可选" />
            </el-form-item>
          </el-form>
        </div>
      </div>
      <template v-if="officialSeedDialog.result" #footer>
        <div class="netops-seed-result">
          <span class="netops-device-sub">
            批次 {{ officialSeedDialog.result.batch_id || '-' }}：共 {{ officialSeedDialog.result.item_count }} 条，
            成功 {{ officialSeedDialog.result.succeeded_count }} 条，失败 {{ officialSeedDialog.result.failed_count }} 条，
            耗时 {{ officialSeedDialog.result.elapsed_ms }} ms
          </span>
        </div>
        <el-button @click="officialSeedDialog.visible = false">关闭</el-button>
      </template>
      <template v-else #footer>
        <el-button @click="officialSeedDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="officialSeedDialog.saving" :disabled="!officialSeedCanSubmit" @click="submitOfficialSeedBatch">开始采集</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="uploadDialog.visible" title="上传知识文档" width="560px">
      <el-form label-width="92px">
        <el-form-item label="知识库">
          <el-select v-model="uploadDialog.knowledgeBaseId" clearable placeholder="默认知识库" style="width: 100%">
            <el-option v-for="item in bases.items" :key="item.id" :label="item.name || item.id" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="文档文件">
          <el-upload
            ref="uploadRef"
            :auto-upload="false"
            :limit="1"
            :on-change="onUploadFileChange"
            :on-remove="onUploadFileRemove"
            accept=".md,.markdown,.txt,.text,.log,.html,.htm,.json,.yaml,.yml,.csv,.xml,.conf,.cfg,.ini"
          >
            <el-button>选择文件</el-button>
            <template #tip>
              <div class="el-upload__tip">支持 Markdown、文本、日志、HTML、JSON、YAML、CSV、XML、Conf、INI，UTF-8 编码，≤8 MB。</div>
            </template>
          </el-upload>
        </el-form-item>
        <el-form-item label="厂商">
          <el-select
            v-model="uploadDialog.vendor"
            filterable
            allow-create
            default-first-option
            clearable
            :loading="knowledgeOptions.loading"
            placeholder="可选，例如 Huawei"
            style="width: 100%"
          >
            <el-option v-for="vendor in vendorOptionValues" :key="vendor" :label="vendor" :value="vendor" />
          </el-select>
        </el-form-item>
        <el-form-item label="平台">
          <el-select
            v-model="uploadDialog.platform"
            filterable
            allow-create
            default-first-option
            clearable
            :loading="knowledgeOptions.loading"
            placeholder="可选，例如 VRP"
            style="width: 100%"
          >
            <el-option
              v-for="platform in platformOptionValues(uploadDialog.vendor)"
              :key="platform"
              :label="platform"
              :value="platform"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="目录路径">
          <el-input v-model="uploadDialog.directoryPath" placeholder="可选，例如 官方文档/Huawei" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uploadDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="uploadDialog.saving" :disabled="!uploadDialog.file" @click="submitUpload">上传</el-button>
      </template>
    </el-dialog>

    <input ref="fileInputRef" type="file" accept=".zip,application/zip" hidden @change="onImportFile" />

    <NetopsDocumentVersionsDialog
      v-model="versionsDialog.visible"
      :document="versionsDialog.document"
      :can-manage="canManage"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Download, Reading, RefreshRight, Upload } from '@element-plus/icons-vue'
import {
  batchDeleteKnowledgeDocuments,
  createKnowledgeBase,
  createKnowledgeDirectory,
  deleteKnowledgeDirectory,
  exportKnowledgeDocuments,
  createKnowledgeConversation,
  createKnowledgeCatalogModel,
  createKnowledgeSource,
  deleteKnowledgeCatalogModel,
  deleteKnowledgeConversation,
  deleteKnowledgeSource,
  disableKnowledgeSource,
  getKnowledgeConversation,
  getKnowledgeConversationFeedback,
  submitKnowledgeConversationFeedback,
  setKnowledgeConversationModel,
  getKnowledgeAssistantStatus,
  listKnowledgeAssistantModels,
  streamKnowledgeAssistant,
  createKnowledgeDiagnosticCase,
  listKnowledgeDiagnosticCases,
  updateKnowledgeDiagnosticCase,
  listKnowledgeProviders,
  createKnowledgeProvider,
  updateKnowledgeProvider,
  deleteKnowledgeProvider,
  saveKnowledgeProviderSecurity,
  listKnowledgeModels,
  createKnowledgeModel,
  updateKnowledgeModel,
  deleteKnowledgeModel,
  listKnowledgeUatCases,
  getAiExperimentObservability,
  runKnowledgeEvaluation,
  listKnowledgeRetrievalTraces,
  getKnowledgeRetrievalTrace,
  listKnowledgeIngestionJobs,
  getKnowledgeIngestionJob,
  cancelKnowledgeIngestionJob,
  retryKnowledgeIngestionJob,
  importKnowledgeEnterpriseSop,
  importKnowledgeOfficialFile,
  listKnowledgeOfficialSuggestions,
  reviewKnowledgeOfficialSuggestion,
  submitKnowledgeOfficialSeedBatch,
  importKnowledgeOfficialUrl,
  listKnowledgeOfficialSiteAlerts,
  signKnowledgeUatCase,
  getKnowledgeUatHistory,
  listKnowledgeConversations,
  enableKnowledgeSource,
  getKnowledgeCatalog,
  getKnowledgeCollectionBoundary,
  listKnowledgeCatalogVersions,
  previewKnowledgeCatalogVersion,
  importKnowledgeCatalogVersion,
  rollbackKnowledgeCatalogVersion,
  listKnowledgeCollections,
  createKnowledgeCollection,
  updateKnowledgeCollection,
  archiveKnowledgeCollection,
  getKnowledgeDocument,
  getKnowledgeReindexJob,
  getKnowledgeStats,
  getKnowledgeOptions,
  importKnowledgeBundle,
  uploadKnowledgeDocument,
  listKnowledgeBases,
  listKnowledgeDirectories,
  listKnowledgeDocuments,
  listKnowledgeSources,
  listKnowledgeSourceVersions,
  listKnowledgeSourceRefreshObservations,
  getKnowledgeSourceRefreshStatus,
  fetchKnowledgeSource,
  registerKnowledgeSourceVersion,
  performKnowledgeDocumentAction,
  reindexKnowledgeDocument,
  renameKnowledgeDirectory,
  resolveKnowledgeCatalogAlias,
  updateKnowledgeCatalogModel,
  validateKnowledgeSource,
} from '@/api/modules/netops'
import NetopsDocumentVersionsDialog from '@/components/netops/NetopsDocumentVersionsDialog.vue'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.knowledge.manage'))
const filteredSources = computed(() => {
  const needle = sourceSearch.value.trim().toLowerCase()
  if (!needle) return sources.items
  return sources.items.filter((item) =>
    `${item.name || ''} ${item.canonical_url || ''}`.toLowerCase().includes(needle)
  )
})
const reindexJobType = computed(() => {
  const status = String(reindexJob.status || '').toLowerCase()
  if (status === 'completed') return reindexJob.errors?.length ? 'warning' : 'success'
  if (status === 'failed' || status === 'cancelled') return 'error'
  if (status === 'retry_wait') return 'warning'
  return 'info'
})

const statusOptions = [
  { value: 'active', label: '启用' },
  { value: 'draft', label: '草稿' },
  { value: 'published', label: '已发布' },
  { value: 'quarantined', label: '隔离' },
  { value: 'superseded', label: '已取代' },
  { value: 'disabled', label: '已停用' },
  { value: 'all', label: '全部' },
]

const activeTab = ref('documents')
const exporting = ref(false)
const importing = ref(false)
const fileInputRef = ref(null)
const uploadRef = ref(null)
const uploadDialog = reactive({
  visible: false,
  saving: false,
  file: null,
  knowledgeBaseId: '',
  vendor: '',
  platform: '',
  directoryPath: '',
})
const loading = reactive({
  stats: false,
  documents: false,
  directories: false,
  bases: false,
  sources: false,
  catalog: false,
  collections: false,
  catalogVersions: false,
  alias: false,
  conversations: false,
  messages: false,
  assistant: false,
  diagnostic: false,
  providers: false,
  aiModels: false,
  uat: false,
  traces: false,
  evaluation: false,
  ingestion: false,
  officialSuggestions: false,
  officialAlerts: false,
})
const reindexJob = reactive({ id: '', status: '', operation: '', processed: 0, total: 0, progress_percent: 0, errors: [] })
let reindexTimer = null

const stats = reactive({ total_documents: 0, total_chunks: 0, total_vendors: 0, ready_indexes: 0 })
const knowledgeOptions = reactive({ loading: false, assetCount: 0, vendors: [] })
const vendorOptionValues = computed(() => knowledgeOptions.vendors.map((item) => item.value))
const filters = reactive({ search: '', vendor: '', sourceType: '', status: 'active' })
const documents = reactive({ items: [], total: 0, page: 1, pageSize: 20 })
const selectedDocuments = ref([])
const directories = reactive({ items: [], total: 0 })
const bases = reactive({ items: [] })
const sources = reactive({ items: [] })
const sourceStatus = ref('all')
const sourceSearch = ref('')
const sourceDetail = reactive({
  visible: false,
  loading: false,
  tab: 'versions',
  source: null,
  status: null,
  versions: { items: [], total: 0, page: 1, pageSize: 10 },
  observations: { items: [], total: 0, page: 1, pageSize: 10 },
})
const sourceFetchDialog = reactive({
  visible: false,
  running: false,
  method: 'GET',
  result: null,
})
const sourceVersionDialog = reactive({
  visible: false,
  saving: false,
  contentHash: '',
  parserName: 'html',
  parserVersion: '1.0.0',
  httpStatus: null,
  byteSize: null,
  status: 'fetched',
  fetchedAt: '',
  result: null,
})
const catalog = reactive({ items: [], total: 0, collectionKind: '' })
const catalogSearch = ref('')
const catalogStatus = ref('all')
const collections = reactive({ items: [], total: 0 })
const collectionStatus = ref('all')
const catalogVersions = reactive({
  items: [], activeVersionId: '', persistence_notice: '', rollback_supported: false,
})
const catalogVersionDialog = reactive({
  visible: false, version: '', bundle: '', previewing: false, importing: false, result: null,
})
const collectionBoundary = reactive({ persistence_notice: '', persistence_status: '' })
const collectionDialog = reactive({
  visible: false, saving: false, id: '', code: '', name: '', description: '',
  status: 'draft', allowedRoles: [], allowedSites: [], modelRefs: [],
  expectedUpdatedAt: '', updatedAt: '',
})
const aliasQuery = ref('')
const aliasResult = ref([])
const conversations = reactive({ items: [] })
const activeConversationId = ref('')
const chatMessages = ref([])
const chatMessage = ref('')
const sending = ref(false)
const chatMessagesRef = ref(null)
const assistantStatus = reactive({
  enabled: false,
  external_enabled: false,
  ready: false,
  chat_ready: false,
  embedding_ready: false,
  provider_total: 0,
  provider_enabled: 0,
  provider_keyed: 0,
  security_evaluated: 0,
  message: '',
})
const chatModels = reactive({ items: [], default_model_id: '' })
const selectedModelId = ref('')
const pendingClarification = ref(null)
const clarificationValues = reactive({})
const streamState = reactive({ active: false, answer: '', progress: [], citations: [], error: '' })
let streamAbort = null
const feedbackMap = reactive({})
const feedbackDialog = reactive({
  visible: false, saving: false, messageId: '', rating: 'positive', reasons: [], comment: '',
})
const diagnosisDialog = reactive({
  visible: false, saving: false, id: '', title: '', symptom: '', conversationId: '',
})
const diagnosticCases = reactive({ items: [], total: 0, counts: {} })
const diagnosticStatus = ref('all')
const diagnosticSearch = ref('')
const providerTypes = [
  'deepseek', 'anthropic', 'openai', 'openai_compatible', 'qwen', 'azure_openai', 'ollama', 'local',
]
const providers = reactive({ items: [] })
const aiModels = reactive({ items: [] })
const providerDialog = reactive({
  visible: false, saving: false, id: '', name: '', providerType: 'openai_compatible',
  baseUrl: '', apiKey: '', clearApiKey: false, timeout: 30, maxRetries: 3, enabled: false,
})
const securityDialog = reactive({
  visible: false, saving: false, id: '', providerName: '', dataRegion: 'unknown',
  classification: 'PUBLIC', noTraining: false, retentionDays: null, agreementRef: '',
  reviewedAt: '', endpointPatterns: '', killSwitch: false, reasonCode: '',
})
const modelDialog = reactive({
  visible: false, saving: false, id: '', providerId: '', displayName: '', modelCode: '',
  modelType: 'chat', contextLength: 131072, maxOutputTokens: 16384, priority: 10,
  enabled: false, isDefault: false,
})
const uat = reactive({
  items: [], total: 0, summary: {}, campaign_summary: {}, suites: [], vendors: [],
  campaign_label: '', evidence_ref: '',
})
const uatFilters = reactive({ suite: '', vendor: '', status: 'all', search: '' })
const uatSignDialog = reactive({ visible: false, saving: false, caseId: '', decision: 'approved', comment: '', evidenceRef: '' })
const uatHistoryDialog = reactive({ visible: false, loading: false, caseId: '', items: [] })
const traces = reactive({ items: [], total: 0, limit: 50, status: 'all', redacted: true })
const evaluation = reactive({
  schema_version: '',
  database: '',
  redacted: true,
  runs: [],
  rollouts: [],
  shadow_observations: [],
})
const evaluationLimit = ref(50)
const evaluationError = ref('')
const runningEvaluation = ref(false)
const evaluationRun = ref(null)
const evaluationRunError = ref('')
const traceFilters = reactive({ status: 'all', limit: 50 })
const traceDetail = reactive({ visible: false, loading: false, item: null })
const traceStatusSummary = computed(() => {
  const summary = { hit: 0, no_match: 0, clarification_required: 0, not_run: 0 }
  for (const item of traces.items) {
    const status = String(item.status || 'not_run')
    if (status in summary) summary[status] += 1
  }
  return summary
})
const traceDetailJson = computed(() => (
  traceDetail.item ? JSON.stringify(traceDetail.item, null, 2) : ''
))
const ingestionJobs = reactive({ items: [], total: 0, page: 1, pageSize: 20 })
const ingestionFilters = reactive({ execution_state: 'all', job_kind: 'all', search: '' })
const ingestionDetail = reactive({ visible: false, loading: false, item: null })
const ingestionStatusSummary = computed(() => {
  const summary = { running: 0, succeeded: 0, failed: 0, cancelled: 0 }
  for (const item of ingestionJobs.items) {
    const state = String(item.execution_state || '')
    if (state === 'running' || state === 'queued' || state === 'retry_wait' || state === 'paused') summary.running += 1
    else if (state in summary) summary[state] += 1
  }
  return summary
})
const sopDialog = reactive({
  visible: false,
  saving: false,
  file: null,
  title: '',
  description: '',
  owner: '',
  department: '',
  maxRetries: 1,
})
const officialDialog = reactive({
  visible: false,
  saving: false,
  file: null,
  sourceUrl: '',
  sourceKind: 'product_page',
  vendor: '',
  productFamily: '',
  versionPrimary: '',
  versionCompatibility: '',
  termsReviewStatus: 'approved',
  reviewer: '',
  evidenceUrl: '',
  maxRetries: 1,
})
const officialSuggestions = reactive({ items: [], total: 0, page: 1, pageSize: 20, status: 'pending', search: '' })
const officialSuggestionSummary = computed(() => {
  const summary = { pending: 0, approved: 0, rejected: 0, imported: 0 }
  for (const item of officialSuggestions.items) {
    const status = String(item.status || '')
    if (status in summary) summary[status] += 1
  }
  return summary
})
const officialSiteAlerts = reactive({ items: [] })
const officialReviewDialog = reactive({
  visible: false,
  saving: false,
  id: '',
  suggestedUrl: '',
  decision: 'approve',
  vendor: '',
  productModel: '',
  softwareRelease: '',
  feature: '',
  url: '',
  sourceKind: 'product_page',
})
const officialReviewCanSubmit = computed(() => {
  if (!officialReviewDialog.id) return false
  if (officialReviewDialog.decision === 'reject') return true
  return Boolean(
    officialReviewDialog.vendor.trim()
    && officialReviewDialog.productModel.trim()
    && officialReviewDialog.softwareRelease.trim()
    && officialReviewDialog.feature.trim()
    && officialReviewDialog.url.trim()
  )
})
function blankOfficialSeedItem() {
  return {
    url: '',
    vendor: '',
    productFamily: '',
    versionPrimary: '',
    versionCompatibility: '',
    sourceKind: 'product_page',
    termsReviewStatus: 'approved',
    reviewer: '',
  }
}
const officialSeedDialog = reactive({
  visible: false,
  saving: false,
  rate: 6,
  concurrency: 2,
  backoff: 0.25,
  items: [],
  result: null,
})
const officialSeedCanSubmit = computed(() => (
  officialSeedDialog.items.length > 0
  && officialSeedDialog.items.every((item) => (
    item.url.trim()
    && item.vendor.trim()
    && item.productFamily.trim()
    && item.versionPrimary.trim()
    && item.versionCompatibility.trim()
  ))
))
const officialUrlDialog = reactive({
  visible: false,
  saving: false,
  url: '',
  sourceKind: 'product_page',
  vendor: '',
  productFamily: '',
  versionPrimary: '',
  versionCompatibility: '',
  termsReviewStatus: 'approved',
  reviewer: '',
  name: '',
  publish: false,
  result: null,
})
const officialUrlCanSubmit = computed(() => Boolean(
  officialUrlDialog.url.trim()
  && officialUrlDialog.vendor.trim()
  && officialUrlDialog.productFamily.trim()
  && officialUrlDialog.versionPrimary.trim()
  && officialUrlDialog.versionCompatibility.trim()
  && officialUrlDialog.termsReviewStatus
))
const diagnosticStatusCards = [
  { value: 'open', label: '待处理' },
  { value: 'investigating', label: '排查中' },
  { value: 'resolved', label: '已解决' },
  { value: 'archived', label: '已归档' },
]
const clarificationFields = computed(() => pendingClarification.value?.missing_fields || [])
const clarificationHasValue = computed(() => Object.values(clarificationValues).some((value) => String(value || '').trim()))
const sourceDialog = reactive({
  visible: false,
  saving: false,
  name: '',
  canonicalUrl: '',
  sourceType: 'official_vendor',
  trustLevel: 'official',
  vendor: '',
  platform: '',
})
const catalogDialog = reactive({
  visible: false,
  saving: false,
  id: '',
  vendorCode: '',
  vendorName: '',
  familyCode: '',
  familyName: '',
  seriesCode: '',
  seriesName: '',
  modelCode: '',
  displayName: '',
  status: 'draft',
  osFamily: '',
  primaryVersion: '',
  description: '',
  updatedAt: '',
})

const detail = reactive({ visible: false, loading: false, tab: 'chunks', document: null })
const versionsDialog = reactive({ visible: false, document: {} })
const directoryDialog = reactive({
  visible: false,
  title: '新建目录',
  saving: false,
  mode: 'create',
  parentId: null,
  parentName: '',
  directoryId: '',
  name: '',
})
const baseDialog = reactive({ visible: false, saving: false, name: '', description: '' })
const reindexDialog = reactive({
  visible: false,
  saving: false,
  documentId: '',
  documentName: '',
  operation: 'reparse',
  dryRun: false,
})

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

function statusLabel(value) {
  const map = { active: '启用', draft: '草稿', published: '已发布', quarantined: '隔离', superseded: '已取代', disabled: '已停用' }
  return map[String(value || '').toLowerCase()] || value || '-'
}
function statusTagType(value) {
  const key = String(value || '').toLowerCase()
  if (key === 'active' || key === 'published') return 'success'
  if (key === 'quarantined') return 'danger'
  if (key === 'disabled' || key === 'superseded') return 'info'
  return 'warning'
}
function sourceTypeLabel(value) {
  const map = { user_document: '用户文档', sample: '样例数据', 'kb_import': '知识库导入' }
  return map[String(value || '')] || value || '-'
}
function registryTypeLabel(value) {
  const map = {
    official_vendor: '厂商官网',
    official_product: '官方产品资料',
    enterprise: '企业资料',
    internal: '内部资料',
    user_upload: '用户上传',
    api: 'API 来源',
  }
  return map[String(value || '')] || value || '-'
}
function freshnessLabel(value) {
  const map = { healthy: '正常', attention: '需关注', failed: '抓取失败', never_checked: '未检查' }
  return map[String(value || '').toLowerCase()] || value || '-'
}
function freshnessTagType(value) {
  const key = String(value || '').toLowerCase()
  if (key === 'healthy') return 'success'
  if (key === 'attention') return 'warning'
  if (key === 'failed') return 'danger'
  return 'info'
}
function observationOutcomeLabel(value) {
  const map = {
    not_modified: '未变更', unchanged: '未变更', changed: '已变更',
    failed: '失败', removed: '已移除', replacement: '已替换',
    version_updated: '版本更新',
  }
  return map[String(value || '').toLowerCase()] || value || '-'
}
function detectionLabel(value) {
  const map = {
    none: '无', etag: 'ETag', last_modified: 'Last-Modified', content_hash: '内容哈希',
    version_signal: '版本信号', removed: '来源移除', replacement: '地址替换',
    version_updated: '版本更新', unchanged: '未变更',
  }
  return map[String(value || '').toLowerCase()] || value || '-'
}
function formatBytes(value) {
  const size = Number(value)
  if (!Number.isFinite(size) || size <= 0) return '-'
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}
function shortHash(value) {
  const text = String(value || '')
  return text.length > 16 ? `${text.slice(0, 12)}…${text.slice(-4)}` : text || '-'
}
function trustLabel(value) {
  const map = { trusted: '可信', internal: '内部', untrusted: '未验证' }
  return map[String(value || '').toLowerCase()] || value || '-'
}
function governanceLabel(value) {
  const map = { ready: '就绪', pending: '待治理', blocked: '已阻断', rejected: '未通过' }
  return map[String(value || '').toLowerCase()] || value || '-'
}
function excerpt(value) {
  const text = String(value || '').replace(/\s+/g, ' ').trim()
  return text.length > 160 ? `${text.slice(0, 160)}…` : (text || '-')
}
function prettyJson(value) {
  try {
    return JSON.stringify(value ?? {}, null, 2)
  } catch (error) {
    return String(value ?? '')
  }
}

async function loadStats() {
  loading.stats = true
  try {
    const data = await getKnowledgeStats()
    Object.assign(stats, {
      total_documents: Number(data?.total_documents || 0),
      total_chunks: Number(data?.total_chunks || 0),
      total_vendors: Number(data?.total_vendors || 0),
      ready_indexes: Number(data?.ready_indexes || 0),
    })
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.stats = false
  }
}

async function loadKnowledgeOptions() {
  knowledgeOptions.loading = true
  try {
    const data = await getKnowledgeOptions()
    knowledgeOptions.vendors = Array.isArray(data?.vendors) ? data.vendors : []
    knowledgeOptions.assetCount = Number(data?.asset_count || 0)
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    knowledgeOptions.loading = false
  }
}

function platformOptionValues(vendor) {
  const value = String(vendor || '').trim()
  if (!value) return []
  const matched = knowledgeOptions.vendors.find((item) => item.value === value)
  return (matched?.platforms || []).map((item) => item.value)
}

async function loadDocuments(page = documents.page) {
  loading.documents = true
  try {
    const data = await listKnowledgeDocuments({
      search: filters.search.trim(),
      vendor: filters.vendor.trim(),
      source_type: filters.sourceType || undefined,
      status: filters.status,
      page,
      page_size: documents.pageSize,
    })
    documents.items = Array.isArray(data?.items) ? data.items : []
    documents.total = Number(data?.total || 0)
    documents.page = Number(data?.page || page)
    documents.pageSize = Number(data?.page_size || documents.pageSize)
    selectedDocuments.value = []
  } catch (error) {
    documents.items = []
    documents.total = 0
  } finally {
    loading.documents = false
  }
}

function resetDocuments() {
  loadDocuments(1)
}
function changePage(page) {
  loadDocuments(page)
}
function changePageSize(size) {
  documents.pageSize = size
  loadDocuments(1)
}
function onDocumentSelection(rows) {
  selectedDocuments.value = rows
}

async function loadDirectories() {
  loading.directories = true
  try {
    const data = await listKnowledgeDirectories()
    directories.items = Array.isArray(data?.items) ? data.items : []
    directories.total = Number(data?.total || 0)
  } catch (error) {
    directories.items = []
    directories.total = 0
  } finally {
    loading.directories = false
  }
}

async function loadBases() {
  loading.bases = true
  try {
    const data = await listKnowledgeBases()
    bases.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    bases.items = []
  } finally {
    loading.bases = false
  }
}

async function loadSources() {
  loading.sources = true
  try {
    const data = await listKnowledgeSources({ status: sourceStatus.value })
    sources.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    sources.items = []
  } finally {
    loading.sources = false
  }
}

async function loadCatalog() {
  loading.catalog = true
  try {
    const data = await getKnowledgeCatalog({
      search: catalogSearch.value.trim(),
      status: catalogStatus.value,
    })
    catalog.items = Array.isArray(data?.items) ? data.items : []
    catalog.total = Number(data?.total || 0)
    catalog.collectionKind = data?.collection_kind || ''
  } catch (error) {
    catalog.items = []
    catalog.total = 0
  } finally {
    loading.catalog = false
  }
}

async function loadCollections() {
  loading.collections = true
  try {
    const [data, boundary] = await Promise.all([
      listKnowledgeCollections({ status: collectionStatus.value }),
      getKnowledgeCollectionBoundary(),
    ])
    collections.items = Array.isArray(data?.items) ? data.items : []
    collections.total = Number(data?.total || 0)
    collectionBoundary.persistence_notice = data?.persistence_notice || boundary?.persistence_notice || ''
    collectionBoundary.persistence_status = data?.persistence_status || boundary?.persistence_status || ''
  } catch (error) {
    collections.items = []
    collections.total = 0
  } finally {
    loading.collections = false
  }
}

async function loadCatalogVersions() {
  loading.catalogVersions = true
  try {
    const data = await listKnowledgeCatalogVersions()
    catalogVersions.items = Array.isArray(data?.versions) ? data.versions : []
    catalogVersions.activeVersionId = data?.active_version_id || ''
    catalogVersions.persistence_notice = data?.persistence_notice || ''
    catalogVersions.rollback_supported = Boolean(data?.rollback_supported)
  } catch (error) {
    catalogVersions.items = []
  } finally {
    loading.catalogVersions = false
  }
}

function openVersionPreviewDialog() {
  Object.assign(catalogVersionDialog, {
    visible: true, version: '', bundle: '', previewing: false, importing: false, result: null,
  })
}

function parseVersionBundle() {
  const text = catalogVersionDialog.bundle.trim()
  if (!text) {
    ElMessage.warning('请填写版本包 JSON')
    return null
  }
  try {
    const parsed = JSON.parse(text)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      ElMessage.warning('版本包必须是 JSON 对象')
      return null
    }
    return parsed
  } catch (error) {
    ElMessage.warning('版本包不是合法 JSON')
    return null
  }
}

async function previewCatalogVersion() {
  const bundle = parseVersionBundle()
  if (!bundle) return
  const version = catalogVersionDialog.version.trim()
  if (version) bundle.version = version
  catalogVersionDialog.previewing = true
  try {
    catalogVersionDialog.result = await previewKnowledgeCatalogVersion(bundle)
  } catch (error) {
    catalogVersionDialog.result = null
  } finally {
    catalogVersionDialog.previewing = false
  }
}

async function importCatalogVersion() {
  const bundle = parseVersionBundle()
  if (!bundle) return
  const version = catalogVersionDialog.version.trim()
  if (version) bundle.version = version
  bundle.confirm = true
  bundle.expected_active_version_id = catalogVersions.activeVersionId
  catalogVersionDialog.importing = true
  try {
    await importKnowledgeCatalogVersion(bundle)
    ElMessage.success('目录版本已导入')
    catalogVersionDialog.visible = false
    await Promise.all([loadCatalogVersions(), loadCatalog()])
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    catalogVersionDialog.importing = false
  }
}

async function rollbackCatalogVersion(row) {
  try {
    await ElMessageBox.confirm(`确认回滚到目录版本「${row.version}」？`, '回滚确认', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await rollbackKnowledgeCatalogVersion(row.version_id, {
      confirm: true,
      expected_active_version_id: catalogVersions.activeVersionId,
    })
    ElMessage.success('目录版本已回滚')
    await Promise.all([loadCatalogVersions(), loadCatalog()])
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function openCollectionDialog(row = null) {
  const acl = row?.acl || {}
  Object.assign(collectionDialog, {
    visible: true,
    saving: false,
    id: row?.id || '',
    code: row?.code || '',
    name: row?.name || '',
    description: row?.description || '',
    status: row?.status === 'archived' ? 'disabled' : (row?.status || 'draft'),
    allowedRoles: [...(acl.allowed_roles || [])],
    allowedSites: [...(acl.allowed_site_ids || [])],
    modelRefs: [...(row?.catalog_model_refs || [])],
    expectedUpdatedAt: row?.updated_at || '',
    updatedAt: row?.updated_at || '',
  })
}

async function saveCollection() {
  const code = collectionDialog.code.trim()
  const name = collectionDialog.name.trim()
  if (!collectionDialog.id && !code) {
    ElMessage.warning('请填写集合编码')
    return
  }
  if (!name) {
    ElMessage.warning('请填写集合名称')
    return
  }
  collectionDialog.saving = true
  try {
    const acl = {
      allowed_roles: collectionDialog.allowedRoles,
      allowed_site_ids: collectionDialog.allowedSites,
    }
    if (collectionDialog.id) {
      const data = { name, description: collectionDialog.description, acl, catalog_model_refs: collectionDialog.modelRefs, status: collectionDialog.status }
      if (collectionDialog.expectedUpdatedAt.trim()) data.expected_updated_at = collectionDialog.expectedUpdatedAt.trim()
      await updateKnowledgeCollection(collectionDialog.id, data)
      ElMessage.success('集合已更新')
    } else {
      await createKnowledgeCollection({
        code,
        name,
        description: collectionDialog.description,
        acl,
        catalog_model_refs: collectionDialog.modelRefs,
      })
      ElMessage.success('集合已创建')
    }
    collectionDialog.visible = false
    await loadCollections()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    collectionDialog.saving = false
  }
}

async function archiveCollection(row) {
  try {
    await ElMessageBox.confirm(`确认归档自定义集合「${row.name || row.code}」？归档后不可再编辑。`, '归档确认', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await archiveKnowledgeCollection(row.id, { confirm: true, expected_updated_at: row.updated_at || '' })
    ElMessage.success('集合已归档')
    await loadCollections()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function openCatalogDialog(row = null) {
  Object.assign(catalogDialog, {
    visible: true,
    saving: false,
    id: row?.product_model_id || '',
    vendorCode: row?.vendor_id || '',
    vendorName: row?.vendor_name || '',
    familyCode: row?.family_code || '',
    familyName: row?.family_name || '',
    seriesCode: row?.series_code || '',
    seriesName: row?.series_name || '',
    modelCode: row?.model_code || '',
    displayName: row?.display_name || row?.model_code || '',
    status: row?.status || 'draft',
    osFamily: row?.software_scope?.os_family || '',
    primaryVersion: row?.software_scope?.primary_version || '',
    description: row?.description || '',
    updatedAt: row?.updated_at || '',
  })
}

async function saveCatalogModel() {
  if (catalogDialog.id) {
    if (!catalogDialog.displayName.trim()) {
      ElMessage.warning('请填写显示名称')
      return
    }
    const payload = {
      display_name: catalogDialog.displayName.trim(),
      description: catalogDialog.description.trim(),
      status: catalogDialog.status,
    }
    if (catalogDialog.updatedAt) payload.expected_updated_at = catalogDialog.updatedAt
    catalogDialog.saving = true
    try {
      await updateKnowledgeCatalogModel(catalogDialog.id, payload)
      catalogDialog.visible = false
      ElMessage.success('自定义型号已更新')
      await loadCatalog()
    } catch (error) {
      // 错误提示由请求层统一处理
    } finally {
      catalogDialog.saving = false
    }
    return
  }
  const required = ['vendorCode', 'vendorName', 'familyCode', 'familyName', 'seriesCode', 'seriesName', 'modelCode', 'displayName']
  if (required.some((field) => !String(catalogDialog[field] || '').trim())) {
    ElMessage.warning('请填写厂商、系列、子系列与型号的编码和名称')
    return
  }
  const softwareScope = {}
  if (catalogDialog.osFamily.trim()) softwareScope.os_family = catalogDialog.osFamily.trim()
  if (catalogDialog.primaryVersion.trim()) softwareScope.primary_version = catalogDialog.primaryVersion.trim()
  const payload = {
    vendor_code: catalogDialog.vendorCode.trim(),
    vendor_name: catalogDialog.vendorName.trim(),
    family_code: catalogDialog.familyCode.trim(),
    family_name: catalogDialog.familyName.trim(),
    series_code: catalogDialog.seriesCode.trim(),
    series_name: catalogDialog.seriesName.trim(),
    model_code: catalogDialog.modelCode.trim(),
    display_name: catalogDialog.displayName.trim(),
    status: catalogDialog.status,
    description: catalogDialog.description.trim(),
  }
  if (Object.keys(softwareScope).length) payload.software_scope = softwareScope
  catalogDialog.saving = true
  try {
    await createKnowledgeCatalogModel(payload)
    catalogDialog.visible = false
    ElMessage.success('自定义型号已创建')
    await loadCatalog()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    catalogDialog.saving = false
  }
}

async function archiveCatalogModel(row) {
  try {
    await ElMessageBox.confirm(
      `确定归档自定义型号「${row.display_name || row.model_code}」？归档后默认列表不再展示。`,
      '归档型号',
      { type: 'warning' }
    )
  } catch (error) {
    return
  }
  try {
    await deleteKnowledgeCatalogModel(row.product_model_id)
    ElMessage.success('型号已归档')
    await loadCatalog()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function resolveAlias() {
  const query = aliasQuery.value.trim()
  if (!query) {
    ElMessage.warning('请输入型号或别名')
    return
  }
  loading.alias = true
  try {
    const data = await resolveKnowledgeCatalogAlias({ query, limit: 10 })
    aliasResult.value = Array.isArray(data?.candidates) ? data.candidates : []
    if (!aliasResult.value.length) ElMessage.info('未匹配到产品型号')
  } catch (error) {
    aliasResult.value = []
  } finally {
    loading.alias = false
  }
}

function openSourceDialog() {
  Object.assign(sourceDialog, {
    visible: true,
    saving: false,
    name: '',
    canonicalUrl: '',
    sourceType: 'official_vendor',
    trustLevel: 'official',
    vendor: '',
    platform: '',
  })
  if (!knowledgeOptions.vendors.length) loadKnowledgeOptions()
}

async function submitSource() {
  const name = sourceDialog.name.trim()
  const canonicalUrl = sourceDialog.canonicalUrl.trim()
  if (!name || !canonicalUrl) {
    ElMessage.warning('请填写名称与 URL')
    return
  }
  const metadata = {}
  if (sourceDialog.vendor.trim()) metadata.vendor = sourceDialog.vendor.trim()
  if (sourceDialog.platform.trim()) metadata.platform_code = sourceDialog.platform.trim()
  sourceDialog.saving = true
  try {
    await createKnowledgeSource({
      name,
      canonical_url: canonicalUrl,
      source_type: sourceDialog.sourceType,
      trust_level: sourceDialog.trustLevel,
      metadata,
    })
    sourceDialog.visible = false
    ElMessage.success('来源已创建，请先校验再启用')
    await loadSources()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    sourceDialog.saving = false
  }
}

async function sourceAction(row, action) {
  if (action === 'validate') {
    try {
      const result = await validateKnowledgeSource(row.id)
      if (result?.valid) ElMessage.success('校验通过')
      else ElMessage.warning((result?.reasons || []).join('；') || '校验未通过')
      await loadSources()
    } catch (error) {
      // 错误提示由请求层统一处理
    }
    return
  }
  if (action === 'enable') {
    try {
      await enableKnowledgeSource(row.id)
      ElMessage.success('来源已启用')
      await loadSources()
    } catch (error) {
      // 错误提示由请求层统一处理
    }
    return
  }
  const label = action === 'disable' ? '停用' : '删除'
  try {
    await ElMessageBox.confirm(`确认${label}来源「${row.name || row.canonical_url}」？文档会保留。`, `${label}确认`, {
      type: 'warning',
    })
  } catch (error) {
    return
  }
  try {
    if (action === 'disable') await disableKnowledgeSource(row.id, { reason: '页面停用' })
    else await deleteKnowledgeSource(row.id)
    ElMessage.success(`已${label}`)
    await loadSources()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function openSourceFetch() {
  if (!sourceDetail.source?.id) return
  Object.assign(sourceFetchDialog, { visible: true, running: false, result: null })
}

async function submitSourceFetch() {
  if (!sourceDetail.source?.id) return
  sourceFetchDialog.running = true
  try {
    const data = await fetchKnowledgeSource(sourceDetail.source.id, {
      method: sourceFetchDialog.method,
    })
    sourceFetchDialog.result = data || null
    const outcome = data?.refresh?.outcome || '已完成'
    if (data?.version?.id) {
      ElMessage.success(
        data.version.deduplicated ? `抓取完成：内容未变化（${outcome}）` : `抓取完成：已登记版本 ${data.version.id}`
      )
    } else {
      ElMessage.success(`抓取完成：${outcome}`)
    }
    await reloadSourceDetail()
    await loadSources()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    sourceFetchDialog.running = false
  }
}

function openSourceVersionDialog() {
  if (!sourceDetail.source?.id) return
  Object.assign(sourceVersionDialog, {
    visible: true,
    saving: false,
    contentHash: '',
    parserName: 'html',
    parserVersion: '1.0.0',
    httpStatus: null,
    byteSize: null,
    status: 'fetched',
    fetchedAt: '',
    result: null,
  })
}

async function submitSourceVersion() {
  if (!sourceDetail.source?.id) return
  const payload = {
    content_hash: sourceVersionDialog.contentHash.trim(),
    parser_name: sourceVersionDialog.parserName.trim(),
    parser_version: sourceVersionDialog.parserVersion.trim(),
    status: sourceVersionDialog.status,
  }
  if (sourceVersionDialog.httpStatus !== null && sourceVersionDialog.httpStatus !== undefined) {
    payload.http_status = sourceVersionDialog.httpStatus
  }
  if (sourceVersionDialog.byteSize !== null && sourceVersionDialog.byteSize !== undefined) {
    payload.byte_size = sourceVersionDialog.byteSize
  }
  if (sourceVersionDialog.fetchedAt.trim()) {
    payload.fetched_at = sourceVersionDialog.fetchedAt.trim()
  }
  sourceVersionDialog.saving = true
  try {
    const data = await registerKnowledgeSourceVersion(sourceDetail.source.id, payload)
    sourceVersionDialog.result = data || null
    ElMessage.success(data?.deduplicated ? '内容未变化，已按幂等重放处理' : '版本已登记')
    await reloadSourceDetail()
    await loadSources()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    sourceVersionDialog.saving = false
  }
}

function openSourceDetail(row) {
  Object.assign(sourceDetail, {
    visible: true,
    tab: 'versions',
    source: row,
    status: null,
    versions: { items: [], total: 0, page: 1, pageSize: 10 },
    observations: { items: [], total: 0, page: 1, pageSize: 10 },
  })
  reloadSourceDetail()
}

async function reloadSourceDetail() {
  if (!sourceDetail.source?.id) return
  sourceDetail.loading = true
  try {
    const [status, versions, observations] = await Promise.all([
      getKnowledgeSourceRefreshStatus(sourceDetail.source.id),
      listKnowledgeSourceVersions(sourceDetail.source.id, {
        page: sourceDetail.versions.page,
        page_size: sourceDetail.versions.pageSize,
      }),
      listKnowledgeSourceRefreshObservations(sourceDetail.source.id, {
        limit: 50,
        page: sourceDetail.observations.page,
        page_size: sourceDetail.observations.pageSize,
      }),
    ])
    sourceDetail.status = status || null
    sourceDetail.versions.items = Array.isArray(versions?.items) ? versions.items : []
    sourceDetail.versions.total = Number(versions?.total || 0)
    sourceDetail.observations.items = Array.isArray(observations?.items) ? observations.items : []
    sourceDetail.observations.total = Number(observations?.total || 0)
  } catch (error) {
    sourceDetail.status = null
    sourceDetail.versions.items = []
    sourceDetail.observations.items = []
  } finally {
    sourceDetail.loading = false
  }
}

async function changeSourceDetailPage(kind, page) {
  if (!sourceDetail.source?.id) return
  const target = sourceDetail[kind]
  target.page = page
  sourceDetail.loading = true
  try {
    if (kind === 'versions') {
      const data = await listKnowledgeSourceVersions(sourceDetail.source.id, {
        page, page_size: target.pageSize,
      })
      target.items = Array.isArray(data?.items) ? data.items : []
      target.total = Number(data?.total || 0)
    } else {
      const data = await listKnowledgeSourceRefreshObservations(sourceDetail.source.id, {
        limit: 50, page, page_size: target.pageSize,
      })
      target.items = Array.isArray(data?.items) ? data.items : []
      target.total = Number(data?.total || 0)
    }
  } catch (error) {
    target.items = []
  } finally {
    sourceDetail.loading = false
  }
}

async function loadConversations() {
  loading.conversations = true
  try {
    const data = await listKnowledgeConversations({ page: 1, page_size: 50 })
    conversations.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    conversations.items = []
  } finally {
    loading.conversations = false
  }
}

async function loadAssistantContext() {
  loading.assistant = true
  try {
    const [statusData, modelData] = await Promise.all([
      getKnowledgeAssistantStatus(),
      listKnowledgeAssistantModels(),
    ])
    Object.assign(assistantStatus, statusData || {})
    chatModels.items = Array.isArray(modelData?.items) ? modelData.items : []
    chatModels.default_model_id = modelData?.default_model_id || ''
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.assistant = false
  }
}

async function loadConversationFeedback(conversationId) {
  Object.keys(feedbackMap).forEach((key) => delete feedbackMap[key])
  if (!conversationId) return
  try {
    const data = await getKnowledgeConversationFeedback(conversationId)
    ;(data?.items || []).forEach((item) => {
      feedbackMap[item.message_id] = item
    })
  } catch (error) {
    // 反馈是辅助信息，加载失败不阻断对话
  }
}

async function openConversation(row) {
  activeConversationId.value = row.id
  loading.messages = true
  try {
    const data = await getKnowledgeConversation(row.id)
    chatMessages.value = Array.isArray(data?.messages) ? data.messages : []
    pendingClarification.value = data?.conversation?.pending_clarification || null
    Object.keys(clarificationValues).forEach((key) => delete clarificationValues[key])
    selectedModelId.value = data?.conversation?.selected_model_id || ''
    await loadConversationFeedback(row.id)
  } catch (error) {
    chatMessages.value = []
    pendingClarification.value = null
  } finally {
    loading.messages = false
    scrollChatToBottom()
  }
}

async function newConversation() {
  try {
    const data = await createKnowledgeConversation(selectedModelId.value ? { model_id: selectedModelId.value } : {})
    activeConversationId.value = data?.id || ''
    chatMessages.value = []
    pendingClarification.value = null
    await loadConversations()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function scrollChatToBottom() {
  window.setTimeout(() => {
    const element = chatMessagesRef.value
    if (element) element.scrollTop = element.scrollHeight
  }, 0)
}

function upsertProgress(step) {
  if (!step?.id) return
  const index = streamState.progress.findIndex((item) => item.id === step.id)
  if (index >= 0) streamState.progress.splice(index, 1, { ...streamState.progress[index], ...step })
  else streamState.progress.push(step)
}

function handleStreamEvent({ event, data }) {
  if (event === 'meta') {
    if (Array.isArray(data?.citations)) streamState.citations = data.citations
  } else if (event === 'token') {
    streamState.answer += String(data?.content || '')
    scrollChatToBottom()
  } else if (event === 'citation') {
    if (data?.citation) streamState.citations.push(data.citation)
  } else if (event === 'progress') {
    upsertProgress(data)
  } else if (event === 'error') {
    streamState.error = data?.message || '模型服务暂时不可用，请稍后重试。'
  }
}

async function runStream(message, clarificationResponse = null, clearInput = true) {
  if (!message || sending.value) return false
  if (!activeConversationId.value) await newConversation()
  if (!activeConversationId.value) return false
  sending.value = true
  streamAbort = new AbortController()
  Object.assign(streamState, { active: true, answer: '', progress: [], citations: [], error: '' })
  const payload = { message, conversation_id: activeConversationId.value }
  if (selectedModelId.value) payload.model_id = selectedModelId.value
  if (clarificationResponse) payload.clarification_response = clarificationResponse
  let succeeded = false
  try {
    await streamKnowledgeAssistant(payload, {
      signal: streamAbort.signal,
      onEvent: handleStreamEvent,
    })
    succeeded = true
  } catch (error) {
    if (error?.name !== 'AbortError') {
      streamState.error = error?.message || '流式请求失败'
      ElMessage.error(streamState.error)
    }
  } finally {
    sending.value = false
    streamState.active = false
    streamAbort = null
    if (clearInput) chatMessage.value = ''
    if (succeeded && !streamState.error) pendingClarification.value = null
    await openConversation({ id: activeConversationId.value })
    await loadConversations()
  }
  return succeeded
}

async function sendChat() {
  const message = chatMessage.value.trim()
  if (!message) return
  await runStream(message)
}

function stopStreaming() {
  streamAbort?.abort()
}

async function applyConversationModel() {
  if (!activeConversationId.value) return
  try {
    await setKnowledgeConversationModel(activeConversationId.value, {
      model_id: selectedModelId.value || '',
      locked: true,
    })
    ElMessage.success(selectedModelId.value ? '对话模型已切换' : '已恢复默认模型路由')
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function clarificationMessage(values) {
  const parts = Object.entries(values)
    .filter(([, value]) => String(value || '').trim())
    .map(([key, value]) => `${key}: ${String(value).trim()}`)
  return `补充信息：${parts.join('；')}`
}

async function submitClarification(valuesOverride = null) {
  const values = valuesOverride || { ...clarificationValues }
  const clean = Object.fromEntries(
    Object.entries(values).filter(([, value]) => String(value || '').trim())
  )
  if (!Object.keys(clean).length) {
    ElMessage.warning('请至少填写一项补充信息')
    return
  }
  await runStream(clarificationMessage(clean), { values: clean })
}

function answerClarification(field, value) {
  clarificationValues[field] = value
  submitClarification({ [field]: value })
}

async function cancelClarification() {
  await runStream('取消本次补充', { action: 'cancel' })
}

function openFeedback(message, rating) {
  feedbackDialog.visible = true
  feedbackDialog.messageId = message.id
  feedbackDialog.rating = rating
  feedbackDialog.reasons = []
  feedbackDialog.comment = ''
}

async function submitFeedback() {
  if (!feedbackDialog.messageId) return
  feedbackDialog.saving = true
  try {
    const payload = {
      message_id: feedbackDialog.messageId,
      rating: feedbackDialog.rating,
      reasons: feedbackDialog.reasons,
      comment: feedbackDialog.comment.trim(),
    }
    const data = await submitKnowledgeConversationFeedback(activeConversationId.value, payload)
    feedbackMap[data.message_id] = data
    feedbackDialog.visible = false
    ElMessage.success('反馈已记录')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    feedbackDialog.saving = false
  }
}

function openCreateDiagnostic() {
  Object.assign(diagnosisDialog, {
    visible: true, saving: false, id: '', title: '', symptom: '',
    conversationId: activeConversationId.value || '',
  })
}

function openDiagnosticFromMessage(message) {
  Object.assign(diagnosisDialog, {
    visible: true,
    saving: false,
    id: '',
    title: `对话诊断：${String(message.content || '').slice(0, 40)}`,
    symptom: String(message.content || ''),
    conversationId: activeConversationId.value || '',
  })
}

async function submitDiagnostic() {
  const title = diagnosisDialog.title.trim()
  if (!title) return
  diagnosisDialog.saving = true
  try {
    await createKnowledgeDiagnosticCase({
      title,
      symptom: diagnosisDialog.symptom,
      conversation_id: diagnosisDialog.conversationId || undefined,
    })
    diagnosisDialog.visible = false
    ElMessage.success('诊断案例已创建')
    activeTab.value = 'diagnostic'
    await loadDiagnosticCases()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    diagnosisDialog.saving = false
  }
}

const diagnosticTransitionMap = {
  open: [
    { value: 'investigating', label: '开始排查' },
    { value: 'resolved', label: '标记解决' },
    { value: 'archived', label: '归档' },
  ],
  investigating: [
    { value: 'resolved', label: '标记解决' },
    { value: 'archived', label: '归档' },
    { value: 'open', label: '退回待处理' },
  ],
  resolved: [
    { value: 'archived', label: '归档' },
    { value: 'investigating', label: '重新排查' },
  ],
  archived: [{ value: 'open', label: '重新打开' }],
}

function diagnosticTransitions(status) {
  return diagnosticTransitionMap[status] || []
}

function diagnosticStatusLabel(status) {
  return { open: '待处理', investigating: '排查中', resolved: '已解决', archived: '已归档' }[status] || status
}

function diagnosticStatusType(status) {
  return { open: 'warning', investigating: 'primary', resolved: 'success', archived: 'info' }[status] || 'info'
}

async function transitionDiagnostic(row, status) {
  try {
    await updateKnowledgeDiagnosticCase(row.id, { status })
    ElMessage.success('案例状态已更新')
    await loadDiagnosticCases()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function loadDiagnosticCases() {
  loading.diagnostic = true
  try {
    const data = await listKnowledgeDiagnosticCases({
      status: diagnosticStatus.value,
      search: diagnosticSearch.value.trim(),
      page_size: 100,
    })
    diagnosticCases.items = Array.isArray(data?.items) ? data.items : []
    diagnosticCases.total = Number(data?.total || 0)
    diagnosticCases.counts = data?.counts || {}
  } catch (error) {
    diagnosticCases.items = []
  } finally {
    loading.diagnostic = false
  }
}

async function loadModelConfig() {
  await loadAssistantContext()
  loading.providers = true
  loading.aiModels = true
  try {
    const [providerData, modelData] = await Promise.all([
      listKnowledgeProviders(),
      listKnowledgeModels(),
    ])
    providers.items = Array.isArray(providerData?.items) ? providerData.items : []
    aiModels.items = Array.isArray(modelData?.items) ? modelData.items : []
  } catch (error) {
    providers.items = []
    aiModels.items = []
  } finally {
    loading.providers = false
    loading.aiModels = false
  }
}

function openProviderDialog(row = null) {
  Object.assign(providerDialog, {
    visible: true,
    saving: false,
    id: row?.id || '',
    name: row?.name || '',
    providerType: row?.provider_type || 'openai_compatible',
    baseUrl: row?.base_url || '',
    apiKey: '',
    clearApiKey: false,
    timeout: row?.timeout || 30,
    maxRetries: row?.max_retries ?? 3,
    enabled: Boolean(row?.enabled),
  })
}

async function submitProvider() {
  const payload = {
    name: providerDialog.name.trim(),
    provider_type: providerDialog.providerType,
    base_url: providerDialog.baseUrl.trim() || null,
    timeout: providerDialog.timeout,
    max_retries: providerDialog.maxRetries,
  }
  if (providerDialog.apiKey) payload.api_key = providerDialog.apiKey
  if (providerDialog.clearApiKey) payload.clear_api_key = true
  if (providerDialog.id) payload.enabled = providerDialog.enabled
  providerDialog.saving = true
  try {
    if (providerDialog.id) await updateKnowledgeProvider(providerDialog.id, payload)
    else await createKnowledgeProvider(payload)
    providerDialog.visible = false
    providerDialog.apiKey = ''
    ElMessage.success('Provider 已保存')
    await loadModelConfig()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    providerDialog.saving = false
  }
}

async function toggleProvider(row) {
  try {
    await updateKnowledgeProvider(row.id, { enabled: !row.enabled })
    ElMessage.success(row.enabled ? 'Provider 已停用' : 'Provider 已启用')
    await loadModelConfig()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function removeProvider(row) {
  try {
    await ElMessageBox.confirm(`确认删除 Provider「${row.name}」？`, '删除 Provider', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await deleteKnowledgeProvider(row.id)
    ElMessage.success('Provider 已删除')
    await loadModelConfig()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function openSecurityDialog(row) {
  const security = row.security || {}
  Object.assign(securityDialog, {
    visible: true,
    saving: false,
    id: row.id,
    providerName: row.name,
    dataRegion: security.data_region || 'unknown',
    classification: security.allowed_data_classification || 'PUBLIC',
    noTraining: Boolean(security.no_training_confirmed),
    retentionDays: security.retention_days ?? null,
    agreementRef: security.data_processing_agreement_ref || '',
    reviewedAt: security.agreement_reviewed_at || '',
    endpointPatterns: (security.approved_endpoint_patterns || []).join('\n'),
    killSwitch: Boolean(security.kill_switch),
    reasonCode: security.reason_code || '',
  })
}

async function submitSecurity() {
  securityDialog.saving = true
  try {
    const patterns = securityDialog.endpointPatterns
      .split('\n')
      .map((item) => item.trim())
      .filter(Boolean)
    await saveKnowledgeProviderSecurity(securityDialog.id, {
      data_region: securityDialog.dataRegion,
      allowed_data_classification: securityDialog.classification,
      no_training_confirmed: securityDialog.noTraining,
      retention_days: securityDialog.retentionDays,
      data_processing_agreement_ref: securityDialog.agreementRef.trim(),
      agreement_reviewed_at: securityDialog.reviewedAt.trim(),
      approved_endpoint_patterns: patterns,
      kill_switch: securityDialog.killSwitch,
      reason_code: securityDialog.reasonCode.trim(),
    })
    securityDialog.visible = false
    ElMessage.success('安全评估已记录')
    await loadModelConfig()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    securityDialog.saving = false
  }
}

function openModelDialog(row = null) {
  Object.assign(modelDialog, {
    visible: true,
    saving: false,
    id: row?.id || '',
    providerId: row?.provider_id || providers.items[0]?.id || '',
    displayName: row?.display_name || row?.name || '',
    modelCode: row?.model_code || '',
    modelType: row?.model_type || 'chat',
    contextLength: row?.context_length || 131072,
    maxOutputTokens: row?.max_output_tokens || 16384,
    priority: row?.priority ?? 10,
    enabled: Boolean(row?.enabled),
    isDefault: Boolean(row?.is_default),
  })
}

async function submitAiModel() {
  const payload = {
    provider_id: modelDialog.providerId,
    display_name: modelDialog.displayName.trim() || undefined,
    model_code: modelDialog.modelCode.trim(),
    model_type: modelDialog.modelType,
    context_length: modelDialog.contextLength,
    max_output_tokens: modelDialog.maxOutputTokens,
    priority: modelDialog.priority,
  }
  if (modelDialog.id) {
    payload.enabled = modelDialog.enabled
    payload.is_default = modelDialog.isDefault
  }
  modelDialog.saving = true
  try {
    if (modelDialog.id) await updateKnowledgeModel(modelDialog.id, payload)
    else await createKnowledgeModel(payload)
    modelDialog.visible = false
    ElMessage.success('模型已保存')
    await loadModelConfig()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    modelDialog.saving = false
  }
}

async function toggleModel(row) {
  try {
    await updateKnowledgeModel(row.id, { enabled: !row.enabled })
    ElMessage.success(row.enabled ? '模型已停用' : '模型已启用')
    await loadModelConfig()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function makeDefaultModel(row) {
  try {
    await updateKnowledgeModel(row.id, { is_default: true, enabled: true })
    ElMessage.success('已设为默认模型')
    await loadModelConfig()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function removeAiModel(row) {
  try {
    await ElMessageBox.confirm(`确认删除模型「${row.display_name || row.model_code}」？`, '删除模型', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await deleteKnowledgeModel(row.id)
    ElMessage.success('模型已删除')
    await loadModelConfig()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function uatStatusLabel(status) {
  return { pending: '待签署', approved: '已通过', partial: '部分通过', rejected: '未通过' }[status] || status || '待签署'
}

function uatStatusType(status) {
  return { approved: 'success', partial: 'warning', rejected: 'danger', pending: 'info' }[status] || 'info'
}

async function loadUat() {
  loading.uat = true
  try {
    const data = await listKnowledgeUatCases({
      suite: uatFilters.suite || undefined,
      vendor: uatFilters.vendor || undefined,
      status: uatFilters.status,
      search: uatFilters.search.trim(),
    })
    uat.items = Array.isArray(data?.items) ? data.items : []
    uat.total = Number(data?.total || 0)
    uat.summary = data?.summary || {}
    uat.campaign_summary = data?.campaign_summary || {}
    uat.suites = data?.suites || []
    uat.vendors = data?.vendors || []
    uat.campaign_label = data?.campaign_label || ''
    uat.evidence_ref = data?.evidence_ref || ''
  } catch (error) {
    uat.items = []
  } finally {
    loading.uat = false
  }
}

function openUatSign(row) {
  Object.assign(uatSignDialog, {
    visible: true, saving: false, caseId: row.case_id,
    decision: 'approved', comment: '', evidenceRef: row.evidence_ref || '',
  })
}

async function submitUatSign() {
  uatSignDialog.saving = true
  try {
    await signKnowledgeUatCase(uatSignDialog.caseId, {
      decision: uatSignDialog.decision,
      comment: uatSignDialog.comment.trim(),
      evidence_ref: uatSignDialog.evidenceRef.trim(),
    })
    uatSignDialog.visible = false
    ElMessage.success('UAT 用例已签署')
    await loadUat()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    uatSignDialog.saving = false
  }
}

async function openUatHistory(row) {
  uatHistoryDialog.visible = true
  uatHistoryDialog.caseId = row.case_id
  uatHistoryDialog.items = []
  uatHistoryDialog.loading = true
  try {
    const data = await getKnowledgeUatHistory(row.case_id)
    uatHistoryDialog.items = Array.isArray(data) ? data : (data?.items || [])
  } catch (error) {
    uatHistoryDialog.items = []
  } finally {
    uatHistoryDialog.loading = false
  }
}

function traceStatusLabel(status) {
  return {
    hit: '命中',
    no_match: '未命中',
    clarification_required: '需澄清',
    not_run: '未运行',
  }[status] || status || '未运行'
}

function traceStatusType(status) {
  return {
    hit: 'success',
    no_match: 'info',
    clarification_required: 'warning',
    not_run: 'info',
  }[status] || 'info'
}

async function loadEvaluation() {
  loading.evaluation = true
  evaluationError.value = ''
  try {
    const data = await getAiExperimentObservability({ limit: evaluationLimit.value })
    evaluation.schema_version = data?.schema_version || ''
    evaluation.database = data?.database || ''
    evaluation.redacted = data?.redacted !== false
    evaluation.runs = Array.isArray(data?.runs) ? data.runs : []
    evaluation.rollouts = Array.isArray(data?.rollouts) ? data.rollouts : []
    evaluation.shadow_observations = Array.isArray(data?.shadow_observations)
      ? data.shadow_observations
      : []
  } catch (error) {
    evaluation.runs = []
    evaluation.rollouts = []
    evaluation.shadow_observations = []
    evaluationError.value = error?.response?.data?.detail || '实验观测暂不可用。'
  } finally {
    loading.evaluation = false
  }
}

async function runEvaluation() {
  runningEvaluation.value = true
  evaluationRunError.value = ''
  try {
    evaluationRun.value = await runKnowledgeEvaluation()
  } catch (error) {
    evaluationRun.value = null
    evaluationRunError.value = error?.response?.data?.detail || '评测运行失败或暂不可用。'
  } finally {
    runningEvaluation.value = false
  }
}

async function loadTraces() {
  loading.traces = true
  try {
    const data = await listKnowledgeRetrievalTraces({
      status: traceFilters.status,
      limit: traceFilters.limit,
    })
    traces.items = Array.isArray(data?.items) ? data.items : []
    traces.total = Number(data?.total || 0)
    traces.limit = Number(data?.limit || traceFilters.limit)
    traces.status = data?.status || traceFilters.status
    traces.redacted = data?.redacted !== false
  } catch (error) {
    traces.items = []
  } finally {
    loading.traces = false
  }
}

function ingestionStateType(state) {
  return {
    queued: 'info',
    running: 'primary',
    retry_wait: 'warning',
    paused: 'info',
    cancel_requested: 'warning',
    cancelled: 'info',
    succeeded: 'success',
    failed: 'danger',
  }[state] || 'info'
}

async function loadIngestionJobs() {
  loading.ingestion = true
  try {
    const params = { page: ingestionJobs.page, page_size: ingestionJobs.pageSize }
    if (ingestionFilters.execution_state !== 'all') params.execution_state = ingestionFilters.execution_state
    if (ingestionFilters.job_kind !== 'all') params.job_kind = ingestionFilters.job_kind
    if (ingestionFilters.search) params.search = ingestionFilters.search
    const data = await listKnowledgeIngestionJobs(params)
    ingestionJobs.items = Array.isArray(data?.items) ? data.items : []
    ingestionJobs.total = Number(data?.total || 0)
    ingestionJobs.page = Number(data?.page || 1)
    ingestionJobs.pageSize = Number(data?.page_size || ingestionJobs.pageSize)
  } catch (error) {
    ingestionJobs.items = []
  } finally {
    loading.ingestion = false
  }
}

function officialSuggestionType(status) {
  return {
    pending: 'warning',
    approved: 'success',
    rejected: 'info',
    failed: 'danger',
    imported: 'success',
    collecting: 'primary',
  }[String(status || '')] || 'info'
}

async function loadOfficialSuggestions() {
  loading.officialSuggestions = true
  try {
    const params = { page: officialSuggestions.page, page_size: officialSuggestions.pageSize }
    if (officialSuggestions.status !== 'all') params.status = officialSuggestions.status
    if (officialSuggestions.search) params.search = officialSuggestions.search
    const data = await listKnowledgeOfficialSuggestions(params)
    officialSuggestions.items = Array.isArray(data?.items) ? data.items : []
    officialSuggestions.total = Number(data?.total || 0)
    officialSuggestions.page = Number(data?.page || 1)
    officialSuggestions.pageSize = Number(data?.page_size || officialSuggestions.pageSize)
  } catch (error) {
    officialSuggestions.items = []
  } finally {
    loading.officialSuggestions = false
  }
}

async function loadOfficialSiteAlerts() {
  loading.officialAlerts = true
  try {
    const data = await listKnowledgeOfficialSiteAlerts({ limit: 50 })
    officialSiteAlerts.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    officialSiteAlerts.items = []
  } finally {
    loading.officialAlerts = false
  }
}

function openOfficialReview(row) {
  Object.assign(officialReviewDialog, {
    visible: true,
    saving: false,
    id: row.id || '',
    suggestedUrl: row.suggested_url || '',
    decision: 'approve',
    vendor: row.vendor || '',
    productModel: row.product_model || '',
    softwareRelease: row.software_release || '',
    feature: row.feature || '',
    url: row.suggested_url || '',
    sourceKind: row.source_kind || 'product_page',
  })
}

async function submitOfficialReview() {
  if (!officialReviewCanSubmit.value) return
  const decisionLabel = officialReviewDialog.decision === 'approve' ? '通过并导入' : '驳回'
  try {
    await ElMessageBox.confirm(
      `确认${decisionLabel}建议 ${officialReviewDialog.id}？${officialReviewDialog.decision === 'approve' ? '通过后会立即触发官方 URL 导入与回检。' : '驳回后不可再复核。'}`,
      `复核官方来源建议`,
      { type: 'warning' },
    )
  } catch (error) {
    return
  }
  officialReviewDialog.saving = true
  try {
    const payload = { decision: officialReviewDialog.decision }
    if (officialReviewDialog.decision === 'approve') {
      payload.vendor = officialReviewDialog.vendor
      payload.product_model = officialReviewDialog.productModel
      payload.software_release = officialReviewDialog.softwareRelease
      payload.feature = officialReviewDialog.feature
      payload.url = officialReviewDialog.url
      payload.source_kind = officialReviewDialog.sourceKind
    }
    await reviewKnowledgeOfficialSuggestion(officialReviewDialog.id, payload)
    ElMessage.success(`建议已${decisionLabel}`)
    officialReviewDialog.visible = false
    await loadOfficialSuggestions()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    officialReviewDialog.saving = false
  }
}

function openOfficialUrlDialog() {
  Object.assign(officialUrlDialog, {
    visible: true,
    saving: false,
    url: '',
    sourceKind: 'product_page',
    vendor: '',
    productFamily: '',
    versionPrimary: '',
    versionCompatibility: '',
    termsReviewStatus: 'approved',
    reviewer: '',
    name: '',
    publish: false,
    result: null,
  })
}

async function submitOfficialUrl() {
  if (!officialUrlCanSubmit.value || officialUrlDialog.saving) return
  officialUrlDialog.saving = true
  try {
    const payload = await importKnowledgeOfficialUrl({
      url: officialUrlDialog.url,
      source_kind: officialUrlDialog.sourceKind,
      vendor: officialUrlDialog.vendor,
      product_family: officialUrlDialog.productFamily,
      version_scope: {
        primary: officialUrlDialog.versionPrimary,
        compatibility: officialUrlDialog.versionCompatibility,
      },
      terms_review_status: officialUrlDialog.termsReviewStatus,
      ...(officialUrlDialog.reviewer ? { reviewer: officialUrlDialog.reviewer } : {}),
      ...(officialUrlDialog.name ? { name: officialUrlDialog.name } : {}),
      publish_to_knowledge_base: officialUrlDialog.publish,
    })
    officialUrlDialog.result = payload
    if (payload?.success) {
      ElMessage.success(payload.continuation_required ? '官方 URL 已受理，作业继续执行' : '官方 URL 已完成导入')
      await Promise.all([loadOfficialSuggestions(), loadOfficialSiteAlerts()])
    } else {
      ElMessage.error(payload?.error?.code_label || '官方 URL 导入失败')
    }
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    officialUrlDialog.saving = false
  }
}

function openOfficialSeedDialog() {
  Object.assign(officialSeedDialog, {
    visible: true,
    saving: false,
    rate: 6,
    concurrency: 2,
    backoff: 0.25,
    items: [blankOfficialSeedItem()],
    result: null,
  })
}

function addOfficialSeedItem() {
  if (officialSeedDialog.items.length >= 20) return
  officialSeedDialog.items.push(blankOfficialSeedItem())
}

function removeOfficialSeedItem(index) {
  officialSeedDialog.items.splice(index, 1)
}

async function submitOfficialSeedBatch() {
  if (!officialSeedCanSubmit.value) return
  officialSeedDialog.saving = true
  try {
    const payload = await submitKnowledgeOfficialSeedBatch({
      rate_limit_per_minute: officialSeedDialog.rate,
      concurrency: officialSeedDialog.concurrency,
      backoff_base_seconds: officialSeedDialog.backoff,
      items: officialSeedDialog.items.map((item) => ({
        url: item.url,
        vendor: item.vendor,
        product_family: item.productFamily,
        version_scope: {
          primary: item.versionPrimary,
          compatibility: item.versionCompatibility,
        },
        source_kind: item.sourceKind,
        terms_review_status: item.termsReviewStatus,
        ...(item.reviewer ? { reviewer: item.reviewer } : {}),
      })),
    })
    officialSeedDialog.result = payload
    ElMessage.success(`批次已受理，成功 ${payload?.succeeded_count || 0} 条`)
    await Promise.all([loadOfficialSuggestions(), loadOfficialSiteAlerts()])
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    officialSeedDialog.saving = false
  }
}

async function openIngestionJob(row) {
  ingestionDetail.visible = true
  ingestionDetail.loading = true
  ingestionDetail.item = null
  try {
    ingestionDetail.item = await getKnowledgeIngestionJob(row.id)
  } catch (error) {
    ingestionDetail.visible = false
  } finally {
    ingestionDetail.loading = false
  }
}

async function cancelIngestionJob(row) {
  try {
    await ElMessageBox.confirm(`确认取消导入作业 ${row.id}？`, '取消导入作业', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await cancelKnowledgeIngestionJob(row.id, { reason: '用户在导入任务列表取消' })
    ElMessage.success('已提交取消请求')
    await loadIngestionJobs()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function retryIngestionJob(row) {
  try {
    await ElMessageBox.confirm(`确认重试导入作业 ${row.id}？重试会生成新的子作业。`, '重试导入作业', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    const payload = await retryKnowledgeIngestionJob(row.id)
    ElMessage.success(`已创建重试作业 ${payload?.id || ''}`)
    await loadIngestionJobs()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function openSopDialog() {
  Object.assign(sopDialog, { visible: true, saving: false, file: null, title: '', description: '', owner: '', department: '', maxRetries: 1 })
}

async function submitSopImport() {
  if (!sopDialog.file) return
  sopDialog.saving = true
  try {
    const form = new FormData()
    form.append('file', sopDialog.file)
    if (sopDialog.title) form.append('title', sopDialog.title)
    if (sopDialog.description) form.append('description', sopDialog.description)
    if (sopDialog.owner) form.append('owner', sopDialog.owner)
    if (sopDialog.department) form.append('department', sopDialog.department)
    form.append('max_retries', String(sopDialog.maxRetries))
    const payload = await importKnowledgeEnterpriseSop(form)
    ElMessage.success(`企业 SOP 已受理，作业 ${payload?.job?.id || ''}`)
    sopDialog.visible = false
    await loadIngestionJobs()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    sopDialog.saving = false
  }
}

function openOfficialDialog() {
  Object.assign(officialDialog, {
    visible: true, saving: false, file: null, sourceUrl: '', sourceKind: 'product_page',
    vendor: '', productFamily: '', versionPrimary: '', versionCompatibility: '',
    termsReviewStatus: 'approved', reviewer: '', evidenceUrl: '', maxRetries: 1,
  })
}

async function submitOfficialImport() {
  if (!officialDialog.file) return
  officialDialog.saving = true
  try {
    const form = new FormData()
    form.append('file', officialDialog.file)
    form.append('source_url', officialDialog.sourceUrl)
    form.append('source_kind', officialDialog.sourceKind)
    form.append('vendor', officialDialog.vendor)
    form.append('product_family', officialDialog.productFamily)
    form.append('version_scope_primary', officialDialog.versionPrimary)
    form.append('version_scope_compatibility', officialDialog.versionCompatibility)
    form.append('terms_review_status', officialDialog.termsReviewStatus)
    if (officialDialog.reviewer) form.append('reviewer', officialDialog.reviewer)
    if (officialDialog.evidenceUrl) form.append('evidence_url', officialDialog.evidenceUrl)
    form.append('max_retries', String(officialDialog.maxRetries))
    const payload = await importKnowledgeOfficialFile(form)
    ElMessage.success(`本地官方文件已受理，作业 ${payload?.job?.id || ''}`)
    officialDialog.visible = false
    await loadIngestionJobs()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    officialDialog.saving = false
  }
}

async function openTraceDetail(row) {
  traceDetail.visible = true
  traceDetail.item = null
  traceDetail.loading = true
  try {
    traceDetail.item = await getKnowledgeRetrievalTrace(row.trace_id)
  } catch (error) {
    traceDetail.visible = false
  } finally {
    traceDetail.loading = false
  }
}

async function removeConversation(row) {
  try {
    await ElMessageBox.confirm(`确认删除对话「${row.title || '未命名对话'}」？`, '删除对话确认', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await deleteKnowledgeConversation(row.id)
    if (activeConversationId.value === row.id) {
      activeConversationId.value = ''
      chatMessages.value = []
    }
    ElMessage.success('对话已删除')
    await loadConversations()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function refreshAll() {
  await Promise.all([
    loadStats(),
    loadKnowledgeOptions(),
    loadDocuments(),
    loadDirectories(),
    loadBases(),
    loadSources(),
    loadCatalog(),
  ])
}

function onTabChange() {
  if (activeTab.value === 'directories' && !directories.items.length) loadDirectories()
  if (activeTab.value === 'bases' && !bases.items.length) loadBases()
  if (activeTab.value === 'sources' && !sources.items.length) loadSources()
  if (activeTab.value === 'catalog') {
    if (!catalog.items.length) loadCatalog()
    if (!collections.items.length) loadCollections()
    if (!catalogVersions.items.length) loadCatalogVersions()
  }
  if (activeTab.value === 'assistant') {
    if (!conversations.items.length) loadConversations()
    loadAssistantContext()
  }
  if (activeTab.value === 'modelConfig') loadModelConfig()
  if (activeTab.value === 'diagnostic') loadDiagnosticCases()
  if (activeTab.value === 'uat') loadUat()
  if (activeTab.value === 'traces') loadTraces()
  if (activeTab.value === 'evaluation') loadEvaluation()
  if (activeTab.value === 'ingestion') loadIngestionJobs()
  if (activeTab.value === 'official') {
    loadOfficialSuggestions()
    loadOfficialSiteAlerts()
  }
}

async function openDocument(row) {
  detail.visible = true
  detail.loading = true
  detail.tab = 'chunks'
  detail.document = null
  try {
    detail.document = await getKnowledgeDocument(row.id)
  } catch (error) {
    detail.visible = false
  } finally {
    detail.loading = false
  }
}

function openVersionsDialog(row) {
  versionsDialog.document = row || {}
  versionsDialog.visible = true
}

async function documentAction(row, action) {
  const label = { enable: '启用', disable: '停用', delete: '删除' }[action] || action
  const extra = action === 'delete' ? '删除后不可恢复。' : ''
  try {
    await ElMessageBox.confirm(`确认${label}文档「${row.name || row.id}」？${extra}`, `${label}确认`, {
      type: action === 'delete' ? 'warning' : 'info',
    })
  } catch (error) {
    return
  }
  try {
    await performKnowledgeDocumentAction(row.id, { action, confirm: true, reason: `页面${label}` })
    ElMessage.success(`已${label}`)
    if (detail.visible && detail.document?.id === row.id) detail.visible = false
    await Promise.all([loadStats(), loadDocuments()])
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function batchDeleteDocuments() {
  const rows = selectedDocuments.value
  if (!rows.length) return
  try {
    await ElMessageBox.confirm(`确认删除选中的 ${rows.length} 个文档？删除后不可恢复。`, '批量删除确认', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    const result = await batchDeleteKnowledgeDocuments({ doc_ids: rows.map((row) => row.id), confirm: true, reason: '页面批量删除' })
    ElMessage.success(`已删除 ${result?.deleted_count ?? 0} 个文档`)
    await Promise.all([loadStats(), loadDocuments()])
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function reindexJobStatusLabel(value) {
  const map = {
    queued: '排队中',
    running: '执行中',
    completed: '已完成',
    failed: '失败',
    cancelled: '已取消',
    retry_wait: '等待重试',
  }
  return map[String(value || '').toLowerCase()] || value || '-'
}

function applyReindexJob(data) {
  Object.assign(reindexJob, {
    id: data?.id || reindexJob.id,
    status: data?.status || '',
    operation: data?.operation || '',
    processed: Number(data?.processed || 0),
    total: Number(data?.total || 0),
    progress_percent: Number(data?.progress_percent || 0),
    errors: Array.isArray(data?.errors) ? data.errors : [],
  })
}

async function pollReindexJob(id) {
  window.clearTimeout(reindexTimer)
  try {
    const data = await getKnowledgeReindexJob(id)
    applyReindexJob(data)
    const status = String(data?.status || '').toLowerCase()
    if (['completed', 'failed', 'cancelled'].includes(status)) {
      if (status === 'completed') await Promise.all([loadStats(), loadDocuments()])
      return
    }
  } catch (error) {
    return
  }
  reindexTimer = window.setTimeout(() => pollReindexJob(id), 2500)
}

function triggerImport() {
  fileInputRef.value?.click()
}

async function onImportFile(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  importing.value = true
  try {
    const form = new FormData()
    form.append('file', file)
    const result = await importKnowledgeBundle(form)
    ElMessage.success(`已导入 ${result?.document_count ?? 0} 个文档`)
    await Promise.all([loadStats(), loadDocuments()])
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    importing.value = false
  }
}

function openUploadDialog() {
  Object.assign(uploadDialog, {
    visible: true,
    saving: false,
    file: null,
    knowledgeBaseId: '',
    vendor: '',
    platform: '',
    directoryPath: '',
  })
  uploadRef.value?.clearFiles()
  if (!bases.items.length) loadBases()
  if (!knowledgeOptions.vendors.length) loadKnowledgeOptions()
}

function onUploadFileChange(file) {
  uploadDialog.file = file?.raw || null
}

function onUploadFileRemove() {
  uploadDialog.file = null
}

async function submitUpload() {
  if (!uploadDialog.file) {
    ElMessage.warning('请选择要上传的文档')
    return
  }
  uploadDialog.saving = true
  try {
    const form = new FormData()
    form.append('file', uploadDialog.file)
    if (uploadDialog.knowledgeBaseId) form.append('knowledge_base_id', uploadDialog.knowledgeBaseId)
    if (uploadDialog.vendor.trim()) form.append('vendor', uploadDialog.vendor.trim())
    if (uploadDialog.platform.trim()) form.append('platform', uploadDialog.platform.trim())
    if (uploadDialog.directoryPath.trim()) form.append('directory_path', uploadDialog.directoryPath.trim())
    const result = await uploadKnowledgeDocument(form)
    ElMessage.success(`已上传 ${result?.name || uploadDialog.file.name}，生成 ${result?.chunk_count ?? 0} 个分块`)
    uploadDialog.visible = false
    await Promise.all([loadStats(), loadDocuments()])
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    uploadDialog.saving = false
  }
}

function openReindexDialog(row) {
  Object.assign(reindexDialog, {
    visible: true,
    saving: false,
    documentId: row.id,
    documentName: row.name || row.document_id || row.id,
    operation: 'reparse',
    dryRun: false,
  })
}

async function submitReindex() {
  reindexDialog.saving = true
  try {
    const data = await reindexKnowledgeDocument(reindexDialog.documentId, {
      operation: reindexDialog.operation,
      dry_run: reindexDialog.dryRun,
    })
    applyReindexJob(data)
    reindexDialog.visible = false
    ElMessage.success('重建任务已启动')
    if (data?.id) pollReindexJob(data.id)
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    reindexDialog.saving = false
  }
}

async function exportDocuments() {
  exporting.value = true
  try {
    const params = {
      search: filters.search.trim(),
      vendor: filters.vendor.trim(),
      status: filters.status,
    }
    if (filters.sourceType) params.source_type = filters.sourceType
    const blob = await exportKnowledgeDocuments(params)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    const stamp = new Date().toISOString().slice(0, 10).replaceAll('-', '')
    link.href = url
    link.download = `knowledge-export-${stamp}.zip`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
    ElMessage.success('导出包已生成')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    exporting.value = false
  }
}

function openCreateDirectory(parent) {
  Object.assign(directoryDialog, {
    visible: true,
    title: parent ? `在「${parent.name}」下新建目录` : '新建目录',
    saving: false,
    mode: 'create',
    parentId: parent ? parent.id : null,
    parentName: parent ? parent.name : '',
    directoryId: '',
    name: '',
  })
}

function openRenameDirectory(node) {
  Object.assign(directoryDialog, {
    visible: true,
    title: `重命名「${node.name}」`,
    saving: false,
    mode: 'rename',
    parentId: null,
    parentName: '',
    directoryId: node.id,
    name: node.name,
  })
}

async function submitDirectory() {
  const name = directoryDialog.name.trim()
  if (!name) {
    ElMessage.warning('请填写目录名称')
    return
  }
  directoryDialog.saving = true
  try {
    if (directoryDialog.mode === 'rename') {
      await renameKnowledgeDirectory(directoryDialog.directoryId, { name })
    } else {
      await createKnowledgeDirectory({ name, parent_id: directoryDialog.parentId || undefined })
    }
    directoryDialog.visible = false
    ElMessage.success('目录已保存')
    await loadDirectories()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    directoryDialog.saving = false
  }
}

async function removeDirectory(node) {
  try {
    await ElMessageBox.confirm(`确认删除目录「${node.name}」及其子目录？文档本身会保留。`, '删除目录确认', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await deleteKnowledgeDirectory(node.id)
    ElMessage.success('目录已删除')
    await loadDirectories()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function openCreateBase() {
  Object.assign(baseDialog, { visible: true, saving: false, name: '', description: '' })
}

async function submitBase() {
  const name = baseDialog.name.trim()
  if (!name) {
    ElMessage.warning('请填写知识库名称')
    return
  }
  baseDialog.saving = true
  try {
    await createKnowledgeBase({ name, description: baseDialog.description.trim() || undefined })
    baseDialog.visible = false
    ElMessage.success('知识库已创建')
    await loadBases()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    baseDialog.saving = false
  }
}

onMounted(refreshAll)
onUnmounted(() => window.clearTimeout(reindexTimer))
</script>

<style scoped>
.netops-chat-layout {
  display: grid;
  grid-template-columns: 250px minmax(0, 1fr);
  gap: 16px;
  min-height: 480px;
}

.netops-chat-list {
  padding: 8px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 10px;
  overflow: auto;
}

.netops-chat-list-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 6px 8px;
  font-size: 13px;
  font-weight: 600;
}

.netops-chat-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 2px 8px;
  padding: 8px;
  border-radius: 8px;
  cursor: pointer;
}

.netops-chat-item:hover,
.netops-chat-item.is-active {
  background: var(--el-fill-color-light);
}

.netops-chat-item-title {
  overflow: hidden;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.netops-chat-panel {
  display: flex;
  flex-direction: column;
  min-width: 0;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 10px;
}

.netops-chat-messages {
  flex: 1;
  max-height: 440px;
  padding: 16px;
  overflow: auto;
}

.netops-chat-message {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 16px;
}

.netops-chat-message.is-user {
  align-items: flex-end;
}

.netops-chat-role {
  color: var(--el-text-color-secondary);
  font-size: 11px;
}

.netops-chat-content {
  max-width: 86%;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--el-fill-color-lighter);
  font-size: 13px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}

.netops-chat-message.is-user .netops-chat-content {
  background: var(--el-color-primary-light-9);
}

.netops-chat-input {
  padding: 12px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.netops-chat-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 8px;
}

.netops-knowledge-job {
  margin-bottom: 12px;
}

.netops-knowledge-pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.netops-knowledge-directory {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 240px;
  gap: 16px;
}

.netops-knowledge-tree {
  min-height: 240px;
  padding: 8px 4px;
}

.netops-knowledge-node {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding-right: 8px;
}

.netops-knowledge-node-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}

.netops-knowledge-node-actions {
  display: inline-flex;
  gap: 2px;
  opacity: 0;
  transition: opacity 0.15s ease;
}

.netops-knowledge-node:hover .netops-knowledge-node-actions {
  opacity: 1;
}

.netops-knowledge-node-path {
  margin-left: auto;
  font-family: var(--el-font-family-mono, monospace);
  font-size: 11px;
}

.netops-knowledge-tree-summary {
  padding: 14px;
  border-radius: 10px;
  background: var(--el-fill-color-lighter);
  align-self: start;
}

.netops-knowledge-hint {
  margin: 10px 0 0;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.netops-knowledge-detail-tabs {
  margin-top: 14px;
}

.netops-knowledge-content {
  max-height: 46vh;
  overflow: auto;
  margin: 0;
  padding: 12px 14px;
  background: var(--el-fill-color-lighter);
  border-radius: 8px;
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.netops-knowledge-excerpt {
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.5;
}

.netops-ai-alert {
  margin-bottom: 12px;
}

.netops-chat-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.netops-chat-message-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.netops-clarification-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 12px;
  padding: 12px 14px;
  border: 1px solid var(--el-color-warning-light-5);
  border-radius: 10px;
  background: var(--el-color-warning-light-9);
}

.netops-clarification-title {
  font-size: 13px;
  font-weight: 600;
}

.netops-clarification-fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 8px;
}

.evaluation-block-title {
  margin: 14px 0 6px;
  font-weight: 600;
}

.netops-diagnostic-stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}

.netops-diagnostic-stat {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 14px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 10px;
  background: var(--el-fill-color-lighter);
}

.netops-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.netops-ai-config-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
  gap: 16px;
}

.netops-ai-config-card {
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 10px;
}

.netops-ai-config-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.netops-trace-json {
  margin: 0;
  padding: 12px;
  max-height: 420px;
  overflow: auto;
  font-size: 12px;
  line-height: 1.55;
  color: var(--el-text-color-regular);
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  white-space: pre-wrap;
  word-break: break-all;
}

.netops-inline-fields {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.netops-seed-list {
  display: grid;
  gap: 12px;
  max-height: 46vh;
  overflow: auto;
}

.netops-seed-item {
  padding: 10px 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 10px;
  background: var(--el-fill-color-lighter);
}

.netops-seed-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.netops-seed-result {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 10px;
}

@media (max-width: 900px) {
  .netops-chat-layout,
  .netops-ai-config-grid,
  .netops-diagnostic-stats {
    grid-template-columns: 1fr;
  }
}
</style>