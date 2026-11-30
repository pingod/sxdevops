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
          <span class="toolbar-title">知识库治理</span>
          <span class="toolbar-desc">浏览文档与分块、维护目录树；首期只做治理，不触发解析与向量化。</span>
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
          <el-button
            v-if="canManage && activeTab === 'documents'"
            type="danger"
            plain
            :disabled="!selectedDocuments.length"
            @click="batchDeleteDocuments"
          >批量删除{{ selectedDocuments.length ? `（${selectedDocuments.length}）` : '' }}</el-button>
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
            <el-table-column label="操作" width="190" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click.stop="openDocument(row)">详情</el-button>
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
            <el-table-column label="操作" width="250" fixed="right">
              <template #default="{ row }">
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
        </el-tab-pane>
      <el-tab-pane v-if="canManage" label="智能问答" name="assistant">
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
              <div class="netops-chat-messages" v-loading="loading.messages">
                <el-empty v-if="!chatMessages.length" description="选择或新建对话后开始提问" :image-size="80" />
                <div v-for="(message, index) in chatMessages" :key="index" class="netops-chat-message" :class="`is-${message.role}`">
                  <div class="netops-chat-role">{{ message.role === 'assistant' ? '助手' : '我' }}</div>
                  <div class="netops-chat-content">{{ message.content }}</div>
                  <div v-if="message.citations?.length" class="netops-tag-row">
                    <el-tag v-for="(cite, citeIndex) in message.citations" :key="citeIndex" size="small" effect="plain">
                      {{ cite.document_name || cite.name || cite.source || '引用' }}
                    </el-tag>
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
                />
                <div class="netops-chat-actions">
                  <span class="netops-device-sub">Enter 发送；未配置对话模型时由引擎返回本地降级结果。</span>
                  <el-button type="primary" :loading="sending" :disabled="!chatMessage.trim()" @click="sendChat">发送</el-button>
                </div>
              </div>
            </div>
          </div>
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
          <el-input v-model="sourceDialog.vendor" maxlength="128" placeholder="可选，如 Huawei" />
        </el-form-item>
        <el-form-item label="平台编码">
          <el-input v-model="sourceDialog.platform" maxlength="128" placeholder="可选，如 huawei_vrp" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="sourceDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="sourceDialog.saving" @click="submitSource">创建</el-button>
      </template>
    </el-dialog>

    <input ref="fileInputRef" type="file" accept=".zip,application/zip" hidden @change="onImportFile" />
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
  chatKnowledgeAssistant,
  createKnowledgeConversation,
  createKnowledgeCatalogModel,
  createKnowledgeSource,
  deleteKnowledgeCatalogModel,
  deleteKnowledgeConversation,
  deleteKnowledgeSource,
  disableKnowledgeSource,
  getKnowledgeConversation,
  listKnowledgeConversations,
  enableKnowledgeSource,
  getKnowledgeCatalog,
  getKnowledgeDocument,
  getKnowledgeReindexJob,
  getKnowledgeStats,
  importKnowledgeBundle,
  listKnowledgeBases,
  listKnowledgeDirectories,
  listKnowledgeDocuments,
  listKnowledgeSources,
  performKnowledgeDocumentAction,
  reindexKnowledgeDocument,
  renameKnowledgeDirectory,
  resolveKnowledgeCatalogAlias,
  updateKnowledgeCatalogModel,
  validateKnowledgeSource,
} from '@/api/modules/netops'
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
const loading = reactive({
  stats: false,
  documents: false,
  directories: false,
  bases: false,
  sources: false,
  catalog: false,
  alias: false,
  conversations: false,
  messages: false,
})
const reindexJob = reactive({ id: '', status: '', operation: '', processed: 0, total: 0, progress_percent: 0, errors: [] })
let reindexTimer = null

const stats = reactive({ total_documents: 0, total_chunks: 0, total_vendors: 0, ready_indexes: 0 })
const filters = reactive({ search: '', vendor: '', sourceType: '', status: 'active' })
const documents = reactive({ items: [], total: 0, page: 1, pageSize: 20 })
const selectedDocuments = ref([])
const directories = reactive({ items: [], total: 0 })
const bases = reactive({ items: [] })
const sources = reactive({ items: [] })
const sourceStatus = ref('all')
const sourceSearch = ref('')
const catalog = reactive({ items: [], total: 0, collectionKind: '' })
const catalogSearch = ref('')
const catalogStatus = ref('all')
const aliasQuery = ref('')
const aliasResult = ref([])
const conversations = reactive({ items: [] })
const activeConversationId = ref('')
const chatMessages = ref([])
const chatMessage = ref('')
const sending = ref(false)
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

async function openConversation(row) {
  activeConversationId.value = row.id
  loading.messages = true
  try {
    const data = await getKnowledgeConversation(row.id)
    chatMessages.value = Array.isArray(data?.messages) ? data.messages : []
  } catch (error) {
    chatMessages.value = []
  } finally {
    loading.messages = false
  }
}

async function newConversation() {
  try {
    const data = await createKnowledgeConversation({})
    activeConversationId.value = data?.id || ''
    chatMessages.value = []
    await loadConversations()
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function sendChat() {
  const message = chatMessage.value.trim()
  if (!message || sending.value) return
  if (!activeConversationId.value) await newConversation()
  if (!activeConversationId.value) return
  sending.value = true
  try {
    await chatKnowledgeAssistant({
      message,
      conversation_id: activeConversationId.value,
    })
    chatMessage.value = ''
    await openConversation({ id: activeConversationId.value })
    await loadConversations()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    sending.value = false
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
  if (activeTab.value === 'catalog' && !catalog.items.length) loadCatalog()
  if (activeTab.value === 'assistant' && !conversations.items.length) loadConversations()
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
</style>